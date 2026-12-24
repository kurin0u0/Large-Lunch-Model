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
- **条件 GET 与调用方追踪保护**：公开目录 GET（`/api/v1/(taxonomy|restaurants|menu-items)`）未携带调用方 `X-Request-Id` 时置空以启用 `ETag` / `304`；调用方主动传入 `X-Request-Id` 时透传给 Java，使 `CatalogCacheAdvice` 保持 `private, no-store`。
- **访问日志与错误日志边界**：`lunch_json` 访问日志仅输出 `ts`/`request_id`/`method`/`uri`（无 query）/`status`/`bytes`/`request_time`/`upstream_time`，严禁输出客户端 IP、Cookie 或 `Authorization`；`error_log` 使用 `/dev/stderr error` 级别（Nginx 原生错误日志不支持自定义 `log_format`，但在 staging 拓扑中连接 `web` 的对端仅是内网 `cloudflared` 地址 `172.30.84.2`，不会暴露公网客户端真实 IP 或请求体密码/令牌）。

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

1. **`deploy/db-app-grants.json` 与 `deploy/init-db-users.sh`**：`deploy/db-app-grants.json` 是 `llm_app` 按表授权（18 张业务表）与排除表（34 张 V1–V4 离线采集/富化表，均写明理由）的单一事实来源，由 CI（`scripts/ops/check-staging-config.py`）校验迁移里建的每张表均被覆盖且不含 `flyway_schema_history`。`deploy/init-db-users.sh` 支持 `--phase auto|pre-migrate|post-migrate`，先检查目标库状态再决定是否执行任何 `REVOKE`：**库已迁移就绪时，`--phase pre-migrate` 直接拒绝执行（退出 1）且不撤销任何已有权限**；`post-migrate` / `auto` 将 `REVOKE` 与按清单生成的 `GRANT` 及 `FLUSH PRIVILEGES` 合并为单次 SQL 批处理消除零权限窗口。仍分离 `DB_NAME` 与转义后的 `DB_GRANT_PATTERN`（`_` → `\_`），收紧 `llm_migrator`，按需配置专用 `llm_backup` 与 `llm_monitor`，全部验权经无值 `-e CHECK_PASS` 传递密码并校验正负向 TLS、错误码 `1142`/`1044` 与跨 schema 拒绝。
2. **`deploy/bootstrap-vps.sh`**：支持 `--dry-run` / `--skip-ufw` / `--ufw-preserve-existing` / `--ssh-port` / `--deploy-user` / `--memory-profile <4gb|2.4gb>` / `--backup-public-key <path>` / `--install-cron`。绝不覆盖既有 `.env`、绝不在主机生成备份私钥（由离线工作站跑 `scripts/backup/generate-backup-keypair.sh` 后仅传公钥）、Phase 2 认证/Turnstile/SMTP 字段留空以保证 `AuthSettings` fail closed、对既有文件执行跨文件一致性校验，并设置部署账号属主与 `700`/`600` 权限预检。
3. **`scripts/backup/backup-mysql.sh`**：白名单解析 `backup.env`（校验 `600`/`400` 权限），持有 `$BACKUP_DIR/db-ops.lock` 与迁移互斥；默认使用专用 `llm_backup` + TLS 流式加密，产出归档 + `.sha256` + `.meta.json` 并落盘校验 `.sha256`。Flyway 版本使用统一查询 `SELECT COALESCE((SELECT version FROM flyway_schema_history WHERE success = 1 AND version IS NOT NULL ORDER BY installed_rank DESC LIMIT 1), 'NONE')`（绝不用字符串 `MAX(version)`）；`.meta.json` 区分快照稳定计数 `stable_counts`（`catalog_venue`/`catalog_offer`/`source_policy`）与在线变动观测计数 `observed_counts`（`users`/`auth_session`/`ai_request`）。启用 `R2_REMOTE` 时先完成 `rclone copyto` 与 `rclone check`，且 `rclone delete` 严格限定 `--include 'mysql-*.sql.gz.*' --include 'pre-*.sql.gz.*'`；全部成功后才原子发布 `latest-success.json`，失败由 trap 写入 `latest-status.json=failed`。本地保留期同时覆盖 `mysql-*` 与 `pre-*`。
4. **`scripts/backup/restore-drill.sh`**：强制校验 `.sha256`；使用无值 `-e MYSQL_ROOT_PASSWORD` 与 `--network none` + 有界内存 `--tmpfs /var/lib/mysql:rw,size=512m`（流式管道无明文 SQL 落盘，恢复库数据亦驻留内存 tmpfs，容器销毁后验证已清理）；使用与 `backup-mysql.sh` 完全一致的 Flyway 版本查询，强制断言 Flyway ≥ V12、≥ 53 张表、12 张核心表存在，并仅对 `.meta.json` 中快照稳定的字段（`flyway_version`、`tables`、`active_release_id`、`catalog_revision` 与 `stable_counts`）做精确比对，避免在线流量写入 `users`/`auth_session`/`ai_request` 导致跨会话误报；支持 `--replay-sql` 与 `--replay-verify-sql` 断言撤销与保留会话及来源授权状态。
5. **`scripts/ops/health-monitor.sh`**：核验容器健康/重启、`/healthz` 与 `/api/v1/restaurants`、磁盘 < 20%、`latest-status.json` + `latest-success.json` + `.sha256` 与备份龄期；通过专用 `llm_monitor` + TLS 统计 `reconcile=TRUE`、超时 `PENDING` 与超时 `ADMITTED`/`RUNNING`（`<= UTC_TIMESTAMP(6)`）。
6. **`deploy/staging.sh`**：持 `deploy.lock` 互斥锁；校验 3 个 digest、全部 `.env` 权限、`REDIS_MAXMEMORY` 余量、跨文件一致性、Phase 2 占位值与旧环境升级守卫；生成 `cors-origins.conf`；调用 `backup-mysql.sh`（`BACKUP_PREFIX=pre`）做加密部署前备份；在 `db-ops.lock` 下执行 `migration`，使用统一 `installed_rank DESC LIMIT 1` 查询核验迁移前后 Flyway 版本与零失败，并在 `rollout()` 之前以 `llm_app`（TLS `REQUIRED`）查询 `information_schema.TABLE_PRIVILEGES` 逐表核对 `deploy/db-app-grants.json` 所需权限（缺表、缺权或意外持有 `flyway_schema_history` 权限即停机中止）；`rollout()` 包含 `web` 冒烟与 `cloudflared` 稳定性/外部 HTTPS 探活，失败时同步回退 `last-good-config/` 全部 4 份配置与 3 个镜像 digest 并重跑冒烟。
7. **第二阶段部署执行通道设计（Owner 2026-12-25 拍板；本单不实现，列入第二阶段单，负责人：Gemini `-neon`）**：第二阶段将 `.github/workflows/deploy.yml` 的 `deploy` job 切换为 GitHub 托管 `ubuntu-latest` + 受保护 `staging` environment（限 `main` + Owner 人工审批），部署用 SSH 私钥存放在 `staging` environment secret；预发主机部署账号 `~/.ssh/authorized_keys` 对该公钥配置 `command="/opt/large-lunch/bin/run-deploy.sh",no-port-forwarding,no-X11-forwarding,no-agent-forwarding,no-pty`，包装脚本仅接受并校验三个 `ghcr.io/...@sha256:` digest 后调用 `deploy/staging.sh`（公开仓库严禁注册自托管 Runner，详见 [ADR 0026](../adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md)）。

