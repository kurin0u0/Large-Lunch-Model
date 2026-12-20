# LLD：React 前端应用（Opus）

2026-12-20 按评审修订，修订原因见[评审处理记录](review-resolution-opus.md)。

## 1. HTTP 层（`src/api/http.ts`）

- `http = axios.create({ baseURL: '/api/v1', withCredentials: true, timeout: 20s })`。
- 请求拦截：内存有 token 且没设 `skipAuth` 时加 `Authorization: Bearer`，同时在请求上记下当时的 token 和用户 id。公开目录接口（`api/catalog.ts`）一律 `skipAuth`。
- 响应拦截：
  - 调用方主动中止的请求原样抛出，不当成网络错误；
  - 没有响应 → `ApiError(NETWORK_ERROR, retryable)`；
  - 其他 → `toApiError(status, body, Retry-After)`；
  - 带 token、非 `skipAuth`、没重放过、401 且是 `AUTH_REQUIRED / SESSION_REVOKED` → `refreshSession({ staleToken })`。刷新成功后用户 id 变了就抛 `IDENTITY_CHANGED`，否则以 `_retried: true` 重放一次。
- `refreshSession({ staleToken })`：
  - 模块级 `inflight` 去重；有 `navigator.locks` 时在 `llm-auth-refresh` 锁内执行；
  - 进锁后内存 token 已不是 `staleToken`，说明别的 tab 已广播新 token，直接返回成功；
  - `REFRESH_RETRY`（401）等 `REFRESH_RETRY_DELAY_MS = 800` 后再试一次；
  - 结果在身份纪元变了或有 `llm-logout-pending` 时丢弃；
  - 成功后写内存并广播；失败且纪元没变时清会话（`clear`，保留 `lastUserId`）；
  - 有 `llm-logout-pending` 时根本不刷新。
- `get / post` 解包 `ApiResult.data`。

## 2. 错误模型（`src/api/errors.ts`）

`ApiError { code, status, retryable, retryAfter(秒), data }`。没有业务码时按状态兜底：

| 状态 | 业务码 |
| --- | --- |
| 401 | `AUTH_REQUIRED` |
| 404 | `NOT_FOUND` |
| 413 | `REQUEST_TOO_LARGE` |
| 5xx | `SERVER_ERROR`（可重试） |
| 其他 | `HTTP_<status>` |

## 3. SSE 与推荐（`src/api/sse.ts`、`src/api/chat.ts`）

- 解析器按 WHATWG 规则处理 `event` / `data`、注释心跳和 CRLF。chunk 以 `\r` 结尾时等下一块再判断，结束时丢弃不完整的事件。
- `streamRecommendation(req, onEvent): Promise<StreamOutcome>`：
  - 请求：POST `/recommendations/stream`，带 `Idempotency-Key`；`Authorization` 用调用方显式传入的 `accessToken`，不读全局 store。body 是 `{conversationId, expectedConversationVersion, message, budget{amount, currency: 'AUD', scope: 'MENU_SUBTOTAL'}, filters, turnstileToken}`。
  - 建流前出错：连不上服务器抛 `NETWORK_ERROR`；非 2xx 抛 `ApiError`。这两种都说明没有准入。
  - 建流后不抛错，返回 `{requestId, state, replay, result, errorCode, done, broken}`。以下情况都记 `broken` 并停止读流：envelope 不是合法 JSON、`request_id` 前后不一致、`seq` 不递增、读流异常、没有 `done` 就结束。
  - 中止时主动 `reader.cancel()`，然后抛 `AbortError`。
  - 不走 Axios 拦截器，401 时不会自动重放收费请求。
- `pollStatus(requestId, {signal, intervalMs, timeoutMs})`：
  - 只 GET `/recommendations/{id}`，查到终态（`COMPLETED / FAILED / CANCELLED`）就返回；
  - 超时返回最后一次状态，一次都没查到返回 `null`；
  - 网络错误和可重试错误继续查，404 等不可重试错误直接抛出；
  - 节奏在 `recoveryTiming`：间隔 1.5 s，总时长 60 s，“再查一次”15 s。

## 4. 聊天状态机（`src/features/chat/chatMachine.ts`）

状态共 20 个：`idle, thinking, speaking, result, confirm, noCandidates, strict, cancelled, dataChanged, authRequired, verify, challengeFailed, tooLong, rateLimited, concurrency, quota, busy, error, recovering, pending`。`recovering`（只 GET 查原请求）和 `pending`（查不到终态）是评审后新增的。

