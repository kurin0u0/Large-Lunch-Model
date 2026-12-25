# LLD：全栈云部署与运维工程（Neon）

## 1. `apps/web/Dockerfile` 与构建守卫

- 构建阶段：`node:22.24.0-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400`，通过 `corepack prepare pnpm@10.28.0 --activate` 与 `pnpm install --frozen-lockfile` 锁定依赖。
- 构建参数：`PUBLIC_TURNSTILE_MODE` 默认 `live`，`PUBLIC_TURNSTILE_SITE_KEY` 默认空，`PUBLIC_API_MOCK` 硬编码 `false`。`RUN pnpm build && pnpm check:dist` 在未提供 site key 时由 `rsbuild.config.ts` 直接退出失败，且 `check:dist` 强制验证无 MSW worker、无 mock 标记、无内联 `<script>`、JS gzip ≤ 380 KB。
- 独立健康默认配置：构建阶段同时生成不依赖 `api` 上游的默认 `/etc/nginx/conf.d/default.conf`（含 `/healthz` 与 SPA 静态路由/安全头）及空映射 `/etc/nginx/snippets/llm-cors-origins.conf` 并复制进运行镜像，确保单独 `docker run` 镜像亦可正常启动并通过内置 `HEALTHCHECK`。
- 运行阶段：`nginxinc/nginx-unprivileged:1.30.6-alpine@sha256:f5116ed4606f3eb015dd4a8e28cb9b351476dc0ad4bc6e9f93b19cec130cdf03`，非 root（UID 101），监听 `8080`，并显式固定 `ENV TZ=UTC` 使 Nginx `$time_iso8601` 始终输出 UTC。

## 2. 统一 Nginx 路由、缓冲与日志设计（`deploy/nginx.conf`）

| 路径匹配 | 行为与关键参数 |
| --- | --- |
| `= /healthz` | `200 text/plain "ok
"`，`access_log off`，不访问上游 |
| `~* ^/(internal(/\|$)\|actuator(/\|$)\|swagger-ui\|v3/api-docs\|doc\.html($\|/)\|mockserviceworker\.js($\|/))` | 不区分大小写直接 `404`（覆盖 `/swagger-ui.html`、`/v3/api-docs.yaml`、`/v3/api-docs.json` 等全部扩展名变体） |
| `= /api/v1/recommendations/stream` | `client_max_body_size 40k`、`client_body_buffer_size 40k`、`proxy_buffering off`、`proxy_cache off`、`proxy_read_timeout 120s`、`proxy_send_timeout 120s`、`proxy_next_upstream off`、`add_header X-Accel-Buffering "no" always` |
| `^~ /api/v1/auth/` | `client_max_body_size 16k`、`proxy_read_timeout 30s`、`proxy_buffering off`、完整透传 `Host`/`Origin`/`Referer`/`Cookie`/`Set-Cookie` |
| `^~ /api/v1/` | `client_max_body_size 600k`、`proxy_read_timeout 120s`、`proxy_next_upstream off` |
| `^~ /static/` | include `llm-security-headers.conf` + `Cache-Control: public, max-age=31536000, immutable` + `try_files $uri =404` |
| `^~ /persona/` | include `llm-security-headers.conf` + `Cache-Control: public, max-age=86400` + `try_files $uri =404` |
| `= /theme-init.js`、`/` | include `llm-security-headers.conf` + `Cache-Control: no-cache`；`/` 回落 `/index.html` |
| `@request_too_large` | 返回与 Java `ApiResult` 对齐的 `413 application/json`：`{"code":"REQUEST_TOO_LARGE","biz_code":"A0100","message":"Request body too large","data":null,"request_id":"$lunch_effective_request_id","retryable":false,"timestamp":"$time_iso8601"}`，并附 `X-Request-Id: $lunch_effective_request_id`、`Vary: Origin` 及经 `llm-cors-origins.conf` 校验的条件 CORS 头；`$lunch_effective_request_id` 经 `[A-Za-z0-9._-]{1,64}` 白名单校验与转发给后端的 `$lunch_request_id` 一致；容器 `TZ=UTC` 下 `$time_iso8601` 为秒级 `+00:00`（与 Java `Instant` 小数秒 `Z` 的差异已记入 API 文档） |

