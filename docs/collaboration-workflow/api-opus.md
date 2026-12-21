# API：多 Agent 协作流程 v2（Opus）

本节点无此项。

本节点只改协作规范、GitHub 模板和一个文档检查脚本，没有新增或修改任何 HTTP 接口、SSE 事件、错误码或数据结构，`contracts/openapi/` 和 `docs/03-specs/api/` 都没有变化。

新流程对以后的接口变更提出的要求，见[协作流程第 5 节](../00-workflow/collaboration-process-opus.md#5-设计与契约)：接口的设计文档（`docs/03-specs/api/`、节点的 API 说明和 LLD）在契约单里先合进 `main`；`contracts/openapi/business-api.json` 是后端代码生成的快照，CI 的 `OpenApiTest` 会逐项比对，所以由实现接口的后端单生成后和代码一起提交。之后改接口的单算高风险，需要审阅方二，并按[规则 4](../00-workflow/agent-workflow.md#规则-4开发节点按需求算) 同步节点的 API doc。
