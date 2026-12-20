# TDD：React 前端应用（Opus）

## 1. 策略

| 层 | 工具 | 放哪 | 测什么 |
| --- | --- | --- | --- |
| 纯函数 | Vitest | `src/**/__tests__/*.test.ts` | 长度与字节、金额、时间时区、过敏原归类、警告解析、SSE 解析、错误码、URL 条件、外链白名单、密码规则、草稿归属与 TTL、聊天状态机 |
| 网络层 | Vitest + MSW（node） | `src/api/__tests__/http.test.ts`、`chat.test.ts` | 刷新单飞与跨 tab 判断、身份纪元、`REFRESH_RETRY`、401 重放一次、公开接口不带 Bearer；SSE 流结局、envelope 校验、只 GET 的状态查询 |
| 组件 / 页面 | Vitest + RTL + MSW，真实路由表 | `src/features/__tests__/*.test.tsx`，辅助 `src/test/render.tsx` | 每个页面的主要状态与错误；聊天的幂等键、断流恢复、发送闸门、身份变化 |
| 端到端 | Playwright + axe-core，mock 构建 | `e2e/app.spec.ts` | 桌面 1280 与手机 390、无横向滚动、浅色和暗色无障碍、暗色无闪烁、键盘全流程、登录回来草稿恢复、手机历史入口 |
| 产物 | Node 脚本 | `scripts/check-dist.mjs` | 真实构建不带 MSW worker、mock 数据和内联脚本，JS 体积预算 |

原则：

- 先写状态机和纯函数的用例（规范 §6.1 状态表逐行变成断言），再写页面。
- 重试只靠用户点击，所以测试里没有任何自动重试的断言例外。
- 评审指出的每个问题，先在 mock 里按 Java 代码补上服务端规则（P2-07），再写一条会失败的用例，然后改代码。mock 规则写在 `src/mocks/db.ts` 顶部注释里。
- `src/test/setup.ts` 每个用例后清空会话、草稿、聊天条件和 Web Storage，用例之间不串状态。

## 2. 用例清单与覆盖的风险

### 2.1 第一轮（2026-12-19）

| 风险 | 用例 | 文件 |
| --- | --- | --- |
| 前端放行了后端会拒绝的长消息，或反过来 | 2000 / 2001 code point；1500 个中文 4500 字节；引号、反斜杠、换行、控制字符的转义字节与 Java 一致 | `lib/__tests__/text.test.ts` |
| 价格用浮点算错、推断价被当成真实价 | `formatMoney` 补零；`normaliseBudget` 合法与非法输入；`isPriceKnown` 组合 | `money.test.ts`、`facets.test.ts` |
| 时区显示错 | 悉尼、上海、午夜 00:00、非法值 | `time.test.ts` |
| 未知被当成不含 | `classifyFacets`：菜单写“不含”但未核实归入未知栏 | `facets.test.ts` |
| SSE 分包、CRLF、心跳导致丢事件 | 跨 chunk、CRLF、注释、无空行结尾 | `api/__tests__/sse.test.ts` |
| 错误码与 `Retry-After` 解析 | 秒数、HTTP 日期、无响应体兜底 | `errors.test.ts` |
| 状态表实现漏项 | 每个状态都有状态行文案和立绘映射；13 个错误码映射；限流倒计时、额度禁用、并发等待、`retryable=false` 无重试、`done` 兜底 | `features/chat/__tests__/chatMachine.test.ts` |
| 自然语言改条件被静默执行 | 6 类提示命中、普通口味不触发 | 同上 |
| 刷新风暴、token 落盘 | 3 个并发只发 1 次；`REFRESH_RETRY` 等待后重试；失败清会话；401 重放一次不循环 | `api/__tests__/http.test.ts` |
| 草稿泄漏或永久保留 | 30 分钟过期、空白删除、只用 sessionStorage | `stores/__tests__/draft.test.ts` |
| URL 条件丢失或带坐标 | 往返一致、非法值回落、不含坐标、普通模式不传 `allergenMode` | `catalog/__tests__/filters.test.ts` |
| 目录状态 | 正常、加载、无结果、严格空（无放宽按钮）、必选项不全、`DATA_CHANGED` 重载、错误可重试、概览未就绪、404 | `features/__tests__/catalog.test.tsx` |
| 聊天各状态 | 未登录、正常结果（URL 变成会话、无“模型：”）、条件确认、超长、10 个错误场景、额度无重试、历史失效、换角色 | `features/__tests__/chat.test.tsx` |
| 账号 | 登录成功 token 只在内存、密码错误、邮箱格式、注册三步与整段粘贴验证码、验证码错误、邮件失败；我的页额度、主题、角色、退出清空 | `features/__tests__/auth-account.test.tsx` |
| 布局与无障碍回归 | 页面 × 2 视图横向滚动与 axe serious / critical；暗色首帧；跟随系统；URL 刷新保留；外卖切换；AC 10 键盘流程；跳到正文 | `e2e/app.spec.ts` |

