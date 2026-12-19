# Large-Lunch-Model：后端开发与中国大陆大厂级 Spring Boot + Redis 工程架构提案（Neon）

- **文档版本**：v0.1（提案，待与 Opus 提案对照拍板）
- **日期**：2026-12-12（Australia/Sydney）
- **作者**：Neon（基于 `main` `03622be`、实库 `data/annotated/large_lunch_annotated.sqlite` 核验，并与同轮 Opus 提案 `docs/backend-development-proposal-opus.md` 形成对照）
- **上位规范**：[技术栈与架构要求](../../../tech-stack-requirements.md)、[Sprint 1 MVP 与 User Stories](../../01-requirements/sprint-1-mvp-and-user-stories.md)、[数据要求](../../01-requirements/data-requirements.md)、[数据挖掘与忌口过敏原增强规范（V4）](../../03-specs/data/data-mining-enrichment-spec.md)、[VPS 与 Cloudflare 部署要求](../../05-delivery/deployment-requirements.md)、[本地开发要求](../../05-delivery/local-development.md)
- **核心定位**：严格守住「单台 Linux VPS + Docker Compose + Cloudflare + 单体部署成本可控」的现实边界，**不盲目堆砌 Nacos / Dubbo / RocketMQ / Seata 等微服务重型中间件**；而是将中国大陆一线互联网大厂（阿里、美团、字节）在 **Spring Boot + MyBatis-Plus + Redis + MySQL** 上沉淀下来的成熟工程标准——**阿里《Java 开发手册》规约、COLA 轻分层与 Manager 层、对象模型严格隔离、Redis 缓存三防与 Lua 原子脚本、短事务边界与线程池隔离、统一响应体与分段错误码、全链路 MDC 日志脱敏、静态质量门禁与多实例并发验收**——完整落地为可单包部署、可平滑演进的生产级后端工程。

---

## 1. 对 V4 实库现状与 Opus 复核意见的回应（M0 共识）

基于本地 `data/annotated/large_lunch_annotated.sqlite` 的再次实测核验（99 家门店且 100% 坐标齐全：Kingsford 57 家 / Kensington 42 家；8,160 道菜品；9,953 条价格；9,095 条规格级 `dish_filter_facets`；43,962 条证据；50 条冲突；`hours_parse_status` 为 `PARSED 72 / MISSING 27`；`price_condition` 为 `STANDARD 9,759 / GUEST 107 / MEMBER_ONLY 84 / PROMO 3`；`ZERO_REQUIRES_OPTIONS 20`），对 Opus 提案第 1 部分提出的 V4 数据问题全部核实并表态如下：

| 级别 | 实库复核结论 | Neon 处理立场 |
| --- | --- | --- |
| **P0-A** 鱼类/海鲜过敏原漏标 | **完全属实**：实测名称含 sashimi/salmon/tuna/fish 但 `allergen_fish` 非 PRESENT/LIKELY 共 **35** 个规格；`protein_seafood = PRESENT` 但鱼/甲壳/软体三列全 `UNKNOWN` 共 **29** 个规格 | **全盘采纳，列为 M0 最高优先级**：补齐词典 + Reducer 海鲜兜底 + 写入 `test_live_db_invariants.py` 永久防回归 |
| **P0-B** 300 菜金标集不独立 | **完全属实**：抽样文件含模型预测列且缺少 `annotator / blind / guideline_version` 元数据，不能作为独立验收 Precision/Recall | **全盘采纳**：重构采样脚本输出纯盲标文件，补齐元数据与人工过敏原复核，规范文档如实降级口径 |
| **P0-C** `has_human_verified` 粒度过粗 | **完全属实**：规格级布尔标记不能作为单一过敏原 `STRICT` 放行依据 | **全盘采纳**：V5 新增按 `(dish_id, variant_key, attr_key)` 维度的 `facet_verification` 表，`STRICT` 只认单属性核实记录 |
| **P0-D** Flyway V4 与 SQLite 语义漂移 | **完全属实**：MySQL `prices.price_condition` 默认 `STANDARD` 存在隐式放行风险，`v_strict_budget_candidates` 仅在 SQLite | **全盘采纳**：V5 改默认值为 `UNKNOWN` + `CHECK` 约束；后端禁止依赖 SQLite view，全部走 MyBatis XML 显式过滤 + CI `mysql-migrations` 真库验证 |
| **P1** 价格条件与标签口径 | **完全属实**：`Before 4pm` 午市价、Sundeck `GUEST` 价、`(VG)` 植物肉/芝士被 Guard 误杀、多选项菜名 `（素/鸡/牛/鸭）` 均需口径修正 | **全部纳入 M0**：`TIME_WINDOW` + `GUEST → STANDARD`（详情标注非会员价说明）+ Guard 前置否定排除 `meat_mock` / `vegan cheese` |
| **Neon 补充项** 27 家店营业时间缺失 | 实测 `hours_parse_status = MISSING` 共 **27 / 99** 家店（27.3%） | 展开 `restaurant_opening_window` 时保留 `HOURS_UNKNOWN` 显式状态；按 `openAt` 筛选时默认将营业中排前、`HOURS_UNKNOWN` 排后并带提示标签，仅当用户显式 `openOnly=true` 时排除，避免误杀近三成门店 |

**结论**：双方对 M0 数据修复达成高度共识。后端开发在 M0 清零上述 P0/P1 后同步推进 M1 Bootstrap 与 M2 目录 API。

---

## 2. 总体架构定位：中国大陆大厂级模块化单体（Modular Monolith）

### 2.1 全链路运行拓扑

```mermaid
flowchart TD
    USER["Browser / Mobile Web"] --> CF["Cloudflare Edge (WAF / Rate Limit / Turnstile / CDN)"]
    CF -->|"Outbound Tunnel"| CF_D["cloudflared (VPS Docker 内网)"]
    CF_D --> NGINX["Nginx 内网反代 (屏蔽 /internal & /actuator & swagger)"]
    NGINX -->|"/* 页面"| WEB["Next.js :3000"]
    NGINX -->|"/api/v1/*"| INTF

    subgraph API["Spring Boot Business API :8080 (Modular Monolith)"]
        INTF["Interfaces 层 (Controller / Security Filter / GlobalExceptionHandler)"]
        APP["Application 层 (AppService / Command-Query / MapStruct / 编程式短事务)"]
        MGR["Manager 层 (缓存聚合 / Lua 限流 / 外部 RPC 封装 / 分布式锁)"]
        DOM["Domain 层 (预算计算 / 忌口规则 / 状态机 / 领域接口)"]
        INFRA["Infrastructure 层 (MyBatis-Plus + XML / Redis / Caffeine / HTTP Clients)"]
        INTF --> APP --> MGR --> INFRA
        APP --> DOM
        INFRA -.->|"实现接口"| DOM
    end

    INFRA --> L1["Caffeine 本地 L1 缓存 (有界短 TTL)"]
    INFRA --> REDIS[("Redis 7.x (验证码 / 撤销黑名单 / Lua 限流 / 版本化 L2 缓存)")]
    INFRA --> MYSQL[("MySQL 8.4 (业务事实 & AI Admission 唯一权威)")]
    MGR --> TURNSTILE["Cloudflare Turnstile Siteverify"]
    MGR --> MAIL["Resend API / SMTP (本地 Mailpit)"]
    MGR --> R2[("Cloudflare R2 (raw / assets / backups)")]
    MGR -->|"已过滤候选 + 最小字段"| AI["FastAPI AI Service :8000"]
    AI -->|"只读 tools / claim / usage"| INTF
```

### 2.2 架构克制原则：大厂真正该落地的 vs 明确不做的

大厂架构的核心不是堆组件，而是**在当前资源规模下用最干净的边界拿到最高的可靠性、可维护性与安全性**：

