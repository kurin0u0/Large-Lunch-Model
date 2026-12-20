# ADR 0017 · 前端先对 MSW mock 开发，后端代码不动

**状态** 已采纳（2026-12-19，Opus）。

**背景** 本轮只做前端。后端仍在调整，Owner 要求这次不改后端代码。规范验收项 9 要求“§6.1 全部 18 种聊天状态、§6.2 全部 8 种目录状态、§6.3 全部账号错误可在 mock 下逐一复现”。

**选项**
1. 前端直接连本地 Java 服务开发和测试。
2. 写一个独立的 Node mock server。
3. 用 MSW 在浏览器（Service Worker）和 Node（测试）里拦截 `/api/v1`，按 Java 契约返回。

**决定** 采用第 3 种。

- 处理器在 `apps/web/src/mocks/handlers.ts`，按 Java 代码里的契约实现：`ApiResult` 包装、业务错误码与 HTTP 状态、`Retry-After`、SSE 事件 `status / delta / result / error / done` 和 `{request_id, seq, data}` 外壳、游标翻页与 `DATA_CHANGED`。
- 数据全部是虚构的 5 家店、10 道菜，不含真实菜单和评论（AGENTS.md 安全要求）。
- `pnpm dev:mock` / `pnpm build:mock` 打开 mock；页面右下角的「Mock 场景」面板可以切换 9 个目录场景、24 个聊天场景、11 个账号场景，选择存在当前 tab 的 `sessionStorage`。
- Vitest 组件测试与 Playwright 端到端测试共用这套处理器。
- 真实环境构建（`pnpm build`）不打包 MSW 和 mock 数据。

**后果**
- mock 与后端可能出现偏差。接口差异与缺口列在 [API 说明](../frontend-web/api-opus.md)，联调时以 OpenAPI 快照为准逐条核对。
- mock 用 `sessionStorage` 的 `llm-mock-cookie` 模拟 HttpOnly Refresh Cookie，只存邮箱，不存任何 token；仅 mock 构建存在。
