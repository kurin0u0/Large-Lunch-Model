# Large-Lunch-Model 后端独立代码审查报告（Backend Code Review）

- **审查者（Reviewer）**：Gemini Neon
- **审查对象**：Large-Lunch-Model 后端只读源码快照（`<review-root>`，`main` 基线 `4fb68f0`，已包含 Flyway V10）
- **审查方式**：静态全量代码审阅（不执行项目代码、不使用 `git`、不访问网络、不读取外部目录或真实数据）
- **报告日期**：2026-12-19

---

## 1. 总体结论（Executive Summary）

整体架构设计清晰、防御意识强：六模块分层（`llm-common` / `llm-domain` / `llm-infrastructure` / `llm-application` / `llm-interfaces` / `llm-bootstrap`）配合 ArchUnit 边界约束、MySQL 权威会话与 `admission_gate` 串行预留、双向独立 Service Token 常量时间比对、V9 `utf8mb4_0900_bin` 精确规格键对齐、以及 Python AI Service 零数据库凭证与受限结构化输出（`Choice` 仅输出 ordinal 与 reason code，价格和菜品事实完全由 Java 快照复核），都体现出较高的工程完成度。

但在 **生产可用性（Global DoS）**、**食品安全/饮食约束严格模式**、**浏览器跨域认证与 Token 轮换并发**、**V10 跨版本核实继承** 以及 **Java ↔ FastAPI 错误/结算/SSE 边界** 方面，本次静态审查发现 **12 项可定位的具体问题**（其中 **P0 Critical 2 项、P1 High 5 项、P2 Medium 4 项、P3 Low 1 项**）及若干关键测试缺口：

| 编号 | 严重度 | 领域 | 问题摘要 |
| --- | --- | --- | --- |
| **CR-01** | **P0 / Critical** | 推荐并发 / 额度 / AI 边界 | `AdmissionLedger.checkLimits()` 将已终态的 `reconcile=1` 计入全局与 Provider 并发槽位上限（默认 5），叠加 `ai-service` 对未计费的 429/503/`ConnectError` 不回报零用量，导致仅需 5 次取消或短暂上游抖动即可永久锁死全站 AI 推荐 |
| **CR-02** | **P0 / Critical** | 目录 / 过敏原与饮食安全 | `CatalogMapper.xml` 中 `excludeProteins` 在 `allergenMode=STRICT` 下未强制要求人工核实 `CONFIRMED_ABSENT`；AI 推荐模式下 `diet`（含 `gluten_free` / `halal` / `vegan`）仍采信未人工核实的自动挖掘 `cert_*` |
| **CR-03** | **P1 / High** | 认证 / CORS / HTTP 过滤器 | `SecurityConfig` 将 `JwtAuthenticationFilter` 注册在 `CorsFilter` 之前（且 `RequestTraceFilter` 也在 `CorsFilter` 之前），导致跨域 SPA 在收到 401/403/503/413（如 Access Token 过期）时缺失 `Access-Control-Allow-Origin`，前端无法感知 401 触发 `/auth/refresh` |
| **CR-04** | **P1 / High** | 认证 / 推荐生命周期 | 正常 `/auth/refresh` 轮换会给旧 `session_id` 写入 `revoked_at`，导致在途 AI 推荐于 `claim()` / `complete()` 阶段因 `lockIdentity()` 抛出 `401 SESSION_REVOKED`，直接丢弃已付费的生成结果 |
| **CR-05** | **P1 / High** | V10 核实继承 / 锁与性能 | `ReleaseCarryForward` 存在食品安全漏检（指纹缺少 `restaurantId`、忽略跨维度矛盾与 `OPTION_AVAILABLE`）；`activate()` 持有全局 `catalog_state FOR UPDATE` 执行 N+1 逐条查询/写入；只读 `GET /admin/facet-review-queue` 误加 `catalog_state FOR UPDATE` 排他锁且已解决的 `CONFLICT` 永不消退 |
| **CR-06** | **P1 / High** | 推荐幂等 / SSE / 异常处理 | 预检/准入失败（含 `retryable=true` 的 503/429）提前持久化 `ai_request` 导致 `Idempotency-Key` 永久锁死在 `FAILED`；客户端在 `delta` 阶段断线被吞为 `INTERNAL_ERROR` 且跳过 `gateway.cancel()`；心跳线程同步执行阻塞取消；SSE 超时 `AsyncRequestTimeoutException` 被误映射为 `503 VALIDATION_ERROR` |
| **CR-07** | **P1 / High** | AI 跨服务边界 / 结算与核账 | `claim()` 返回的 `409 DATA_CHANGED` 被 `server.py` 与 `AiGateway` 降级为 `AI_TEMPORARILY_UNAVAILABLE`；硬编码 `6000/1000` Token 上限在真实账单超限时同时阻断自动结算与管理员人工核账（含 V8 `CHECK` 约束） |
| **CR-08** | **P2 / Medium** | 配置 / 传输与代理安全 | `ai-service` `Settings.app_env` 默认 `"local"` 且缺少非本地弱密钥/空白 `OPENAI_API_KEY` 守卫；`business-api` 缺少 `server.forward-headers-strategy` 配置；`application.yml` 全环境硬编码 `allowPublicKeyRetrieval=true` 且与 `SchemaMigration` JDBC 参数脱节 |
| **CR-09** | **P2 / Medium** | AI 输入边界 / 体验一致性 | Java 放行 2,000 Unicode code points，但 Python 按 6,000 UTF-8 字节预算校验，约 1,650+ 中文字符的合法请求会先消耗 Turnstile、递增会话版本并建立 SSE，随后才在 claim 前被 422 拒单 |
| **CR-10** | **P2 / Medium** | 目录契约 / 错误语义 | `GET /restaurants/{missing}/menu` 返回 200 空列表而非 404；`GET /menu-items/{existingDish}` 在筛选无结果时返回 404 掩盖 `STRICT_NO_VERIFIED_DATA`；`GlobalExceptionHandler` 对所有 429 一刀切返回 `retryable=true` 与 `Retry-After: 60` |
| **CR-11** | **P2 / Medium** | CI / 迁移完整性验证 | `.github/workflows/ci.yml` 的 `mysql-migrations` 缺失 V9 排序规则与 V10 表/列校验；`StartupTest` 仍校验 `>= 8`；`repo-hygiene` 未扫描 `scripts/`；`CONTRIBUTING.md` 仍写 `V1`–`V8` |
| **CR-12** | **P3 / Low** | 调度稳定性 / 校验完备性 | `AdmissionLedger.expire()` 缺少批量 `LIMIT` 与多副本协调；`AiGateway` 静默截断超过 5 个 `AI_CONTROL_URLS`；`CatalogValidation.offer()` 鱼类过敏原关键词守卫未覆盖 `nameZh`/`nameEn`/`variantLabel` |

**放行建议（Verdict）**：**不建议在修复 CR-01、CR-02 以及 P1 项（CR-03 ~ CR-07）之前开启公网生产流量或真实收费 Provider（`AI_PROVIDER=openai`）**。其中 CR-01 与 CR-02 为上线阻断项（Release Blockers）。

---

## 2. 静态审阅范围与未运行项（Scope & Non-Executed Boundary）

### 2.1 本次实际逐行审阅的源码与规范清单
所有审阅严格限定在 `<review-root>` 内：

- **规范与接口文档**：`AGENTS.md`、`CONTRIBUTING.md`、`docs/agent-workflow.md`、`docs/backend-final-astra.md`、`docs/auth-api.md`、`docs/catalog-api.md`、`docs/recommendation-api.md`、`services/ai-service/README.md`、`contracts/openapi/business-api.json`（路径与操作核对）。
- **`services/business-api`（全部主代码、配置、SQL、Lua、POM 与测试）**：
  - `llm-common`：`ApiResult.java`、`BizException.java`
  - `llm-domain`：`Credentials.java`、`Candidate.java`、`CatalogData.java`、`CatalogQuery.java`、`CatalogValidation.java`、`ReleaseCarryForward.java`、`ReleaseData.java`、`Actor.java`、`Conversation.java`、`RequestStatus.java`、`Turn.java`
  - `llm-infrastructure`：`AccessTokenManager.java`、`AccountStore.java`、`AuthRedisManager.java`、`AuthSettings.java`、`ChallengeClient.java`、`EmailCodeSender.java`、`CatalogMapper.java`、`ReleaseRepository.java`、`VenueCacheManager.java`、`AdmissionLedger.java`、`AiGateway.java`、`ConversationRepository.java`、`ReconciliationMapper.java`；`lua/auth/{email_code_issue,email_code_verify,login_window}.lua`；`mapper/catalog/CatalogMapper.xml`
  - `llm-application`：`AccountRevoked.java`、`AuthService.java`、`SessionManager.java`、`TurnstileService.java`、`CatalogService.java`、`ReleaseService.java`、`RecommendationService.java`、`ReconciliationService.java`
  - `llm-interfaces`：`AuthController.java`、`JwtAuthenticationFilter.java`、`SecurityConfig.java`、`CatalogController.java`、`ReleaseController.java`、`GlobalExceptionHandler.java`、`OpenApiConfig.java`、`RequestTraceFilter.java`、`CallbackController.java`、`RecommendationController.java`、`ReconciliationController.java`、`StreamDispatcher.java`
  - `llm-bootstrap`：`LargeLunchApplication.java`、`SchemaMigration.java`、`application.yml`、`application-local.yml`、`Dockerfile`、全部 7 个 `pom.xml`
  - **Flyway 迁移**：`V1`、`V4`、`V5`、`V6`、`V7`、`V8`、`V9`、`V10`
  - **测试**：`ArchitectureTest.java`、`IntegrationTest.java`、`OpenApiTest.java`、`StartupTest.java`、`AuthFlowTest.java`、`CatalogSearchTest.java`、`CatalogReleaseTest.java`、`AdmissionTest.java`、`demo.sql`