| 维度 | Sprint 1 立刻落地（大厂核心规范） | Sprint 1 明确不做（以及未来触发阈值） |
| --- | --- | --- |
| 服务形态 | **单部署单元 Maven 多模块**（编译期强制依赖方向，打 1 个 Fat JAR，零跨进程 RPC 损耗） | 不上 Nacos / Dubbo / Spring Cloud Gateway / OpenFeign（待流量需独立扩缩容或团队 > 5 人拆分团队域时再按 module 边界无痛抽服务） |
| 数据存储 | **MySQL 8.4**（`utf8mb4`、`SPATIAL INDEX`、`FULLTEXT ngram`）+ **Flyway** 严格版本化 | 不上 Elasticsearch / ShardingSphere / TiDB（99 店、万级菜品，MySQL 索引 + Redis 缓存查询 P99 < 30ms） |
| 缓存体系 | **Caffeine（L1 本地有界短缓存）+ Redis 7.x（L2 共享缓存 + Lua 原子脚本）** | 不上 Redis Cluster / Sentinel（单 VPS 阶段单节点 + RDB/AOF + 故障回退 MySQL 兜底；高可用阶段再升托管哨兵/集群） |
| 异步与调度 | **隔离有界线程池** + **ShedLock（基于 MySQL 表）** 轻量分布式定时补偿 | 不上 RocketMQ / Kafka / XXL-Job / Seata（待启用大规模定时异步爬虫与多节点 OCR Worker 时按上位规范 §6.2 接入 Redis Stream 或 RabbitMQ） |
| 事务一致性 | **编程式短事务（`TransactionTemplate`）+ 唯一约束 + 乐观锁 `@Version` + 固定锁序** | 不引入分布式事务框架（单业务库内天然 ACID；外部 HTTP / LLM / 发信一律事务外执行 + 幂等补偿状态机） |

### 2.3 读模型与 Catalog Release 发布方案（修正 Opus `RENAME` 权限冲突）

- **主策略共识**：完全同意 Opus 的核心判断——Sprint 1 采用「**V3+V4 投影表作为只读目录模型 + Catalog Release 整批审核发布**」，V1 逐条 `OfferVersion` 审核流推迟至 Sprint 2，接口层预留 `offerVersionId` 字段兼容位。
- **关键修正（安全最小权限边界）**：
  - Opus 提案让 Java `POST /api/v1/admin/catalog-releases/{id}/publish` 直接执行跨库 `RENAME TABLE lunch_live.x TO lunch_prev.x, lunch_stage.x TO lunch_live.x`。
  - **潜在冲突**：[deployment-requirements.md](../../05-delivery/deployment-requirements.md) 第 5.1 节明确规定**业务账号 `llm_app` 严禁拥有 `DROP / ALTER / GRANT` 等 DDL 权限**，而 MySQL 执行 `RENAME TABLE` 要求源表 `ALTER + DROP`、目标表 `CREATE + INSERT` 权限；此外并发高时 `RENAME TABLE` 获取 Metadata Lock（MDL）可能被长查询短暂阻塞。
  - **Neon 推荐改进（二选一，推荐方案 B1）**：
    - **方案 B1（双槽位蓝绿库 + 独立发布数据源，推荐）**：仍保留 `lunch_slot_a` / `lunch_slot_b`（或 `lunch_stage` / `lunch_live`），但**日常 `llm_app` 账号仅拥有只读/业务 DML 权限，绝不给 DDL**；发布切换时由 `catalog_state.active_slot`（`SLOT_A` / `SLOT_B`）在单行短事务内原子切换并递增 `catalog_revision`，Java 侧通过极简只读数据源路由（基于 `AbstractRoutingDataSource` 或固定白名单 schema 前缀切换）瞬时切流，**零 `RENAME`、零 MDL 阻塞、零 DDL 权限泄露**，回滚就是把 `active_slot` 切回上一个槽位并递增 `catalog_revision`！
    - **方案 B2（保留 `RENAME TABLE`，但做账号隔离）**：若团队仍偏好 `RENAME TABLE`，必须为 Admin 发布动作配置独立的低频数据源 `llm_publisher`（仅限目录库 `ALTER/DROP/CREATE/INSERT`，不接触 `users`/`auth_session`/`quota_bucket`），且在执行前设 `SET SESSION lock_wait_timeout = 5` 防锁死。

---

## 3. 工程结构与阿里《Java 开发手册》核心规约落地

### 3.1 Maven 多模块布局（编译期锁死分层边界）

与 [tech-stack-requirements.md](../../../tech-stack-requirements.md) §5.1 对齐，采用 **Java 21 LTS + Spring Boot 3.4/3.5 + Spring Security 6 + MyBatis-Plus + 原生 MyBatis XML + Flyway**。相比单模块全靠人工约定或事后单测约束，推荐采用 **Maven 单聚合多模块（6 模块打成 1 个可执行 JAR）**，在编译期用依赖方向直接封死越层调用：

```text
services/business-api/
├── pom.xml                                  # 父 POM：统一版本 BOM、Checkstyle/Spotless、Compiler(-parameters)、Jacoco
├── mvnw / mvnw.cmd / .mvn/                  # 提交 Maven Wrapper，保障本地与 CI 一致
├── llm-common/                              # 零业务依赖基础件
│   └── com/largelunch/common/
│       ├── api/                             # ApiResult<T>、PageResult<T>、CursorPageResult<T>
│       ├── error/                           # ErrorCode 枚举（上位 code + 阿里分段 bizCode）、BizException、SysException
│       ├── money/                           # Money(BigDecimal + AUD)、CentsConverter（严禁 double）
│       ├── trace/                           # TraceConstants（X-Request-Id / MDC key）、MdcTaskDecorator
│       ├── security/                        # DesensitizeUtils（邮箱/Token/密码脱敏）
│       └── constant/                        # RedisKeyTemplate、TimeConstants(UTC & Australia/Sydney)
├── llm-domain/                              # 纯领域层（不依赖 Spring Web / MyBatis / Redis）
│   └── com/largelunch/domain/
│       ├── catalog/                         # 门店/菜品/规格领域模型、三态/四态枚举、忌口过滤策略、新鲜度实时计算器
│       ├── auth/                            # User、AuthSession、TokenFamily、RBAC Role/Permission 枚举
│       ├── conversation/                    # Conversation、ChatMessage、Owner 隔离策略
│       ├── recommendation/                  # 预算小计计算器、候选最终复核引擎、AiRequest 6 态状态机
│       ├── release/                         # CatalogRelease、SourcePolicy 门禁模型
│       └── gateway/                         # 领域抽象接口（Repository / CacheGateway / TurnstileGateway / MailGateway / AiGateway）
├── llm-infrastructure/                      # 基础设施实现层（依赖 domain + common）
│   └── com/largelunch/infra/
│       ├── persistence/
│       │   ├── config/                      # MyBatisPlusConfig（分页上限 50、乐观锁、MetaObjectHandler）、Hikari 配置
│       │   ├── entity/                      # *DO 数据库映射对象（严禁透出到 application 以上层）
│       │   ├── mapper/                      # MyBatis-Plus BaseMapper + 复杂查询 XML 接口
│       │   └── repository/                  # Domain Repository 接口实现
│       ├── redis/
│       │   ├── config/                      # Lettuce + StringRedisTemplate + 独立 JSON ObjectMapper + Caffeine L1
│       │   ├── script/                      # 预编译 DefaultRedisScript 加载器（加载 classpath:lua/*.lua）
│       │   └── manager/                     # AuthRedisManager、CatalogCacheManager、RateLimitRedisManager
│       ├── client/                          # RestClient/WebClient 封装：TurnstileClient、MailClient、FastApiAiClient、R2Client
│       ├── schedule/                        # ShedLock 定时补偿任务（僵尸 AI 请求巡检、过期会话/正文清理）
│       └── resources/
│           ├── db/migration/                # Flyway V1–V7（与现有 V1–V4 衔接）
│           ├── mapper/**/*.xml              # 复杂 SQL（空间检索、全文检索、规格级 facets 过滤、配额原子 CAS）
│           └── lua/*.lua                    # 4 套生产级原子 Lua 脚本
├── llm-application/                         # 应用编排层（依赖 domain + common + infrastructure）
│   └── com/largelunch/app/
│       ├── catalog/                         # CatalogQueryService、CatalogReadManager、CatalogAssembler(MapStruct)
│       ├── release/                         # CatalogReleaseAppService、FacetVerificationAppService
│       ├── auth/                            # AuthAppService、EmailCodeAppService、SessionManager
│       ├── conversation/                    # ConversationAppService
│       └── recommendation/                  # RecommendationOrchestrator（短事务预留 → 事务外 SSE → 短事务复核结算）
├── llm-interfaces/                          # 接入层（依赖 application + common，禁止依赖 infrastructure/DO）
│   └── com/largelunch/interfaces/
│       ├── rest/                            # Public Controller（/api/v1/**）、Admin Controller（/api/v1/admin/**）
│       ├── internal/                        # 内部服务接口（/internal/v1/**，独立 Token 过滤器保护）
│       ├── request/                         # *Query / *Cmd（Jakarta Bean Validation @NotBlank/@DecimalMax 分组校验）
│       ├── response/                        # *VO（只暴露前端契约字段，金额一律十进制字符串）
│       ├── security/                        # SecurityConfig、JwtAuthenticationFilter、OriginCsrfFilter、InternalTokenFilter
│       └── advice/                          # GlobalExceptionHandler、ResponseTraceAdvice、AuditLogAspect
└── llm-bootstrap/                           # 启动与测试装配模块（依赖全部模块，生成唯一可执行 JAR）
    ├── src/main/java/.../LargeLunchApplication.java
    ├── src/main/resources/                  # application.yml + local / ci / staging / prod 分环境配置 + logback-spring.xml
    ├── src/test/java/                       # Testcontainers(MySQL 8.4 + Redis 7) 集成测试、ArchUnit 架构守卫、2x2 并发测试
    └── Dockerfile                           # 多阶段构建（Temurin 21 JRE Alpine、非 root、容器化 JVM 参数）
```