| 输入 | 结果 |
| --- | --- |
| `sent{convId, message}` | `thinking`，记下本轮消息；限流和额度限制沿用，不因换了消息解除 |
| `bound{convId}` | 新建会话后绑定 id，随后的路由跳转不复位本轮 |
| `status{requestId}` | 记下 requestId |
| `delta` | 只在进行中时累加文本并进入 `speaking` |
| `result` | `emptyReason=STRICT_NO_VERIFIED_DATA` → `strict`；其他空 → `noCandidates`；否则 `result` |
| `httpError` | 按错误码映射状态。限流：`blockedUntil = now + (Retry-After ?? 60)s`。额度：有重置时间用重置时间，否则用 `Retry-After`，两者都没有时 `quotaBlocked` |
| `streamError` | 按错误码映射状态 |
| `recovering` / `pending` | 断流后查询中 / 查不到终态 |
| `concurrencyCleared` | 并发限制解除，等用户自己点“重新发送” |
| `cancelled` | 服务端确认已停止 |

派生函数：

- `inFlight`：`thinking / speaking / recovering`。
- `sendBlocked(state, now)`：统一发送闸门。在途、`pending`、并发未解除、额度用完、倒计时未到时都返回 true。
- `sendButtonFor`：按钮依次是停止 / 等待中 / 登录后发送 / 今日额度已用完 / 某时后可发送 / N 秒后可发送 / 发送。
- `showRetry`：额度、并发和 `retryable=false` 时不显示重试。
- `mascotStateFor`、`statusLineKey`：分别给立绘和状态行。
- `detectConditionChange`：用 6 组本地正则发现消息里的条件变化，进入 `confirm`。

## 5. 聊天页（`src/features/chat/ChatPage.tsx`）

- `ChatPage` 渲染 `<ChatView key={epoch} />`，身份纪元变化时整页重建。
- **操作** `Op {ctrl, uid, epoch, convId, requestId}`：
  - `isCurrent(op)` = 仍是当前操作、未中止、纪元未变；
  - 同一纪元里用户变成 null 只表示会话过期（`sessionLost`），这时提示重新登录，草稿保留；
  - 路由切到别的会话或离开页面时中止。
- **尝试** `Attempt {key, fingerprint, convId, version, outcome}`，`fingerprint = [uid, convId, message, filters + budget]`：
  - `outcome=unknown` 且指纹相同：用原键、原版本；
  - `preAdmission` 且指纹相同、最新版本没变：复用原键；
  - 其他情况一律新键。
  - 每轮发送前用 `fetchQuery(staleTime: 0)` 读会话详情，取最新版本（[ADR 0019](../adr/0019-paid-request-idempotency-recovery-opus.md)）。
- **流结束后**：
  - 有结果且没断流：只有输入框仍是发出去的那条时才清空；
  - 流内错误：保留输入；
  - 断流且有 requestId：只用 GET 恢复；
  - 断流且没有 requestId：按网络错误处理，重试时用同一个键。
- **401**：只做静默续期，提示用户点“重试”。续期失败时清私人缓存，提示重新登录，草稿保留。
- **停止**：先中止本地流，再以 cancel 返回的状态为准。cancel 没送到时按结果未知处理（`pending`），不显示“已停止”。
- **并发限制**：每 4 s GET 一次 `/me/ai-usage`，`active === 0` 时进入 `concurrencyCleared`。卡片上也可以手动“现在再看一次”。
- **状态朗读**：一个 `aria-live` 状态区放在主栏里，桌面和手机共用。侧栏和手机头部可见的状态文字设了 `aria-hidden`，避免重复朗读。

## 6. 消息长度（`src/lib/text.ts`）

上限 2000 code point。字节按 Java `Turn.messageBytes` 计算，上限 4000：

