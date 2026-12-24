# AC：全栈云部署与运维工程（Neon）

验证环境：本机 macOS（Docker 29.8.1 arm64、Docker Compose v5.5.1、Node 25.7、pnpm 12.29、Python 3.13、`rhysd/actionlint:1.7.9`）。命令均在仓库根目录执行。

## 1. Phase 1 已验收项（零 Cloudflare 依赖，实测通过）

| # | 验收项（对应 Spec） | 验证方式 | 类别 | 结果 |
| --- | --- | --- | --- | --- |
| 1 | `apps/web/Dockerfile` 缺 live Turnstile site key 时构建失败（ADR 0020） | `docker build apps/web`（未传 `PUBLIC_TURNSTILE_SITE_KEY`），校验非零退出且日志提示 `PUBLIC_TURNSTILE_SITE_KEY` | 自动 | 通过 |
| 2 | 生产模式 `apps/web/Dockerfile` 构建并通过 `pnpm check:dist`（无 MSW、无 mock、无内联脚本、JS gzip ≤ 380 KB） | `docker build --build-arg PUBLIC_TURNSTILE_MODE=live --build-arg PUBLIC_TURNSTILE_SITE_KEY=1x00000000000000000000AA apps/web` | 自动 | 通过 |
| 3 | `deploy/nginx.conf` 与 `deploy/nginx.local.conf` 语法与安全头 include 正确 | 在 `web` 镜像内执行 `nginx -t`（`--add-host api:127.0.0.1`） | 自动 | 通过 |
| 4 | `deploy/compose.staging.yaml`（含 `migration` 与 `tunnel` profile）配置合法、零宿主机端口映射、镜像均固定多架构 digest | `API_IMAGE=local/api AI_IMAGE=local/ai WEB_IMAGE=local/web docker compose -f deploy/compose.staging.yaml --profile migration --profile tunnel config --no-env-resolution --quiet` | 自动 | 通过 |
| 5 | 全部 Shell 脚本与 Python 脚本语法无误；`deploy.yml` 通过 `actionlint` | `bash -n deploy/*.sh scripts/*.sh scripts/*/*.sh`、`py_compile scripts/fullstack-e2e.py`、`rhysd/actionlint:1.7.9` | 自动 | 通过 |
| 6 | 最小权限 MySQL 账号初始化（`llm_migrator` DDL、`llm_app` 仅 DML，均 `REQUIRE SSL`）与 Flyway V1–V12 独立迁移 | `scripts/verify-fullstack.sh` 步骤 5–6：实测 `llm_app` `--ssl-mode=REQUIRED` `SELECT 1` 通过且 `CREATE TABLE` 被拒，`llm_migrator` 迁移成功 | 自动 | 通过 |
| 7 | 业务容器（`api`、`ai`、`web`）均在非 root、`read_only: true`、`cap_drop: [ALL]` 与带 `requirepass` 的 Redis 7.4.12 下健康启动 | `scripts/verify-fullstack.sh` 步骤 7：全部 6 容器 `Healthy` | 自动 | 通过 |
| 8 | 统一 Nginx：SPA 路由（`/`、`/search`、`/chat`）、`/healthz`、`/theme-init.js`、`/static/*` 长缓存、`/persona/*` 缓存、完整 CSP 与安全头、隐藏版本号 | `scripts/fullstack-e2e.py` `[1/6]` | 自动 | 通过 |
| 9 | 内部与敏感路径大小写不敏感 404 屏蔽（`/internal/v1/agents`、`/INTERNAL/v1/agents`、`/actuator/health`、`/Actuator/health`、`/swagger-ui/index.html`、`/Swagger-UI/index.html`、`/v3/api-docs`、`/V3/API-DOCS`、`/doc.html`、`/mockServiceWorker.js`） | `scripts/fullstack-e2e.py` `[1/6]` | 自动 | 通过 |
| 10 | 公开目录接口免 Bearer 访问且经 Nginx 保留条件 GET 缓存（ADR 0004） | `scripts/fullstack-e2e.py` `[2/6]`：`GET /api/v1/restaurants` 返回弱 `ETag`，带 `If-None-Match` 返回 `304 Not Modified` | 自动 | 通过 |
| 11 | 真实 Spring Boot 认证全链路（Mailpit 真实收 6 位码注册 → 登录 → `HttpOnly; SameSite=Lax; Path=/api/v1/auth` Cookie → 越权调 admin 返回 403 → 非法 Origin 刷新返回 403 → 正常轮换 → 15s 宽限 `401 REFRESH_RETRY` → 退出立即失效 → 停 Redis 后仍回查 MySQL 拒绝旧 Token → 找回密码全端下线） | `scripts/fullstack-e2e.py` `[3/6]` | 自动 | 通过 |
| 12 | 真实 Nginx → Java → FastAPI SSE 推荐链路、413 限长（35 KiB Java JSON 413 + 50 KiB Nginx JSON 413）、幂等 replay 不扣额度、同 key 异内容 `409 IDEMPOTENCY_CONFLICT`、`GET /recommendations/{id}` 断线恢复、空候选 0 扣费 | `scripts/fullstack-e2e.py` `[4/6]` | 自动 | 通过 |
| 13 | Nginx 结构化 JSON 日志脱敏（无原始 IP、无 query、无密码/验证码/Bearer/Refresh Cookie） | `scripts/fullstack-e2e.py` `[5/6]`（校验 50 条 JSON 日志） | 自动 | 通过 |
| 14 | 非对称公钥流式加密备份 + 零网络隔离恢复演练（含 `--replay-sql` 与 RTO 实测） | `scripts/verify-fullstack.sh` 步骤 9：`mysql-*.sql.gz.cms` + `.sha256` 校验通过，隔离容器恢复 Flyway V12 / 53 表、`replay_applied=true`、实测 **RTO = 6 秒** | 自动 | 通过 |
| 15 | 巡检脚本 `scripts/ops/health-monitor.sh` 正常与告警双路径验证 | `scripts/verify-fullstack.sh` 步骤 10：`MAX_DISK_USED_PCT=99` 返回 `status=OK`；`MAX_DISK_USED_PCT=1` 非零退出并输出 `disk_usage_high` | 自动 | 通过 |
| 16 | `deploy/bootstrap-vps.sh --dry-run` 审计模式无副作用运行 | `bash deploy/bootstrap-vps.sh --dry-run --skip-ufw` | 自动 | 通过 |
| 17 | 前端既有静态检查与单测无回归 | `cd apps/web && pnpm lint && pnpm format:check && pnpm typecheck && pnpm test`（17 文件 268 项全通过） | 自动 | 通过 |

