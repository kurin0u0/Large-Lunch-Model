# 后端最终设计与交付边界

2026-12-12 · Astra · 本轮实现基线

[Opus 草稿](backend-development-proposal-opus.md)梳理了 V4 数据问题与业务约束，[Neon 草稿](backend-development-proposal-neon.md)补充了工程分层、缓存和部署边界。两份文档作为设计历史保留。下列决定适用于本轮后端，具体验收以测试和运行记录为准。

## 工程结构

`services/business-api` 使用 Java 21、Spring Boot 3.5、Spring Security、MyBatis-Plus、MySQL 8.4、Redis 7、Flyway，按业务域在各层分包。六个 Maven module 生成一个可执行 JAR。部署保留独立 FastAPI 进程以隔离模型凭证、依赖及超时。

| Module | 职责 |
| --- | --- |
| llm-common | ApiResult、业务异常、request ID |
| llm-domain | 不依赖 Web 或持久化框架的业务值对象、预算及候选规则 |
| llm-infrastructure | Mapper、XML、数据访问和外部服务适配 |
| llm-application | 应用服务、Manager、短事务和权限范围 |
| llm-interfaces | HTTP DTO、Controller、Spring Security、异常处理和 SSE |
| llm-bootstrap | 启动配置、Flyway 资源打包、ArchUnit 与集成测试 |

Controller 不访问 Mapper。单表操作使用 MyBatis-Plus 或参数化 SQL，多表查询使用 XML。复杂事务显式限定锁与提交范围。HTTP 错误使用语义状态码，JSON 统一包含 `code`、`biz_code`、`message`、`request_id`、`retryable` 和 `data`。SSE 单独遵循事件协议。

## 数据与发布

1. 沿用现有 Flyway 目录和 V1–V4 历史。V5 以 `release_id` 隔离 V3/V4 导入投影，V6 管账号和会话，V7 管 AI 请求、会话、配额及结算。
2. 导入、审核和发布分离。事务内切换活动 release 并递增 revision，回滚也产生新 revision。相比跨 schema RENAME，这让线上账号只需 DML，也便于复查多次发布。单台 VPS 先承担版本存储开销。
3. 来源展示和外部 inference 分别授权，UNKNOWN 默认关闭。CI 只允许合成 fixture。不得把历史数据、凭证或原始评论发往云端。演示使用 mock，开启真实 provider 还需明确配置和来源授权。
4. 金额使用 AUD 整数分或 BigDecimal，对外金额为十进制字符串。预算按 MENU_SUBTOTAL，订单费用另计。按规格验证，未知必选项价格、会员专享价及不满足条件的报价不得进入预算。STRICT 只认对应属性的核实记录。空结果不自动放宽。
5. 既有 300 菜样本缺独立盲标证据，仅作一致性自检。合成测试无法替代人工复核。真实菜单公开发布及使用真实模型均为独立上线决策。

## 会话与推荐

仅认证用户读取自己的会话。Refresh Cookie 轮换并检测重放。用户、会话、角色、吊销与配额以 MySQL 为准。Redis 负责短时验证码、限流和可丢弃缓存。发信、Turnstile 和模型请求均在业务事务之外。

首版每轮选一个店、一个渠道、一份已知价规格。Java 冻结业务输入和候选，按用户与 Idempotency-Key 去重。用 MySQL 串行化短暂的配额预留，默认每用户 1 个、全局及单 provider 各 5 个进行中请求。FastAPI 领取唯一 claim 才可调用 provider。Java 校验返回的 ID、数量、价格、来源和当前 revision 后保存结果。取消或超时且用量不明时保留预留，等待回报或核账。真实模型不可静默重试。

## 交付与验收

本地 Compose 提供 MySQL、Redis、Mailpit。测试覆盖合成目录、邮箱验证、权限隔离、幂等、并发及 SSE。CI 保留 Python enrichment 与迁移检查，增加 Java、AI 和契约校验。CD 使用经测试的 commit 构建镜像，发布到 VPS 需要单独配置受保护环境、备份、迁移和 smoke check。没有真实环境证据时不能宣称线上已部署。

## 实现记录 · 2026-12-13

- 每个 module 内按业务域分包。MyBatis-Plus 承接单表核账写入，MyBatis XML 组织规格级复合条件，JdbcClient / JdbcTemplate 负责显式行锁、CAS 和批量写入。Java record 负责 DTO 映射，ArchUnit 验证层间边界。
- V5 至 V8 分别负责目录发布、身份、推荐账本和人工核账。目录使用单 schema 版本化投影。当前导入单位为整批 release，来源 policy 按 GOOGLE_MAPS 和 UBER_EATS 两个渠道管理。单独管理 V1 的品牌、门店与每条 OfferVersion 仍是后续演进方向。
- 采用 MySQL 固定截止时间与唯一 claim。过期检查使用条件更新，重复扫描不重复扣款。未知用量由可信回执或有证据的管理员核账释放。未启用外部消息队列。
- 当前选餐单位为一份已知价格的具体规格。多件组合及可选加料尚未建模。存在未知必选项的报价不得进入预算或推荐。overview 是按用户请求生成的私有结果，匿名门店详情不会自动触发模型。
- 本地运行与交付以 [README](../../../README.md)、[CI/CD 手册](../../05-delivery/backend-delivery.md)、[认证](../../03-specs/api/auth-api.md)、[目录](../../03-specs/api/catalog-api.md)、[推荐](../../03-specs/api/recommendation-api.md) 和 [HTTP 契约](../../../contracts/openapi/business-api.json) 为准。
