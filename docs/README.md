# 文档目录

文档按开发流程环节分文件夹，编号即阅读顺序。每个环节先读“规范 / 定稿”，再按需看提案与评审。

| 文件夹 | 环节 | 放什么 |
| --- | --- | --- |
| [00-workflow](00-workflow/) | 协作流程 | 角色分工、每张单的流程、发布审批，Agent 分支、提交、PR 规则 |
| [01-requirements](01-requirements/) | 需求与规划 | 产品范围、User Stories、数据要求、交付模式 |
| [02-design](02-design/) | 方案设计 | 各方向的设计提案、对照方案与最终设计；按 `frontend/`、`backend/`、`data-mining/` 分 |
| [03-specs](03-specs/) | 规范与契约 | 已定稿、可据以实现和验收的规范；按 `frontend/`、`api/`、`data/` 分 |
| [04-reviews](04-reviews/) | 评审 | 代码与方案的同行评审记录 |
| [05-delivery](05-delivery/) | 开发、交付与部署 | 本地开发、CI/CD、部署要求；发布报告放 `releases/` |
| `06-post-launch` | 上线后 | 上线后的数据分析和复盘；第一次复盘时建这个目录 |

全局技术约束在仓库根目录的 [tech-stack-requirements.md](../tech-stack-requirements.md)，OpenAPI 契约在 [contracts/openapi/](../contracts/openapi/)。

## 00 协作流程

- [多 Agent 协作流程 v2（Opus）](00-workflow/collaboration-process-opus.md)：角色泳道、需求到上线后的六个阶段、每张单的合并闭环；原图 [collaboration-flow.webp](00-workflow/collaboration-flow.webp)
- [Agent 分支、提交与文档命名规则](00-workflow/agent-workflow.md)
- 需求、数据需求单、派活单用 GitHub Issue 模板，PR 用 [PR 模板](../.github/pull_request_template.md)

## 01 需求与规划

- [开发计划与里程碑（Opus）](01-requirements/development-plan-opus.md)

- [Sprint 1 MVP、用户流程与 User Stories](01-requirements/sprint-1-mvp-and-user-stories.md)
- [数据要求](01-requirements/data-requirements.md)
- [澳洲、美国、中国交付实践与团队组织对比](01-requirements/delivery-model-comparison-au-us-cn.md)

## 02 方案设计

**前端**

- [前端 UI/UX 设计说明（Opus）](02-design/frontend/frontend-ui-ux-design-opus.md)：视觉方向、看板娘设定理由、参考调研
- [可点击原型 v0.4（Opus）](02-design/frontend/prototype-opus/index.html)：浏览器直接打开；截图在 [screenshots/](02-design/frontend/prototype-opus/screenshots/)；自动检查 [check_prototype.mjs](../tools/prototype/check_prototype.mjs)
- [暗色模式配色「夜港」（Opus）](02-design/frontend/dark-mode-palette-opus.md)：配色已确认；原型顶部「主题」可切换，截图以 `dark-` 开头
- [看板娘改用公开 AI 娘、五位可选（Opus）](02-design/frontend/ai-chan-agents-opus.md)：已确认，只换形象不换模型；素材署名见 [assets/ai-chan](02-design/frontend/prototype-opus/assets/ai-chan/README.md)

**后端**

- [后端最终设计与交付边界（Astra）](02-design/backend/backend-final-astra.md)：当前实现基线
- [后端开发提案（Opus）](02-design/backend/backend-development-proposal-opus.md)、[后端开发提案（Neon）](02-design/backend/backend-development-proposal-neon.md)：被最终设计合并的两份草稿

**数据挖掘**

- [数据挖掘设计草案（Neon）](02-design/data-mining/data-mining-enrichment-design-neon.md) → [Opus 评审版](02-design/data-mining/data-mining-enrichment-design-opus.md)

## 03 规范与契约

**前端**

- [前端 UI/UX 设计规范 v0.4（Opus）](03-specs/frontend/frontend-ui-ux-spec-opus.md)；实现在 [apps/web/](../apps/web/README.md)

