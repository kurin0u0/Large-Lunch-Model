# Large-Lunch-Model PR #7 独立代码评审报告

| 项目 | 内容 |
|---|---|
| 评审者 | Codex（gpt-6.3-astra） |
| 评审日期 | 2026-12-20 |
| PR | #7 · React Frontend |
| 基线 | `origin/main` · `c2b393c138199d01c9f55954b26733db07c59892` |
| HEAD | `origin/feat/react-frontend-opus` · `f5066986a9aefb632c0867c063e8f8f285294163` |
| 变更规模 | 143 个文件，新增 16,750 行，删除 3 行 |
| 评审方式 | 只读代码审查、Java / OpenAPI 契约核对、现有测试、进程内合成数据复现 |
| **总体结论** | **REQUEST_CHANGES** |

## 一、评审摘要

本 PR 的技术栈、模块划分、主题系统、AI 娘资源管理、独立 SSE 请求路径，以及前端测试基础设施整体方向合理。TypeScript strict 和 ESLint 检查通过。解决当前 Node 环境的 Web Storage 兼容问题后，现有 178 项测试全部通过。

但当前实现存在四类必须在合并前解决的阻断问题。

1. **账号隔离失效。** 已复现账号 B 登录后读到账号 A 的草稿及私人会话。
2. **刷新身份变化后继续发送原操作。** 已复现账号 A 输入的消息通过账号 B 的身份发起收费推荐请求。
3. **过敏原核实语义错误。** 未经人工核实的 `CONFIRMED_ABSENT` 会显示为“人工核实不含”。
4. **规格之间错误共享过敏原结论。** 已复现同一道菜两个规格分别为不含和含花生，详情页仅显示“已核实不含花生”。

此外，真实 Java API 下的默认门店搜索会返回 400，多轮会话版本未同步，SSE 断流恢复路径实际不可达，MSW 又没有执行足够的契约校验。这些问题说明当前测试通过以及节点 AC 全部标记为通过，尚不足以证明前端可以直接联调。

### 问题统计

| 等级 | 数量 | 含义 |
|---|---:|---|
| P0 阻断 | 4 | 涉及私人数据隔离、跨账号操作或过敏原事实误导 |
| P1 高 | 12 | 核心业务流程、认证、收费请求状态及真实 API 联调失败 |
| P2 中 | 12 | 契约偏差、状态处理、可访问性及测试有效性 |
| P3 低 | 2 | 输入兼容性、资源加载优化 |
| **合计** | **30** | |

## 二、评审依据与范围

本次以以下文件为评审依据。

- `docs/03-specs/frontend/frontend-ui-ux-spec-opus.md` v0.4，重点核对 §5、§6、§7、§9。
- `tech-stack-requirements.md` §4。
- `docs/03-specs/api/auth-api.md`。
- `docs/03-specs/api/catalog-api.md`。
- `docs/03-specs/api/recommendation-api.md`。
- `contracts/openapi/business-api.json`。
- `services/business-api/` 下的 Java 实现和 MyBatis mapper。
- 本 PR 新增的 `docs/frontend-web/`、ADR 0015–0017、CI、README 和 CHANGELOG。

已确认基线与 HEAD 的 merge-base 为 `c2b393c`，本 PR 没有修改 `services/business-api/` 或 OpenAPI 快照。

以下问题中的前端 `src/`、`e2e/`、`public/` 相对 `apps/web/`。Java 文件均位于 `services/business-api/`，引用对应的类名和源码行号。

标注“实测”的结果来自本地现有测试或额外执行的进程内测试。额外测试使用真实前端组件、React Router、TanStack Query 和状态管理代码，HTTP 与 SSE 响应全部由合成数据提供。涉及真实 Java 返回值的推断单独注明，未启动实际后端。

---

# 三、P0 阻断问题

## P0-01　切换账号后可读取上一账号的私人会话和草稿

**位置**

- `src/features/auth/AuthPages.tsx:46-52,75-81,230-238`
- `src/features/chat/ChatPage.tsx:108-141,329,399-410,470-477`
- `src/features/account/AccountPage.tsx:113-116`
- `src/app/queryClient.ts:8-9`
- `src/stores/draft.ts:5-35`

**触发条件**

账号 A 已登录并打开私人会话，输入未发送草稿，随后通过 SPA 路由进入登录页，直接登录账号 B。

`setSession()` 直接覆盖用户身份。会话列表、会话详情和额度使用的 Query key 分别为 `['conversations']`、`['conversation', routeId]` 和 `['usage']`，均没有用户身份。草稿也没有 owner 信息。

**实测复现**

1. 使用账号 A 加载包含 `A-private-turn` 的私人会话。
2. 输入 `A-private-draft`。
3. 在同一 SPA 中进入 `/login` 并登录账号 B。
4. 登录完成后，Session 中的用户 ID 已切换为 2。
5. 输入框仍包含 A 的草稿，侧栏仍显示 A 的历史标题。
6. 点击历史标题后，A 的私人消息仍可见。登录 B 后没有重新请求该会话。

**影响**

私人消息、饮食偏好及其他可能包含个人信息的草稿发生跨账号泄露。Java 的会话 owner 校验无法保护已经留在浏览器缓存中的数据。

**修复建议**

- 将所有私人 Query key 按用户 ID 或 authentication generation 隔离。
- 登录、注册、refresh 返回不同身份时，统一取消旧请求并清除旧身份的数据。
- 区分匿名草稿和已登录用户草稿，只允许匿名登录恢复或同一账号恢复。
- 增加 A → B、A → anonymous → B 和旧请求迟到的组件级回归测试。

## P0-02　401 刷新切换身份后，A 的消息会以 B 的身份发起收费请求

**位置**

- `src/api/http.ts:51-64,97-114`
- `src/features/chat/ChatPage.tsx:210-230`
- `src/api/chat.ts:83-105`
- `AccessTokenManager.java:78-83,108-109`

**触发条件**

账号 A 的页面仍持有旧 Access Token，其他 tab 登录账号 B，浏览器共享的 Refresh Cookie 已属于 B。A 在新会话页面发送消息，创建会话时收到 `401 AUTH_REQUIRED`。

Axios interceptor 刷新成功后无条件重放创建会话请求。后续 `streamRecommendation()` 又从全局 store 读取最新 Access Token。

**实测结果**

在合成响应中让 A 的创建会话请求返回 401，refresh 返回 B 的身份，记录到以下调用顺序。

| 操作 | 请求身份 |
|---|---|
| 第一次创建会话 | A |
| refresh 后重放创建会话 | B |
| 发送内容为 `A message` 的推荐请求 | B |

最终 Session 用户 ID 为 2。

**影响**

A 的消息可能进入 B 的私人历史，消耗 B 的额度。整个过程中，收费 SSE POST 只发送一次，但发起操作时确认的身份已经发生变化。

**修复建议**

在用户点击发送时捕获 user ID 和 authentication generation。任何 refresh、会话创建及其他异步步骤结束后都需要重新核对。发现身份变化时终止原操作，清理旧状态，并要求当前用户重新确认。

Axios 自动重放同样需要绑定发起请求时的身份。

## P0-03　未人工核实的过敏原被显示为已核实不含

**位置**

- `src/lib/facets.ts:14-35`
- `src/features/catalog/Cards.tsx:31-39`
- `src/features/catalog/MenuItemPage.tsx:60-66,210-216`
- `src/lib/__tests__/facets.test.ts:4-20`
- `CatalogValidation.java:123-128,170`
- `CatalogService.java:277-290`
- `CatalogMapper.xml:15-19,58-65`

**触发条件**

Java 返回合法的以下数据。

```json
{
  "facets": {
    "allergen_peanut": "CONFIRMED_ABSENT"
  },
  "verifiedAttributes": []
}
```

Java 允许导入数据中存在 `CONFIRMED_ABSENT`。人工审核信息另外通过 `verifiedAttributes` 标识。严格模式的 SQL 明确要求对应人工核实记录为 `CONFIRMED_ABSENT`。

前端当前判断为：

```ts
value === 'CONFIRMED_PRESENT' ||
value === 'CONFIRMED_ABSENT' ||
verified.has(attr)
```

**实测结果**

调用 `classifyFacets()` 返回：

```json
{
  "bucket": "verified",
  "present": false
}
```

卡片因此显示“✓ 不含花生”，菜品详情将其归入“已核实”，并附“人工核实”。

现有 `facets.test.ts:17` 还明确断言这一错误行为。测试中用于表示未核实不含的 `ABSENT` 并非 Java 合法 allergen 枚举。

