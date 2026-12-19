# 后端代码审阅（Opus）

- **日期**：2026-12-14（Australia/Sydney）
- **作者**：Opus
- **审阅对象**：`main` `bcf4c44` 上的 `services/business-api`（六模块 Java 服务、Flyway V1–V9）与 `services/ai-service`（FastAPI）
- **对照基线**：[后端开发提案（Opus）](../02-design/backend/backend-development-proposal-opus.md)、[后端最终设计（Astra）](../02-design/backend/backend-final-astra.md)、[技术栈与架构要求](../../tech-stack-requirements.md)、[认证](../03-specs/api/auth-api.md)、[目录](../03-specs/api/catalog-api.md)、[推荐](../03-specs/api/recommendation-api.md)
- **方式**：通读认证、目录、发布、推荐四条链路的主代码，本机实跑 Java 集成测试。只读审阅，未改代码。
- **结论**：**COMMENT（可继续开发，建议排期修复）**。没有发现可直接越权或泄露数据的 P0 缺陷。有 2 个 P1：AI 推荐带任何忌口条件时几乎必然无候选；每次人工核实都会让全站分页和进行中的 AI 请求失效。另有 12 个 P2。

---

## 0. 验证记录

| 项目 | 方式 | 结果 |
| --- | --- | --- |
| Java 集成测试 | 本机 `./mvnw -B -ntp verify -Dspotless.check.skip=true`（Docker 内 MySQL 8.4 + Redis，Testcontainers） | **31 / 31 通过，BUILD SUCCESS**（Admission 12、Auth 6、CatalogRelease 5、CatalogSearch 5、Startup / Architecture / OpenAPI 各 1） |
| Spotless | 同上，不跳过 | **未能运行**：本机只有 JDK 25，`google-java-format` 在 JDK 25 上报 `NoSuchMethodError`。与代码无关，见 P2-12 |
| FastAPI 测试 | 未运行 | 本机没有 `uv`。只做了代码阅读 |
| Enrichment 测试 | 之前已在同一基线跑过 | 143 通过，13 项实库测试因工作树无本地库跳过 |

## 1. 与设计的差异

下表列出实现与提案或最终设计不一致的地方。"合理"表示差异有记录在案的理由，不需要改。

| 设计（出处） | 实现 | 评价 |
| --- | --- | --- |
| 单 Maven 模块 + 包边界（Opus 提案 §2.5） | 六个 Maven module + ArchUnit | 合理，Astra 最终设计已记录 |
| 跨 schema `RENAME TABLE` 原子切换（Opus 提案 §2.3） | 单 schema，`release_id` 隔离 + `catalog_state.active_release_id` 指针 | 合理，回滚也产生新 revision，线上账号只需 DML |
| 人工核实独立于 release，换版按 `(dish_id, variant_key)` 继承（Opus 提案 §2.4） | `facet_verification` 主键含 `release_id`，换版清零 | **待拍板（D1）**。与 P1-1 叠加后影响放大 |
| AI 候选复用搜索的过滤语义（Opus 提案 §2.8 第 1 条） | 推荐模式下蛋白和过敏原都要求人工核实的 `CONFIRMED_ABSENT` | **偏离**，见 P1-1 |
| 匿名目录 `Cache-Control: public, max-age=60` + `ETag = catalog_revision`（Opus 提案 §2.6.1） | 所有响应统一 `private, no-store` | 偏离，见 P2-5 |
| `dishes` 上 `FULLTEXT ... WITH PARSER ngram`（Opus 提案 §2.4） | `LOCATE` 扫描 JSON 拼接字段 | 当前约 1 万行可接受，见 P2-7 |
| `restaurants.location POINT` + `SPATIAL INDEX`（Opus 提案 §2.4） | 内存中按 haversine 计算距离 | 99 家店可接受，不需要改 |
| `restaurant_opening_window` 表（Opus 提案 §2.4） | 营业时间窗放在 venue profile JSON，内存计算，观察超过 7 天即 `HOURS_UNKNOWN` | 方式合理，过期阈值有问题，见 P2-6 |
| GUEST 价口径（Opus 提案 P1、V5 规范 §8） | Java 预算搜索放行 GUEST 并加警告，SQLite 门店预算档排除 | **待拍板（D2）** |
| TIME_WINDOW 午市价、`emptyReason`、`warnings`、`source_policy` | 已实现，另增加 `source_policy.expires_at` | 符合设计，有所加强 |

