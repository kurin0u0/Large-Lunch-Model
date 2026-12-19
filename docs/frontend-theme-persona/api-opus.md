# API 说明：暗色主题与 AI 娘看板娘（Opus）

**本节点没有 API 变更。** 没有新增或修改任何接口，`contracts/openapi/` 和 `docs/03-specs/api/*-api.md` 保持不变。

原因：

- 主题和 AI 娘的选择只存在浏览器本地（`localStorage` 的 `llm-theme` 和 `llm-agent`），不上传，也不进入账号数据。
- 选 AI 娘只换形象，不切换模型（[ADR 0014](../adr/0014-persona-not-model-switch-opus.md)）。所以 `POST /recommendations/stream` 等推荐接口的请求体里不加 `agent`、`provider` 或 `model` 字段。
- 立绘是前端的静态文件，不经过 API。

如果以后决定按角色切换模型，需要另开一个后端节点，在推荐接口里加上角色或模型字段，并补上对应的 OpenAPI 定义和错误码。

本节点用到的接口与 [frontend-ui-ux 节点的 API 说明](../frontend-ui-ux/api-opus.md) 相同。
