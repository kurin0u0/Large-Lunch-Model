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

0. **受管 `.env` 严格语法与唯一 Flyway 查询来源**：
   - [scripts/ops/env_file.py](../../scripts/ops/env_file.py) 统一约束全部受管 `.env` 文件语法：仅允许 `KEY=VALUE`、注释与空行，拒绝引号（仅对 `OPENAI_MODEL_ALLOWLIST` 的非引号包裹合法 JSON 字符串数组 `[...]` 例外，与 Docker Compose/Python/awk 解析一致）、`$` 展开、反引号、行内注释（空格或制表符后紧跟 `#`，与 Docker Compose 截断规则对齐；不含空白的 `abc#x` 仍允许）、`export` 前缀、CRLF/NUL、首尾空白与重复 key，错误输出绝不回显原始值；所有部署/备份/巡检/校验脚本在读取任何受管 `.env` 前一律先经该检查。**既有预发主机升级前置步骤**：在更新 VPS 上的部署/备份/巡检脚本之前，必须先对主机上全部既有受管 env 文件执行一遍 `python3 scripts/ops/env_file.py check <文件...>`（例如 `/opt/large-lunch/env/*.env`；仅报文件名、行号、key 与原因，不打印值），先把命中引号、`$`、`export`、重复 key 或行内注释的条目修正后再更新脚本，以免每日定时备份与下一次部署被严格校验拒绝。
   - [deploy/sql/flyway-latest-version.sql](../../deploy/sql/flyway-latest-version.sql) 是规范 Flyway 最新版本查询（按 `installed_rank DESC LIMIT 1`）的唯一事实来源，由 `init-db-users.sh`、`staging.sh`、`backup-mysql.sh`、`restore-drill.sh` 与 CI `mysql-migrations` 共同读取执行。
1. **`deploy/db-app-grants.json`、`deploy/verify_db_grants.py` 与 `deploy/init-db-users.sh`**：`deploy/db-app-grants.json` 是 `llm_app` 按表授权（18 张业务表，`security_audit` 仅 `INSERT`，`catalog_audit`/`ai_reconciliation` 仅 `SELECT, INSERT`，仅 3 张表允许 `DELETE`）与排除表（34 张 V1–V4 离线表）的单一事实来源；CI（`mysql-migrations` + `scripts/ops/check-staging-config.py --live-tables-file`）同时对照有序 DDL 解析器（已排除 `RENAME COLUMN`/`RENAME INDEX`/`RENAME KEY`）与 MySQL 实际 `information_schema.TABLES` 核验覆盖无遗漏。`deploy/init-db-users.sh` 默认强制要求 `backup-db.env` 与 `monitor-db.env` 存在，校验 `.env` 权限（`600`/`400`）、属主 UID 与严格语法，并在变更权限前核查迁移就绪度：
   - **全新空库严格前提（`0` 张基础表）**：只要目标库存在任意 `BASE TABLE`（含离线排除表），`--phase pre-migrate` 即以专用退出码 `10` 与 `REFUSED_PRE_MIGRATE_ALREADY_INITIALIZED` 拒绝且不改权限；`--phase auto` 对非空且无完整迁移记录的库亦拒绝执行。
   - **先补后撤差量授权与动态权限/Role 治理**：通过 `mysql -N -B -r`（`--raw`）读取 `USER_PRIVILEGES`/`SCHEMA_PRIVILEGES`/`TABLE_PRIVILEGES`/`COLUMN_PRIVILEGES` 及 `mysql.global_grants`/`mysql.role_edges`/`mysql.default_roles`；先补齐缺失权限，再定向撤销受管账号的任意 role（`SET DEFAULT ROLE NONE` + `REVOKE <role>`）、多余列/表/库/全局权限与 `GRANT OPTION`（动态权限如 `SHOW_ROUTINE` 出现 `WITH GRANT OPTION` 漂移时经 `REVOKE`+`GRANT` 纠正）。MySQL 授权语句无事务原子性，中途失败打印实际 `SHOW GRANTS` 与恢复步骤。
   - **共享精确验权（[deploy/verify_db_grants.py](../../deploy/verify_db_grants.py)）**：`init-db-users.sh` 对全部 4 账号复核与 `deploy/staging.sh` 发布前验权调用同一份脚本，同时核对账号自查视角与 root 视角，严格要求 `CURRENT_USER() == user@%`、全局/动态（逐项含 `WITH_GRANT_OPTION='N'`）/库/表/列（必须为空）权限精确相等且 `mysql.role_edges` 与 `mysql.default_roles` 为空。
   - **CI 专用直连测试模式**：仅在显式设置 `INIT_DB_DIRECT_MYSQL_HOST`（及可选端口）时启用，密码仅走 `MYSQL_PWD` 并打印 NOTICE；宿主机运维一律走默认 Docker Compose 模式。
   - **非破坏性跨库通配符探测与严格清理**：从 30 个候选名中取首个 `SCHEMATA` 不存在的库名，不带 `IF NOT EXISTS` 建库成功后再登记 `CREATED_PROBE_DB`；清理失败不吞错，打印明确告警并以非 0 退出。