**影响**

用户会将菜单来源的数据误认为人工核实结论，直接违反普通模式和严格模式的事实边界。涉及过敏原，必须阻断合并。

**修复建议**

- 只有 `verifiedAttributes` 包含该属性且值为 `CONFIRMED_ABSENT`，才允许显示“人工核实不含”。
- 未核实的缺失声明进入未知或未核实类别。
- 对 `LIKELY_PRESENT` 等值保持风险提示，不能仅凭存在审核记录就改写为确定含有。
- 使用 Java 允许的枚举组合重写测试，并覆盖严格模式 SQL 对应的判定矩阵。

## P0-04　同一道菜不同规格共用第一条报价的过敏原结论

**位置**

- `src/features/catalog/RestaurantPage.tsx:65-73,220-238`
- `src/features/catalog/MenuItemPage.tsx:93-94,132-137,200-228`
- `src/features/catalog/Cards.tsx:168-170`
- `src/features/chat/ChatCards.tsx:97-100`
- `CatalogMapper.xml:15-19,110-114`

**触发条件**

同一 `dishId` 对应多个 `variantKey`，不同规格的过敏原核实情况不同。

门店菜单按 `dishId` 聚合后只使用 `g.first` 显示过敏原。菜品详情查询全部报价，但只对 `items[0]` 执行 `classifyFacets()`。搜索和推荐卡片进入详情页时也仅传递 `dishId`。

源码中“规格之间相同”的假设与 Java 契约冲突。人工核实实际绑定 release、dish、variant 和 attribute。

**实测复现**

构造同一道菜的两个规格。

| 规格 | 花生属性 |
|---|---|
| `small` | 人工核实 `CONFIRMED_ABSENT` |
| `large` | 人工核实 `CONFIRMED_PRESENT` |

详情页同时渲染两行报价，但过敏原区域只显示“已核实、不含花生、人工核实”，没有展示 `large` 规格含花生。

**影响**

用户查看或选择另一个规格时可能得到完全错误的过敏原结论。严格搜索和 AI 推荐已经核实的规格，进入详情后也可能失去原有身份。

**修复建议**

- 跳转详情时携带 `priceId` 或明确的 `variantKey` 和渠道。
- 过敏原区域与当前选择的具体规格绑定。
- 门店聚合卡片按规格显示风险，或明确标注“各规格信息不同”。
- 对规格间存在差异以及渠道切换的情况增加回归测试。

---

# 四、P1 高优先级问题

## P1-01　默认门店搜索缺少 `near`，真实 Java API 将返回 400

**位置**

- `src/features/catalog/filters.ts:62-74`
- `src/features/catalog/SearchPage.tsx:39-49,316-318`
- `src/features/catalog/useCatalogList.ts:25-30`
- `src/i18n/locales/zh-CN.json:173`
- `src/features/catalog/__tests__/filters.test.ts:46-54`
- `CatalogQuery.java:139-156,249-251`

**触发条件及实测**

执行 `toQueryParams(EMPTY_FILTERS, 'DINE_IN')`，结果为：

```json
{"mode":"DINE_IN","sort":"distance"}
```

未传递 `near`。界面同时声明距离参考点为 UNSW 正门。

Java 明确规定 `sort=distance` 且未提供 `near` 时抛出 `400 VALIDATION_ERROR`。

**影响**

真实 API 下默认门店搜索无法使用，搜索页面同时发起的门店计数请求也会失败。MSW 直接按预设距离排序，使现有测试无法发现这一问题。

**修复建议**

为距离排序传入经过产品确认的参考坐标，或在没有参考点时使用 `sort=default` 并修改排序说明。按照规范，用户坐标不应写入页面 URL。补充 Java 参数约束测试。

## P1-02　refresh 仅实现局部单飞，跨 tab 轮换会使其他页面的 Token 失效

**位置**

- `src/api/http.ts:33-36,51-65,119-128`
- `src/app/Providers.tsx:53-56`
- `src/api/catalog.ts:12-21`
- `src/api/__tests__/http.test.ts:13-44`
- `SessionManager.java:72-80,128-145,180-181`
- `JwtAuthenticationFilter.java:44-64`

**触发条件**

两个 tab 初始化，或同一 tab 内多个使用旧 Token 的请求错开返回 401。

Web Locks 确实能互斥执行 `refreshOnce()`，但每个拿到锁的 tab 都会再次 refresh。Java 每次轮换立即使旧 session 失效，前一个 tab 因此继续持有失效 Token。

另一个问题是晚到的 401 没有比较请求使用的 Token 和当前 Token。

**实测结果**

同时发出两个 `/me` GET，均使用旧 Token，让第二个 401 延后约 60ms 返回。记录到 **2 次 refresh**。

当前 `SESSION_REVOKED` 被 interceptor 排除在刷新逻辑之外，但普通请求也没有统一清除已失效的 Session。公开目录请求同样自动附加 Bearer，Java 会校验这个失效 Token。

**影响**

用户可能遇到多 tab 相互挤掉登录状态、公开目录请求意外收到 401、界面仍显示已登录却不能继续操作。

**修复建议**

- 请求记录认证版本。旧请求的 401 到达时，若 Token 已变化，同身份普通请求直接使用最新 Token 重试一次。
- Web Locks 配合跨 tab 的认证状态协调，避免等待者再次轮换刚更新的 Cookie。
- 公开接口显式跳过 Bearer。
- 对真正的 `SESSION_REVOKED` 执行一致的身份清理。
- 增加双 tab 和延迟 401 测试。`REFRESH_RETRY` 测试应使用真实的 HTTP 401，当前测试使用 409。

## P1-03　退出后聊天组件仍保留私人内容，迟到的 refresh 可以恢复登录

**位置**

- `src/features/auth/sessionActions.ts:11-15,35-40`
- `src/features/chat/conditions.ts:39-70`
- `src/features/chat/ChatPage.tsx:108-152,263-265,477,510-517`
- `src/api/http.ts:97-114`
- `docs/frontend-web/lld-opus.md:51`

**触发条件及实测**

分别验证了以下三条路径。

| 场景 | 实际结果 |
|---|---|
| 聊天过程中收到其他 tab 的 logout 广播 | Session 已变成 anonymous，但当前草稿、已发送文字和推荐卡仍显示 |
| 退出后检查聊天条件 | `llm-chat-conditions` 仍保留预算、忌口和严格模式 |
| refresh 在途时退出，随后返回 refresh 成功响应 | 状态由 `anonymous` 重新变成 `authenticated` |

此外，`SESSION_REVOKED` 分支先调用 `saveDraft()`，随后立即执行包含 `clearDraft()` 的 `clearPrivateState()`。实测界面提示“草稿已保留”，实际 sessionStorage 中的草稿已经为空。

**影响**

共享设备或多 tab 下，用户退出后仍可看到之前的私人信息。迟到的响应又可能重新写入认证状态。实现与 LLD 的清理承诺不一致。

**修复建议**

集中实现 Session 生命周期管理。退出时递增认证版本、中止在途操作、重置聊天组件和条件 store、清除私人 Query。所有异步认证响应写入前核对版本。区分主动退出与 Session 失效的草稿恢复策略，保证草稿只能由相同身份恢复。

## P1-04　服务端退出失败被静默吞掉，重新打开页面可能恢复登录

**位置**

- `src/features/auth/sessionActions.ts:18-25`
- `src/features/account/AccountPage.tsx:120-123`
- `src/app/Providers.tsx:53-56`
- `AuthController.java:107-114`

**触发条件**

`POST /auth/logout` 因网络离线、Origin 校验失败或服务端 503 未能完成。

实现捕获所有异常后继续执行本地清理，并直接返回首页。

**影响**

用户认为已经退出，但 HttpOnly Refresh Cookie 可能依旧有效。网络恢复后重新加载页面，SessionBootstrap 可能再次换取 Access Token。

**修复建议**

立即清理本地私人数据，同时明确提示服务端退出未确认。持久化不含凭证的待退出标记，阻止自动恢复 Session，待网络恢复后完成服务端退出。协调 logout 和 refresh 的执行顺序。

## P1-05　多轮聊天没有同步 `expectedConversationVersion`

**位置**

- `src/features/chat/ChatPage.tsx:128-138,214-225,267-268,283-286,329`
- `AdmissionLedger.java:154-206`

**触发条件**

打开已有会话，正常完成一次推荐后继续发送下一条消息。

`send()` 使用 `detail.data?.conversation.version ?? 0`。请求结束只 invalidate `['usage']` 和 `['conversations']`，未更新 `['conversation', routeId]`。

