# Large-Lunch-Model：数据挖掘 V4 复核与后端开发提案

- **文档版本**：v0.1（提案，待确认）
- **日期**：2026-12-12（Australia/Sydney）
- **作者**：Opus（基于本地仓库 `03622be` 与 `data/annotated/large_lunch_annotated.sqlite` 实测）
- **上位规范**：[技术栈与架构要求](../../../tech-stack-requirements.md)、[Sprint 1 MVP 与 User Stories](../../01-requirements/sprint-1-mvp-and-user-stories.md)、[数据要求](../../01-requirements/data-requirements.md)、[数据挖掘与忌口过敏原增强规范（V4）](../../03-specs/data/data-mining-enrichment-spec.md)、[Opus 数据挖掘评审版](../data-mining/data-mining-enrichment-design-opus.md)
- **范围**：第 1 部分复核已完成的 V4 数据挖掘；第 2 部分给出 Spring Boot 业务后端（及与 FastAPI AI 服务对接）的落地方案、顺序与待决事项。

---

# 第 1 部分：V4 数据挖掘复核

## 1.1 结论摘要

V4 的骨架是对的：Phase 0 的价格口径修复、规格级 `(dish_id, variant_key)` 投影、证据窄表 + 可重建宽表、Tier 3 合规门禁都已按评审意见落地，并且我在实库上复核了大部分数字。**但有 4 个问题需要在后端读取这批数据之前修掉**，其中 1 个是过敏原安全问题，1 个是验收证据本身不成立：

| 级别 | 问题 | 影响 |
| --- | --- | --- |
| **P0** | 鱼类过敏原漏标：刺身/寿司/三文鱼等 35 个规格 `allergen_fish ≠ PRESENT/LIKELY` | 鱼过敏用户用 `EXCLUDE_PRESENT` 排除时，刺身拼盘仍会出现在结果里 |
| **P0** | 300 菜金标集不独立，95.36% / 96.92% 不能作为验收证据 | 上一条漏标没被金标集发现，说明指标虚高 |
| **P0** | `has_human_verified` 是"整个规格任一属性被人审过"，`STRICT` 却拿它当"该过敏原已人审" | 今后人审了蛋白，AUTO 推断的 `peanut = CONFIRMED_ABSENT` 会被当成已核实放行 |
| **P0** | Flyway V4 只建结构，不含语义：`price_condition` 默认 `STANDARD`，`v_strict_budget_candidates` 只存在于 SQLite | MySQL 上任何没经过 Phase 0 的新行（例如会员价）都会默认成标准价进入预算 |
| P1 | "Before 4pm" 午市价被整体归为 `PROMO` 排除，连 `AFTER_4PM` 规格也被一起排除 | 午餐产品恰好丢掉了最相关的午市价 |
| P1 | Sundeck 的 `GUEST` 价被当作条件价排除 | 非会员学生实际支付的就是 GUEST 价，门店预算档变成 `UNKNOWN` |
| P1 | 明确标 `(VG)` 的植物肉/植物芝士菜被 Guard 判为 `cert_vegan = CONFIRMED_ABSENT` | 素食用户丢失最该看到的菜（安全方向，但体验差） |
| P1 | 名称内含多选项的菜（`炒拉面（素/鸡/牛/鸭）`）整道判 `cert_vegetarian = CONFIRMED_ABSENT` | 应为 `OPTION_AVAILABLE` 或拆规格 |
| P2 | Uber Eats 价格 `freshness_state = 'FRESH'` 是写死的静态值 | 数据放几周后仍显示 FRESH；应在查询时按 `observed_at` 计算 |
| P2 | `prices.delivery_fee` 已"废弃"但值仍在；`v_strict_budget_candidates` 只暴露部分 facet 列 | 后端若直接用这个 view 或误映射字段会出错 |

另：我所在的执行环境里没有 `pytest` 且无法联网安装，**没能重跑 64 项单测**，以下结论全部来自直接 SQL 查询实库和阅读代码。

## 1.2 已核实正确的部分

