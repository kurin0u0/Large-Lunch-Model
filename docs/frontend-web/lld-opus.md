# LLD：React 前端应用（Opus）

## 1. HTTP 层（`src/api/http.ts`）

- `http = axios.create({ baseURL: '/api/v1', withCredentials: true, timeout: 20s })`。
- 请求拦截：内存有 token 且未设 `skipAuth` 时加 `Authorization: Bearer`。
- 响应拦截：无响应 → `ApiError(NETWORK_ERROR, retryable)`；否则 `toApiError(status, body, Retry-After)`。带 token、非 `skipAuth`、未重放过、401 且不是 `SESSION_REVOKED` 时，`refreshSession()` 成功后以 `_retried: true` 重放一次。
- `refreshSession()`：模块级 `inflight` Promise 去重；有 `navigator.locks` 时在 `llm-auth-refresh` 锁内执行。`REFRESH_RETRY` 等 `REFRESH_RETRY_DELAY_MS = 800` 后再试一次；仍失败清会话。
- `get / post` 解包 `ApiResult.data`。

## 2. 错误模型（`src/api/errors.ts`）

`ApiError { code, status, retryable, retryAfter(秒), data }`。无业务码时：401 → `AUTH_REQUIRED`，404 → `NOT_FOUND`，413 → `REQUEST_TOO_LARGE`，5xx → `SERVER_ERROR`（可重试），其他 `HTTP_<status>`。

## 3. SSE（`src/api/sse.ts`、`src/api/chat.ts`）

- 解析器按 WHATWG 规则处理 `event` / `data`、CRLF、注释心跳，跨 chunk 缓冲。
- `streamRecommendation(req, onEvent)`：POST `/recommendations/stream`，头 `Accept: text/event-stream`、`Idempotency-Key`、Bearer；body `{conversationId, expectedConversationVersion, message, budget{amount,currency:'AUD',scope:'MENU_SUBTOTAL'}, filters, turnstileToken}`。非 2xx 抛 `ApiError`。每条 data 是 `{request_id, seq, data}`，映射为 `status / delta / result / error / done`。
- 不走 Axios 拦截器，因此不会在 401 时自动重放收费请求。聊天页遇 401 时只做静默续期，提示用户点“重试”。

## 4. 聊天状态机（`src/features/chat/chatMachine.ts`）

状态：`idle, thinking, speaking, result, confirm, noCandidates, strict, cancelled, dataChanged, authRequired, verify, challengeFailed, tooLong, rateLimited, concurrency, quota, busy, error`。

| 输入 | 结果 |
| --- | --- |
| `sent` | `thinking`，清空上次结果 |
| `delta` | 只在进行中时累加文本并进入 `speaking` |
| `result` | `emptyReason=STRICT_NO_VERIFIED_DATA` → `strict`；其他空 → `noCandidates`；否则 `result` |
| `httpError` | `phaseForCode`；限流 `blockedUntil = now + (Retry-After ?? 60)s`；额度 `blockedUntil = reset_at`，未知时保持禁用 |
| `streamError` | `phaseForCode`；额度与并发不可重试 |
| `done` | 进行中却没有 result：`CANCELLED` → `cancelled`，其他 → `error`（可重试） |

派生：`mascotStateFor`（规范 §6.1 立绘列）、`statusLineKey`（状态行）、`sendButtonFor`（停止 / 等待中 / 登录后发送 / 倒计时 / 某时后可发送 / 发送）、`showRetry`（额度、并发、`retryable=false` 不显示）。`detectConditionChange` 用 6 组本地正则提示条件变化，命中时进入 `confirm`，用户可去确认或按原条件继续。

## 5. 消息长度（`src/lib/text.ts`）

上限 2000 code point；字节按 Java `Turn.messageBytes`：UTF-8 字节 + 每个 `"`、`\` 加 3，`\n \r \t \b \f` 加 2，其他 U+0000–U+001F 加 6，上限 4000。

## 6. 目录

- `filtersFromSearch / filtersToSearch`：`tab, q, area, venueType, cuisine, maxPrice(两位小数), allergens, allergenMode=STRICT, openOnly`。坐标不进 URL。
- `toQueryParams`：普通模式不传 `allergenMode`；门店按 `distance`，菜品按 `price`。
- `useCatalogList(kind, params)`：`useInfiniteQuery`，`getNextPageParam = page.cursor`。`DATA_CHANGED` 时 `resetQueries` 并记录 `changedFor` 显示提示。
- `classifyFacets`：`CONFIRMED_*` 或在 `verifiedAttributes` 里 → 已核实；`PRESENT / LIKELY_PRESENT / OPTION_AVAILABLE` → 可能含；`ABSENT`（未核实）和 `UNKNOWN` → 未知。
- `isPriceKnown`：只有 `evidence=OBSERVED` 且状态不是 `UNKNOWN / ZERO_REQUIRES_OPTIONS` 且有金额才显示价格。

## 7. 存储与会话

- 会话 store 只在内存。偏好 store 读写 localStorage 的 `llm-theme / llm-agent / llm-mode`。草稿存 sessionStorage，30 分钟过期。
- 退出（`sessionActions.ts`）：`POST /auth/logout` → `clearPrivateState`（移除 `me / usage / conversations / conversation` 查询、清草稿与聊天条件、清内存 token）→ 广播 `logout`。收到广播的 tab 执行同样清理。

## 8. Turnstile

`PUBLIC_TURNSTILE_MODE=mock` 时生成 `mock:<action>:<uuid>`（与后端模拟校验一致），交互式场景显示“我不是机器人”复选框；`live` 时按需加载 Cloudflare 脚本，用 site key 渲染 managed widget。每个新 AI turn 取一次 token，用后即弃。

## 9. 主题与 antd

`tokens.css` 定义浅色与 `[data-theme='dark']` 两套变量。antd 通过 `ConfigProvider` 拿到对应的具体色值与 `darkAlgorithm`，圆角 14、字体与原型一致。