- **可信客户端 IP**：staging 用 `geo $remote_addr $is_trusted_tunnel` 仅信任 `172.30.84.2/32`（`cloudflared`），非该来源请求忽略 `CF-Connecting-IP` 回落 `$remote_addr`；local 恒为 `0` 回落 `$remote_addr`。
- **条件 GET 与调用方追踪保护**：通过独立 `$has_caller_request_id` 映射区分“未传头”与“传入非法非空 ID”——公开目录 GET（`/api/v1/(taxonomy|restaurants|menu-items)`）仅在未携带 `X-Request-Id` 时置空以启用 `ETag` / `304`；传入合法 ID 时原样透传，传入非法非空 ID 时转发边缘生成的安全 `$request_id`，两种带头场景均使 `CatalogCacheAdvice` 保持 `private, no-store`。
- **访问日志与错误日志边界**：`lunch_json` 访问日志仅输出 `ts`/`request_id`/`method`/`uri`（无 query）/`status`/`bytes`/`request_time`/`upstream_status`/`upstream_time`，严禁输出客户端 IP、Cookie 或 `Authorization`；`error_log` 设为 `/dev/stderr crit`（抑制 Nginx 客户端错误日志里原生的 `client:` 地址与含 query 的原始请求行，同时保留 `crit`/`alert`/`emerg` 级致命故障输出，所有 4xx/5xx HTTP 状态与 `upstream_status`/`upstream_time` 均已由脱敏 `lunch_json` 完整记录，保留 502/504 上游故障排障线索）。

## 3. Staging Compose 约束与内存预算模板（`deploy/compose.staging.yaml`）

默认预算（`deploy/profiles/host-4gb.env`）与精简预算（`deploy/profiles/host-2.4gb.env`）均由 `scripts/ops/check-staging-config.py` 与 `deploy/staging.sh` 强制校验 `REDIS_MAXMEMORY <= REDIS_MEM_LIMIT - 32 MiB`：

| 服务 | 固定镜像 / Digest | 4 GB 默认 / 2.4 GB 精简 | 安全加固 | 环境文件 |
| --- | --- | --- | --- | --- |
| `mysql` | `mysql:8.4.13@sha256:2eefa3...` | `1024m (BP 384M)` / `512m (BP 192M)` | `no-new-privileges`, `storage` 内网, `stop_grace_period: 60s` | `mysql.env` |
| `redis` | `redis:7.4.12-alpine@sha256:7f7d30...` | `256m (max 192mb)` / `128m (max 64mb)` | `umask 077` 写 `/tmp/redis.conf` 启 `requirepass`（零 argv 密码）, `noeviction`, `REDISCLI_AUTH` 探活 | `redis.env` |
| `migration` | `${API_IMAGE:?}`（profile `migration`） | `512m` | `cap_drop: [ALL]`, `read_only: true`, `tmpfs /tmp` | `migration.env` |
| `api` | `${API_IMAGE:?}` | `1024m` / `512m` | `cap_drop: [ALL]`, `read_only: true`, `tmpfs /tmp:64m`, `stop_grace_period: 35s` | `api.env` |
| `ai` | `${AI_IMAGE:?}` | `512m` / `256m` | `cap_drop: [ALL]`, `read_only: true`, `tmpfs /tmp:32m`, `stop_grace_period: 30s` | `ai.env` |
| `web` | `${WEB_IMAGE:?}`（alias `nginx`） | `192m` / `96m` | 非 root UID 101, `cap_drop: [ALL]`, `read_only: true`, 仅 `proxy`+`ingress` 内网 | 无密钥 |
| `cloudflared` | `cloudflare/cloudflared:2026.12.2@sha256:1984c6...`（profile `tunnel`） | `128m` / `96m` | `cap_drop: [ALL]`, `read_only: true`, `edge`+`ingress(172.30.84.2)` | `tunnel.env` |