2. **`deploy/bootstrap-vps.sh`**：支持 `--dry-run` / `--skip-ufw` / `--ufw-preserve-existing` / `--ssh-port` / `--deploy-user` / `--memory-profile <4gb|2.4gb>` / `--backup-public-key <path>` / `--install-cron`。所有生成值满足 `env_file.py` 严格语法，保留既有 `.env` 时先过严格语法与跨文件一致性校验；私钥仅离线生成（`scripts/backup/generate-backup-keypair.sh`）。
3. **`scripts/backup/backup-mysql.sh`**：入口尽早注册 EXIT trap，仅先初始化 trap 所需状态，**加载 `backup.env` 后再补默认值**，严格保持「进程环境变量 > `backup.env` > 默认值」优先级（提供 `BACKUP_TEST_PRINT_EFFECTIVE_CONFIG=true` 白名单打印开关用于 CI 回归）。定时备份（`mysql`）与部署前备份（`pre`）状态/成功标记分离；在独立 `db-ops.lock` 下生成带随机后缀的唯一归档名与 `mktemp` 临时文件防并发撞名，验证 `SELECT DATABASE()`，且仅当实际业务表数为 `0` 时允许 `BACKUP_ALLOW_EMPTY_DB=true`。`capture_snapshot_json` 每条查询显式 `|| return 1` 并核对 `source_policy` 行数等于 `COUNT(*)`；通过显式 `active_release_id IS NULL` 标记避免与业务 `release_id='NONE'` 冲突，输出 `manifest_version: 2`（无发布时 `active_release_id` 与 `active_release` 均为 JSON `null`）。另提供仅限 CI/测试的直连快照模式（`BACKUP_DIRECT_MYSQL_HOST` + `BACKUP_TEST_EMIT_SNAPSHOT_ONLY=true`）。
4. **`scripts/backup/restore-drill.sh`**：强制校验归档 → `.sha256` → `.meta.json` 强绑定，默认要求 `manifest_version: 2` 全字段与类型合法（旧版 v1 需显式 `--allow-legacy-manifest`），输出报告区分 `verification_level`（`full` / `degraded_inconsistent_snapshot` / `degraded_legacy_manifest`）并使用 JSON `null` 表示无 active release。账本孤儿 SQL 以 `a.id = rec.request_id` 关联 `ai_request`，覆盖空账本、有记录账本、active release 一致性、`source_policy_digest` 与成对 `--replay-sql` + `--replay-verify-sql`。新增仅限 CI/测试的直连核验模式（`RESTORE_DRILL_DIRECT_MYSQL_HOST` + `--verify-existing-db`，密码仅走 `MYSQL_PWD`；只读核对，显式禁止 `--replay-sql`/`--replay-verify-sql`，命中即退出码 `2`）使 CI 直接执行脚本同一份完整性 SQL 与 manifest v2 比对。
5. **`scripts/ops/health-monitor.sh`**：自动解析有效 `staging/current/compose.staging.yaml`（忽略带 `.failed-release` 的目录）；经 `env_file.py` 读取配置；核查定时备份状态/成功标记、强绑定 `.sha256`/`.meta.json`、拒绝 `empty_db_mode=true`（`encrypted_backup_empty_db_mode`）及 R2 上传状态；以 `llm_monitor` 统计 `reconcile=TRUE` 与超时租约。
6. **`deploy/staging.sh`、`deploy/release_manager.py` 与 `scripts/ops/validate_staging_env.py`**：持 `deploy.lock`；所有受管 `.env` 先过权限/属主与 `env_file.py` 严格语法校验；`validate_staging_env.py` 补齐 Java `java.net.URI` 末段字母开头 hostname 规则（共享 fixture `deploy/fixtures/staging-origin-hostname-cases.json`）且全部报错仅含变量名/序号/原因绝不回显原值；迁移前在 `db-ops.lock` 下以 `migration.env` 凭据验证 `SELECT DATABASE()`；迁移后调用共享 `deploy/verify_db_grants.py` 核验 `llm_app`。目录与符号链接由 [deploy/release_manager.py](../../deploy/release_manager.py) 统一管理：
   - **rollout 前预检**：校验 `current` 与 `previous` 要么不存在，要么是指向正常无失败标记 `rel-*` 目录的符号链接，不满足即在修改任何状态前中止。
   - **统一 rollout + 晋升回滚**：rollout 或晋升任一步失败均触发完整回滚（晋升若改完 `previous` 后切 `current` 失败先恢复 `previous`）。
   - **失败目录处理与安全清理**：`handle_failed_candidate` 在删除、改名或写标记前先强制校验 `candidate_dir.resolve().parent == (staging_dir / "releases").resolve()` 且目录名以 `rel-` 开头（不满足即抛 `ReleaseError` 且不删不改）；rollout 前失败直接删除候选目录；rollout 后失败且**回滚成功**（容器已切回上一版）才改名为 `failed-rel-*` 留存最近 2 个；无上一版或**回滚失败**时候选目录留在原路径并写入 `.failed-release` 标记与 `.last-unrecovered-failed` 保护指针，确保运行中容器的 bind mount 不失效；`validate_release_dir`/`preflight`/加载配置均拒绝带 `.failed-release` 或 `failed-rel-*` 的目录；任何清理绝不移动或删除 `current`、`previous` 及未恢复失败目录。