- **`services/ai-service`（全部实现、Prompt 与测试）**：
  - `app/main.py`、`app/contracts.py`、`app/providers.py`、`app/server.py`、`app/prompts/{registry.json,lunch-guide-v1.md,budget-lunch-v1.md,venue-overview-v1.md}`、`tests/test_service.py`、`pyproject.toml`、`requirements.txt`、`Dockerfile`
- **编排、验收脚本与 CI/CD**：`.github/workflows/ci.yml`、`.github/workflows/deploy.yml`、`compose.yaml`、`compose.local.yaml`、`compose.test.yaml`、`scripts/verify-backend.sh`、`scripts/backend-e2e.py`

### 2.2 未包含于快照且未审阅的仓库部分
- `deploy/`（如 `deploy/staging.sh`、`deploy/compose.staging.yaml`）、`tools/`（如 `tools/auth/grant-role.sql`、`tools/catalog-release/import_catalog.py`）、`services/enrichment/`、`services/annotation/`、`docs/backend-delivery.md`、`README.md`、`CHANGELOG.md` 均未导出在本次快照中，本报告不对其做任何猜测。
- `V2`、`V3` 仅核对与后端查询/迁移相关表名，未涉及离线爬虫/CV 脚本逻辑。

### 2.3 未运行项（Static-Only Verification）
遵循只读静态审查约束，以下动态验证均**未运行**：
- 未执行 `./mvnw verify`（Spotless、ArchUnit、OpenAPI 快照比对、Testcontainers MySQL/Redis/Mailpit 集成测试）。
- 未执行 `uv run pytest`、`ruff`、`mypy`。
- 未启动 Docker Compose 或执行 `scripts/verify-backend.sh` / `scripts/backend-e2e.py`。
- 未运行真实外部 Turnstile Siteverify 或 OpenAI API live smoke。

---

## 3. 详细审查发现（Detailed Findings by Severity）

### CR-01 [P0 / Critical] 已终态的 `reconcile=1` 请求永久占用全局与 Provider 并发槽位，5 次取消或短暂上游 429/503 即可锁死全站 AI 能力

- **定位**：
  - `services/business-api/llm-infrastructure/src/main/java/com/largelunch/infra/recommendation/AdmissionLedger.java:200-207`（`checkLimits`）、`:334-344`（`close`）、`:356-364`（`expire`）
  - `services/ai-service/app/providers.py:156-162`（`OpenAIProvider.infer`）
  - `services/ai-service/app/server.py:172-173, 188-191`（`stream`）

- **证据与具体业务场景**：
  1. `AdmissionLedger.checkLimits()` 将 `reconcile=1` 直接并入全局和单 Provider 并发上限计数：
     ```java
     String active =
             "SELECT COUNT(*) FROM ai_request WHERE (state IN ('ADMITTED','RUNNING') OR reconcile=1)";
     if (count(active + " AND user_id=?", user) >= userSlots)
         throw new BizException(429, "USER_CONCURRENCY_LIMITED", "Another request is active");
     if (count(active) >= globalSlots
             || count(active + " AND provider=?", provider) >= providerSlots)
         throw new BizException(503, "AI_CAPACITY_EXHAUSTED", "No available AI slots");
     ```
     默认 `AI_MAX_ACTIVE_GLOBAL=5`、`AI_MAX_ACTIVE_PER_PROVIDER=5`。
  2. 一旦请求已被 FastAPI `/claim`（`claimed_at IS NOT NULL`），任何在收到 `/usage` 之前触发的取消（`POST /recommendations/{id}/cancel`、用户关页/断网触发 `StreamDispatcher` 心跳 `IOException`）或超时，都会通过 `close()` / `expire()` 将该行置为 `state='CANCELLED'/'FAILED', reconcile=1`，且 `expire()` 永远不会自动释放 `reconcile=1`（90 天清理也跳过 `reconcile=1`）。
  3. 更严重的是，在 `OpenAIProvider.infer()`（`providers.py:161`）中，当 OpenAI 返回**明确未计费的 HTTP 错误**（如 `429 Rate Limit`、`401`、`500`、`503`）或发生 `httpx.ConnectError` / `ConnectTimeout`（根本未到达上游），`raise_for_status()` 抛出 `httpx.HTTPStatusError`，被 `server.py:190` 捕获后直接发 `AI_TEMPORARILY_UNAVAILABLE` 而**不回报零用量**（同样，`server.py:172-173` 在 `/claim` 后、`provider.infer()` 前被取消时也未回报零用量），最终同样在 MySQL 留下 `reconcile=1`。
  4. **业务影响**：
     - **零成本跨租户全站 DoS**：5 个普通用户（或 1 个攻击者注册 5 个免费邮箱账号）各自发起 1 次推荐并在 `/claim` 后立即取消或断开连接，即永久占满全部 5 个全局并发槽位；**全站所有其他用户的推荐请求此后将永久返回 `503 AI_CAPACITY_EXHAUSTED`**，直到管理员手动逐条核账。
     - **脆弱的雪崩故障模式**：OpenAI 出现 5 秒短暂 `429`/`503` 或 DNS/连接抖动导致 5 个请求失败后，即使 OpenAI 立刻恢复，全站 AI 服务仍保持永久不可用，且这些请求在 OpenAI 根本没有账单回执可供管理员核账。

- **修复建议**：
  1. **解耦财务兜底与全站实时并发槽位**：
     - 对**单用户维度**保持 `reconcile=1` 计入 `userSlots`（防止单个用户通过反复取消/超时绕过自身额度），并继续在每日总 Token 预算（`bucket_date` + `reserved_tokens`）中保留 7,000 Token 上界，从而守住财务上限。
     - 对 **全局 / Provider 实时并发槽位**（`globalSlots`、`providerSlots`）仅统计真正在途的 `state IN ('ADMITTED','RUNNING')`；如需对异常未核账积压熔断，应使用独立的告警阈值与较高熔断水位（例如 `AI_MAX_UNSETTLED_GLOBAL`，默认如 50 并接入 Prometheus 指标告警），避免 5 次普通取消拖垮全站。
  2. **在 `ai-service` 区分“确知未计费”与“用量未知”**：
     - 对于 `server.py:172`（`/claim` 后但在调用 `provider.infer()` 之前已取消）、`httpx.ConnectError`、`httpx.ConnectTimeout`，以及 OpenAI 返回的明确非 2xx JSON 错误响应（`400/401/403/404/429` 等确认无 `usage` 字段的错误），确认未发生推理计费后回调 Java `/usage` 上报 `(0, 0)`（或新增明确状态 `UNBILLED` 并记录错误码审计），仅对 `ReadTimeout`、传输中途取消/断连、以及无法解析的 200 响应保留 `reconcile=1`。

- **可验证的 Regression Test**：
  - **Java (`AdmissionTest.java`)**：新增 `unsettledReconcileBlocksOnlyOwningUserNotGlobalConcurrencySlots`：创建 6 个已验证用户，前 5 个用户分别 `prepare()` -> `claim()` -> `cancel()`（全部 `reconcile=1`），断言：
    1. 前 5 个用户各自再次 `prepare()` 仍被 `429 USER_CONCURRENCY_LIMITED` 拒绝，且 5×7000=35,000 Token 仍计入当日全局预算；
    2. 第 6 个无关用户调用 `prepare()` 成功进入 `ADMITTED`（不再被 `503 AI_CAPACITY_EXHAUSTED` 阻断）。
  - **Python (`test_service.py`)**：新增 `test_unbilled_provider_429_and_connect_error_report_zero_usage_while_read_timeout_does_not`：用 `FakeNetwork` 分别模拟 OpenAI `HTTP 429`、`httpx.ConnectError` 与 `httpx.ReadTimeout`，断言前两者上报 `{"inputTokens": 0, "outputTokens": 0}`，而 `ReadTimeout` 绝不上报 usage。

---

### CR-02 [P0 / Critical] 饮食与蛋白严格过滤存在未核实数据绕过（`STRICT` 模式忽略 `excludeProteins`，AI 推荐 `diet` 采信自动挖掘）

- **定位**：
  - `services/business-api/llm-infrastructure/src/main/resources/mapper/catalog/CatalogMapper.xml:54-76`（`<sql id="match">`）
  - `services/business-api/llm-application/src/main/java/com/largelunch/app/catalog/CatalogService.java:389-393`（`emptyReason`）