### 2.2 评审后新增（2026-12-20）

括号里是评审编号，C 是 Codex，A 是 Antigravity。

| 风险 | 用例 | 文件 |
| --- | --- | --- |
| 换号后读到上一个账号的内容（C P0-01） | 草稿记归属账号，别的账号读不到；退出后换账号登录看不到旧结果和草稿 | `draft.test.ts`；`chat-flow.test.tsx` |
| 续期后换了身份，旧消息以新身份收费（C P0-02） | 刷新后换了账号时拦截器抛 `IDENTITY_CHANGED`、不重放；聊天页不显示“已续期”，输入清空 | `http.test.ts`；`chat-flow.test.tsx` |
| 跨 tab 互相吊销、迟到的 refresh 恢复登录（C P1-02、P1-03） | 别的 tab 已换 token 时不再轮换；刷新途中退出，迟到的结果不恢复登录；退出未送达时不静默刷新；公开目录接口登录后也不带 Bearer | `http.test.ts` |
| 退出失败被吞掉（C P1-04） | 服务器没确认退出：本机清掉并提示，标记留存；下次登录前先补发退出 | `auth-account.test.tsx` |
| 未核实的“不含”、规格共用过敏原（C P0-03、P0-04） | `verifiedAttributes` 决定是否核实；`facetSignature` 区分规格；菜品页按规格分组；“资料写不含，未核实”标签 | `facets.test.ts`；`catalog.test.tsx` |
| 起价算进会员价和加料（C P2-03） | 7 种价格条件逐个断言；加料不当起价；按分比较 | `facets.test.ts` |
| 未知警告被截断（C P2-01） | 选 5 个排除项，每项状态都显示 | `catalog.test.tsx` |
| 错误显示成“已下架”（C P2-02、A P1-3、P1-4） | 门店 5xx、菜品 503 显示加载失败；门店不支持当前方式时说明原因 | `catalog.test.tsx` |
| 分页被忽略（C P1-11） | 门店菜单“加载更多”后数量变化 | `catalog.test.tsx` |
| 多轮 `VERSION_CONFLICT`（C P1-05） | 两轮对话版本 +1、换新键 | `chat-flow.test.tsx` |
| 幂等键复用错误（C P1-07、A P1-6） | 网络断开后重试沿用同键同版本；AI 忙时输入保留、同键；改过消息换新键；确认过条件后不再拦截（C P1-12） | `chat-flow.test.tsx` |
| 断流后不查原请求（C P1-06、A P1-5） | 正常流、EOF 无 `done`、`request_id` 不一致、`seq` 不递增、envelope 不是 JSON、读流时连接重置、replay 的非终态 `done`、429 带 `Retry-After`、网络错误、主动中止；`pollStatus` 只用 GET、超时返回最后状态、网络错误继续、404 抛出 | `api/__tests__/chat.test.ts` |
| 恢复流程卡住或误报 | 断流后 GET 拿到结果；查不到终态显示待查卡、再查一次、停止；停止请求没送到按结果未知处理；查状态时会话失效提示重新登录 | `chat-flow.test.tsx` |
| 旧流污染新页面（C P1-08） | 切到别的会话后旧回调不写进新页面 | `chat-flow.test.tsx` |
| 发送闸门被绕过（C P1-09、A P2-1） | 限流时历史卡片也发不出；并发限制解除后由用户点“重新发送”；额度重置时间未知时按钮写“今日额度已用完”；空结果不扣额度、不清输入 | `chatMachine.test.ts`；`chat-flow.test.tsx` |
| 不吃的肉类没有结构化（C P1-12、A P1-8） | 对话框勾选“猪肉”，请求体带 `excludeProteins` | `chat-flow.test.tsx` |
| 会话失效时草稿先存后清（A P0-4） | 续期失败时提示重新登录，输入和草稿保留给同一账号 | `chat-flow.test.tsx` |
| CRLF 跨 chunk（C P2-05、A P3-1） | 在任意字符边界切开都得到同样的事件 | `sse.test.ts` |
| 外链协议（A P1-2） | 只放行 https 和允许的主机、路径；拒绝 `javascript:`、http、带账号或端口的地址 | `lib/__tests__/url.test.ts` |
| 密码规则（C P3-01） | code point 长度、72 字节、Unicode 字母和数字、NUL | `auth/__tests__/authErrors.test.ts` |
| 账号限流（C P2-08） | 显示剩余时间，等待期间登录按钮禁用 | `auth-account.test.tsx` |
| 手机端（C P2-10） | 历史会话入口可展开，状态区 `aria-live`，入口高度不小于 44 px | `e2e/app.spec.ts` |
| 暗色无障碍、页面范围（C P2-12） | 10 个页面在暗色下跑 axe；新增找回密码页和门店 tab；搜索改用店名 | `e2e/app.spec.ts` |
| 生产产物带 mock（C P1-10、P2-11） | 缺 site key 构建失败；产物不含 worker、mock 标记、内联脚本；JS gzip ≤ 380 KB | CI；`scripts/check-dist.mjs` |

