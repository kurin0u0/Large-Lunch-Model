# 会话、推荐与结算

公开路径都以 `/api/v1` 开头。[OpenAPI](../contracts/openapi/business-api.json) 覆盖 HTTP 接口，以下补充流式契约。登录方式见[认证说明](auth-api.md)。只有 `GET /agents` 可匿名查询，其余个人接口都需发送 `Authorization: Bearer <accessToken>`。不同用户读取对方的会话或请求返回 404。

## 一轮选餐

1. `POST /conversations` 提交 `{"title":"今天午餐"}`。从响应 `data` 读取 `id` 和初始 `version=0`。
2. `POST /recommendations/stream` 使用 JSON。每次新的业务请求生成独立的 `Idempotency-Key`，例如 UUID，并获取新的 Turnstile token。本地 token 取 `mock:ai_chat:<新 UUID>`。
3. 读取 SSE，只有 `result` 可以更新推荐卡片。通过 `GET /recommendations/{request_id}` 查询最终状态和 `conversationVersion`。断线后主动查询，不自动重发付费请求。

```json
{
  "conversationId": "00000000-0000-0000-0000-000000000000",
  "expectedConversationVersion": 0,
  "message": "想吃不太辣的咖喱",
  "budget": {"amount": "18.00", "currency": "AUD", "scope": "MENU_SUBTOTAL"},
  "filters": {"mode": "DINE_IN", "q": "curry", "spiceMax": "MILD"},
  "turnstileToken": "mock:ai_chat:replace_with_new_uuid"
}
```

使用前替换 `conversationId` 和 token。正文最多 32 KiB，消息最多 2,000 个 Unicode code points。首版一次选择一份已知价规格，预算按 AUD 菜品小计计算，配送与平台费用另计。硬条件放入 [filters](catalog-api.md)，Java 不从自由文本推断过敏或忌口要求。换店可传 `excludeRestaurants`。推荐使用当前时间、单人份规则和独立 budget，不接受 `cursor`、`limit`、`portion`、`maxPrice` 或 `openAt`。设置 `task=overview` 需指定 `filters.restaurantId`，action 为 `ai_overview`，走同一套限额，模型不接收私人历史。

| 事件 | 客户端处理 |
| --- | --- |
| `status` | 记录 `request_id`。若 `data.replay=true` 且请求仍在执行，流结束后通过 GET 查询 |
| `delta` | 显示临时进度 |
| `result` | 显示 Java 复核过的规格、渠道及小计。展示 `warnings` 与 `notice`，空结果按 `emptyReason` 区分原因 |
| `error` | 读取 `data.code`。遇到 `DATA_CHANGED` 需重新读取菜单，不自动调用模型 |
| `done` | 读取 `data.state`，结束本次传输 |

每个 event 的 data 行是含 `request_id`、递增 `seq` 和 `data` 的 JSON。15 秒心跳为 SSE comment。建立流前的错误返回 HTTP JSON，例如同 key 不同输入的 409、限速的 429 和容量用尽的 503。相同 key、相同业务输入重放不再消费 Turnstile token、申请新额度或调用模型。已完成且结果可见时依次返回 `status`、`result`、`done`，在途时只返回 `status`、`done`，有错误码时返回 `error`。已失效结果返回 `DATA_CHANGED`，不能从重放恢复原卡片。

默认 `EXCLUDE_PRESENT` 会保留证据不足的规格，必须展示 `ALLERGEN_UNKNOWN:fish`、`PROTEIN_UNKNOWN:pork` 等对应警告，未知不能解读为不含。对指定属性要求人工核实时显式使用 `allergenMode=STRICT`。如果只有普通模式能命中，严格模式返回 `items=[]` 和 `STRICT_NO_VERIFIED_DATA`。预算、渠道等其他条件也不匹配则返回 `NO_CANDIDATES`。两种空结果均无模型调用。选中卡片的 `verificationRevision` 对应本规格最近一次核实。

## 查询、取消与额度

- `GET /conversations?limit=20&cursor=<上一页末条 id>` 读取自己的会话，第一页省略 cursor。详情 `GET /conversations/{id}?before=<version>` 每次最多 50 个更早的 turn，首次可省略 before。目录 revision、展示权限失效或选中规格有新核实时屏蔽旧结果。其他规格的核实不影响历史结果。会话自创建起保留 30 天。
- `POST /recommendations/{id}/cancel` 可重复调用。已完成的请求保持原终态。多实例 Java 可配置 `AI_CONTROL_URLS` 为逗号分隔的可信内部 AI origin，取消时通知各实例。
- `GET /me/ai-usage` 返回 `requests`、`limit`、`reset_at` 和 `active`。账本按 UTC 预留日结算。默认每分钟 5 次新请求尝试、每日每用户 20 次、每用户 1 个在途、全局与单 provider 均为 5 个在途、每日总预算 100,000 tokens。配置见 `AdmissionLedger`。每次预留 6,000 输入与 1,000 输出，收到 usage 后释放差额。
- 每 30 秒清理超过 90 秒 deadline 的请求。领取 dispatch 前失败可释放预留。领取后出现取消、断线或超时且 usage 未知时，保留 slot 和 token 上界。只有可信 usage 或经审计的人工核账能释放。已结算的非内容请求元数据保留 90 天。
- `ROLE_ADMIN` 使用 `GET /admin/ai-requests/unsettled` 获取最早的 100 个待核账 ID。拿到 provider 账单后向 `POST /admin/ai-requests/{id}/reconcile` 提交 `{"evidenceRef":"receipt-123","inputTokens":120,"outputTokens":25}`。此处数字仅为格式示例。引用只保存无敏感信息的凭据编号。同一操作者重复提交完全相同的回执幂等，冲突返回 409。缺少账单时不要填零。

内部 claim、usage、provider 配置及本地验证见 [FastAPI 文档](../services/ai-service/README.md)。Java 在 dispatch 前和返回时都检查当前授权及版本，未知来源默认不允许外部 inference。

## Agent 信息

`GET /agents` 使用每个 Java 实例的 Caffeine 缓存。成功值缓存 60 秒，网络错误或 5xx 最多沿用获取后 5 分钟内的上次成功结果。失败退避 5 秒。无值、provider 不符、凭证错误或格式错误时返回 503。FastAPI 在启动时校验 `OPENAI_MODEL` 与 `OPENAI_MODEL_ALLOWLIST`，只有批准的固定版本允许使用。mock 不需要外部凭证。
