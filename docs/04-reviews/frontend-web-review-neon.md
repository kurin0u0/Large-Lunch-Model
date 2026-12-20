# PR #7 独立代码评审报告（Large-Lunch-Model · `apps/web`）

- **评审者**：Antigravity / `gemini-4-neon-high`
- **评审对象**：PR #7（新增 `apps/web` React 前端、CI `web` 任务、节点文档 `docs/frontend-web/`、ADR 0015–0017、`CHANGELOG.md` / `README.md` 更新）
- **基线提交（Base）**：`origin/main` @ `c2b393c`（`c2b393c138199d01c9f55954b26733db07c59892`）
- **评审提交（HEAD）**：`origin/feat/react-frontend-opus` @ `f506698`（`f5066986a9aefb632c0867c063e8f8f285294163`）
- **评审日期**：2026-12-20
- **评审结论**：**REQUEST_CHANGES**

---

## 一、总体评价

本 PR 完成了 `apps/web` 的从零搭建：工程结构清晰，CSS 语义 Token 与暗色主题「夜港」严格对齐前端规范 v0.4，五位 AI 娘素材/署名与“只换形象、不显示 `模型：`”约束执行到位，纯函数（消息字节计算、金额无浮点、时区换算、过敏原归类、状态机）拆解合理，文档与测试基建完整。

但对照 `services/business-api` 的**真实 Java 契约**、安全红线和规范 v0.4 逐项核对后，发现 **4 项 P0 阻断缺陷**和 **8 项 P1 高危缺陷**——其中多处问题被过于宽松的 MSW mock 掩盖，一旦对接真实 Java 后端会直接不可用（门店搜索 100% 400、会话第 2 轮必 409、开第二个 Tab 即互踢成 `SESSION_REVOKED`、`SESSION_REVOKED` 时刚存草稿即被误删、生产构建默认开启 mock Turnstile 且打包 `mockServiceWorker.js`、外链缺少协议校验等）。建议修复全部 P0/P1 后再合入。

### 问题汇总

| 等级 | 数量 | 摘要 |
| --- | --- | --- |
| **P0（阻断）** | 4 | 门店搜索 `sort=distance` 缺 `near` 必 400；聊天完成后不刷会话版本致后续轮次必 409；多 Tab 刷新与 401 拦截不处理 `SESSION_REVOKED` 致原 Tab 永久失效；`SESSION_REVOKED` 先存草稿后立即清草稿 |
| **P1（高）** | 8 | 生产构建默认 `PUBLIC_TURNSTILE_MODE=mock` 且拷贝 `mockServiceWorker.js`；外链 `mapsUrl`/`deliveryUrl` 无协议校验（XSS）；菜品页 5xx/断网误判为 404；门店/菜品页查门店带 `mode` 遇不支持模式必 404；SSE 读流异常未转 `ApiError` 致断线恢复死代码且忽略 `replay=true`；`verify` 后发送误复用已完成轮次 `Idempotency-Key` 必 409；切换账号未清私密缓存/草稿且退出未重置聊天条件；缺 `excludeProteins` 致聊天条件提示成死胡同 |
| **P2（中）** | 6 | SSE 流内错误清空输入且额度未知时按钮显示 epoch 0 时间；门店菜单无游标分页且切门店不重置本地状态；注册/找回密码 `touched` 跨步污染、限流未禁按钮、Turnstile 脚本加载失败永久锁死；规范细节与枚举/文案缺口；antd 6 废弃 prop 告警、`prefers-reduced-motion` 未同步到 antd、部分点击目标 < 44px；测试契约偏差、暗色缺 axe 检查、Node 25 下 `vitest` 全挂 |
| **P3（低）** | 4 | SSE 解析器跨 chunk 拆分 `\r\n` 提前分发；`nginx.conf` 缺 CSP 与安全头覆盖不全；仅用 3 个 antd 组件引入 ~957 KB 产物与未用依赖 `dayjs`；`RecommendationCard` 的 `observedAt` 后端缺口未写入 `api-opus.md` |

---

## 二、问题清单

### P0（阻断）

#### [P0-1] 门店搜索传 `sort=distance` 但未传 `near`，对接真实 Java 后端必返回 400 `VALIDATION_ERROR`
- **位置**：`apps/web/src/features/catalog/filters.ts:73`（关联 `apps/web/src/features/catalog/SearchPage.tsx:39-48`、`apps/web/src/i18n/locales/zh-CN.json:173`、`apps/web/src/mocks/handlers.ts:152-186`）
- **触发条件**：访问 `/search`（无论 `tab=restaurants` 或 `tab=dishes`，因 `SearchPage.tsx:47` 同时查询门店和菜品两个列表），前端固定发出 `GET /api/v1/restaurants?mode=DINE_IN&sort=distance&limit=20`，请求中始终不携带 `near`。
- **复现验证**：对照后端 `services/business-api/llm-domain/src/main/java/com/largelunch/domain/catalog/CatalogQuery.java:141-156`：
  ```java
  if (filters.containsKey("near")) { ... }
  else if ("distance".equals(sort) || filters.containsKey("radiusMeters")) {
      throw invalid(); // 400 VALIDATION_ERROR
  }
  ```
  且 `apps/web/src/features/catalog/__tests__/filters.test.ts:46-54` 反而将 `sort: 'distance'`（无 `near`）当作预期行为断言通过，MSW `handlers.ts` 也未校验 `near`。