- **证据与具体业务场景**：
  1. `docs/catalog-api.md:33` 明确约定：“设置 `allergenMode=STRICT` 时，每个指定属性都要有相同 release、dish、variant 和 attribute 的人工确认。AI 对过敏原和蛋白排除一律要求明确的人工缺失证据。”
  2. 核对 `CatalogMapper.xml:64-76`：
     ```xml
     <foreach collection="filter.proteins" item="key">
       AND <include refid="facet"><property name="prefix" value="protein_"/></include>
       <choose>
         <when test="filter.recommendation">= 'CONFIRMED_ABSENT'</when>
         <otherwise>NOT IN ('PRESENT','LIKELY_PRESENT')</otherwise>
       </choose>
     </foreach>
     <foreach collection="filter.diet" item="key">
       AND <choose>
         <when test="filter.strict"><include refid="verifiedValue"><property name="prefix" value="cert_"/></include></when>
         <otherwise><include refid="facet"><property name="prefix" value="cert_"/></include></otherwise>
       </choose> = 'CONFIRMED_PRESENT'
     </foreach>
     ```
  3. **三个具体缺陷**：
     - **缺陷 A（`STRICT` 模式下 `excludeProteins` 失效）**：`filter.proteins` 仅判断 `filter.recommendation`，未判断 `filter.strict`。当用户调用 `GET /api/v1/menu-items?excludeProteins=pork&allergenMode=STRICT`（如严格宗教/饮食忌口用户）时，SQL 落入 `NOT IN ('PRESENT','LIKELY_PRESENT')`，**将 `protein_pork='UNKNOWN'` 的未核实菜品作为严格安全结果返回**。同时 `CatalogService.emptyReason()`（line 390）只检查 `allergens` 和 `diet`，未检查 `proteins`，导致严格过滤为空时错误返回 `NO_MATCH` 而非 `STRICT_NO_VERIFIED_DATA`。
     - **缺陷 B（AI 推荐下 `excludeProteins` 未绑定 `verifiedValue`）**：`filter.proteins` 使用 `<include refid="facet"/>`（`COALESCE(verifiedValue, JSON_EXTRACT(o.payload, ...))`）而非 `<include refid="verifiedValue"/>`。虽然 API 导入路径的 `CatalogValidation.facet(..., human=false)` 禁止了自动写入 `CONFIRMED_ABSENT`，但 SQL 层本身未形成纵深防御（若存在历史/直写/脚本导入行包含该值即可绕过人工核实表）。
     - **缺陷 C（AI 推荐下 `diet` 采信未人工核实的 `cert_*`）**：`filter.diet` 未判断 `filter.recommendation`。当用户调用 `POST /api/v1/recommendations/stream` 并传入 `filters: {"mode": "DINE_IN", "diet": "gluten_free"}`（乳糜泻患者安全红线）或 `diet: "halal"` / `vegan` 且未额外传 `allergenMode=STRICT` 时，Java 仅凭未人工核实的自动挖掘 `$.facets.cert_gluten_free = 'CONFIRMED_PRESENT'`（`CatalogValidation.facet:131` 允许自动挖掘为 `CONFIRMED_PRESENT`）就会将该菜品送入 AI 推荐。

- **修复建议**：
  1. `CatalogMapper.xml:64-70` 改为与 `allergens` 对齐的纵深写法：
     ```xml
     <foreach collection="filter.proteins" item="key">
       <choose>
         <when test="filter.strict or filter.recommendation">
           AND <include refid="verifiedValue"><property name="prefix" value="protein_"/></include> = 'CONFIRMED_ABSENT'
         </when>
         <otherwise>
           AND <include refid="facet"><property name="prefix" value="protein_"/></include> NOT IN ('PRESENT','LIKELY_PRESENT')
         </otherwise>
       </choose>
     </foreach>
     ```
  2. `CatalogMapper.xml:71-76` 将 `<when test="filter.strict">` 扩展为 `<when test="filter.strict or filter.recommendation">`，并同步更新 `docs/catalog-api.md` 明确 AI 推荐对 `diet` 同样要求人工核实。
  3. `CatalogService.emptyReason()`（line 390）补充 `|| !f.proteins().isEmpty()`。

- **可验证的 Regression Test**：
  - **`CatalogReleaseTest.java`**：新增 `strictProteinExclusionAndRecommendationDietRequireHumanVerification`：
    1. 在 `demo` release 上向 `demo-dine` 写入自动 JSON `$.facets.cert_gluten_free = 'CONFIRMED_PRESENT'`、`$.facets.protein_pork = 'UNKNOWN'`（不写 `facet_verification`）；
    2. 断言 `catalog.items(Map.of("excludeProteins", "pork", "allergenMode", "STRICT"), null)` 返回空列表且 `emptyReason == "STRICT_NO_VERIFIED_DATA"`；
    3. 断言 `catalog.candidates(Map.of("mode", "DINE_IN", "diet", "gluten_free"), false)` 返回空列表；
    4. 分别通过 `releases.verify(...)` 人工核实 `protein_pork=CONFIRMED_ABSENT` 与 `cert_gluten_free=CONFIRMED_PRESENT` 后，再断言两个查询均精确命中 `demo-dine`。

---

### CR-03 [P1 / High] `JwtAuthenticationFilter` 与 `RequestTraceFilter` 位于 `CorsFilter` 之前，跨域 401/403/503/413 响应丢失 CORS 头导致前端刷新链路失效

- **定位**：
  - `services/business-api/llm-interfaces/src/main/java/com/largelunch/interfaces/auth/SecurityConfig.java:43-44`（`chain`）
  - `services/business-api/llm-interfaces/src/main/java/com/largelunch/interfaces/auth/JwtAuthenticationFilter.java:40-69, 109-114`（`doFilterInternal`, `fail`）
  - `services/business-api/llm-interfaces/src/main/java/com/largelunch/interfaces/common/RequestTraceFilter.java:16, 33-44`（`doFilterInternal`）

- **证据与具体业务场景**：
  1. `SecurityConfig.java:43-44` 配置：
     ```java
     .cors(c -> c.configurationSource(corsSource))
     .addFilterBefore(auth, CorsFilter.class)
     ```
  2. 当受信任的跨域浏览器前端（例如本地 `Origin: http://localhost:3000` 访问 `http://127.0.0.1:8080`，或线上 `https://app.example.com` 访问 `https://api.example.com`）携带已过期的 15 分钟 Access Token 请求 `GET /api/v1/me` 或 `POST /api/v1/recommendations/stream` 时：
     - `JwtAuthenticationFilter` 在 `CorsFilter` 之前执行；
     - `sessions.authenticate(raw)` 抛出 `BizException(401, "AUTH_REQUIRED", ...)` 或 `SESSION_REVOKED`（或 MySQL 不可用时抛出 `DataAccessException` -> 503）；
     - 过滤器直接调用 `fail(response, ...)` 并 `return;`，**完全跳过 `CorsFilter`**，导致响应头中缺少 `Access-Control-Allow-Origin` 和 `Access-Control-Allow-Credentials: true`。
  3. 同样地，`RequestTraceFilter` 注解 `@Order(Ordered.HIGHEST_PRECEDENCE + 5)` 运行在 Spring Security Filter Chain（含 `CorsFilter`）之前，跨域发送超过 32 KiB 的请求到 `/recommendations/stream` 时，其直接写出的 `413 REQUEST_TOO_LARGE` 响应同样缺失 CORS 响应头。
  4. **业务影响**：浏览器 Fetch/XHR 规范会直接以 CORS 错误拦截无 `Access-Control-Allow-Origin` 的响应，前端收到不透明网络异常（`TypeError: Failed to fetch`）而无法读取 `status === 401` 和 `code === "AUTH_REQUIRED"`，**导致 SPA 自动无感刷新（`POST /api/v1/auth/refresh`）与 413/503 错误提示完全失效**。

- **修复建议**：
  1. 在 `SecurityConfig.java:44` 将 `.addFilterBefore(auth, CorsFilter.class)` 改为 `.addFilterAfter(auth, CorsFilter.class)`。如此 `CorsFilter` 会先处理 `OPTIONS` 预检请求，并为来自 `AUTH_ALLOWED_ORIGINS` 的实际请求注入 `Access-Control-Allow-Origin` / `Access-Control-Allow-Credentials`（不信任来源不会获颁 CORS 头），随后再由 `JwtAuthenticationFilter` 校验 `Origin`/`Referer` 与 Bearer Token。
  2. 将 `/recommendations/stream` 的 32 KiB 体积上限检查移至 `CorsFilter` 之后（例如作为 `SecurityFilterChain` 中位于 `CorsFilter` 之后的过滤器，或采用与 `ReleaseController.upload()` 相同的流式 `readNBytes(32769)` 校验）。

- **可验证的 Regression Test**：
  - **`AuthFlowTest.java`**：新增 `crossOriginAuthFailureAndPayloadTooLargePreserveCorsHeaders`：
    1. 使用 MockMvc 向 `GET /api/v1/me` 发送 `Origin: http://localhost:3000` 与失效 `Authorization: Bearer invalid.jwt.token`，断言返回 `401`、`$.code == "AUTH_REQUIRED"` **且**响应头包含 `Access-Control-Allow-Origin: http://localhost:3000` 与 `Access-Control-Allow-Credentials: true`；
    2. 使用未授权 `Origin: https://evil.test` 发送同一请求，断言响应头**不包含** `Access-Control-Allow-Origin`；
    3. 向 `POST /api/v1/recommendations/stream` 发送 `Origin: http://localhost:3000` 与 32,769 字节正文，断言返回 `413` 且仍包含受信任来源的 CORS 头。

---

### CR-04 [P1 / High] 正常 Token 轮换（`/auth/refresh`）会中断并丢弃正在进行中的已付费 AI 推荐

- **定位**：
  - `services/business-api/llm-application/src/main/java/com/largelunch/app/auth/SessionManager.java:130-135`（`refresh`）
  - `services/business-api/llm-infrastructure/src/main/java/com/largelunch/infra/auth/AccountStore.java:145-150`（`rotate`）
  - `services/business-api/llm-infrastructure/src/main/java/com/largelunch/infra/recommendation/AdmissionLedger.java:59-81`（`lockIdentity`）、`:259`（`claim`）、`:319`（`complete`）