## 4. 脚本逻辑与安全边界

0. **受管 `.env` 严格语法、唯一 Flyway 查询来源与固定数据库端口**：
   - [scripts/ops/env_file.py](../../scripts/ops/env_file.py) 以原始字节 `read_bytes()` 严格 UTF-8 解码、仅按 LF（`\n`）拆行统一约束全部受管 `.env` 文件语法：仅允许 `KEY=VALUE`、注释与空行，拒绝引号（仅对 `OPENAI_MODEL_ALLOWLIST` 的非引号包裹合法 JSON 字符串数组 `[...]` 例外）、`$` 展开、反引号、反斜杠 `\`（防止与 MySQL 字符串字面量转义不一致）、行内注释（空白后紧跟 `#`）、`export` 前缀、CR/NUL、除制表符外的全部控制字符（含 `\v`/`\f`/DEL/C1 含 U+0085）与 Unicode 行分隔符（U+2028/U+2029）、首尾空白与重复 key，错误输出绝不回显原始值。
   - **既有预发主机安全升级顺序（与 [backend-delivery.md](../05-delivery/backend-delivery.md) 一致）**：1）在独立候选目录准备同一 SHA 检出，不动线上检出与 cron；2）从候选检出跑 `env_file.py check /opt/large-lunch/env/*.env` 预检；3）从候选检出跑 `bootstrap-vps.sh --skip-ufw ...` 补齐 `backup-db.env`/`monitor-db.env`（旧备份脚本不读，不影响现行 cron）；4）经 Owner 批准从候选检出跑 `init-db-users.sh --phase post-migrate`；5）从候选检出手动跑一次新版备份与巡检确认均成功；6）最后一次性切换线上检出与 cron；若第 5 或 6 步失败，保持或切回原旧检出目录与旧 cron 即可退回旧入口。
   - [deploy/sql/flyway-latest-version.sql](../../deploy/sql/flyway-latest-version.sql) 是规范 Flyway 最新版本查询的唯一事实来源，所有脚本均固定读取该相对路径，禁止 `FLYWAY_VERSION_SQL_FILE` 环境变量覆盖；`deploy/compose.staging.yaml` 在 `migration` 与 `api` 的 `environment` 固定 `DB_PORT: "3306"` 且校验器拒绝非 `3306` 端口。
