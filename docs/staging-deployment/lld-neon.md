# LLD：全栈云部署与运维工程（Neon）

## 1. `apps/web/Dockerfile` 与构建守卫

- 构建阶段：`node:22.24.0-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400`，通过 `corepack prepare pnpm@10.28.0 --activate` 与 `pnpm install --frozen-lockfile` 锁定依赖。
- 构建参数：`PUBLIC_TURNSTILE_MODE` 默认 `live`，`PUBLIC_TURNSTILE_SITE_KEY` 默认空，`PUBLIC_API_MOCK` 硬编码 `false`。`RUN pnpm build && pnpm check:dist` 在未提供 site key 时由 `rsbuild.config.ts` 直接退出失败，且 `check:dist` 强制验证无 MSW worker、无 mock 标记、无内联 `<script>`、JS gzip ≤ 380 KB。
- 运行阶段：`nginxinc/nginx-unprivileged:1.30.6-alpine@sha256:f5116ed4606f3eb015dd4a8e28cb9b351476dc0ad4bc6e9f93b19cec130cdf03`，非 root（UID 101），监听 `8080`，内建 `HEALTHCHECK` 探测 `http://127.0.0.1:8080/healthz`。

## 2. 统一 Nginx 路由、缓冲与日志设计（`deploy/nginx.conf`）

| 路径匹配 | 行为与关键参数 |
| --- | --- |
| `= /healthz` | `200 text/plain "ok\n"`，`access_log off`，不访问上游 |
| `~* ^/(internal\|actuator\|swagger-ui\|v3/api-docs\|doc\.html\|mockserviceworker\.js)(/\|$)` | 不区分大小写直接 `404` |
| `= /api/v1/recommendations/stream` | `client_max_body_size 40k`、`proxy_buffering off`、`proxy_cache off`、`proxy_read_timeout 120s`、`proxy_send_timeout 120s`、`proxy_next_upstream off`、`add_header X-Accel-Buffering "no" always` |
| `^~ /api/v1/auth/` | `client_max_body_size 16k`、`proxy_read_timeout 30s`、`proxy_buffering off`、完整透传 `Host`/`Origin`/`Referer`/`Cookie`/`Set-Cookie` |
| `^~ /api/v1/` | `client_max_body_size 600k`（兼容管理导入分片）、`proxy_read_timeout 120s`、`proxy_next_upstream off` |
| `^~ /static/` | include `llm-security-headers.conf` + `Cache-Control: public, max-age=31536000, immutable` + `try_files $uri =404` |
| `^~ /persona/` | include `llm-security-headers.conf` + `Cache-Control: public, max-age=86400` + `try_files $uri =404` |
| `= /theme-init.js`、`/` | include `llm-security-headers.conf` + `Cache-Control: no-cache`；`/` 回落 `/index.html` |
| `@request_too_large` | 对触发 Nginx `413` 的超大请求返回 `application/json` 统一错误包 `{"code":"REQUEST_TOO_LARGE",...}` |

- **条件 GET 保护**：`map "$request_method:$uri" $lunch_request_id` 对 `GET /api/v1/(taxonomy|restaurants|menu-items)` 清空 `X-Request-Id`，防止每次注入新请求 ID 破坏 Spring `ETag` / `304`。
- **可信客户端 IP**：`deploy/nginx.conf` 仅透传 `X-Forwarded-For $http_cf_connecting_ip` 与 `X-Forwarded-Proto https`；`deploy/nginx.local.conf` 仅用于本地无 Cloudflare 联调，改用 `$remote_addr` 与 `$scheme`。
- **脱敏 JSON 日志**：`log_format lunch_json escape=json` 仅含 `ts`、`request_id`、`method`、`uri`（无 query）、`status`、`bytes`、`request_time`、`upstream_time`；严禁输出客户端 IP、Cookie、Authorization 或请求体。

## 3. Staging Compose 约束与 4 GB 预算（`deploy/compose.staging.yaml`）