## 2. 问题与修改建议

### P1-1 推荐模式下忌口过滤只认人工核实，带忌口的 AI 请求几乎必然无候选

- **位置**：`llm-infrastructure/src/main/resources/mapper/catalog/CatalogMapper.xml:56-58`（过敏原）、`:66-69`（蛋白）；`llm-domain/.../CatalogValidation.java:133-136`
- **现象**：`filter.recommendation = true` 时：
  - 过敏原条件走 `verifiedValue = 'CONFIRMED_ABSENT'`，只认 `facet_verification`；
  - 蛋白条件要求 `= 'CONFIRMED_ABSENT'`，而 `CatalogValidation.facet` 规定自动数据的蛋白值只能是 `PRESENT / LIKELY_PRESENT / UNKNOWN`，`CONFIRMED_ABSENT` 只允许人工写入。
- **影响**：目前 `facet_verification` 为 0 行，并且每次重新发布 release 都清零（D1）。所以用户在 AI 聊天里只要带上"不吃猪肉"或"花生过敏"，就一定得到 `NO_CANDIDATES`。AI 推荐实际上只对"没有任何忌口"的用户可用，而忌口正是产品要解决的问题。空结果原因写的是 `NO_CANDIDATES`，用户也看不出是"缺人工核实"。
- **建议**（需要产品确认取舍）：
  1. 推荐默认使用与搜索相同的 `EXCLUDE_PRESENT` 语义：排除 `PRESENT / LIKELY_PRESENT`，`UNKNOWN` 保留并在结果里带 `ALLERGEN_UNKNOWN` 警告与"请向门店核实"文案（现有 `notice` 已有这句）；
  2. 只有用户选了"严重过敏"（`allergenMode=STRICT`）时，才只认人工核实；
  3. 空结果区分 `STRICT_NO_VERIFIED_DATA` 与 `NO_CANDIDATES`，与搜索接口一致；
  4. 补集成测试：带 `excludeProteins=pork` 的推荐请求能返回不含猪肉的候选。

### P1-2 每次人工核实都会递增全站 `catalog_revision`

- **位置**：`llm-application/.../ReleaseService.java:177-201`（`verify` 中 `repo.bumpRevision()`）
- **现象**：`catalog_revision` 同时被用作分页游标校验（`CatalogService.java:284-286`）、目录缓存 key（`VenueCacheManager`）和 AI 请求的 claim/complete 校验（`AdmissionLedger.java:260-265`、`:320-323`）。
- **影响**：审核员连续核实 100 个属性，就会产生 100 次 revision 递增。期间所有用户翻页都会收到 `409 DATA_CHANGED`，所有进行中的 AI 请求都会在 claim 或 complete 时失败（失败后预留的额度仍按规则处理，但用户体验是"推荐失败"）。D1 采纳后人工核实会成为日常操作，这个问题会更明显。
- **建议**：
  1. 把 revision 拆成两个：`catalog_revision`（发布、撤回、来源授权变化）与 `verification_revision`（人工核实）；
  2. 分页游标只校验 `catalog_revision`；
  3. AI 请求 complete 时只重新校验本次选中的规格（`revalidate` 已经会重跑候选查询，可以只对选中规格的 `(dish_id, variant_key)` 查核实表），不因无关规格的核实失败；
  4. 审核界面支持批量提交，一批只递增一次。

### P2-1 Refresh 重放没有宽限期，并发刷新会把用户整体登出

