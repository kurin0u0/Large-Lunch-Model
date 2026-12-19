# 后端评审修复 LLD

## 认证

`SessionManager` 在用户行锁下轮换 refresh。旧 session 已被替代且同 family 仍有有效 session 时，由 MySQL 的 UTC 时间判断 15 秒窗口。并发请求返回 401 `REFRESH_RETRY`，不会重发凭证。超过窗口的重放撤销 family，并写审计。已过期凭证不能借此恢复。

`login_window.lua` 在 BCrypt 前按 IP 和邮箱登记尝试。邮箱热键只保留最近 20 条，达到阈值写 `LOGIN_EMAIL_LIMIT`，IP 达 20 次时硬限流。成功只移除本次记录。`email_code_issue.lua` 以用途和邮箱摘要分桶，Redis UTC 日集合记录申请 UUID。发信调用在事务外。失败时 `email_code_refund.lua` 匹配 UUID 后删除对应冷却与验证码，只从原日期集合移除该次申请，保留 IP 尝试。迟到的补偿不影响后发验证码。

## 发布、核实与读取

[V11](../../services/business-api/src/main/resources/db/migration/V11__verification_revision.sql) 在 `catalog_state`、`facet_verification` 各新增 `verification_revision BIGINT NOT NULL DEFAULT 0`。上线先执行迁移，再切换应用。若回退应用保留新增列，不删除核实或重写历史迁移。

- `ReleaseService.verifyBatch` 校验 1–100 个属性和复合键唯一性，锁定活动指针，检查权限与 release，递增一次核实版本。每条 upsert 同时更新证据、处理复核队列并记录审计。任一失败整批回滚。单条调用复用同一事务逻辑。
- `ReleaseRepository` 通过 CREATE、UPLOAD、VALIDATED 审计识别导入人员。真实 release 缺少创建记录或本人尝试审核、发布、回滚时返回 403 `SEPARATION_OF_DUTIES`。旧版本未记录的纯上传者仍需核对。回滚不会把其他 release 的核实覆盖到历史快照。
- 继承按菜、规格和属性分批读取，每批最多 500 项。先校验旧指纹，再纳入门店和跨属性风险，批量读取前后报价与写入复核结果。队列在只读事务内分页，通用冲突销项不修改报价的原始冲突标记。
- `CatalogMapper.xml` 先过滤 release、门店、渠道、规格和价格，再关联同版本、同菜、同规格的属性。普通模式排除已知或疑似存在项。严格模式只读核实记录。仅当严格结果为空时对照普通查询，第二次查询只用于说明原因，绝不把普通候选传给严格请求。
- `CatalogService` 的营业证据窗口默认 90 天，采用半开区间。价格窗口和定位时效独立。`CatalogCacheAdvice` 在目录成功响应上对 data 计算 weak ETag，避免每次变化的 request ID 和时间戳导致无效缓存。条件请求仍经过来源和权限检查。

## 推荐与幂等

`Candidate` 记录 warnings、报价及规格的最高核实版本。`AdmissionLedger` 使用 READ COMMITTED，claim 和 complete 先检查身份并锁定 `catalog_state` 共享行，避免与切换和核实交错。complete 按选中的 dishId、priceId 重跑过滤，排名跌出前 30 不会让合格候选失效。选中规格变化返回 `DATA_CHANGED`。历史与状态读取使用同一只读快照，SQL 比较具体规格的最新核实版本与结果中记录的版本，V11 以前的卡片按 0 处理。

`StreamDispatcher` 对已完成且可见的重放再次发送 result，在途重放无额外调用或取消。接口只读取已结算或明确为空的结果。`AiGateway` 单实例按 provider 合并并发加载，正常 TTL 60 秒、失败退避 5 秒、网络异常和 5xx 的旧值上限 5 分钟。仅保留公开字段并深拷贝，配置不符立即丢弃缓存。

## V12 准入、结算和过期处理

[V12](../../services/business-api/src/main/resources/db/migration/V12__admission_receipts_and_cleanup.sql) 仅解除已失败、未 claim、无 turn_version 记录的 key 绑定，保留请求行及其限流计数。现有唯一索引仍保护已准入请求。新请求验证原 session，在途请求验证同一 family 的有效后继。退出操作按 family 关联原 session，断线取消由条件 UPDATE 决定唯一执行者，心跳回调将取消提交到虚拟线程，避免阻塞定时任务。

全局和 provider 限制只统计在途状态，用户限制仍包含待核账记录。发生额超过估算时记录告警，V12 为人工回执保留非负约束。过期任务用独立门闩行 `FOR UPDATE SKIP LOCKED` 避免多副本同时执行，超时更新、内容清除和到期删除每类每轮上限 1,000 行。父会话仅在消息清理完毕后删除。计费记录按原保留期清理，未结账的记录除外。

## 构建与运行

Maven Enforcer 在 validate 要求 JDK 21。非 local 数据源和独立 Flyway 使用 `sslMode=REQUIRED`。该设置要求加密但不验证主机名。FastAPI 以 Pydantic 校验固定模型快照和 allowlist，mock 保持独立。详见 [部署说明](../05-delivery/backend-delivery.md)。
