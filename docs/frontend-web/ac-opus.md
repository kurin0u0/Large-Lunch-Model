# AC：React 前端应用（Opus）

验证环境：云端容器，Node 22.23、pnpm 10.28、Chromium（Playwright 1.63）。命令都在 `apps/web/` 下执行。

## 规范第 9 节验收项

| # | 验收项 | 验证方式 | 结果 |
| --- | --- | --- | --- |
| 1 | 1280 / 390 下七类页面布局与原型一致、无横向滚动 | `e2e/app.spec.ts`「所有页面」在 desktop、phone 两个 project 下检查 8 个页面的 `scrollWidth`；人工对照原型截图 | 通过 |
| 2 | 无橘红主色，配色与对比度符合 §2.1 | `tokens.css` 直接取规范值；axe `color-contrast` 在 8 个页面 × 2 视图无 serious 问题 | 通过 |
| 3 | 悉尼线稿只出现在规定位置 | `AppShell` 在 `/chat`、`/login`、`/register`、`/forgot-password` 隐藏；人工截图核对 | 通过 |
| 4 | AI 娘四种状态由 §6.1 触发，五位立绘都能加载 | `chatMachine.test.ts` 18 种状态 → 立绘状态；聊天组件测试切换角色；`public/persona/*` 25 张图 | 通过 |
| 5 | 搜索、菜品页不出现 AI 娘；任何位置不出现“模型：” | `catalog.test.tsx` 检查无 `img.mascot`；组件测试与 e2e 全页面检查文本 | 通过 |
| 6 | 价格旁有来源与时间；未知显示“未知”；未知费用不显示 0 | `facets.test.ts`（`isPriceKnown`）；`catalog.test.tsx` 推断价不显示金额 | 通过 |
| 7 | 忌口模式两处可切换；普通模式显示未知警告；严格空结果无放宽按钮 | `catalog.test.tsx` 严格场景；`chat.test.tsx` strict 场景；条件对话框截图 | 通过 |
| 8 | 切换堂食 / 外卖后主行动、菜单标题、来源随之切换并有提示 | e2e「切换外卖」 | 通过 |
| 9 | 18 种聊天状态、8 种目录状态、账号错误可在 mock 下复现，重试需用户点击 | Mock 场景面板；`chat.test.tsx` 10 个错误场景 + 登录 / 确认 / 超长 / 历史失效；`catalog.test.tsx` 8 种目录状态；`auth-account.test.tsx` 账号错误 | 通过 |
| 10 | 键盘完成：切换 mode → 搜索 → 门店 → 菜品 → 返回 → 修改条件 → 发送 | e2e「AC 10 键盘流程」 | 通过 |
| 11 | 暗色对比度达标、切换不改布局、首屏无浅色闪烁 | e2e「暗色：首屏无闪烁」在 `commit` 时刻已是 `data-theme=dark`；axe 检查 | 通过 |
| 12 | 主题与 AI 娘选择存本机、刷新保留；`system` 跟随系统 | `auth-account.test.tsx`「我的」；e2e「跟随系统暗色」 | 通过 |
| 13 | 页脚与「我的」显示署名；素材附 README | `public/persona/README.md`；页面截图 | 通过 |

## 技术栈 §4 约束

| 约束 | 验证 | 结果 |
| --- | --- | --- |
| Access Token 不进 localStorage / sessionStorage | `http.test.ts`、`auth-account.test.tsx` 扫描两种存储 | 通过 |
| 并发 401 只刷新一次；`REFRESH_RETRY` 等待后再试一次 | `http.test.ts` | 通过 |
| 不自动重发收费 AI 请求 | SSE 走独立 `fetch`，不经过 401 重放；网络错误只查状态，不重发（`chat.ts`、`ChatPage.tsx`） | 通过（代码审查） |
| 登录后草稿恢复但需用户再点发送 | e2e「聊天流程」 | 通过 |
| 退出登录清空内存 token、私人缓存、草稿并广播 | `auth-account.test.tsx` | 通过 |
| 条件变化只做本地提示、不额外调用付费接口 | `chatMachine.test.ts`、`chat.test.tsx` | 通过 |

## 工程检查

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| ESLint（0 warning） | `pnpm lint` | 通过 |
| Prettier | `pnpm format:check` | 通过 |
| TypeScript strict | `pnpm typecheck` | 通过 |
| 单元与组件测试 | `pnpm test:coverage` | 13 个文件 178 项全部通过；语句 79%、分支 72%、函数 74%、行 82%（门槛 70 / 60 / 65 / 70） |
| 构建 | `pnpm build`、`pnpm build:mock` | 通过；真实构建合计 957 KB（gzip 318 KB），不含 MSW 与 mock 数据 |
| 端到端 | `pnpm e2e` | 32 项：28 通过，4 项按设计只在桌面跑（手机跳过） |