| 检查项 | 实测 |
| --- | --- |
| P0-4 整数分镜像 | 8,362 条非空价格全部有 `base_price_cents`，0 条缺失；SQLite 中 `base_price` 确为 TEXT，分列确实是必要的 |
| P0-2 配送费迁出 | 48 家 UE 门店各只有 1 个 `delivery_fee` 值，48 条 `channel_fee_observation` 一一对应，无 `INSERT OR REPLACE` 覆盖风险 |
| P0-3 条件价 | `MEMBER_ONLY 84 / GUEST 107` 全部在 Sundeck；`PROMO 3` 全部在 Zhou Mum Cafe；无误伤其他门店 |
| 规格级投影 | 9,113 个价格规格 − 18 个占位 = 9,095，与 `dish_filter_facets` 行数一致；非占位价格行 0 条缺 facet |
| `Yellow curry` 多蛋白 | BEEF / CHICKEN / CRISPY_PORK_BELLY / PRAWNS 各自只标对应蛋白，正确隔离 |
| 交叉不变量 | 无麸质认证但含麸质 0；素食认证但含肉 0；清真认证且含酒精 0；纯素但非素食 0 |
| 合规门禁 | `item_attribute_evidence` 无 `LLM_INFERRED`，`mining_run.llm_model` 为 NULL |
| 人审状态 | `has_human_verified` 全库 0 → Sprint 1 的 `STRICT` 必然返回空集，与规范 §6.2 的预期一致 |

## 1.3 问题详情与修复建议

### P0-A 鱼类 / 海鲜过敏原漏标

实测：
- 名称含 sashimi / salmon / tuna / fish 但 `allergen_fish` 不是 PRESENT/LIKELY 的规格：**35 个**（例：`Sashimi Twelve`、`Assorted Sushi and Sashimi`、`Mixed Sashimi Ceviche`、`Salmone Pasta`）。
- `protein_seafood = PRESENT` 但 fish / crustacea / mollusc **三列全是 UNKNOWN** 的规格：**29 个**（例：`68. Fresh Chilli & Basil [MIXED_SEAFOOD]`）。

原因：`rules/allergens_and_proteins.yaml` 中 `protein_seafood` 的词典包含 `sashimi|chirashi|刺身`，但 `allergen_fish` 的词典没有；且没有"海鲜蛋白 → 海鲜过敏原"的兜底规则。

修复：
1. `allergen_fish` 词典补 `sashimi|chirashi|nigiri|刺身|三文鱼|金枪鱼|鳗鱼` 等（注意 `inari`、`kappa`、`avocado roll` 不含鱼）。
2. Reducer 增加兜底：`protein_seafood ∈ {PRESENT, LIKELY_PRESENT}` 且三类海鲜过敏原都为 UNKNOWN 时，三列都置 `LIKELY_PRESENT`（`mixed seafood` 本来就该三者都算）。
3. `test_live_db_invariants.py` 加不变量：`protein_seafood = PRESENT ⇒ fish/crustacea/mollusc 至少一列 ≠ UNKNOWN`。

### P0-B 金标集不独立

证据：
- `gold_sample_300_raw.json` 写入于 09:29:54，**样本中直接带了模型当前预测值**（所有 protein_* / allergen_* 列）；
- 管线在 09:32:11 又重跑了一次（规则在采样后仍在改）；
- `gold_set_300.json` 写入于 09:32:52，与采样间隔 3 分钟，标注 300 规格 × 12 过敏原 + 6 蛋白 + 辣度 + 份量；
- 文件内无标注人、标注时间、是否盲标等来源字段；
- 300 条中 **280 条的蛋白集合与采样时展示的预测值完全一致**；
- 上面的刺身漏标在金标集中没有出现。

结论：这批"金标"更像是对预测的确认，而不是独立人工标注。规范 §5 中的 Precision/Recall 不能作为验收依据。另外，如果这些金标是由 AI 助手读取爬取的菜单文本生成的，那也和"`llm_processing_allowed = UNKNOWN` → 0 次 LLM 处理"的门禁说法不一致，需要说清楚。

修复：
1. 采样脚本输出**不含预测列**的盲标文件；
2. 金标 JSON 增加 `annotator`、`annotated_at`、`blind = true`、`guideline_version`；
3. 至少由人工标注其中过敏原相关字段（可以先 100 条，按风险分层：海鲜、坚果、麸质优先）；
4. 在规范里把当前数字改为"自检一致率"，不称为 Precision/Recall。

### P0-C `has_human_verified` 粒度错误

`reduce.py` 中：

```python
has_human = int(any(r.get("review_state") == "HUMAN_VERIFIED"
                    for ak in (*PEAL_ALLERGENS, *CERT_KEYS, *PROTEIN_KEYS)
                    for r in ev_by_variant_attr.get((tid, ak), [])))
```