- **证据与具体业务场景**：
  1. Access Token 默认每 15 分钟轮换一次（`JWT_ACCESS_TTL_SECONDS=900`）。当用户用当前会话 `S1` 发起 `POST /api/v1/recommendations/stream` 时，`AdmissionLedger.begin()` 将 `session_id = S1` 写入 `ai_request`。
  2. AI 生成阶段通常耗时数秒至数十秒（`PROVIDER_DEADLINE=60s`）。若在此期间前端定时任务或同账号其他标签页正常调用 `POST /api/v1/auth/refresh` 刷新即将过期的 Token：
     - `AccountStore.rotate(S1, S2)` 执行：
       ```sql
       UPDATE auth_session SET revoked_at=UTC_TIMESTAMP(6), replaced_by_session_id=? WHERE session_id=?
       ```
       给 `S1` 写上 `revoked_at`，并同 `token_family_id` 签发活跃后继会话 `S2`。
  3. 几秒后 OpenAI 返回合法推荐且 `/usage` 已计费结算，Java `RecommendationService.execute()` 调用 `ledger.complete()` -> `lockIdentity(actor)`（使用 `job.actor().sessionId() == S1`）。
  4. `AdmissionLedger.lockIdentity()`（lines 71-80）查询：
     ```sql
     SELECT session_id FROM auth_session WHERE user_id=? AND session_id=?
     AND revoked_at IS NULL AND expires_at>UTC_TIMESTAMP(6) FOR SHARE
     ```
     由于 `S1` 的 `revoked_at` 已非空，查询返回空并抛出 **`401 SESSION_REVOKED`**！
  5. **业务影响**：`RecommendationService.execute()` 捕获异常后将请求落盘为 `FAILED / SESSION_REVOKED`，**白白消耗用户当日配额与真实 OpenAI Token 费用却丢弃合法结果**；若轮换发生在 `admit()` 与 `claim()` 之间，则会在 `claim()` 阶段被误杀。

- **修复建议**：
  - 区分“正常轮换（同 `token_family_id` 仍有活跃后继）”与“真正吊销（logout / replay / password reset / account disable 会吊销整个 `token_family_id`）”。
  - 在 `AdmissionLedger.lockIdentity()` 中增加一个布尔参数（或专用于 `claim()`/`complete()` 的检查），允许以下任一条件通过：
    1. `session_id = ?` 本身 `revoked_at IS NULL AND expires_at > UTC_TIMESTAMP(6)`；或
    2. `session_id = ?` 的 `replaced_by_session_id IS NOT NULL`，且其所属 `token_family_id` 下仍存在至少一条 `revoked_at IS NULL AND expires_at > UTC_TIMESTAMP(6)` 的活跃会话。
  - 注意：`begin()` 仍走新请求鉴权（要求当前 JWT 对应未轮换活跃 `session_id`），仅在已获准请求的 `claim()`/`complete()` 允许平滑承接同 family 正常轮换。

- **可验证的 Regression Test**：
  - **`AdmissionTest.java`**：新增 `normalRefreshRotationDoesNotAbortInFlightRecommendationWhileLogoutDoes`：
    1. 用真实 `SessionManager` 签发会话 `S1`，执行 `prepare()` -> `claim()`；
    2. 在 `complete()` 前调用 `sessions.refresh(cookie1)` 轮换为 `S2`；
    3. 执行 `settle()` -> `complete()`，断言请求成功落盘为 `COMPLETED` 且返回有效推荐结果；
    4. 另起一轮请求在 `claim()` 后调用 `sessions.logout(cookie2)`（吊销整个 family），断言 `complete()` 仍抛出 `401 SESSION_REVOKED`。

---

### CR-05 [P1 / High] V10 跨版本核实继承存在食品安全漏检、发布期全局锁下 N+1 事务风暴，以及只读核实队列误加 `FOR UPDATE` 排他锁

- **定位**：
  - `services/business-api/llm-domain/src/main/java/com/largelunch/domain/catalog/ReleaseCarryForward.java:111-147`（`riskRank`, `canonicalOfferContent`）
  - `services/business-api/llm-application/src/main/java/com/largelunch/app/catalog/ReleaseService.java:27, 152-232, 245-247`（`@Transactional`, `activate`, `carryForwardVerifications`, `queue`）
  - `services/business-api/llm-infrastructure/src/main/java/com/largelunch/infra/catalog/ReleaseRepository.java:91-95, 228-263`（`lockPointer`, `reviewQueue`）

- **证据与具体业务场景**：
  1. **食品安全继承漏检（`ReleaseCarryForward.java`）**：
     - **缺少 `restaurantId` 绑定（lines 135-147）**：`canonicalOfferContent()` 仅包含 `dishName/nameZh/nameEn/description/dishType/variantLabel`，不含 `o.restaurantId()`，且 `offersForVariant()` 仅按 `(release_id, dish_id, variant_key)` 查询。若跨版本导入时某 `dish_id` 因门店重映射/ID 复用归属到不同门店（不同厨房与配料），相同菜名下的人工 `CONFIRMED_ABSENT` 过敏原核实会被静默继承到新门店。
     - **忽略跨维度矛盾风险升级（lines 111-133）**：`riskRank()` 仅比较同一 `attrKey` 自身的自动值变化。当菜单文本未变但 `rules_version` 升级导致自动挖掘识别出新风险时：
       - 旧版人工核实 `cert_halal = CONFIRMED_PRESENT`，新版自动挖掘新增 `protein_pork = PRESENT`（`cert_halal` 自身仍为 `UNKNOWN`）-> `riskRank` 返回 `0 -> 0`，错误继承 `cert_halal = CONFIRMED_PRESENT`；
       - 同理适用于 `cert_gluten_free` 面对新增 `allergen_gluten`/`allergen_wheat = CONFIRMED_PRESENT/LIKELY_PRESENT`，以及 `cert_vegetarian`/`cert_vegan` 面对新增肉类蛋白或奶/蛋过敏原。
     - **`cert_*` 忽略 `OPTION_AVAILABLE`（line 129）**：`CatalogValidation.facet()` 允许人工核实 `cert_* = OPTION_AVAILABLE`，但 `riskRank()` 仅检查 `"CONFIRMED_PRESENT".equals(verifiedValue)`，当自动挖掘升级为 `CONFIRMED_ABSENT` 时不会失效进入复核队列。
  2. **发布期全局排他锁下的 N+1 SQL 风暴（`ReleaseService.java:152-232`）**：
     - `activate()` 在事务开始即对全局单行 `catalog_state` 加 `FOR UPDATE`（line 153）并对 `source_policy` 加 `FOR SHARE`（line 157）。
     - 随后的 `carryForwardVerifications()` 对每个已核实 `(dish_id, variant_key)` 串行执行 2 次 `SELECT payload FROM catalog_offer`（lines 194, 199）+ JSON 反序列化 + 逐条 `INSERT`（lines 212, 214），共产生 `2N + M` 次数据库往返。若线上积累 2,000 个已核实规格（6,000 条属性核实），单次 `publish` 将在持有全局排他锁期间执行约 10,000 次顺序 SQL，极易触发锁等待超时并阻塞所有权限更新与人工核实操作。
  3. **只读接口 `GET /admin/facet-review-queue` 误加全局写锁 & 冲突行无法销项（`ReleaseService.java:27, 245-247` & `ReleaseRepository.java:228-263`）**：
     - `ReleaseService` 类级标注 `@Transactional`（读写事务），`queue()` 直接调用 `repo.lockPointer()`（`SELECT active_release_id FROM catalog_state WHERE state_id=1 FOR UPDATE`）。每次审核员刷新只读队列页面，都会在执行 `UNION ALL + JOIN + GROUP BY` 期间锁死全局 `catalog_state` 行，与 `publish`/`rollback`/`withdraw`/`updatePolicy`/`verify` 互相阻塞（类内 `list()`/`release()`/`policyFor()` 同样运行在非 `readOnly` 事务中）。
     - `ReleaseRepository.reviewQueue()` 第 256 行直接扫描 `o.payload->'$.conflict' = TRUE`，即便审核员已对冲突规格完成人工核实，`CONFLICT` 条目也永不离开队列；且查询固定 `LIMIT 100` 无游标分页，长期累积后可能挤占待复核项展示。

- **修复建议**：
  1. 在 `ReleaseCarryForward.canonicalOfferContent()` 加入 `frame(o.restaurantId())`；在 `riskRank()` 中纳入 `OPTION_AVAILABLE` 以及跨维度矛盾规则（`cert_halal` ↔ `protein_pork`；`cert_gluten_free` ↔ `allergen_gluten`/`allergen_wheat`；`cert_vegetarian` ↔ 全部 `protein_*`/`allergen_fish`/`crustacea`/`mollusc`；`cert_vegan` ↔ `vegetarian` + `allergen_milk`/`egg`）。
  2. 将 `carryForwardVerifications()` 改为按批加载 `previousReleaseId` 与 `targetId` 的关联 `catalog_offer`（例如按 `dish_id IN (...)` 分批 500 条查询），并在内存中批量计算决策后使用 `jdbc.batchUpdate` 批量写入 `facet_verification` 与 `facet_reverification_queue`。
  3. 为 `ReleaseService` 的只读方法（`list`、`release`、`policyFor`、`queue`）添加 `@Transactional(readOnly = true)`，在 `ReleaseRepository` 提供不加 `FOR UPDATE` 的 `activeReleaseId()` 供 `queue()` 使用；对 `reviewQueue` 补充游标/分页，并支持对已核实冲突项过滤或状态追踪。

