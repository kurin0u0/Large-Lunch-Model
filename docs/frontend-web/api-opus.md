# API 说明：React 前端应用（Opus）

**本节点没有后端接口变更**，没有改 `contracts/openapi/` 快照，也没有改 `docs/03-specs/api/*-api.md`。下面记录前端实际调用的接口、读取的字段，以及联调前需要后端确认的缺口。

## 1. 调用的接口

| 接口 | 用在哪 | 认证 |
| --- | --- | --- |
| `GET /taxonomy` | 筛选项、首页收录区域 | 公开，不带 Bearer |
| `GET /restaurants`、`GET /restaurants/{id}`、`GET /restaurants/{id}/menu` | 搜索门店、门店页 | 公开，不带 Bearer |
| `GET /menu-items/search`、`GET /menu-items/{id}` | 搜索菜品、菜品页 | 公开，不带 Bearer |
| `POST /auth/email-codes`、`/auth/register`、`/auth/login`、`/auth/password/reset`、`/auth/refresh`、`/auth/logout` | 账号 | Cookie |
| `POST /auth/email/verify`、`GET /me`、`GET /me/ai-usage` | 我的 | Bearer |
| `GET /conversations`、`POST /conversations`、`GET /conversations/{id}` | 聊天侧栏与历史 | Bearer |
| `POST /recommendations/stream`（SSE）、`GET /recommendations/{id}`、`POST /recommendations/{id}/cancel` | 推荐、断线查询、停止 | Bearer |

以上路径都在 [OpenAPI 快照](../../contracts/openapi/business-api.json) 中存在。`GET /agents` 和管理接口前端本轮不用。

## 2. 前端依赖的约定

- 响应外壳 `ApiResult {code, biz_code, message, data, request_id, retryable, timestamp}`；`Retry-After` 头用于限流与额度倒计时。
- 目录游标翻页 `{items, cursor}`，翻页时 `409 DATA_CHANGED` 表示要从第一页重载。
- SSE 每条 `data` 是 `{request_id, seq, data}`；事件 `status / delta / result / error / done`；空结果 `{items: [], emptyReason: NO_CANDIDATES | STRICT_NO_VERIFIED_DATA}`。
- 会话详情 `turns[].result` 为 `null` 时表示历史结果已失效，前端显示“已隐藏”卡片。
- 推荐结果里的 `model` 字段前端**不读取、不显示**（[ADR 0014](../adr/0014-persona-not-model-switch-opus.md)）。

评审后对照 Java 代码补充确认、前端已按此实现的约定：

- **公开接口不带 Bearer**：`JwtAuthenticationFilter` 对任何带 `Authorization` 的请求都会校验，被轮换掉的旧 token 会让公开目录接口也返回 401。
- **refresh**：每次轮换都会立刻吊销旧 sid；`REFRESH_RETRY` 是 401（不是 409）；没有 Cookie 时返回 `SESSION_REVOKED`；refresh 和 logout 校验 `Origin`，local 只允许 `localhost` / `127.0.0.1` 的 3000 和 8080 端口。
- **目录参数**：
  - 只接受规定的键；空值和 CSV 里的空项一律 400；
  - `sort=distance` 或 `radiusMeters` 必须带 `near`；`limit` 为 1–50；
  - 门店 `q` 只匹配门店名；
  - `GET /restaurants/{id}` 带了门店不支持的 `mode` 会 404，所以前端请求门店资料时不带 `mode`。
- **报价枚举**：
  - `priceStatus`：`VALID / ZERO_REQUIRES_OPTIONS / UNPRICED / OBSCURED_IN_IMAGE`；
  - `priceCondition`：`STANDARD / BEFORE_4PM / AFTER_4PM / GUEST / MEMBER_ONLY / PROMO / UNKNOWN`；
  - `evidence`：`OBSERVED / INFERRED`；
  - 新鲜度：堂食 7 天，外卖 24 小时；
  - 未实测或非 `VALID` 的报价不显示金额。