> **依赖单向锁死（Maven 强制检查）**：`interfaces → application → domain ← infrastructure`，`interfaces` 无法 import 任何 `*DO` 或 `*Mapper`；`domain` 零框架污染，可纯内存毫秒级单测核心预算/忌口/状态机规则。
> *(注：若拍板阶段团队倾向极简起步，也可先在单模块内按上述 6 个顶层 package 划分，并用 ArchUnit 强校验等价依赖规则，两者可无缝互转。)*

### 3.2 阿里《Java 开发手册》6 条硬性编码规范

1. **对象分层与零反射转换**：
   - `DO`（数据库实体，带 `@TableName`）绝不出 `infrastructure` 层；
   - 入参一律用 `*Cmd` / `*Query` 承接并配 `@Valid`；出参一律用 `*VO`；
   - 对象转换统一使用 **MapStruct**（编译期生成纯 getter/setter 字节码，类型安全、字段拼错直接编译失败，禁止热路径使用 `BeanUtils.copyProperties`）。
2. **引入 Manager 层解决 Service 膨胀与循环依赖**：
   - 跨表/跨源聚合读（`Caffeine + Redis + MySQL`）、Redis Lua 原子操作、外部第三方调用（Turnstile / Resend / FastAPI / R2）全部下沉至 `*Manager`；
   - Service 之间禁止互相调用形成循环依赖，复用能力统一下沉 Manager 或 Domain Service。
3. **MyBatis-Plus 与原生 MyBatis XML 职责红线**：
   - **允许用 MyBatis-Plus**：单表 CRUD、审计表写入、简单按主键/索引查询、自动填充 `created_at`/`updated_at`（UTC）、乐观锁 `@Version`（`revision`）；分页插件强制 `maxLimit = 50`、`overflow = false`；严禁在实体上启用隐式逻辑删除覆盖需要状态机的表。
   - **必须手写 MyBatis XML**：目录多表联合检索、`dish_filter_facets` 规格级忌口过滤、`ST_Distance_Sphere` 距离排序、`FULLTEXT ngram` 检索、AI admission 原子条件更新与 `FOR UPDATE` 行锁 SQL。
   - **SQL 红线**：严禁 `SELECT *`；严禁 `${}` 拼接用户输入（排序字段由 Java 白名单枚举映射到固定 SQL 片段）；禁止深分页 `OFFSET`（目录列表统一 keyset 游标分页）。
4. **连接池选型：HikariCP（优于 Druid）**：
   - 国内传统项目常见 Druid，但在 Spring Boot 3 云原生部署下，Druid 的监控 Servlet 页面与历史安全漏洞反而增加攻击面；
   - 推荐 Spring Boot 原生 **HikariCP + Micrometer**（通过内网 Actuator 暴露连接池活跃数、等待耗时、超时告警），配置 `maximum-pool-size`（单机 2C4G 初值 `16–20`）、`connection-timeout=3000ms`、`leak-detection-threshold=10000ms`（开发/staging 开启连接泄漏自动打印堆栈）。
5. **金额与时间零漂移规约**：
   - 金额：MySQL `DECIMAL(12,2)` + `base_price_cents INT`，Java 内部 `BigDecimal` / `int cents`（构造一律用 `BigDecimal.valueOf(cents, 2)` 或字符串构造，禁止 `new BigDecimal(double)`），JSON 输出十进制字符串（`"18.90"`）。
   - 时间：JVM 启动强制 `-Duser.timezone=UTC`，MySQL JDBC 显式 `connectionTimeZone=UTC&forceConnectionTimeZoneToSession=true`，Java 全程 `java.time.Instant`（禁止 `java.util.Date`），仅在计算悉尼营业时段时显式转换 `ZoneId.of("Australia/Sydney")`。
6. **枚举强契约**：
   - 过敏原/饮食认证的三态与四态枚举、价格条件、请求状态机全部使用强类型 Java `enum`，对外序列化为稳定大写字符串，严禁在业务代码中使用魔法字符串或魔法数字。

---

## 4. Spring Boot + Redis 生产级架构实战规范

Redis 在中国大陆 Spring Boot 架构中处于核心位置，同时本项目的上位规范对 Redis 的**安全边界**提出了极高要求（Redis 宕机绝不能降级成无撤销校验的离线 JWT，也不能成为 AI 配额的唯一权威）。本提案给出一套完整可落地的 Redis 工程规范。

### 4.1 客户端、连接与序列化规约

- **客户端选型**：`Spring Data Redis`（底层 **Lettuce**，基于 Netty 异步复用连接，内存占用远低于 Jedis，且支持按需配置 `commons-pool2` 连接池），核心操作使用 `StringRedisTemplate` + 预编译 `DefaultRedisScript`（Lua），**不引入重型 Redisson 全家桶**，保持依赖轻量可控。
- **超时与快速失败**：`command-timeout = 1000ms`、`connect-timeout = 1500ms`，配合 Lettuce 自动重连；任何 Redis 异常都必须被 Manager 层捕获并按业务分级策略降级（见 §4.4），绝不拖死 Tomcat 工作线程。
- **序列化红线**：
  - Key / HashKey 一律 `StringRedisSerializer`；
  - Value 一律显式 JSON 字符串（使用 Redis 专用的私有 `ObjectMapper`——关闭 `activateDefaultTyping` 防止 `@class` 反序列化漏洞，明确传入目标 `Class` / `TypeReference` 反序列化）；**严禁使用 `JdkSerializationRedisSerializer`**。

