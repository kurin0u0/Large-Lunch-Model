# 验收标准：前端 UI/UX 设计节点（Opus）

本节点交付的是设计规范与原型，验收对象是规范文本与原型页面。每条写明验证方式与 2026-12-19 的结果。自动检查指 `node tools/prototype/check_prototype.mjs`（Chromium，桌面 1360px 与手机 390px 两种视图）。

| # | 验收标准 | 验证方式 | 结果 |
| --- | --- | --- | --- |
| AC-1 | 原型包含 10 个界面：首页、搜门店、搜菜品、门店详情、菜品详情、问小午、登录、注册、找回密码、我的 | 自动检查逐个切换并断言对应界面可见 | 通过（20/20：10 个界面 × 2 视图） |
| AC-2 | 手机 390px 与桌面下所有界面无横向滚动 | 自动检查比较 `#device` 的 `scrollWidth` 与 `clientWidth` | 通过 |
| AC-3 | 所有可见的链接、按钮、输入框都有可访问名称 | 自动检查读取 `aria-label`、文本、`<label>` 或 placeholder | 通过 |
| AC-4 | 规范 §2.1 的文字配色对比度均 ≥ 4.5:1 | 自动检查按 WCAG 2.x 公式计算 11 组配色 | 通过（最低 4.53：`primary` 在浅天蓝底）。首轮检查发现 `#3577BD` 在暖白底仅 4.47，已改为 `#3272B6` |
| AC-5 | 原型可演示规范 §6.1 的聊天状态（17 种，“其他错误”除外），每种都有状态行，看板娘处于四种状态之一 | 自动检查逐个切换 | 通过（34/34） |
| AC-6 | 原型可演示 §6.2 目录状态（7 种，404 除外）与 §6.3 账号错误（3 种），在搜索页和门店页都有对应内容 | 自动检查逐个切换并断言至少一个状态块可见 | 通过（44/44） |
| AC-7 | 切换到外卖后，门店主行动变为“前往 Uber Eats”并显示另计费用，堂食专属元素隐藏 | 自动检查 | 通过（2/2） |
| AC-8 | 原型运行无脚本错误 | 自动检查监听 `pageerror` 与 console error（忽略字体加载） | 通过 |
| AC-9 | 普通忌口模式下，未知成分的推荐卡片显示未知警告；严格模式空结果不提供“切到普通模式” | 人工检查原型 `#chat?state=result`、`#chat?state=strict`、`#search?page=strict` | 通过 |
| AC-10 | 规范 §6 每个错误码都能在 `docs/03-specs/api/*-api.md` 或 OpenAPI 中找到出处 | 人工逐项对照，见 [API doc](api-opus.md) 映射表 | 通过 |
| AC-11 | 搜索页、菜品详情不出现看板娘；聊天、登录类页面不出现底部悉尼线稿条 | 人工检查截图 | 通过 |
| AC-12 | 仓库内 Markdown / HTML 相对链接无死链 | 链接检查脚本（解析 `](…)`、`href`、`src`） | 通过（0 个死链） |
| AC-13 | 节点文档齐全：Spec、AC、TDD、HLD、LLD、ADR、API doc、CHANGELOG、README | 对照 [Agent 规则 4](../00-workflow/agent-workflow.md) | 通过 |
| AC-14 | 未改动后端代码、迁移与 OpenAPI | `git diff --stat origin/main` 仅含 `docs/`、`tools/prototype/`、`README.md`、`CHANGELOG.md` | 通过 |
| AC-15 | 现有 CI 五项检查通过 | PR 上的 GitHub Actions | 见 PR，合并前须全绿 |

自动检查最后一次运行输出：`111 checks, 0 failed`。