这是"该规格任一属性有人审"。规范 §6.1 的 STRICT 写法是 `has_human_verified = 1 AND allergen_peanut = 'CONFIRMED_ABSENT'`，组合起来会出现：人工只核了 `protein_chicken`，但 `allergen_peanut = CONFIRMED_ABSENT` 来自 AUTO 的菜单标签，也会被 STRICT 放行。

修复（后端 V5 一并做，见 §2.4）：新增按属性的核实表 `facet_verification(dish_id, variant_key, attr_key, verified_value, …)`，STRICT 只认"该属性本身已核实且值相符"。宽表里的 `has_human_verified` 保留为展示用标记，后端不得用于 STRICT 判定。

### P0-D Flyway V4 与 SQLite 实现语义不一致

- `prices.price_condition ... DEFAULT 'STANDARD'`：在 MySQL 上，任何未经 Phase 0 的插入都会默认是标准价。条件价识别失败时应是 `UNKNOWN`，并且不进入预算。
- `v_strict_budget_candidates` 只在 `migrate.py` 的 SQLite DDL 里，不在 Flyway V4。
- SQLite 的 `migrate.py` checksum 只覆盖 SQLite DDL 字符串，不覆盖 MySQL 文件，也不覆盖 view；两边漂移检测不到。

修复：V5 中把默认值改为 `UNKNOWN` 并加 `CHECK` 约束（见 §2.4），view 不再作为后端读取入口（后端用 MyBatis XML 显式写 SQL），导入工具负责跑一致性校验。

### P1 价格条件与饮食标签的产品口径问题

| 案例 | 现状 | 建议 |
| --- | --- | --- |
| Zhou Mum Cafe `周媽拼盤飯 - Before 4pm` | `BEFORE_4PM` 与 `AFTER_4PM` 都被标 `PROMO`（因为菜名里含 "Before 4pm"），整道菜不进预算 | 新增 `price_condition = 'TIME_WINDOW'`，配 `valid_from_minute / valid_to_minute`；午餐时段查询时它就是标准价 |
| Sundeck `GUEST` 价 | 当作条件价排除，预算档 `UNKNOWN` | 俱乐部场景下 GUEST 就是公开价；建议 `GUEST → STANDARD`，详情页注明"非会员价，需在前台登记入场"；`MEMBER_ONLY` 继续排除 |
| `Vegan Peri Beef Pizza (VG)`、`Vegan Cheesy Garlic Bread`、`VEGAN SCHNITZEL BURGER · V · VG` 共 8 个规格 | Guard 用 "beef / cheese / schnitzel" 覆盖了菜单 `vegan` 标签 → `cert_vegan = CONFIRMED_ABSENT`，`has_conflict = 1` | `meat_mock` 词典已经能识别 `vegan beef`，但 Guard 没有先跑这个否定；应在 Guard 前先剔除被 `meat_mock` / `vegan cheese` 修饰的词，然后保留 `CONFIRMED_PRESENT`（仍可留冲突标记等人审） |
| `Vegan Meat Dumpling`、`TOFU ROLL` 等 4 个 | vegan 认证但 `allergen_egg = LIKELY_PRESENT`（来自饺子皮先验），没标冲突 | 显式 vegan 标签应压过 `CUISINE_PRIOR` 的蛋/奶推断，或至少置 `has_conflict = 1` |
| `炒拉面（素/鸡/牛/鸭）`、`酱油炒饭（素/牛/鸡/海鲜）` | 单个 REGULAR 规格，`cert_vegetarian = CONFIRMED_ABSENT` | 名称中的 `(A/B/C)` 选项拆成虚拟规格；拆不出来时置 `OPTION_AVAILABLE` |

### P2 其他

- `freshness_state`：后端按 `observed_at` + 渠道 TTL（建议 UE 7 天、菜单照片永远 `UNKNOWN`）在查询时计算，不读存储值。
- `prices.delivery_fee` / `delivery_ubereats.delivery_fee`：V5 中置 NULL 或 DROP，避免误用。
- `wilson_score` 在 SQLite 里是 TEXT（0.204–0.9589），导入 MySQL 时转 `DECIMAL(5,4)`，排序时不能按字符串比较。
- 选项数据缺失：`ZERO_REQUIRES_OPTIONS` 有 20 行，但标注库里没有 option group / option 价格数据。按上位规范，这些菜不能作为"预算内"结果，后端须直接排除并给原因码 `REQUIRED_OPTIONS_UNKNOWN`。

---

# 第 2 部分：后端开发提案

## 2.1 现状与核心判断

