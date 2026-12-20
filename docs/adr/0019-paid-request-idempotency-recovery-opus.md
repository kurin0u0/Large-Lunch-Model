# ADR 0019 · 收费推荐请求：幂等键按输入绑定，断流后只用 GET 恢复

**状态** 已采纳（2026-12-20，Opus）。来自 Codex P1-05 至 P1-09 与 Antigravity P0-2、P1-5、P1-6、P2-1。

**背景** `POST /recommendations/stream` 会计额度，技术栈 §4 要求前端永不自动重发。第一版的问题：

- 幂等键和输入没有绑定：上一轮已完成后，验证或重试时还可能复用旧键，触发 `409 IDEMPOTENCY_CONFLICT`；
- 读流中途断开时没有按契约查原请求，用户只能再发一次，可能重复扣额度；
- 多轮对话没有每轮更新 `expectedConversationVersion`，第二轮起必然 `VERSION_CONFLICT`；
- 切换会话后，旧流的回调还会写进新页面。

Java 的契约（`AdmissionLedger`、`StreamDispatcher`）：

- 同键同内容会 replay 原请求，不再调用模型，这个判断在 Turnstile 之前；同键不同内容返回 409；
- 准入前失败（Turnstile、限流、并发、额度、AI 忙）会释放键；
- 返回 200 SSE 说明请求已被准入；
- `GET /recommendations/{id}` 只读查询原请求，不收费。

**决定**

1. **一次尝试 = 一个业务快照**：`{key, fingerprint(账号, 会话, 消息, 条件), 会话, 版本, 结局}`。结局分三种：
   - `unknown`：断网，或 200 但没拿到 requestId；
   - `preAdmission`：明确没被准入；
   - `admitted`：拿到了 requestId。
2. **复用规则**：
   - `unknown` 且指纹相同：用同一个键、同一个版本再试，Java 会 replay；
   - `preAdmission` 且指纹相同、最新版本没变：复用键；
   - 其他情况（上一轮已准入、改了消息或条件、版本变了）一律换新键。
3. **每轮取最新版本**：已有会话时，发送前用 `fetchQuery(staleTime: 0)` 读会话详情，拿最新 `version`。每轮结束后刷新会话、列表和额度。
4. **断流只查不发**：`streamRecommendation` 不抛读流错误，而是返回结局 `{requestId, state, result, errorCode, done, broken}`。以下情况都算断流：
   - 读流异常或提前 EOF；
   - envelope 不合法；
   - `request_id` 前后不一致，或 `seq` 不递增。
   
   拿到 requestId 就用 `pollStatus` 只 GET 轮询，间隔 1.5 s、最多 60 s。查到终态就按终态显示；查不到就显示“还没查到这次的结果”卡片，用户可以“再查一次”（GET）或“停止它”（cancel）。停止请求没送到时也按结果未知处理，不说“已停止”。
5. **操作归属**：每个异步操作记下 `{AbortController, 账号, 纪元, 会话, requestId}`。回调更新界面前核对它仍是当前操作、未中止、纪元未变。切换会话或离开页面时中止，中止会主动取消读流。会话在途中过期时提示重新登录，不卡在进行中。
6. **统一发送闸门**：输入框、历史卡片“按现在的数据重新问”、错误卡片重试、条件确认卡片“按原条件”都走同一个 `send`。以下情况一律不发：
   - 有在途操作；
   - 限流倒计时未结束；
   - 额度用完；
   - 并发限制尚未解除。
   
   并发限制时每 4 s 用 GET 查一次用量。解除后提示用户自己点“重新发送”，不自动发。
7. **输入只在拿到真正的推荐后清空**，而且要求输入框里还是发出去的那条。空结果、错误、取消都保留输入。

**后果**
- 断网重试、Turnstile 失败重试不会重复扣额度，也不会撞上 `IDEMPOTENCY_CONFLICT`。
- 用户可能看到“还没查到这次的结果”。这比自动重发更安全，卡片上写明了不会重发。
- 测试：`src/api/__tests__/chat.test.ts`（流结局、envelope 校验、重放、`pollStatus`）、`src/features/__tests__/chat-flow.test.tsx`（同键 / 新键、多轮版本、断流恢复、待确认卡片、停止失败、切换会话、闸门、并发恢复、额度未知）。