- **可验证的 Regression Test**：
  - **`CatalogReleaseTest.java`**：
    1. 新增 `carryForwardInvalidatesOnRestaurantChangeCrossFacetContradictionAndOptionAvailable`：验证 (a) 同 `dish_id` 更换 `restaurant_id` 触发 `CONTENT_CHANGED`；(b) `cert_halal=CONFIRMED_PRESENT` 在新版新增 `protein_pork=PRESENT` 时触发 `NEW_RISK_SIGNAL` 并入队；(c) `cert_vegan=OPTION_AVAILABLE` 在新版新增 `cert_vegan=CONFIRMED_ABSENT` 时触发 `NEW_RISK_SIGNAL`。
    2. 新增 `reviewQueueDoesNotTakeExclusiveCatalogStateLock`：在独立事务中持有 `catalog_state FOR UPDATE`（设短 `innodb_lock_wait_timeout=1`），并发调用 `GET /api/v1/admin/facet-review-queue`，断言立即返回 `200 OK` 而非锁等待超时。

---

### CR-06 [P1 / High] 推荐预检失败锁死 `Idempotency-Key`、客户端 SSE 断线漏取消上游调用、心跳池阻塞及 SSE 超时错误码失真

- **定位**：
  - `services/business-api/llm-application/src/main/java/com/largelunch/app/recommendation/RecommendationService.java:42-55`（`prepare`）、`:57-103`（`execute`）、`:109-116`（`cancel`）
  - `services/business-api/llm-infrastructure/src/main/java/com/largelunch/infra/recommendation/AdmissionLedger.java:97-136`（`begin`）
  - `services/business-api/llm-interfaces/src/main/java/com/largelunch/interfaces/recommendation/StreamDispatcher.java:25-27, 41-125, 127-143`（`start`, `send`）
  - `services/business-api/llm-interfaces/src/main/java/com/largelunch/interfaces/common/GlobalExceptionHandler.java:37-46, 62-63`（`handle`）

- **证据与具体业务场景**：
  1. **可重试 503/429 预检失败永久锁死 `Idempotency-Key`**：
     - `RecommendationService.prepare()` 先调用 `ledger.begin()` 在独立事务中提交一条 `state='PENDING'` 的 `ai_request`（占用唯一键 `uk_ai_key(user_id, idempotency_key)`），之后才执行 `challenges.verify()` 和 `ledger.admit()`。
     - 当发生可重试错误（如 `503 BOT_VERIFICATION_UNAVAILABLE`、`503 AI_CAPACITY_EXHAUSTED` 或 `429 USER_CONCURRENCY_LIMITED`）时，`prepare()` 的 `catch` 将该行更新为 `state='FAILED'`，`GlobalExceptionHandler` 返回 `HTTP 503/429` 且明确标记 **`retryable: true`、`Retry-After: 60`**。
     - 客户端按 `retryable: true` 语义用同一 `Idempotency-Key` 重试时，`begin()` 命中该 `FAILED` 行并返回 `replay=true`，`StreamDispatcher` 打开 `200 OK text/event-stream` 永久返回 `status {state: "FAILED", replay: true}` + `done`——请求从未被准入或执行，却被永久锁死 90 天。
  2. **客户端在 `delta` 阶段断线被误记为 `INTERNAL_ERROR` 且跳过 `gateway.cancel()`**：
     - FastAPI `/claim` 成功后立即发出 `event: status`，Java `AiGateway.call()`（line 179）回调 `progress.accept("Comparing menu options")`，触发 `StreamDispatcher.send()` 向浏览器写入 `delta`。
     - 若此时客户端已断开连接，`emitter.send()` 抛出 `IOException`，`StreamDispatcher.send()`（line 141）包装为 `IllegalStateException` 抛回 `AiGateway.call()` -> `RecommendationService.execute()`。
     - `execute()` 在 line 98 捕获 `RuntimeException`，将请求以 `errorCode(IllegalStateException) = "INTERNAL_ERROR"` 落盘为 `state='FAILED', reconcile=1`，**且不调用 `gateway.cancel(job.id())`**。
     - 随后 `StreamDispatcher` 在 line 104 再次写入失败进入 `cancel.run()` -> `service.cancel()`，因数据库状态已是 `FAILED`，`ledger.close()` 返回 `false`，`gateway.cancel(id)` **最终被跳过**，无法及时通知 FastAPI 中止下游推理。
  3. **心跳线程池同步执行阻塞取消 & 未取消定时任务**：
     - `StreamDispatcher` 使用仅 2 线程的 `ScheduledThreadPoolExecutor` 发送 15 秒心跳（lines 25-27, 54-65）。心跳发送遇 `IOException` 时在心跳线程内**同步**调用 `cancel.run()`（含 MySQL 读写 + 串行 HTTP `POST .../cancel` 至最多 5 个 AI 实例，单实例超时 5 秒），且未在 `catch` 中取消自身的 `ScheduledFuture`。2 个断连流遇慢节点即可阻塞全部心跳线程，影响其他正常 SSE 流保活。
  4. **SSE 超时 `AsyncRequestTimeoutException` 被误映射为 `503 VALIDATION_ERROR`**：
     - 当 `SseEmitter(90000L)` 超时触发 Spring `AsyncRequestTimeoutException`（实现了 `ErrorResponse`，状态码 `503`）时，`GlobalExceptionHandler.java:37-45` 的 `switch (status)` 缺少 `503` 分支，落入 `default -> "VALIDATION_ERROR"`（`biz_code = A0100`），且尝试向已提交 `text/event-stream` 的响应写入 `application/json`，引发二次序列化异常。

- **修复建议**：
  1. 对 `admit()` 之前失败且从未准入（`claimed_at IS NULL AND turn_version IS NULL`）的可重试/校验异常，在 `prepare()` 的异常处理中删除该临时 `PENDING` 占位行（或在 `begin` 仅在无活跃/已完成行时复用，若需保留 60 秒尝试防刷计数可改用 Redis 计数或独立尝试表），避免 503/429 后相同 `Idempotency-Key` 永久卡死在 `FAILED`。
  2. 为 `StreamDispatcher.send()` 中的客户端断连定义专用受检/非受检异常（如 `ClientDisconnectedException`），`RecommendationService.execute()` 识别后按 `CANCELLED` 关单并显式调用 `gateway.cancel(job.id())`；或者令 `progress` 回调吞掉 `IOException` 并异步触发取消，不破坏 `execute()` 的终态语义。
  3. 将心跳回调与 `onTimeout`/`onError` 中的 `cancel.run()` 卸载到独立有界异步执行器（或虚拟线程），且心跳 `catch` 中立即取消本次 `ScheduledFuture`（使用 `AtomicReference<ScheduledFuture<?>>`）并通过 `AtomicBoolean` 保证同一 `job` 至多触发一次取消。
  4. 在 `GlobalExceptionHandler` 中显式处理 `AsyncRequestTimeoutException` 与 `AsyncRequestNotUsableException`（响应已提交时不再写 JSON Body，避免二次异常；未提交时将 `503` 映射为 `SERVICE_UNAVAILABLE`/`PROVIDER_TIMEOUT`，`413` 映射为 `REQUEST_TOO_LARGE`）。

- **可验证的 Regression Test**：
  - **`AdmissionTest.java`**：
    1. 新增 `retryableAdmissionCapacityErrorDoesNotPermanentlyBrickIdempotencyKey`：先占满全局并发槽位，用户以 `key=K1` 调用 `prepare()` 收到 `503 AI_CAPACITY_EXHAUSTED`；释放槽位后用同一 `key=K1`（及新 Turnstile token）重试，断言成功进入 `ADMITTED` 而非 `replay=true, state=FAILED`。
    2. 新增 `clientDisconnectDuringProgressCancelsUpstreamProvider`：Mock `AiGateway` 在 `call()` 中触发 `progress.accept(...)` 抛客户端断连异常，断言 `ai_request.state == "CANCELLED"`、`error_code == "CANCELLED"` 且 `gateway.cancel(job.id())` 被精确调用 1 次。
    3. 新增 `asyncTimeoutIsNotMappedToValidationError`：直接单测 `GlobalExceptionHandler.handle(new AsyncRequestTimeoutException())`，断言 `code != "VALIDATION_ERROR"`（应为 `PROVIDER_TIMEOUT` 或 `SERVICE_UNAVAILABLE`）。

---

### CR-07 [P1 / High] `claim` 阶段 `DATA_CHANGED` 语义丢失，且硬编码 `6000/1000` Token 上限在真实账单超限时同时阻断自动结算与人工核账

- **定位**：
  - `services/ai-service/app/server.py:147-149, 192-193`（`admit`, `stream`）
  - `services/business-api/llm-infrastructure/src/main/java/com/largelunch/infra/recommendation/AiGateway.java:158-160`（`call`）
  - `services/ai-service/app/contracts.py:8-9, 83-85`（`Usage`）
  - `services/ai-service/app/providers.py:163-166`（`OpenAIProvider.infer`）
  - `services/business-api/llm-infrastructure/src/main/java/com/largelunch/infra/recommendation/AdmissionLedger.java:291-292`（`settle`）
  - `services/business-api/src/main/resources/db/migration/V8__audit_manual_reconciliation.sql:12`（`ai_reconciliation` CHECK）