| 现状 | 对后端的含义 |
| --- | --- |
| `services/business-api/` 只有 4 个 Flyway SQL，没有 Java 代码 | 从 bootstrap 开始 |
| 可用数据在 V3 投影表 + V4 增强表（99 店 / 8,160 菜 / 9,953 价格 / 9,095 规格） | 这是唯一已清洗、已增强、可直接查询的数据 |
| V1 规范层（Offer / OfferVersion / MenuSnapshot）映射覆盖率只有 53% / 46%，没有任何审核记录 | 按上位规范走"逐条 draft → review → publish"在 Sprint 1 跑不起来 |
| 所有数据 `workflow_state = DRAFT`；所有 source `display_allowed / llm_processing_allowed = UNKNOWN` | 严格来说目前既不能公开展示，也不能送 LLM（见 §2.8 待决事项） |
| 前端还没开始（`apps/web/` 不存在） | 后端先给出稳定的只读目录 API 与 OpenAPI 契约，前端就能并行 |

**核心建议：Sprint 1 采用"V3+V4 投影作为只读模型 + 整批发布（Catalog Release）"的方式，V1 规范层的逐条审核发布推迟到 Sprint 2。**

理由：
1. 投影层已经做完了价格口径、规格级忌口、门店画像，后端只需"读 + 过滤 + 校验"；
2. 上位规范对"只读已发布数据、版本可追溯、cache 按 revision 失效"的要求，用"整批发布"同样能满足：每次挖掘产物作为一个不可变 release，审核通过后原子切换；
3. V1 的 Offer/Snapshot 模型对 AI 推荐的最终校验（`DATA_CHANGED`）仍然需要，但可以先用 `release_id + price_id + dish_id:variant_key` 代替 `offer_version_id`，接口字段名预留，后续平滑替换。

不建议的做法：后端直接读 SQLite，或者在 MySQL 上手工把 V3 行逐个改 `PUBLISHED`。前者违背技术栈约束，后者没有版本与回滚。

## 2.2 总体架构（Sprint 1 实际落地部分）

```mermaid
flowchart LR
    PIPE["Python 挖掘管线\nservices/enrichment"] -->|SQLite 产物| REL["tools/catalog-release\n导入 + 校验 CLI"]
    REL -->|写入 staging schema| STG[("MySQL: lunch_stage")]
    REL -->|"POST /api/v1/admin/catalog-releases/{id}/publish"| JAVA
    JAVA["Spring Boot Business API"] -->|原子 RENAME 切换| LIVE[("MySQL: lunch_live")]
    WEB["Next.js"] -->|"/api/v1/*"| JAVA
    JAVA --> REDIS[("Redis：验证码 / 撤销 / 目录缓存")]
    JAVA -->|"候选 + 允许字段"| AI["FastAPI AI 服务"]
    AI -->|"IDs + 理由"| JAVA
```

- Java 是唯一读写业务库的服务；Python 管线只产出文件，导入经 CLI + Java Admin API。
- `lunch_stage` 和 `lunch_live` 是同一 MySQL 实例内的两个 schema，结构一致（都由 Flyway 管理）。

## 2.3 Catalog Release：整批导入、校验、发布、回滚

### 流程

1. `tools/catalog-release import --sqlite data/annotated/large_lunch_annotated.sqlite`
   - 在 `lunch_stage` 上清空目录表并批量写入（`LOAD DATA` 或批量 INSERT），类型严格转换：价格 `DECIMAL(12,2)`、`wilson_score DECIMAL(5,4)`、时间 UTC；
   - 生成 `catalog_release` 行：`release_id`、`mining_run_id`、`input_snapshot_hash`、`rules_version`、`status = STAGED`。
2. `tools/catalog-release validate` 在 staging 上跑校验 SQL，结果写 `catalog_release_check`：
   - 行数与 SQLite 一致、外键完整、枚举值域合法；
   - 复用 `test_live_db_invariants.py` 的全部不变量 + 本提案新增的不变量（海鲜过敏原兜底、`price_condition ≠ UNKNOWN` 才进预算、`base_price_cents = base_price × 100`）；
   - 任一失败 → release 置 `REJECTED`，不允许发布。
3. Reviewer 看报告后调用 `POST /api/v1/admin/catalog-releases/{id}/publish`（`catalog:publish` 权限）：
   - Java 在一个语句内执行 `RENAME TABLE lunch_live.x TO lunch_prev.x, lunch_stage.x TO lunch_live.x, …`（MySQL 多表 RENAME 是原子的）；
   - 递增 `catalog_state.catalog_revision`，写 audit，release 置 `PUBLISHED`；
   - 重复发布同一 release 幂等返回。