- **影响**：接入真实后端后，所有门店搜索请求 100% 报 400 错误，门店 Tab 完全不可用；界面却硬编码显示“排序：距离（参考点：UNSW 正门，直线）”，误导用户。
- **修复建议**：
  1. 无用户定位或已选参考点坐标 `near` 时，门店查询默认不传 `sort`（或用 `default` / `rating` / `price`），并在界面如实显示当前排序方式；
  2. 若支持按距离排序，必须提供 `near=lat,lng`（如用户主动开启定位或选择参考点，坐标不写入 URL），有 `near` 时才传 `sort=distance`；
  3. 在 `apps/web/src/mocks/handlers.ts` 中补齐与 `CatalogQuery.java:154` 一致的 400 校验，并更新 `filters.test.ts`。

#### [P0-2] 聊天完成一轮后未刷新会话详情缓存，第 2 轮起 `expectedConversationVersion` 过期必报 409 `VERSION_CONFLICT` 且丢失上一轮消息
- **位置**：`apps/web/src/features/chat/ChatPage.tsx:214-239, 267-269, 283-287`
- **触发条件**：
  1. 在 `/chat` 发送第 1 轮消息：新建会话（`version=0`）并立刻 `navigate('/chat/<id>')`，此时 `detail` 查询与 `POST /recommendations/stream` 并发，`detail` 可能读到 `version=0`；第 1 轮结束后，Java `AdmissionLedger.java:204` 已把 `conversation.version` 自增为 `1`，但 `finally`（第 285-286 行）只 invalidate 了 `['usage']` 和 `['conversations']`，**从未 invalidate `['conversation', convId]`**。用户发第 2 轮时仍发送 `expectedConversationVersion: 0`。
  2. 在已有会话 `/chat/:id` 连续发第 2、3 轮时，由于 `staleTime: 30_000` 且未刷新 `['conversation', convId]`，`detail.data.conversation.version` 永远滞后。
  3. 刚打开 `/chat/:id`、`detail.isPending` 尚未返回时点击发送，第 215 行 `detail.data?.conversation.version ?? 0` 会错误发送 `0`。
  4. 第 268 行收到 `CONVERSATION_BUSY`/`VERSION_CONFLICT` 时使用闭包里的 `routeId` 而非局部变量 `convId`，新建会话首轮冲突时 invalidate `['conversation', undefined]` 无效。
- **复现验证**：对照 `services/business-api/llm-infrastructure/src/main/java/com/largelunch/infra/recommendation/AdmissionLedger.java:158-159`（`if (turn.expectedConversationVersion() != version) throw VERSION_CONFLICT`）；MSW `handlers.ts:435-464` 未校验 `expectedConversationVersion`，导致单测/E2E 均未暴露。
- **影响**：真实后端下同一会话无法连续对话超过 1 轮；且开始第 2 轮时 `setSentText(trimmed)` 与 `dispatch({ type: 'sent' })` 会覆盖本轮本地状态，因历史 `detail.data.turns` 未刷新，第 1 轮对话和推荐卡片会从界面直接消失。
- **修复建议**：
  1. 在 `finally` 中（以及出错分支里）统一使用局部变量 `convId` 调用 `qc.invalidateQueries({ queryKey: ['conversation', convId] })`（或请求完成后查询 `conversationApi.status(requestId)` 并同步 `conversationVersion`）；
  2. 当 `routeId` 存在且 `detail.isPending` 时禁止发送（或先等待 `detail` 就绪）；
  3. 在 `src/mocks/handlers.ts` 中严格校验 `expectedConversationVersion` 并在 `chat.test.tsx` 增加同一会话连续两轮发送的回归测试。

#### [P0-3] 多 Tab 刷新与 401 拦截器与 Java 双 Token 轮换语义冲突：新开 Tab 即导致原 Tab 永久 `401 SESSION_REVOKED`
- **位置**：`apps/web/src/api/http.ts:52-64, 120-127`；`apps/web/src/features/chat/ChatPage.tsx:255-266`；`apps/web/src/app/Providers.tsx:53-59`
- **触发条件**：
  1. 用户在 Tab A 已登录（内存持 `accessToken_1`，关联 `sid_1`）。新开 Tab B 后，`Providers.tsx:55` 的 `SessionBootstrap` 静默调用 `POST /api/v1/auth/refresh`。Java `SessionManager.java:142` 与 `AccountStore.java:145-150` 轮换 Cookie 并给 `sid_1` 写入 `revoked_at`（`auth-api.md` §Refresh 并发与重放明确说明“旧 Access Token 随即失效”）。
  2. 此时 Tab A 发起任何私人 API 请求，Java `SessionManager.authenticate()`（`SessionManager.java:78-79`）查询 `activeSession` 失败，返回 **`401 SESSION_REVOKED`**（而不是 `AUTH_REQUIRED`）。
  3. `http.ts:57` 写死了 `apiErr.code !== 'SESSION_REVOKED'`，因此 Tab A **拒绝触发 `refreshSession()`**；`ChatPage.tsx:256` 同样只对 `AUTH_REQUIRED` 续期，遇到 `SESSION_REVOKED` 直接清会话要求重新登录。
  4. 即使两个 Tab 同时进入 `refreshSession()`，`navigator.locks.request('llm-auth-refresh', run)` 只是串行排队：Tab A 刷新释放锁后，Tab B 立即再次调用 `/auth/refresh` 二次轮换 Cookie，反手撤销了 Tab A 刚拿到的新 `accessToken`，使 Tab A 立刻陷入 `SESSION_REVOKED` 死局。
