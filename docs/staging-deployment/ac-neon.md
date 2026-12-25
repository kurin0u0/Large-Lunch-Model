# AC：全栈云部署与运维工程（Neon）

> 说明：本表严格区分每一项的**实际验证环境**（`静态与配置校验` / `本机 APP_ENV=local 全栈` / `预发主机实机` / `留待 Phase 2`）。三轮审阅（CR）修复后，在开发机仅运行静态与配置解析校验（不连预发主机、不重跑重型容器构建与全栈 E2E），容器构建与 CI 校验交由 PR 上的 GitHub Actions 执行。审阅处理记录见 [review-resolution-neon.md](review-resolution-neon.md)。

## 1. Phase 1 仓库与本地验证项（零 Cloudflare 依赖）

| # | 验收项（对应 Spec） | 验证方式 | 实际验证环境 | 结果 |
| --- | --- | --- | --- | --- |
| 1 | `apps/web/Dockerfile` 缺 live Turnstile site key 时构建失败（ADR 0020） | `docker build apps/web`（未传 `PUBLIC_TURNSTILE_SITE_KEY`），校验非零退出且提示该变量 | 本机初轮实测 + PR CI `web` | 通过（CR 改 Dockerfile 后待 CI 复验） |
| 2 | 生产模式 `apps/web/Dockerfile` 构建并通过 `pnpm check:dist`（无 MSW、无 mock、无内联脚本、JS gzip ≤ 380 KB）且内置独立 `/healthz` | `docker build --build-arg PUBLIC_TURNSTILE_MODE=live ... apps/web` + 无挂载 `nginx -t` | 本机初轮实测 + PR CI `web` | 通过（独立 `/healthz` 改动待 CI `web` 复验） |
| 3 | `deploy/nginx.conf` 与 `deploy/nginx.local.conf` 语法、安全头 include 及配置一致性 | `scripts/ops/check-staging-config.py`（断言仅边缘转发头差异）+ `web` 镜像内 `nginx -t` | 静态校验（本次通过）+ PR CI `web` | 静态通过 / `nginx -t` 待 CI |
| 4 | `deploy/compose.staging.yaml`（含 `migration`、`tunnel` profile）合法、零宿主机端口、外部基础镜像固定多架构 digest、应用容器 `read_only` + `cap_drop: [ALL]`、Redis 零 argv 密码与内存档联动、`deploy/db-app-grants.json` 迁移表全覆盖与 Flyway 版本查询口径一致 | `docker compose ... config --no-env-resolution --quiet` + `python3 scripts/ops/check-staging-config.py`（7 项全过：含实库表清单/有序 DDL、Redis/Nginx 独立约束、`init-db-users.sh` 安全断言与 `validate_staging_env.py` 单测）+ CI `mysql-migrations` 版本查询断言 | 静态与配置解析（本次通过）+ PR CI | 通过 |
| 5 | 全部 Shell 与 Python 脚本语法无误；文档链接与模板校验通过 | `bash -n deploy/*.sh scripts/*.sh scripts/*/*.sh`、`py_compile`、`python3 tools/docs/check_workflow_docs.py` | 静态校验（本次通过）+ PR CI | 通过 |
| 6 | 最小权限 MySQL 账号初始化与 Flyway V1–V12 独立迁移（`deploy/db-app-grants.json` 驱动先补后撤差量授权、`security_audit` 仅 `INSERT`、非破坏性跨库探测、就绪库以退出码 10 拒绝 `pre-migrate`、`staging.sh` 精确表/库/全局验权、必选 `llm_backup`/`llm_monitor`、`REQUIRE SSL`） | `scripts/verify-fullstack.sh` 步骤 5–6（`--phase pre-migrate` → Flyway → `--phase post-migrate` × 2 → 已迁移库拒跑 `pre-migrate`）+ CI `check-staging-config.py` | 静态覆盖检查通过；本机 `APP_ENV=local` CR 增强版待复跑 | CR 增强后待复验 |
| 7 | 业务容器（`api`、`ai`、`web`）均在非 root、`read_only: true`、`cap_drop: [ALL]` 与配置式 `requirepass` Redis 下健康启动 | `scripts/verify-fullstack.sh` 步骤 7 | 本机 `APP_ENV=local`（初轮通过；Redis 配置文件化待复跑） | CR 增强后待复验 |
| 8 | 统一 Nginx（本地版 `nginx.local.conf`）：SPA 路由、`/healthz`、`/theme-init.js`、`/static/*` 长缓存、`/persona/*` 缓存、完整 CSP 与安全头、隐藏版本号 | `scripts/fullstack-e2e.py` `[1/6]`（注：staging 版 `nginx.conf` 的真实 `cloudflared` 转发待 Phase 2 验证，两份配置差异由 CI 校验锁定） | 本机 `APP_ENV=local` 全栈 | 初轮通过（nginx 同步改后待复验） |
| 9 | 内部与敏感路径大小写不敏感 404 屏蔽（含 `/swagger-ui.html`、`/v3/api-docs.yaml`、`/v3/api-docs.json`） | `scripts/fullstack-e2e.py` `[1/6]` | 本机 `APP_ENV=local` 全栈（初轮测基础路径；CR 补齐扩展名后待复跑） | CR 增强后待复验 |
| 10 | 公开目录接口免 Bearer 访问、无 `X-Request-Id` 保留 `ETag`/`304`，带合法或非法非空调用方 `X-Request-Id` 均保持 `private, no-store`（ADR 0004） | `scripts/fullstack-e2e.py` `[2/6]` | 本机 `APP_ENV=local` 全栈（初轮测 304；CR 补调用方 ID 负向测试待复跑） | CR 增强后待复验 |
| 11 | 真实 Spring Boot 认证全链路（Mailpit 6 位码注册/登录/Cookie 属性/越权 403/Origin 校验/15s `REFRESH_RETRY`/退出/停 Redis 有效会话 200 且已注销 401 `SESSION_REVOKED`/多会话密码重置全端下线） | `scripts/fullstack-e2e.py` `[3/6]`（注：staging 真实 `Secure` Cookie、live Turnstile 与真实 SMTP 留待 Phase 2） | 本机 `APP_ENV=local` 全栈（初轮通过；CR 补停 Redis 有效会话与多设备重置待复跑） | CR 增强后待复验 |
| 12 | 真实 Nginx → Java → FastAPI 逐行无缓冲 SSE、终态前主动断线恢复、Java（33 KiB）与 Nginx（45 KiB）双层 413 完整信封（`biz_code=A0100`、UTC `timestamp`、调用方 `X-Request-Id` 与转发口径一致、CORS）、幂等重放与 409、空候选 `items=[]`/`NO_CANDIDATES`/0 扣费 | `scripts/fullstack-e2e.py` `[4/6]` | 本机 `APP_ENV=local` 全栈（初轮通过；CR 补流式延迟、主动断线、413 完整信封/调用方 `X-Request-Id`/UTC timestamp 与空候选 SSE 断言待复跑） | CR 增强后待复验 |
| 13 | Nginx 完整 stdout+stderr 日志脱敏（`error_log crit` 抑止原生 `client:`/query 泄露、体+query 双 canary 零泄露、失败清理仅白名单状态摘要） | `scripts/fullstack-e2e.py` `[5/6]` | 本机 `APP_ENV=local` 全栈（初轮通过；CR 补 stderr 与 canary 校验待复跑） | CR 增强后待复验 |
| 14 | 离线工作站密钥生成 + 专用 `llm_backup` 非对称加密备份 + 零网络 tmpfs 隔离恢复演练（强制 `.sha256`、统一 `installed_rank DESC` Flyway 版本查询 ≥ V12、≥ 53 表、`.meta.json` 稳定字段精确对账而变动表仅记录、选择性重放验证与 RTO 实测） | `scripts/verify-fullstack.sh` 步骤 9 + CI `mysql-migrations` 版本查询断言 | 本机 `APP_ENV=local` 全栈（初轮 RTO 6s 通过；CR 增强版待复跑） | CR 增强后待复验 |
| 15 | 巡检脚本 `scripts/ops/health-monitor.sh`（专用 `llm_monitor`、成功标记 + `.sha256`、`PENDING`/`ADMITTED`/`RUNNING` 微秒级租约、正常/磁盘告警/备份失败告警三路径） | `scripts/verify-fullstack.sh` 步骤 10 | 本机 `APP_ENV=local` 全栈（初轮双路径通过；CR 增强版待复跑） | CR 增强后待复验 |
| 16 | `deploy/bootstrap-vps.sh`（离线公钥、Phase 2 留空 fail closed、`--deploy-user`/`--memory-profile`/`--install-cron`/`--ufw-preserve-existing`）静态校验 | `bash -n deploy/bootstrap-vps.sh`（初轮已在本机运行 `--dry-run --skip-ufw`） | 静态校验（本次通过） | 通过 |
| 17 | 前端既有静态检查与单测无回归 | `cd apps/web && pnpm lint && pnpm format:check && pnpm typecheck && pnpm test`（17 文件 268 项） | 本机初轮实测 + PR CI `web` | 通过 |

