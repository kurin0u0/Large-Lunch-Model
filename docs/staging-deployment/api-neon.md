# API 说明：全栈云部署与运维工程（Neon）

**本节点无后端业务 API 行为或 OpenAPI 快照变更**，未改动 `contracts/openapi/business-api.json` 或 `services/business-api/` 控制器/迁移；仅同步修正了 [docs/03-specs/api/recommendation-api.md](../03-specs/api/recommendation-api.md#一轮选餐) 第 22 行中关于 32 KiB 请求体超限返回 HTTP `413 REQUEST_TOO_LARGE`（`biz_code=A0100`）的既有实现口径。

## 边缘容器补充契约（仅限反向代理层）

| 路径 | 归属 | 行为 |
| --- | --- | --- |
| `GET /healthz` | `web`（Nginx 容器内） | 返回 `200 text/plain`，正文 `ok
`，供 Docker healthcheck 与内部运维探活使用；不访问 MySQL、Redis 或 AI 服务 |
| `POST /api/v1/recommendations/stream`（超过 40 KiB） | `web`（Nginx `@request_too_large`） | 在转发至 Java 前直接返回 `413 application/json`，包体结构与后端 `ApiResult` 对齐（`code=REQUEST_TOO_LARGE`、`biz_code=A0100`、`data=null`、`request_id`、`retryable=false`、`timestamp`），附 `X-Request-Id`、`Vary: Origin` 及匹配 `AUTH_ALLOWED_ORIGINS` 的 CORS 头；`request_id` 与转发给后端的规则一致（调用方传入合法 `[A-Za-z0-9._-]{1,64}` 时原样回显，否则用边缘生成 ID）；32,769 B–40 KiB 仍由 Java `RequestTraceFilter` 返回 `413`。**格式差异**：Java 层 `timestamp` 由 `Instant` 序列化为 UTC 小数秒 `Z` 格式（如 `2026-12-25T03:23:18.123456Z`），边缘 Nginx 层在 `ENV TZ=UTC` 下由 `$time_iso8601` 输出 UTC 秒级 `+00:00` 格式（如 `2026-12-25T03:23:18+00:00`） |
| `GET /api/v1/(taxonomy\|restaurants\|menu-items)*` | `web`（Nginx） | 仅当调用方未传 `X-Request-Id` 时省略该头以保留 `ETag`/`304`；调用方传入合法 ID 时原样透传，传入非法非空 ID 时转发边缘生成的安全 `$request_id`，两种有头情形均使 `CatalogCacheAdvice` 保持 `private, no-store` |
| `/internal*`、`/actuator*`、`/swagger-ui*`（含 `.html`）、`/v3/api-docs*`（含 `.yaml`/`.json`）、`/doc.html`、`/mockServiceWorker.js`（不区分大小写） | `web`（Nginx） | 统一返回 `404`，不透传至 Java，也不回落至 SPA `index.html` |