1. **`deploy/db-app-grants.json`、`deploy/verify_db_grants.py` 与 `deploy/init-db-users.sh`**：`deploy/db-app-grants.json` 是 `llm_app` 按表授权（18 张业务表，`security_audit` 仅 `INSERT`，`catalog_audit`/`ai_reconciliation` 仅 `SELECT, INSERT`，仅 3 张表允许 `DELETE`）与排除表（34 张 V1–V4 离线表）的单一事实来源；CI（`mysql-migrations` + `scripts/ops/check-staging-config.py --live-tables-file`）同时对照有序 DDL 解析器（已排除 `RENAME COLUMN`/`RENAME INDEX`/`RENAME KEY`）与 MySQL 实际 `information_schema.TABLES` 核验覆盖无遗漏。`deploy/init-db-users.sh` 默认强制要求 `backup-db.env` 与 `monitor-db.env` 存在，校验 `.env` 权限（`600`/`400`）、属主 UID 与严格语法，并在变更权限前核查迁移就绪度：
   - **全新空库严格前提（`0` 张基础表）**：只要目标库存在任意 `BASE TABLE`（含离线排除表），`--phase pre-migrate` 即以专用退出码 `10` 与 `REFUSED_PRE_MIGRATE_ALREADY_INITIALIZED` 拒绝且不改权限；`--phase auto` 对非空且无完整迁移记录的库亦拒绝执行。
   - **先补后撤差量授权与动态权限/Role 治理**：通过 `mysql -N -B -r`（`--raw`）读取 `USER_PRIVILEGES`/`SCHEMA_PRIVILEGES`/`TABLE_PRIVILEGES`/`COLUMN_PRIVILEGES` 及 `mysql.global_grants`/`mysql.role_edges`/`mysql.default_roles`；先补齐缺失权限，再定向撤销受管账号的任意 role（`SET DEFAULT ROLE NONE` + `REVOKE <role>`）、多余列/表/库/全局权限与 `GRANT OPTION`（动态权限如 `SHOW_ROUTINE` 出现 `WITH GRANT OPTION` 漂移时经 `REVOKE`+`GRANT` 纠正）。MySQL 授权语句无事务原子性，中途失败打印实际 `SHOW GRANTS` 与恢复步骤。
   - **共享精确验权（[deploy/verify_db_grants.py](../../deploy/verify_db_grants.py)）**：`init-db-users.sh` 对全部 4 账号复核与 `deploy/staging.sh` 发布前验权调用同一份脚本，同时核对账号自查视角与 root 视角，严格要求 `CURRENT_USER() == user@%`、全局/动态（逐项含 `WITH_GRANT_OPTION='N'`）/库/表/列（必须为空）权限精确相等、`mysql.role_edges`/`mysql.default_roles` 为空，并从 root 视角核对 `mysql.user` 中 4 个受管用户名仅含 `%` 且无空用户名匿名账号（违规写出 `user@host`）。
   - **CI 专用测试门禁（`--ci-test-mode`）**：`init-db-users.sh`、`backup-mysql.sh` 与 `restore-drill.sh` 的测试环境变量（`INIT_DB_DIRECT_MYSQL_*`/`INIT_DB_TEST_*`/`BACKUP_TEST_*`/`BACKUP_DIRECT_MYSQL_*`/`RESTORE_DRILL_DIRECT_MYSQL_*`）及 `--verify-existing-db` 仅在命令行显式传入 `--ci-test-mode` 时生效；未传参数设变量一律报错并以 `2` 退出；cron、`bootstrap-vps.sh` 与 `staging.sh` 永不传该参数。
   - **非破坏性跨库通配符探测与严格清理**：从 30 个候选名中取首个 `SCHEMATA` 不存在的库名，不带 `IF NOT EXISTS` 建库成功后再登记 `CREATED_PROBE_DB`；清理失败不吞错，打印明确告警并以非 0 退出。
