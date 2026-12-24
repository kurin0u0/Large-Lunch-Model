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

1. **`deploy/db-app-grants.json` 与 `deploy/init-db-users.sh`**：`deploy/db-app-grants.json` 是 `llm_app` 按表授权（18 张业务表，其中 `security_audit` 仅 `INSERT`，`catalog_audit`/`ai_reconciliation` 仅 `SELECT, INSERT`，仅 `auth_session`/`conversation`/`ai_request` 允许 `DELETE`）与排除表（34 张 V1–V4 离线采集/富化表，均写明理由）的单一事实来源；CI（`mysql-migrations` + `scripts/ops/check-staging-config.py --live-tables-file`）同时对照有序 DDL 解析器与 MySQL 实际 `information_schema.TABLES` 核验覆盖无遗漏。`deploy/init-db-users.sh` 默认强制要求 `backup-db.env` 与 `monitor-db.env` 存在（`INIT_REQUIRE_SERVICE_ACCOUNTS=true`），校验全部 `.env` 权限（`600`/`400`）及文件属主 UID，并在变更权限前核查目标库迁移就绪度（`flyway_schema_history` 零失败、按 `installed_rank DESC` 最新版本 ≥ 12、且 `admission_gate`/`ai_cleanup_gate`/`catalog_state` 种子行齐全）：
   - **就绪库拒绝 `pre-migrate`**：发现 `flyway_schema_history` 或已授权业务表时以专用退出码 `10` 与 `REFUSED_PRE_MIGRATE_ALREADY_INITIALIZED` 中止，不修改任何权限。
   - **先补后撤差量授权（无 `REVOKE ALL` 断档）**：先建/改账号（`REQUIRE SSL`），再通过 `mysql -N -B -r`（`--raw`，防止批处理模式将转义库名模式中的 `\_` 双重转义）查询 `USER_PRIVILEGES`/`SCHEMA_PRIVILEGES`/`TABLE_PRIVILEGES`/`COLUMN_PRIVILEGES`，**先对缺失权限执行 `GRANT`，再仅对多余的列/表/库/全局权限与 `GRANT OPTION` 执行定向 `REVOKE`**。如实说明：MySQL 授权语句不具备事务原子性；若中途失败，脚本自动打印全部受管账号当前 `SHOW GRANTS`（同样使用 `-r`）与恢复步骤（修复根因后幂等重跑 `--phase post-migrate`）。
   - **CI 专用直连测试模式**：`deploy/init-db-users.sh` 仅在显式设置 `INIT_DB_DIRECT_MYSQL_HOST`（及可选 `INIT_DB_DIRECT_MYSQL_PORT`）时启用直连模式，通过宿主机 `mysql` 客户端以 `MYSQL_PWD` 环境变量直连测试用 MySQL（跳过 Compose 检查并打印直连测试提示，密码绝不出现在命令行 argv）。**该模式仅用于 CI 回归测试**；预发与生产宿主机一律使用默认的 `docker compose exec` 模式。
   - **非破坏性跨库通配符探测**：当 `DB_NAME` 含 `_` 时，按候选字符依次替换首个 `_` 并查 `information_schema.SCHEMATA`，取第一个**不存在**的库名（全部碰撞则报错退出且不删任何库），执行不带 `IF NOT EXISTS` 的 `CREATE DATABASE`，**仅创建成功后**才登记 `CREATED_PROBE_DB` 由 EXIT trap 清理，绝不删除任何既有数据库。随后验证全部账号正负向 TLS、`security_audit` 拒 `SELECT`、`1142`/`1044` 权限拒绝及 `llm_app` 精确权限集合相等。