- **过敏原核实**：只有列在 `verifiedAttributes` 里的属性才算人工核实。`CONFIRMED_ABSENT` 但没核实的，按未知显示。
- **幂等**：
  - 键格式 `[A-Za-z0-9._:-]{1,128}`；
  - 同键同内容 replay，同键不同内容 409 `IDEMPOTENCY_CONFLICT`，这个判断在 Turnstile 之前；
  - 内容哈希包含 `conversationId`、`expectedConversationVersion`、`message`、`budget`、`filters`，不含 Turnstile token；
  - 准入前失败会释放键；
  - 返回 200 SSE 就说明已被准入。
- **SSE**：
  - 非重放：`status{ADMITTED|COMPLETED}` → `delta*` → `result` 或 `error{code}` → `done{state}`；
  - 重放：`status{state, replay: true}` →（有则）`result` / `error` → `done`，`done` 的状态可能还没结束；
  - 前端要求 `request_id` 前后一致、`seq` 递增。
- **空候选池**：直接 `COMPLETED`，版本加 1，不扣额度。
- **断线恢复**：`GET /recommendations/{id}` 返回 `{requestId, state, conversationVersion, errorCode, reconciliationRequired, result}`，只读不收费。
- **限流与额度**：
  - `USER_RATE_LIMITED` 是 429，`Retry-After: 60`；
  - 额度用完的 `Retry-After` 是距 UTC 零点的秒数；
  - 并发限制是 429，没有 `Retry-After`。

## 3. 需要后端确认或补充的缺口

| # | 缺口 | 前端现在的处理 | 建议 |
| --- | --- | --- | --- |
| 1 | 目录列表没有 `total` | 显示“已显示 N”，有 `total` 时才显示“N / 总数” | 可选：分页返回 `total` 或 `hasMore` |
| 2 | `RestaurantVO` 没有“符合条件的菜数”和示例菜 | 字段存在时显示，缺失时不显示 | 在带条件的门店搜索里返回 `matchCount` 与一个示例规格 |
| 3 | `RestaurantVO` 没有 AI 概览正文，只有 `overviewStatus` | `NOT_READY` 显示“还没准备好”；有正文字段时显示 | 增加已发布概览的正文、生成时间、来源 |
| 4 | 没有“收录范围”接口 | 首页用 `/taxonomy` 区域 + `/restaurants?limit=50` 的数量和最近观测日期估算 | 可选：`GET /catalog/coverage` |
| 5 | 流式接口 401 的含义 | 有 token 时视为 Access Token 过期：静默续期，提示用户点“重试”，不自动重发；续期后换了账号则什么都不发 | 确认 401 一定发生在扣额度之前 |
| 6 | 推荐结果没有 `observedAt`、`variantLabel`、`distanceMeters`（`RecommendationService` 组装的 result） | 来源行写“观测时间见菜品页”并链接到所推荐的规格；规格显示 `variantKey`；不显示距离 | 在 result 里补这三个字段（与目录 `ItemVO` 同口径） |
| 7 | `ItemVO.distanceMeters` 只在带 `near` 时才有 | 没有定位时用固定参考点（UNSW 正门）排序，门店卡片和门店页显示到这个点的直线距离并写明参考点；菜品搜索不带 `near`，显示“距离未知” | 无需改动；接入定位后前端传用户坐标 |
| 8 | 人工核实没有逐项日期，只有 `verifiedAttributes` | 菜品页写“人工核实（核实日期暂未提供）” | 可选：返回每个属性的 `verifiedAt` |
| 9 | 门店卡片的“N 道菜符合条件”和示例菜是 mock 独有字段 | 字段存在时显示；真实接口不返回时不显示 | 同缺口 2 |
| 10 | 本地开发的 `Origin` | dev server 固定在 3000 端口，落在 Java local 的允许列表里 | 无需改动；如果改端口，需要同时设 `AUTH_ALLOWED_ORIGINS` |

## 4. 联调步骤

```sh
# 1) 启动后端（见根 README「启动本地后端」），Java local 默认 TURNSTILE_MODE=mock
# 2) 前端连真实后端：http://localhost:3000，dev 默认 mock Turnstile，与 Java local 一致
cd apps/web
pnpm install
LLM_API_PROXY_TARGET=http://127.0.0.1:8080 pnpm dev
```

生产构建需要 Cloudflare Turnstile 的 site key（公开值，不是密钥），否则构建直接失败：

```sh
PUBLIC_TURNSTILE_SITE_KEY=<site key> pnpm build && pnpm check:dist
```