**实测结果**

使用会话初始版本 1，合成后端在每次成功 admission 后递增版本。

| 请求 | 前端提交版本 | 当时服务端版本 | 结果 |
|---|---:|---:|---|
| 第一轮 | 1 | 1 | 成功 |
| 第二轮 | 1 | 2 | 409 `VERSION_CONFLICT` |

详情尚未加载完成时，已有会话还可能错误使用版本 0。

**影响**

正常连续聊天会出现不必要的版本冲突，上一轮结果也可能在下一次 reducer 重置时消失。空结果同样会产生新的会话版本。

**修复建议**

已有会话必须等待详情加载完成才能发送。admission 后通过状态接口的 `conversationVersion` 或重新读取会话同步详情，更新完成后才允许下一轮。合并历史与当前结果时按 `requestId` 去重。

## P1-06　SSE 断流后不会按契约查询原请求状态

**位置**

- `src/api/chat.ts:92-109,119-129`
- `src/features/chat/ChatPage.tsx:158-175,232-253,280-282`
- `src/features/chat/chatMachine.ts:168-177`
- `StreamDispatcher.java:98-114`
- `docs/frontend-web/hld-opus.md:40`

**触发条件**

已收到 SSE `status` 和 `request_id`，随后连接中断，或流在没有 `done` 的情况下提前 EOF。

只有建立 `fetch()` 时的异常被转换为 `NETWORK_ERROR`。此时尚未收到 `request_id`。实际的 `reader.read()` 异常没有转换，提前 EOF 则视为正常结束。

**实测结果**

| 注入的异常 | 前端结果 | 原请求状态 GET 次数 |
|---|---|---:|
| `status` 后 reader 抛出 `TypeError` | `INTERNAL_ERROR` | 0 |
| `status` 后提前 EOF | 停留在“在查目录……”，草稿被清空 | 0 |
| `status` 后收到 `done: ADMITTED` | reducer 进入可重试错误，错误码为 `ADMITTED` | 0 |

Java 对尚在处理中的相同 key replay 可以合法返回 `status` 与 `done`，没有 `result`。当前实现虽然解析 `replay`，但 UI 丢弃了该信息。

**影响**

已准入、可能已计费的请求状态无法恢复，用户看到通用错误或永久 loading，再次点击可能产生新的收费请求。

**修复建议**

统一处理建立连接、读取流、提前 EOF 和非终态 replay。已获得 `request_id` 时先 GET 原请求，必要时只轮询状态 GET。根据终态恢复结果、取消或错误，保留未确认完成的输入，禁止自动重发收费 POST。

## P1-07　幂等键没有绑定业务输入，验证后可能复用上一轮的 key

**位置**

- `src/features/chat/ChatPage.tsx:123-125,201-207,303-307,370-373,485-489`
- `src/features/chat/ChatPhaseView.tsx:224-229,353-363`
- `AdmissionLedger.java:101-115`

**触发条件**

上一轮已成功，新一轮发送时 Turnstile 暂未就绪。进入 `verify` 后，用户完成验证并再次点击发送。

`lastKey` 仍为上一个请求的 key，按钮根据 `state.phase` 决定复用，没有比较消息、会话、版本和条件。

**实测结果**

连续发送 `first` 与 `second`，第二轮要求交互验证。完成验证并点击发送后，两次请求的 `Idempotency-Key` 完全相同。

Java 对同 key 不同业务输入会返回 `409 IDEMPOTENCY_CONFLICT`。

同时，Enter 发送路径没有使用相同的复用规则。admission 前失败后按 Enter 重试会生成新 key。

**影响**

合法新消息发生幂等冲突，真正需要幂等保护的重试反而可能失去原 key。

**修复建议**

将 key 绑定至不可变的请求快照，包括用户、会话、版本、消息和已确认条件。相同业务输入在 admission 前失败时复用 key 并获取新 Turnstile token。业务输入变化或明确开始新一轮时生成新 key。所有发送入口共享同一逻辑。

## P1-08　切换聊天路由时，旧 SSE 响应会污染新会话并清空新草稿

**位置**

- `src/features/chat/ChatPage.tsx:142-152,210-238,310-313,399-412,510-517`

**触发条件**

聊天请求尚未完成时，通过历史会话链接、浏览器导航或其他 SPA 路由切换到另一聊天页面。

`ChatPage` 在参数变化时重置 reducer，但只在组件卸载或调用 `newChat()` 时中止请求。旧 callback 没有核对当前会话。

**实测复现**

1. 在已有会话发起推荐，让响应延迟约 100ms。
2. 切到 `/chat`。
3. 输入新的草稿。
4. 旧请求完成后，旧推荐结果 `R2` 出现在新聊天页，输入框被清空。

即使不切换路由，用户在等待期间编辑的下一条消息也会被无条件执行的 `setText('')` 清除。

**影响**

消息和推荐结果归属错误，未发送内容丢失。

**修复建议**

为每次操作绑定用户、会话和 operation ID，切换时中止旧流，所有异步 callback 更新 UI 前核对归属。只有发送成功且输入框内容仍等于原始发送文本时才清空。

## P1-09　发送限制可以从历史卡片绕过，并发限制后无法恢复

**位置**

- `src/features/chat/ChatPage.tsx:179-206,290-300,470-475`
- `src/features/chat/chatMachine.ts:124-125,253-265`
- `src/features/chat/ChatPhaseView.tsx:256-275`
- `src/features/account/AccountPage.tsx:212-216`

**触发条件及实测**

收到 `429 USER_RATE_LIMITED` 和 `Retry-After: 60` 后，主发送按钮显示“60 秒后可发送”。

此时点击历史失效卡片上的“按现在的数据重新问”，SSE POST 调用次数由 1 增加至 2。`send()` 本身没有统一检查 rate limit、quota 或 in-flight 状态。

另一路径中，`USER_CONCURRENCY_LIMITED` 建流前返回 429，没有本轮 `requestId`。实测 reducer 即使执行 `unblock`，`sendButtonFor()` 仍返回 `waiting`。入口指向 `/account`，那里仅展示 active 数量。

**影响**

用户仍可通过其他按钮发起被禁止的请求。已有请求结束后，当前聊天页面也可能一直不可用。在途请求还可能覆盖原有 `abortRef`。

**修复建议**

将发送资格判断放入统一的发送函数，所有按钮和键盘路径共享。并发限制后通过安全的 GET 主动核对状态，恢复发送资格时仍要求用户重新点击。取消请求应根据服务端返回状态更新 UI，避免直接宣布取消成功。

## P1-10　真实 API 构建默认生成 mock Turnstile token

**位置**

- `apps/web/rsbuild.config.ts:15-19`
- `src/lib/env.ts:7-10`
- `src/features/auth/useTurnstile.tsx:15-18,33-38`
- `src/features/auth/turnstileCore.ts:6-9`
- `.github/workflows/ci.yml:359-360`
- `AuthSettings.java:86-98`
- `ChallengeClient.java:46-77`

**触发条件**

没有显式设置 `PUBLIC_TURNSTILE_MODE` 时执行默认 `pnpm build`。

默认组合为：

```text
PUBLIC_API_MOCK=false
PUBLIC_TURNSTILE_MODE=mock
PUBLIC_TURNSTILE_SITE_KEY=""
```

Java 非 local 环境要求 live Turnstile。前端仍会生成 `mock:<action>:<uuid>`。

**影响**

标注为真实 API 的默认产物部署后，需要验证的发码、注册、登录和 AI 操作可能全部失败。该问题不会绕过 Java 校验，直接影响业务可用性。

**修复建议**

明确区分 local、mock 和 production 配置。production 构建要求 live 模式及非空 site key，缺失时明确失败。CI 增加生产配置校验，并保留独立的 mock 构建测试。

## P1-11　门店菜单与菜品详情忽略 cursor，超过 20 条的数据不可访问

**位置**

- `src/features/catalog/RestaurantPage.tsx:105-115,163`
- `src/features/catalog/MenuItemPage.tsx:93,132-136,200-202`
- `src/mocks/handlers.ts:209-215,235-242`
- `CatalogQuery.java:131-132`
- `CatalogService.java:219-264`
- `contracts/openapi/business-api.json:2173-2189`

**触发条件**

门店菜单超过默认每页 20 个 offer，或者同一菜品存在多页规格或渠道报价。

两处页面都使用单次 `useQuery` 读取 `items`，忽略 `cursor`。对应 MSW handler 固定返回全部数据和 `cursor: null`。

**实测结果**

