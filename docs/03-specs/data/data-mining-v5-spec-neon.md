# Large-Lunch-Model：数据挖掘 V5 规范与 P0 修复说明

- **文档版本**：v1.3（正式规范，含同行审阅闭环与 V5 遗留三项决策落地）
- **日期**：2026-12-19（Australia/Sydney）
- **作者**：Neon
- **代码基线**：V5 前 `main` 为 `854395a`（历史 V4 库基线 `3733aa9`，MySQL Flyway V5 引入自 `70dc318`）；首轮 V5 合入 `85672a4`，审阅闭环合入 `bcf4c44`，本轮落地 [§8 遗留三项产品/验收决策](#8-遗留问题与后续观察)（独立盲标三轮验证与 `allergens:1.7.0`、Flyway `V10` 跨 release 核实结转、以及 `GUEST` 纳入门店 `budget_tier`）
- **实测批次**：`run_v5_20261219_b5bb22cb`（`pipeline_version = v5.0.0-neon`，`rules_version = allergens:1.7.0|cuisines:1.0.0`，**0 次外部 LLM 调用**）
- **目标读者**：后端工程师（Java / Spring Boot / MyBatis）、前端工程师（Next.js / TypeScript）、算法与 AI 工程师（Python / FastAPI）、数据审核与运营团队、运维与 DBA 工程师
- **上位与同级规范**：[V4 复核与后端开发提案（Opus）](../../02-design/backend/backend-development-proposal-opus.md)、[数据挖掘与忌口过敏原增强规范（V4）](data-mining-enrichment-spec.md)、[最终后端设计（Astra）](../../02-design/backend/backend-final-astra.md)、[目录与发布 API](../api/catalog-api.md)、[Agent 工作流规范](../../00-workflow/agent-workflow.md)

---

## 1. 范围与基线审计结论

### 1.1 任务范围

本规范定义并验收针对 [Opus V4 复核提案](../../02-design/backend/backend-development-proposal-opus.md) 第 1 部分与 §2.4 的 **4 项 P0 缺陷**（`P0-A`、`P0-B`、`P0-C`、`P0-D`），以及两份独立同行审阅（[Astra](../../04-reviews/data-mining-v5-review-astra.md) 8 项 P0 + [Opus](../../04-reviews/data-mining-v5-review-opus.md) 3 项 P0）发现的全部阻断缺陷修复：

1. **严格遵守迁移不可变红线**：**零修改既有 Flyway `V1`–`V9`**。在审阅闭环新增 [V9__exact_variant_key_collation.sql](../../../services/business-api/src/main/resources/db/migration/V9__exact_variant_key_collation.sql)（消除 MySQL `utf8mb4_0900_ai_ci` 跨大小写/重音核实碰撞与 `price_condition` 大小写约束差异）之后，本轮继续新增前向迁移 **[V10__facet_verification_carry_forward.sql](../../../services/business-api/src/main/resources/db/migration/V10__facet_verification_carry_forward.sql)**（为 `facet_verification` 增加 `source_release_id`/`content_fingerprint` 并新建 `facet_reverification_queue`）；SQLite 侧通过原子化 `BEGIN IMMEDIATE` 的 `V5__catalog_releases_and_strict_verification` 保持语义对齐且不改 V4/V5 校验和。
2. **双端回归与全库实测**：覆盖 Python 挖掘管线、SQLite 迁移、目录导入器、多格式校验器及 Java/MySQL 8.4 Testcontainers。

### 1.2 基线审计与 V5（含审阅修复）对照总览

| 问题 | V5 前 `main`（`854395a`）已修部分 | V5 首轮 + 审阅闭环修复内容 |
| --- | --- | --- |
| **P0-A** 刺身/寿司与海鲜过敏原 | `allergens:1.3.0` 补 `salmone`、`sashimi`/`chirashi`/`nigiri`/`seafood`；`guard_unspecified_seafood`；导入器与 `CatalogValidation` 粗粒度鱼类校验 | 规则升级至 **`1.5.0`**（含复数 `shrimps?`/`squids?`/`crabs?`/`lobsters?`/`octopuses?`/`calamar(i\|is\|y)`/`eels?`、日文鱼名、繁体词、CJK 混排 `Sashimi拼盘`、`California/Volcano/Dragon` 卷与 `agedashi`/`dashimaki` + `kombu/vegan dashi` 屏蔽、`shellfish` 否定屏蔽）；`tier1.py` 规范化 JSON 标签并解析带冒号/列表的 `Contains: ...` 子句（覆盖 `VEGETABLE`/`TOFU`）；`tier2.py` 修复 `desc_confirmed` 跳过后回落 `likely`、`Not Vegetarian` 否定、肉类冲突时不被 `(V)` 压制及 `REGULAR` 非默认 `variant_label`；`guard.py`/`reduce.py` 支持局部阴性时只补 `UNKNOWN` 并写可追溯证据；`import_catalog.py` 与 `CatalogValidation.java` 同步反模式鱼类屏蔽 |
| **P0-B** 300 菜非盲标与验收拦截 | 采样器剥离预测列并增加元数据占位；`SELF_CHECK_ONLY` 分流 | `eval_gold_set.py` 启用严格嵌套白名单（禁止任何额外顶层键、`gold` 嵌套额外键、大小写变体、派生列及重复 JSON 键）；校验行/ID/枚举类型杜绝 traceback；将 `format_valid`、`thresholds_met`（蛋白 Precision ≥ 95% / 过敏原 Recall ≥ 85%）与 `independence_verified=false` 分离，未审核或未达标时 `acceptance_passed` 恒为 `false`；缺文件、未达标或价格复核失败一律退出码 **`2`** 并原子覆写失败报告；新增 `price-audit` 独立子命令并记录 `mining_run_id`/`rules_version`；历史 95.36% / 96.92% 统一改称“自检一致率”并写明原分母 |
| **P0-C** 逐属性 `facet_verification` | MySQL `V5` 建 `facet_verification`；Java `CatalogMapper.xml` 按 `attr_key` 核验 | 新增 **Flyway `V9__exact_variant_key_collation.sql`** 将 `catalog_offer(dish_id, variant_key)` 与 `facet_verification(dish_id, variant_key, attr_key)` 改为 `COLLATE utf8mb4_0900_bin`，彻底杜绝 `CHICKEN` vs `chicken`、`CAFE` vs `CAFÉ` 跨规格误放行（Astra C1）；SQLite V5 建同构 `facet_verification` 与离线参考器 `strict_filter.py`（强制非空过滤且支持 `mining_run_id` 快照绑定）；Python + Java 双端补齐“仅核 `protein_chicken` 拒绝 AUTO 花生 `CONFIRMED_ABSENT`”及大小写/重音隔离测试 |
| **P0-D** `price_condition` 默认 `UNKNOWN` 与预算隔离 | MySQL `V5` 设 `DEFAULT 'UNKNOWN'` + `chk_prices_condition`；Java `Offer` 窗口排除 `MEMBER_ONLY`/`UNKNOWN`/`PROMO` | SQLite V5 迁移改为显式 `BEGIN IMMEDIATE` 全原子 DDL 事务（先检 FK 再记账、拒绝未提交事务、重跑校验全部索引/视图完整性）；MySQL V9 将 `prices.price_condition` 升为 `utf8mb4_0900_bin` 同步拒绝小写 `'standard'`；`phase0.py` 建立单调安全优先级（非 `VALID`/非白名单优先归 `UNKNOWN`，上游 `MEMBER_ONLY`/`PROMO` 永不被弱化，`UNKNOWN` 粘性不静默升格为 `STANDARD`，支持连字符 `Members-only`、分钟 `4:30 pm` 与菜品描述检查）；`import_catalog.py` 精确匹配窗口后缀、不弱化 `PROMO`、对旧快照冲突 `STANDARD` 降级 `UNKNOWN` 并校验同批次 `mining_run_id`；独立 MySQL dump 补齐 V5 安全 DDL 且纳入 `verify_db.py` 校验 |

---

## 2. 四个 P0 问题详情与验收标准

### 2.1 P0-A：刺身 / 寿司 / 鱼类与贝甲海鲜过敏原

- **现状与根因**：
  - V4 历史实库（`3733aa9` / `allergens:1.2.0`）漏标 35 个刺身/鱼类规格及 29 个混合海鲜规格。V5 首轮合入（`allergens:1.4.0`）修复上述 35/29 后，同行审阅进一步定位出：复数词 `shrimps`/`squids` 漏标（实库 3 规格 / 4 报价）、带冒号/列表的 `Contains: Shellfish` 在 `VEGETABLE`/`TOFU` 规格上失效、`tier2.py` 跳过 `desc_confirmed` 后未回落到 `tom yum` 规则、`Not Vegetarian` 被误判为素规格、OCR `(V)` 与肉类冲突时压制 `laksa` 风险，以及 `import_catalog.py` / `CatalogValidation.java` 粗粒度 `FISH` 正则对 `Vegan Fish` / `鱼香` / `Avocado Nigiri` 造成误改。
- **修复与验收（全部通过）**：
  - [allergens_and_proteins.yaml](../../../services/enrichment/rules/allergens_and_proteins.yaml) 升级至 **`1.5.0`**，[tier1.py](../../../services/enrichment/tier1.py)、[tier2.py](../../../services/enrichment/tier2.py)、[guard.py](../../../services/enrichment/guard.py)、[reduce.py](../../../services/enrichment/reduce.py)、[import_catalog.py](../../../tools/catalog-release/import_catalog.py)、[CatalogValidation.java](../../../services/business-api/llm-domain/src/main/java/com/largelunch/domain/catalog/CatalogValidation.java) 全部对齐。
  - **实库验收**：`protein_seafood` 阳性但三类海鲜过敏原全 `UNKNOWN` = **0**；`shrimps`/`squids` 漏标 = **0**；非素 `laksa` / `tom yum` / `california roll` 漏标 = **0**；`allergen_fish` 实库达 `761 CONFIRMED_PRESENT` + `676 LIKELY_PRESENT`（`CONFIRMED_ABSENT = 0`）；`import_catalog.py` 对 `Vegan Fish` / `鱼香` / `Avocado Nigiri` 0 误改。
  - **边界说明**：`Contains Shellfish`（无细分品种说明）统一将 `allergen_crustacea` 标为 `CONFIRMED_PRESENT`（匹配既有 `raw_map` 契约）、`allergen_mollusc` 标为 `LIKELY_PRESENT`（覆盖澳洲 PEAL 双壳/软体风险）。`LOW` OCR 阻断规则禁止的是**阴性过敏原声明（`CONFIRMED_ABSENT`）与饮食认证（`cert_*`）**，高风险阳性声明保留不静默丢弃。

### 2.2 P0-B：盲标采样、严格拒收与指标口径

- **修复与验收（全部通过）**：
  - [eval_gold_set.py](../../../services/enrichment/eval_gold_set.py) 实施严格白名单（顶层仅允许 10 个标准工作表键、`gold` 仅允许 4 键、禁止重复 JSON 键），解析前逐行校验 ID、列表元素与 `spice_level`/`portion_class` 枚举。
  - 区分 `format_valid`、`thresholds_met`（`protein_precision >= 0.95`、`allergen_recall >= 0.85`）与 `independence_verified = False`；**在独立人工审核未签字或任一门槛未达标前，`acceptance_passed` 恒为 `False`**。
  - CLI 默认 `evaluate` 遇到缺文件、非盲标、泄漏预测列、格式错、门槛未过或十店价格失配均返回退出码 **`2`**，并原子覆写失败报告，杜绝旧成功报告残留。独立价格复核命令为 `eval_gold_set.py price-audit`。

### 2.3 P0-C：逐属性 `facet_verification` 与精确键隔离

- **修复与验收（全部通过）**：
  - MySQL 新增 [V9__exact_variant_key_collation.sql](../../../services/business-api/src/main/resources/db/migration/V9__exact_variant_key_collation.sql)（不修改 `V1`–`V8`），以 `utf8mb4_0900_bin` 消除 `CHICKEN` vs `chicken`、`CAFE` vs `CAFÉ` 跨规格误放行。
  - Java [CatalogReleaseTest.java](../../../services/business-api/llm-bootstrap/src/test/java/com/largelunch/catalog/CatalogReleaseTest.java) 新增两项 MySQL 8.4 集成测试：`strictAllergenModeRejectsAutoConfirmedAbsentWhenOnlyProteinIsVerified` 与 `variantVerificationIsCaseAndAccentExactAcrossItemsAndCandidates`（覆盖 `items` 与 `candidates`）。
  - SQLite 侧提供同构 `facet_verification` 表与离线参考过滤函数 [strict_filter.py](../../../services/enrichment/strict_filter.py)（权威在线判定以 MySQL + Java `CatalogMapper.xml` 为准）。

### 2.4 P0-D：`price_condition` 默认 `UNKNOWN`、原子迁移与预算排除

- **修复与验收（全部通过）**：
  - MySQL `V5` + `V9` 与 SQLite `V5` 统一执行 `DEFAULT 'UNKNOWN'` + 大小写敏感 `CHECK` 约束；SQLite V5 通过 `BEGIN IMMEDIATE` 全原子事务执行，异常时 100% 回滚 DDL 与视图，重跑 `ALREADY_APPLIED` 时强制校验表/约束/索引/视图/外键完整性。
  - `phase0.py` 对 `price_condition` 实施单调安全判定：非 `VALID` 或非白名单渠道必为 `UNKNOWN`；上游 `MEMBER_ONLY`/`PROMO` 永不降级放宽；显式或默认落库的 `UNKNOWN` 保持粘性，不因正则未命中就自动升格为 `STANDARD`（仅 V3 历史无条件行或既有 `STANDARD` 行在 `VALID` + 白名单渠道 + 零受限/歧义线索下推定为 `STANDARD`）。
  - `import_catalog.py` 精确校验 `BEFORE_4PM`/`AFTER_4PM` 窗口后缀、绝不将 `PROMO` 弱化为时段价、拦截旧快照 `STANDARD` 与 `MEMBER`/`4PM` 冲突、校验三张投影表 `mining_run_id` 同批一致。

---

## 3. V5 数据库 Schema 对齐与三版实库对照

### 3.1 SQLite V5 与 MySQL Flyway V5 + V9 对齐

```mermaid
erDiagram
    dishes ||--o{ prices : "price_condition DEFAULT 'UNKNOWN' + exact CHECK"
    dishes ||--o{ dish_filter_facets : "1:N 规格级投影 (has_human_verified 仅展示)"
    dishes ||--o{ facet_verification : "1:N 精确键(release_id, dish_id, variant_key, attr_key)"
    mining_run ||--o{ item_attribute_evidence : "证据表 (含 HUMAN_VERIFIED 留存)"
    mining_run ||--o{ dish_filter_facets : "确定性重建"
```

| Schema 对象 | MySQL（Flyway V5 + 新增 V9；V1–V8 零修改） | SQLite（`migrate.py` V5 原子迁移） |
| --- | --- | --- |
| `prices.price_condition` | `VARCHAR(32) COLLATE utf8mb4_0900_bin NOT NULL DEFAULT 'UNKNOWN'` + `chk_prices_condition` | `TEXT NOT NULL DEFAULT 'UNKNOWN' CHECK (...)`（精确大小写） |
| `catalog_offer` / `facet_verification` 键列 | `dish_id`、`variant_key`、`attr_key` 统一 `COLLATE utf8mb4_0900_bin` | SQLite 默认二进制精确比较，`facet_verification` 同构主键 |
| 独立 MySQL 导出脚本 | `large_lunch_annotated_mysql.sql` 附独立 V5 安全 DDL（标注权威库以 Flyway V1–V9 为准） | `verify_db.py` 校对 SQLite V5 + 独立 MySQL V5 DDL |

### 3.2 本地实库演进对照（99 门店 / 8,160 菜 / 9,095 规格 / 9,953 报价）

| 指标 | 历史 V4（`3733aa9` / 1.2.0） | V5 审阅闭环（`bcf4c44` / 1.5.0） | V5 最终实库（`allergens:1.7.0`） |
| --- | ---: | ---: | ---: |
| `item_attribute_evidence` 总行数 | 43,962 | 44,554 | **61,411** |
| `allergen_fish`（确认 / 可能） | 740 / 403 | 761 / 676 | **761 / 1,073** |
| `allergen_crustacea`（确认 / 可能） | 657 / 375 | 660 / 469 | **660 / 550** |
| `allergen_mollusc`（确认 / 可能） | 343 / 271 | 345 / 365 | **345 / 534** |
| `allergen_soy`（确认 / 可能） | — | — | **879 / 4,462** |
| `allergen_wheat`（确认 / 可能） | — | — | **2,680 / 4,086** |
| `allergen_gluten`（确认 / 可能 / 确认阴性） | — | — | **2,701 / 4,084 / 118** |
| 海鲜蛋白阳性且三类海鲜过敏原全 `UNKNOWN` | 29 | 0 | **0** |
| `shrimps`/`squids` 复数与非素 `laksa`/`tom yum` 漏标 | >10 | 0 | **0** |
| 冲突规格（`has_conflict = 1`） | 50 | 53 | **52** |
| 门店 `budget_tier` 分布（`<15` / `15–22` / `22–30` / `UNKNOWN`） | 24 / 38 / 13 / 24 | 24 / 38 / 13 / 24 | **24 / 38 / 14 / 23**（含 Sundeck `GUEST` AUD 28.00） |
| `prices.price_condition`：`STANDARD` / `UNKNOWN` | 9,759 / 0 | 8,145 / 1,611 | **8,145 / 1,611** |
| `prices.price_condition`：`GUEST` / `MEMBER_ONLY` | 107 / 84 | 107 / 84 | **107 / 84** |
| `prices.price_condition`：`TIME_WINDOW` / `PROMO` | 0 / 3 | 4 / 2 | **4 / 2** |

---

## 3.3 跨 Release `facet_verification` 内容指纹与风险门控结转（Opus P1-3）

为兼顾**食品安全优先**与**运营审核复用效率**，本轮采用**内容指纹 + 风险升级门控 + 待复核队列**方案（新增前向迁移 [V10__facet_verification_carry_forward.sql](../../../services/business-api/src/main/resources/db/migration/V10__facet_verification_carry_forward.sql)，`V1`–`V9` 零修改）：

1. **规格内容指纹（`ReleaseCarryForward.contentFingerprint`）**：对同一 `(dish_id, variant_key)` 下全部 Offer 的规范化菜名、中英文名、描述、菜品类型与规格标签做长度前缀帧编码后计算 `SHA-256`；价格、新鲜度、渠道与规则版本号变更不改变指纹，菜名/描述/配料变更必使指纹变化。
2. **前向发布自动判定（`ReleaseService.publish`）**：
   - 仅在真实前向发布（`!rollback` 且非合成 `demo` release 向真实 release）触发结转。
   - **安全结转**：指纹一致、新版本无新增 `has_conflict = true`、且新版本自动挖掘未出现**更高等级风险升级**（如对人工核定的 `allergen_*`/`protein_* = CONFIRMED_ABSENT` 出现新/更高阳性信号，或对 `cert_* = CONFIRMED_PRESENT` 出现 `CONFIRMED_ABSENT`），则通过 `INSERT IGNORE` 结转至新 `release_id` 并保留原始 `source_release_id`，同时写入 `CARRY_FORWARD` 审计日志。人工已显式覆盖的既有未升级信号（例如 `LIKELY_PRESENT -> LIKELY_PRESENT`）允许保留。
   - **自动失效并入队**：任一条件不满足则**拒绝结转**（STRICT 模式立即失效），并按原因（`CONTENT_CHANGED` / `NEW_RISK_SIGNAL` / `NEW_CONFLICT`）写入 `facet_reverification_queue(status='PENDING')`。
   - **优先复核与闭环**：`GET /api/v1/admin/review-queue`（OpenAPI 契约零破坏）优先合并 `PENDING` 复核项与 `CONFLICT` 规格；人工在新 release 完成 `verify(...)` 后写入新 `content_fingerprint`（`source_release_id = NULL`）并自动将该条复核记录标为 `RESOLVED`。
   - **回滚安全**：回滚至旧 release 时不触发正向结转，直接恢复旧 release 既有 `facet_verification`。

---

## 4. 盲标流程（Blind Review SOP）与三轮隔离盲标实测

1. **生成空白盲标工作表（本地 gitignored）**：`python3 services/enrichment/eval_gold_set.py sample --seed <SEED> --out <PATH>`（修复 Astra B4：对全部 172 个非空 `(cuisine_group, dish_type)` 分层保底至少抽 1 条后按最大余数法补齐 300 条，输出 10 键纯原始字段工作表，不含任何预测列）。
2. **隔离盲标执行（`peal-blind-v1.0`）**：每次采用 6 个只读隔离 `blind-food-annotator` 子 Agent（无仓库代码、规则与数据库权限，仅读取各自的 50 条原始菜名/描述分片）完成全量 300 规格盲标。
3. **三轮盲标迭代与零样本泛化实测**（本地工作表均保持 gitignored）：

| 轮次与留出集 | 规则版本 | 样本构成 | 蛋白 Precision / Recall / F1 | 12 项过敏原 Recall / Precision / F1 | 门槛判定（P ≥ 95% & R ≥ 85%） |
| --- | :---: | --- | :---: | :---: | :---: |
| **Round 1 诊断**（`seed=20261213`） | `allergens:1.5.0` | 300 规格（与旧样本仅 4 条重合） | 94.86% / 94.32% / 94.59% | **55.93%** / 86.67% / 67.98% | **FAIL（退出码 2）**——暴露系统性召回缺口与蛋白误报 |
| **Round 1 复验**（`seed=20261213`） | `allergens:1.6.0` | 同上（修复 `meat_mock` 误删肋排、译名幻觉、描述串菜、酱油→小麦/麸质传导与菜系先验） | 98.83% / 96.02% / 97.41% | 89.83% / 81.83% / 85.64% | PASS（开发集复验，不作泛化结论） |
| **Round 2 零样本留出**（`seed=20261214`） | `allergens:1.6.0` | 300 规格（263 条从未在 R1 出现） | 97.75% / 93.05% / 95.34% | **79.69%** / 84.77% / 82.15% | **FAIL（退出码 2）**——暴露东亚烧烤/小吃/咖喱与韩式芝麻、饼干/蛋液汤缺口 |
| **Round 2 复验**（`seed=20261214`） | `allergens:1.7.0` | 同上（补齐宽类菜系先验与通用词典） | 97.75% / 93.05% / 95.34% | 88.73% / 83.17% / 85.86% | PASS（开发集复验） |
| **Round 3 零样本终测**（`seed=20261215`，`1.7.0` 冻结后首次评估） | **`allergens:1.7.0`** | **300 规格**（**250 条**从未在 R1/R2 出现，仅 9 条重合旧样本） | **95.31%** / 96.32% / 95.81% | **89.34%** / 79.20% / 83.96% | **PASS（CLI 退出码 0，双门槛全达标）** |
| Round 3 严格无重合子集（`20261215 \ (R1 ∪ R2)`） | `allergens:1.7.0` | 250 条纯新增规格 | 94.61% / 96.93% / 95.76% | **88.87%** / 79.00% / 83.64% | 过敏原召回稳健达标；蛋白精确率处 95% 边界（9 FP / 167） |

- **关键高危过敏原在 Round 3 零样本终测上的召回表现**：`allergen_peanut` **100.0%**（22/22）、`allergen_tree_nut` **100.0%**（7/7）、`allergen_fish` **98.28%**（57/58）、`allergen_wheat` **91.80%**、`allergen_gluten` **90.26%**、`allergen_milk` **89.33%**、`allergen_crustacea` **89.29%**、`allergen_soy` **89.26%**。
- **诚实审计边界**：三轮隔离盲标均由 Neon 只读隔离 AI 子 Agent 执行（`annotator = "neon-isolated-blind-subagent"`），`eval_gold_set.py` 诚实保持 `evaluation_mode = "BLIND_REVIEW_DECLARED"`、`independence_verified = false`、`acceptance_status = "PENDING_INDEPENDENCE_AUDIT"`、`acceptance_passed = false`，绝不伪造外部人工独立性签字。盲标评估集绝不自动写入 `facet_verification`。

---

## 5. 指标口径

| 指标名称 | 适用场景 | 精确计算口径 | 能否作验收依据 |
| --- | --- | --- | :---: |
| **历史旧自检统计（95.36% / 96.92%）** | 历史非盲标 300 菜样本（V4 `3733aa9`） | 旧脚本原分母：蛋白 `185/(185+9) = 95.36%`（以预测阳性为分母）、过敏原 `472/(472+15) = 96.92%`（以样本阳性为分母）；仅作历史追溯，统一称“自检一致率” | **严禁作为验收依据** |
| **全标签位二元自检一致率** | `SELF_CHECK_ONLY` 现行自检算法 | 对所有匹配规格的全部标签位计二元一致率（含双方阴性）；V4 复算为蛋白 99.44% / 过敏原 99.44%，V5 实测为蛋白 99.44% / 过敏原 99.36%（含漏标修复变化） | **严禁作为验收依据** |
| **盲标 Precision / Recall / F1** | 独立人工盲标集（全部 `blind = true`、严格白名单、独立性经复核） | 蛋白微平均 **Precision ≥ 95.0%**、12 项 PEAL 过敏原微平均 **Recall ≥ 85.0%** | **可作为验收依据**（当前待独立人工盲标完成） |
| **安全红线不变量** | `guard.py` + `test_live_db_invariants.py` + `verify_db.py` + Java 测试 | 越权 `CONFIRMED_ABSENT`/认证 = 0、LOW OCR 阴性/认证 = 0、海鲜蛋白无海鲜过敏原 = 0、跨大小写/重音核实串用 = 0、非 `VALID`/`4pm` 误标 `STANDARD` = 0、PII/FK 错误 = 0 | **强制阻断门槛（100% PASS）** |

---

## 6. 跨团队契约与本地验收命令

### 6.1 价格条件映射与预算准入

| DB `prices.price_condition` | `variant_key` / `price_status` | `import_catalog.py` 输出 | Java 生效分钟窗 | 预算与推荐准入 |
| --- | --- | --- | --- | :---: |
| `STANDARD` | `VALID` 且无受限/4pm 线索 | `STANDARD` | `[0, 1440)` | **是**（Java 仍实时校新鲜度 TTL） |
| `STANDARD`（旧快照脏行） | 非 `VALID` 或含 `MEMBER`/`4PM`/`PROMO` | 降级为 `UNKNOWN` | `null` | **否** |
| `GUEST` | `VALID` | `GUEST` | `[0, 1440)`（附 `GUEST_ENTRY_CONDITIONS` 提示） | **是**（按 Opus P2-3 决策统一计入 Java 预算与 SQLite 门店 `budget_tier`/`v_strict_budget_candidates`，如 Sundeck `AUD 28.00` / `22_TO_30`） |
| `TIME_WINDOW` | 精确匹配 `^(BEFORE_4PM\|AFTER_4PM)(?:_.*)?$` 且无冲突词 | `BEFORE_4PM` / `AFTER_4PM` | `[0, 960)` / `[960, 1440)` | 仅对应时段且新鲜时进入预算 |
| `TIME_WINDOW`（模糊/冲突） | 其它（如 `AFTER_4PMISH`、`AFTER_4PM_MEMBER`） | `UNKNOWN` | `null` | **否** |
| `MEMBER_ONLY` / `PROMO` / `UNKNOWN` / `NULL` | 任意 | `MEMBER_ONLY` / `PROMO` / `UNKNOWN` | `null` | **否（永不进预算）** |

> 注：SQLite 视图 `v_strict_budget_candidates` 仅用于离线分析（未按 Java 实时 `observed_at` + 渠道 TTL 过滤新鲜度，且 `has_human_verified` 仅作展示）；在线 API 均以 Java `CatalogMapper.xml` + MySQL 为准。

### 6.2 本地复现与验收命令

```bash
# 1. 运行全量 V5 管线（SQLite V5 原子迁移 + Phase 0 + Tier 1/2 + Guard + Reduce + 原子导出）
python3 services/enrichment/run_pipeline.py

# 2. 运行全部 160 项 enrichment 单测与全库不变量 + 52 项多格式校验 + 目录导入器只读校验
PYTHONPATH=. pytest -v services/enrichment/tests/
python3 services/annotation/verify_db.py
python3 tools/catalog-release/import_catalog.py

# 3. 盲标验收检查（默认退出码 2 拒收；对本地盲标终测集跑 evaluate 退出码 0；十店价格独立复核用 price-audit）
python3 services/enrichment/eval_gold_set.py
python3 services/enrichment/eval_gold_set.py price-audit
python3 services/enrichment/eval_gold_set.py evaluate --gold data/annotated/enrichment/gold_sample_300_blind_20261215_reviewed.json

# 4. 运行 Java 全套 32 项 MySQL 8.4 集成测试与 Spotless（需 Java 21 与 Docker）
(cd services/business-api && ./mvnw -B -ntp verify)
```

---

## 7. V5 变更文件索引

- **数据库迁移**：[V9__exact_variant_key_collation.sql](../../../services/business-api/src/main/resources/db/migration/V9__exact_variant_key_collation.sql)、[V10__facet_verification_carry_forward.sql](../../../services/business-api/src/main/resources/db/migration/V10__facet_verification_carry_forward.sql)（`V1`–`V9` 既有迁移零改动）
- **Java 领域与应用层**：[CatalogValidation.java](../../../services/business-api/llm-domain/src/main/java/com/largelunch/domain/catalog/CatalogValidation.java)、[ReleaseCarryForward.java](../../../services/business-api/llm-domain/src/main/java/com/largelunch/domain/catalog/ReleaseCarryForward.java)、[ReleaseRepository.java](../../../services/business-api/llm-infrastructure/src/main/java/com/largelunch/infra/catalog/ReleaseRepository.java)、[ReleaseService.java](../../../services/business-api/llm-application/src/main/java/com/largelunch/app/catalog/ReleaseService.java)
- **挖掘与规则**：[allergens_and_proteins.yaml](../../../services/enrichment/rules/allergens_and_proteins.yaml)（`1.7.0`）、[tier1.py](../../../services/enrichment/tier1.py)、[tier2.py](../../../services/enrichment/tier2.py)、[guard.py](../../../services/enrichment/guard.py)、[reduce.py](../../../services/enrichment/reduce.py)、[migrate.py](../../../services/enrichment/migrate.py)、[phase0.py](../../../services/enrichment/phase0.py)、[strict_filter.py](../../../services/enrichment/strict_filter.py)、[eval_gold_set.py](../../../services/enrichment/eval_gold_set.py)、[run_pipeline.py](../../../services/enrichment/run_pipeline.py)
- **导入与校对**：[import_catalog.py](../../../tools/catalog-release/import_catalog.py)、[verify_db.py](../../../services/annotation/verify_db.py)
- **测试**：[test_blind_review.py](../../../services/enrichment/tests/test_blind_review.py)、[test_guard_and_phase0.py](../../../services/enrichment/tests/test_guard_and_phase0.py)、[test_live_db_invariants.py](../../../services/enrichment/tests/test_live_db_invariants.py)、[test_v5_p0_fixes.py](../../../services/enrichment/tests/test_v5_p0_fixes.py)、[CatalogReleaseTest.java](../../../services/business-api/llm-bootstrap/src/test/java/com/largelunch/catalog/CatalogReleaseTest.java)、[CatalogSearchTest.java](../../../services/business-api/llm-bootstrap/src/test/java/com/largelunch/catalog/CatalogSearchTest.java)
- **文档与审阅**：[data-mining-v5-spec-neon.md](data-mining-v5-spec-neon.md)、[data-mining-enrichment-spec.md](data-mining-enrichment-spec.md)、[data-mining-v5-review-astra.md](../../04-reviews/data-mining-v5-review-astra.md)、[data-mining-v5-review-opus.md](../../04-reviews/data-mining-v5-review-opus.md)、[README.md](../../../README.md)

---

## 8. 遗留问题与后续观察

1. **三项前序待决项已全部落地**：
   - **独立盲标与 `allergens:1.7.0`（Opus P1-7 / Astra B4）**：已完成分层保底抽样修复与三轮 300 规格隔离盲标，冻结版 `allergens:1.7.0` 在全新未见 Round 3 留出集（`seed=20261215`）上达到蛋白 Precision **95.31%**、过敏原 Recall **89.34%**（CLI 退出码 `0`）；上线前仍建议由**外部人工审核员**抽检签字以将 `independence_verified` 升为 `true`。
   - **跨 Release `facet_verification` 结转（Opus P1-3）**：已通过 Flyway `V10` + `ReleaseCarryForward` 落地内容指纹 + 风险门控结转与 `facet_reverification_queue` 优先复核。
   - **Sundeck `GUEST` 纳入 `budget_tier`（Opus P2-3）**：Python（`tier1.py`/`tier2.py`/`migrate.py`/`eval_gold_set.py`）与 Java 已完全统一计入 `GUEST`，Sundeck 堂食中位价为 **AUD 28.00**（`22_TO_30`），全库 `UNKNOWN` 门店由 24 降至 23，同时 `MEMBER_ONLY` 与 `UNKNOWN` 继续严格排除。
2. **数据源合规授权**：`source_policy` 默认 `UNKNOWN`，未获授权前真实菜单不上传、不公开、不调用外部 LLM。
3. **后续质量优化观察（基于 Round 3 零样本误差，未作测试集过拟合）**：`allergen_sesame` 召回 66.7% / 精确率 32.3%（韩式/川味先验偏宽），及少量蛋白跨菜名误报（如复合套餐/口味描述，250 条纯新增子集蛋白 Precision 94.61%），建议在下一迭代通过独立开发集持续精调。
4. **Opus P1/P2 其余排期项**：多选项内嵌菜名拆规格、`prices.delivery_fee` 历史废弃列清理。

---

## 9. 同行审阅处置闭环（Astra & Opus）

| 审阅项 | 级别 | 处置状态 | 具体修改与验证 |
| --- | :---: | :---: | --- |
| **Astra C1** MySQL 大小写/重音跨规格核实串用 | **P0** | **已修复** | 新增 `V9__exact_variant_key_collation.sql`（`utf8mb4_0900_bin`），Java 新增 `variantVerificationIsCaseAndAccentExactAcrossItemsAndCandidates` 验证 `CHICKEN`/`chicken` 与 `CAFE`/`CAFÉ` 在 `items` 和 `candidates` 均完全隔离 |
| **Astra A1 / Opus P0-1** 复数海鲜（`shrimps`/`squids` 等）漏标 | **P0** | **已修复** | `allergens:1.5.0` 全面改为可选复数并补 CJK 混排与繁体词；实库 `shrimps`/`squids` 漏标归 0，新增 16 项参数化单测与实库不变量 |
| **Astra A2** `VEGETABLE`/`TOFU` 规格 `Contains: ...` 标点/列表失效 | **P0** | **已修复** | `tier1.py` 规范化 JSON 标签并解析带冒号/列表 `Contains` 子句；拆分三路独立单测验证 |
| **Opus P0-2** `tier2.py` 跳过 `desc_confirmed` 后不回落 `likely` | **P0** | **已修复** | 重构 `desc_confirmed_blocked` 判断，确保 `Tom Yum Fried Rice [BEEF]` 回落命中 `tom yum` |
| **Opus P0-3 / P1-5** `Not Vegetarian` 与 `(V)` 冲突压制 `laksa` 风险 | **P0 / P1** | **已修复** | `tier2.py` 识别 `Not Vegetarian`/`非素` 且在已有肉类命中时不因 `(V)` 跳过海鲜风险；新增实库不变量与单测 |
| **Astra B1 / B2 / T2 / Opus P1-1 / P2-4** 盲标嵌套泄漏、假 `acceptance_passed`、缺文件退出 0 与缺批次号 | **P0 / P1** | **已修复** | 严格 10 键 + 4 键 `gold` 白名单、禁重复键、类型/枚举校验、门槛校验与 `acceptance_passed=False`、缺文件/失败退出 2 并原子覆写失败报告、独立 `price-audit`、报告记录 `mining_run_id` |
| **Astra D1 / D2 / D4 / Opus P2-2** 上游 `MEMBER_ONLY`/`PROMO` 被弱化、粘性 `UNKNOWN`、连字符/分钟与旧快照 `STANDARD` | **P0 / P1** | **已修复** | `phase0.py` 单调优先级 + 粘性 `UNKNOWN` + 描述/连字符/分钟正则；`import_catalog.py` 精确窗口正则、不弱化 `PROMO`、冲突 `STANDARD` 降 `UNKNOWN` |
| **Astra D3 / D6 / Opus P1-4** SQLite V5 非原子 DDL 与完整性检查 | **P0 / P1** | **已修复** | `migrate.py` 显式 `BEGIN IMMEDIATE` 原子事务、先 `foreign_key_check` 后记账、拒未提交事务、`ALREADY_APPLIED` 校验对象完整性；新增失败回滚/重试/FK 阻断单测 |
| **Astra A3 / A4 / Opus P1-6** 导入器反模式误改、局部阴性兜底与招牌寿司/高汤词典 | **P1** | **已修复** | `import_catalog.py` 与 `CatalogValidation.java` 同步 `FISH_MASK`；`guard.py`/`reduce.py` 只补 `UNKNOWN` 并写可追溯证据；补 `California/Volcano` 卷、`agedashi`/`dashimaki` + `kombu dashi` 屏蔽 |
| **Astra D5 / Opus P1-2 / E1 / E2** 独立 MySQL dump、`verify_db.py`、同日重跑 FK 与混合批次 | **P1** | **已修复** | 导出脚本附独立 V5 DDL 并入 `verify_db.py`（52/52 PASS）；`reduce.py` upsert `mining_run` + 原子替换 canonical DB；`run_pipeline.py` 内容哈希 + 留存 `HUMAN_VERIFIED`；`import_catalog.py` 校验同批 `mining_run_id` |
| **Astra B3 / C2 / D7 / T1 / T3 / Opus P2-1..P2-7** 文档口径、提交哈希与测试卫生 | **P1 / P2** | **已修复** | 修正真实 commit 哈希、历史分母、`GUEST`/离线视图边界、`CatalogSearchTest` 数据清理与行数断言；`strict_filter.py` 强制非空约束并支持快照绑定 |
| **Astra B4 / Opus P1-3 / P1-7 / P2-3** 留出集重采样、跨 release 核实结转、盲标闭环与 `GUEST` 预算档统一 | **P1 / P2** | **已落地** | `eval_gold_set.py` 保底覆盖全部分层 + 三轮 300 规格隔离盲标推动 `allergens:1.7.0` 零样本达标（P 95.31% / R 89.34%）；Flyway `V10` + `ReleaseCarryForward` 落地内容指纹与风险门控结转；Python/Java 统一计入 `GUEST`（Sundeck `22_TO_30`） |

---

## 10. 最终验证记录

| 验证项 | 命令 | 结果 |
| --- | --- | --- |
| **本地 V5 管线重算** | `python3 services/enrichment/run_pipeline.py` | **PASS**（`v5.0.0-neon`，`allergens:1.7.0`，9,095 规格，61,411 条证据，Sundeck `22_TO_30`，0 次外部 LLM 调用） |
| **Enrichment 单元测试与全库不变量** | `PYTHONPATH=. pytest -v services/enrichment/tests/` | **160 / 160 PASS**（146 项合成回归 + 14 项本地主库不变量） |
| **多格式数据库一致性校验** | `python3 services/annotation/verify_db.py` | **52 / 52 PASS（TOTAL FAILURES: 0）**（含 SQLite V5 与独立 MySQL V5 DDL 校验） |
| **目录导入器只读校验** | `python3 tools/catalog-release/import_catalog.py` | **PASS**（`expectedRestaurants=99`，`expectedOffers=9910`，`rulesVersion=allergens:1.7.0|cuisines:1.0.0`，同批一致，反模式 0 误改） |
| **盲标门禁 / 价格复核 / Round 3 零样本终测** | `eval_gold_set.py` / `price-audit` / `evaluate --gold ...20261215_reviewed.json` | 默认退出码 **`2`** 拒收；`price-audit` 退出码 **`0`**（10/10 一致，含 Sundeck `AUD 28.00`）；Round 3 零样本终测退出码 **`0`**（蛋白 P 95.31%、过敏原 R 89.34%，`PENDING_INDEPENDENCE_AUDIT`） |
| **Java 集成测试（MySQL 8.4 + Flyway V1–V10）** | `services/business-api`: `./mvnw -B -ntp test` + Java 21 `spotless:check` | **32 / 32 PASS**（含 V9/V10 迁移、C1 大小写/重音隔离、跨 release 核实结转与复核队列、P0-C、P0-D、ArchUnit、OpenAPI 快照、Spotless 全绿） |