## 2. Phase 1B 预发主机实机验证记录（2026-12-21，零 Cloudflare 依赖）

验证目标：脱敏后的 Linux `x86_64` 预发主机（2 vCPU / 约 2.4 GB RAM + Swap，Ubuntu 24.04 LTS，Docker Engine + Compose v2，存在同机原有服务；已停用闲置辅助服务以释放内存）。CR 修复后的脚本改动尚未再次部署到预发主机，将在 Phase 2 经 Owner 批准后统一应用并复验。

| # | 验收项（对应 Spec） | 实机验证方式与脱敏观测 | 实际验证环境 | 结果 |
| --- | --- | --- | --- | --- |
| 18 | 宿主机内存释放与 2.4 GB 精简资源预算 | 停用同机闲置服务后写入 `/opt/large-lunch/env/host.env`，仅启动 MySQL + Redis 内存余量充足、Swap 零增长；CR 已在 `deploy/profiles/host-2.4gb.env` 将 `REDIS_MAXMEMORY` 联动下调至 `64mb`（`< 128m`）。**完整六服务同启与迁移期内存预算尚未实测，留待首次全栈发布补证** | 预发主机实机（仅 MySQL+Redis） | 部分验证（全栈留待 Phase 2） |
| 19 | UFW 零公网业务端口（同时保留同机原有服务）与外部扫描 | 移除业务公网 TCP 规则，保留 SSH 与同机原有服务规则；外部 TCP 扫描 `80/443/3000/8080/8000/3306/6379` 全部不可达，同机原有服务保持正常 | 预发主机实机 | 通过 |
| 20 | 宿主机目录、网络、密钥权限与专用非 root 部署账号 | 创建专用非 root 部署账号（仅加入 `docker` 组、无 sudo、锁定密码）；`/opt/large-lunch/{env,backups,keys}` 权限 `700`，`env/*.env` 权限 `600`；外部网络 `large-lunch-edge` 创建且与已有网段无冲突（CR 已将上述步骤全部补入 `deploy/bootstrap-vps.sh`） | 预发主机实机 | 通过 |
| 21 | 实机最小权限 MySQL 账号与 Flyway V1–V12 独立迁移 | `mysql:8.4.13` + `redis:7.4.12`（`requirepass`）零端口健康运行；初版 `init-db-users.sh` 验权通过且一次性 `migration` 完成 V1–V12（CR 增强后的按表最小权限与 `llm_backup`/`llm_monitor` 账号待下轮高危审批后在预发主机同步执行） | 预发主机实机（初版） | 初版通过（CR 收紧版待复演） |
| 22 | 实机非对称加密备份、隔离恢复演练、私钥离机与每日 cron | 初版加密备份与 `--network none` 隔离恢复演练通过（Flyway V12 / 53 表 / RTO 约 20+ 秒），私钥已保存离线并从主机移除，每日定时任务已按非 root 账号实测通过（CR 已改为仅在离线工作站生成密钥对） | 预发主机实机（初版） | 初版通过 |
| 23 | 部署执行通道准备 | Owner 已于 2026-12-25 拍板采用「GitHub 托管 job + 受限 SSH 密钥部署」（主机 `authorized_keys` 强制 `command=` 加 `no-port-forwarding` 等限制，私钥存 `staging` environment secret，见 [ADR 0026](../adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md)）；**本单不实现**、不注册公开仓库自托管 Runner，`deploy.yml` 已加注释，通道实现列入第二阶段单（负责人：Gemini `-neon`） | 已拍板，待第二阶段实现 | Owner 已决定，实现列入第二阶段 |

