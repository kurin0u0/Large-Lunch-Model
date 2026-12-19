# ADR 0012 · 暗色主题「夜港」用语义 token 实现，默认跟随系统

**状态** 已采纳（2026-12-19，Opus）

**背景** Owner 要求增加暗色模式。v0.3 原型和规范里有不少写死的颜色，比如 `#fff` 底、`color:#fff`、状态文字色，卡片描边也直接用了 `ink`。如果只覆盖几个变量，暗色下会出现白卡片、看不见的描边和低对比度的标签。

**选项**
1. 每个组件写一份 `dark:` 变体（Tailwind `dark:` 前缀）。
2. 先把颜色收成语义 token，暗色只覆盖 token 的值。
3. 用 CSS `filter: invert` 之类的自动反色。

**决定** 选第 2 种。

- 新增这些语义 token：`canvas`、`surface`、`on-primary`、`border`、`pink-ink`、`rose`、`pink-line`、`matcha-ink`、`mustard-ink`、`unk-soft`、`dot`、`scrim`、`skyline`。
- 组件只引用 token；`:root[data-theme="dark"]` 覆盖整套值。
- 暗色配色叫「夜港」：
  - 页面底 `#121A2C`，卡片 `#1D2944`。
  - 主色 `#8CBDF0`。主色底上的文字改为深色 `#0F1A2E`，因为白字放在浅蓝底上对比度不够。
  - 描边用雾蓝 `#7487AD`，投影用 `#2A4268`。
- 主题有三个选项：`system`（默认）、`light`、`dark`。用户的选择存在本机 `localStorage` 的 `llm-theme` 键里。首屏渲染前用同步脚本设置主题，避免闪一下浅色。

**后果**
- 浅色取值不变，截图逐像素对比只有版本号一处不同。
- 暗色的 16 组对比度由 `tools/prototype/check_prototype.mjs` 计算：文字组合 ≥ 6.5，控件描边 ≥ 4.0。
- 以后新增组件不能写死颜色，否则会在暗色下出错。正式实现时可以加 lint 规则或做代码审查来把关。
- 第 1 种需要每个组件写两份样式，容易漏；第 3 种会把立绘和价格颜色一起反掉，都不采用。