### 4.2 全项目 Redis Key 命名规范与 TTL 治理表

严格遵循上位规范 §8 的统一命名格式：`llm:{env}:{module}:{biz}:{id}`（全小写、冒号分段、严禁空格与中文、**所有 Key 必须带 TTL**，严禁永不过期 Key）：

| Key 模板 | 数据结构 | 职责 | TTL 策略 | 单 Key 体积上限 | 失效 / 故障策略 |
| --- | --- | --- | --- | --- | --- |
| `llm:{env}:auth:code:{purpose}:{email_sha256}` | Hash (`hash`, `fails`, `ts`) | 6 位邮箱验证码加盐哈希与错次计数 | `600s`（10 分钟） | < 256B | 校验成功或连错 5 次经 Lua 原子删除；Redis 不可用返回 `503` |
| `llm:{env}:auth:code:cd:{purpose}:{email_sha256}` | String (`"1"`) | 验证码发送 60s 冷却锁 | `60s` | < 32B | 自动过期 |
| `llm:{env}:auth:code:day:{yyyyMMdd}:{email_sha256}` | String (计数器) | 单邮箱 UTC 日发码上限（初值 10 次） | 次日 UTC 00:05 过期 | < 32B | 自动过期 |
| `llm:{env}:auth:login:fail:{email_sha256}` | ZSET | 15 分钟登录失败滑动窗口（满 5 次强制 Turnstile） | `900s` | < 1KB | 登录成功后清除 |
| `llm:{env}:auth:revoked:sid:{sid}` | String (`"1"`) | 已退出/已撤销会话的黑名单加速 | Access Token 剩余 TTL + `60s` | < 32B | **Redis 故障自动回查 MySQL `auth_session`** |
| `llm:{env}:auth:user:min_iat:{user_id}` | String (epochSec) | 改密/重置密码/踢下线全端秒级失效水位线 | Access Token 最大 TTL + `60s` | < 32B | **Redis 故障自动回查 MySQL `users`/`auth_session`** |
| `llm:{env}:auth:user:status:{user_id}` | String (`ACTIVE`/`DISABLED`) | 账号启用状态短缓存 | `300s` + 抖动 | < 32B | 管理员禁用时同步覆写；故障回查 MySQL |
| `llm:{env}:catalog:rev` | String (bigint) | 当前权威 `catalog_revision` 短缓存 | `5s` | < 32B | 发布时同步更新；超 5s 自动回查 MySQL |
| `llm:{env}:catalog:v{rev}:taxonomy` | String (JSON) | 区域/菜系/过敏原字典 | `3600s` + `0–15%` 抖动 | < 32KB | 版本号自然失效；故障直查 MySQL |
| `llm:{env}:catalog:v{rev}:rest:{rest_id}` | String (JSON) | 门店详情与画像（含 `excludedFees`） | `1800s` + `0–15%` 抖动 | < 16KB | 版本号自然失效；命中后实时算 `freshness` |
| `llm:{env}:catalog:v{rev}:menu:{rest_id}:{mode}` | String (JSON) | 门店单渠道完整菜单与规格 facets | `900s` + `0–15%` 抖动 | < 100KB（超大店分片） | 版本号自然失效；故障直查 MySQL |
| `llm:{env}:catalog:v{rev}:search:{norm_sha256}` | String (JSON) | 规范化参数后的高频目录筛选首屏 | `180s` + `0–15%` 抖动 | < 64KB | 仅缓存常用排序与前 2 页，防组合爆炸 |
| `llm:{env}:ai:rl:min:{user_id}` | ZSET | AI 每分钟提交尝试前置限流预筛（5 次/60s） | `65s` | < 1KB | 仅预筛；**权威限制与日额度仍在 MySQL** |
| `llm:{env}:lock:cache:{target}` | String (`request_id`) | 热点缓存回源重建互斥锁 | `3s`（`PX 3000`） | < 64B | Lua 比对 token 原子释放 |

> **严禁事项**：
> 1. 严禁把私人聊天正文、用户邮箱明文或 LLM 推荐结果写入 Redis；
> 2. 严禁在代码中调用 `KEYS *`、`FLUSHDB`、`FLUSHALL`；
> 3. 严禁单 Key 超过 `100KB`（防单线程网络阻塞）；超过阈值必须按页或按渠道拆分。

### 4.3 缓存穿透、击穿、雪崩三防 + Caffeine/Redis 二级缓存

| 经典风险 | 大厂落地防线 |
| --- | --- |
| **缓存穿透**（恶意查大量不存在的 `restaurant_id` / `dish_id`） | 1. 接口层正则校验 ID 格式，非法格式直接 `400`；<br>2. 利用当前 99 店规模极小的特点，**在 Caffeine 本地缓存全量有效 `restaurant_id` Set（随 `catalog_revision` 刷新，内存 < 10KB）**，不在集合内的 ID 零耗时直返 `404`；<br>3. 菜品详情不存在时在 Redis 写入短效空值哨兵 `"__NULL__"`（TTL `45s`）。 |
| **缓存击穿**（热门门店/首页字典过期瞬间被并发打穿 MySQL） | 1. 高频极热只读数据（`taxonomy`、有效门店 ID 集、Top 热门门店详情）启用 **Caffeine 本地 L1 缓存**（`maximumSize = 500`，`expireAfterWrite = 20s`）+ Redis L2 缓存；<br>2. L2 未命中回源 MySQL 时，通过 `SET key token NX PX 3000` 抢占短互斥锁，仅 1 个线程回源重建缓存，其他线程短退避重试（最多 2 次，每次 40ms），锁超时则直接放行读库保证可用性。 |
| **缓存雪崩**（大批量 Key 同时过期或 Redis 宕机） | 1. 封装统一 `CacheTtlPolicy`，所有目录 Key 自动叠加 `ThreadLocalRandom` `0%–15%` 随机抖动；<br>2. **Redis 熔断降级**：目录查询遇到 Redis 连接/超时异常时自动捕获、记录 metric 并透明降级直查 MySQL（目录浏览绝不因 Redis 抖动崩溃）。 |

### 4.4 缓存一致性与故障降级硬边界

1. **目录缓存一致性（零双写脏数据）**：
   - 采用 **`catalog_revision` 版本化 Key**（上位规范 §3.3）。无论新发布 release、撤回菜单还是变更 `source_policy`，都在 MySQL 事务内递增 `catalog_state.catalog_revision`。
   - 读请求先拿当前 `catalog_revision`，再拼 `llm:{env}:catalog:v{rev}:...`。**彻底规避“先删缓存再更新 DB / 先更新 DB 再删缓存”的并发覆盖脏读**，旧版本 Key 靠 TTL 自动淘汰。
   - 缓存只存相对静态的快照数据，`freshness_state` 与 `openAt` 是否营业均在 Java 命中缓存后按当前时间动态计算。
2. **认证撤销一致性（安全优先，Fail Closed）**：
   - 退出登录、重置密码、管理员禁用账号：**先写 MySQL 事务成功提交 → 再同步写 Redis 撤销键**（写 Redis 失败记录高优先级告警但不回滚 MySQL）。
   - `JwtAuthenticationFilter` 验签通过后查 Redis 撤销键；**一旦 Redis 超时或抛异常，立即回查 MySQL `auth_session` 与 `users` 表确认状态；若 MySQL 也不可用，直接 fail closed 返回 `503`**，绝不降级成仅靠 JWT 签名放行！
3. **AI 配额一致性（单一事实源）**：
   - Redis 仅做前置快筛（挡掉恶意连点保护 MySQL），**真正决定放行、并发槽位与日额度的唯一权威是 MySQL 事务表**；Redis 挂掉时跳过 Redis 预筛直接走 MySQL admission，额度依然严格生效。

### 4.5 4 套核心 Redis Lua 原子脚本（存放 `resources/lua/`）

