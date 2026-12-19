# API 说明：前端 UI/UX 设计节点（Opus）

**本节点无 API 变更。** 没有新增或修改任何接口，`contracts/openapi/business-api.json` 与 `docs/03-specs/api/*-api.md` 保持不变。原因：本节点只交付前端设计规范与原型。

下表记录规范用到的现有接口与字段，作为前端实现时的对照，基于 `main@c2af18c`。路径均以 `/api/v1` 开头。

## 1. 用到的接口

| 接口 | 用在哪里 | 关键字段 / 参数 |
| --- | --- | --- |
| `GET /taxonomy` | 筛选项来源 | 区域、菜系、门店类型、饮食筛选选项 |
| `GET /restaurants` | 门店搜索 | `mode`、`area`、`cuisine`、`venueType`、`openOnly`、`excludeProteins`、`allergens`、`allergenMode`、`maxPrice`、`near`、`sort`、`cursor`；响应 `hoursObservedAt` |
| `GET /restaurants/{id}` | 门店详情头部、事实卡、AI 概览 | 地图与平台链接、营业状态、另计费用（未知为 `null`）、概览 `NOT_READY` |
| `GET /restaurants/{id}/menu` | 店内菜单 | `q`、同上饮食参数；`emptyReason` |
| `GET /menu-items/search` | 菜品搜索 | 每项是一个具体报价；`sort=price` |
| `GET /menu-items/{id}` | 菜品详情 | 规格与渠道报价、价格条件、观测时间 |
| `POST /auth/email-codes` | 注册、找回密码、验证邮箱发码 | `purpose`、`turnstileToken` |
| `POST /auth/register`、`/auth/login`、`/auth/password/reset`、`/auth/email/verify` | 账号页面 | — |
| `POST /auth/refresh`、`/auth/logout` | 会话恢复、退出 | `REFRESH_RETRY` 静默重试一次 |
| `GET /me`、`GET /me/ai-usage` | 我的 | `requests`、`limit`、`reset_at`、`active` |
| `GET/POST /conversations`、`GET /conversations/{id}` | 会话列表与详情 | 30 天保留；失效结果被隐藏 |
| `POST /recommendations/stream` | 问小午 | `filters.allergenMode`、`budget`、`excludeRestaurants`；SSE `status/delta/result/error/done`；`result.warnings`、`notice`、`emptyReason`、`verificationRevision` |
| `GET /recommendations/{id}`、`POST /recommendations/{id}/cancel` | 在途查询、停止 | — |
| `GET /agents` | 看板娘区域的公开元数据（可选） | 与 Mascot 解耦，不决定形象 |

## 2. 错误码与空结果原因 → 界面

| 代码 | HTTP / 位置 | 规范章节 |
| --- | --- | --- |
| `NO_MATCH`、`STRICT_NO_VERIFIED_DATA`、`REQUIRED_OPTIONS_UNKNOWN` | 目录 200 `data.emptyReason` | §6.2 |
| `NO_CANDIDATES`、`STRICT_NO_VERIFIED_DATA` | SSE `result.emptyReason` | §6.1 |
| `ALLERGEN_UNKNOWN:<key>`、`PROTEIN_UNKNOWN:<key>` | 目录项与 `result.warnings` | §5.2、§5.5 |
| `HOURS_UNKNOWN` | 门店营业状态 | §5.3 |
| `NOT_READY` | 门店 AI 概览 | §5.3 |
| `DATA_CHANGED` | 目录翻页 409；SSE `error`；推荐查询 | §5.2、§6.1、§6.2 |
| `AUTH_REQUIRED`、`SESSION_REVOKED` | 401 | §6.1 |
| `EMAIL_VERIFICATION_REQUIRED`、`ACCOUNT_DISABLED` | 403 | §6.1 |
| `BOT_VERIFICATION_FAILED` | 403 | §6.1、§6.3 |
| `BOT_VERIFICATION_UNAVAILABLE` | 503 | §6.1、§6.3 |
| `VALIDATION_ERROR`、`REQUEST_TOO_LARGE` | 400 / 413 | §6.1 |
| `USER_RATE_LIMITED`、`USER_CONCURRENCY_LIMITED`、`USER_DAILY_QUOTA_EXCEEDED` | 429 + `Retry-After` | §6.1 |
| `AI_CAPACITY_EXHAUSTED`、`AI_TEMPORARILY_UNAVAILABLE` | 503 | §6.1 |
| `PROVIDER_TIMEOUT`、`INVALID_MODEL_OUTPUT` | SSE `error` | §6.1 |
| `CONVERSATION_BUSY`、`VERSION_CONFLICT`、`IDEMPOTENCY_CONFLICT` | 409 | §6.1 |
| `AUTH_RATE_LIMITED` | 429 + `Retry-After` | §6.3 |
| `EMAIL_DELIVERY_UNAVAILABLE` | 503 | §6.3 |
| `INVALID_CREDENTIALS`、`INVALID_VERIFICATION_CODE`、`VERIFICATION_CODE_EXPIRED`、`EMAIL_ALREADY_REGISTERED`、`WEAK_PASSWORD` | 4xx | §6.3 |
| `REFRESH_RETRY` | 401 | §5.6（用户不可见） |

所有错误响应含 `retryable`；为 `false` 时界面不提供“重试”。