4. 回滚：`POST /api/v1/admin/catalog-releases/{id}/rollback`，把 `lunch_prev` 换回来并递增 revision。

### 为什么不用 `release_id` 列

给每张目录表加 `release_id` 并在每个查询里过滤，会让所有索引和 SQL 都多一列，且旧 release 数据会持续膨胀。单 VPS、数据量万级的情况下，schema 交换更简单，回滚也只是一次 RENAME。

## 2.4 Flyway V5：后端上线前必须的 schema 调整

| 变更 | 目的 |
| --- | --- |
| `prices.price_condition` 默认值改为 `UNKNOWN`，`CHECK (price_condition IN ('STANDARD','TIME_WINDOW','MEMBER_ONLY','PROMO','UNKNOWN'))`；新增 `valid_from_minute SMALLINT NULL`、`valid_to_minute SMALLINT NULL` | 修 P0-D 与 Before 4pm；GUEST 并入 STANDARD 由管线处理 |
| `prices.delivery_fee`、`delivery_ubereats.delivery_fee` 置 NULL（Sprint 2 再 DROP） | 防误用 |
| 新表 `facet_verification(dish_id, variant_key, attr_key, verified_value, verified_by, verified_at, evidence_note, release_id)`，唯一键 `(dish_id, variant_key, attr_key)` | STRICT 只认按属性核实（修 P0-C）；人审结果独立于挖掘 release，换 release 时按 `(dish_id, variant_key)` 继承 |
| 新表 `restaurant_opening_window(restaurant_id, day_of_week, open_minute, close_minute)`，由管线从 `opening_hours_json` 展开（跨午夜拆成两段） | 支持"现在营业 / 午餐时段营业"的 SQL 过滤，Java 不再重复解析营业时间文本 |
| `restaurants` 新增 `location POINT SRID 4326 NOT NULL` + `SPATIAL INDEX` | 距离排序用 `ST_Distance_Sphere`；99 家店坐标齐全 |
| `dishes` 新增 `FULLTEXT(name_original, name_zh, name_en) WITH PARSER ngram` | 中英文菜名搜索（S1-US07 / US09） |
| 新表 `catalog_release`、`catalog_release_check`；`catalog_state` 增加 `catalog_revision BIGINT` | §2.3 的发布与缓存版本 |
| 新表 `source_policy(source_channel, display_allowed, llm_processing_allowed, decided_by, decided_at, note)` | V3 投影没有 source 外键，先按渠道（`UBER_EATS` / `GOOGLE_MAPS`）管控展示与 LLM 权限；Java 每次读取都检查 |

V6 再做认证相关表（`users`、`user_role`、`auth_session`、`security_audit`），V7 做会话与 AI（`conversation`、`chat_message`、`ai_request`、`admission_lease`、`quota_bucket`、`recommendation`），与上位规范 §3.1 的实体一一对应。

## 2.5 工程结构

单个 Maven 模块、按业务分包的 modular monolith（单人开发阶段多模块 Maven 只会增加构建成本，包边界 + ArchUnit 测试足够约束依赖方向）：

```
services/business-api/
├── pom.xml                      # Spring Boot 3.x / Java 21，Maven Wrapper
├── src/main/java/com/largelunch/api/
│   ├── common/      # 错误码、ApiException、@RestControllerAdvice、Money、分页游标、MDC request_id
│   ├── catalog/     # 门店、菜单、菜品搜索、忌口过滤、taxonomy
│   ├── release/     # catalog_release 导入登记、校验报告、发布/回滚（Admin）
│   ├── auth/        # 注册、验证码、登录、refresh、logout、RBAC
│   ├── conversation/
│   ├── recommendation/  # 候选生成、admission、AI 调用、最终校验、SSE
│   └── agent/       # provider / persona / skill 注册表
├── src/main/resources/
│   ├── db/migration/            # V1–V7
│   └── mapper/**/*.xml          # 复杂查询全部用 MyBatis XML
└── src/test/java/...            # JUnit 5 + Testcontainers(MySQL 8.4, Redis 7)
```

每个包内部固定 `controller / service / mapper / domain / dto` 五层；Entity 不出 service 层，Controller 只返回 DTO。

## 2.6 目录 API 设计（Sprint 1 第一批交付）

### 2.6.1 通用约定