**接口**

- [认证与角色管理](03-specs/api/auth-api.md)
- [目录查询、导入与发布](03-specs/api/catalog-api.md)
- [会话、推荐与结算](03-specs/api/recommendation-api.md)

**数据**

- [已采集数据格式规范](03-specs/data/collected-data-spec.md)
- [已标注数据与 CV 识别规范](03-specs/data/annotated-data-spec.md)
- [数据挖掘 V5 规范（Neon）](03-specs/data/data-mining-v5-spec-neon.md)（当前）
- [数据挖掘 V4 规范](03-specs/data/data-mining-enrichment-spec.md)（历史归档）

## 04 评审

- [Claude Code 后端 CR（Opus）](04-reviews/backend-code-review-opus.md)、[Antigravity 后端 CR（Gemini Neon）](04-reviews/backend-code-review-neon.md)
- [逐项验收结论（Astra）](backend-review/ac-astra.md)
- [Codex React 前端 CR（Astra）](04-reviews/frontend-web-review-astra.md)、[Antigravity React 前端 CR（Gemini Neon）](04-reviews/frontend-web-review-neon.md)；处理结果见[评审处理记录（Opus）](frontend-web/review-resolution-opus.md)
- [Antigravity 协作流程 v2 审阅（Gemini Neon）](04-reviews/collaboration-workflow-review-neon.md)、[复查（Gemini Neon）](04-reviews/collaboration-workflow-rereview-neon.md)；Owner 确认后的小单（PR #10）：[审阅（Gemini Neon）](04-reviews/confirm-workflow-rules-review-neon.md)、[复查（Gemini Neon）](04-reviews/confirm-workflow-rules-rereview-neon.md)；处理结果见[审阅意见处理记录（Opus）](collaboration-workflow/review-resolution-opus.md)
- [Antigravity GitHub 原生协作契约单审阅（Gemini Neon）](04-reviews/github-native-workflow-review-neon.md)、[Codex 审阅（Astra）](04-reviews/github-native-workflow-review-astra.md)；第二轮复查：[Gemini Neon](04-reviews/github-native-workflow-rereview-neon.md)、[Astra](04-reviews/github-native-workflow-rereview-astra.md)；第三轮复查：[Gemini Neon](04-reviews/github-native-workflow-rereview2-neon.md)、[Astra](04-reviews/github-native-workflow-rereview2-astra.md)；第四轮复查：[Gemini Neon](04-reviews/github-native-workflow-rereview3-neon.md)、[Astra](04-reviews/github-native-workflow-rereview3-astra.md)；第五轮复查：[Gemini Neon](04-reviews/github-native-workflow-rereview4-neon.md)、[Astra](04-reviews/github-native-workflow-rereview4-astra.md)；第六轮复查：[Gemini Neon](04-reviews/github-native-workflow-rereview5-neon.md)、[Astra](04-reviews/github-native-workflow-rereview5-astra.md)；第七轮复查：[Gemini Neon](04-reviews/github-native-workflow-rereview6-neon.md)、[Astra](04-reviews/github-native-workflow-rereview6-astra.md)；第八轮复查：[Gemini Neon](04-reviews/github-native-workflow-rereview7-neon.md)、[Astra](04-reviews/github-native-workflow-rereview7-astra.md)；第九轮复查：[Gemini Neon](04-reviews/github-native-workflow-rereview8-neon.md)、[Astra](04-reviews/github-native-workflow-rereview8-astra.md)；第十轮复查：[Gemini Neon](04-reviews/github-native-workflow-rereview9-neon.md)、[Astra](04-reviews/github-native-workflow-rereview9-astra.md)；第十一轮复查：[Gemini Neon](04-reviews/github-native-workflow-rereview10-neon.md)、[Astra](04-reviews/github-native-workflow-rereview10-astra.md)；第十二轮复查：[Gemini Neon](04-reviews/github-native-workflow-rereview11-neon.md)、[Astra](04-reviews/github-native-workflow-rereview11-astra.md)；第十三轮复查：[Gemini Neon](04-reviews/github-native-workflow-rereview12-neon.md)、[Astra](04-reviews/github-native-workflow-rereview12-astra.md)；第十四轮复查：[Gemini Neon](04-reviews/github-native-workflow-rereview13-neon.md)、[Astra](04-reviews/github-native-workflow-rereview13-astra.md)；处理结果见[审阅意见处理记录（Opus）](github-native-workflow/review-resolution-opus.md)

