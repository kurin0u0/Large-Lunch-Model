# ADR 0026 · 非对称流式加密备份与两阶段云部署边界（不弱化线上安全守卫）

**状态** 已采纳（2026-12-21，Neon）。

**背景** Owner 已持有 Linux x86_64（≥ 4 GB）VPS，但尚未配置 Cloudflare（Tunnel / Turnstile / DNS / R2）及线上发信域名，要求“先完成不依赖 Cloudflare 的全部工作，严格遵守全部 spec 要求，需要 Cloudflare 时再接入”。与此同时：
1. 代码已实施不可绕过的安全启动守卫：`AuthSettings.java` 在非 `local`/`ci` 环境下强制要求 HTTPS `AUTH_ALLOWED_ORIGINS`、`AUTH_COOKIE_SECURE=true`、`TURNSTILE_MODE=live`、非测试 `TURNSTILE_SECRET_KEY`、非本地 `TURNSTILE_ALLOWED_HOSTNAMES` 与真实 `SMTP_HOST`；`apps/web/rsbuild.config.ts`（ADR 0020）要求生产构建具备 `PUBLIC_TURNSTILE_SITE_KEY`；
2. spec §7.3 要求 MySQL 备份必须采用公钥加密并完成隔离恢复演练（记录 RTO），但裸机 Linux 与 macOS 默认未必预装 `age` 或 `gpg`。

**选项**
1. 为绕过 Cloudflare 临时放宽 `AuthSettings.java` 或在 VPS 开放公网 `80/443` 端口裸跑 HTTP。直接违背 spec §3.1 零公网业务端口与 §3.4 fail-closed 安全红线，引入严重安全债。
2. 保持全部代码安全守卫 100% 不动，将云部署拆分为清晰的两阶段，并用标准 OpenSSL CMS + 可选 `age` 实现零明文落盘的非对称流式备份与隔离恢复演练。

**决定** 采用第 2 种。

- **严格两阶段部署边界**：
  - **Phase 1（零 Cloudflare 依赖）**：完成仓库全部部署编排（`apps/web/Dockerfile`、`deploy/*`、`deploy.yml`、`ci.yml`）、本地全栈真后端联调（`compose.fullstack.local.yaml` + `scripts/verify-fullstack.sh`）、VPS 宿主机基线与 UFW 零公网业务端口加固（`deploy/bootstrap-vps.sh`）、最小权限 DB 账号初始化与 `REQUIRE SSL` 校验（`deploy/init-db-users.sh`）、Flyway V1–V12 迁移、加密备份与隔离恢复演练及监控巡检脚本（`scripts/ops/health-monitor.sh`）。`cloudflared` 置于 Compose `profiles: [tunnel]`，未配置 `tunnel.env` 时不阻塞 Phase 1。
  - **Phase 2（启用 Cloudflare + 真实 SMTP）**：仅在接入真实域名、Cloudflare Turnstile（live site/secret key）、Tunnel（`tunnel.env`）、WAF/Rate Limiting、R2（`R2_REMOTE`）与真实 SMTP（SPF/DKIM/DMARC）后，填入 `api.env` 的 Phase 2 占位项并设置仓库变量 `STAGING_TURNSTILE_SITE_KEY`，触发 `deploy.yml` 正式上线并执行公网端口扫描、真实 SSE 与 R2 恢复演练。
- **非对称流式加密备份**：`scripts/backup/backup-mysql.sh` 通过管道直接执行 `mysqldump --single-transaction --quick --routines --triggers --events --hex-blob --no-tablespaces --set-gtid-purged=OFF | gzip -9 | <encrypt>`，支持 `age`（已安装时优先）和 `openssl cms -encrypt -aes256`（RSA-4096 X.509 公钥证书，全平台零额外依赖），全程无明文 SQL 落盘；VPS 仅留公钥，私钥离线保存，VPS 失陷亦无法解密历史备份。
- **隔离恢复演练**：`scripts/backup/restore-drill.sh` 校验 `.sha256`，在 `--network none` 零端口临时 MySQL 8.4.13 容器中流式解密恢复，支持 `--replay-sql` 重放删数/撤销清单，自动校验 Flyway 版本、核心表计数并输出实测 `rto_seconds`。

**后果**
- 不引入任何“临时降级开关”或公网 HTTP 暴露面，Phase 1 与 Phase 2 之间无缝衔接，只需补齐环境变量即可启动完整 staging 链路。
- OpenSSL CMS 与 `age` 两种密文格式按扩展名（`.sql.gz.cms` / `.sql.gz.age`）自动识别，兼顾开箱即用与现代加密工具偏好。
