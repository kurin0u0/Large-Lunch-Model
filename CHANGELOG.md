# Changelog

每次合并 `main` 即完成一个开发节点，在最上方追加一节。格式：

```text
## <日期> · <节点名> · <模型名>
- 新增 / 变更 / 修复 / 移除：……
- 节点文档：docs/<node>/
```

## 2026-12-19 · React 前端应用 · opus

- 新增：`apps/web/` 前端应用，实现规范 v0.4 的全部页面：首页、搜索（门店 / 菜品）、门店、菜品、问 AI 娘、登录、注册、找回密码、我的，桌面与手机两种布局，浅色与暗色「夜港」，五位 AI 娘。
- 决定：技术栈改为 React 19 + Rsbuild（Rspack）+ React Router 7 + Ant Design 6 + TanStack Query 5 + Zustand + Axios + i18next，贴近国内大厂实践（[ADR 0015](docs/adr/0015-react-frontend-stack-opus.md)）；首版是 CSR SPA，不做 SSR，附 Nginx 参考配置（[ADR 0016](docs/adr/0016-csr-spa-opus.md)）；先对 MSW mock 开发，后端代码不动（[ADR 0017](docs/adr/0017-msw-mock-first-opus.md)）。
- 新增：Mock 场景面板，可逐一复现 18 种聊天状态、8 种目录状态和全部账号错误。mock 数据全部虚构。
- 新增：Vitest + React Testing Library 178 项测试（覆盖率语句 79%、分支 72%），Playwright 端到端 32 项（桌面 + 手机，含 axe 无障碍与规范 AC 10 键盘全流程）；CI 增加 `web` 任务。
- 修复：前端消息字节数改为与 Java `Turn.messageBytes` 相同的算法。
- 说明：本节点没有后端、迁移或 API 变更；前端用到的接口与需要后端确认的缺口见 [API 说明](docs/frontend-web/api-opus.md)。节点文档：[docs/frontend-web/](docs/frontend-web/spec-opus.md)。

## 2026-12-19 · 暗色主题与 AI 娘看板娘 · opus