- **影响**：真实后端下只要用户打开第二个标签页，原标签页即刻鉴权失败且无法自动恢复，甚至互相踢下线。
- **修复建议**：
  1. 在 `http.ts` 中，对带有 token 且 `!req._retried` 的首次 `401`（**包括 `SESSION_REVOKED`**）允许触发一次 `refreshSession()`：若是别的 Tab 轮换导致，浏览器已持有新 Cookie，`/auth/refresh` 会顺利换回新 Access Token；若账号确实已登出/被禁用/重设密码，`/auth/refresh`（带 `skipAuth: true`，不会循环）会返回 `401 SESSION_REVOKED`，`refreshOnce()` 随即清空会话；
  2. 在 `ChatPage.tsx:256` 中对流式接口收到的 `401 SESSION_REVOKED` 同样先静默尝试 `refreshSession()` 一次，成功后提示用户点“重试”（**绝不自动重发收费请求**），失败再按失效处理；
  3. 跨 Tab 刷新建议结合 `BroadcastChannel`（仅内存通信，不写 Storage）或锁内短时间去重，避免排队 Tab 在前一个 Tab 刚刷新完几毫秒内立刻二次轮换撤销前者新签发的 Access Token。

#### [P0-4] 聊天收到 `SESSION_REVOKED` 时“先存草稿后清草稿”，用户草稿被立即销毁
- **位置**：`apps/web/src/features/chat/ChatPage.tsx:263-266`；`apps/web/src/features/auth/sessionActions.ts:11-15`
- **触发条件**：用户在聊天页发送消息收到 `401 SESSION_REVOKED`。代码执行顺序为：
  ```ts
  if (err.code === 'SESSION_REVOKED' || err.code === 'AUTH_REQUIRED') {
    saveDraft(message);                       // 第 264 行：写入 sessionStorage
    if (err.code === 'SESSION_REVOKED') clearPrivateState(qc); // 第 265 行：内部调用 clearDraft() 删除！
  }
  ```
- **影响**：刚保存的未发送草稿在同一同步栈内被 `clearPrivateState` 立刻删除，界面却向用户展示“登录已失效，请重新登录。草稿已保留。”（`zh-CN.json:437`），用户重新登录后草稿彻底丢失，直接违反规范 §6.1 与 §5.6。
- **修复建议**：为 `clearPrivateState(qc, { clearDraft?: boolean })` 增加参数（主动退出登录与切换账号时传 `true`，被动会话失效重登传 `false`），或者将 `saveDraft(message)` 移至 `clearPrivateState` 之后；并在 `chat.test.tsx` 中针对 `revoked` 场景断言 `sessionStorage.getItem('llm-chat-draft')` 非空。

---

### P1（高）

#### [P1-1] 生产构建默认 `PUBLIC_TURNSTILE_MODE=mock`，且 `public/mockServiceWorker.js` 会随生产包发布
- **位置**：`apps/web/rsbuild.config.ts:15-20, 29-33`；`apps/web/public/mockServiceWorker.js`；`apps/web/src/features/chat/ChatPage.tsx:47-57`；`apps/web/src/features/auth/useTurnstile.tsx:17-31`；`.github/workflows/ci.yml:359-360`
- **触发条件**：
  1. 执行 `pnpm build`（CI 第 360 行与 `apps/web/README.md:26` 的标准生产构建命令）且未手动传 `PUBLIC_TURNSTILE_MODE=live`，`rsbuild.config.ts:17` 默认注入 `'mock'`；
  2. Rsbuild 构建时会自动拷贝 `public/` 目录所有文件，`public/mockServiceWorker.js`（361 行）直接进入 `dist/mockServiceWorker.js`；
  3. `ChatPage.tsx:48` 与 `useTurnstile.tsx:18` 经 `config.mock` / `config.turnstileMode` 对象属性访问而非直接内联 `import.meta.env.*`，`MockTurnstile` 和 `llm-mock-scenario` 逻辑未被稳妥死代码消除。
- **影响**：
  - 线上若按默认 `pnpm build` 部署，前端会渲染 `MockTurnstile` 并发出 `mock:<action>:<uuid>`，真实后端（`TURNSTILE_MODE=live`）会拒绝全部发码/注册/登录/AI 请求（403 `BOT_VERIFICATION_FAILED`）；
  - 生产包携带并对外暴露 `/mockServiceWorker.js`，违背 ADR 0017“真实环境构建不打包 MSW”与 `tech-stack-requirements.md` §5.3.3 非本地环境禁用 mock 的边界。
- **修复建议**：
  1. 在 `rsbuild.config.ts` 中区分构建模式：非 mock 生产构建默认 `PUBLIC_TURNSTILE_MODE` 为 `'live'`（若 `PUBLIC_API_MOCK !== 'true'` 且未设 `PUBLIC_TURNSTILE_SITE_KEY` 可在生产构建发出明确警告或由部署脚本强制校验）；
  2. 将 `mockServiceWorker.js` 移出默认 `public/`（或通过 Rsbuild 配置仅在 `PUBLIC_API_MOCK=true` 时拷贝），并在 `deploy/nginx.conf` 兜底屏蔽 `/mockServiceWorker.js`；
  3. 在 CI `Production build` 步骤后增加产物检查，断言 `dist/` 不含 `mockServiceWorker.js` 与 `msw/browser`。

#### [P1-2] 门店与菜品外链（`mapsUrl`、`deliveryUrl`）未校验协议，存在 `javascript:` XSS 风险
- **位置**：`apps/web/src/features/catalog/RestaurantPage.tsx:26-44`
- **触发条件**：接口返回的 `r.profile.mapsUrl` 或 `r.profile.deliveryUrl` 为非 `http(s):` 协议（如 `javascript:alert(1)` 或 `data:text/html,...`），直接绑定到 `<a href={...} target="_blank">`。
- **影响**：违反 `tech-stack-requirements.md` §5.4“链接限定合法协议与来源（禁止 `javascript:`）”。一旦上游目录或采集数据被污染，点击导航/外卖按钮会在应用同源上下文执行任意脚本，直接危及内存 Access Token 与登录态。
- **修复建议**：新增工具函数 `safeExternalUrl(raw?: string | null): string | null`，使用 `new URL(raw)` 严格校验 `protocol === 'https:' || protocol === 'http:'`（并可按需限制地图/Uber Eats 域名白名单）；非法链接按无链接处理，不渲染 `<a>`，并补单元测试。