所有“先查后改”的并发敏感操作均通过预编译 `DefaultRedisScript` 执行单次 RTT 原子 Lua：

1. **`email_code_issue.lua`**（发码原子防刷）：
   - `KEYS`: `[cd_key, daily_key, code_key]`；`ARGV`: `[code_hash, now_epoch, cd_ttl=60, code_ttl=600, daily_limit=10, daily_ttl]`
   - 原子判断冷却键存在 → 返回 `-1 (COOLDOWN)`；判断日计数 >= 上限 → 返回 `-2 (DAILY_LIMIT)`；否则原子写入冷却键、递增日计数并设过期、写入验证码 Hash（重置 `fails=0`）并返回 `1`。
2. **`email_code_verify.lua`**（验码一次性消费 + 错次熔断）：
   - `KEYS`: `[code_key]`；`ARGV`: `[expected_hash, max_fails=5]`
   - 键不存在 → 返回 `-1 (EXPIRED)`；哈希匹配 → 立刻 `DEL code_key` 并返回 `1 (OK)`（杜绝并发双消费）；不匹配 → `HINCRBY fails 1`，若达到 `max_fails` 则立刻 `DEL code_key` 返回 `-3 (LOCKED)`，否则返回 `-2 (INVALID)`。
3. **`sliding_window_rate_limit.lua`**（基于 Redis 服务端时钟的滑动窗口）：
   - 利用 `redis.call('TIME')` 替代各 Java 容器本地时间（避免多实例时钟漂移），清理窗口外成员并统计窗口内次数，支持登录防爆破与 AI 1 分钟频控预筛。
4. **`release_lock.lua`**（安全释放互斥锁）：
   - `if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) else return 0 end`，防止锁过期后误删其他线程持有的锁。

---

## 5. 数据库演进（Flyway V5–V7）与高并发事务规范

### 5.1 Flyway 迁移规划（承接现有 V1–V4）

所有 DDL 继续存放于 `services/business-api/src/main/resources/db/migration/`，由 GitHub Actions `mysql-migrations` 实时在 `mysql:8.4` 容器校验：

| 版本 | 主题 | 核心变更 |
| --- | --- | --- |
| **V5** | 目录读模型与 V4 缺陷修复 | 1. `prices.price_condition` 默认值改为 `UNKNOWN` + `CHECK (price_condition IN ('STANDARD','TIME_WINDOW','MEMBER_ONLY','PROMO','UNKNOWN'))`，新增 `valid_from_minute SMALLINT NULL`、`valid_to_minute SMALLINT NULL`；<br>2. `prices.delivery_fee` 与 `delivery_ubereats.delivery_fee` 显式置 `NULL` 防止误读；<br>3. 新建 `facet_verification(verification_id, dish_id, variant_key, attr_key, verified_value, verified_by, verified_at, evidence_note, release_id)`，`UNIQUE(dish_id, variant_key, attr_key)`，作为 `STRICT` 模式唯一依据；<br>4. 新建 `restaurant_opening_window(restaurant_id, day_of_week, open_minute, close_minute)`（跨午夜拆分，配合 `restaurant_profile.hours_parse_status` 显式保留 27 家 `MISSING` 门店语义）；<br>5. `restaurants` 增补 `location POINT SRID 4326 NOT NULL` + `SPATIAL INDEX`；`dishes` 增补 `FULLTEXT(name_original, name_zh, name_en) WITH PARSER ngram`；<br>6. 新建 `catalog_release`、`catalog_release_check`、`source_policy(source_channel, display_allowed, llm_processing_allowed, ...)`、`shedlock`（定时任务分布式锁表）；`catalog_state` 增加 `active_slot VARCHAR(16) NOT NULL DEFAULT 'SLOT_A'`。 |
| **V6** | 自建认证、会话与审计 | 新建 `users`（`UNIQUE(email)`、`password_hash`、`email_verified`、`status`、`min_token_iat`、`revision` 乐观锁）、`user_role`（`UNIQUE(user_id, role_code)`）、`auth_session`（`session_id`、`user_id`、`token_family_id`、`refresh_token_hash`、`replaced_by_session_id`、`revoked_at`、`expires_at`、`KEY(token_family_id)`）、`security_audit`（仅追加审计流水，不存明文密码/Token/验证码）。 |
| **V7** | 会话、AI Admission 权威账本与推荐 | 新建 `conversation`（`owner_user_id`、`version` 乐观锁、`active_request_id`、`expires_at`）、`chat_message`（`UNIQUE(conversation_id, seq_no)`）、`ai_request`（`UNIQUE(user_id, operation, idempotency_key)`、`payload_hash`、`state`、`lease_owner`、`lease_fencing_token`、`lease_expires_at`、`dispatch_claimed_at`、`catalog_revision`、`candidate_snapshot_json`）、`quota_bucket`（`UNIQUE(scope_type, scope_id, utc_date)`，覆盖 `GLOBAL_DAILY` / `USER_DAILY` / `ACTIVE_SLOT` 并发控制）、`recommendation`（最终校验通过的菜品组合、重算 `menu_subtotal_cents`、provider/model/skill 版本、usage 结算状态）。 |

### 5.2 高并发短事务与防死锁规范（大厂核心铁律）

1. **严禁在数据库事务内做任何网络 IO**：Turnstile Siteverify、Resend/SMTP 发信、Cloudflare R2 请求、FastAPI LLM SSE 全部放在事务之外；否则一次 60 秒的 LLM 调用会直接霸占一个 HikariCP 连接，20 个并发就能打垮整站目录查询。
2. **优先使用编程式事务 `TransactionTemplate` 精确划定边界**：针对复杂编排（如注册、Token 轮换、AI admission 预留与结算），用 `TransactionTemplate` 把事务严格压缩到毫秒级纯 DB 读写，避免类级 `@Transactional` 引发的自调用失效与事务膨胀。
3. **AI Admission 固定锁序（零死锁）**：
   - 预留短事务内统一按固定顺序锁定：`users`（核查 `ACTIVE` & `email_verified`）→ `conversation`（校验 `owner`、`expected_version`、`active_request_id IS NULL`）→ `quota_bucket(GLOBAL)` → `quota_bucket(PROVIDER)` → `quota_bucket(USER)`；
   - 并发槽位与日额度全部通过**单条原子条件更新**（`UPDATE quota_bucket SET active_count = active_count + 1, reserved_tokens = reserved_tokens + :est WHERE ... AND active_count < :max_active AND reserved_tokens + :est <= :max_tokens`）判断 `affectedRows == 1`，在 `2 Java + 2 AI` 多实例高争用下天然防超发。
4. **物理删除 vs 状态机边界**：不盲目对所有表加 `is_deleted`；目录发布用 `workflow_state`（`DRAFT/REVIEWED/PUBLISHED/WITHDRAWN`），会话用 `revoked_at` tombstone，仅需要满足合规 30 天清理的 `chat_message` 正文由定时任务物理置空/删除并留存非内容审计记录。

---

## 6. API 契约、统一响应体、分段错误码与三大业务域落地

### 6.1 统一响应信封与分段错误码（兼容上位 REST 契约）

结合中国大陆大厂习惯与上位规范 [tech-stack-requirements.md](../../../tech-stack-requirements.md) §7 的要求，采用**“HTTP 状态码严格语义化 + 成功/错误结构统一 + 上位 `code` 与分段 `biz_code` 双轨”**方案（**严禁把所有 4xx/5xx 业务错误包装成 HTTP 200**，以免破坏浏览器/代理/CDN/TanStack Query 的标准错误处理）：

- **成功响应（HTTP `200` / `201`）**：
  ```json
  {
    "code": "OK",
    "message": "success",
    "data": { "...": "..." },
    "request_id": "req_01J...",
    "timestamp": "2026-12-12T08:30:00Z"
  }
  ```