- 新增：暗色主题「夜港」。原型里写死的颜色全部改成语义 token，暗色只覆盖 token 的值，浅色效果不变。默认跟随系统设置，也可以在「我的 → 外观」里手动选，选择存在本机（[ADR 0012](docs/adr/0012-dark-theme-tokens-opus.md)）。
- 变更：看板娘改用公开的 AI 娘形象（[lmy414/ai-chan-sheets](https://github.com/lmy414/ai-chan-sheets)，原作 ZipZipPipe，CC BY-NC-SA 4.0，只能非商业使用）。共有 GPT、Claude、Gemini、Grok、DeepSeek 五位可选，聊天时的表情会跟着状态变化，页脚和「我的」页面显示署名（[ADR 0013](docs/adr/0013-public-ai-chan-personas-opus.md)）。原创「小午」不再使用，[ADR 0008](docs/adr/0008-original-mascot-persona-opus.md) 已被取代。
- 决定：选哪位 AI 娘只影响形象，不切换模型。界面不显示「模型：xxx」。按角色切换模型的事以后再定（[ADR 0014](docs/adr/0014-persona-not-model-switch-opus.md)）。
- 变更：[规范升到 v0.4](docs/03-specs/frontend/frontend-ui-ux-spec-opus.md)，[原型升到 v0.4](docs/02-design/frontend/prototype-opus/index.html)。检查脚本增加了暗色对比度、两种主题下的全部页面、AI 娘立绘与表情、选择记忆等检查，共 257 项，全部通过。
- 说明：本节点没有后端、迁移或 API 变更。节点文档见 [docs/frontend-theme-persona/](docs/frontend-theme-persona/spec-opus.md)。

## 2026-12-19 · 前端 UI/UX 设计 · opus

- 新增：[前端 UI/UX 设计规范 v0.3](docs/03-specs/frontend/frontend-ui-ux-spec-opus.md)，在用户确认的 v0.2 视觉（港湾蓝主色、樱粉点缀、淡悉尼线稿、原创看板娘「小午」）基础上，补齐菜品搜索、登录、找回密码、“我的”4 个界面，以及 18 种聊天状态、8 种目录状态和账号错误的界面。
- 变更：对齐当前后端。忌口分普通 / 严格两种模式，普通模式必须展示未知警告，严格空结果不提供放宽入口（[ADR 0011](docs/adr/0011-dietary-mode-ui-opus.md)）；营业时间超过 90 天显示未知；外卖模式切换主行动与另计费用；目录翻页遇到 `DATA_CHANGED` 从第一页重载；消息按 2,000 字与 4,000 字节限制；补充限流、并发与历史结果失效等状态。
- 变更：主色由 `#3577BD` 微调为 `#3272B6`，在暖白底上的对比度从 4.47 提高到 4.80（[ADR 0009](docs/adr/0009-harbour-blue-palette-opus.md)）。
- 新增：[原型 v0.3](docs/02-design/frontend/prototype-opus/index.html)（10 个界面，可切换状态与手机视图）和自动检查 [tools/prototype/check_prototype.mjs](tools/prototype/check_prototype.mjs)，111 项检查全部通过。
- 新增：ADR [0008 原创看板娘](docs/adr/0008-original-mascot-persona-opus.md)、[0009 配色](docs/adr/0009-harbour-blue-palette-opus.md)、[0010 文档按环节分目录](docs/adr/0010-docs-by-workflow-stage-opus.md)、[0011 忌口模式界面](docs/adr/0011-dietary-mode-ui-opus.md)。
- 说明：本节点没有后端、迁移或 API 变更。节点文档：[docs/frontend-ui-ux/](docs/frontend-ui-ux/spec-opus.md)。

## 2026-12-19 · 后端双评审修复 · astra

- 合入 Opus 开发计划、提交规则和后端 CR，保留 Gemini Neon 针对含 V10 的基线所做的独立评审。[验收表](docs/backend-review/ac-astra.md) 逐项记录处理结果和范围。
- 新增 V11、批量核实 API、发布职责分离、目录条件 GET 和显式营业证据时间。普通模式保留未知项警告，严格模式不放宽。选中规格的核实变化会让过时的结果失效，无关规格的变更不打断推荐。
- 修复并发 refresh、邮箱限流、邮件失败补偿与 SSE 结果重放。Agent 信息增加有界缓存，模型快照由启动配置与 allowlist 控制。
- 新增 V12，隔离并发与待核账预留，允许记录超预估回执。修复 CORS、同一会话轮换、断线取消、严格饮食证据与跨版本复核。队列支持分页。
- 合入 Opus 的前端设计、交互原型和按开发阶段整理的[文档索引](docs/README.md)。
- 构建限定 JDK 21，非 local JDBC 与独立迁移要求 TLS。CI 增加 V9–V12 schema 断言和双实例回归。参见 [节点规格](docs/backend-review/spec-astra.md) 与 [API 变更](docs/backend-review/api-astra.md)。

## 2026-12-14 · 开发计划、协作规则与后端审阅 · opus

- 新增：[开发计划书](docs/01-requirements/development-plan-opus.md)，梳理现状差距与 M0–M5 里程碑。
- 变更：[Agent 分支、提交与文档命名规则](docs/00-workflow/agent-workflow.md) 增加文档文件名 `-模型名` 后缀、先开分支再提交，以及"每次合并 `main` 都是一个开发节点、须带齐节点文档"的规则；同步 `CONTRIBUTING.md`、`README.md`，新增 `AGENTS.md` 与 `CLAUDE.md`。
- 新增：[后端代码审阅](docs/04-reviews/backend-code-review-opus.md)，对照设计列出实现差异，给出 2 个 P1、12 个 P2 问题与修改建议。
- 说明：本条之前的历史变更见 Git 提交记录与 README 中各节点说明。