#### [P1-3] 菜品详情页将 5xx / 网络错误一律误判为 404，错误重试分支为不可达死代码
- **位置**：`apps/web/src/features/catalog/MenuItemPage.tsx:107-129`
- **触发条件**：访问 `/menu-items/:id` 遇网络错误或后端返回 500/503。此时 `q.isError` 为 `true` 且 `q.data` 为 `undefined`，`first` 为 `undefined`。第 108 行计算：
  ```ts
  const notFound = !first || (isApiError(q.error) && q.error.status === 404);
  ```
  因 `!first` 恒为 `true`，`notFound` 恒为 `true`。
- **影响**：用户遇到临时网络抖动或 503 时看到“找不到这道菜，可能已下架”，看不到“加载失败 / 重试”按钮（第 120-122 行永远无法执行），不符合规范 §6.2。
- **修复建议**：改为：
  ```ts
  const notFound = q.isError
    ? isApiError(q.error) && q.error.status === 404
    : !first;
  ```
  并在 `catalog.test.tsx` 补测 `/menu-items/:id` 的 `error` 场景（断言出现“重试”按钮）。

#### [P1-4] 门店详情页与菜品页查 `GET /restaurants/{id}` 时传了 `mode`，切到不支持的模式必触发 Java 404
- **位置**：`apps/web/src/features/catalog/RestaurantPage.tsx:101-104`；`apps/web/src/features/catalog/MenuItemPage.tsx:95-99`
- **触发条件**：用户在仅支持堂食的门店详情页（`delivery=false` 或 `deliveryUrl=null`）将顶栏切换为“外卖”；或在菜品详情页查看堂食独有门店时切换为“外卖”。前端调用 `GET /api/v1/restaurants/{id}?mode=DELIVERY`。
- **复现验证**：Java `CatalogService.java:210-217, 395` 对 `restaurant(id, filters)` 调用 `matches(v, f, true)`，其中 `if (!v.supports(f.mode())) return false` -> `row == null` -> **抛出 `404 NOT_FOUND`**；而若不传 `mode`（`{}`），`v.supports("")` 返回 `true`，既返回完整门店 profile，又在 `v.delivery()` 为真时返回 `excludedFees`（见 `CatalogService.java:377`）。MSW `handlers.ts:188-197` 忽略了 `mode` 参数，掩盖了此差异。
- **影响**：在真实后端下，切换堂食/外卖会导致门店页整页变成“找不到这家店，可能已下架”，破坏规范 §5.3、§9 AC 8；菜品页底部行动按钮也因 404 消失。
- **修复建议**：`catalogApi.restaurant(id, {})` 不传 `mode`（仅 `catalogApi.menu(id, { mode, ... })` 传 `mode`），以 `r.profile.dineIn` / `r.profile.delivery` / `r.profile.deliveryUrl` 控制当前模式下的操作按钮与提示；同步修正 `handlers.ts:188-197` 的 mock 行为并补充切换模式的单测。

#### [P1-5] SSE 读流阶段异常未被转成 `ApiError(NETWORK_ERROR)` 致断线恢复死代码，且未处理 `status.replay=true`
- **位置**：`apps/web/src/api/chat.ts:92-129`；`apps/web/src/features/chat/ChatPage.tsx:158-176, 222-253`；`apps/web/src/features/chat/chatMachine.ts:168-177`
- **触发条件**：
  1. **流中断线**：`streamRecommendation` 仅在 `fetch()`（第 93-109 行）外包了 `try/catch`，而在读取字节流 `for (;;) { await reader.read(); }`（第 124-128 行）处**没有 `try/catch`**。一旦 SSE 建立并收到 `status`（`requestId` 已赋值）后网络断开，`reader.read()` 抛出原生 `TypeError`（非 `ApiError`），进入 `ChatPage.tsx:241` 时 `isApiError(err)` 为 `false`，第 242-253 行通过 `conversationApi.status(requestId)` 查结果的逻辑**永远不可达**！
  2. **幂等重放**：对在途请求用相同 `Idempotency-Key` 重放时，Java `StreamDispatcher.java:98-115` 仅发送 `status {state: "RUNNING", replay: true}` + `done {state: "RUNNING"}`（无 `result`/`error`）。`ChatPage.tsx:160` 丢弃了 `e.replay`，紧接着 `done` 进入 `chatMachine.ts:172` 被当成通用错误 `phase: 'error', errorCode: 'RUNNING'`，未按 `recommendation-api.md` 调用 `GET /recommendations/{requestId}`。
- **影响**：违反 `recommendation-api.md` §一轮选餐 契约；网络抖动后不仅无法恢复已生成结果，还会直接提示“出了点问题”并给出“重试”按钮，诱导用户新发一次收费请求。
- **修复建议**：
  1. 将 `reader.read()` 循环包入 `try/catch`，非 `AbortError` 一律封装为 `new ApiError({ code: NETWORK_ERROR, status: 0, retryable: true })`；
  2. 断线查 `conversationApi.status(requestId)` 后完整分发终态（`result` / `errorCode` / `CANCELLED` / 仍在 `RUNNING` 则进入 `concurrency` 等待态而非报错）；
  3. `status` 事件检测到 `e.replay === true` 且流结束前未收到 `result`/`error` 时，在流结束后主动调用 `conversationApi.status(requestId)`。