- **金额**：`{"amount": "14.90", "currency": "AUD"}`，amount 一律十进制字符串；Java 用 `BigDecimal`，由 `base_price_cents` 构造，不经过 `double`。
- **三态 / 四态枚举原样透出**：`CONFIRMED_PRESENT / LIKELY_PRESENT / CONFIRMED_ABSENT / OPTION_AVAILABLE / UNKNOWN`，前端自己决定文案，后端不压成布尔值。
- **新鲜度**：响应里的 `freshness` 由 Java 用 `observed_at` 实时计算。
- **费用**：门店详情与搜索结果带 `excludedFees: [{"type": "DELIVERY_FEE", "amount": {"amount": "4.99", "currency": "AUD"} | null, "observedAt": "..."}]`，`null` 表示未知，绝不输出 `"0.00"` 代替未知。
- **分页**：keyset 游标 `cursor` + `limit`（默认 20，上限 50）；排序字段白名单。
- **缓存**：Redis key 带 `catalog_revision`；匿名目录接口可加 `Cache-Control: public, max-age=60` 与 `ETag = catalog_revision`。
- **错误**：沿用上位规范 `{code, message, request_id, retryable}`。

### 2.6.2 接口清单

| 接口 | 用途 | 对应 Story |
| --- | --- | --- |
| `GET /api/v1/taxonomy` | 区域、13 个菜系 + 7 个中餐子菜系、菜品类型、12 项过敏原、蛋白、认证的枚举与中英文标签 | US04、US06 |
| `GET /api/v1/restaurants` | 门店列表：`area`、`mode=DINE_IN\|DELIVERY`、`cuisine`、`subCuisine`、`venueType`、`budgetTier`、`servesLunch`、`openAt=周几+时刻`、`q`（门店名）、`near=lat,lng`、`sort=distance\|rating\|price` | US03、US04、US05 |
| `GET /api/v1/restaurants/{id}` | 门店详情：画像、营业时间、渠道链接（Google Maps / Uber Eats）、分渠道单人主菜中位价、excludedFees、数据来源与观察时间 | US08、US11、US12 |
| `GET /api/v1/restaurants/{id}/menu` | 门店菜单：按 `mode` 返回菜品 + 规格 + 价格 + facets；支持 `q`、`dishType` 与同一套忌口参数 | US09 |
| `GET /api/v1/menu-items/search` | 跨店菜品搜索：`q`、`area`、`mode`、`maxPrice`、`portion`、`spiceMax`、`excludeProteins`、`allergens` + `allergenMode`、`diet`（vegetarian/vegan/halal/gluten_free） | US06、US07 |
| `GET /api/v1/menu-items/{dishId}` | 菜品详情：所有规格、所有渠道价格、facets、证据摘要（规则 ID 与类型，不含原文） | US10 |
| `GET /api/v1/admin/catalog-releases`、`/{id}`、`POST /{id}/publish`、`POST /{id}/rollback` | 发布管理（RBAC） | 运营 |
| `GET /api/v1/admin/facet-review-queue`、`POST /api/v1/admin/facet-verifications` | 冲突规格（当前 50 条）与 STRICT 候选的人工核实 | 运营 |

### 2.6.3 忌口与过敏原过滤语义（后端的硬规则）

所有过滤都在**规格级**执行，结果返回具体 `variantKey`。

| 参数 | 语义 | SQL 条件（示意） |
| --- | --- | --- |
| `excludeProteins=pork,beef` | 日常不吃，排除"有或可能有" | `protein_pork NOT IN ('PRESENT','LIKELY_PRESENT')` |
| `allergens=peanut&allergenMode=EXCLUDE_PRESENT` | 日常避开（默认） | `allergen_peanut NOT IN ('CONFIRMED_PRESENT','LIKELY_PRESENT')`，结果中 UNKNOWN 的规格带 `warnings: ["ALLERGEN_UNKNOWN:peanut"]` |
| `allergens=peanut&allergenMode=STRICT` | 严重过敏 | `EXISTS (SELECT 1 FROM facet_verification v WHERE v.dish_id=… AND v.variant_key=… AND v.attr_key='allergen_peanut' AND v.verified_value='CONFIRMED_ABSENT')` |
| `diet=halal` | 只看明确清真 | `cert_halal = 'CONFIRMED_PRESENT'`；`strict=true` 时同样走 `facet_verification` |
| `spiceMax=MILD` | 辣度上限 | `spice_level IN ('NONE','MILD','UNKNOWN')`，UNKNOWN 带 warning |
| `portion=SINGLE`（`party_size=1` 时默认） | 排除多人份/团餐 | `portion_class NOT IN ('SHARED_MULTI','CATERING')` |
| `maxPrice=22.00` | 预算上限（`MENU_SUBTOTAL`） | `price_status='VALID' AND is_placeholder=0 AND base_price_cents <= 2200 AND (price_condition='STANDARD' OR (price_condition='TIME_WINDOW' AND :minute BETWEEN valid_from_minute AND valid_to_minute))` |