- **位置**：`llm-application/.../SessionManager.java:111-141`
- **现象**：已轮换的 refresh token 再次出现时，立即撤销整个 family。
- **影响**：两个 tab 同时打开、或者刷新请求的响应在网络上丢失后客户端重试，都会被当作重放攻击，用户被全部登出。[认证文档](../03-specs/api/auth-api.md) 已要求前端跨 tab 协调，但网络层重试无法靠前端完全避免。
- **建议**：后端加 10 到 30 秒宽限期：被替换时间在宽限期内的旧 token 再次出现时，返回 `401 REFRESH_RETRY`（不撤销 family），超过宽限期才按重放处理。前端用 Web Locks API（`navigator.locks.request`）做跨 tab 单飞刷新，写进前端 M1 的验收项。

### P2-2 以受害者邮箱为 key 的限流计数可以被他人耗尽

- **位置**：`llm-infrastructure/src/main/resources/lua/auth/login_window.lua:8`、`email_code_issue.lua:5`；`AuthRedisManager.java:61-92`
- **现象**：登录窗口按邮箱计数所有尝试（包括失败），15 分钟内到 20 次即对该邮箱返回 429，与来源 IP 无关。验证码按邮箱共享 60 秒冷却和每天 10 次额度，所有用途共用。
- **影响**：攻击者在通过 Turnstile 的前提下，可以让某个用户 15 分钟内无法登录，或者一天内收不到重置密码验证码。Turnstile 提高了成本，但打码服务可以绕过。
- **建议**：邮箱维度在超过阈值后只强制 Turnstile，不硬性拒绝，硬性拒绝只用 IP 维度；验证码额度按用途分开，`RESET_PASSWORD` 的额度不被 `REGISTER` 消耗；安全审计里记录邮箱维度被打满的事件。

### P2-3 验证码先占额度后发信，SMTP 失败白白消耗额度

- **位置**：`llm-application/.../AuthService.java:45-51`
- **建议**：发信失败时退还冷却与当日额度（再跑一个 Lua 回滚），或在响应里明确告诉前端"发送失败，可立即重试"。

### P2-4 公开接口 `GET /api/v1/agents` 每次都同步调用 AI 服务

- **位置**：`RecommendationController.java:43-46`、`AiGateway.java:79-88`、`SecurityConfig.java:50-57`
- **影响**：匿名请求可以无成本地放大到内部 AI 服务（每次最多 3 秒），AI 服务短暂不可用时该接口直接 503。
- **建议**：Java 侧用 Caffeine 缓存 60 秒；AI 服务不可用时返回上次成功的结果。

### P2-5 公开目录接口统一返回 `private, no-store`

- **位置**：`llm-interfaces/.../RequestTraceFilter.java:31`
- **影响**：与提案的缓存设计不一致，前端 SSR 和 Cloudflare 都无法缓存公开目录，每次都打到 Java 和 MySQL。
- **建议**：匿名且无 `Authorization` 头的目录 GET 返回 `public, max-age=60` 与 `ETag: "<catalog_revision>"`，支持 `If-None-Match` 返回 304；其余接口保持 `private, no-store`。

### P2-6 营业时间超过 7 天即全部变为 `HOURS_UNKNOWN`

- **位置**：`llm-application/.../CatalogService.java:349-353`
- **影响**：营业时间一周后过期，之后所有门店的状态都是 `HOURS_UNKNOWN`，`openOnly=true` 返回空列表。营业时间变化频率远低于价格，7 天过于激进，也会让"现在营业"筛选在数据刷新前长期不可用。
- **建议**：阈值改为配置项，默认 60 到 90 天；响应中带 `hoursObservedAt`，前端显示"营业时间更新于某日"；超过阈值时状态仍为 `HOURS_UNKNOWN`，但不影响其他筛选。

### P2-7 关键词搜索为全表扫描

- **位置**：`CatalogMapper.xml:87-91`
- **建议**：当前规模可以不动。目录超过约 5 万条规格或需要相关度排序时，在 `catalog_offer` 上加生成列（菜名、中英文名、规格名）并建 `FULLTEXT ... WITH PARSER ngram`。

### P2-8 目录发布没有职责分离

