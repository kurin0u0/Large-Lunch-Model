# API 说明：React 前端应用（Opus）

**本节点没有后端接口变更**，没有改 `contracts/openapi/` 快照，也没有改 `docs/03-specs/api/*-api.md`。下面记录前端实际调用的接口、读取的字段，以及联调前需要后端确认的缺口。

## 1. 调用的接口

| 接口 | 用在哪 | 认证 |
| --- | --- | --- |
| `GET /taxonomy` | 筛选项、首页收录区域 | 公开 |
| `GET /restaurants`、`GET /restaurants/{id}`、`GET /restaurants/{id}/menu` | 搜索门店、门店页 | 公开 |
| `GET /menu-items/search`、`GET /menu-items/{id}` | 搜索菜品、菜品页 | 公开 |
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

## 3. 需要后端确认或补充的缺口

| # | 缺口 | 前端现在的处理 | 建议 |
| --- | --- | --- | --- |
| 1 | 目录列表没有 `total` | 显示“已显示 N”，有 `total` 时才显示“N / 总数” | 可选：分页返回 `total` 或 `hasMore` |
| 2 | `RestaurantVO` 没有“符合条件的菜数”和示例菜 | 字段存在时显示，缺失时不显示 | 在带条件的门店搜索里返回 `matchCount` 与一个示例规格 |
| 3 | `RestaurantVO` 没有 AI 概览正文，只有 `overviewStatus` | `NOT_READY` 显示“还没准备好”；有正文字段时显示 | 增加已发布概览的正文、生成时间、来源 |
| 4 | 没有“收录范围”接口 | 首页用 `/taxonomy` 区域 + `/restaurants?limit=50` 的数量和最近观测日期估算 | 可选：`GET /catalog/coverage` |
| 5 | 流式接口 401 的含义 | 有 token 时视为 Access Token 过期：静默续期，提示用户点“重试”，不自动重发 | 确认 401 一定发生在扣额度之前 |

## 4. 联调步骤

```sh
# 1) 启动后端（见根 README「启动本地后端」）
# 2) 前端连真实后端
cd apps/web
pnpm install
LLM_API_PROXY_TARGET=http://127.0.0.1:8080 pnpm dev
```