## 2. Phase 1B 预发主机实机验证记录（2026-12-21，零 Cloudflare 依赖）

验证目标：脱敏后的 Linux `x86_64` 预发主机（2 vCPU / 约 2.4 GB RAM + Swap，Ubuntu 24.04 LTS，Docker Engine + Compose v2，存在同机原有服务；已停用闲置辅助服务以释放内存）。

| # | 验收项（对应 Spec） | 实机验证方式与脱敏观测 | 类别 | 结果 |
| --- | --- | --- | --- | --- |
| 18 | 宿主机内存释放与 2.4 GB 精简资源预算 | 停用同机闲置服务后写入 `/opt/large-lunch/env/host.env`（`MYSQL_MEM_LIMIT=512m`、`innodb_buffer_pool_size=192M`、`API=512m`、`AI=256m`、`REDIS=128m`、`WEB=96m`），启动 MySQL + Redis 后内存余量充足、Swap 零增长（注：完整六服务同启内存预算待首次全栈发布实测） | 预发主机实机（部分） | 部分验证 |
| 19 | UFW 零公网业务端口（同时保留同机原有服务）与外部扫描 | 移除业务公网端口规则，保留 SSH 与同机原有服务规则；外部 TCP 扫描 `80/443/3000/8080/8000/3306/6379` 全部不可达，同机原有服务保持正常 | 预发主机实机 | 通过 |
| 20 | 宿主机目录、网络、密钥权限与专用非 root 部署账号 | 创建专用非 root 部署账号（仅加入 `docker` 组、无 sudo、锁定密码）；`/opt/large-lunch/{env,backups,keys}` 权限 `700`，`env/*.env` 权限 `600`；外部网络 `large-lunch-edge` 创建且与已有网段无冲突 | 预发主机实机 | 通过 |
| 21 | 实机最小权限 MySQL 账号与 Flyway V1–V12 独立迁移 | `mysql:8.4.13` + `redis:7.4.12`（`requirepass`）零端口健康运行；`deploy/init-db-users.sh` 实测 `llm_app` `--ssl-mode=REQUIRED` `SELECT 1` 通过且 `CREATE TABLE` 被拒；一次性 `migration` 容器以 `llm_migrator` + `sslMode=REQUIRED` 完成 V1–V12 全部 12 条迁移 | 预发主机实机 | 通过 |
| 22 | 实机非对称加密备份、隔离恢复演练、私钥离机与每日 cron | `backup-mysql.sh` 生成加密备份与 `.sha256`；`restore-drill.sh` 在 `--network none` 临时容器校验通过（Flyway V12 / 53 表 / 实测 RTO 约 20+ 秒）；私钥已保存离线并从预发主机移除；已安装每日定时备份任务并实测非 root 无 sudo 执行通过 | 预发主机实机 | 通过 |
| 23 | 部署执行通道准备 | 部署执行方案待 Owner 拍板前不注册公开仓库自托管 Runner | 待决策 | 待 Owner 拍板 |