给菜品详情返回两条报价和非空 `cursor`，页面只发出一次 GET，且没有加载更多入口。

**影响**

用户无法访问后续菜单和规格，分类数量、最低价格及可点状态可能不完整。详情页也无法处理下一页出现的 `409 DATA_CHANGED`。

**修复建议**

菜单和菜品详情复用 cursor 分页机制。翻页保留原条件，遇到 revision 变化时清空旧页并从第一页重新加载。补充 21 条以上、多页规格和跨 revision 测试。

## P1-12　肉类忌口无法落实为结构化条件，确认条件后重复要求确认

**位置**

- `src/features/chat/chatMachine.ts:278-285`
- `src/features/chat/ConditionDialog.tsx:41,121-139`
- `src/features/chat/ChatPage.tsx:194-199,542-545`
- `src/api/chat.ts:25-30`
- `src/features/catalog/FilterPanel.tsx:81-87`
- `CatalogController.java:39-44`
- `CatalogQuery.java:189-192`

**触发条件**

用户输入“不要猪肉”等明确的 hard dietary constraint。

本地检测能够识别肉类忌口，但条件对话框和搜索面板只读取 `taxonomy.allergens`，没有使用 `taxonomy.proteins`。请求转换也没有 `excludeProteins`。

**实测复现**

1. 输入“不要猪肉”，触发条件变更确认。
2. 点击“去确认条件”，对话框没有猪肉排除项。
3. 修改预算为 16 并确认。
4. 再次点击发送，重新进入“条件变更待确认”。
5. 推荐 POST 次数仍为 0。

用户只能修改原文，或选择忽略提示并接受旧条件。后者不能保证排除猪肉。

**影响**

界面可以识别用户的忌口意图，却无法将其落实到后端约束中。普通模式和严格模式在蛋白类排除项上均不完整。

**修复建议**

加入 `excludeProteins`，覆盖搜索、聊天条件、chip、请求序列化、未知警告和严格模式。记录已确认的消息与条件快照，确认后允许用户再次主动发送，消息或条件变化时再重新判断。

---

# 五、P2 中优先级问题

## P2-01　普通模式下未知过敏原警告被截断

**位置**

- `src/features/catalog/Cards.tsx:26-54`
- `docs/03-specs/frontend/frontend-ui-ux-spec-opus.md:190-193,351`

**触发条件**

同一规格返回超过四条 warning，或已核实 chip 与未知 chip 合计超过四条。

`AllergenChips` 先添加普通状态，再追加未知项，最后统一执行 `chips.slice(0, 4)`。

**实测结果**

传入 milk、tree_nut、crustacea、mollusc、soy 五条 `ALLERGEN_UNKNOWN`，只渲染四条，soy 警告消失。

**影响**

用户可能认为未显示的排除项已得到确认。普通模式下“未知不代表不含”的要求没有完整落实。

**修复建议**

所有用户选择的未知项必须可见。可以折叠非关键标签，或提供明确展示剩余数量和内容的展开入口，不能静默截断风险信息。

## P2-02　菜品详情将网络错误和 503 错误显示为资源下架

**位置**

- `src/features/catalog/MenuItemPage.tsx:101-128`
- `src/features/catalog/RestaurantPage.tsx:101-114,136-158`
- `CatalogService.java:210-216,237-241,394-396`

**触发条件**

菜品详情第一次加载失败，`q.data` 为空。代码通过 `!first` 判断 `notFound`，实际会覆盖所有首次网络异常和非 404 响应。

**实测结果**

注入 HTTP 503 后，页面文字为“找不到这道菜，可能已下架返回搜索”，没有重试按钮。

门店详情还有类似语义问题。请求携带当前 `mode`，门店不支持该模式时，Java 会在筛选后返回 404，前端直接提示门店已下架。

**影响**

用户无法区分服务异常、当前模式无报价和资源真正不存在，违反目录状态 §6.2。

**修复建议**

优先根据 HTTP status 和业务错误码判断。只有真正的 404 显示资源不存在。对门店可先查询不带 mode 的 profile，再单独查询对应模式菜单。200 空结果使用 `emptyReason`。

## P2-03　价格条件枚举与 Java 不一致，最低价可能错误包含会员价和加料

**位置**

- `src/features/catalog/MenuItemPage.tsx:24-42,132-135`
- `src/features/catalog/RestaurantPage.tsx:65-86`
- `src/lib/facets.ts:77-83`
- `src/i18n/locales/zh-CN.json:288-296`
- `src/mocks/data.ts:250,275,348,352`
- `CatalogValidation.java:152-163`
- `CatalogData.java:75,141-167`

**触发条件**

Java 返回真实价格状态、分时价格或加料类型。

| 字段 | Java 契约 | 当前前端或 mock 假设 |
|---|---|---|
| `priceStatus` | `VALID` 等 | mock 使用 `KNOWN` |
| 会员价 | `MEMBER_ONLY` | `MEMBER` |
| 分时价格 | `BEFORE_4PM`、`AFTER_4PM` | 缺少标签 |
| 可选加料 | `dishType=ADDON_SIDE` | 判断 `priceCondition=ADDON_SIDE` |

**实测结果**

使用真实枚举渲染详情页，价格条件直接显示为 `MEMBER_ONLY` 和 `AFTER_4PM`。

`GroupPrice` 的最低价只判断金额是否存在，没有区分资格、条件和 freshness。

**影响**

会员价、优惠价、过期报价或加料可能被作为普通用餐的起价展示。真实价格条件缺少用户可理解的说明。

**修复建议**

以 Java 枚举更新 TypeScript、i18n 和 mock。分离“存在历史观测价”“当前可点”“可纳入预算”三种判断。最低价需要使用适用报价，其他价格单独标明适用条件。

## P2-04　价格来源时间与实际报价不对应，推荐结果缺少观测时间

**位置**

- `src/features/chat/ChatCards.tsx:93-95`
- `src/features/catalog/Cards.tsx:110-121`
- `src/features/catalog/RestaurantPage.tsx:48-53,76-86,170,297-300`
- `src/features/catalog/fees.ts:10-16`
- `src/mocks/handlers.ts:541-563`
- `RecommendationService.java:81-103`
- `CatalogService.java:457-463`

**触发条件**

真实推荐结果没有 `observedAt`，或门店含多个不同日期的报价。

Java 组装推荐结果时提供 `priceId`、`channel`、`catalogRevision`、`subtotal` 等字段，没有提供 `observedAt`。MSW 主动填充此字段，因此 mock 下可以显示日期。

门店示例价格使用的日期来自 `profile.observedAt`。菜单最低价与菜单整体来源行的日期，也可能来自不同报价。

另计费用中 Java 分开返回配送费、服务费和小额订单费用。前端只取配送费，却可能显示“配送费、服务费另计（当前 X）”。

**影响**

无法追溯具体价格的观测日期，或误认为未知服务费已经包含在已知费用中。AC 6 标记通过的依据不足。

**修复建议**

报价与来源、观测日期共同传递。推荐结果暂缺字段时，可按 `priceId` 和 revision 核对目录数据，无法确认则明确显示未知并记录接口缺口。不同费用分别展示已知和未知状态。

人工核实日期同样没有出现在当前 `ItemVO` 中，应一并记录为接口缺口。

## P2-05　SSE parser 在 CRLF 跨 chunk 时丢失事件类型，未校验 envelope 顺序

**位置**

- `src/api/sse.ts:33-46`
- `src/api/chat.ts:50-72`
- `src/api/__tests__/sse.test.ts:12-24`
- `StreamDispatcher.java:139-149`

**触发条件**

符合 SSE 格式的响应恰好在 `\r` 和 `\n` 之间被分块。

**实测复现**

使用以下完整事件：

```text
event: result\r\n
data: {"request_id":"r","seq":1,"data":{}}\r\n
\r\n
```

| 输入方式 | parser 输出的事件类型 |
|---|---|
| 一次输入完整事件 | `result` |
| 在第一处 `\r` 与 `\n` 之间切分 | `message` |

原因是 chunk 末尾的 `\r` 被提前消费，下一块开头的 `\n` 又被解释为空行并重置了 event。

另外，`StreamEnvelope` 定义了 `seq`，实际转换时没有使用，也没有检查同一条流的 `request_id` 是否一致。无法解析的 JSON 被直接忽略。

**影响**

合法分块可能导致 result、error 或 done 被静默丢弃。重复或异常事件也可能污染状态。

**修复建议**

保留 chunk 末尾未确定的 CR，并覆盖所有字符边界分块测试。校验 envelope 必填字段、同一请求 ID 和递增序号，异常时进入原请求状态恢复流程。

