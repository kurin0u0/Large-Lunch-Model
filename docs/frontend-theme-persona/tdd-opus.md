# 测试设计：暗色主题与 AI 娘看板娘（Opus）

本节点只交付规范和原型，所以测试都写在原型检查脚本 `tools/prototype/check_prototype.mjs` 里。运行方式：`node tools/prototype/check_prototype.mjs [--shots <dir>]`。正式实现的测试先列在第 3 节。

## 1. 先写测试，再改实现（红 → 绿）

| 顺序 | 先写的检查 | 第一次运行（红） | 实现后（绿） |
| --- | --- | --- | --- |
| 1 | 16 组暗色对比度 | 原型里没有暗色取值，只能先按提案色板算对比度 | 改用 token 后全部达标 |
| 2 | 暗色下每个界面的 `data-theme` 都是 `dark` | 失败：原型不认 `?theme=` 参数 | 加上 `setTheme` 和 hash 参数后通过 |
| 3 | 系统为暗色时页面跟随；手动选择刷新后保留 | 失败：没有读取 `prefers-color-scheme`，也没有用 localStorage | 通过 |
| 4 | 暗色截图逐页人工检查 | 首页搜索框底色是 UA 默认的灰色 | `.search input` 背景改为透明后正常 |
| 5 | 5 位 AI 娘 × 4 个页面，立绘都能加载 | 失败：还是 SVG 模板，没有 `img.mascot` | 改成图片组件和素材包后通过（20/20） |
| 6 | 聊天状态对应的表情图 | 失败 | `setChat` 里调用 `paintMascots` 后通过 |
| 7 | 选择 AI 娘后刷新仍保留 | 失败 | 写入 `llm-agent` 后通过 |
| 8 | 页面上不出现「模型：」 | 失败：原型写的是「模型：OpenAI GPT」 | 改为「角色原型：」后通过（[ADR 0014](../adr/0014-persona-not-model-switch-opus.md)） |
| 9 | 浅色截图和 v0.3 逐像素对比 | — | 只有页脚版本号不同 |

## 2. 覆盖的风险

| 风险 | 对应检查 |
| --- | --- |
| 暗色对比度不够，或描边看不清 | 第 1 条 |
| 改成 token 时把浅色也改坏了 | 第 9 条 |
| 主题选择丢失，或首屏先闪一下浅色 | 第 3 条；首屏闪烁要在正式实现里用 E2E 检查（见第 3 节 E-T2） |
| 立绘路径写错，或某位角色缺图 | 第 5 条 |
| 表情和状态对不上 | 第 6 条 |
| 让用户误以为换了模型 | 第 8 条 |
| 立绘挡住操作区或人物的脸 | 人工检查截图（AC-12） |

## 3. 正式实现时先写的测试（Vitest / RTL / Playwright）

- U-T1：`ThemeProvider` 默认取 `system`，`matchMedia` 变化时切换。
- U-T2：选择 `dark` 后写入 `localStorage.llm-theme`；重新挂载时恢复。
- U-P1：`<Mascot agent state kind>` 的 `src` 符合 `/persona/<agent>/<state>.webp`；`kind="full"` 时用 `full.webp`。
- U-P2：`<Mascot>` 渲染出 `alt=""` 和 `aria-hidden="true"`。
- U-P3：`AgentPicker` 是 radio group，每一项都有可访问名称；选择后写入 `llm-agent`。
- U-P4：聊天 reducer 把各种状态映射成表情，和规范 §3.4 的表格一致。
- U-P5：组件树里不出现 `model`、`provider` 字段，请求体里也没有。
- E-T1：Playwright 用 `colorScheme: 'dark'` 打开首页，`html[data-theme=dark]`。
- E-T2：首屏截图里不出现浅色底，验证同步脚本已经生效。
- E-P1：在「我的」页切换 AI 娘后，聊天页的名字和立绘随之改变。
- E-P2：用 axe 扫描暗色和浅色下的首页、聊天页、我的页，没有严重问题。