- **位置**：`ReleaseService.java:137-160`、`JwtAuthenticationFilter.java:88-97`
- **现象**：`ADMIN` 同时拥有导入、审核、发布三项权限，代码也不检查审核人与导入人是否为同一人。
- **建议**：非合成 release 要求审核人不等于创建人（从 `release_audit` 取 `CREATE` 的 actor），发布人不等于导入人。单人开发阶段可以用配置开关关闭，但默认开启。

### P2-9 JDBC 连接允许取公钥且未要求 TLS

- **位置**：`llm-bootstrap/src/main/resources/application.yml:9`
- **现象**：URL 带 `allowPublicKeyRetrieval=true`，没有 `sslMode`。
- **影响**：数据库与应用在同一 Docker 网络内，风险低；但一旦数据库迁到托管服务或跨主机，会成为中间人攻击面。
- **建议**：生产 profile 使用 `sslMode=REQUIRED`（或 `VERIFY_IDENTITY`），去掉 `allowPublicKeyRetrieval`；本地 profile 保留现状。

### P2-10 幂等重放的 SSE 不返回结果

- **位置**：`llm-interfaces/.../StreamDispatcher.java:86-92`
- **现象**：同一 `Idempotency-Key` 重放时只发 `status`（含 state 与 `replay: true`）和 `done`，不发 `result`，即使原请求已完成。
- **建议**：已完成时直接发 `result` 事件；或者在 [推荐协议](../03-specs/api/recommendation-api.md) 里写明"重放后需调用 `GET /recommendations/{id}` 取结果"，并在前端实现。

### P2-11 AI 模型名写死在代码里

- **位置**：`services/ai-service/app/contracts.py:31-32`
- **现象**：真实 provider 固定为 `gpt-4.1-mini-2025-04-14`，`OpenAIProvider` 还会校验响应中的 `model` 必须与之完全相同。
- **建议**：改为配置项，允许列表在启动时校验；换模型时同时更新 `/internal/v1/agents` 的返回与 Java 侧 `agents` 的展示。

### P2-12 构建依赖 JDK 21，但仓库没有强制

- **现象**：在 JDK 25 上 Spotless 直接失败，错误信息与代码格式无关，容易误导。
- **建议**：在根 `pom.xml` 加 `maven-enforcer-plugin` 的 `requireJavaVersion [21,22)`，给出清晰的报错；或配置 Maven Toolchains；README 的本地验收说明中注明。

## 3. 做得好的地方

- 认证链路严谨：refresh 在用户行锁内轮换，重放撤销整条 family；验证码用 HMAC 绑定邮箱与用途后存 Redis，失败 5 次作废；Redis 不可用时认证回查 MySQL，不会放行；JWT 校验 `kid`、算法、`token_use`、`iat` 漂移。
- 配置自检：非本地环境下拒绝弱密钥、互相重复的服务凭证、`.test` 发件人、本地 SMTP 和 mock Turnstile 启动。
- SQL 注入面小：MyBatis 中 `${prefix}` 只来自 XML 内的固定属性，所有过滤值都经过白名单校验后用 `#{}` 绑定。
- AI 边界清楚：模型只能返回候选下标和三个枚举理由之一，展示文案由服务端模板生成；Java 重新校验 ID、价格、revision 与过滤条件；外部模型调用前按来源授权拦截；用户自由文本在发往 OpenAI 前做了联系方式脱敏。
- 额度与并发：用户、全局、provider 三层并发上限和每日 token 预算都在 MySQL 行锁内判断，取消和超时时按"是否已 claim"决定是否保留预留额度，避免漏算。

## 4. 建议的修复顺序

1. **随 D1 一起处理 P1-1 和 P1-2**。三者互相影响：D1 决定核实是否跨版本保留，P1-1 决定推荐是否依赖核实，P1-2 决定核实频繁时系统是否稳定。建议放进开发计划的 M0。
2. **P2-1 与前端 M1 同步**：前端开始接认证时，后端先加宽限期。
3. **P2-2、P2-3、P2-4、P2-8、P2-9** 放进 M3 全仓审计的修复分支。
4. 其余 P2 按需排期。