2. **`deploy/bootstrap-vps.sh`**：支持 `--dry-run` / `--skip-ufw` / `--ufw-preserve-existing` / `--ssh-port` / `--deploy-user` / `--memory-profile <4gb|2.4gb>` / `--backup-public-key <path>` / `--install-cron`。绝不覆盖既有 `.env`、绝不在主机生成备份私钥（由离线工作站跑 `scripts/backup/generate-backup-keypair.sh` 后仅传公钥）、Phase 2 认证/Turnstile/SMTP 字段留空以保证 `AuthSettings` fail closed、跨文件核验 `mysql`/`migration`/`api`/`backup-db`/`monitor-db` 的 `DB_NAME` 与 `REDIS_PASSWORD`/服务 token 一致性，cron 不硬编码旧 `compose.staging.yaml` 路径以自动跟随 `staging/current`。
3. **`scripts/backup/backup-mysql.sh`**：入口尽早注册 EXIT trap，任何早期失败（缺公钥、锁超时、缺凭证、manifest 失败）均落盘失败状态；**定时备份（`mysql`）与部署前备份（`pre`）维护独立状态与成功标记**（`latest-scheduled-*.json` 与 `latest-pre-*.json`，`pre` 绝不覆盖定时备份状态）。共享 DB 锁路径独立于 `BACKUP_DIR`（默认 `$LUNCH_ROOT/staging/db-ops.lock`，Linux 强制要求 `flock`），在 `mysqldump` 及后置采样结束后**立即释放 DB 锁**，再在独立 `r2-ops.lock` 下执行 R2 上传/校验/限定范围清理（`--include 'mysql-*.sql.gz.*' --include 'pre-*.sql.gz.*'`）。备份前校验 `SELECT DATABASE()` 与预期库名一致；对已迁移库强制生成 `.meta.json`（移除错误吞咽；空库需显式 `BACKUP_ALLOW_EMPTY_DB=true`），使用统一 `installed_rank DESC LIMIT 1` 查询 Flyway 版本，在 dump 前后双采样稳定字段（`active_release_id`/`catalog_revision`/`active_release` 详情/`source_policy_digest`/`stable_counts`），不一致时自动重试一次并如实标记 `catalog_snapshot_consistent`。
4. **`scripts/backup/restore-drill.sh`**：强制校验 `.sha256`（对目标归档直接计算 SHA-256 并要求 `.sha256` 仅含该归档名的唯一记录）与 `.meta.json`（默认必填，校验 `archive` 与 `sha256` 一致，仅旧档可显式传 `--allow-legacy-no-meta`）；无值 `-e MYSQL_ROOT_PASSWORD` + `--network none` + `--tmpfs /var/lib/mysql:rw,size=512m`；校验零失败迁移、统一 Flyway 版本 ≥ 12、≥ 53 表、14 张核心与闸门表、`admission_gate`/`ai_cleanup_gate`/`catalog_state` 种子行、外键/账本零孤儿与登录/目录/账本查询路径、active release 状态与数量一致及 `source_policy_digest`；当 `catalog_snapshot_consistent=true` 时对目录稳定字段做精确比对（不一致时记为观测值或由 `--require-consistent-snapshot` 拦截）；**`--replay-sql` 与 `--replay-verify-sql` 强制成对传入**，杜绝仅重放不验状态即报 `PASS`。
5. **`scripts/ops/health-monitor.sh`**：自动解析 `staging/current/compose.staging.yaml`（首发布前回落 `staging/compose.staging.yaml`）；校验 env 权限与属主；检查定时备份专用状态/成功标记（不受 `pre` 掩盖）、文件名强绑定 `.sha256` + `.meta.json`、备份龄期，并在启用 R2（`backup.env` 配有 `R2_REMOTE` 或 `REQUIRE_R2_UPLOAD=true`）时强制核验 `r2_uploaded=true`；通过专用 `llm_monitor` + TLS 统计 `reconcile=TRUE`、超时 `PENDING` 与超时 `ADMITTED`/`RUNNING`（`<= UTC_TIMESTAMP(6)`）。
6. **`deploy/staging.sh` 与 `scripts/ops/validate_staging_env.py`**：持 `deploy.lock` 互斥锁；校验 3 枚 digest、全部 `.env` 权限与属主、`REDIS_MAXMEMORY` 余量、含 `backup-db.env`/`monitor-db.env` 在内的跨文件一致性，并调用共享校验器 `validate_staging_env.py` 执行与 `AuthSettings.java`/`application.yml` 等价的完整预检（密钥 ≥ 32 B、互异性、可选 `JWT_PREVIOUS_*`、TTL 范围、严格 HTTPS URI、非空 hostname、`SMTP_USERNAME`/`SMTP_PASSWORD`）并由同一份规范化 origin 列表生成 `cors-origins.conf`；执行 MySQL 与 Redis 双卷升级守卫（含新旧卷并存拦截）。将全部 4 份配置与 3 枚 digest（`images.env`）写入不可变目录 `$LUNCH_ROOT/staging/releases/rel-...`，在候选目录完成 `config`、拉镜像、启 DB/Redis、指定预期 `DB_NAME` 的加密部署前备份、`db-ops.lock` 下迁移、版本核对及 `llm_app` 精确集合权限校验（零缺权、零多余表/库/全局权与 `GRANT OPTION`）——**进入 `rollout()` 前任何失败均不触碰生效指针 `current`**。`rollout()` 与 `verify_tunnel_ready()` 内每条命令均显式检查退出码，启用 `tunnel.env` 时强制要求 `STAGING_PUBLIC_HEALTH_URL` 并验证 `--force-recreate` 后的容器稳定及外部 HTTPS `/healthz`、`/api/v1/restaurants` 与 `/actuator/health` 404。全部通过后通过单次 `rename(2)` 原子切换 `current` 并保留完整上一版 `previous`；进入 `rollout()` 之前失败直接删除候选目录，**已经开始 `rollout()` 之后失败（无论回滚成功与否）则将候选目录改名为 `releases/failed-rel-*` 留存排障并仅保留最近 2 个**（`current`/`previous` 永不指向 `failed-rel-*`，`validate_release_dir` 与正常 `rel-*` 清理均排除 `failed-rel-*`）。回滚严格验证发布目录完整性，拒绝不完整记录。
7. **第二阶段部署执行通道设计（Owner 2026-12-25 拍板；本单不实现，列入第二阶段单，负责人：Gemini `-neon`）**：第二阶段将 `.github/workflows/deploy.yml` 的 `deploy` job 切换为 GitHub 托管 `ubuntu-latest` + 受保护 `staging` environment（限 `main` + Owner 人工审批），部署用 SSH 私钥存放在 `staging` environment secret；预发主机部署账号 `~/.ssh/authorized_keys` 对该公钥配置 `command="/opt/large-lunch/bin/run-deploy.sh",no-port-forwarding,no-X11-forwarding,no-agent-forwarding,no-pty`，包装脚本仅接受并校验三个 `ghcr.io/...@sha256:` digest 后调用 `deploy/staging.sh`（公开仓库严禁注册自托管 Runner，详见 [ADR 0026](../adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md)）。