- 基数是 UTF-8 字节数；
- 每个 `"`、`\` 加 3；
- `\n \r \t \b \f` 各加 2；
- 其他 U+0000–U+001F 各加 6。

## 7. 目录

- **URL 条件**：`filtersFromSearch / filtersToSearch` 处理 `tab, q, area, venueType, cuisine, maxPrice（两位小数）, allergens, proteins, allergenMode=STRICT, openOnly`。坐标不进 URL。
- **请求参数**：
  - `toQueryParams` 在普通模式下不传 `allergenMode`；
  - 门店按 `distance` 排序，带固定参考点 `near=-33.9173,151.2313`（UNSW 正门），门店资料也带同一个点，距离文案写明参考点；
  - 菜品按 `price` 排序；
  - 空值整项不传。
- **分页**：`useCatalogList` / `useCursorPages` 用 `useInfiniteQuery`，`getNextPageParam = page.cursor`，搜索、门店菜单和菜品规格都用它。`DATA_CHANGED` 时 `resetQueries` 并显示提示。
- **门店资料不带 `mode`**：门店不支持当前方式时显示“这家店不支持当前就餐方式”。只有 404 才算下架，其他错误显示加载失败、可重试。
- **过敏原**：
  - `classifyValue(value, humanVerified)`：只有核实过的 `CONFIRMED_ABSENT` 才是“已核实不含”，核实过的 `CONFIRMED_PRESENT / PRESENT` 是“已核实含”；
  - `PRESENT / LIKELY_PRESENT / OPTION_AVAILABLE` 和没核实的 `CONFIRMED_PRESENT` 归“可能含”；
  - 没核实的 `CONFIRMED_ABSENT` 是“资料写不含，未核实”，`ABSENT`、`UNKNOWN` 是未知；
  - 菜品页用 `facetSignature` 按规格分组，结论不同时分开列。
- **价格**：
  - `isPriceKnown` 要求 `priceStatus=VALID`、`evidence=OBSERVED` 且有金额；
  - `isOrdinaryOffer` 再要求条件是 `STANDARD / GUEST / BEFORE_4PM / AFTER_4PM`，且不是加料；
  - `cheapestOrdinary` 按分比较，取普通报价里最低的一条作为起价。
- **外链**：`safeExternalUrl(raw, kind)` 只放行 https，不带账号和端口。地图限 `www.google.com/maps/`，外卖限 `www.ubereats.com/au/store/`，不合格的不渲染。

## 8. 存储与会话（[ADR 0018](../adr/0018-session-identity-coordination-opus.md)）

- **会话 store**（只在内存）：`status, accessToken, user, epoch, lastUserId`。
  - `setSession`：换成另一个账号时 `epoch + 1`；
  - `clear`：会话过期，保留 `lastUserId`，`epoch` 不变；
  - `signOut`：主动退出，`epoch + 1`，忘掉账号。
- **私人查询 key**：`privateKeys.{me, usage, conversations, conversation}(uid, …)`。`removePrivateQueries` 按根 key 整体移除。
- **草稿**：`{text, savedAt, owner}` 存 sessionStorage，30 分钟过期。读取时只给归属账号或匿名草稿。纪元变化时丢弃别人的草稿。
- **会话动作**（`sessionActions.ts`）：
  - `expireSession`：会话过期，清 token 和私人缓存，保留草稿；
  - `signOutLocally`：主动退出，清 token、私人缓存、草稿和聊天条件；
  - `logout`：先请求后端，失败时写 `llm-logout-pending=1`，然后照样 `signOutLocally` 并广播，返回 `{serverOk}`；
  - `adoptLogin`：登录或注册成功，清标记，写内存并广播；
  - `retryPendingLogout`：登录前补发退出；
  - `watchSession`：收频道消息，纪元变化时清理。
- **偏好 store**：读写 localStorage 的 `llm-theme / llm-agent / llm-mode`，退出时不清。

## 9. Turnstile 与构建（[ADR 0020](../adr/0020-production-build-guards-opus.md)）

- 构建期决定模式：`dev` 与 `build:mock` 默认 `mock`；`build` 默认 `live`，没有 `PUBLIC_TURNSTILE_SITE_KEY` 时构建失败。
- mock 模式生成 `mock:<action>:<uuid>`，与 Java 的模拟校验一致；交互式场景显示“我不是机器人”。
- live 模式按需加载 Cloudflare 脚本。脚本加载失败后移除并允许重试。
- 每个新操作取一次 token，用后即弃。
- `scripts/check-dist.mjs` 检查真实产物：没有 MSW worker，没有 mock 标记字符串，`index.html` 没有内联脚本，JS gzip 不超过 380 KB。

## 10. 主题、antd 与可访问性

- `tokens.css` 定义浅色与 `[data-theme='dark']` 两套变量。antd 通过 `ConfigProvider` 拿到对应的色值和 `darkAlgorithm`，圆角 14。
- `useReducedMotion` 跟随系统的减少动态效果设置，同时关闭 antd 动画。
- 点击目标不小于 44px（规范 A-3）。顶栏模式开关视觉上是 34px 的胶囊，透明的 input 向上下各扩 5px，铺满 44px 高。
- 头像用 112px 裁切图；半身像和头像延迟加载。