#### [P1-6] 聊天处于 `verify` 状态后点击发送会复用上一轮已完成请求的 `Idempotency-Key`，触发 409 `IDEMPOTENCY_CONFLICT`
- **位置**：`apps/web/src/features/chat/ChatPage.tsx:201-208, 370-374`
- **触发条件**：
  1. 第 1 轮发送成功，`lastKey.current` 保留为 `K1`（且成功完成后从未清空）。
  2. 用户输入第 2 轮新消息，若 Turnstile 未就绪/需要交互，`ts.consume()` 返回 `null`，进入 `phase = 'verify'`。
  3. 用户完成 Turnstile 勾选后点击主“发送”按钮，第 372 行 `reuseKey: ['busy', 'challengeFailed', 'verify'].includes(state.phase)` 为 `true`，把第 1 轮已使用的 `K1` 发给第 2 轮新消息。
  4. 同理，在 `busy` 或 `challengeFailed` 状态下，若用户修改了输入框内容或筛选条件后点主发送按钮，也会把旧 key 用在新 payload 上。
- **复现验证**：Java `AdmissionLedger.java:104-116` 查到 `user_id + K1` 存在且 `payload_hash` 不等，必抛 `409 IDEMPOTENCY_CONFLICT`。
- **影响**：Turnstile 触发交互验证或失败后修改文案重试时必然触发幂等键冲突。
- **修复建议**：将 `lastKey` 改为 `{ key: string; fingerprint: string } | null`，仅在发生 pre-admission 失败时保留，请求成功或取消或进入 `verify`（尚未发请求）时清空；只有本次发送的 payload 指纹与失败记录完全一致时才允许 `reuseKey`。

#### [P1-7] 切换账号登录未清理上一账号私人缓存与草稿；退出登录与密码重置清理不完整
- **位置**：`apps/web/src/features/auth/AuthPages.tsx:75-81, 231-244`；`apps/web/src/features/auth/sessionActions.ts:11-15`；`apps/web/src/features/chat/conditions.ts:63-70`
- **触发条件**：
  1. **切换账号**：用户 A 已登录，直接访问 `/login` 或 `/register` 登录用户 B（未先点退出）。`AuthPages.tsx:80, 237` 直接 `setSession` 并跳转，未清理 TanStack Query 的 `PRIVATE_KEYS`（`staleTime: 30s`）和 `sessionStorage` 草稿。
  2. **退出残留聊天条件**：`sessionActions.ts:11-15` 的 `clearPrivateState` 未调用 `resetChatConditions()`（尽管 `docs/frontend-web/lld-opus.md:51` 明确写了“清草稿与聊天条件”，且 `resetChatConditions()` 已导出但未被业务代码调用）。
  3. **密码重置未跨 Tab 广播**：`AuthPages.tsx:242` 密码重置后仅清理当前 Tab，未发 `BroadcastChannel('llm-auth')` 通知同源其他 Tab 同步退出。
- **影响**：共享浏览器下切换账号会短暂串显前一位用户的额度/会话缓存，并把前一位用户的草稿带入 `/chat`（违背 `tech-stack-requirements.md` §4“退出或切换账号时清空”）；前一位用户的过敏原与预算条件也会滞留；密码重置后其他打开的标签页仍保留旧登录 UI。
- **修复建议**：
  1. `clearPrivateState` 增加 `resetChatConditions()`；
  2. 登录/注册成功拿到 `tok.user` 时，若先前已有登录用户或本地存在私人缓存，先清理 `PRIVATE_KEYS`；若切换了不同 `user.id`，同时清空草稿与聊天条件；
  3. 抽出 `broadcastLogout()` 供 `logout()` 与密码重置成功共用。

#### [P1-8] 搜索筛选与聊天条件缺少 `excludeProteins`（蛋白/肉类排除），导致聊天“条件变更待确认”形成死胡同
- **位置**：`apps/web/src/features/catalog/FilterPanel.tsx:81-87`；`apps/web/src/features/catalog/filters.ts:5-15, 62-75`；`apps/web/src/features/chat/ConditionDialog.tsx:121-140`；`apps/web/src/api/chat.ts:25-31`；`apps/web/src/features/chat/chatMachine.ts:278-285`
- **触发条件**：用户在聊天输入框输入“不吃猪肉”或“不要海鲜” -> `detectConditionChange` 命中规则并弹出“条件变更待确认（排除肉类 / 排除海鲜）” -> 用户点击“去确认条件”打开 `ConditionDialog` -> 弹窗仅渲染 `taxonomy.allergens`（12 项），完全没有 `taxonomy.proteins`（`pork`、`beef`、`chicken`、`lamb_goat`、`seafood`、`other_poultry`）。搜索侧栏同样无法筛选 `excludeProteins`。
- **影响**：前端已内置全部 6 项蛋白的中文翻译（`zh-CN.json:93-98`），后端 `/taxonomy`、目录接口和推荐接口均完整支持 `excludeProteins` 及严格核实，但界面缺入口，导致聊天提示把用户导向一个无法完成操作的弹窗。
- **修复建议**：在 `SearchFilters`、`ChatConditions`、`FilterPanel`、`ConditionDialog`、`toQueryParams`、`toFilters` 中完整接入 `taxonomy.proteins` -> `excludeProteins` 参数，并同步渲染已选 chip 和未知警告。

---

### P2（中）