## 5. 旧版环境升级与卷/代理迁移说明

本节适用于从旧版后端 `deploy/compose.staging.yaml`（纯 API `nginx` 服务、Compose 默认卷名 `${COMPOSE_PROJECT}_mysql-data` / `_redis-data`、旧版 `last-good` / `last-good-config/`）升级到本版的环境；新建或已按本版初始化的预发主机直接满足新结构，无需执行本节迁移。`deploy/staging.sh` 会在检测到旧 MySQL/Redis 卷（仅旧卷存在，或新旧两卷并存且未显式确认）、遗留 `nginx` 容器，或未迁移的旧 `last-good`/`last-good-config` 时主动中止，避免空卷启动、固定 IP 冲突或不完整回滚。

1. **停流量并备份旧库**：使用旧版 Compose 对 `${COMPOSE_PROJECT}_mysql-data` 执行一次经 `.sha256` 与 `.meta.json` 校验的加密备份，并核对当前 Flyway 版本与核心表行数。
2. **迁移 MySQL 与 Redis 数据卷（经 Owner 批准后执行）**：创建目标卷 `${LUNCH_ENV_NAME:-llm-staging}-mysql-data` 与 `${LUNCH_ENV_NAME:-llm-staging}-redis-data`，停旧版 `api`/`ai`/`nginx`/`mysql`/`redis`，通过只读挂载旧卷的临时容器将旧 MySQL 与 Redis（AOF）卷数据分别复制到新卷（或启动新卷 MySQL 后从加密备份恢复并核对表数、active release 与行数）。验证目标卷数据完整后，归档并移除旧卷（若短期需并存留底，须核验新卷数据后显式设置 `ALLOW_LEGACY_MYSQL_VOLUME_COEXIST=true` / `ALLOW_LEGACY_REDIS_VOLUME_COEXIST=true`）。
3. **移除旧版 `nginx` 容器以释放 `172.30.83.2`**：执行 `docker compose -p large-lunch-staging rm -sf nginx`，确认同 project 内无遗留 `nginx` 容器。
4. **迁移发布记录至不可变 `releases/` 目录**：将旧版 `/opt/large-lunch/staging/last-good` 与 `last-good-config/` 归档移出（如移至 `/opt/large-lunch/staging/legacy-archive/`）；首次通过 `deploy/staging.sh` 发布成功后将自动创建完整的 `releases/rel-...` 目录并原子指向 `current`（后续发布自动保留 `previous`）。若升级中途失败，可切回归档的旧版 `compose.staging.yaml`、旧 `last-good` 与旧卷恢复。
