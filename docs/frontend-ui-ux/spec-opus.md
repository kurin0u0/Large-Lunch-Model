# 开发节点规格：前端 UI/UX 设计（Opus）

- 节点：`frontend-ui-ux`；日期：2026-12-19（Australia/Sydney）；作者：Opus。
- 基线：`main@c2af18c`（含 Astra 后端双评审修复，V1–V12 迁移）。
- 本节点文档：[AC](ac-opus.md) · [TDD](tdd-opus.md) · [HLD](hld-opus.md) · [LLD](lld-opus.md) · [API](api-opus.md) · ADR [0008](../adr/0008-original-mascot-persona-opus.md) [0009](../adr/0009-harbour-blue-palette-opus.md) [0010](../adr/0010-docs-by-workflow-stage-opus.md) [0011](../adr/0011-dietary-mode-ui-opus.md) · [CHANGELOG](../../CHANGELOG.md)

## 目标

在写前端代码之前，把前端“长什么样、每种情况显示什么”定下来，作为后续 `apps/web` 实现和验收的唯一依据：

1. 视觉：用户确认的「港湾绘本」风格（港湾蓝主色、樱粉点缀、淡悉尼线稿），偏动漫、亲和、略萌但不过头。
2. 角色：原创看板娘「小午」（Large Lunch Model 的娘化），四种状态，出场位置受限。
3. 页面：首页、门店搜索、菜品搜索、门店详情、菜品详情、问小午、登录、注册、找回密码、我的，共 10 个界面。
4. 状态：18 种聊天状态、8 种目录状态、4 类账号错误，全部与当前后端错误码和空结果原因一一对应。
5. 文档：`docs/` 按开发环节分目录，前端规范放进 `03-specs/frontend/`。

## 范围

| 交付物 | 位置 |
| --- | --- |
| UI/UX 设计规范 v0.3（实现与验收依据） | [docs/03-specs/frontend/frontend-ui-ux-spec-opus.md](../03-specs/frontend/frontend-ui-ux-spec-opus.md) |
| 设计说明（理由、调研、取舍） | [docs/02-design/frontend/frontend-ui-ux-design-opus.md](../02-design/frontend/frontend-ui-ux-design-opus.md) |
| 可点击原型 v0.3 与截图 | [docs/02-design/frontend/prototype-opus/](../02-design/frontend/prototype-opus/) |
| 原型自动检查脚本 | [tools/prototype/check_prototype.mjs](../../tools/prototype/check_prototype.mjs) |
| 文档索引与旧路径对照 | [docs/README.md](../README.md) |

v0.2 的视觉、原型与目录重组已随 PR #3 进入 `main`；本节点补齐 v0.3 的剩余页面与状态，并补齐节点文档。

## 不做什么

- 不写 `apps/web` 前端代码，不引入 Node 依赖，不改 CI。
- 不新增或修改任何后端接口、迁移、OpenAPI 快照。
- 不做暗色模式、English 文案、Live2D / 动画立绘、多 Persona 切换。
- 不使用第三方 AI 娘立绘；正式立绘来源待用户决定。

## 数据与接口变更

无。本节点只消费现有接口，字段与错误码到界面的映射见 [API doc](api-opus.md)。

## 依赖与风险

| 项 | 说明 |
| --- | --- |
| 后端契约 | 映射基于 `main@c2af18c` 的 OpenAPI 与 `docs/03-specs/api/*`；后端再改错误码时，需同步规范 §6 |
| 立绘 | 原型是 SVG 占位稿；正式立绘需满足规范 §3.2 |
| 字体 | 依赖 Google Fonts 的 Noto Serif SC / Noto Sans SC；离线时回退系统字体 |
