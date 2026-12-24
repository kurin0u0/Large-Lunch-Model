# API 说明：全栈云部署与运维工程（Neon）

**本节点无后端业务 API 或 OpenAPI 契约变更**，未改动 `contracts/openapi/business-api.json`、`services/business-api/` 控制器/迁移或 `docs/03-specs/api/*-api.md`。

## 边缘容器补充契约（仅限反向代理层）

| 路径 | 归属 | 行为 |
| --- | --- | --- |
| `GET /healthz` | `web`（Nginx 容器内） | 返回 `200 text/plain`，正文 `ok\n`，供 Docker healthcheck 与内部运维探活使用；不访问 MySQL、Redis 或 AI 服务 |
| `POST /api/v1/recommendations/stream`（超过 40 KiB） | `web`（Nginx `@request_too_large`） | 在转发至 Java 前直接返回 `413 application/json`，包体结构与后端统一错误格式一致（`code=REQUEST_TOO_LARGE`, `retryable=false`）；32,769 B–40 KiB 仍由 Java `RequestTraceFilter` 返回同构 `413` |
| `/internal*`、`/actuator*`、`/swagger-ui*`、`/v3/api-docs*`、`/doc.html`、`/mockServiceWorker.js`（不区分大小写） | `web`（Nginx） | 统一返回 `404`，不透传至 Java，也不回落至 SPA `index.html` |
