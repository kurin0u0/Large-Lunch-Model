# ADR 0026 · 非对称流式加密备份、两阶段云部署边界与公开仓库部署通道决策

**状态** 已采纳（2026-12-21；CR 修订与部署执行通道拍板 2026-12-25，Neon）。

**背景** Owner 已持有预发主机，但尚未配置 Cloudflare（Tunnel / Turnstile / DNS / R2）及线上发信域名，要求先完成零 Cloudflare 依赖的全部工程且不放宽任何安全守卫。同时：
1. 代码已实施不可绕过的安全启动守卫：`AuthSettings.java` 在非 `local`/`ci` 环境强制要求 HTTPS `AUTH_ALLOWED_ORIGINS`、`AUTH_COOKIE_SECURE=true`、`TURNSTILE_MODE=live`、非测试 `TURNSTILE_SECRET_KEY`、非本地 `TURNSTILE_ALLOWED_HOSTNAMES` 与真实 `SMTP_HOST`；`apps/web/rsbuild.config.ts`（ADR 0020）要求生产构建具备 `PUBLIC_TURNSTILE_SITE_KEY`；
2. spec §5.1 要求日常备份与巡检不使用 MySQL `root`；spec §7.3 要求所有备份均采用公钥加密且主机不保留私钥，隔离恢复演练需严格校验完整性与重放状态；
3. 本仓库为**公开仓库**且归个人账号（无 GitHub Organization runner group 级别的 workflow 隔离）；直接在公开仓库注册拥有 Docker 组权限的 self-hosted runner 存在 fork PR 接管预发主机的风险（[GitHub Secure use reference](https://docs.github.com/en/actions/reference/security/secure-use)）。

**选项**
1. 为绕过 Cloudflare 临时放宽 `AuthSettings.java` 或在主机开放公网 `80/443` 端口裸跑 HTTP，并直接在公开仓库注册 self-hosted runner。直接违背 spec §3.1/§3.4 与公开仓库安全红线。
2. 保持全部代码安全守卫 100% 不动：将云部署拆分为清晰的两阶段，采用离线工作站生成密钥对 + 主机仅存公钥的非对称流式加密备份（覆盖定时备份与部署前备份），并在公开仓库上严禁注册自托管 Runner，由 Owner 选定安全的第二阶段部署执行通道。

**决定** 采用第 2 种；并于 **2026-12-25 经 Owner 拍板**确定第二阶段部署执行通道方案与运维负责人。

- **严格两阶段部署边界**：
  - **Phase 1（零 Cloudflare 依赖）**：完成仓库部署编排、CI 结构化校验（`scripts/ops/check-staging-config.py`，含 `deploy/db-app-grants.json` 迁移表覆盖与 Flyway 版本查询一致性检查）、本地全栈真后端联调（`compose.fullstack.local.yaml` + `scripts/verify-fullstack.sh`）、宿主机基线脚本（`deploy/bootstrap-vps.sh`，Phase 2 字段留空使 `AuthSettings` 严格 fail closed）、最小权限 DB 账号（`llm_migrator`、以 `deploy/db-app-grants.json` 为单一事实来源按表授权的 `llm_app`、专用 `llm_backup` 与 `llm_monitor`，均 `REQUIRE SSL` 且转义库名 `_` 通配符）、加密备份恢复演练与巡检脚本。`cloudflared` 置于 `profiles: [tunnel]`。
  - **Phase 2（接入 Cloudflare + 真实 SMTP + 受限 SSH 部署通道，运维负责人：Gemini `-neon`）**：实现并切换至拍板后的托管 job + 受限 SSH 部署通道，按流程 7.2 经 Owner 批准后在预发主机同步执行 `init-db-users.sh --phase post-migrate` 与更新 `host.env`，补齐 `api.env` 真实配置、`tunnel.env`、`backup.env`（R2 独立前缀 `r2:llm-staging-backups/mysql`）与 GitHub Repository Variable `STAGING_TURNSTILE_SITE_KEY`，触发正式发布并完成外部 HTTPS、受控认证、2.4 GB 全栈内存与 R2 恢复演练验收。
- **离线密钥生成与全链路加密备份**：
  - 备份密钥对仅在运维本机通过 `scripts/backup/generate-backup-keypair.sh` 生成，私钥离线保管，仅将公钥/证书经 `bootstrap-vps.sh --backup-public-key` 上传至预发主机；主机绝不生成私钥。
  - 定时备份（`BACKUP_PREFIX=mysql`）与部署前备份（`deploy/staging.sh` 调用 `backup-mysql.sh` 传 `BACKUP_PREFIX=pre`）统一走专用 `llm_backup` + TLS 流式加密，零明文落盘，备份前核验 `SELECT DATABASE()` 与预期库名一致，并受统一的本地与 R2 保留期（严格限定 `--include 'mysql-*.sql.gz.*' --include 'pre-*.sql.gz.*'`）管理；共享 DB 锁独立于 `BACKUP_DIR` 且在 dump 与后置采样后即释放，R2 传输另行加锁。
  - 入口尽早注册 EXIT trap 捕获早期失败；定时备份与 `pre` 备份维护独立状态/成功标记（`latest-scheduled-*.json` 与 `latest-pre-*.json`），防止 `pre` 掩盖定时或 R2 失败。`health-monitor.sh` 核验定时备份状态/成功标记、文件名强绑定 `.sha256` + `.meta.json` 及启用 R2 后的 `r2_uploaded=true`，并通过专用 `llm_monitor` 账号查询 `ai_request`。
  - `backup-mysql.sh`、`restore-drill.sh`、`deploy/staging.sh`、`deploy/init-db-users.sh` 与 `ci.yml` 统一按 `installed_rank DESC LIMIT 1` 查询 Flyway 版本（CI 覆盖空表、可重复迁移与更高 rank 失败行三场景）；`backup-mysql.sh` 对已迁移库强制生成 `.meta.json` 并在 dump 前后双采样稳定目录/发布/`source_policy` 摘要（不一致重试一次并如实标记 `catalog_snapshot_consistent`）；`restore-drill.sh` 强制文件名+hash 绑定 `.sha256` 与 `.meta.json`、使用 `--tmpfs /var/lib/mysql` 与 `--network none`、核对 Flyway ≥ V12 / ≥ 53 表 / active release 与外键/登录/目录/账本完整性，且 `--replay-sql` 强制配对 `--replay-verify-sql`。
- **公开仓库部署执行通道（Owner 2026-12-25 已拍板；实现列入第二阶段单）**：
  - **已采用方案：GitHub 托管的 job 用受限 SSH 密钥部署**。
    - 做法：第二阶段将 `.github/workflows/deploy.yml` 的 `deploy` job 改为运行在 GitHub 托管的 `ubuntu-latest` + 受保护 `staging` environment（限 `main` 分支 + Owner 人工审批），SSH 私钥存放在 `staging` environment secret；预发主机部署账号的 `authorized_keys` 使用 `command="/opt/large-lunch/bin/run-deploy.sh",no-port-forwarding,no-X11-forwarding,no-agent-forwarding,no-pty` 强限制，仅允许触发既定部署包装入口并严格校验传入的三镜像 `@sha256:` digest。
    - 理由：本仓库为公开个人仓库，无 Organization runner group 隔离；托管 job + 受限 SSH 既彻底杜绝公开仓库自托管 Runner 被 fork PR 接管主机的风险、保持项目公开仓库属性，又免去动态签发/销毁 JIT Runner 的额外链路与凭据复杂度，同时通过 `staging` environment 人工审批与主机端 `authorized_keys` 强制命令形成双重防线。
    - 边界：**PR #9（本单）不实现该通道，也不要给公开仓库注册自托管 Runner**；通道改造列入第二阶段派活单，由第二阶段运维负责人 Gemini（`-neon`）落地。
  - **未采用方案**：
    - **方案 B（未采用）：将仓库改为私有后再使用专用 self-hosted runner** — 需放弃项目公开仓库属性，与公开协作定位不符。
    - **方案 C（未采用）：一次性 JIT Runner + 外部贡献者工作流审批** — 需在每次发布中动态注册与销毁 Runner，链路更复杂且仍需维护 Runner 注册凭据与外部 PR 审批配置。

**后果**
- 不引入临时降级开关或明文备份债，主机失陷既无法解密历史备份，也无法借 `llm_app`/`llm_backup`/`llm_monitor` 越权篡改审计或迁移记录。
- 公开仓库永远不注册自托管 Runner；第二阶段由 Gemini（`-neon`）按拍板方案单独开单实现托管 job + 受限 SSH 通道并补齐 Cloudflare/SMTP 配置，无需返工容器编排与备份体系。