## P2-06　`DATA_CHANGED` 与历史失效处理没有清理相关缓存

**位置**

- `src/app/queryClient.ts:8-14`
- `src/features/catalog/useCatalogList.ts:32-37`
- `src/features/chat/ChatPage.tsx:133-137,329`
- `src/features/chat/ChatPhaseView.tsx:169-194`
- `StreamDispatcher.java:105-114`

**触发条件**

用户访问过门店、菜品或历史会话后，目录发布新 revision、选中规格重新核实，或来源展示权限发生变化。

搜索分页收到 `DATA_CHANGED` 时只 reset 当前搜索 Query。其他详情及历史 Query 在 30 秒内可能仍被视为 fresh，且关闭了窗口重新聚焦时的 refetch。

本轮推荐收到 `DATA_CHANGED` 时，Java SSE error 只包含错误码，前端此时通常没有 `state.result`，因此“先看门店”实际跳向 `/search`。

**影响**

历史中应被隐藏的卡片可能继续从缓存显示。目录更新后，列表和详情可能同时展示不同版本的数据。

**修复建议**

对相关目录和私人历史数据建立一致的 invalidation 策略。对需要重新验证展示权限的历史结果减少缓存复用，在重新进入时重新获取。无法识别具体门店时应使用真实可执行的操作文案，并将缺失字段记录到 API 文档。

## P2-07　MSW 未模拟关键服务端不变量，测试误判契约兼容性

**位置**

- `src/mocks/handlers.ts:27-43,51-100,152-181,400-495,525-564`
- `src/mocks/db.ts:126-147`
- `src/api/account.ts:8-12,22-24`
- `src/api/__tests__/http.test.ts:30-39`
- `AuthController.java:62-65,87-98,107-114`
- `GlobalExceptionHandler.java:79-90`
- `docs/frontend-web/spec-opus.md:10`

**触发条件**

使用现有 mock 运行普通测试和演示流程。

主要偏差如下。

| 项目 | 当前模拟行为 | Java 契约 |
|---|---|---|
| 会话 owner | 已登录即可访问共享会话集合 | 按 user ID 隔离 |
| 会话版本 | 不校验提交版本 | 错误版本返回 409 |
| 幂等键 | 不检查 key 和 payload | 相同输入 replay，不同输入冲突 |
| Turnstile | 推荐主要判断 token 是否存在 | 校验 action、有效性和消费状态 |
| 推荐状态 GET | 固定 `COMPLETED`、version 1 | 返回实际请求状态及结果 |
| 空候选 | `recordRequest()` 先增加使用次数，部分记录停在 `PENDING` | 空候选完成但不产生模型调用额度 |
| 严格空结果 | 正常筛选后可能退化为 `NO_CANDIDATES` | 区分 `STRICT_NO_VERIFIED_DATA` |
| `ApiResult<Void>` | `data: true`，前端声明 `boolean` | `data: null` |
| `USER_RATE_LIMITED` | `retryable=false` | `retryable=true` 并带 `Retry-After` |
| refresh 测试 | `409 REFRESH_RETRY` | `401 REFRESH_RETRY` |

**影响**

当前 178 项测试主要验证前端和自行编写的 mock 相互一致，无法发现真实契约下的版本、身份、幂等和额度问题。P1-01、P1-05、P1-07 都可以通过更准确的 mock 提前发现。

**修复建议**

建立独立的 contract fixture 和响应 schema 校验。MSW 正常路径应遵守 Java 基本不变量，强制错误场景保留为额外的测试控制。CI 增加针对现有 OpenAPI 快照和 Java 合成 fixture 的最小联调测试。

## P2-08　账号限流倒计时与提交控制脱节，邮箱验证错误处理不完整

**位置**

- `src/features/auth/authErrors.ts:22-31`
- `src/features/auth/AuthPages.tsx:33-39,123-131,192-208,315,344-355`
- `src/features/account/AccountPage.tsx:54-100`
- `src/i18n/locales/zh-CN.json:503-504`

**触发条件**

登录、发验证码或邮箱验证收到 `429 AUTH_RATE_LIMITED`，或验证邮箱时输入错误、过期的验证码。

`authErrorView()` 在收到错误时生成固定等待时间文案，`Banner` 又追加动态秒数，可能同时显示不同等待时间。倒计时结束后原始等待文案仍保留。多个提交按钮没有根据 `retryUntil` 禁用。

个人页 `VerifyEmail` 没有同等的 resend cooldown。验证码错误被转为普通 status 消息，未清空六格或聚焦第一格。

**影响**

用户可能过早重复提交并继续触发限流，或倒计时结束后仍看到过期提示。邮箱验证流程与 §6.3 不一致。

**修复建议**

使用统一的 `retryUntil` 驱动提示和提交资格。到期时更新文案。个人页复用注册流程的 OTP 错误处理，覆盖验证码过期、清空、焦点及重复发送。

## P2-09　默认本地开发端口不在 Java 的 Origin 允许列表内

**位置**

- `apps/web/rsbuild.config.ts:37-41`
- `docs/frontend-web/api-opus.md:39-45`
- `apps/web/README.md:12-17`
- `AuthSettings.java:36-42`
- `JwtAuthenticationFilter.java:38-42,73-82`

**触发条件**

按照本 PR 的文档启动默认本地 Java 和前端，浏览器访问 `http://localhost:5173`。Rsbuild 将请求代理到 8080，并保留原始 Origin。

Java local 默认只允许 localhost 和 127.0.0.1 的 3000、8080 端口。refresh 和 logout 有额外的实际 Origin 校验。

**影响**

即使请求通过同源代理，真实 refresh 和 logout 仍可能收到 `403 FORBIDDEN`。结合 P1-04，可能出现登录成功但刷新失效、退出实际没有完成的情况。

**修复建议**

前端开发端口与现有 Java 允许列表对齐，或在本地开发文档明确补充 `AUTH_ALLOWED_ORIGINS` 配置和验证步骤。保留 Java 的 Origin 安全校验。

## P2-10　手机端隐藏状态朗读区域和历史会话入口，部分点击目标不足 44px

**位置**

- `src/styles/app.css:175-183,527-535,865-875,1494-1497,1574-1579`
- `src/features/chat/ChatPage.tsx:394-424,428-441`
- `src/features/catalog/SearchPage.tsx:277-298,323-358`
- `src/features/catalog/FilterPanel.tsx:30-43`
- `docs/03-specs/frontend/frontend-ui-ux-spec-opus.md:312-325`

**触发条件**

使用手机宽度访问聊天页面，或依赖 screen reader、键盘操作目录筛选。

- 唯一统一的 `aria-live="polite"` 状态行位于手机端 `display:none` 的侧栏。
- 手机端可见的状态文字带 `aria-hidden="true"`。
- 历史会话与新会话按钮也只存在于被隐藏的侧栏。
- mode 的目标高度约 34px，主题选项最低高度 38px，筛选 label 最低 32px。
- Drawer 中的 `FilterPanel` 没有 `.filters` ancestor，依赖该选择器的样式无法完整生效。
- 搜索的 `role="tablist"` 没有实现对应方向键切换和 roving tabindex。

**影响**

手机用户缺少直接的历史操作入口。辅助技术无法稳定获得统一聊天状态。部分交互区域不满足项目明确的 44px 要求。

**修复建议**

将状态朗读区域移到两种布局共用的位置。手机端提供可访问的历史入口，统一扩大实际点击范围。对 tablist 实现完整键盘交互，并补充手机 Drawer 和 screen reader 相关测试。

## P2-11　生产构建仍会复制 MSW Service Worker 静态文件

**位置**

- `apps/web/public/mockServiceWorker.js:5-15`
- `apps/web/rsbuild.config.ts:29-42`
- `src/main.tsx:10-15`
- `src/app/routes.tsx:23-27`
- `apps/web/playwright.config.ts:29-34`
- `docs/frontend-web/ac-opus.md:42`

**触发条件**

使用默认 Rsbuild 配置执行生产构建。

入口和 MockPanel 使用构建期常量控制动态 import，这一设计可以支持删除 mock 分支。但 `mockServiceWorker.js` 位于 `public/`，没有配置生产构建排除规则。

已检查当前安装版本的 `@rsbuild/core/dist/f.js:2916-2925,10069-10072`。默认 `publicDir` 对浏览器构建执行静态复制。

**影响**

即使真实 JS bundle 已成功删除 MSW handler 和 mock 数据，部署目录仍会包含 MSW worker 文件。现有 AC 中“不含 MSW”的表述范围过大。