## 3. Phase 2 待执行项（运维负责人：Gemini `-neon`；受限 SSH 部署通道 + Cloudflare / SMTP）

以下项严格遵循“未实机验证不标记完成”原则，由第二阶段运维负责人 **Gemini（`-neon`）** 在接入受限 SSH 部署通道与 Cloudflare / SMTP 后另开 Phase 2 单逐条补证：

| 阶段 | 待验收项 | 前置依赖 |
| --- | --- | --- |
| 部署通道实现（Phase 2 单） | 按 Owner 2026-12-25 拍板方案（[ADR 0026](../adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md)）改造 `deploy.yml` 为 GitHub 托管 `ubuntu-latest` job 通过受限 SSH 密钥部署：创建受保护 `staging` environment（限 `main` + Owner 人工审批）并写入 SSH 私钥 secret；预发主机 `authorized_keys` 配置 `command=` 与 `no-port-forwarding,no-X11-forwarding,no-agent-forwarding,no-pty`；公开仓库不注册自托管 Runner | 仓库管理权限与主机 SSH 公钥配置 |
| Phase 2（Cloudflare + SMTP + 全栈发布） | GitHub Repository Variables 设 `STAGING_TURNSTILE_SITE_KEY`；预发主机先跑 `bootstrap-vps.sh --skip-ufw` 补齐 `backup-db.env`/`monitor-db.env` 并更新 `host.env`（`REDIS_MAXMEMORY=64mb`），再经 Owner 批准执行 `init-db-users.sh --phase post-migrate`；填入 `api.env` 真实配置、`tunnel.env` 与 `STAGING_PUBLIC_HEALTH_URL`；实跑不可变 `releases/` 原子切换、完整回滚、强制外部 HTTPS Tunnel 冒烟与 2.4 GB 全栈负载及迁移期内存验收 | 部署通道、Cloudflare、域名、SMTP |
| Phase 2（边缘与受控认证验收） | 真实 HTTPS 域名经 Cloudflare Edge → Tunnel（`172.30.84.2`）→ Nginx → Java → FastAPI 验证：`Secure` Cookie、受控真实发码注册/登录、live Turnstile 失败/重放/不可用 fail closed、SSE 15s heartbeat 保活、无 HTML Managed Challenge、浏览器多 tab Web Locks 并发续期与控制台零 CSP 违规、同网伪造 `CF-Connecting-IP` 负向测试 | 同上 |
| Phase 2（R2 备份与巡检） | 开通 `llm-staging-backups` 桶（备份前缀 `mysql/` 与审计前缀 `audit/` 分离），主机配置 `rclone` 与 `R2_REMOTE`，完成一次从 R2 拉取密文并用离线私钥在 tmpfs 隔离容器恢复与重放验证的演练记录；配置 `health-monitor.sh` cron 与告警 webhook 实发验证 | Cloudflare R2 |
| 独立合规门禁 | 真实菜单来源授权（D3）签字前仅保留合成样本与 `AI_PROVIDER=mock`；外部 LLM 仅在 D3 通过后于 `api.env` 与 `ai.env` 同步切换 `AI_PROVIDER` 并开启 `AI_ALLOW_EXTERNAL=true` 做受控 live smoke | Owner 决策 D3 |