2. **`deploy/bootstrap-vps.sh`**：支持 `--dry-run` / `--skip-ufw` / `--ufw-preserve-existing` / `--ssh-port` / `--deploy-user` / `--memory-profile <4gb|2.4gb>` / `--backup-public-key <path>` / `--install-cron`。所有生成值满足 `env_file.py` 严格语法，保留既有 `.env` 时先过严格语法与跨文件一致性校验；私钥仅离线生成（`scripts/backup/generate-backup-keypair.sh`）。
3. **`scripts/backup/backup-mysql.sh`、`scripts/ops/backup_config.sh` 与 `scripts/backup/verify_backup_artifact.py`**：通过共享 `scripts/ops/backup_config.sh` 统一加载 `backup.env`（严格保持「进程环境变量 > `backup.env` > 默认值」优先级，且强制 `BACKUP_DIR` 为绝对路径），支持 `--run-id <id>` 将本次运行随机 ID 写入 `latest-*-success.json` 与 `.meta.json`；`staging.sh` 在部署前备份后、迁移前必须调用 `verify_backup_artifact.py` 核验 `run_id`、归档/`.sha256`/`.meta.json` 存在性、checksum 及 `database` 一致性。定时备份（`mysql`）与部署前备份（`pre`）状态/成功标记分离；`db-ops.lock` 下生成随机后缀唯一归档名与 `mktemp` 临时文件；空库模式仅在业务表数为 `0` 时生效；`capture_snapshot_json` 逐条显式 `|| return 1` 并核对 `source_policy` 行数，输出 `manifest_version: 2`。所有测试开关须显式传 `--ci-test-mode`。
4. **`scripts/backup/restore-drill.sh`**：强制校验归档 → `.sha256` → `.meta.json` 强绑定与 `manifest_version: 2` 全字段（含 `archive`/`sha256` 严格格式与 `database` 类型/格式/来源库核对；隔离恢复模式支持 `--expected-source-db <name>`）；无 manifest 时直接拒绝 `--require-consistent-snapshot` 并在输出 PASS 前再次核验。直连核验模式（须 `--ci-test-mode` + `RESTORE_DRILL_DIRECT_MYSQL_HOST` + `--verify-existing-db`，禁止 replay 与 SQL 覆盖）固定输出 `db_only`（及 `db_only_*` 降级等级），永不输出 `full`。
5. **`scripts/ops/health-monitor.sh`**：经 `release_manager.py resolve-compose` 严格解析有效 `current`（与 `init-db-users.sh`/`backup-mysql.sh` 共用）；经 `scripts/ops/backup_config.sh` 以与 `backup-mysql.sh` 相同的优先级加载绝对路径 `BACKUP_DIR` 与 `R2_REMOTE`；核查 `.deploy-in-progress` 超时与 `.promotion-recovery-needed` 告警、定时备份状态/强绑定 checksum/manifest（拒绝 `empty_db_mode=true`）与 R2 状态；以 `llm_monitor` 统计 `reconcile=TRUE` 与超时租约。
6. **`deploy/staging.sh`、`deploy/release_manager.py` 与 `scripts/ops/validate_staging_env.py`**：持 `deploy.lock`；所有受管 `.env` 先过权限/属主与 `env_file.py` 严格语法校验；`validate_staging_env.py` 补齐 Java `java.net.URI` 末段字母开头 hostname 规则（共享 fixture `deploy/fixtures/staging-origin-hostname-cases.json`）且全部报错仅含变量名/序号/原因绝不回显原值；迁移前在 `db-ops.lock` 下以 `migration.env` 凭据验证 `SELECT DATABASE()`；迁移后调用共享 `deploy/verify_db_grants.py` 核验 `llm_app`。目录与符号链接由 [deploy/release_manager.py](../../deploy/release_manager.py) 统一管理：
   - **入口测试变量拒检与 rollout 前预检**：通过可 `source` 的 [deploy/staging_runtime.sh](../../deploy/staging_runtime.sh) 在首条 `docker` 命令前拒绝所有测试环境变量；`preflight` 拒绝未解决的 `.promotion-recovery-needed`，校验 `current`/`previous` 合法性，并在发现残留 `.deploy-in-progress` 时告警、对非 `current` 候选目录原位写 `.failed-release` 后删除标记继续部署。
   - **信号中断回滚、持久进行中标记与晋升提交点对账**：rollout 前写入 `staging/.deploy-in-progress`（晋升或回滚成功后清除）；`INT`/`TERM`/`HUP`/`PIPE` 经 `128+sig` 触发 EXIT trap 仅执行一次回滚，若信号落在晋升阶段（`PROMOTION_STARTED=true`）则与主流程共用 `run_reconcile_promotion` 先调用 `reconcile-promotion` 对账提交点（`promoted` 跳过回滚并清进行中标记、`not_promoted` 回滚一次、对账失败不回滚并留存进行中标记交人工修复）。全部回滚路径（主流程与信号/EXIT trap）均在 `attempt_rollback_once` 产生任何输出前将 stdout/stderr 单次重定向至宿主机日志 `$LUNCH_ROOT/logs/deploy-rollback.log`（默认 `/opt/large-lunch/logs/deploy-rollback.log`），防止断线 SIGPIPE/EIO 打断回滚；回滚详细输出因此写在该宿主机日志中而不再出现在部署 job 屏幕上。`promote` 返回非 0 时先调用 `reconcile-promotion` 判断提交点（`current` 已指向候选版则按已晋升处理，否则恢复并重读核对双链后走回滚；恢复失败保留双异常、写 `.promotion-recovery-needed` 并以退出码 `6` 报错）。
   - **失败目录处理、按发布先后保护与严格清理**：`handle_failed_candidate` 强制校验路径在 `releases/rel-*` 内；rollout 前失败删除；回滚成功改名为 `failed-rel-*`；未恢复或无上一版原位写 `.failed-release` 与 `.last-unrecovered-failed`。任何晚于 `current`（或无 `current` 时的全部）的原位失败目录以及 `.promotion-recovery-needed` 涉事目录均受保护；仅当更新版本晋升为 `current` 后才清除保护指针；清理禁用 `ignore_errors`，报告实际删除错误并仅确认目录已消失后计入已删除列表。