没有发现真实模式主动注册该 worker 的代码。本项依据构建实现进行静态判断，本次未生成实际 `dist`。

**修复建议**

仅在 mock 构建复制 worker，生产构建显式排除。CI 在 `pnpm build` 之后、Playwright 重新执行 `build:mock` 之前，检查真实产物中是否存在 worker、mock chunk、演示数据及场景代码。

## P2-12　AC、E2E 和 CI 的验证范围不足，部分通过结论超出测试证据

**位置**

- `apps/web/e2e/app.spec.ts:22-62,73-75,119-126,128-196`
- `src/app/queryClient.ts:8-14`
- `src/test/render.tsx:18-20`
- `src/test/setup.ts:33-42`
- `apps/web/package.json:7-8`
- `.github/workflows/ci.yml:337-364`
- `docs/frontend-web/ac-opus.md:8-19,25-31,38-43`
- `README.md:9-14`

**触发条件及影响**

现有测试覆盖了一批有价值的 UI 路径，但下列验收结论缺少相应验证。

| 验收项 | 实际缺口 |
|---|---|
| AC 6 价格来源 | 主要验证未知价格和推断价，没有验证具体报价、来源及时间一致性 |
| AC 7 忌口 | 没有覆盖未经人工核实的 `CONFIRMED_ABSENT`、不同规格相反结论及第五条未知警告 |
| AC 8 模式切换 | E2E 检查主行动和菜单标题，没有断言价格与来源同步改变 |
| AC 9 所有状态 | mock 可以直接强制部分错误，缺少正常业务路径进入状态以及恢复过程的验证 |
| AC 10 键盘流程 | 大量使用 `.focus()` 直接定位目标，不能证明用户通过 Tab 顺序可以到达 |
| AC 11 暗色 | 单独检查主题属性和颜色，axe 扫描没有显式覆盖暗色页面 |
| 跨 tab 单飞 | 测试只并发调用同一个模块的 `refreshSession()`，没有验证 Web Locks 下的多页面行为 |
| 退出清理 | 未覆盖已挂载聊天组件、跨账号切换和迟到的 refresh |
| 重试策略 | 测试 client 关闭 retry，生产 client 对部分 5xx GET 自动重试一次，与 AC 9 的人工重试表述不完全一致 |

键盘 E2E 中通过 `ramen` 搜索门店 `Menya Kaze`，依赖 MSW 的菜名匹配。Java `CatalogService.java:406-410` 对门店关键词匹配的是门店名称，联调时该测试路径缺乏代表性。

**本地测试环境实测**

仓库声明 Node `>=22`，当前 Node `v25.7.0` 直接运行 `pnpm test` 时，13 个测试文件共 178 项全部失败。主要错误为：

```text
TypeError: localStorage.clear is not a function
src/test/setup.ts:39
```

使用 `NODE_OPTIONS=--no-experimental-webstorage pnpm test` 后，178 项全部通过。说明当前默认测试环境存在 Web Storage 兼容问题，不能据此判断 178 个业务断言全部失效。

**修复建议**

- 对上述必需行为增加独立断言和异常恢复测试。
- 用真实键盘导航验证 focus order。
- 在两种主题和两个 viewport 下运行实际交互状态的 axe 检查。
- 显式绑定 jsdom Web Storage，或准确限定支持的 Node 版本并与 CI 对齐。
- 将 AC 区分为已自动验证、已人工验证、仅 mock 验证和待真实联调，更新 README 的验收表述。

---

# 六、P3 低优先级问题

## P3-01　前端密码校验与 Java Unicode 规则不一致

**位置**

- `src/features/auth/authErrors.ts:53-58`
- `Credentials.java:20-26`

**触发条件**

密码包含非 ASCII 字母、数字或补充平面字符。

Java 使用 Unicode code point 数量，以及 `Character.isLetter`、`Character.isDigit`。前端使用 UTF-16 `length` 和 ASCII 正则，并且没有显式排除 NUL。

**实测结果**

| 示例输入 | 前端 | Java 规则 |
|---|---|---|
| `甲乙丙丁戊己庚1` | 拒绝 | 允许 |
| `a1😀😀😀` | 允许 | 拒绝，只有 5 个 code point |

**影响**

合法密码被客户端拒绝，或通过前端后又收到后端 `WEAK_PASSWORD`。

**修复建议**

使用 code point 计数、Unicode property escapes、UTF-8 字节限制和 NUL 检查，增加与 Java 共用的边界 fixture。

## P3-02　头像使用完整立绘，手机隐藏侧栏仍可能加载不必要的图片

**位置**

- `src/features/persona/AgentPicker.tsx:19-30`
- `src/styles/app.css:690-709,1574-1579`
- `src/features/chat/ChatPage.tsx:384-398`

**触发条件**

打开包含五位 AI 娘头像选择器的页面。

五个 40×40px 的头像均直接使用对应的完整 `idle.webp`。聊天手机布局通过 CSS 隐藏桌面侧栏，组件和图片节点仍然挂载。

**实测结果**

- 25 张 WebP 文件合计 1,570,896 bytes。
- 其中五张 `idle.webp` 合计 269,360 bytes。
- 25 张图片与设计原型中的对应文件逐字节一致。

**影响**

头像选择功能增加移动端图片传输和解码成本，在隐藏侧栏中也可能发生不必要的加载。实际网络开销尚需浏览器测量。

**修复建议**

生成独立的小尺寸头像资源，使用适合设备 pixel ratio 的 `srcset`。对隐藏布局中的非必要选择器按需挂载，保留聊天当前角色的主立绘优先加载。

---

# 七、专项检查结果

## 7.1 Java API 与 OpenAPI 契约

| 检查项 | 结论 | 说明 |
|---|---|---|
| `ApiResult` 外壳 | 基本符合 | `code`、`biz_code`、`request_id`、`retryable`、`data` 等字段命名正确 |
| 空响应类型 | 有偏差 | `ApiResult<Void>` 被声明及模拟为 `boolean` |
| HTTP 错误解析 | 部分符合 | 区分 HTTP status 与业务错误码，但部分 UI 分支丢失错误语义 |
| `Retry-After` | 部分符合 | 支持秒数和 HTTP date，提交控制及恢复不完整 |
| SSE 事件名称 | 符合 | 覆盖 `status`、`delta`、`result`、`error`、`done` |
| SSE envelope | 部分符合 | 读取 `request_id` 和 `data`，未处理 `seq` 和一致性校验 |
| 消息长度 | 符合 | code point、UTF-8 和 Java 双层 JSON 转义额外字节计算一致 |
| 会话版本 | 不符合 | 正常完成后未同步下一轮版本 |
| `Idempotency-Key` | 不符合 | key 与业务输入绑定不完整 |
| 搜索 cursor | 基本符合 | 搜索列表使用 `useInfiniteQuery` 并处理 `DATA_CHANGED` |
| 详情 cursor | 不符合 | 菜单和菜品详情仅处理第一页 |
| Turnstile | 部分符合 | 正常 consume 路径存在，生产默认配置和验证恢复有风险 |
| 价格条件 | 不符合 | 枚举、资格、来源和时间存在偏差 |
| 过敏原 | 不符合 | 人工核实及规格边界存在 P0 问题 |

## 7.2 安全检查

### 已确认符合的部分

- `src/stores/session.ts` 的 Access Token 保存在内存，没有发现将真实 Access Token 写入 localStorage 或 sessionStorage 的路径。
- 草稿使用当前 tab 的 sessionStorage，具备 30 分钟 TTL，不包含认证 Token。
- 浏览器 API 基地址固定为同源 `/api/v1`。
- `LLM_API_PROXY_TARGET` 用于 Rsbuild 服务端代理，没有发现将其写入前端配置的代码。
- 浏览器配置限定 `PUBLIC_` 前缀，没有发现内部 Token 或服务端 Secret 被引用进客户端代码。
- 认证和菜单文本使用 React 文本渲染，没有发现当前聊天内容通过 `dangerouslySetInnerHTML` 注入 DOM 的实现。
- 地图与外卖外链使用 `rel="noreferrer noopener"`。Java `CatalogValidation.java:48-55,86-89` 对相关 URL 的 scheme、host 和路径进行约束。

### 收费 AI 请求

`src/api/chat.ts:79-129` 使用独立 `fetch` 发起推荐，没有经过 Axios 401 自动重放 interceptor。

`src/features/__tests__/chat.test.tsx:94-109` 针对收费请求返回 401 明确断言 `streamCalls === 1`。该测试在兼容环境中通过。

