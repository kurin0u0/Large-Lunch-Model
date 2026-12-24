# ADR 0026 · 非对称流式加密备份、两阶段云部署边界与公开仓库部署通道决策

**状态** 已采纳（2026-12-21，CR 修订 2026-12-25，Neon）；其中「部署执行通道」部分**待 Owner 拍板前冻结注册**。

**背景** Owner 已持有预发主机，但尚未配置 Cloudflare（Tunnel / Turnstile / DNS / R2）及线上发信域名，要求先完成零 Cloudflare 依赖的全部工程且不放宽任何安全守卫。同时：
1. 代码已实施不可绕过的安全启动守卫：`AuthSettings.java` 在非 `local`/`ci` 环境强制要求 HTTPS `AUTH_ALLOWED_ORIGINS`、`AUTH_COOKIE_SECURE=true`、`TURNSTILE_MODE=live`、非测试 `TURNSTILE_SECRET_KEY`、非本地 `TURNSTILE_ALLOWED_HOSTNAMES` 与真实 `SMTP_HOST`；`apps/web/rsbuild.config.ts`（ADR 0020）要求生产构建具备 `PUBLIC_TURNSTILE_SITE_KEY`；
2. spec §5.1 要求日常备份与巡检不使用 MySQL `root`；spec §7.3 要求所有备份均采用公钥加密且主机不保留私钥，隔离恢复演练需严格校验完整性与重放状态；
3. 本仓库为**公开仓库**且归个人账号（无 GitHub Organization runner group 级别的 workflow 隔离）；直接在公开仓库注册拥有 Docker 组权限的 self-hosted runner 存在 fork PR 接管预发主机的风险（[GitHub Secure use reference](https://docs.github.com/en/actions/reference/security/secure-use)）。

**选项**
1. 为绕过 Cloudflare 临时放宽 `AuthSettings.java` 或在主机开放公网 `80/443` 端口裸跑 HTTP，并直接在公开仓库注册 self-hosted runner。直接违背 spec §3.1/§3.4 与公开仓库安全红线。
2. 保持全部代码安全守卫 100% 不动：将云部署拆分为清晰的两阶段，采用离线工作站生成密钥对 + 主机仅存公钥的非对称流式加密备份（覆盖定时备份与部署前备份），并在 Owner 拍板前**冻结公开仓库自托管 Runner 注册**。

**决定** 采用第 2 种。

- **严格两阶段部署边界**：
  - **Phase 1（零 Cloudflare 依赖）**：完成仓库部署编排、CI 结构化校验（`scripts/ops/check-staging-config.py`）、本地全栈真后端联调（`compose.fullstack.local.yaml` + `scripts/verify-fullstack.sh`）、宿主机基线脚本（`deploy/bootstrap-vps.sh`，Phase 2 字段留空使 `AuthSettings` 严格 fail closed）、最小权限 DB 账号（`llm_migrator`、迁移后按表授权的 `llm_app`、专用 `llm_backup` 与 `llm_monitor`，均 `REQUIRE SSL` 且转义库名 `_` 通配符）、加密备份恢复演练与巡检脚本。`cloudflared` 置于 `profiles: [tunnel]`。
  - **Phase 2（接入 Cloudflare + 真实 SMTP + 拍板后的安全部署通道）**：补齐 `api.env` 真实配置、`tunnel.env`、`backup.env`（R2 独立前缀 `r2:llm-staging-backups/mysql`）与 GitHub Repository Variable `STAGING_TURNSTILE_SITE_KEY`，触发正式发布并完成外部 HTTPS、受控认证、2.4 GB 全栈内存与 R2 恢复演练验收。
- **离线密钥生成与全链路加密备份**：
  - 备份密钥对仅在运维本机通过 `scripts/backup/generate-backup-keypair.sh` 生成，私钥离线保管，仅将公钥/证书经 `bootstrap-vps.sh --backup-public-key` 上传至预发主机；主机绝不生成私钥。
  - 定时备份（`BACKUP_PREFIX=mysql`）与部署前备份（`deploy/staging.sh` 调用 `backup-mysql.sh` 传 `BACKUP_PREFIX=pre`）统一走专用 `llm_backup` + TLS 流式加密，零明文落盘，并受统一的本地与 R2 保留期（严格限定 `--include 'mysql-*.sql.gz.*' --include 'pre-*.sql.gz.*'`）管理。
  - 仅在密文、`.sha256` 落盘自检、`.meta.json` 与启用的 R2 上传校验全部通过后原子发布 `latest-success.json`；`health-monitor.sh` 核验成功标记、最新运行状态与 `.sha256`，并通过专用 `llm_monitor` 账号查询 `ai_request`。
  - `restore-drill.sh` 强制校验 `.sha256`、使用有界内存 `--tmpfs /var/lib/mysql`、`--network none`、断言 Flyway ≥ V12 与 ≥ 53 张表、对照 `.meta.json` 核对核心表行数，并通过 `--replay-verify-sql` 断言撤销与保留会话状态。
- **公开仓库部署执行通道（Owner 拍板前不注册 Runner）**：
  - 本轮不修改 `.github/workflows/deploy.yml` 的发布触发结构，但**明确在 Owner 拍板前不向公开仓库注册自托管 Runner**。
  - 供 Owner 在 Phase 2 拍板的三套候选方案：
    1. **GitHub 托管 job + 受限 SSH 密钥部署**：`deploy` job 运行在 `ubuntu-latest` + 受保护 `staging` environment（限 `main` + Owner 人工审批），SSH 私钥存 environment secret，预发主机 `authorized_keys` 使用 `command="/opt/large-lunch/bin/run-deploy.sh",no-port-forwarding,no-X11-forwarding,no-agent-forwarding` 强限定仅允许运行部署脚本；
    2. **将仓库改为私有**：私有仓库无外部不可信 fork PR，可在 `staging` environment 审批保护下使用专用 self-hosted runner；
    3. **一次性 JIT Runner + 外部贡献者工作流审批**：每次发布由受审批的托管 job 动态注册单次 JIT runner，跑完即销毁，并确保仓库设置对所有首次/外部贡献者强制审批。

**后果**
- 不引入临时降级开关或明文备份债，主机失陷既无法解密历史备份，也无法借 `llm_app`/`llm_backup`/`llm_monitor` 越权篡改审计或迁移记录。
- Phase 2 上线前只需 Owner 选定上述部署通道方案之一并补齐 Cloudflare/SMTP 配置即可落地，无需返工容器编排与备份体系。