| 服务 | 固定镜像 / Digest | 内存上限 | 安全加固 | 环境文件 |
| --- | --- | --- | --- | --- |
| `mysql` | `mysql:8.4.13@sha256:2eefa3...` | `1024m`（`innodb-buffer-pool-size=384M`, `max-connections=100`） | `no-new-privileges`, `storage` 内网, `stop_grace_period: 60s` | `mysql.env` |
| `redis` | `redis:7.4.12-alpine@sha256:7f7d30...` | `256m`（`maxmemory 192mb`, `noeviction`） | `requirepass` 强制非空, `REDISCLI_AUTH` 探活, `storage` 内网 | `redis.env` |
| `migration` | `${API_IMAGE:?}`（profile `migration`） | `512m` | `cap_drop: [ALL]`, `read_only: true`, `tmpfs /tmp` | `migration.env` |
| `api` | `${API_IMAGE:?}` | `1024m` | `cap_drop: [ALL]`, `read_only: true`, `tmpfs /tmp:64m`, `stop_grace_period: 35s` | `api.env` |
| `ai` | `${AI_IMAGE:?}` | `512m` | `cap_drop: [ALL]`, `read_only: true`, `tmpfs /tmp:32m`, `stop_grace_period: 30s` | `ai.env` |
| `web` | `${WEB_IMAGE:?}`（alias `nginx`） | `192m` | 非 root UID 101, `cap_drop: [ALL]`, `read_only: true`, `tmpfs /tmp,/var/cache/nginx,/var/run` | 无密钥 |
| `cloudflared` | `cloudflare/cloudflared:2026.12.2@sha256:1984c6...`（profile `tunnel`） | `128m` | `cap_drop: [ALL]`, `read_only: true`, 仅 `edge` 网络 | `tunnel.env` |

## 4. 脚本逻辑与安全边界

1. **`deploy/init-db-users.sh`**：校验表名与用户名符合 `^[A-Za-z_][A-Za-z0-9_]{0,31}$`，拒绝 `root` 复用或口令重复；为 `llm_migrator` 与 `llm_app` 均设置 `REQUIRE SSL`，对 `llm_app` 先 `REVOKE ALL` 再仅授予 `SELECT, INSERT, UPDATE, DELETE`，最后以 `llm_app` + `--ssl-mode=REQUIRED` 实测 `SELECT 1` 通过且 `CREATE TABLE` 必失败。
2. **`deploy/bootstrap-vps.sh`**：支持 `--dry-run` / `--skip-ufw` / `--ssh-port`；绝不覆盖既有 `.env` 文件；生成全部互异 ≥ 32 bytes 高熵随机口令；设置 `env`/`backups`/`keys` 目录 `700`、env 文件 `600`；生成 `age` 或 OpenSSL RSA-4096 备份密钥对并显式提示私钥离线保存后从 VPS 删除。
3. **`scripts/backup/backup-mysql.sh`**：`mysqldump --single-transaction --quick --routines --triggers --events --hex-blob --no-tablespaces --set-gtid-purged=OFF | gzip -9 | <age / openssl cms -encrypt -aes256>`，通过 `.part` 原子重命名与 `EXIT trap` 清理残片，输出 `.sha256`，按 `LOCAL_RETENTION_DAYS` 清理本地旧包；`R2_REMOTE` 配置后使用 `rclone copyto` + `rclone check` + `rclone delete --min-age`。
4. **`scripts/backup/restore-drill.sh`**：校验 `.sha256` → 启动 `--network none` 零端口临时 MySQL 8.4.13 容器 → 管道流式解密恢复（零明文落盘）→ 可选 `--replay-sql` 重放删数/撤销清单 → 断言 `flyway_schema_history` 零失败、表数 ≥ 38、`catalog_state` 与核心业务表可读 → 输出含 `rto_seconds` 的 JSON 报告。
5. **`scripts/ops/health-monitor.sh`**：检查容器运行/健康/重启次数（≥ 3 告警）、`web` 内部 `/healthz` 与 `/api/v1/restaurants` 探活、磁盘使用率（> 80% 即剩余 < 20% 告警）、最新加密备份龄期（> 26h 告警）、MySQL `ai_request.reconcile = TRUE` 及超时活跃租约数量；输出脱敏 JSON，异常时可选 webhook 推送并以非零退出码返回。
6. **`deploy/staging.sh`**：拒绝非 `ghcr.io/...@sha256:...` 引用；检查 `mysql/redis/migration/api/ai.env` 权限必为 `600` 或 `400`；部署前强制 `mysqldump | gzip` + `gzip -t`；先跑 `migration` 再滚 `ai`/`api`/`web`；在 `web` 内执行全套 SPA/安全头/API/404 smoke；失败且 `last-good` 含 3 行 digest 时自动回滚三镜像。