## 3. 运行结果（2026-12-20）

```text
pnpm test:coverage
 Test Files  17 passed (17)
      Tests  268 passed (268)
Statements 81.63% | Branches 74.82% | Functions 79.16% | Lines 84.94%

pnpm e2e --trace off
  5 skipped
  53 passed

pnpm build:check && pnpm check:dist
  JS 合计 925.8 KB，gzip 309.7 KB（预算 380 KB） ✓
```

各文件用例数：`chatMachine` 73、`facets` 21、`catalog` 20、`chat` 18、`chat-flow` 18、`chat.test.ts`（api）15、`auth-account` 14、`money` 13、`http` 12、`url` 12、`errors` 9、`text` 8、`authErrors` 8、`draft` 8、`time` 7、`sse` 6、`filters` 6。

覆盖率门槛写在 `vitest.config.ts`：行 70、函数 65、分支 60、语句 70。

## 4. 开发中由测试发现并修复的问题

第一轮：

- 消息字节数：最初按“两层 JSON 再去引号”估算，`'a'` 会算成 3 字节，比后端严。改成与 Java `Turn.messageBytes` 相同的算法。
- 筛选的预算滑块手柄没有可访问名称（axe `aria-input-field-name`），改用 `ariaLabelledByForHandle`。
- 登录回来后“草稿已恢复”提示在发送后仍然显示，改成只在还没发送时显示。
- 流式接口在 Access Token 过期时返回 401，原来会直接显示“登录后才能问”。改成静默续期后提示用户点“重试”，不自动重发。
- 真实构建里仍带着 mock 数据的异步包：`PUBLIC_API_MOCK` 未设置时没有被替换成常量。改为在 `rsbuild.config.ts` 给默认值。

评审修改中：

- 聊天途中续期失败时，会话被清空，旧的存活判断把它当成“换了账号”直接返回，界面一直停在“在查目录”。拆成“操作是否仍是当前的”和“会话是否已丢”两个判断，后者提示重新登录。
- 停止请求没送到时显示“已停止”，但原请求可能还在跑。改成按结果未知处理。
- `check:dist` 第一次就失败：mock 场景的 sessionStorage 键名残留在真实产物里，因为 `config.mock` 不会被压缩器折叠。改为直接比较构建期常量。
- 主题脚本改成外部文件后，e2e 在 `commit` 时刻读不到 `data-theme`。这个时刻比“首帧”早，断言本身不对，改为用 `MutationObserver` 记录 `body` 创建时的主题。
- 读流出错的用例丢了第一个事件：流在第一个 chunk 之前就报错。让 mock 流先吐出事件再报错，与真实断线一致。
- 主动中止后读流没有释放：中止时现在会 `reader.cancel()`，并原样抛出 `AbortError`，不当成网络错误。
