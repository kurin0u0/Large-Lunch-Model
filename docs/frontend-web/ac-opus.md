# AC：React 前端应用（Opus）

验证环境：云端容器，Node 22.23、pnpm 10.28、Chromium（Playwright 1.63）、nginx 1.24。命令都在 `apps/web/` 下执行。

2026-12-20 按 Codex 和 Antigravity 的评审修改后重新验收。每一条评审意见怎么处理、用什么验证，见[评审处理记录](review-resolution-opus.md)。

按评审意见（Codex P2-12），每条结论都标明靠什么得出：

- **自动**：单测、组件测试或 e2e，CI 每次都跑。组件测试和 e2e 用 MSW mock，mock 按 Java 代码模拟了服务端的规则；
- **人工**：在浏览器里看截图或手动操作确认过，没有自动化；
- **仅 mock**：结论取决于服务端行为（幂等、账本、refresh 轮换、SSE 格式等），只在 mock 上验证过，没连真实后端；
- **待联调**：只能在真实 Java 后端、真实 Turnstile 或部署环境里确认，这次没做，列在最后一节。

## 规范第 9 节验收项

| # | 验收项 | 验证方式 | 类别 | 结果 |
| --- | --- | --- | --- | --- |
| 1 | 1280 / 390 下七类页面布局与原型一致、无横向滚动 | e2e「所有页面」在 desktop、phone 下检查 10 个页面的 `scrollWidth`；评审改动后在 1280 / 390 截图复看搜索、门店、菜品、聊天、我的 | 自动 + 人工 | 通过 |
| 2 | 无橘红主色，配色与对比度符合 §2.1 | `tokens.css` 直接取规范值；axe（含 `color-contrast`）在 10 个页面 × 2 种视图 × 浅色 / 暗色下没有 serious、critical 问题 | 自动 | 通过 |
| 3 | 悉尼线稿只出现在规定位置 | `AppShell` 在 `/chat`、`/login`、`/register`、`/forgot-password` 隐藏；截图核对 | 人工 | 通过 |
| 4 | AI 娘四种状态由 §6.1 触发，五位立绘都能加载 | `chatMachine.test.ts`：20 个状态（规范 18 个，加断流恢复 2 个）都有立绘映射；组件测试切换角色；`public/persona/*` 每位 6 张图，新增的 112 px 头像在截图里核对过 | 自动 + 人工 | 通过 |
| 5 | 搜索、菜品页不出现 AI 娘；任何位置不出现“模型：” | `catalog.test.tsx` 检查没有 `img.mascot`；e2e 10 个页面检查文本 | 自动 | 通过 |
| 6 | 价格旁有来源与时间；未知显示“未知”；未知费用不显示 0 | `facets.test.ts`（`isPriceKnown`、普通报价与起价）；`catalog.test.tsx` 推断价不显示金额；推荐卡片没有观测时间时写“观测时间见菜品页” | 自动 | 通过 |
| 7 | 忌口模式两处可切换；普通模式显示未知警告；严格空结果无放宽按钮 | `catalog.test.tsx` 严格场景、5 个排除项全部显示；`chat.test.tsx` strict 场景 | 自动 | 通过 |
| 8 | 切换堂食 / 外卖后主行动、菜单标题、来源随之切换并有提示 | e2e「切换外卖」；`catalog.test.tsx`「门店不支持当前就餐方式」 | 自动 | 通过 |
| 9 | 聊天各状态、8 种目录状态、账号错误可在 mock 下复现，重试需用户点击 | `chat.test.tsx` 10 个错误场景；`chat-flow.test.tsx` 18 项；`catalog.test.tsx` 20 项；`auth-account.test.tsx` 14 项 | 自动 · 仅 mock | 通过 |
| 10 | 键盘完成：切换 mode → 搜索 → 门店 → 菜品 → 返回 → 修改条件 → 发送 | e2e「AC 10 键盘流程」 | 自动 | 通过 |
| 11 | 暗色对比度达标、切换不改布局、首屏无浅色闪烁 | e2e「暗色：首屏无闪烁」：主题脚本改成同源外部文件后，`body` 出现时 `data-theme` 已经是 `dark`；暗色 axe 见第 2 项 | 自动 | 通过 |
| 12 | 主题与 AI 娘选择存本机、刷新保留；`system` 跟随系统 | `auth-account.test.tsx`「我的」；e2e「跟随系统暗色」 | 自动 | 通过 |
| 13 | 页脚与「我的」显示署名；素材附 README | `public/persona/README.md`（已补头像说明）；截图 | 人工 | 通过 |