- [数据挖掘 V5 审阅（Astra）](04-reviews/data-mining-v5-review-astra.md)
- [数据挖掘 V5 评审（Opus）](04-reviews/data-mining-v5-review-opus.md)

## 05 开发、交付与部署

- [本地开发要求](05-delivery/local-development.md)
- [后端 CI/CD 与部署手册](05-delivery/backend-delivery.md)
- [VPS 与 Cloudflare 部署要求](05-delivery/deployment-requirements.md)

## 开发节点与技术决策

- [后端双评审修复](backend-review/spec-astra.md) · [AC](backend-review/ac-astra.md) · [TDD](backend-review/tdd-astra.md) · [HLD](backend-review/hld-astra.md) · [LLD](backend-review/lld-astra.md) · [API](backend-review/api-astra.md)
- [前端 UI/UX 设计](frontend-ui-ux/spec-opus.md) · [AC](frontend-ui-ux/ac-opus.md) · [TDD](frontend-ui-ux/tdd-opus.md) · [HLD](frontend-ui-ux/hld-opus.md) · [LLD](frontend-ui-ux/lld-opus.md) · [API](frontend-ui-ux/api-opus.md)
- [暗色主题与 AI 娘看板娘](frontend-theme-persona/spec-opus.md) · [AC](frontend-theme-persona/ac-opus.md) · [TDD](frontend-theme-persona/tdd-opus.md) · [HLD](frontend-theme-persona/hld-opus.md) · [LLD](frontend-theme-persona/lld-opus.md) · [API](frontend-theme-persona/api-opus.md)
- [React 前端应用](frontend-web/spec-opus.md) · [AC](frontend-web/ac-opus.md) · [TDD](frontend-web/tdd-opus.md) · [HLD](frontend-web/hld-opus.md) · [LLD](frontend-web/lld-opus.md) · [API](frontend-web/api-opus.md) · [评审处理记录](frontend-web/review-resolution-opus.md)
- [多 Agent 协作流程 v2](collaboration-workflow/spec-opus.md) · [AC](collaboration-workflow/ac-opus.md) · [TDD](collaboration-workflow/tdd-opus.md) · [HLD](collaboration-workflow/hld-opus.md) · [LLD](collaboration-workflow/lld-opus.md) · [API](collaboration-workflow/api-opus.md) · [审阅意见处理记录](collaboration-workflow/review-resolution-opus.md)
- [GitHub 原生协作](github-native-workflow/spec-opus.md) · [AC](github-native-workflow/ac-opus.md) · [TDD](github-native-workflow/tdd-opus.md) · [HLD](github-native-workflow/hld-opus.md) · [LLD](github-native-workflow/lld-opus.md) · [API](github-native-workflow/api-opus.md) · [ADR 0024](adr/0024-role-github-apps-and-native-review-opus.md) · [ADR 0025](adr/0025-rulesets-board-and-milestones-opus.md) · [ADR 0026](adr/0026-credentials-only-in-reviewed-main-opus.md) · [审阅意见处理记录](github-native-workflow/review-resolution-opus.md)
- [ADR](adr/) · [CHANGELOG](../CHANGELOG.md) · [项目入口](../README.md)

## 新文档放哪里