#### [P2-1] 流内 SSE `error` 事件误清空用户输入；额度重置时间未知时按钮显示 epoch 0 伪造时间
- **位置**：`apps/web/src/features/chat/ChatPage.tsx:237-238, 358-363`；`apps/web/src/features/chat/chatMachine.ts:264`
- **触发条件**：
  1. 推荐流建立后服务端发送 `event: error`（如 `DATA_CHANGED`、`PROVIDER_TIMEOUT`、`INVALID_MODEL_OUTPUT`）+ `done`，`streamRecommendation` 正常 resolve，`ChatPage.tsx:237-238` 仍执行 `setText(''); clearDraft();`，把用户输入清空（违背规范 §6.1“输入已保留”）；
  2. 收到 `USER_DAILY_QUOTA_EXCEEDED` 且 `resetAt` 与 `Retry-After` 均未知时，`chatMachine.ts:264` 返回 `{ kind: 'until', until: 0 }`，`ChatPage.tsx:361` 调用 `formatClock(new Date(0).toISOString())`，在悉尼时区显示 `10:00 后可发送`（北京时区显示 `08:00 后可发送`）。
- **影响**：流内失败后用户刷新或改写消息时原输入丢失；额度重置时间缺失时界面展示错误的重置时刻。
- **修复建议**：仅在流内收到 `result` 事件时清空输入与草稿；当 `button.kind === 'until'` 且 `button.until <= 0` 时展示专门文案（如“明日重置后可发送”），不格式化 `new Date(0)`。

#### [P2-2] 门店菜单未做游标分页（默认截断 20 条）且切换门店路由时状态未重置
- **位置**：`apps/web/src/features/catalog/RestaurantPage.tsx:95-99, 111-115`
- **触发条件**：
  1. `catalogApi.menu(id, menuParams)` 使用单次 `useQuery` 且未传 `limit`/`cursor`，Java 默认 `limit=20`（`CatalogQuery.java:131`），超过 20 个规格报价的门店菜单被静默截断，也未处理翻页 `409 DATA_CHANGED`；
  2. 从 `/restaurants/a` 跳到 `/restaurants/b` 时，React 复用 `RestaurantPage` 实例，`qInput`、`q`、`cat` 保留前一家店的状态。
- **影响**：大菜单门店丢失后续菜品；跨店跳转出现错误的店内搜索过滤或分类残留。
- **修复建议**：门店菜单改用 `useInfiniteQuery`（传 `limit: '50'` 并支持加载更多和 `DATA_CHANGED` 重载）；对 `RestaurantPage` 按 `id` 重置本地状态（或拆子组件设 `key={id}`）。

#### [P2-3] 账号流程三处交互与健壮性缺陷
- **位置**：`apps/web/src/features/auth/AuthPages.tsx:68-89, 131, 179, 193, 315, 343-355, 378-392`；`apps/web/src/features/auth/turnstileCore.ts:21-33`
- **触发条件**：
  1. 注册/找回密码第 1 步点发码会将 `touched` 置 `true`，进入第 3 步时密码框为空立即显示红色错误态（`aria-invalid=true`）；
  2. 收到 `429 AUTH_RATE_LIMITED` 时，顶部提示条虽展示倒计时，但登录提交按钮（第 131 行）与发码按钮（第 315/350 行）未被禁用，用户可继续连续提交；
  3. `turnstileCore.ts:24-31` 中 `loadTurnstileScript()` 首次脚本加载失败时 `scriptPromise` 永久缓存 rejected Promise，后续页面内无法恢复加载。
- **影响**：表单校验体验差、限流期可能引发多余 429 请求、线上偶发脚本加载失败后必须强刷整个页面。
- **修复建议**：按步骤拆分 `emailTouched` / `pwTouched`；`AUTH_RATE_LIMITED` 期间按 `retryUntil` 禁用提交/重发按钮；`loadTurnstileScript` 在 `onerror` 中置 `scriptPromise = null`。

#### [P2-4] 规范细节、枚举覆盖与文案分离（C-1）缺口
- **位置**：
  - `apps/web/src/features/catalog/RestaurantPage.tsx:376`：AI 概览卡只渲染 `查看来源（N）` 文本，未展示 `r.overview.sources` 的具体来源条目与安全链接（规范 §5.3 要求显示“来源链接”）；
  - `apps/web/src/features/catalog/Cards.tsx:151`：`zh: item.nameZh ?? item.dishName` 在缺中文译名时重复拼接原菜名；
  - `apps/web/src/i18n/locales/zh-CN.json:288-297, 556-570`：缺少 Java `CatalogData.java` 已定义的 `dishType`（`SALAD_LIGHT`、`SET_COMBO`、`DESSERT`、`BEVERAGE`、`ADDON_SIDE`）与 `priceCondition`（`BEFORE_4PM`、`AFTER_4PM`），会直接渲染英文枚举名；
  - `apps/web/src/app/routes.tsx:43`（`正在加载……`）、`apps/web/src/features/chat/ChatPhaseView.tsx:193`（`'所选的菜'`）、`apps/web/src/lib/time.ts:24,26,32,47,57-59,73-74` 硬编码中文文案，违背规范 C-1；
  - `apps/web/src/features/chat/conditions.ts:21`：默认勾选 `allergens: ['peanut']`（原型演示默认值带入正式应用，会无故排除所有含花生菜品并给每张卡挂花生未知警告）。
- **修复建议**：补齐缺失枚举翻译与 AI 概览来源展示；`nameZh` 缺省时不重复原名；将硬编码中文迁入 `zh-CN.json`；聊天默认 `allergens` 改为 `[]`。

#### [P2-5] 可访问性与组件库细节：antd 6 废弃 prop 告警、`prefers-reduced-motion` 未同步、部分点击目标 < 44px
- **位置**：
  - `apps/web/src/features/chat/ConditionDialog.tsx:48`：使用已废弃的 `maskClosable`，运行测试时向 stderr 大量刷出 `Warning: [antd: Modal] 'maskClosable' is deprecated. Please use 'mask.closable' instead.`；
  - `apps/web/src/app/Providers.tsx:43`：`token.motion: true` 写死，未监听 `prefers-reduced-motion: reduce` 动态置 `false`（规范 A-5）；
  - `apps/web/src/styles/app.css:869, 993, 1166`：`.filters label.check`（`32px`）、`.crumb a`（`32px`）、`.hist a`（`40px`）小于规范 A-3 要求的 `44px` 最小点击目标。