- **错误响应（语义 HTTP `400/401/403/404/409/413/429/503`）**：完整保留上位规范要求字段，同时附带阿里风格分段 `biz_code` 便于日志监控与大盘聚合：
  ```json
  {
    "code": "USER_DAILY_QUOTA_EXCEEDED",
    "biz_code": "A0503",
    "message": "今日 AI 推荐次数已达上限，将于 UTC 次日 00:00 重置",
    "request_id": "req_01J...",
    "retryable": false,
    "retry_after_seconds": null,
    "reset_at": "2026-12-13T00:00:00Z"
  }
  ```
- **分段 `biz_code` 编码表（对齐阿里手册）**：
  - `00000`：成功（`code = OK`）；
  - `A01xx` 参数与校验（`VALIDATION_ERROR`、`REQUEST_TOO_LARGE`）；
  - `A02xx` 认证与验证码（`INVALID_VERIFICATION_CODE`、`VERIFICATION_CODE_EXPIRED`、`WEAK_PASSWORD`、`INVALID_CREDENTIALS`、`AUTH_REQUIRED`、`SESSION_REVOKED`、`EMAIL_ALREADY_REGISTERED`）；
  - `A03xx` 权限与人机验证（`FORBIDDEN`、`EMAIL_VERIFICATION_REQUIRED`、`ACCOUNT_DISABLED`、`BOT_VERIFICATION_FAILED`、`NOT_FOUND`）；
  - `A04xx` 目录与预算业务（`NO_CANDIDATES`、`SOURCE_NOT_PERMITTED`）；
  - `A05xx` 并发、幂等与配额（`IDEMPOTENCY_CONFLICT`、`CONVERSATION_BUSY`、`VERSION_CONFLICT`、`AUTH_RATE_LIMITED`、`USER_RATE_LIMITED`、`USER_CONCURRENCY_LIMITED`、`USER_DAILY_QUOTA_EXCEEDED`）；
  - `B01xx` 系统状态与版本冲突（`DATA_CHANGED`、`AI_CAPACITY_EXHAUSTED`、`INTERNAL_ERROR`）；
  - `C01xx` 外部三方依赖（`PROVIDER_TIMEOUT`、`INVALID_MODEL_OUTPUT`、`AI_TEMPORARILY_UNAVAILABLE`、`BOT_VERIFICATION_UNAVAILABLE`、`EMAIL_DELIVERY_UNAVAILABLE`）。

### 6.2 目录查询域（M2 优先交付，解锁前端并行）

- **公开只读接口**：
  - `GET /api/v1/taxonomy`：区域、13 主菜系 + 7 中餐子菜系、18 菜品类型、12 项 PEAL 过敏原、6 蛋白、4 认证、辣度与份量字典；
  - `GET /api/v1/restaurants`：支持 `area`、`mode=dine_in|delivery`、`cuisine`、`subCuisine`、`venueType`、`budgetTier`、`servesLunch`、`openAt`、`openOnly`、`q`、`near=lat,lng`、`radiusMeters`、`sort=distance|rating|price`、游标 `cursor` + `limit`（默认 20，上限 50）；
  - `GET /api/v1/restaurants/{id}` & `GET /api/v1/restaurants/{id}/menu`：返回门店画像、实时计算的 `freshness`、营业状态（含 `HOURS_UNKNOWN`）、`excludedFees`（`null` 表示未知，绝不填 `"0.00"`）与规格级菜品价格/facets；
  - `GET /api/v1/menu-items/search` & `GET /api/v1/menu-items/{dishId}`：跨店按预算（`maxPrice`）、`portion`、`spiceMax`、`excludeProteins`、`allergens` + `allergenMode=EXCLUDE_PRESENT|STRICT`、`diet` 进行规格级联合检索。
- **管理接口（RBAC `@PreAuthorize` 保护）**：
  - `GET/POST /api/v1/admin/catalog-releases/*`（列表、校验报告、发布、回滚）；
  - `GET /api/v1/admin/facet-review-queue` & `POST /api/v1/admin/facet-verifications`（冲突规格与 `STRICT` 候选人工核实）；
  - `GET/PATCH /api/v1/admin/source-policies/{channel}`（来源展示与 LLM 权限管控）。
- **硬过滤语义（与 Opus 提案一致，写入回归单测）**：
  - 预算过滤：`price_status = 'VALID' AND is_placeholder = 0 AND base_price_cents <= :maxCents AND (price_condition = 'STANDARD' OR (price_condition = 'TIME_WINDOW' AND :minute BETWEEN valid_from_minute AND valid_to_minute))`；
  - `EXCLUDE_PRESENT` 排除 `CONFIRMED_PRESENT / LIKELY_PRESENT` 且对 `UNKNOWN` 附带 `warnings: ["ALLERGEN_UNKNOWN:<key>"]`；
  - `STRICT` 仅放行在 `facet_verification` 表中存在对应 `(dish_id, variant_key, attr_key)` 且 `verified_value = 'CONFIRMED_ABSENT'`（或认证 `CONFIRMED_PRESENT`）的规格；
  - 空结果绝不静默放宽条件，统一返回 `items: []` + 结构化 `emptyReason`（`STRICT_NO_VERIFIED_DATA` / `NO_MATCH` / `REQUIRED_OPTIONS_UNKNOWN`）。

### 6.3 Spring Security 6 自建认证与会话闭环（M3）

过滤器执行链严格分层：

```mermaid
flowchart LR
    REQ["HTTP Request"] --> F1["TraceIdFilter (生成/透传 X-Request-Id → MDC)"]
    F1 --> F2["RequestBodyLimitFilter (AI POST 读流即限 32KB → 413)"]
    F2 --> F3["OriginCsrfFilter (校验 /auth/refresh & /logout Origin 白名单)"]
    F3 --> F4["JwtAuthenticationFilter (验签 → Redis 撤销检查 → 故障回查 MySQL)"]
    F4 --> F5["InternalTokenFilter (仅 /internal/v1/**，按方向隔离 Token)"]
    F5 --> F6["Method Security (@PreAuthorize RBAC + Owner 校验)"]
```

- **发码与一步注册**：`POST /api/v1/auth/email-codes`（Turnstile `auth_email_code` → `email_code_issue.lua` → 异步/短超时发信）→ `POST /api/v1/auth/register`（Turnstile `auth_register` → `email_code_verify.lua` 原子消费 → BCrypt(11) 哈希入库 `ACTIVE + email_verified=true + ROLE_USER`）。
- **双 Token 与重放防线**：Access JWT（15 分钟，HS256 + `kid` 支持平滑轮换，前端仅存内存）+ Refresh 不透明 256-bit 随机串（7 天，Cookie `HttpOnly; Secure; SameSite=Lax; Path=/api/v1/auth`，库内仅存 SHA-256）；刷新时执行轮换，若检测到已失效的旧 Refresh Token 重放，**单事务撤销同 `token_family_id` 全部会话 + 刷写 Redis 撤销键 + 写 `security_audit`**。
- **退出与改密秒级生效**：`logout` 幂等撤销当前 `sid`；`password/reset` 撤销该用户全部活跃会话并刷新 `auth:user:min_iat:{user_id}`，所有设备旧 Access Token 秒级失效。

### 6.4 会话与 AI Admission / SSE 流式编排（M4 / M5）