- **证据与具体业务场景**：
  1. **Claim 阶段 `DATA_CHANGED` 降级为 `AI_TEMPORARILY_UNAVAILABLE`**：
     - 若目录版本（`catalog_revision`）或来源授权在 `admit()` 与 FastAPI `/claim` 之间变更，Java `/internal/v1/ai-requests/{id}/claim` 返回 `409` 且 JSON `code = "DATA_CHANGED"`（`AdmissionLedger.java:265`）。
     - `server.py:147-149` 仅读取 HTTP 状态码，将其统一转抛为 `HTTPException(409, "DISPATCH_REJECTED")`（丢弃 `DATA_CHANGED`）。
     - Java `AiGateway.java:158-160` 仅特殊处理 `422`，其余非 2xx 全部转为 `503 AI_TEMPORARILY_UNAVAILABLE`！
     - **业务影响**：前端收到 SSE `error {code: "AI_TEMPORARILY_UNAVAILABLE"}` 而非 `docs/recommendation-api.md:29` 约定的 `DATA_CHANGED`，无法提示用户刷新菜单（`AdmissionTest:171-180` 因绕过 `server.py` 与 `AiGateway` 直接调 `ledger.claim()` 而漏检）。
  2. **硬编码 `6000/1000` 上限阻断真实超额账单的自动结算与人工核账**：
     - `contracts.py:83-85` 对实际回报的 `Usage` 强加 `inputTokens <= 6000`、`outputTokens <= 1000`；`AdmissionLedger.settle():292` 拒绝 `input > 6000 || output > 1000`；`V8:12` 也在数据库 `ai_reconciliation` 表上固化了 `CHECK (input_tokens BETWEEN 0 AND 6000 AND output_tokens BETWEEN 0 AND 1000)`。
     - 当 `OpenAIProvider.infer()` 收到真实 OpenAI 响应，若因 OpenAI 内部 `strict: true` JSON Schema 语法注入额外 Token 导致临界请求 `prompt_tokens > 6000`（超出 `providers.py:82` 的 256 字节余量），或上游返回 `completion_tokens > 1000`，`Usage(...)` 在 `/usage` 回调前即抛出 Pydantic `ValidationError`（被 `server.py:192` 吞为 `INVALID_MODEL_OUTPUT`），使请求以 `reconcile = 1` 锁死用户槽位。
     - 随后管理员拿到真实 OpenAI 账单调用 `POST /api/v1/admin/ai-requests/{id}/reconcile` 提交真实 `inputTokens`（如 `6120`）时，**被 `AdmissionLedger.settle()` 与 V8 `CHECK` 双重拒绝**——在遵循规范“禁止伪造/填零账单”的前提下，系统无法合法完成核账解锁。

- **修复建议**：
  1. 在 `server.py` 的 `callback()` 返回 `(status_code, error_code)`；`admit()` 将 Java 的业务 `code`（如 `DATA_CHANGED`、`SESSION_REVOKED`、`SOURCE_NOT_PERMITTED`）以稳定 JSON `{"code": ...}` 原样透传给 Java；`AiGateway.java:158-160` 解析非 2xx 响应体中的 `code`，将 `409 DATA_CHANGED` 还原为 `BizException(409, "DATA_CHANGED", ...)`、`403 SOURCE_NOT_PERMITTED` 还原为 `403`。
  2. 将“预留估算上界（6,000 / 1,000）”与“实际账单结算校验上限”解耦：`Usage`、`AdmissionLedger.settle()` 与前向迁移 V11 放宽 `ai_reconciliation` 的 `CHECK` 上限至合理防错天花板（如 `input_tokens <= 100000`、`output_tokens <= 16000`），同时当实际用量超过 `reserved_tokens` 时记录告警日志/指标以便追踪预算偏差。

- **可验证的 Regression Test**：
  - **Python (`test_service.py`)**：
    1. 新增 `test_claim_data_changed_code_is_preserved`：模拟 `/claim` 返回 `409 {"code": "DATA_CHANGED"}`，断言 FastAPI 返回 `409` 且响应 JSON 包含 `code == "DATA_CHANGED"`。
    2. 新增 `test_usage_above_reservation_estimate_is_still_reported`：模拟 OpenAI 返回 `prompt_tokens=6150, completion_tokens=40`，断言 `/usage` 回调仍被正常发送而非因 `ValidationError` 丢失账单。
  - **Java (`AdmissionTest.java`)**：新增 `manualReconciliationAcceptsActualReceiptExceedingReservationEstimate`，验证管理员可按真实 `inputTokens=6150` 成功完成核账并释放槽位。

---

### CR-08 [P2 / Medium] 生产默认配置与传输/代理安全缺口

- **定位**：
  - `services/ai-service/app/contracts.py:19, 34-51`（`Settings`）
  - `services/business-api/llm-bootstrap/src/main/resources/application.yml:9, 51-53`
  - `services/business-api/llm-bootstrap/src/main/java/com/largelunch/SchemaMigration.java:10-23`（`run`）
  - `services/business-api/llm-interfaces/src/main/java/com/largelunch/interfaces/auth/AuthController.java:64, 83`

- **证据与具体业务场景**：
  1. **`ai-service` 默认运行在 `"local"` 且缺少生产凭证守卫**：
     - 与 Java `application.yml:5`（`spring.profiles.active: ${APP_ENV:prod}`）安全默认相反，`contracts.py:19` 将 `app_env` 默认设为 `"local"`。若生产部署漏配 `APP_ENV=prod`，FastAPI 会静默暴露 `/internal/v1/openapi.json` 并允许启用 `AI_MOCK_BARRIER` / `AI_MOCK_DELAY_MS`。
     - `Settings.credentials()`（lines 39-46）未像 Java `AuthSettings.safe()` 那样在非 `local`/`ci` 环境拒绝 `local-`、`CHANGE_ME` 前缀令牌；且 `bool(SecretStr("   "))` 为 `True`，全空白 `OPENAI_API_KEY` 可以通过启动校验并在运行时才失败。
  2. **反向代理场景缺失 `forward-headers-strategy` 配置**：
     - `AuthController.send()`（line 64）与 `login()`（line 83）直接使用 `request.getRemoteAddr()` 作为 IP 限流键（发码 30 次/小时、登录 20 次/15 分钟），但 `application.yml` 未声明 `server.forward-headers-strategy` 与可信代理网段（`server.tomcat.remoteip.internal-proxies`）。容器 `Dockerfile` 默认监听 `0.0.0.0:8080` 置于反代之后；若部署层未额外覆盖，全站用户将共享反代 IP，仅需 20 次全站失败登录或 30 次发码即会触发全站级登录/发码拒绝服务。
  3. **MySQL 传输安全与 `SchemaMigration` 参数漂移**：
     - `application.yml:9` 对默认（`prod`）profile 硬编码了 `allowPublicKeyRetrieval=true` 且未强制 `sslMode=REQUIRED/VERIFY_CA`；若 MySQL 跨主机网络部署，MySQL Connector/J 默认 `sslMode=PREFERRED` 叠加 `allowPublicKeyRetrieval=true` 允许中间人降级 TLS 并窃取 `caching_sha2_password` 凭据。
     - `SchemaMigration.java:17` 硬编码 JDBC URL（`?connectionTimeZone=UTC&forceConnectionTimeZoneToSession=true`），既未透传 `characterEncoding=utf8`，也未支持 `DB_SSL_MODE` 或自定义参数，与运行期数据源配置不一致。

- **修复建议**：
  1. 将 `contracts.py:19` 的默认 `app_env` 改为 `"prod"`；在 `Settings.credentials()` 中对非 `("local", "ci")` 环境拒绝 `local-`/`CHANGE_ME` 令牌，并校验 `openai_api_key.get_secret_value().strip()` 非空且无空白字符。
  2. 在 `application.yml` 中显式声明 `server.forward-headers-strategy: ${FORWARD_HEADERS_STRATEGY:none}` 与 `server.tomcat.remoteip.internal-proxies: ${TRUSTED_PROXY_REGEX:...}`，并在部署模板与文档中要求反代场景显式配置可信代理 CIDR。
  3. 将 `allowPublicKeyRetrieval=true` 仅保留在 `application-local.yml`（本地容器环境）；在 `application.yml` 与 `SchemaMigration.java` 中统一通过 `DB_SSL_MODE`（生产默认 `REQUIRED` 或 `VERIFY_CA`）构造一致的 JDBC URL，并补充 `characterEncoding=utf8`。

- **可验证的 Regression Test**：
  - **Python (`test_service.py`)**：在 `test_configuration_guards` 中补充断言：(a) `Settings(java_to_ai_token=INBOUND, ai_to_java_token=OUTBOUND).app_env == "prod"`；(b) `app_env="prod"` 下 `local-...` 令牌或 `openai_api_key="   "` 抛出 `ValidationError`。
  - **Java (`AuthFlowTest.java`)**：新增测试验证配置 `server.forward-headers-strategy=native` 时来自受信代理的 `X-Forwarded-For` 按独立客户端 IP 隔离限流计数，未配置受信代理时忽略伪造 `X-Forwarded-For`。

---

### CR-09 [P2 / Medium] 中文消息长度校验在 Java 与 Python 间失配，合法中文输入在消耗 Turnstile 与会话版本后才被 422 拒单

- **定位**：
  - `services/business-api/llm-domain/src/main/java/com/largelunch/domain/recommendation/Turn.java:33`
  - `services/business-api/llm-application/src/main/java/com/largelunch/app/recommendation/RecommendationService.java:46-50`（`prepare`）
  - `services/ai-service/app/providers.py:82-90`（`prepare`）
  - `services/ai-service/app/server.py:141-144`（`admit`）

- **证据与具体业务场景**：
  1. `docs/recommendation-api.md:22` 与 `Turn.java:33` 均声明用户消息最长 2,000 Unicode code points。
  2. `providers.py:82-90` 按序列化后整个请求体的 UTF-8 字节数 `+ 256 <= 6000` 校验（`INPUT_LIMIT = 6000`）。由于每个汉字占 3 个 UTF-8 字节，一条合法的 1,700 字中文消息（5,100 字节）加上两段系统 Prompt、JSON Schema（约 930 字节）、1 个候选与 256 字节余量即超过 6,000 字节（`test_service.py:156` 已验证 `"午餐" * 1000` 触发 422）。
  3. **业务影响**：Java `Turn` 校验通过 -> `RecommendationService.prepare()` 消耗用户的单次 Turnstile Token -> `ledger.admit()` **递增 `conversation.version`** 并建立 `200 OK` SSE 流 -> 发送到 FastAPI 后才在 `claim` 前收到 `422 INPUT_LIMIT_EXCEEDED`，最终转为 SSE `error: VALIDATION_ERROR`。用户不仅需要重新完成人机验证和重新拉取会话版本，且违背 `docs/recommendation-api.md:32`“输入校验错误在建立流前返回 HTTP 4xx JSON”的契约。