因此，没有发现当前 SSE POST 收到 401 后自动重发的正常代码路径。

仍需处理 P0-02、P1-06、P1-07 和 P1-09。这些问题分别涉及跨身份首次发送、收费状态不确定、幂等控制和其他发送入口绕过限制。

### Turnstile 的额外恢复风险

`src/features/auth/turnstileCore.ts:21-32` 缓存了脚本加载 Promise，加载失败后没有清空 rejected Promise。`src/features/auth/Turnstile.tsx:23-35` 只将 token 设置为 null。

脚本首次加载失败时，后续挂载可能持续复用失败状态，相关操作按钮无法恢复。建议在 P1-10 的修复中同时提供可见的加载失败提示、手动重试，以及失败后重新初始化脚本的能力。

## 7.3 18 种聊天状态

对照 UI/UX Spec §6.1，状态机和展示层具备主要状态定义，但部分状态不能正确进入、退出或完成对应操作。

| 状态 | 评审结果 | 主要依据 |
|---|---|---|
| `result` | 部分符合 | 卡片可渲染，真实观测日期缺失，多轮同步错误 |
| `thinking` | 部分符合 | 正常进入，提前 EOF 后可能永久停留 |
| `speaking` | 部分符合 | delta 可展示，跨路由及断流处理不足 |
| 条件变更待确认 | 不符合 | 确认后重复触发，部分忌口无法配置 |
| `NO_CANDIDATES` | 部分符合 | UI 存在，mock 额度和历史记录不正确 |
| `STRICT_NO_VERIFIED_DATA` | 部分符合 | 没有直接放宽按钮，正常 mock 筛选路径不准确 |
| cancelled | 部分符合 | 未确认服务端取消终态 |
| `DATA_CHANGED` | 部分符合 | 缺少具体菜品及真实门店跳转依据 |
| 历史结果失效 | 部分符合 | 能识别 `COMPLETED` 且结果为空，缓存和再问入口有风险 |
| `AUTH_REQUIRED` | 部分符合 | 有登录引导，草稿和账号隔离失效 |
| 需要人机验证 | 部分符合 | 内联组件存在，验证后 key 可能错误复用 |
| `BOT_VERIFICATION_FAILED` | 部分符合 | 有验证入口，重试快照不足 |
| `VALIDATION_ERROR` | 部分符合 | 长度检查正确，但所有 400 validation 都映射为消息过长 |
| `USER_RATE_LIMITED` | 不符合 | 主按钮倒计时可被历史入口绕过 |
| `USER_CONCURRENCY_LIMITED` | 不符合 | 无法正常查询、停止及恢复 |
| `USER_DAILY_QUOTA_EXCEEDED` | 部分符合 | 能显示重置时间，其他发送入口未统一限制 |
| AI 容量与暂时不可用 | 部分符合 | 有错误卡，重试 key 规则不统一 |
| 其他错误 | 部分符合 | 主要错误有映射，断流、Session 及验证恢复存在缺口 |

## 7.4 八种目录状态与账号错误

| 目录状态 | 评审结果 |
|---|---|
| 加载中 | 基本覆盖，门店菜单未完整使用统一骨架展示 |
| 无结果 | 搜索页基本覆盖，详情页空数据与 404 混用 |
| 严格模式无核实 | 搜索页面有对应状态，mock 正常路径仍有偏差 |
| 必选项未知 | 搜索页面可移除预算，门店菜单只有说明 |
| `DATA_CHANGED` | 搜索分页覆盖，菜单和菜品详情缺失 |
| 请求失败 | 菜品首次失败会误报资源不存在 |
| 资源不存在 | 具备页面，但 mode 不支持时可能错误判断为下架 |
| AI 概览未就绪 | 已具备 `NOT_READY` fallback |

另有一处目录状态恢复问题位于 `src/features/catalog/RestaurantPage.tsx:98,165-175,320-343`。选择分类 A 后搜索只包含分类 B 的内容，旧 `cat` 仍生效，此时分类栏可能因只剩一个分类而隐藏，导致有数据却显示空白。建议在 P2-02 修复时同步重置不再有效的分类。

账号错误映射覆盖了 §6.3 的主要错误码。注册和找回密码具备 OTP 输入、错误反馈和重新聚焦逻辑，个人页邮箱验证、限流控制及 live Turnstile 错误恢复仍需补齐。

---

# 八、前端规范 §9 验收复核

| AC | 验收内容 | 本次判断 |
|---|---|---|
| 1 | 1280px / 390px 页面布局与无横向滚动 | **待浏览器复验**，存在手机功能入口缺失 |
| 2 | 配色及文字对比度 | **静态抽查通过**，未覆盖全部实际渲染组合 |
| 3 | 悉尼线稿位置 | **静态实现基本符合** |
| 4 | AI 娘四种状态、五位角色资源 | **资源和映射基本符合**，部分业务状态恢复失败 |
| 5 | 搜索及菜品详情不出现 AI 娘，无“模型：” | **静态检查通过** |
| 6 | 价格来源、时间、未知费用 | **不通过** |
| 7 | 普通与严格忌口、未知警告 | **不通过** |
| 8 | 堂食 / 外卖切换 | **部分符合**，真实价格和不支持模式的处理不足 |
| 9 | 全部聊天、目录、账号状态 | **不通过** |
| 10 | 键盘完整流程 | **测试证据不足**，需要实际 Tab 顺序验证 |
| 11 | 暗色对比度、布局、首屏 | **静态配色通过，浏览器行为待复验** |
| 12 | 主题和角色偏好持久化 | **代码及现有组件测试基本符合** |
| 13 | 署名、许可、素材 README | **静态检查通过** |

### 暗色主题与 AI 娘专项结果

对 `src/styles/tokens.css` 进行相对亮度和 contrast ratio 计算，分别抽查了两种主题下 13 组常用文字配色。

| 检查项 | 测量结果 | 规范门槛 |
|---|---:|---:|
| 浅色抽查最低文字对比度 | 4.53:1 | 4.5:1 |
| 暗色抽查最低文字对比度 | 6.50:1 | 4.5:1 |
| 暗色 `border` / `surface` | 4.00:1 | 3:1 |
| 暗色 `border` / `paper` | 4.80:1 | 3:1 |

抽查结果达到门槛。上述计算仅适用于抽查的 CSS token 组合，不能取代实际页面中的透明度、组件状态、Ant Design 样式和浏览器 axe 检测。

五位 AI 娘的 25 张图片均存在，且与原型对应资源逐字节一致。角色与模型选择保持分离，推荐卡片没有读取或展示返回结果中的 `model` 字段。

没有发现界面主动渲染“模型：xxx”的代码路径。

---

# 九、CI、性能及节点文档

## 9.1 CI

`.github/workflows/ci.yml` 新增的 `web` job 覆盖了以下主要步骤。

- 固定 GitHub Actions commit SHA。
- Node 22 和 pnpm lockfile 缓存。
- `pnpm install --frozen-lockfile`。
- ESLint、Prettier、TypeScript 检查。
- Vitest coverage。
- 真实 API 配置构建。
- Chromium 安装及 mock Playwright E2E。

基础流程完整，lint、typecheck、coverage 和 build 的顺序合理。

当前最重要的 CI 缺口是 **production API 行为没有实际运行验证**。现有 Playwright server 会执行 `pnpm build:mock`，因此生产构建成功不能证明真实 API 配置、资产隔离及 Java 契约兼容。

建议按以下顺序补充 CI。

1. 对 OpenAPI 的请求、响应字段及已知枚举进行 contract test。
2. 使用本地合成数据运行最小 Java 联调，覆盖搜索、认证、双轮聊天和空候选。
3. production build 后检查 mock worker、mock 数据、配置和 bundle size。
4. 为 MSW E2E 使用独立输出目录。
5. 增加双 tab、断流、延迟 401 和账号切换测试。

## 9.2 性能与包体积

`src/app/routes.tsx:7-36` 已使用 `React.lazy()` 拆分目录、聊天及账号页面，方向合理。

需要关注以下成本。

- `SearchPage.tsx:39-51` 每次条件变化都会同时查询门店和菜品，手机打开 Drawer 后还可能增加预览查询。应检查 Slider 连续拖动产生的请求量，并考虑 debounce 与请求取消。
- AI 娘资源总量约 1.50 MiB，头像存在可优化空间。
- `docs/frontend-web/ac-opus.md:42` 声明真实构建 957 KB、gzip 318 KB。本次没有执行构建，无法独立验证这个数字，也无法确认其中多少属于首次加载的 JS。

