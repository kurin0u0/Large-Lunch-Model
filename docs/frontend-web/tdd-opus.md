# TDD：React 前端应用（Opus）

## 1. 策略

| 层 | 工具 | 放哪 | 测什么 |
| --- | --- | --- | --- |
| 纯函数 | Vitest | `src/**/__tests__/*.test.ts` | 长度与字节、金额、时间时区、过敏原归类、警告解析、SSE 解析、错误码、URL 条件、草稿 TTL、聊天状态机 |
| 网络层 | Vitest + MSW（node） | `src/api/__tests__/http.test.ts` | 刷新单飞、`REFRESH_RETRY`、401 重放一次、网络错误、token 不落盘 |
| 组件 / 页面 | Vitest + RTL + MSW，真实路由表 | `src/features/__tests__/*.test.tsx`，辅助 `src/test/render.tsx` | 每个页面的主要状态与错误，按 mock 场景切换 |
| 端到端 | Playwright + axe-core，mock 构建 | `e2e/app.spec.ts` | 桌面 1280 与手机 390、无横向滚动、无障碍、暗色无闪烁、键盘全流程、登录回来草稿恢复 |

原则：先写状态机和纯函数的用例（规范 §6.1 状态表逐行变成断言），再写页面；重试只靠用户点击，所以测试里没有任何自动重试的断言例外。

## 2. 用例清单与覆盖的风险

| 风险 | 用例 | 文件 |
| --- | --- | --- |
| 前端放行了后端会拒绝的长消息，或反过来 | 2000 / 2001 code point；1500 个中文 4500 字节；引号、反斜杠、换行、控制字符的转义字节与 Java 一致 | `lib/__tests__/text.test.ts` |
| 价格用浮点算错、推断价被当成真实价 | `formatMoney` 补零；`normaliseBudget` 合法与非法输入；`isPriceKnown` 五种组合 | `money.test.ts`、`facets.test.ts` |
| 时区显示错 | 悉尼、上海、午夜 00:00、非法值 | `time.test.ts` |
| 未知被当成不含 | `classifyFacets`：菜单写“不含”但未核实归入未知栏 | `facets.test.ts` |
| SSE 分包、CRLF、心跳导致丢事件 | 跨 chunk、CRLF、注释、无空行结尾 | `api/__tests__/sse.test.ts` |
| 错误码与 `Retry-After` 解析 | 秒数、HTTP 日期、无响应体兜底 | `errors.test.ts` |
| 状态表实现漏项 | 18 个状态都有状态行文案、立绘映射；13 个错误码映射；限流倒计时、额度禁用、并发等待、`retryable=false` 无重试、`done` 兜底 | `features/chat/__tests__/chatMachine.test.ts` |
| 自然语言改条件被静默执行 | 6 类提示命中、普通口味不触发 | 同上 |
| 刷新风暴、token 落盘 | 3 个并发只发 1 次；`REFRESH_RETRY` 800 ms 后重试；失败清会话；401 重放一次不循环 | `api/__tests__/http.test.ts` |
| 草稿泄漏或永久保留 | 30 分钟过期、空白删除、只用 sessionStorage | `stores/__tests__/draft.test.ts` |
| URL 条件丢失或带坐标 | 往返一致、非法值回落、不含坐标、普通模式不传 `allergenMode` | `catalog/__tests__/filters.test.ts` |
| 目录 8 种状态 | 正常、加载、无结果、严格空（无放宽按钮）、必选项不全、`DATA_CHANGED` 重载、错误可重试、概览未就绪、404 | `features/__tests__/catalog.test.tsx` |
| 聊天各状态 | 未登录、正常结果（URL 变成会话、无“模型：”）、条件确认、超长、10 个错误场景、额度无重试、历史失效、换角色 | `features/__tests__/chat.test.tsx` |
| 账号 | 登录成功 token 只在内存、密码错误、邮箱格式、注册三步与整段粘贴验证码、验证码错误、邮件失败；我的页额度、主题、角色、退出清空 | `features/__tests__/auth-account.test.tsx` |
| 布局与无障碍回归 | 8 页 × 2 视图横向滚动与 axe serious / critical；暗色首帧；跟随系统；URL 刷新保留；外卖切换；AC 10 键盘流程；跳到正文 | `e2e/app.spec.ts` |

## 3. 运行结果（2026-12-19）

```text
pnpm test:coverage
 Test Files  13 passed (13)
      Tests  178 passed (178)
All files  |  79 % Stmts | 72 % Branch | 74 % Funcs | 82 % Lines

pnpm e2e --trace off
  4 skipped
  28 passed
```

覆盖率门槛写在 `vitest.config.ts`：行 70、函数 65、分支 60、语句 70。

## 4. 开发中由测试发现并修复的问题

- 消息字节数：最初按“两层 JSON 再去引号”估算，`'a'` 会算成 3 字节，比后端严。改成与 Java `Turn.messageBytes` 相同的算法。
- 筛选的预算滑块手柄没有可访问名称（axe `aria-input-field-name`），改用 `ariaLabelledByForHandle`。
- 登录回来后“草稿已恢复”提示在发送后仍然显示，改成只在还没发送时显示。
- 流式接口在 Access Token 过期时返回 401，原来会直接显示“登录后才能问”。改成静默续期后提示用户点“重试”，不自动重发。
- 真实构建里仍带着 mock 数据的异步包：`PUBLIC_API_MOCK` 未设置时没有被替换成常量。改为在 `rsbuild.config.ts` 给默认值，真实构建不再包含 MSW 和 mock 数据。