- **修复建议**：
  - 在 `Turn.java:33` 同步增加与 Python 输入预算一致的 UTF-8 字节上限校验（例如 `message.getBytes(StandardCharsets.UTF_8).length <= 4500`，为系统 Prompt、Schema 与候选留足确定性空间），并在 `docs/recommendation-api.md` 中写明该限制；确保超长中文消息在调用 Turnstile 与 `admit()` 之前即直接返回 HTTP `400 VALIDATION_ERROR`。

- **可验证的 Regression Test**：
  - **`AdmissionTest.java`**：新增 `longCjkMessageIsRejectedBeforeTurnstileAndAdmission`：传入 `"午餐".repeat(900)`（1,800 汉字，5,400 UTF-8 字节），断言 `new Turn(...)` 或 `POST /api/v1/recommendations/stream` 直接返回 HTTP `400 VALIDATION_ERROR`，且 `conversation.version` 保持 `0`、Turnstile Token 未被消费。

---

### CR-10 [P2 / Medium] 目录单资源路径 404/空结果语义不一致，且 `GlobalExceptionHandler` 对所有 429 一刀切返回 `retryable=true`

- **定位**：
  - `services/business-api/llm-interfaces/src/main/java/com/largelunch/interfaces/catalog/CatalogController.java:65-71`（`menu`）
  - `services/business-api/llm-application/src/main/java/com/largelunch/app/catalog/CatalogService.java:185-211`（`items`）
  - `services/business-api/llm-interfaces/src/main/java/com/largelunch/interfaces/common/GlobalExceptionHandler.java:62-63`（`handle`）

- **证据与具体业务场景**：
  1. `GET /api/v1/restaurants/does-not-exist/menu` 经 `CatalogController.menu()` 将 `restaurantId` 放入 `filters` 后调用 `service.items(params, null)`，即使门店根本不存在，仍返回 **`200 OK` + `items: [], emptyReason: "NO_MATCH"`**，与 `GET /api/v1/restaurants/does-not-exist` 返回 `404 NOT_FOUND` 不一致。
  2. 相反，`GET /api/v1/menu-items/{id}` 调用 `service.items(filters, dishId)` 时，line 190 写死 `if (result.isEmpty() && dishId != null) throw notFound();`。当 `demo-curry` 真实存在但请求带 `?allergens=peanut&allergenMode=STRICT` 或 `?maxPrice=1.00` 筛选无匹配时，接口抛出 **`404 NOT_FOUND`**，吞掉了 `STRICT_NO_VERIFIED_DATA` 与 `REQUIRED_OPTIONS_UNKNOWN` 业务原因，导致前端误判菜品已被下架。
  3. `GlobalExceptionHandler.java:62-63` 对所有 `status == 429 || status == 503` 统一写入 `Retry-After: 60` 且 `retryable = true`。对于 `USER_DAILY_QUOTA_EXCEEDED`（要到次日 UTC 00:00 才重置）与 `USER_CONCURRENCY_LIMITED`（取决于在途流何时结束），`retryable: true` + `Retry-After: 60` 会误导客户端无意义重试。

- **修复建议**：
  1. `CatalogController.menu()` 先验证门店在当前活动 release 中存在（无则抛出 `404 NOT_FOUND`），存在后再按条件返回菜单页（筛选为空时返回 `200` + `emptyReason`）。
  2. `CatalogService.items(filters, dishId)` 在 `result.isEmpty() && dishId != null` 时，仅当当前活动 release 中确实不存在该 `dishId` 时才返回 `404`；若菜品存在但被筛选条件过滤掉，返回 `200` 与精确 `emptyReason`。
  3. 为 `BizException` 增加显式 `retryable` 与可选 `retryAfterSeconds` 字段，使 `USER_DAILY_QUOTA_EXCEEDED` 返回 `retryable=false` 并按需返回至 UTC 次日零点的 `Retry-After`。

- **可验证的 Regression Test**：
  - **`CatalogSearchTest.java`**：断言 `GET /api/v1/restaurants/missing-venue/menu` 返回 `404`；断言 `GET /api/v1/menu-items/demo-curry?allergens=peanut&allergenMode=STRICT` 返回 `200` 且 `$.data.emptyReason == "STRICT_NO_VERIFIED_DATA"`，而 `GET /api/v1/menu-items/missing-dish` 返回 `404`。
  - **`AdmissionTest.java`**：断言触发 `USER_DAILY_QUOTA_EXCEEDED` 时 `ApiResult.retryable == false`。

---

### CR-11 [P2 / Medium] CI 迁移验证与启动测试滞后于 V9/V10 演进，且 `repo-hygiene` 遗漏 `scripts/`

- **定位**：
  - `.github/workflows/ci.yml:116`（`repo-hygiene`）、`:245-283`（`mysql-migrations`）
  - `services/business-api/llm-bootstrap/src/test/java/com/largelunch/StartupTest.java:16`
  - `CONTRIBUTING.md:125`

- **证据与具体业务场景**：
  1. `ci.yml` 的 `mysql-migrations` 作业虽会通过 `find ... | sort -V` 执行到 `V10`，但之后的校验逻辑仍停留在 V8：
     - `required_tables`（lines 257-266）缺失 V10 新增的 `facet_reverification_queue`；`table_count -ge 35`（line 247）未提升；
     - 未断言 V10 新增列 `facet_verification.source_release_id`、`facet_verification.content_fingerprint` 及外键 `fk_fv_source_release`；
     - 未断言 V9 关键的 `utf8mb4_0900_bin` 列级排序规则（line 253 仅检查 `TABLE_COLLATION NOT LIKE 'utf8mb4_%'`，即便 V9 未执行也会通过）。
  2. `StartupTest.java:16` 断言 `flyway_schema_history` 成功记录数 `>= 8`，即使 V9/V10 未打进可执行 JAR 也不会失败。
  3. `ci.yml:116` 的全仓库 Python 语法检查仅遍历 `("services", "tools")`，遗漏了 `scripts/`（含 `scripts/backend-e2e.py`），导致脚本语法错误要等到耗时的 `business-api-verify` 末尾构建完容器后才暴露。
  4. `CONTRIBUTING.md:125` 仍写“执行 `V1`–`V8` 迁移脚本”，与当前 `main`（含 V10）不一致。

- **修复建议**：
  1. 在 `ci.yml` 的 `mysql-migrations` 中：将 `facet_reverification_queue` 加入 `required_tables`、将表数下限提升至 `36`、查询 `information_schema.COLUMNS` 验证 V9 的 6 个目标列 `COLLATION_NAME = 'utf8mb4_0900_bin'` 以及 V10 的 2 个新列与外键。
  2. 将 `StartupTest.java:16` 升级为校验 `>= 10`（或显式断言 V9、V10 版本号均 `success = 1`）。
  3. 在 `ci.yml:116` 增加 `Path("scripts")`，并同步更新 `CONTRIBUTING.md:125`。

- **可验证的 Regression Test**：
  - 在本地/CI 执行 `mysql-migrations` 检查脚本与 `StartupTest`：若临时移除 V9 或 V10 文件，对应检查必须立刻失败。

---

### CR-12 [P3 / Low] 过期清理缺少批量 `LIMIT` 与多副本协调、`AI_CONTROL_URLS` 静默截断、及鱼类过敏原导入守卫未覆盖译名字段

- **定位**：
  - `services/business-api/llm-infrastructure/src/main/java/com/largelunch/infra/recommendation/AdmissionLedger.java:356-376`（`expire`）
  - `services/business-api/llm-infrastructure/src/main/java/com/largelunch/infra/recommendation/AiGateway.java:44-52`（constructor）
  - `services/business-api/llm-domain/src/main/java/com/largelunch/domain/catalog/CatalogValidation.java:171-177`（`offer`）

- **证据与具体业务场景**：
  1. `AdmissionLedger.expire()` 每 30 秒在所有 Java 副本上无协调并发执行，且单事务内的 `DELETE FROM conversation WHERE expires_at <= ...`（line 372）与 `DELETE FROM ai_request WHERE created_at < ... AND reconcile=0`（line 374）均无 `LIMIT`（对比 `AccountStore.pruneExpired()` 第 185 行使用了 `LIMIT 10000`）。当 30 天/90 天历史数据批量到期时可能引发长时间行锁竞争与多副本锁冲突。
  2. `AiGateway` 构造器对 `AI_CONTROL_URLS` 执行 `.limit(5)`（line 50）且未校验 URL Scheme/Host 合法性。当后续水平扩容超过 5 个 AI 副本时，第 6 个及之后的副本会被**静默丢弃**，取消请求永远无法送达。
  3. `CatalogValidation.offer()` lines 171-177 的鱼类过敏原防漏检正则仅扫描 `o.dishName() + " " + o.variantKey()`，未包含 `nameZh`、`nameEn` 与 `variantLabel`（如 `dishName="Chef Special"`、`nameZh="三文鱼刺身"` 时守卫不会触发）。

