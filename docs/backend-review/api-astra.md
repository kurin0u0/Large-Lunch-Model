# API 变更

本节点以 [OpenAPI 快照](../../contracts/openapi/business-api.json) 为准。原有路径保留。下表路径均以 `/api/v1` 开头。

| 路径 | 调用方需要处理的变化 |
| --- | --- |
| GET `/admin/facet-review-queue` | 新增可选 offset 和 limit，默认 0 和 100。limit 范围为 1–100，返回数组，按属性处理失效项 |
| GET `/restaurants/{id}/menu`、`/menu-items/{id}` | 缺失资源返回 404。已有菜品被条件筛空时返回 200 与空集原因。严格蛋白排除及 AI 饮食认证要求人工证据 |
| POST `/admin/facet-verifications/batch` | 新增 JSON 数组，长度 1–100，元素与原 Verification 相同。REVIEWER 或 ADMIN 可调用。全批成功返回 `data=true` |
| POST `/admin/facet-verifications` | 保持原对象输入，复用同一原子写入流程。核实不再改变普通 cursor 的版本 |
| 管理端审核、发布与回滚 | 本人参与实际导入时返回 403 `SEPARATION_OF_DUTIES`。真实数据的核实与队列读取需要有效来源授权 |
| GET `/restaurants`、`/restaurants/{id}` | 增加 `hoursObservedAt`，营业时效默认 90 天。授权有效的匿名公开目录支持 ETag 与 304 |
| POST `/recommendations/stream` | 增加 `warnings`、`verificationRevision`、`STRICT_NO_VERIFIED_DATA`。已完成重放可直接显示 result，数据失效时处理 error |
| GET `/recommendations/{id}` 和会话详情 | 选中规格已变更时隐藏对应结果。状态查询另给出 `DATA_CHANGED` |
| POST `/auth/refresh` | 401 `REFRESH_RETRY` 表示另一请求刚完成轮换，不返回新凭证。等待 Cookie 更新后最多重试一次 |
| POST `/auth/email-codes` | 保留 503 `EMAIL_DELIVERY_UNAVAILABLE`。SMTP 失败补偿后可携新 challenge 重试 |
| GET `/agents` | 公开字段保持兼容。短暂错误时可能返回最近一次成功获取且不超过 5 分钟的元数据 |

消息必须同时满足 2,000 Unicode code points 与双层 JSON 内容 4,000 UTF-8 bytes。预检失败可使用新 challenge 和原幂等键。429 按业务错误码区分等待时间。真实回执允许超过预估，单项范围为 0–2,147,483,647。Java 与 FastAPI 仅透传已约定的 claim 错误码。

## 批量核实示例

合成测试库已发布 demo 时，授权审核员可以提交以下 body。

```json
[
  {
    "releaseId": "demo",
    "dishId": "demo-curry",
    "variantKey": "CHICKEN",
    "attrKey": "protein_pork",
    "verifiedValue": "CONFIRMED_ABSENT",
    "evidenceRef": "synthetic-review-01"
  }
]
```

重复键或超长数组返回 400。目标规格不存在返回 404。版本不符返回 409。上述情况均无部分成功。

完整协议见 [认证](../03-specs/api/auth-api.md)、[目录](../03-specs/api/catalog-api.md)、[推荐与 SSE](../03-specs/api/recommendation-api.md) 和 [AI 内部接口](../../services/ai-service/README.md)。