- **修复建议**：改用 `mask={{ closable: true }}`；在 `ThemedAntd` 中监听 `matchMedia('(prefers-reduced-motion: reduce)')` 动态设置 `motion`；将上述交互目标的 `min-height` 调至 `44px`。

#### [P2-6] 测试质量、契约盲区与 Node 25 环境兼容问题
- **位置**：`apps/web/package.json:8`；`apps/web/src/test/setup.ts:39`；`apps/web/src/api/__tests__/http.test.ts:37`；`apps/web/e2e/app.spec.ts:4-13, 22-62`；`apps/web/src/mocks/handlers.ts`；`docs/frontend-web/ac-opus.md:19`
- **触发条件与复现结果**：
  1. **Node 25 兼容**：`package.json:8` 声明 `"engines": { "node": ">=22" }`，但在本机 Node v25.7.0 直接运行 `./node_modules/.bin/vitest run` 时，**13 个文件 178 项测试全部失败**（`TypeError: localStorage.clear is not a function`，Node 25 默认启用的实验性 Web Storage 无 `--localstorage-file` 时破坏了 jsdom `localStorage`）；加上 `NODE_OPTIONS=--no-experimental-webstorage` 后 178/178 全部通过。
  2. **暗色 axe 检查缺失与文档不符**：`e2e/app.spec.ts:22-42` 的 axe 扫描仅在浅色主题下运行，`PAGES` 也遗漏了 `/forgot-password` 与 `/search?tab=restaurants`；但 `docs/frontend-web/ac-opus.md:19` 宣称“暗色对比度达标……axe 检查”。
  3. **单测/mock 契约偏差**：`http.test.ts:37` 将 `REFRESH_RETRY` mock 为 HTTP `409`（`retryable: true`），而 Java 实际返回 HTTP `401`（`retryable: false`）；`handlers.ts:78,157` 的门店搜索 `q` 误按菜名匹配而非门店名（Java `CatalogService.java:406-410` 搜门店名）；`handlers.ts:318` 缺 Cookie 返回 `AUTH_REQUIRED` 而非 `SESSION_REVOKED`；`handlers.ts:455` 的 `USER_RATE_LIMITED` 返回 `retryable: false` 而 Java 为 `true`；`account.ts:8,22-24` 把 `ApiResult<Void>`（`data: null`）声明并 mock 为 `boolean`。
  4. **高风险路径未覆盖**：缺少多轮对话版本校验、跨 Tab 退出（`BroadcastChannel`）、Web Locks 并发刷新、断线查状态、`MenuItemPage` 5xx 错误、外链协议过滤与账号切换清理的自动化测试。
- **修复建议**：在 `vitest.config.ts` / `setup.ts` 兼容 Node 25（或明确 `engines.node` / 在测试脚本规避 webstorage 冲突）；补齐暗色模式 axe 扫描与遗漏路由；将 `handlers.ts` 和 `http.test.ts` 严格对齐 Java 契约并补充上述关键用例。

---

### P3（低）

#### [P3-1] SSE 解析器在跨 chunk 拆分 `\r\n` 时会提前触发事件分发
- **位置**：`apps/web/src/api/sse.ts:33-41`
- **触发条件**：chunk 1 恰好以 `\r` 结尾、chunk 2 以 `\n` 开头时，chunk 1 消费 `\r` 后，chunk 2 开头的 `\n` 被解析为空行，提前触发 `dispatch()`。
- **影响**：若中间代理输出 CRLF 且在 `\r`/`\n` 边界分包，会导致多行 `data` 被拆断或丢失事件名（Spring 默认 `\n`，当前风险低）。
- **修复建议**：当 `idx === buffer.length - 1 && buffer[idx] === '\r'` 时暂不消费，等下一 chunk 拼入后再判断是否为 `\r\n`。

#### [P3-2] `apps/web/deploy/nginx.conf` 缺少 CSP、安全头未覆盖静态目录、未屏蔽 Swagger/MSW 路径
- **位置**：`apps/web/deploy/nginx.conf:8-41`
- **触发条件**：按该参考配置直接上线部署。
- **影响**：缺少 `tech-stack-requirements.md` §5.4 要求的 `Content-Security-Policy`（注意 `index.html:12-28` 含内联脚本，配置严格 CSP 时需使用 SHA-256 hash 或改为外置同步脚本）；`X-Content-Type-Options` / `Referrer-Policy` 仅在 `location /`，未覆盖 `/static/` 与 `/persona/`；未屏蔽 `/swagger-ui/`、`/v3/api-docs/`（§5.1）和 `/mockServiceWorker.js`；建议补充 `set_real_ip_from` 说明以配合 Cloudflare Tunnel 传递真实客户端 IP（`auth-api.md:23`）。
- **修复建议**：在各 `location` 统一补充安全响应头与基础 CSP 模板，增加屏蔽规则和受信代理注释。

#### [P3-3] 性能与依赖：仅用 3 个 Ant Design 组件引入约 957 KB 产物，且 `dayjs` 为未使用的直接依赖
- **位置**：`apps/web/package.json:33, 35`；`apps/web/src/app/Providers.tsx:3-4, 34-48`
- **触发条件**：打开任意页面（包括未用到 Modal/Drawer/Slider 的首页），入口 `Providers.tsx` 均同步加载 `antd` `ConfigProvider` 与 `antd/locale/zh_CN`；另经全仓检索，`dayjs` 在 `apps/web/src/`、`e2e/` 中没有任何直接引用。
- **影响**：首屏包体积偏重（ADR 0015 自述真实构建 957 KB / gzip 318 KB），存在多余直接依赖。
- **修复建议**：移除 `package.json` 中未直接使用的 `dayjs`；CI 构建步骤增加产物大小输出/阈值观测；后续可将 antd `ConfigProvider` 下沉至按需加载页或换更轻量交互原语。