- **修复建议**：
  1. 为 `AdmissionLedger.expire()` 的清理语句拆分短事务并加 `LIMIT 1000` 循环清理，同时用 MySQL `GET_LOCK('llm_ai_expire', 0)` 避免多副本同时争抢同一批清理行。
  2. `AiGateway` 构造器改为对非合法 `http/https` origin 或超过允许上限的 `AI_CONTROL_URLS` 快速失败（`IllegalStateException`），替代静默 `.limit(5)`。
  3. `CatalogValidation.offer()` 将 `nameZh`、`nameEn`、`variantLabel` 一并纳入 `fishCheckText`。

- **可验证的 Regression Test**：
  - **`CatalogSearchTest.java`**：构造 `dishName="House Special"`、`nameZh="三文鱼刺身"`、`allergen_fish="UNKNOWN"` 的 `Offer`，断言 `CatalogValidation.offer()` 抛出 `BizException(400, "VALIDATION_ERROR")`。
  - **`AdmissionTest.java`**：单测 `AiGateway` 构造器在传入非法 URL 或超过上限的 `AI_CONTROL_URLS` 时抛出 `IllegalStateException`。

---

## 4. 分域核查矩阵与测试缺口汇总（Audit Coverage & Test Gaps）

### 4.1 核查域覆盖结论

| 核查域 | 做得好的点（已核实） | 本次检出的关键问题 |
| --- | --- | --- |
| **认证与会话** | BCrypt cost 11 + 防枚举 `dummyHash`；Redis Lua 原子发码/校验/登录滑窗；Refresh Cookie `HttpOnly` + `SameSite=Lax` + `Origin`/`Referer` 校验 + Family 重放吊销；Redis 故障时私人读写自动回源 MySQL | CR-03（CORS 过滤器顺序）、CR-04（正常轮换中断在途 AI）、CR-08（反代 `getRemoteAddr()`） |
| **目录与来源授权** | 双源（`GOOGLE_MAPS` + `UBER_EATS`）显式授权 + 过期即失效 + `UNKNOWN` 默认关；V5 `MEMBER_ONLY`/`UNKNOWN` 价格条件阻断进入预算；V9 `utf8mb4_0900_bin` 消除大小写/重音碰撞；Caffeine/Redis 仅缓存按 revision 隔离的公开门店资料且每次回查 MySQL 权限 | CR-02（`STRICT` 漏蛋白 / AI `diet` 采信自动挖掘）、CR-10（404 vs 空结果语义不一致）、CR-12（鱼类守卫漏 `nameZh`） |
| **V10 核实继承** | 明确阻断合成 `demo` 向真实 release 继承；记录 `source_release_id` 溯源与 `content_fingerprint`；文本变化/风险升级/新冲突自动入队且人工复核后自动 `RESOLVED`；回滚可恢复历史版本核实 | CR-05（指纹漏 `restaurantId`、跨维度矛盾与 `OPTION_AVAILABLE` 漏检、全局锁下 N+1、`queue()` 误加 `FOR UPDATE`、冲突行永不消退） |
| **推荐生命周期 / 并发 / 额度** | MySQL `admission_gate` 串行预留 + `READ COMMITTED` 无计数器漂移；单次 `claim` 门禁；`NO_CANDIDATES` 不扣额度不调模型；跨 UTC 午夜保留原 `bucket_date`；Java 复核模型选中 ID/数量/价格/版本 | CR-01（`reconcile=1` 锁死全局并发槽位）、CR-04（refresh 轮换导致 `complete` 失败）、CR-06（预检失败锁死 `Idempotency-Key`）、CR-07（6000/1000 阻断超额核账）、CR-12（无 `LIMIT` 清理） |
| **SSE 流式协议** | 递增 `seq`、15s 心跳注释、双端 `Cache-Control: private, no-store`、FastAPI `X-Accel-Buffering: no`、不向客户端转发未校验的半截 JSON | CR-06（`delta` 断连被吞为 `INTERNAL_ERROR` 且漏 cancel、2 线程心跳池阻塞、`AsyncRequestTimeoutException` 误报 `VALIDATION_ERROR`）、CR-03（413 缺 CORS 头） |
| **AI 服务边界** | Python 零数据库/Redis/JWT 凭证；双向独立 Token 常量时间比对；`extra="forbid"` + `strict=True` 契约；`overview` 不转发私人历史；输出仅限 ordinal + reason code，防幻觉注入与提示词越权；失败不静默重试不换模型 | CR-01（未计费 429/`ConnectError` 未报零用量）、CR-07（吞掉 `DATA_CHANGED` 与 `Usage` 上限过紧）、CR-08（`app_env` 默认 `"local"`）、CR-09（中文 2,000 字符 vs 6,000 字节失配） |
| **配置与 CI/CD** | Action SHA 固定；`deploy.yml` 强制要求同 SHA 的 `main` push CI 全绿并晋升经 2×2 验收的精确镜像 Digest；非 root 容器用户；本地/生产凭证隔离 | CR-08（`allowPublicKeyRetrieval=true` / `SchemaMigration` 参数漂移 / Python 默认 `local`）、CR-11（CI 与 `StartupTest` 未覆盖 V9/V10） |

### 4.2 系统性测试缺口清单（Test Gaps）

1. **`AuthFlowTest.java` 缺口**：
   - 未测跨域请求（带 `Origin` 头）在 `401`/`403`/`503`/`413` 下的 CORS 响应头（直接漏检 CR-03）。
   - 未测 `POST /api/v1/auth/email/verify`、`email_verified=false` 账号被拦截 `403 EMAIL_VERIFICATION_REQUIRED`、以及 `POST /api/v1/admin/users/{id}/disable`（含禁止自禁用及禁用后触发 `AccountRevoked` 取消在途 AI 请求）。
   - 未测 JWT 双密钥平滑轮换（`JWT_PREVIOUS_SECRET` / `JWT_PREVIOUS_KEY_ID`）。
   - 未测并发双线程使用同一 Refresh Cookie 触发竞态重放吊销，以及 `AuthSettings` 在非 `local` Profile 下的全部启动阻断规则。
2. **`CatalogSearchTest.java` / `CatalogReleaseTest.java` 缺口**：
   - 未测 `excludeProteins` + `allergenMode=STRICT` 及 AI `candidates()` + `diet`（直接漏检 CR-02）。
   - 未测 V10 三跳继承（`v1 -> v2 -> v3` 保持 `source_release_id=v1`）、多渠道合并规格（Google Maps + Uber Eats 同 variant）、`withdraw` 后再发布、`dish_id` 跨门店迁移与跨维度风险矛盾（直接漏检 CR-05）。
   - 未测完整管理端 RBAC 矩阵（当前仅有 2 个 `@WithMockUser(roles="OPERATOR")` 负向用例，未覆盖 `REVIEWER` / `PUBLISHER` / `ROLE_USER` 跨权访问全部 `/api/v1/admin/**` 接口）。
   - 未测来源授权 `expires_at` 自然过期（未递增 `catalog_revision`）时对只读接口、分页游标及 `claim()`/`complete()` 的阻断。
3. **`AdmissionTest.java` 与 `scripts/backend-e2e.py` 缺口**：
   - Maven `verify` 阶段 **零 HTTP/SSE 集成测试**覆盖 `RecommendationController.stream()`、`StreamDispatcher`、`CallbackController`、`ReconciliationController` 与 `AiGateway`（仅靠 `backend-e2e.py` 跑通 happy path 与部分终端态）。
   - 未测 `task=overview` 端到端链路（`ai_overview` action、必填 `restaurantId`、空 `history`）。
   - 未测 `AI_REQUESTS_PER_USER_PER_MINUTE`（5/min）、`AI_REQUESTS_PER_USER_PER_DAY`（20/day）、`AI_TOKENS_GLOBAL_PER_DAY`（100,000/day）三类限额边界。
   - 未测“在途推荐期间正常 refresh Token”、“5 个 `reconcile=1` 跨用户隔离”、“客户端 SSE 断连取消上游”、“`claim` 前 `DATA_CHANGED` 经由 FastAPI 透传”以及“1,700 字中文输入”。
4. **`services/ai-service/tests/test_service.py` 缺口**：
   - 未测 OpenAI 非 2xx HTTP 响应（`400/401/429/500/503`）与 `httpx.ConnectError` 的错误处理与 usage 上报行为。
   - 未测 `prompt_tokens > 6000` / `completion_tokens > 1000` 或畸形 `usage` JSON 场景。
   - 未测 15 秒 SSE 心跳发送与客户端中途断开连接时的任务取消和 `active` 槽位回收。
   - 未测 `Settings()` 默认 `app_env` 及生产环境弱密钥/空白 `OPENAI_API_KEY` 拒绝。

---

## 5. 建议修复优先级（Recommended Remediation Roadmap）

1. **第一批（上线阻断 / P0）**：优先修复 **CR-01**（隔离全局并发槽位与 `reconcile=1`、区分未计费 HTTP 错误）与 **CR-02**（补齐 `STRICT` 蛋白与 AI `diet` 的人工核实强制约束），同步补齐对应回归测试。
2. **第二批（核心链路与数据安全 / P1）**：依次修复 **CR-03**（CORS Filter 顺序）、**CR-04**（同 family 正常轮换兼容在途推荐）、**CR-05**（V10 指纹/跨维度矛盾/批量继承/只读队列去写锁）、**CR-06**（预检失败不锁 `Idempotency-Key` + SSE 断连取消与超时异常映射）与 **CR-07**（透传 `DATA_CHANGED` + 放宽真实账单核账上限）。
3. **第三批（生产加固与工程闭环 / P2–P3）**：落实 **CR-08** ~ **CR-12**，收紧默认生产配置、同步中文长度限制与目录 404 语义、升级 CI 对 V9/V10 的自动化验收。