7. **第二阶段部署执行通道设计（Owner 2026-12-25 拍板；本单不实现，列入第二阶段单，负责人：Gemini `-neon`）**：第二阶段将 `.github/workflows/deploy.yml` 的 `deploy` job 切换为 GitHub 托管 `ubuntu-latest` + 受保护 `staging` environment（限 `main` + Owner 人工审批），部署用 SSH 私钥存放在 `staging` environment secret；预发主机部署账号 `~/.ssh/authorized_keys` 对该公钥配置 `command="/opt/large-lunch/bin/run-deploy.sh",no-port-forwarding,no-X11-forwarding,no-agent-forwarding,no-pty`，包装脚本仅接受并校验三个 `ghcr.io/...@sha256:` digest 后调用 `deploy/staging.sh`（公开仓库严禁注册自托管 Runner，详见 [ADR 0026](../adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md)）。

## 5. 旧版环境升级与卷/代理迁移说明

本节适用于从旧版后端 `deploy/compose.staging.yaml`（纯 API `nginx` 服务、Compose 默认卷名 `${COMPOSE_PROJECT}_mysql-data` / `_redis-data`、旧版 `last-good` / `last-good-config/`）升级到本版的环境；新建或已按本版初始化的预发主机直接满足新结构，无需执行本节迁移。`deploy/staging.sh` 会在检测到旧 MySQL/Redis 卷（仅旧卷存在，或新旧两卷并存且未显式确认）、遗留 `nginx` 容器，或未迁移的旧 `last-good`/`last-good-config` 时主动中止，避免空卷启动、固定 IP 冲突或不完整回滚。

1. **停流量并备份旧库**：使用旧版 Compose 对 `${COMPOSE_PROJECT}_mysql-data` 执行一次经 `.sha256` 与 `.meta.json` 校验的加密备份，并核对当前 Flyway 版本与核心表行数。
2. **迁移 MySQL 与 Redis 数据卷（经 Owner 批准后执行）**：创建目标卷 `${LUNCH_ENV_NAME:-llm-staging}-mysql-data` 与 `${LUNCH_ENV_NAME:-llm-staging}-redis-data`，停旧版 `api`/`ai`/`nginx`/`mysql`/`redis`，通过只读挂载旧卷的临时容器将旧 MySQL 与 Redis（AOF）卷数据分别复制到新卷（或启动新卷 MySQL 后从加密备份恢复并核对表数、active release 与行数）。验证目标卷数据完整后，归档并移除旧卷（若短期需并存留底，须核验新卷数据后显式设置 `ALLOW_LEGACY_MYSQL_VOLUME_COEXIST=true` / `ALLOW_LEGACY_REDIS_VOLUME_COEXIST=true`）。
3. **移除旧版 `nginx` 容器以释放 `172.30.83.2`**：执行 `docker compose -p large-lunch-staging rm -sf nginx`，确认同 project 内无遗留 `nginx` 容器。
4. **迁移发布记录至不可变 `releases/` 目录**：将旧版 `/opt/large-lunch/staging/last-good` 与 `last-good-config/` 归档移出（如移至 `/opt/large-lunch/staging/legacy-archive/`）；首次通过 `deploy/staging.sh` 发布成功后将自动创建完整的 `releases/rel-...` 目录并原子指向 `current`（后续发布自动保留 `previous`）。若升级中途失败，可切回归档的旧版 `compose.staging.yaml`、旧 `last-good` 与旧卷恢复。