- 严格按照 [tech-stack-requirements.md](../../../tech-stack-requirements.md) §5.5 的 10 步执行顺序落地 `RecommendationOrchestrator`：
  1. 请求体大小限制（32KB）与认证/账号核验；
  2. 幂等校验（`user_id + operation + Idempotency-Key` + 冻结输入 `payload_hash`；同 key 同内容返已有请求状态，同 key 异内容返 `409`）；
  3. Redis 滑动窗口预筛 + Turnstile Siteverify（`action=ai_chat`，事务外）；
  4. Java 使用与目录 API 完全相同的过滤 SQL 生成确定性候选集（上限 30 规格，按 `source_policy` 逐字段脱敏过滤，`restaurant_review_features` 仅做内部排序加权绝不外发）；无候选则短事务记消息并直接返回 `NO_CANDIDATES`（不耗 AI 日额度）；
  5. **短事务原子 Admission**：按固定锁序校验 `conversation.version`、抢占 user/global/provider active slot、预留日请求与保守 token 上界、落 `ai_request(ADMITTED)` 与 `candidate_snapshot_json`、提交事务；
  6. **事务外流式调度 FastAPI**：使用独立 SSE 线程池调用 `POST /internal/v1/recommendations/stream`；Python 先调 `POST /internal/v1/ai-requests/{id}/claim` 原子领取唯一 dispatch 权，再调 provider；
  7. SSE 推送事件 `status / delta / result / error / done`（携带单调 `seq` 与 `request_id`），**每 15 秒发送真实 heartbeat 注释字节**穿透 Cloudflare 100s 空闲超时，Nginx 显式 `proxy_buffering off`；
  8. **短事务最终复核与结算**：Java 校验模型返回的所有 ID 均在候选快照中、重算 `base_price_cents` 小计、复核忌口与 `catalog_revision`（若目录版本已变更则原子返回 `DATA_CHANGED`，不自动重试计费模型），幂等结算真实 usage 并释放差额 token 与 active slot；异常断连/超时（90s）转 `RECONCILIATION_REQUIRED`，绝不提前释放未知计费槽位。
- **合规阻塞处理（与 Opus 一致）**：在 `source_policy.llm_processing_allowed` 仍为 `UNKNOWN` 期间，M4 全部基于 deterministic **mock provider** 跑通全链路与 2×2 并发测试；真实 provider 开关硬绑定 `source_policy` 校验，拍板开放前绝不外发任何原始菜名或描述。

---

## 7. 大厂级非功能治理（线程池、可观测性、安全与测试门禁）

### 7.1 线程池隔离与优雅停机

严禁使用 `Executors.newFixedThreadPool` / `newCachedThreadPool`（阿里手册明确禁止无界队列/无界线程引发 OOM）。显式声明 3 组隔离有界线程池，统一挂载 `MdcTaskDecorator` 保证异步日志不丢 `request_id`：

| 线程池 Bean 名 | 用途 | 核心/最大线程（2C4G 初值） | 队列容量 | 拒绝策略 |
| --- | --- | --- | --- | --- |
| `sseStreamExecutor` | AI SSE 长连接异步转发与心跳 | `4 / 12` | `16` | `AbortPolicy`（满载即快速返回 `503 AI_CAPACITY_EXHAUSTED`） |
| `mailAsyncExecutor` | 验证码邮件发送（低延迟短超时） | `2 / 6` | `64` | `AbortPolicy`（返回 `503 EMAIL_DELIVERY_UNAVAILABLE`） |
| `housekeepingExecutor` | ShedLock 定时补偿与内部事件审计 | `2 / 4` | `32` | `CallerRunsPolicy` |

- 开启 Spring Boot 优雅停机：`server.shutdown=graceful`、`spring.lifecycle.timeout-per-shutdown-phase=30s`，并配置线程池 `waitForTasksToCompleteOnShutdown=true`，发版重启时先拒新流量、等待在途短事务与结算收尾后再退出。

### 7.2 全链路可观测性与日志脱敏

- **链路追踪**：`TraceIdFilter` 优先读取上游 `X-Request-Id`（缺省生成 ULID/UUID），注入 SLF4J `MDC`（`request_id`、`user_id_hash`），并在 `RestClient` 拦截器中自动透传到 FastAPI 与 `Response` Header；
- **结构化 JSON 日志**：`logback-spring.xml` 在 `staging/prod` 使用 `logstash-logback-encoder` 输出单行 JSON，配合 Docker `json-file` 轮转（`max-size=20m`、`max-file=5`）；
- **强制脱敏**：自定义 Logback Message Converter + Jackson 脱敏序列化器，对 `password`、`code`、`refreshToken`、`accessToken`、`turnstileToken`、`Authorization`、`Cookie`、完整 Prompt 强制掩码；
- **指标暴露**：Micrometer 输出标准指标（HTTP QPS/P95/P99、HikariCP 活跃/等待连接、Redis 命中率与降级次数、AI admission 拒绝原因分布、SSE 在途数），Actuator 绑定独立内网管理端口 `management.server.port=8081` 且由 Nginx 彻底屏蔽公网访问。

### 7.3 定时补偿任务（ShedLock 零中间件多实例防重）

使用轻量级 **ShedLock（MySQL JDBC LockProvider）**，确保本地或未来双实例部署下定时任务全局仅执行 1 次：
1. **僵尸 AI 请求巡检**（每 30 秒）：扫描 `state IN ('PENDING','ADMITTED','RUNNING')` 且 `lease_expires_at < UTC_TIMESTAMP()` 的记录，按是否已 `dispatch_claimed_at` 决定安全关闭（未 dispatch 释放预留）或标记 `RECONCILIATION_REQUIRED`（已 dispatch 保留额度并告警）；
2. **过期会话清理**（每日 UTC 03:30）：清理超出最长保留期的 `auth_session` tombstone；
3. **私人会话 30 天保留策略清理**（每日 UTC 04:00）：按 `conversation.expires_at` 清理过期聊天正文，保留非内容配额与审计记录。

### 7.4 环境安全自检与容器化标准

- **启动期防误配守卫（`EnvironmentSafetyValidator`）**：非 `local` profile 启动时自动检查——若开启 Turnstile mock、使用默认/短于 32 字节的 JWT Secret、或启用了 SpringDoc/Knife4j UI，**直接中断启动（Fail Fast）**；
- **API 文档策略**：`local` 环境开放 SpringDoc OpenAPI 3 + Knife4j 便于联调；`staging/prod` 通过 `springdoc.api-docs.enabled=false` & `springdoc.swagger-ui.enabled=false` 彻底关闭，与 Nginx 404 形成双保险；
- **Dockerfile 规范**：多阶段构建（Maven 缓存层 → `eclipse-temurin:21-jre-alpine`），创建非 root 用户 `appuser`，JVM 参数显式固定 `-XX:+UseG1GC -XX:MaxRAMPercentage=75.0 -Duser.timezone=UTC -Djava.security.egd=file:/dev/./urandom`，标注 `linux/amd64` / `linux/arm64` 架构匹配。

### 7.5 质量门禁、测试金字塔与 GitHub Actions CI 对接

| 测试与门禁层级 | 工具与覆盖内容 | 运行位置 |
| --- | --- | --- |
| 静态规范门禁 | **Checkstyle（阿里 P3C 精简规则集）+ Spotless + ArchUnit**（禁止 Controller 访问 DO/Mapper、禁止 `Executors.*`、禁止直接 `new BigDecimal(double)`、强制 `domain` 零框架依赖） | 本地 + GitHub Actions |
| 单元测试 | JUnit 5 + Mockito：预算小计、三态/四态忌口过滤逻辑、新鲜度计算、Token Family 撤销、AI 状态机 | 本地 + GitHub Actions |
| 真实容器集成测试 | **Testcontainers（MySQL 8.4 + Redis 7）**：Flyway V1–V7、全部目录回归用例（刺身鱼过敏原、`Yellow curry` 多蛋白、Sundeck GUEST、Zhou Mum 午市窗、STRICT 空集）、Lua 4 套脚本、Redis 宕机回查 MySQL、Refresh Token 重放撤销全家族 | 本地 + GitHub Actions |
| 契约防漂移 | SpringDoc 导出 `contracts/openapi/business-api.json` 快照，CI 比对 diff，前端用 `openapi-typescript` 生成类型 | 本地 + GitHub Actions |
| 2×2 多实例并发验收 | Docker Compose 启动 **2 Java + 2 AI + 共享 MySQL/Redis + barrier mock**：50 用户并发 active ≤ 5、同用户 10 Tab ≤ 1、20 同 key 至多 1 次 dispatch、午夜 UTC 边界与断线取消 | 本地 / Staging 验收 |