#### [P3-4] `RecommendationResult` 缺少 `observedAt` 等字段的契约缺口未列入 `docs/frontend-web/api-opus.md`
- **位置**：`apps/web/src/features/chat/ChatCards.tsx:94`；`docs/frontend-web/api-opus.md:27-36`
- **触发条件**：对接真实 Java 后端（`RecommendationService.java:81-103`）展示推荐卡片时，`result` 未包含 `observedAt`、`variantLabel`、`distanceMeters`，卡片来源行会恒显示 `观测于 未知`。
- **修复建议**：将 `RecommendationResult` 缺少 `observedAt` / `variantLabel` / `distanceMeters` 补充到 `docs/frontend-web/api-opus.md` §3 的后端缺口表中，便于联调对齐。

---

## 三、重点专项核对矩阵

| 检查维度 | 结论 | 说明 |
| --- | --- | --- |
| **Java 契约一致性** | **不通过** | `ApiResult` 解包、`Retry-After` 解析、SSE `{request_id,seq,data}` 外壳和消息字节算法与 Java 一致；但存在 **P0-1**（`sort=distance` 缺 `near`）、**P0-2**（未刷会话 `version`）、**P0-3**（刷新轮换 `SESSION_REVOKED`）、**P1-4**（查门店带 `mode`）、**P1-5**（SSE 断线/`replay=true`）、**P1-6**（`verify` 复用旧幂等键）等多项破坏性不一致 |
| **安全边界** | **不通过** | Access Token 确仅在内存（Zustand），且不自动重发收费 AI 请求；但存在 **P0-3/P0-4**、**P1-1**（生产默认 mock Turnstile + 打包 `mockServiceWorker.js`）、**P1-2**（外链无协议校验）、**P1-7**（切换账号与退出清理不全） |
| **规范 v0.4 符合度** | **部分通过** | 18 种聊天状态、8 种目录状态、账号错误、暗色「夜港」Token、五位 AI 娘与署名、无 `模型：` 均已覆盖且视觉高度还原；缺口在 **P1-8**（无 `excludeProteins`）、**P2-1**、**P2-4**（AI 概览来源链接/缺失枚举/默认勾选花生） |
| **可访问性 / 键盘 / 手机** | **基本通过（有中项）** | 语义 HTML、跳到正文、radio group、焦点与手机布局实现较好；待修 **P2-5**（antd 6 废弃 prop、`prefers-reduced-motion`、部分点击目标 < 44px）与暗色 axe 检查 |
| **CI 与文档一致性** | **需完善** | CI 覆盖了 lint/format/typecheck/test:coverage/build/e2e，但未校验生产构建不含 MSW/mock；`lld-opus.md:51`（退出清聊天条件）、`ac-opus.md:19`（暗色 axe）与实际代码存在出入 |

---

## 四、实际运行命令与结果

所有命令均在只读快照 `<review-root>/apps/web` 下执行，未修改快照内任何文件，未安装依赖，未联网（本机 Node `v25.7.0`）：

1. **TypeScript 类型检查**
   - 命令：`./node_modules/.bin/tsc --noEmit -p tsconfig.json`
   - 结果：**通过**（退出码 `0`，无输出）

2. **ESLint 检查**
   - 命令：`./node_modules/.bin/eslint . --max-warnings=0`
   - 结果：**通过**（退出码 `0`，0 errors / 0 warnings）

3. **Prettier 格式检查**
   - 命令：`./node_modules/.bin/prettier --check .`
   - 结果：**通过**（退出码 `0`，`All matched files use Prettier code style!`）

4. **Vitest 单元与组件测试（默认 Node v25.7.0 直接运行）**
   - 命令：`./node_modules/.bin/vitest run`
   - 结果：**失败**（退出码 `1`，`Test Files 13 failed (13)` / `Tests 178 failed (178)`，耗时 35.62s）。根因：`--localstorage-file` 警告及 `TypeError: localStorage.clear is not a function`（Node 25 实验性 Web Storage 与 jsdom 冲突，见 **[P2-6]**），同时伴随大量 `[antd: Modal] 'maskClosable' is deprecated` 告警（见 **[P2-5]**）。

5. **Vitest 单元与组件测试（禁用 Node 25 实验性 Web Storage 复测）**
   - 命令：`NODE_OPTIONS=--no-experimental-webstorage ./node_modules/.bin/vitest run`
   - 结果：**通过**（退出码 `0`，`Test Files 13 passed (13)` / `Tests 178 passed (178)`，耗时 3.60s；stderr 仍输出大量 `[antd: Modal] 'maskClosable' is deprecated` 告警）。

---

## 五、结论

**REQUEST_CHANGES**

在合入前，建议优先完成以下阻断与高危修复：
1. 修复全部 **4 项 P0**（`sort=distance` 与 `near` 契约、聊天会话 `version` 刷新、多 Tab 刷新/`SESSION_REVOKED` 恢复、`SESSION_REVOKED` 草稿误删）；
2. 修复全部 **8 项 P1**（生产构建禁用默认 mock Turnstile 并剔除 `mockServiceWorker.js`、外链协议校验、菜品页 5xx 误判 404、查门店不传 `mode`、SSE 读流异常捕获与 `replay=true`、`verify` 幂等键复用、账号切换与退出完整清理、补齐 `excludeProteins`）；
3. 收紧 MSW `handlers.ts` 与测试契约，补充暗色 axe 检查和真实后端联调回归。
