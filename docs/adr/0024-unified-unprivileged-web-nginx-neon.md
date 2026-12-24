# ADR 0024 · 统一非特权 Web/Nginx 边缘容器（CSR SPA + API 反代）

**状态** 已采纳（2026-12-21，CR 修订 2026-12-25，Neon）。承接 [ADR 0004](0004-public-cache-astra.md)、[ADR 0016](0016-csr-spa-opus.md)、[ADR 0020](0020-production-build-guards-opus.md)。

**背景** 早期 [deployment-requirements.md](../05-delivery/deployment-requirements.md) 假设运行 Next.js 独立容器 + Nginx 反代；后端节点的 `deploy/compose.staging.yaml` 与 `deploy/nginx.conf` 只代理 `/api/v1/` 并对 `/` 返回 404；前端节点（ADR 0016）已确定首版采用 Rsbuild CSR SPA，不再需要运行时 Node 进程，但尚未提供 `apps/web/Dockerfile`，也没有把 `apps/web/deploy/nginx.conf`（SPA 路由与静态缓存）和 `apps/web/deploy/security-headers.conf`（CSP 与安全头）整合进 staging 编排。同时，spec §4.2 要求所有业务容器以非 root 运行，spec §3.2 要求屏蔽路径覆盖大小写变体与扩展名、SSE 关闭缓冲并对齐 32 KiB 限长，spec §7.1 要求 Nginx 输出不含原始 IP 或凭证的结构化 JSON 日志。

**选项**
1. 保留 `web`（Node 静态服务）和 `nginx` 两个独立容器。浪费内存，增加多一跳内网转发和镜像维护成本。
2. 沿用 root `nginx:stable-alpine` 监听 80 端口。违反 spec §4.2 非 root 约束，且浮动 tag 违反 spec §2。
3. 使用多阶段 `apps/web/Dockerfile`，构建阶段执行 `pnpm build && pnpm check:dist`（保留 ADR 0020 缺 live Turnstile site key 失败守卫）并内置独立默认配置（含 `/healthz`、SPA 静态路由与安全头，确保单独运行镜像即健康），运行阶段基于固定 digest 的 `nginxinc/nginx-unprivileged:1.30.6-alpine`（非 root UID 101，监听 8080，`read_only: true` + `cap_drop: [ALL]`），直接托管静态 `dist/` 并统一反代 `/api/v1/`。

**决定** 采用第 3 种。

- 在 `deploy/compose.staging.yaml` 中用 `web` 服务替代旧的纯 API `nginx` 服务，通过内部 `proxy`（`172.30.83.2`）连向 `api`（`172.30.83.3`），并通过独立内部 `ingress` 网络（`172.30.84.0/28`，`cloudflared` 固定 `.2`、`web` 固定 `.3` 并保留 `aliases: [nginx]`）承接 Tunnel 流量；`web` 本身不加入出网 `edge` 网络。
- 统一 `deploy/nginx.conf`（staging）与 `deploy/nginx.local.conf`（本地全栈联调），由 CI 脚本 `scripts/ops/check-staging-config.py` 强制校验两份配置仅在边缘信任转发指令处不同：
  - **可信客户端 IP**：staging 用 `geo $remote_addr $is_trusted_tunnel` 仅信任来自 `172.30.84.2/32`（`cloudflared`）的 `CF-Connecting-IP`，其他任意内部来源回落至真实 `$remote_addr`；本地配置恒回落 `$remote_addr`。
  - **条件 GET 与调用方追踪保护（ADR 0004）**：公开目录 GET（`/api/v1/(taxonomy|restaurants|menu-items)`）在调用方未传 `X-Request-Id` 时不注入头以保留 `ETag` / `304`；调用方主动携带 `X-Request-Id` 时原样透传给 Java，使 `CatalogCacheAdvice` 保持 `private, no-store`。
  - **严格 404 屏蔽**：对 `/internal*`、`/actuator*`、`/swagger-ui*`（含 `.html`）、`/v3/api-docs*`（含 `.yaml`/`.json`）、`/doc.html`、`/mockServiceWorker.js` 使用不区分大小写正则统一返回 `404`。
  - **统一 413 契约与 CORS**：`/api/v1/recommendations/stream` 设 `client_max_body_size 40k`；超过 40 KiB 时由 `@request_too_large` 返回与 Java `ApiResult` 完全同构的 JSON 413（`code=REQUEST_TOO_LARGE`、`biz_code=A0100`、`timestamp`、`X-Request-Id` 响应头，并经 `llm-cors-origins.conf` 仅对 `AUTH_ALLOWED_ORIGINS` 输出 CORS 响应头）。
  - **健康探活与日志**：`/healthz` 返回 `200 ok`；`lunch_json` 访问日志仅记录时间、`request_id`、方法、`$uri`（无 query）、状态码、字节数与耗时，不记录客户端 IP、Cookie 或 `Authorization`；`error_log` 设为 `error` 级别。
- `.github/workflows/deploy.yml` 校验 `vars.STAGING_TURNSTILE_SITE_KEY` 非空且不匹配官方测试 key（`^[123]x0+[A-F]{2}$`），构建 `linux/amd64` 生产 `web` 镜像并通过独立及挂载双 `nginx -t`；`deploy/staging.sh` 在回滚时同时恢复三镜像 digest 与全部 4 份配套配置。

**后果**
- 省去独立 Node 进程（约 300+ MB 内存），边缘单容器内存上限压至 `192m`（精简档 `96m`），全栈业务容器均以非 root + 只读根文件系统运行。
- Cloudflare Tunnel 的 origin 端口为 `http://nginx:8080`（经内部 `ingress` 网络），已同步更新 `docs/05-delivery/backend-delivery.md` 与节点文档。