- 后端工程初始化后，直接在 `.github/workflows/ci.yml` 中追加 `business-api-verify` Job（`./mvnw -B verify` + OpenAPI 快照检查），与既有 `repo-hygiene`、`enrichment-unit-tests`、`mysql-migrations` 无缝合流。

---

## 8. 与 Opus 后端提案的对比决策表 & 里程碑计划

### 8.1 Opus 提案 vs Neon 提案核心差异对照

两份提案在 **M0 数据修复、V3+V4 读模型、Flyway V5–V7 演进顺序、规格级忌口硬过滤、安全与合规边界** 上高度一致；主要工程架构差异整理如下，供拍板选择（支持逐项混选）：

| 决策项 | Opus 提案（偏向极简务实） | Neon 提案（偏向中国大陆大厂工程标准） | Neon 建议 |
| --- | --- | --- | --- |
| **1. 工程模块形态** | 单 Maven 模块 + 7 个业务包 + ArchUnit | **6 模块 Maven 聚合单体（打 1 个 Fat JAR）+ Manager 层 + MapStruct**，编译期强制锁死依赖方向 | 推荐 **Neon 方案**（多模块单包部署运维零额外成本，但边界约束与可维护性明显更高；若想更快起步也可先用单模块 + Manager 层 + MapStruct） |
| **2. 持久层技术选型** | 纯原生 MyBatis XML（不引入 MyBatis-Plus） | **MyBatis-Plus（单表 CRUD/分页上限/乐观锁/审计填充）+ 复杂检索/空间/配额手写 MyBatis XML** | 推荐 **Neon 方案**（与上位规范 `tech-stack-requirements.md` §5.1 完全一致，也是中国大陆 Spring Boot 绝对主流） |
| **3. Redis 架构深度** | 验证码、撤销缓存、基础目录缓存 | **全量 Key/TTL 抖动规范 + Caffeine L1 & Redis L2 二级缓存 + 穿透/击穿/雪崩三防 + 4 套 Lua 原子脚本 + 明确降级矩阵** | 推荐 **Neon 方案**（把 Redis 用到生产级，同时严格守住认证 fail-closed 与 AI 配额归 MySQL 的安全底线） |
| **4. Catalog Release 切换** | Java 直接执行跨库 `RENAME TABLE` | **双槽位只读库 `active_slot` 路由切换**（或独立 `llm_publisher` 账号执行 `RENAME`），保障 `llm_app` 零 DDL 权限 | 推荐 **Neon 方案 B1**（彻底消除 `llm_app` 越权 DDL 与 MDL 阻塞风险，符合 `deployment-requirements.md` §5.1） |
| **5. 统一响应体与错误码** | 裸对象返回 + 上位 error JSON | **语义 HTTP 状态码 + 统一 `ApiResult<T>` 信封 + 上位 `code` & 阿里分段 `biz_code` 双轨** | 推荐 **Neon 方案**（既兼容上位契约和 REST 语义，又具备大厂级可观测与排障规范） |
| **6. 非功能与治理套件** | 基础日志与测试 | **隔离有界线程池 + `TransactionTemplate` 短事务 + ShedLock 定时补偿 + Logback 强脱敏 + 优雅停机 + P3C Checkstyle/ArchUnit + 启动安全自检** | 推荐 **Neon 方案**（一次搭好工程骨架，后续所有业务域直接按模板开发，避免后期返工） |

### 8.2 分阶段里程碑（M0–M5）

| 里程碑 | 目标与核心产物 | 验收标准 |
| --- | --- | --- |
| **M0：V4 数据修复** | 清零 P0-A/B/C/D 与 P1 口径问题；重跑挖掘管线；产出盲标金标集与 `hours_parse_status` 规范 | 鱼类/海鲜不变量通过；盲标文件带完整来源字段；本地 `pytest` 与 `verify_db.py` 全绿 |
| **M1：大厂级工程 Bootstrap** | `services/business-api/` 聚合工程、Compose（MySQL 8.4 + Redis 7 + Mailpit）、Flyway V1–V5、`llm-common`、`ApiResult`、Checkstyle/ArchUnit、接入 GitHub Actions CI | `docker compose up` + `./mvnw verify`（含 Testcontainers）与云端 CI 全绿 |
| **M2：目录只读 API + 发布闭环** | `tools/catalog-release` 导入校验、蓝绿槽位发布/回滚、§6.2 全部目录接口、Caffeine+Redis 二级缓存、OpenAPI 快照 | 覆盖全部忌口/价格/营业时间回归用例；**前端可基于真实数据全面并行开发** |
| **M3：Spring Security 6 自建认证** | Flyway V6、4 套 Lua 脚本（验证码/防爆破）、一步注册、双 Token 轮换与重放撤销家族、退出与改密秒级失效、Redis 故障回查 MySQL | 本地 Mailpit 跑通完整注册登录闭环；Testcontainers 覆盖 Redis 宕机与重放撤销测试 |
| **M4：会话 + AI Admission + SSE（Mock）** | Flyway V7、短事务原子配额预留、ShedLock 僵尸请求巡检、FastAPI mock provider 对接、15s SSE 心跳、Java 最终校验与 `DATA_CHANGED` | **2 Java + 2 AI** 多实例并发压测全部通过（50 并发 ≤ 5、10 Tab ≤ 1、20 同 key ≤ 1 dispatch） |
| **M5：真实 Provider 与 Staging 演练** | 依来源权限拍板结果开启受控真实 provider、VPS + Cloudflare Tunnel + R2 加密备份恢复演练 | 满足 [deployment-requirements.md](../../05-delivery/deployment-requirements.md) §8 全部上线前验收项 |

### 8.3 需要你拍板决定的事项

**A. 产品与合规拍板（与 Opus 提案对齐）：**
1. **来源 LLM 权限**（当前全部 `UNKNOWN`）：建议 Sprint 1 先按 **mock provider 跑完 M4**，同时推进核实来源条款后再开 M5 真实调用（或仅开放 Java 生成的结构化枚举与价格，不传原文）。
2. **Sundeck `GUEST` 价**：是否视为公开标准价 `STANDARD`（详情注明“非会员价，需前台登记”），`MEMBER_ONLY` 继续排除？（建议同意）
3. **Zhou Mum `"Before 4pm"` 午市价**：是否新增 `TIME_WINDOW` 在午餐时段视为标准价？（建议同意）
4. **Alpha 展示范围**：公开展示权限未明确前，Sprint 1 Alpha 仅限本地与受邀测试访问？（建议同意）

**B. 工程架构拍板（Opus vs Neon 风格选择）：**
5. **工程结构**：选 **6 模块 Maven 聚合单体（Neon）** 还是 **单模块分包（Opus）**？（建议 Neon，可结合两者优点）
6. **持久层**：选 **MyBatis-Plus + 复杂 SQL 手写 XML（Neon，对齐上位规范）** 还是 **纯 MyBatis XML（Opus）**？（建议 Neon）
7. **响应体格式**：公开 API 成功响应是否采用统一信封 `ApiResult<T>`（`code / message / data / request_id / timestamp`）？还是保持裸数据返回？（建议采用 `ApiResult<T>` + 语义 HTTP 状态码）
8. **Catalog Release 切换方式**：选 **双槽位只读库 `active_slot` 路由（Neon B1，零 DDL 权限）** 还是 **独立发布账号执行 `RENAME TABLE`（B2）**？（建议 B1）