## 评审后新增的验收项

| 验收项 | 验证方式 | 类别 | 结果 |
| --- | --- | --- | --- |
| 换账号后看不到上一个账号的会话、结果和草稿 | `draft.test.ts`；`chat-flow.test.tsx`「退出后换另一个账号登录」 | 自动 | 通过 |
| 续期后换成了另一个账号：旧消息不会以新账号的身份发出 | `http.test.ts`「刷新后换成了另一个账号」；`chat-flow.test.tsx`「续期后发现换成了另一个账号」 | 自动 · 仅 mock | 通过 |
| 退出没送达：本机照样清掉并提示；之后不静默续期，再登录前先补发退出 | `auth-account.test.tsx` 两项；`http.test.ts`「退出未送达时不静默刷新」 | 自动 | 通过 |
| 资料写“不含”但没人工核实时不显示成已核实；规格之间过敏原不同就分开列 | `facets.test.ts`；`catalog.test.tsx` 两项；菜品页截图 | 自动 + 人工 | 通过 |
| 门店按距离排序带参考点，没有 `near` 的请求不会发出 | mock 按 Java 规则对缺 `near` 返回 400，全部目录测试都经过它 | 自动 · 仅 mock | 通过 |
| 多轮对话每轮带最新版本，不会 `VERSION_CONFLICT` | `chat-flow.test.tsx`「多轮对话」 | 自动 · 仅 mock | 通过 |
| 网络断开后重试沿用同一个幂等键和版本；改了内容或已准入就换新键 | `chat-flow.test.tsx` 幂等四项；mock 账本按键 replay | 自动 · 仅 mock | 通过 |
| 断流后只用 GET 查原请求，不重发 POST；查不到终态时给出待查卡片 | `chat.test.ts`；`chat-flow.test.tsx` 断流恢复五项 | 自动 · 仅 mock | 通过 |
| 统一发送闸门：在途、待查、限流、并发、额度用完时都发不出去，包括历史卡片 | `chatMachine.test.ts`；`chat-flow.test.tsx` 发送闸门四项 | 自动 | 通过 |
| 外链只放行 https 和允许的主机 | `url.test.ts` 12 项 | 自动 | 通过 |
| 密码规则与 Java 一致（code point、72 字节、Unicode 字母和数字） | `authErrors.test.ts` 8 项 | 自动 | 通过 |
| 手机端能看到状态朗读区和历史会话入口；点击目标不小于 44 px | e2e「手机：聊天页能看到历史会话入口」；手机截图 | 自动 + 人工 | 通过 |
| 页面里的文案键都在 `zh-CN.json` 里 | 一次性脚本扫描 503 处 `t()`，全部存在 | 人工（脚本） | 通过 |
| 生产构建缺 Turnstile site key 时失败 | CI 先断言 `PUBLIC_TURNSTILE_SITE_KEY= pnpm build` 失败且日志提到变量名 | 自动 | 通过 |
| 生产产物里没有 MSW worker、mock 数据、内联脚本，JS 在 gzip 380 KB 以内 | `pnpm check:dist` | 自动 | 通过 |
| nginx 每个响应都带 CSP 和安全头；屏蔽 Swagger、actuator、`/internal/`、MSW worker | 容器里装 nginx 1.24：`nginx -t` 通过；curl 检查 `/`、`/chat`、`/theme-init.js`、静态资源和立绘的响应头，以及被屏蔽路径的 404；Chromium 打开真实产物 5 个页面，没有 CSP 违规 | 人工 | 通过 |

