# Spec：暗色主题与 AI 娘看板娘（前端 UI/UX v0.4，Opus）

- 节点：`frontend-theme-persona`。上一个节点是 [frontend-ui-ux](../frontend-ui-ux/spec-opus.md)（v0.3）。
- 日期：2026-12-19
- 规范正文：[前端 UI/UX 设计规范 v0.4](../03-specs/frontend/frontend-ui-ux-spec-opus.md)。本节点修改了其中的 §2.1、§2.5、§3、§5、§8、§9、§10、§11。
- 设计说明：[暗色模式配色「夜港」](../02-design/frontend/dark-mode-palette-opus.md)、[五位可选 AI 娘](../02-design/frontend/ai-chan-agents-opus.md)

## 1. 目标

1. 新增暗色主题「夜港」。默认跟随系统设置，用户也可以手动选择，选择只存在本机。
2. 看板娘改用公开的 AI 娘形象，提供 GPT、Claude、Gemini、Grok、DeepSeek 五位，表情随聊天状态变化，用户可以选择其中一位。
3. 写明署名、许可和使用限制。选角色只换形象，不切换模型。

## 2. 范围

- 规范：语义颜色 token 和浅色、暗色两套取值；主题规则 T-1 到 T-6；AI 娘的来源、授权、与模型的关系、角色表、素材与状态、选择方式和出场位置；新增验收项 11 到 13。
- 原型 `docs/02-design/frontend/prototype-opus/`（v0.4）：
  - 写死的颜色全部改成 token；新增暗色主题。
  - 顶部原型工具栏加了「主题」「AI 娘」两个选择框；「我的」页面加了「我的 AI 娘」和「外观」设置。
  - 立绘全部替换，素材放在 `assets/ai-chan/`。
  - 页脚和「我的」页面显示署名。
- 检查脚本 `tools/prototype/check_prototype.mjs`：新增暗色对比度、两种主题的全页面检查、AI 娘立绘加载、表情映射、选择持久化，以及「不出现“模型：”」这几项检查。
- 截图：新增 `dark-*` 和 `agent-*` 两组。
- ADR 0012、0013、0014；ADR 0008 标记为已被取代。

## 3. 不做什么

- 不按角色切换模型厂商（见 [ADR 0014](../adr/0014-persona-not-model-switch-opus.md)）。前端不发送也不读取模型信息。
- 不写正式的 Next.js 前端代码，`apps/web/` 留到后续实现节点。
- 不改后端、迁移、OpenAPI 或 API 文档。
- 不使用 ai-chan-sheets 中作者或授权不明的条目，也不把素材用于任何商业用途。

## 4. 数据与接口变更

没有。本节点新增的两项本机存储都在浏览器里，不上传：

| 键 | 取值 | 默认 |
| --- | --- | --- |
| `llm-theme` | `system` / `light` / `dark` | `system` |
| `llm-agent` | `gpt` / `claude` / `gemini` / `grok` / `deepseek` | `gpt` |

## 5. 依赖与风险

- 授权风险：素材的许可是 CC BY-NC-SA 4.0，只能非商业使用，原始角色版权归 ZipZipPipe。加广告、收费或正式公开上线之前，必须先取得书面授权，或者换回自有形象。见 [ADR 0013](../adr/0013-public-ai-chan-personas-opus.md)。
- 误导风险：「Claude 娘」不代表回答的就是 Claude。界面不写“模型：xxx”，检查脚本会把关。
- 暗色风险：新组件如果写死颜色，在暗色下会出错。规范要求组件只能引用 token。