空结果时不自动放宽，返回 `200 + items: [] + emptyReason`：
- `STRICT_NO_VERIFIED_DATA`：STRICT 条件下没有任何经核实的规格（Sprint 1 的常态）；
- `NO_MATCH`：普通无匹配；
- `REQUIRED_OPTIONS_UNKNOWN`：仅剩需要必选项但缺价格的菜。

后端单测必须覆盖的回归用例：刺身拼盘在 `allergens=fish` 下被排除；`Yellow curry` 在 `excludeProteins=pork` 下只排除 `CRISPY_PORK_BELLY`；Sundeck 在 `maxPrice` 下只用 GUEST/标准价；Zhou Mum 午市价只在 16:00 前命中；STRICT 在无核实数据时返回 `STRICT_NO_VERIFIED_DATA`。

### 2.6.4 示例响应（菜品搜索的一条结果，数值为示意）

```json
{
  "dishId": "…",
  "variantKey": "CHICKEN",
  "variantLabel": "Chicken",
  "dishName": {"original": "Yellow curry", "zh": null, "en": "Yellow curry"},
  "restaurant": {"id": "…", "name": "示例门店", "distanceMeters": 640},
  "channel": "UBER_EATS",
  "fulfillment": "DELIVERY",
  "price": {"amount": "18.90", "currency": "AUD", "condition": "STANDARD", "freshness": "FRESH", "observedAt": "2026-12-10T03:12:00Z"},
  "excludedFees": [{"type": "DELIVERY_FEE", "amount": null, "observedAt": "2026-12-10T03:12:00Z"}],
  "facets": {
    "allergens": {"peanut": "UNKNOWN", "milk": "LIKELY_PRESENT", "fish": "LIKELY_PRESENT", "…": "…"},
    "proteins": {"chicken": "PRESENT"},
    "certs": {"vegetarian": "CONFIRMED_ABSENT", "halal": "UNKNOWN"},
    "spiceLevel": "MEDIUM",
    "portionClass": "SINGLE",
    "hasConflict": false,
    "verifiedAttributes": []
  },
  "warnings": ["ALLERGEN_UNKNOWN:peanut"],
  "catalogRevision": 3
}
```

## 2.7 认证（Sprint 1 第二批交付）

严格按上位规范 §5.3 实现，这里只补充落地顺序与和前端的接缝：

1. 顺序：邮箱验证码（Redis + Mailpit）→ 一步注册 → 登录 → `/auth/refresh` 轮换 + 重放撤销 family → logout → 重置密码全端下线 → RBAC 管理角色初始化脚本。
2. 前端接缝：Access Token 只放内存，**页面刷新后首个动作是 `POST /api/v1/auth/refresh`**（Cookie `Path=/api/v1/auth`，`SameSite=Lax`），所以：
   - Next.js SSR 只渲染公开目录，不做带身份的 SSR；
   - Java 对 `/auth/refresh`、`/auth/logout` 校验 `Origin` 白名单；
   - 前端需要"单飞"刷新（多个并发 401 只触发一次 refresh），这点写进前后端契约。
3. 测试：Testcontainers 起 MySQL + Redis，覆盖 Redis 宕机回查 MySQL、MySQL 宕机 fail closed、旧 refresh 重放撤销整条 family。

## 2.8 AI 推荐对接（Sprint 1 第三批交付，存在阻塞项）

### 阻塞项：来源 LLM 权限

目前 `UBER_EATS`、`GOOGLE_MAPS` 等全部来源 `llm_processing_allowed = UNKNOWN`。按上位规范 §6.1 第 2 条"只有允许用于外部 inference 的字段可以进入 Prompt"，**现在任何菜名、描述、评论都不能发给模型**。这不是技术问题，需要你决定（见 §2.10）。

在决定之前，建议：
- AI 链路照常开发，但只接 **mock provider**（上位规范已要求无真实 key 也能开发）；
- Java 在构造 Prompt 时按 `source_policy` 逐字段过滤，`UNKNOWN` 一律剔除，并有单测证明；
- 真实 provider 的开关受 `source_policy` 约束，而不是只看配置。

### 候选生成与校验