7. **第二阶段部署执行通道设计（Owner 2026-12-25 拍板；本单不实现，列入第二阶段单，负责人：Gemini `-neon`）**：第二阶段将 `.github/workflows/deploy.yml` 的 `deploy` job 切换为 GitHub 托管 `ubuntu-latest` + 受保护 `staging` environment（限 `main` + Owner 人工审批），部署用 SSH 私钥存放在 `staging` environment secret；预发主机部署账号 `~/.ssh/authorized_keys` 对该公钥配置 `command="/opt/large-lunch/bin/run-deploy.sh",no-port-forwarding,no-X11-forwarding,no-agent-forwarding,no-pty`，包装脚本仅接受并校验三个 `ghcr.io/...@sha256:` digest 后调用 `deploy/staging.sh`（公开仓库严禁注册自托管 Runner，详见 [ADR 0026](../adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md)）。

## 5. 旧版环境升级与卷/代理迁移说明

本节适用于从旧版后端 `deploy/compose.staging.yaml`（纯 API `nginx` 服务、Compose 默认卷名 `${COMPOSE_PROJECT}_mysql-data` / `_redis-data`、旧版 `last-good` / `last-good-config/`）升级到本版的环境；新建或已按本版初始化的预发主机直接满足新结构，无需执行本节迁移。`deploy/staging.sh` 会在检测到旧 MySQL/Redis 卷（仅旧卷存在，或新旧两卷并存且未显式确认）、遗留 `nginx` 容器，或未迁移的旧 `last-good`/`last-good-config` 时主动中止，避免空卷启动、固定 IP 冲突或不完整回滚。

1. **停流量并备份旧库**：使用旧版 Compose 对 `${COMPOSE_PROJECT}_mysql-data` 执行一次经 `.sha256` 与 `.meta.json` 校验的加密备份，并核对当前 Flyway 版本与核心表行数。
2. **迁移 MySQL 与 Redis 数据卷（经 Owner 批准后执行）**：创建目标卷 `${LUNCH_ENV_NAME:-llm-staging}-mysql-data` 与 `${LUNCH_ENV_NAME:-llm-staging}-redis-data`，停旧版 `api`/`ai`/`nginx`/`mysql`/`redis`，通过只读挂载旧卷的临时容器将旧 MySQL 与 Redis（AOF）卷数据分别复制到新卷（或启动新卷 MySQL 后从加密备份恢复并核对表数、active release 与行数）。验证目标卷数据完整后，归档并移除旧卷（若短期需并存留底，须核验新卷数据后显式设置 `ALLOW_LEGACY_MYSQL_VOLUME_COEXIST=true` / `ALLOW_LEGACY_REDIS_VOLUME_COEXIST=true`）。
3. **移除旧版 `nginx` 容器以释放 `172.30.83.2`**：执行 `docker compose -p large-lunch-staging rm -sf nginx`，确认同 project 内无遗留 `nginx` 容器。
4. **迁移发布记录至不可变 `releases/` 目录**：将旧版 `/opt/large-lunch/staging/last-good` 与 `last-good-config/` 归档移出（如移至 `/opt/large-lunch/staging/legacy-archive/`）；首次通过 `deploy/staging.sh` 发布成功后将自动创建完整的 `releases/rel-...` 目录并原子指向 `current`（后续发布自动保留 `previous`）。若升级中途失败，可切回归档的旧版 `compose.staging.yaml`、旧 `last-good` 与旧卷恢复。