## 3. Phase 2 待执行项（需注册 Runner 及接入 Cloudflare / SMTP）

以下项严格遵循“未实机验证不标记完成”原则，待注册 Runner 与接入 Cloudflare / SMTP 后逐条补充实机证据：

| 阶段 | 待验收项 | 前置依赖 |
| --- | --- | --- |
| Phase 1B 收尾（零 Cloudflare） | 在 GitHub 仓库创建 `staging` environment（限 `main` + 人工审批），按 Owner 拍板后的安全部署通道完成发布接入（公开仓库拍板前不注册自托管 Runner） | Owner GitHub 仓库管理权限 |
| Phase 2（Cloudflare + SMTP） | GitHub 设 `STAGING_TURNSTILE_SITE_KEY`、`api.env` 填入 HTTPS `AUTH_ALLOWED_ORIGINS` / live `TURNSTILE_SECRET_KEY` / 真实 SMTP（SPF/DKIM/DMARC）、`tunnel.env` 启用 `cloudflared`（origin `http://nginx:8080`）、触发 `deploy.yml` 实跑三镜像发布与回滚 | Cloudflare 账号、域名、SMTP |
| Phase 2（边缘与浏览器） | 真实 HTTPS 域名经 Cloudflare Edge → Tunnel → Nginx → Java → FastAPI 验证 SSE 15s heartbeat 保活、无 HTML Managed Challenge、真实 Turnstile 失败/重放/不可用 fail closed、浏览器多 tab Web Locks 并发续期与控制台零 CSP 违规 | 同上 |
| Phase 2（R2 备份） | 开通 `llm-staging-backups`（及按需 `raw`/`assets`）R2 桶，VPS 安装 `rclone` 并配置 `R2_REMOTE`，完成一次从 R2 拉取密文、解密并在隔离容器恢复的演练记录；配置 `health-monitor.sh` cron 与告警 webhook 实发验证 | Cloudflare R2 |
| 独立合规门禁 | 真实菜单来源授权（D3）签字前仅保留合成样本与 `AI_PROVIDER=mock`；外部 LLM 仅在 D3 通过后开启 `AI_ALLOW_EXTERNAL=true` 并做受控 live smoke | Owner 决策 D3 |