1. Java 用 §2.6.3 的同一套过滤 SQL 生成候选（上限 30 个规格，按距离 / Wilson 分 / 价格综合排序），写入 `ai_request.candidate_snapshot_json`（含 `catalog_revision`、`price_id`、`dish_id:variant_key`）。
2. 送给 AI 的只有：候选 ID、允许字段、Java 计算的价格与 facets 枚举、用户约束；不传邮箱、精确住址。
3. AI 返回 `[{dishId, variantKey, priceId, quantity, reason, uncertainties}]`。
4. Java 最终校验：ID 属于候选集；`catalog_revision` 未变（变了返回 `DATA_CHANGED`）；按 `base_price_cents` 重算小计；重新跑一遍忌口过滤；价格、忌口等事实由 Java 模板填充，模型的 `reason` 只作为解释文本。
5. SSE 事件与 admission / 配额完全按上位规范 §5.5、§7.1；`offer_version_id` 等字段在 Sprint 1 用 `priceId` 占位，接口字段名保留。

### 评论特征

`restaurant_review_features` 保持 `is_internal_only = 1`，只用于候选排序加权，不进入 API 响应、不进 Prompt，直到对应来源 `display_allowed = ALLOWED`。

## 2.9 测试、契约与 CI

| 层 | 做法 |
| --- | --- |
| Fixture | 从标注库导出 6 家代表门店的子集（含 Sundeck、Zhou Mum、一家日料、一家泰餐含 Yellow curry、一家清真、一家美食广场），作为 `data/fixtures/catalog-mini.sql`；确认来源允许分发前只放本地，不入 Git |
| 集成测试 | Testcontainers MySQL 8.4 跑 Flyway V1–V5 + fixture，覆盖 §2.6.3 全部回归用例 |
| 契约 | SpringDoc 生成 OpenAPI，快照提交到 `contracts/openapi/business-api.json`；前端用它生成 TS 类型（`openapi-typescript`），CI 比对快照漂移 |
| 架构约束 | ArchUnit：`catalog` 不依赖 `auth` 实现类；Controller 不引用 Entity；`common` 不依赖业务包 |
| CI | GitHub Actions：`./mvnw verify`（含 Testcontainers）+ 管线 `pytest` + OpenAPI 快照比对；部署相关留到上线前 |

## 2.10 里程碑

| 里程碑 | 内容 | 完成标准 |
| --- | --- | --- |
| **M0：数据修复** | 修 §1.3 的 P0-A/B/C/D 与 P1 口径；重跑管线；盲标金标集 | 新不变量通过；金标文件带来源字段 |
| **M1：Bootstrap** | Maven 工程、Compose（MySQL 8.4 + Redis 7 + Mailpit）、Flyway V1–V5、`common` 包、健康检查 | `docker compose up` + `./mvnw verify` 可重复通过 |
| **M2：目录只读 API** | `tools/catalog-release` 导入/校验 + Admin 发布；§2.6 全部公开接口；OpenAPI 快照 | 前端可基于真实数据联调 US03–US12 |
| **M3：认证** | §2.7 全流程 | 上位规范 §11.1 认证相关验收项 |
| **M4：会话 + AI（mock）** | conversation、admission、SSE、候选生成、最终校验，FastAPI 侧 mock provider | 上位规范 §11.1 的 mock 端到端与并发用例 |
| **M5：真实 provider** | 取决于 §2.11 第 1 项的决定 | 一个 provider 的真实 smoke |

M2 完成后前端就能全面开工；M3、M4 可以和前端并行。

## 2.11 需要你决定的事项

1. **来源 LLM 权限**：所有来源 `llm_processing_allowed = UNKNOWN`，是否 (a) 先逐个确认来源条款再开放、(b) 只允许把 Java 生成的结构化枚举与价格送模型、不送原文、(c) Sprint 1 不上真实 AI，只做目录。**我的建议是 (c) 并同时推进 (a)**：目录本身已覆盖 US01–US12，AI 链路用 mock 开发不浪费。
2. **读模型方案**：是否同意 Sprint 1 用"V3+V4 投影 + 整批发布"，V1 逐条审核推迟到 Sprint 2（建议同意）。
3. **Sundeck GUEST 价**：是否视为公开标准价（建议是）。
4. **"Before 4pm" 午市价**：是否引入 `TIME_WINDOW` 并在午餐时段视为标准价（建议是）。
5. **公开展示**：所有来源 `display_allowed = UNKNOWN`，Sprint 1 的 Alpha 是否只在本地 / 受邀用户范围展示（建议是，公开上线前再确认）。