## 技术栈 §4 约束

| 约束 | 验证 | 类别 | 结果 |
| --- | --- | --- | --- |
| Access Token 不进 localStorage / sessionStorage | `http.test.ts`、`auth-account.test.tsx` 扫描两种存储；其他 tab 只经 `BroadcastChannel` 在内存里收到 token | 自动 | 通过 |
| 并发 401 只刷新一次；`REFRESH_RETRY`（401）等待后再试一次 | `http.test.ts` 12 项，含别的 tab 已换 token、刷新途中退出 | 自动 | 通过 |
| 不自动重发收费 AI 请求 | SSE 走独立 `fetch`，不经过 401 重放；断流只用 GET 查状态；重试要用户点 | 自动 · 仅 mock | 通过 |
| 登录后草稿恢复但需用户再点发送 | e2e「聊天流程」 | 自动 | 通过 |
| 退出登录清空内存 token、私人缓存、草稿并广播 | `auth-account.test.tsx` | 自动 | 通过 |
| 条件变化只做本地提示、不额外调用付费接口 | `chatMachine.test.ts`、`chat.test.tsx`；确认过的“消息 + 条件”不再重复拦截 | 自动 | 通过 |

## 工程检查

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| ESLint（0 warning） | `pnpm lint` | 通过 |
| Prettier | `pnpm format:check` | 通过 |
| TypeScript strict | `pnpm typecheck` | 通过 |
| 单元与组件测试 | `pnpm test:coverage` | 17 个文件 268 项全部通过；语句 81.6%、分支 74.8%、函数 79.2%、行 84.9%（门槛 70 / 60 / 65 / 70） |
| 生产构建防护 | `PUBLIC_TURNSTILE_SITE_KEY= pnpm build` | 按预期失败，提示缺 site key |
| 生产构建 | `pnpm build:check`、`pnpm check:dist` | 通过；合计 973 KB（gzip 323 KB），其中 JS 926 KB（gzip 310 KB，预算 380 KB）；没有 MSW worker 和 mock 数据 |
| 端到端 | `pnpm e2e` | 58 项：53 通过，5 项按设计只在一种视图下跑（4 项只跑桌面，1 项只跑手机） |

## 待联调

下面几项需要真实后端或部署环境，这次没有做，合入后单独安排：

| 项 | 为什么 mock 不够 | 怎么验 |
| --- | --- | --- |
| 多个 tab 同时续期不互相吊销 | mock 的“Cookie”和账本在每个 tab 里各有一份，模拟不了跨 tab 共享的 refresh 轮换 | 连 Java local，开两个 tab 等 Access Token 过期后同时操作，确认只发一次 `/auth/refresh`，两个 tab 都保持登录 |
| 幂等 replay、并发、额度和空结果不扣费 | 账本、Redis 计数器和扣费都在 Java 里，mock 只是按代码模拟 | 连 Java local，跑一遍断网重试、同时发两条、额度用完、空候选 |
| SSE 真实格式与断流 | mock 流由 MSW 生成，没有经过 Spring 和 nginx 的缓冲 | 经 nginx 连 Java，中途断开网络，确认恢复只发 GET |
| 本地开发 `Origin` 放行 | 需要 Java 的 `AUTH_ALLOWED_ORIGINS` | `pnpm dev`（3000 端口）连 Java local 登录 |
| 真实 Turnstile | 测试和 e2e 都用 mock Turnstile | 用测试 site key 和 secret 跑一遍登录、注册、聊天 |
| CSP 在 Cloudflare 后的表现 | 容器里只验证了 nginx 直出 | 部署后检查响应头和浏览器控制台 |
