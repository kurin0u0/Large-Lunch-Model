# ADR 0024 · 统一非特权 Web/Nginx 边缘容器（CSR SPA + API 反代）

**状态** 已采纳（2026-12-21，Neon）。承接 [ADR 0004](0004-public-cache-astra.md)、[ADR 0016](0016-csr-spa-opus.md)、[ADR 0020](0020-production-build-guards-opus.md)。

**背景** 早期 [deployment-requirements.md](../05-delivery/deployment-requirements.md) 假设运行 Next.js 独立容器 + Nginx 反代；后端节点的 `deploy/compose.staging.yaml` 与 `deploy/nginx.conf` 只代理 `/api/v1/` 并对 `/` 返回 404；前端节点（ADR 0016）已确定首版采用 Rsbuild CSR SPA，不再需要运行时 Node 进程，但尚未提供 `apps/web/Dockerfile`，也没有把 `apps/web/deploy/nginx.conf`（SPA 路由与静态缓存）和 `apps/web/deploy/security-headers.conf`（CSP 与安全头）整合进 staging 编排。同时，spec §4.2 要求所有业务容器以非 root 运行，spec §3.2 要求屏蔽路径覆盖大小写变体、SSE 关闭缓冲并对齐 32 KiB 限长，spec §7.1 要求 Nginx 输出不含原始 IP 或凭证的结构化 JSON 日志。

**选项**
1. 保留 `web`（Node 静态服务）和 `nginx` 两个独立容器。浪费内存，增加多一跳内网转发和镜像维护成本。
2. 沿用 root `nginx:stable-alpine` 监听 80 端口。违反 spec §4.2 非 root 约束，且浮动 tag 违反 spec §2。
3. 使用多阶段 `apps/web/Dockerfile`，构建阶段执行 `pnpm build && pnpm check:dist`（保留 ADR 0020 缺 live Turnstile site key 失败守卫），运行阶段基于固定 digest 的 `nginxinc/nginx-unprivileged:1.30.6-alpine`（非 root UID 101，监听 8080，`read_only: true` + `cap_drop: [ALL]`），直接托管静态 `dist/` 并统一反代 `/api/v1/`。

**决定** 采用第 3 种。

- 在 `deploy/compose.staging.yaml` 中用 `web` 服务替代旧的纯 API `nginx` 服务，在 `proxy`（`172.30.83.2`）和 `edge` 网络上保留 `aliases: [nginx]`，供 Cloudflare Tunnel 指向 `http://nginx:8080`（或 `http://web:8080`）。
- 统一 `deploy/nginx.conf`（staging，仅信任 `$http_cf_connecting_ip` 且 `X-Forwarded-Proto https`）与 `deploy/nginx.local.conf`（本地全栈联调，使用 `$remote_addr` / `$scheme`），以 `apps/web/deploy/security-headers.conf` 为安全头与 CSP 单一事实源：
  - 保留 ADR 0004 的 `map "$request_method:$uri" $lunch_request_id`，公开目录 GET 不注入调用方 `X-Request-Id`，保证 `ETag` / `304 Not Modified` 条件缓存生效；
  - 对 `/internal`、`/actuator`、`/swagger-ui`、`/v3/api-docs`、`/doc.html`、`/mockServiceWorker.js` 使用不区分大小写的正则统一返回 `404`；
  - `/api/v1/recommendations/stream` 单独设定 `client_max_body_size 40k`（32,769 B–40 KiB 由 Java 返回精确 JSON 413，超 40 KiB 由 Nginx `@request_too_large` 直接返回同构 JSON 413）、`proxy_buffering off`、`proxy_cache off`、`proxy_read_timeout 120s`、`X-Accel-Buffering: no`；
  - `/api/v1/auth/` 设定 `client_max_body_size 16k`、`proxy_read_timeout 30s`；
  - `/healthz` 返回 `200 ok` 供容器探活，不触达数据库或上游 LLM；
  - 自定义 `lunch_json` JSON 访问日志仅输出时间、`request_id`、方法、`$uri`（不含 query）、状态码、字节数与耗时，严禁记录 `$remote_addr`、`$http_cf_connecting_ip`、Cookie 或 `Authorization`。
- `.github/workflows/deploy.yml` 新增 `web` 镜像构建（`linux/amd64`，强制 `vars.STAGING_TURNSTILE_SITE_KEY` 非空且非官方测试 key）、`nginx -t` 语法校验、GHCR `@sha256:` digest 发布与 `deploy/staging.sh` 三镜像原子回滚。

**后果**
- 4 GB VPS 省去独立 Node 进程（约 300+ MB 内存），边缘单容器内存上限压至 `192m`，且全栈业务容器均以非 root + 只读根文件系统运行。
- Cloudflare Tunnel 的 origin 端口从 `http://nginx:80` 变为 `http://nginx:8080`，已同步更新 `docs/05-delivery/backend-delivery.md` 与节点文档。