建议 CI 分别记录 initial bundle、异步 chunk、gzip 体积和关键图片体积，并设置可审查的回归门槛。

## 9.3 文档一致性

节点要求的 Spec、AC、TDD、HLD、LLD、ADR、API doc、CHANGELOG 和 README 均已提供，新增节点文档及 ADR 的 `-opus` 命名符合仓库规则。五条 commit subject 也均带 `-opus` 后缀。

ADR 0015 和 0016 对 React、Rsbuild、Ant Design 和 CSR SPA 的技术决策已有记录。`tech-stack-requirements.md` §4 顶部也明确说明旧版技术栈段落属于原计划，因此本次没有把未使用 Next.js、SSR、shadcn/ui 或 Tailwind CSS 列为问题。

以下文档需要随修复同步更新。

| 文件 | 需要修正的内容 |
|---|---|
| `docs/frontend-web/spec-opus.md:10` | “mock 严格按 Java 现有契约”尚未成立 |
| `docs/frontend-web/hld-opus.md:40` | 断线时查询原请求的实现未正确生效 |
| `docs/frontend-web/lld-opus.md:51` | 退出时清聊天条件的描述与代码不符 |
| `docs/frontend-web/api-opus.md:27-45` | 补充推荐观测日期、规格审核日期、`DATA_CHANGED` 上下文和本地 Origin 配置缺口 |
| `docs/frontend-web/ac-opus.md:8-19,25-31,42` | AC 通过范围应按照实际验证能力重新标注 |
| `docs/frontend-web/tdd-opus.md:55` | 生产 mock 隔离需区分 JS chunk 与静态 worker |
| `README.md:9-14` | “可以直接联调”和规范全部一致的表述需要以修复后的契约验证结果为依据 |

---

# 十、实际运行的命令和结果

全部操作均在指定的独立评审工作树内执行。没有修改受版本控制的文件，没有安装依赖，没有访问网络，没有提交或推送。

## 10.1 仓库和变更范围检查

| 命令 | 结果 |
|---|---|
| `cat CONTRIBUTING.md docs/00-workflow/agent-workflow.md` | 已读取仓库贡献及 Agent workflow 规则 |
| `git rev-parse origin/main HEAD origin/feat/react-frontend-opus` | 基线 `c2b393c`，HEAD 与远端分支均为 `f506698` |
| `git merge-base origin/main HEAD` | `c2b393c138199d01c9f55954b26733db07c59892` |
| `git status --short --branch` | `## HEAD (no branch)`，工作树干净 |
| `git log --format='%h %s' origin/main..HEAD` | 共 5 条 commit，subject 均带 `-opus` |
| `git diff origin/main...HEAD --stat` | 143 files changed，16750 insertions，3 deletions |
| `git diff origin/main...HEAD --name-only` | 已核对变更文件范围 |
| `git diff origin/main...HEAD --numstat -- services/business-api contracts/openapi` | 无输出，后端及 OpenAPI 快照无变更 |
| `git diff --check origin/main...HEAD -- .github/workflows/ci.yml apps/web/src docs/frontend-web README.md CHANGELOG.md` | 通过，无 whitespace error |
| `git diff origin/main...HEAD -- <评审路径>` | 分批检查源码、CI、节点文档、README、CHANGELOG 和技术栈变更 |

另外使用 `git ls-files`、`rg`、`cat`、`nl -ba`、`sed`、`head`、`tail`、`grep`、`cut`、`ls` 对上述源码、规范、Java 实现、mapper、测试及已安装 Rsbuild 实现进行只读定位与核对。

## 10.2 前端检查与测试

以下命令在 `apps/web/` 下执行。

| 命令 | 结果 |
|---|---|
| `node --version` | `v25.7.0` |
| `pnpm --version` | `10.28.0` |
| `pnpm typecheck` | **通过**，exit code 0 |
| `pnpm lint` | **通过**，exit code 0 |
| `pnpm test` | **失败**，exit code 1，13 个文件、178 项失败，耗时 36.27s，主要为 Node Web Storage 与测试环境冲突 |
| `NODE_OPTIONS=--no-experimental-webstorage pnpm test` | **通过**，exit code 0，13 个文件、178 项全部通过，耗时 3.60s |

测试过程中另观察到 Ant Design 的 `Modal maskClosable` deprecated warning，对应 `src/features/chat/ConditionDialog.tsx:48`。建议后续迁移到 `mask.closable`。

## 10.3 额外只读复现

实际使用以下 Node 命令形式执行内联脚本，未在仓库创建测试文件。

```sh
node -e '<OpenAPI 快照只读解析>'
node --input-type=module -e '<TypeScript 逻辑与静态资源检查>'
node --no-experimental-webstorage --input-type=module <<'NODE'
    // 进程内加载本地 TypeScript、React、jsdom 和 Testing Library
    // 使用合成 HTTP/SSE 响应验证实际路由、组件及状态转换
NODE
```

内联脚本执行结果汇总如下。

| 复现项目 | 实际结果 |
|---|---|
| 未核实的 `CONFIRMED_ABSENT` | 被错误归为 verified |
| 同一道菜相反的规格过敏原 | 仅显示第一规格的不含结论 |
| 五条未知 warning | 仅渲染四条 |
| 默认门店查询参数 | 生成 `sort=distance`，缺少 `near` |
| 账号 A 切换账号 B | B 可读 A 的草稿、标题和历史消息 |
| 401 refresh 切换身份 | A 的消息使用 B 身份发起推荐 |
| 并发请求错开返回 401 | refresh 共调用两次 |
| BroadcastChannel logout | 已挂载聊天内容和条件仍保留 |
| logout 后迟到的 refresh | 重新进入 authenticated |
| `SESSION_REVOKED` 草稿 | 提示已保留，实际存储为空 |
| 同一会话连续发送 | 第二轮继续提交旧版本 |
| SSE reader 中断 | 原请求状态 GET 为 0 次 |
| SSE 提前 EOF | 停留在 thinking，原请求状态 GET 为 0 次 |
| SSE `done: ADMITTED` | 被映射为可重试错误 |
| CRLF 跨 chunk | `result` 被解析为 `message` |
| 新一轮完成验证后发送 | 两条不同消息复用相同幂等键 |
| 在途请求切换路由 | 旧结果出现在新页面，新草稿被清空 |
| 限流后点击历史重新询问 | SSE POST 次数由 1 增至 2 |
| 并发限制解除 | reducer 仍返回 waiting |
| 修改忌口并确认 | 再次发送重复触发确认 |
| 菜品详情返回 503 | 被显示为资源下架 |
| 菜品详情返回非空 cursor | 只请求第一页，没有后续入口 |
| `MEMBER_ONLY`、`AFTER_4PM` | 页面直接展示原始枚举 |
| Unicode 密码边界 | 前端与 Java 规则不一致 |
| 主题对比度 | 抽查组合达到规定门槛 |
| AI 娘资源 | 25 张图片与原型内容一致 |

## 10.4 未执行项目与验证边界

受本次只读、离线评审范围约束，未执行以下操作。

- `pnpm build`、`pnpm build:mock`。
- `pnpm test:coverage`、`pnpm e2e`、Playwright Chromium。
- 实际 Java、MySQL、Redis、Turnstile 或外部 AI 服务联调。
- GitHub Actions 远端 CI。
- 真实设备布局、首屏绘制、浏览器网络开销及完整 screen reader 验证。

因此，生产包具体大小、完整的 Tree Shaking 结果、移动端实际截图和 Java 运行结果均未作未经验证的通过声明。

最终再次执行 `git status --short --branch`，工作树保持干净。

---

# 十一、合并建议

建议优先完成以下修复，再进行第二次独立评审。

1. **彻底解决账号隔离。** 覆盖身份切换、广播退出、延迟 refresh、私人 Query、草稿和在途请求。
2. **修正过敏原事实模型。** 将人工核实状态与具体规格绑定，保留全部未知警告。
3. **打通真实 Java 核心流程。** 验证门店搜索、Origin 校验、登录续期、连续两轮推荐、cursor 和 `DATA_CHANGED`。
4. **统一收费请求生命周期。** 正确管理会话版本、幂等键、Turnstile、断流查询及所有发送入口。
5. **补充契约测试与生产产物检查。** 对修复后的行为建立回归测试，更新 AC 和节点文档中的通过声明。

本次 PR 的前端框架和基础设施可以继续沿用。当前阻断项集中在身份边界、饮食事实准确性和真实服务端契约，均能通过明确的测试场景验证修复效果。

**最终结论：REQUEST_CHANGES**