## 5. 旧版环境升级与卷/代理迁移说明

本节适用于从旧版后端 `deploy/compose.staging.yaml`（纯 API `nginx` 服务、Compose 默认卷名 `${COMPOSE_PROJECT}_mysql-data` / `_redis-data`、2 行 `last-good`）升级到本版的环境；新建或已按本版初始化的预发主机直接满足新结构，无需执行本节迁移。`deploy/staging.sh` 会在检测到旧卷名、遗留 `nginx` 容器或不足 3 行的 `last-good` 时主动中止，避免空卷启动或固定 IP 冲突。

1. **停流量并备份旧库**：使用旧版 Compose 对 `${COMPOSE_PROJECT}_mysql-data` 执行一次经 `.sha256` 校验的加密备份，并核对当前 Flyway 版本与核心表行数。
2. **迁移数据卷（经 Owner 批准后执行）**：创建目标卷 `${LUNCH_ENV_NAME:-llm-staging}-mysql-data`（及可选 `-redis-data`），停旧版 `api`/`ai`/`nginx`/`mysql`/`redis`，通过只读挂载旧卷的临时容器将旧卷数据复制到新卷（或启动新卷 MySQL 后从加密备份恢复并核对表数与行数）。确认新卷数据完整后再保留旧卷作短期回退留底。
3. **移除旧版 `nginx` 容器以释放 `172.30.83.2`**：执行 `docker compose -p large-lunch-staging rm -sf nginx`，确认同 project 内无遗留 `nginx` 容器。
4. **迁移 `last-good` 发布记录**：备份原 2 行 `/opt/large-lunch/staging/last-good` 至 `last-good.legacy`，移除旧文件（首次三镜像发布成功后将自动写入 3 行 digest 与 `last-good-config/`）；若升级中途失败，可切回旧版 `compose.staging.yaml` 与 `last-good.legacy` 恢复旧 `nginx` + `api` + `ai` 与旧卷。