节点文档按[规则 4](00-workflow/agent-workflow.md#规则-4开发节点按需求算) 放在 `docs/<node>/`，技术决策统一放在 `docs/adr/`。各阶段产出放哪里见[协作流程第 10 节](00-workflow/collaboration-process-opus.md#10-产出放哪里)，其他材料按下列步骤归档。

1. 先判断环节：数据报告放 `01-requirements/data-reports/`；三份方案、合成方案和设计稿放 `02-design/<方向>/`；定稿、可验收的放 `03-specs/<方向>/`；评审记录放 `04-reviews/`；发布报告放 `05-delivery/releases/`；上线后的分析和复盘放 `06-post-launch/`。
2. 文件名保留模型后缀（`-opus`、`-neon`、`-astra`），见 [Agent 规则](00-workflow/agent-workflow.md)。
3. 新增或移动文档时同步更新本页和根 [README](../README.md) 的文档表，并检查相对链接。

## 旧路径对照（2026-12-19 重组）

此次只移动文件、更新了相对链接，未改动正文。评审等历史记录里以纯文本写的旧路径（如 `docs/data-mining-v5-spec-neon.md:123`）保留原样，按下表查找新位置。Flyway 迁移 SQL 注释中的旧路径也保留原样，以免改变迁移校验和。

| 旧路径 | 新路径 |
| --- | --- |
| `docs/agent-workflow.md` | `docs/00-workflow/agent-workflow.md` |
| `docs/sprint-1-mvp-and-user-stories.md` | `docs/01-requirements/sprint-1-mvp-and-user-stories.md` |
| `docs/data-requirements.md` | `docs/01-requirements/data-requirements.md` |
| `docs/delivery-model-comparison-au-us-cn.md` | `docs/01-requirements/delivery-model-comparison-au-us-cn.md` |
| `docs/frontend-ui-ux-design-opus.md` | `docs/02-design/frontend/frontend-ui-ux-design-opus.md` |
| `design/prototype-opus/` | `docs/02-design/frontend/prototype-opus/` |
| `docs/backend-final-astra.md` | `docs/02-design/backend/backend-final-astra.md` |
| `docs/backend-development-proposal-opus.md` | `docs/02-design/backend/backend-development-proposal-opus.md` |
| `docs/backend-development-proposal-neon.md` | `docs/02-design/backend/backend-development-proposal-neon.md` |
| `docs/data-mining-enrichment-design-neon.md` | `docs/02-design/data-mining/data-mining-enrichment-design-neon.md` |
| `docs/data-mining-enrichment-design-opus.md` | `docs/02-design/data-mining/data-mining-enrichment-design-opus.md` |
| `docs/auth-api.md` | `docs/03-specs/api/auth-api.md` |
| `docs/catalog-api.md` | `docs/03-specs/api/catalog-api.md` |
| `docs/recommendation-api.md` | `docs/03-specs/api/recommendation-api.md` |
| `docs/collected-data-spec.md` | `docs/03-specs/data/collected-data-spec.md` |
| `docs/annotated-data-spec.md` | `docs/03-specs/data/annotated-data-spec.md` |
| `docs/data-mining-enrichment-spec.md` | `docs/03-specs/data/data-mining-enrichment-spec.md` |
| `docs/data-mining-v5-spec-neon.md` | `docs/03-specs/data/data-mining-v5-spec-neon.md` |
| `docs/data-mining-v5-review-astra.md` | `docs/04-reviews/data-mining-v5-review-astra.md` |
| `docs/data-mining-v5-review-opus.md` | `docs/04-reviews/data-mining-v5-review-opus.md` |
| `docs/local-development.md` | `docs/05-delivery/local-development.md` |
| `docs/backend-delivery.md` | `docs/05-delivery/backend-delivery.md` |
| `docs/deployment-requirements.md` | `docs/05-delivery/deployment-requirements.md` |
| `docs/backend-code-review-neon.md` | `docs/04-reviews/backend-code-review-neon.md` |
| `docs/backend-code-review-opus.md` | `docs/04-reviews/backend-code-review-opus.md` |
| `docs/development-plan-opus.md` | `docs/01-requirements/development-plan-opus.md` |
