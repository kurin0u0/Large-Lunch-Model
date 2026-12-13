# Large-Lunch-Model：数据挖掘 V5 规范与 P0 修复说明

- **文档版本**：v1.1（正式规范）
- **日期**：2026-12-13（Australia/Sydney）
- **作者**：Neon
- **代码基线**：`origin/main`（V5 核心修复已合入 `85672a4`，含 `bd71919` / `c10ee54` / `e572da3` / `1fdf225`）
- **实测批次**：`run_v5_20261213_e46694cb`（`pipeline_version = v5.0.0-neon`，`rules_version = allergens:1.4.0|cuisines:1.0.0`，**0 次外部 LLM 调用**）
- **目标读者**：后端工程师（Java / Spring Boot / MyBatis）、前端工程师（Next.js / TypeScript）、算法与 AI 工程师（Python / FastAPI）、数据审核与运营团队、运维与 DBA 工程师
- **上位与同级规范**：[V4 复核与后端开发提案（Opus）](backend-development-proposal-opus.md)、[数据挖掘与忌口过敏原增强规范（V4）](data-mining-enrichment-spec.md)、[最终后端设计（Astra）](backend-final-astra.md)、[目录与发布 API](catalog-api.md)、[Agent 工作流规范](agent-workflow.md)

---

## 1. 范围与 `origin/main` 审计结论

### 1.1 任务范围

本规范定义并验收针对 [Opus V4 复核提案](backend-development-proposal-opus.md) 第 1 部分与 §2.4 提出的 **4 个 P0 数据挖掘与安全缺陷**（`P0-A`、`P0-B`、`P0-C`、`P0-D`）的完整 V5 修复方案与跨团队契约：

1. **逐项审计基线**：核实 `origin/main` 既有提交（Astra `e74f8f9`、`540f114` 以及 Flyway `V5`–`V8`）已经修复了什么、仍遗漏什么，避免重复造轮子。
2. **补齐全部遗留缺陷与双端回归测试**：覆盖 Python 挖掘管线（`services/enrichment/`）、SQLite V5 Schema 迁移、目录导入校验器（`tools/catalog-release/import_catalog.py`）以及 Java/MySQL 8.4 集成测试（`services/business-api/`）。
3. **严格遵守迁移不可变红线**：**不修改已有的 Flyway `V1`–`V8` 迁移脚本**。经核实，MySQL `V5__catalog_releases.sql` 已包含 `prices.price_condition DEFAULT 'UNKNOWN'`、`chk_prices_condition` 约束及 `facet_verification` 表，因此 MySQL 无需新增 `V9` 迁移；SQLite 侧通过新增校验和受控的 `V5__catalog_releases_and_strict_verification` 迁移实现 1:1 语义对齐，同时保持 V4 校验和不变。

### 1.2 `origin/main`（V5 合入前）审计总览：已修 vs V5 补齐

| 问题 | V5 前 `main`（`4762974`）已修部分 | V5 前仍存在的问题 | V5（Neon）补齐内容 |
| --- | --- | --- | --- |
| **P0-A** 刺身/寿司与海鲜过敏原漏标 | `allergens_and_proteins.yaml` v1.3.0 新增 `salmone`、`sashimi/chirashi/nigiri/seafood`；`guard.py` 新增 `guard_unspecified_seafood`；`import_catalog.py` 与 `CatalogValidation.java` 增补鱼类/海鲜检查 | 1) 本地主库仍停留在 `v4.0.0-opus`（`allergens:1.2.0`）；2) 词典仍漏 `fishballs`/`fishcakes`、`flatfish`、`flounder`、`crabstick`、`maguro`、`assorted sushi`、`shellfish`（含 `Satay (Contains Shellfish)` 的 `VEGETABLE` 规格）、`crawfish`、`鲮鱼`/`炸鱼仔`、`gyokai`、`siomay`/`batagor` 及繁体海鲜词；3) `reduce.py` 缺少海鲜兜底防线；4) `test_live_db_invariants.py` 缺少 P0-A 全库不变量 | 规则升级至 `v1.4.0`；`tier1.py` 补全 `contains shellfish` 标签（同时覆盖 `allergen_crustacea` + `allergen_mollusc`）；`reduce.py` 增加海鲜过敏原纵深兜底；重跑全量管线至 `v5.0.0-neon`；新增 29 项合成回归测试 + 2 项全库不变量 |
| **P0-B** 300 菜金标集非盲标 | `sample_stratified_300()` 已剥离预测列并输出 `annotator`/`annotated_at`/`blind`/`guideline_version` 占位；`test_blind_review.py` 验证盲标采样与 `SELF_CHECK_ONLY` 分流；文档初改口径 | `eval_gold_set.py` 对 `blind != true` 文件仍静默返回退出码 `0`，**未将其作为验收拒绝**；`README.md` 与 `docs/data-mining-enrichment-spec.md` 中“自检一致率”措辞与 CLI 命令未同步收紧 | `eval_gold_set.py` 新增 `require_blind` 门禁与 `evaluate_for_acceptance()`，CLI 默认拒绝 `blind != true` / 缺元数据 / 含预测列的文件（返回退出码 `2`），仅 `--allow-self-check` 可查看标记为 `自检一致率` 且 `acceptance_status=REJECTED` 的结果；补齐单测与文档措辞统一 |
| **P0-C** `has_human_verified` 粒度过粗 | MySQL `V5` 已建 `facet_verification` 表；Java `CatalogMapper.xml` 在 `STRICT` 模式已改为按 `attr_key` 精确核验，不读 `has_human_verified` | 1) Java 与 Python 均缺少关键场景测试：当规格已存在 `AUTO` 的 `allergen_peanut=CONFIRMED_ABSENT`（如 `MENU_LABEL`）且仅人工核实了 `protein_chicken` 时，证明 `STRICT` 仍拒绝放行；2) SQLite 缺少 `facet_verification` 表及对应的 Python `STRICT` 过滤实现 | 新增 SQLite V5 `facet_verification` 表与 `services/enrichment/strict_filter.py`；在 `reduce.py` 与 `migrate.py` 明确标注 `has_human_verified` 仅作展示；补齐 Python 与 Java（MySQL 8.4 Testcontainers）双端精确回归测试 |
| **P0-D** `price_condition` 默认 `STANDARD` 与预算污染 | MySQL `V5` 已将 `prices.price_condition` 默认值改为 `UNKNOWN` 并加 `chk_prices_condition`；Java `Offer.eligibleFrom()/eligibleUntil()` 已将 `MEMBER_ONLY`/`UNKNOWN`/`PROMO` 排除出预算 | 1) SQLite `migrate.py` 仍默认 `STANDARD` 且无 `CHECK`；2) `phase0.py` 无条件兜底返回 `STANDARD`，导致实库 1,611 条非 `VALID` 价格、`Zhou Mum Cafe [AFTER_4PM_下午四點之後]` 与 `Lucky Oden（优惠价 $7.9）` 被错写 `STANDARD`；3) `import_catalog.py` 未做空值/非法值/`TIME_WINDOW` 防护；4) 缺少 MySQL V5 默认值与 `MEMBER_ONLY`/`UNKNOWN` 预算排除的自动化测试 | SQLite V5 重建 `prices` 实现 `DEFAULT 'UNKNOWN'` + `CHECK`；`phase0.py` 彻底移除隐式 `STANDARD` 兜底，支持 `TIME_WINDOW`、中文促销与上游受限条件保留；`import_catalog.py` 新增 `normalize_condition()` 严禁隐式写 `STANDARD`；补齐 Python + Java（MySQL 8.4）端到端测试 |

---

## 2. 四个 P0 问题详情与验收标准

### 2.1 P0-A：刺身 / 寿司 / 鱼类与海鲜过敏原漏标

- **现状（V4 实库审计）**：
  - 本地 `data/annotated/large_lunch_annotated.sqlite` 原停留在 `v4.0.0-opus`（`allergens:1.2.0`）。
  - 名称含 `sashimi`/`salmon`/`tuna`/`fish` 等关键词却未标 `allergen_fish` 的规格共 **35 个**（包含 `chirashi`/`nigiri` 广义检索为 41 个），例如 `Sashimi Twelve`、`Assorted Sushi and Sashimi`、`Mixed Sashimi Ceviche`、`Salmone Pasta`、`WONTONS & FISHBALLS SOUP NOODLES`、`Chinese Broccoli with Dried Flatfish`、`Maguro Sushi Nigiri`。
  - `protein_seafood = PRESENT` 但 `allergen_fish`/`allergen_crustacea`/`allergen_mollusc` 三列全为 `UNKNOWN` 的规格共 **29 个**（含 10 个 `It's Time For Thai [MIXED_SEAFOOD]` 规格、刺身拼盘、`Niji Salad`、`Platter D` 与 4 个海蜇冷菜）。
  - 另有 `Niji Sushi Bar Kingsford` 的 `T-Crabstick Sushi`、`Sushi Ten`（`10 pcs assorted sushi`）、`Hoh Won` 的 `SPICY WHOLE FLOUNDER`、`Tasty Eating House` 的 `鲮鱼油麦菜`、`The Best Taste of Asia` 的 2 道 `炸鱼仔` 椰浆饭、`Manpuku` 的 `Gyokai Black`、`Betawi's Kitchen` 的 `Siomay Batagor` 以及 `Paddy Chans` 的 `Satay (Contains Shellfish)`（含 `VEGETABLE` 规格与描述行）存在鱼类或贝甲类漏标。
- **根因**：
  1. `allergens_and_proteins.yaml` 中鱼类与海鲜词典未覆盖连写复数（`fishballs`/`fishcakes`/`crabsticks`）、日文鱼名（`maguro` 等）、扁鱼/比目鱼（`flatfish`/`flounder`）、中文鱼种/繁体词（`鲮鱼`/`鱼仔`/`魚片`/`三文魚`）、`assorted sushi` 与 `shellfish`/`crawfish`。
  2. `tier2.py` 在 `is_veg_variant = True` 时会跳过动物过敏原 `likely` 规则，导致菜名明确带 `(Contains Shellfish)` 的 `[VEGETABLE]` 规格未能获得 `allergen_mollusc` 预警。
  3. `reduce.py` 缺少与 `guard.py` 一致的海鲜蛋白→海鲜过敏原纵深不变量检查。
- **修复内容**：
  1. [allergens_and_proteins.yaml](../services/enrichment/rules/allergens_and_proteins.yaml) 升级至 **`1.4.0`**：
     - `allergen_fish.confirmed` 与 `protein_seafood.present` 补齐 `fish\s*balls?`、`fish\s*cakes?`、`flatfish`、`flounder`、`crab\s*sticks?`、`maguro`/`negitoro`/`otoro`/`chutoro`/`saba`/`kanpachi`/`anago`/`katsuo`、`鲮鱼`/`鯪魚`、`鱼仔`/`魚仔` 及繁体海鲜词；
     - `allergen_fish.likely` 补齐 `ceviche`、`gyokai`、`siomay`、`batagor`、`assorted\s+sushi`、`sushi\s+(?:platter|set|combo|box|assortment)`；
     - `allergen_crustacea.confirmed` 补齐 `crawfish` 及繁体词；`allergen_crustacea.likely` 与 `allergen_mollusc.likely` 补齐 `shellfish`；
     - `masks.fish` 补充繁体 `魚香`，并继续保留 `Avocado/Inari/Kappa/Cucumber Nigiri`、`Vegan Fish`、`鱼香`/`fish flavor` 屏蔽，不误伤纯素寿司与鱼香菜。
  2. [tier1.py](../services/enrichment/tier1.py)：为 `contains shellfish`（文本标签与 `menu_label_raw_json`）同时提取 `allergen_crustacea = CONFIRMED_PRESENT` 与 `allergen_mollusc = LIKELY_PRESENT`（作为显式 `MENU_LABEL`，不受 `VEGETABLE` 规格屏蔽）。
  3. [reduce.py](../services/enrichment/reduce.py)：在 `reduce_and_persist()` 中增加海鲜纵深兜底——若 `protein_seafood IN ('PRESENT', 'LIKELY_PRESENT')` 且三项海鲜过敏原均为 `UNKNOWN`，三列统一置 `LIKELY_PRESENT`。
  4. 新增回归与全库不变量测试：[test_v5_p0_fixes.py](../services/enrichment/tests/test_v5_p0_fixes.py)（27 项参数化刺身/寿司/鱼类/混合海鲜全链路用例 + `shellfish`/`crawfish` + `reduce` 兜底用例）与 [test_live_db_invariants.py](../services/enrichment/tests/test_live_db_invariants.py)（`test_p0_a_seafood_protein_always_implies_marine_allergen`、`test_p0_a_all_sashimi_sushi_and_fish_variants_are_non_absent`）。
- **验收标准（全部通过）**：
  - 全库 `protein_seafood IN ('PRESENT', 'LIKELY_PRESENT')` 且三项海鲜过敏原全为 `UNKNOWN` 的规格数 **= 0**（修复前 29）。
  - 全部真实刺身/寿司/鱼类规格的 `allergen_fish` 均为 `CONFIRMED_PRESENT` 或 `LIKELY_PRESENT`（实库重算后 `CONFIRMED_PRESENT = 761`、`LIKELY_PRESENT = 587`、`CONFIRMED_ABSENT = 0`）。
  - 广义 `LIKE '%fish%'` 中仍保持 `allergen_fish = UNKNOWN` 的 14 行全部经核实为非鳍鱼或显式反模式屏蔽：6 条小龙虾（`Crayfish`/`Crawfish`，均已标 `allergen_crustacea = CONFIRMED_PRESENT`）、5 条 `Satay Sauce (Contains Shellfish)`（均已标 `allergen_crustacea = CONFIRMED_PRESENT` 与 `allergen_mollusc = LIKELY_PRESENT`）、1 条 `Vegan Fish` 与 2 条 `鱼香茄子`。
  - 反模式回归：`Avocado Nigiri`、`Kappa roll`、`Inari nigiri`、`Vegan Fish`、`鱼香茄子` 均保持 0 误报。

---

### 2.2 P0-B：300 条金标集非盲标与验收拦截

- **现状**：
  - V4 阶段历史文件 `gold_sample_300_raw.json` 直接包含模型预测列，历史 `gold_set_300.json` 缺少 `annotator`/`annotated_at`/`blind`/`guideline_version` 字段且 280/300 条蛋白结果与模型预测完全重合。
  - V5 前 `main` 已改造采样器移除预测列并增加元数据占位，但 `eval_gold_set.py` 仍仅在报告中降级为 `SELF_CHECK_ONLY` 并以退出码 `0` 结束，未从程序入口硬拒绝 `blind != true` 金标作为验收依据。
- **根因**：
  - 评估函数缺少强制盲标验收模式（`require_blind`），CLI 默认允许非盲标文件成功退出，容易在自动化或人工复用时被误读为有效验收通过。
- **修复内容**：
  1. [eval_gold_set.py](../services/enrichment/eval_gold_set.py)：
     - `_declares_blind_review()` 扩展检查，拦截任何 `protein_*`、`allergen_*`、`cert_*`、`pred_*`、`predicted_*`、`spice_level`、`portion_class` 预测列泄漏，要求 `blind is True`、非空 `annotator` / `guideline_version` 及带时区 ISO 8601 `annotated_at`。
     - `evaluate_gold_file(conn, gold_path, *, require_blind=False)` 与 `evaluate_for_acceptance(conn, gold_path)`：
       - 当 `require_blind=True` 且存在任意一条 `blind != true`、元数据无效、含预测列或未匹配规格时，**直接抛出 `ValueError("Blind acceptance rejected: ...")`**；
       - 当 `require_blind=False` 时，显式返回 `evaluation_mode = "SELF_CHECK_ONLY"`、`metric_label = "自检一致率"`、`acceptance_status = "REJECTED"`、`acceptance_passed = False`、`rejection_reason = ...`，且报告 JSON 中**严禁出现 `precision` / `recall` / `f1` 键**。
     - CLI `main()` 默认以 `require_blind=True` 运行，拒绝非盲标文件并返回非零退出码 **`2`**；仅当显式传入 `--allow-self-check` 时才允许查看历史自检一致率。
  2. [test_blind_review.py](../services/enrichment/tests/test_blind_review.py)：补充 8 组参数化拒绝用例（`blind=False`、`blind=None`、`blind="true"`、空 `annotator`、无时区 `annotated_at`、缺 `guideline_version`、含 `allergen_fish` / `pred_allergen_fish` 预测列）以及 CLI 默认返回退出码 `2` 的测试。
  3. 文档口径统一：更新 [README.md](../README.md) 与 [docs/data-mining-enrichment-spec.md](data-mining-enrichment-spec.md)，将既有 95.36% / 96.92% 统一改称**“自检一致率”**并同步 CLI 示例。
- **验收标准（全部通过）**：
  - `python3 services/enrichment/eval_gold_set.py` 针对本地历史 `gold_set_300.json` 实测返回退出码 **`2`** 并输出 `Blind acceptance rejected`。
  - `python3 services/enrichment/eval_gold_set.py --allow-self-check` 输出 `evaluation_mode = "SELF_CHECK_ONLY"`、`metric_label = "自检一致率"`、`acceptance_status = "REJECTED"`，无 `precision`/`recall` 字段，且 10 家门店中位价复核 `10 / 10` 一致。

---

### 2.3 P0-C：人工核实粒度过粗（`facet_verification` vs `has_human_verified`）

- **现状**：
  - `dish_filter_facets.has_human_verified` 表示“该规格下任意 1 个属性经过人工审核”。若 `STRICT` 模式使用 `has_human_verified = 1 AND allergen_peanut = 'CONFIRMED_ABSENT'`，则人工仅审核 `protein_chicken` 后，来自 `AUTO`（如 `MENU_LABEL`）的 `allergen_peanut = CONFIRMED_ABSENT` 会被错误放行。
  - V5 前 `main` 已在 MySQL `V5__catalog_releases.sql` 建立 `facet_verification` 表并在 Java `CatalogMapper.xml` 切换为按属性核实，但：
    1. 原 `CatalogReleaseTest` 测试用例的 `demo-curry/CHICKEN` 并未在 `payload.facets` 携带 `AUTO` 的 `allergen_peanut = CONFIRMED_ABSENT`，未能直接证明上述越权路径被阻断；
    2. SQLite 侧尚未落地 `facet_verification` 表与对应的 `STRICT` 查询契约实现。
- **根因**：
  - 宽表布尔标志无法表达逐属性、逐发布版本的核实语义；两端缺少针对“核蛋白不放行 AUTO 过敏原 ABSENT”的精确回归测试。
- **修复内容**：
  1. [migrate.py](../services/enrichment/migrate.py)：新增校验和受控的 SQLite V5 迁移 `V5__catalog_releases_and_strict_verification`，创建与 MySQL V5 同构的 `facet_verification(release_id, dish_id, variant_key, attr_key, verified_value, verified_by, verified_at, evidence_ref)` 表及索引。
  2. [strict_filter.py](../services/enrichment/strict_filter.py)：新增 `strict_filter_variants(conn, release_id=..., allergens=..., diets=...)`，严格按 `facet_verification` 的精确 `(release_id, dish_id, variant_key, attr_key, verified_value)` 过滤，**绝不读取 `has_human_verified` 或未核实的 `AUTO` facet**。
  3. [reduce.py](../services/enrichment/reduce.py)：明确注释 `has_human_verified` 仅作展示标记。
  4. 双端回归测试：
     - Python：[test_v5_p0_fixes.py](../services/enrichment/tests/test_v5_p0_fixes.py) 中 `test_p0_c_strict_rejects_auto_peanut_absent_when_only_protein_chicken_is_verified`；
     - Java（真实 MySQL 8.4 + MyBatis）：[CatalogReleaseTest.java](../services/business-api/llm-bootstrap/src/test/java/com/largelunch/catalog/CatalogReleaseTest.java) 中 `strictAllergenModeRejectsAutoConfirmedAbsentWhenOnlyProteinIsVerified()`。
- **验收标准（全部通过）**：
  - 当规格具备 `AUTO` 的 `allergen_peanut = CONFIRMED_ABSENT` 且人工仅核实 `protein_chicken = PRESENT`（即使宽表 `has_human_verified = 1`）时，Python 与 Java 的 `STRICT` 过敏原查询均返回空集（Java 返回 `emptyReason = STRICT_NO_VERIFIED_DATA`）。
  - 核实 `allergen_peanut = CONFIRMED_PRESENT` 时仍返回空集。
  - 仅当同一 `release_id` 的 `facet_verification` 存在 `(dish_id, variant_key, 'allergen_peanut', 'CONFIRMED_ABSENT')` 时才放行，且不跨 `release_id` 泄漏。

---

### 2.4 P0-D：`price_condition` 默认 `UNKNOWN`、禁止隐式写 `STANDARD` 与预算排除

- **现状**：
  - Flyway V4 迁移将 `prices.price_condition` 默认值设为 `STANDARD`，导致未经 Phase 0 清洗的新入库会员价或未知条件价被当作标准价进入预算。
  - V5 前 `main` 已在 MySQL `V5__catalog_releases.sql` 将默认值改为 `UNKNOWN` 并增加 `chk_prices_condition`，但：
    1. SQLite `migrate.py` 仍默认 `STANDARD` 且无 `CHECK` 约束；
    2. `phase0.py` 的 `classify_price_condition()` 末尾直接 `return "STANDARD"`，导致实库 **1,611 条非 `VALID` 报价**（`145 OBSCURED_IN_IMAGE`、`1,446 UNPRICED`、`20 ZERO_REQUIRES_OPTIONS`）、`Zhou Mum Cafe | 周媽拼盤飯 [AFTER_4PM_下午四點之後]`（\$6.80）以及 `Lucky Oden | 大黑冻 烧仙草`（`price_raw_text = '优惠价 $7.9'`）均被错写为 `STANDARD`；
    3. `import_catalog.py` 未拒绝非法 `price_condition`，未处理空值降级为 `UNKNOWN`，也未处理 `TIME_WINDOW` 到 `BEFORE_4PM`/`AFTER_4PM` 的映射；
    4. 缺少直接验证 MySQL V5 默认值 `UNKNOWN`、`CHECK` 约束以及 `MEMBER_ONLY`/`UNKNOWN` 低价不进预算的 Java 集成测试。
- **根因**：
  - SQLite DDL、Phase 0 分类器和导入脚本在默认值与兜底分支采用了不安全的“乐观默认 `STANDARD`”策略。
- **修复内容**：
  1. [migrate.py](../services/enrichment/migrate.py)：SQLite V5 迁移按 SQLite 官方表重建流程升级 `prices`，设置 `price_condition TEXT NOT NULL DEFAULT 'UNKNOWN' CHECK (price_condition IN ('UNKNOWN','STANDARD','GUEST','TIME_WINDOW','MEMBER_ONLY','PROMO'))`，保留全部外键、索引与视图。
  2. [phase0.py](../services/enrichment/phase0.py)：重构 `classify_price_condition()`，彻底取消隐式 `STANDARD` 兜底：
     - 将 `variant_key` 下划线替换为空格以正确匹配 `BEFORE_4PM_*` / `AFTER_4PM_*`；
     - 识别 `MEMBER_ONLY`、`GUEST`、`TIME_WINDOW`（中英文 `before/after Xpm`、`lunch/dinner only`、`下午四点前/后`）、`PROMO`（含 `price_raw_text` 中的 `特价`/`优惠`）；
     - 遇到歧义条件（`senior`/`concession`/`club price`/`with purchase`/`仅限` 等）直接返回 `UNKNOWN`；
     - 保留上游已标记的受限条件（`MEMBER_ONLY`/`GUEST`/`TIME_WINDOW`/`PROMO`），绝不覆盖回 `STANDARD`；
     - 非 `VALID` 价格或非白名单渠道（`UBER_EATS`/`GOOGLE_MAPS`）一律返回 `UNKNOWN`；
     - **仅当** `price_status == 'VALID'`、`source_channel ∈ {UBER_EATS, GOOGLE_MAPS}` 且无任何受限/歧义线索时，才显式写入 `STANDARD`。
  3. [import_catalog.py](../tools/catalog-release/import_catalog.py)：新增 `normalize_condition()`——空值映射为 `UNKNOWN`，非法枚举抛错，非 `VALID` 行的历史 `STANDARD` 降级为 `UNKNOWN`，`PROMO`/`TIME_WINDOW` 按 `BEFORE_4PM`/`AFTER_4PM` 前缀精确映射，无明确时间窗边界的 `TIME_WINDOW` 映射为 `UNKNOWN`（不进入预算）。
  4. 双端测试：
     - Python：[test_guard_and_phase0.py](../services/enrichment/tests/test_guard_and_phase0.py)、[test_v5_p0_fixes.py](../services/enrichment/tests/test_v5_p0_fixes.py)（SQLite V5 默认 `UNKNOWN`、`CHECK` 拒绝、`v_strict_budget_candidates`/`compute_restaurant_price_profiles`/`compute_restaurant_type_medians` 排除 `MEMBER_ONLY` 与 `UNKNOWN`、`phase0` 不覆写、`import_catalog.normalize_condition` 校验）、[test_live_db_invariants.py](../services/enrichment/tests/test_live_db_invariants.py)；
     - Java（真实 MySQL 8.4）：[CatalogSearchTest.java](../services/business-api/llm-bootstrap/src/test/java/com/largelunch/catalog/CatalogSearchTest.java) 中 `v5PriceConditionDefaultsToUnknownAndExcludesMemberOrUnknownFromBudget()`。
- **验收标准（全部通过）**：
  - SQLite 与 MySQL 8.4 省略 `price_condition` 插入新行时均自动落库为 **`UNKNOWN`**，写入非法值均触发约束异常。
  - 本地全库重算后分布：`STANDARD = 8,146`、`UNKNOWN = 1,611`（全部非 `VALID` 行）、`GUEST = 107`、`MEMBER_ONLY = 84`、`TIME_WINDOW = 4`（Zhou Mum Cafe 4 条 4pm 规格）、`PROMO = 1`（Lucky Oden 优惠价）；0 条非 `VALID` 或 `4pm` 价格被标为 `STANDARD`。
  - `MEMBER_ONLY` 与 `UNKNOWN` 报价（即使有效、新鲜且低至 \$5.00）均不进入预算查询、候选器、门店主菜中位价及 `v_strict_budget_candidates`。

---

## 3. V5 数据库 Schema 对齐与实库变化（V4 → V5）

### 3.1 SQLite V5 与 MySQL Flyway V5 语义对齐

MySQL 权威 DDL 保持 [V5__catalog_releases.sql](../services/business-api/src/main/resources/db/migration/V5__catalog_releases.sql) 不可变，SQLite 侧通过 [migrate.py](../services/enrichment/migrate.py) 新增受校验和保护的 `V5__catalog_releases_and_strict_verification` 实现 1:1 语义一致：

```mermaid
erDiagram
    dishes ||--o{ prices : "price_condition DEFAULT 'UNKNOWN' + CHECK"
    dishes ||--o{ dish_filter_facets : "1:N 规格级筛选宽表 (has_human_verified 仅展示)"
    dishes ||--o{ facet_verification : "1:N 按(release_id, dish_id, variant_key, attr_key)逐属性核实"
    mining_run ||--o{ item_attribute_evidence : "追加写证据事实源"
    mining_run ||--o{ dish_filter_facets : "确定性重建"
```

| Schema 对象 | MySQL（Flyway V5，未改动） | SQLite（`migrate.py` V5 新增） | 语义契约 |
| --- | --- | --- | --- |
| `prices.price_condition` | `DEFAULT 'UNKNOWN'` + `chk_prices_condition` | 表重建 `DEFAULT 'UNKNOWN'` + `CHECK (price_condition IN ('UNKNOWN','STANDARD','GUEST','TIME_WINDOW','MEMBER_ONLY','PROMO'))` | 缺省或未知条件永不隐式落为 `STANDARD` |
| `facet_verification` | `PRIMARY KEY (release_id, dish_id, variant_key, attr_key)` + `FK(release_id)` | 同构主键 `(release_id, dish_id, variant_key, attr_key)` + `FK(dish_id)` + `idx_fv_release_variant` | `STRICT` 过敏/饮食认证唯一放行依据 |
| `dish_filter_facets.has_human_verified` | 非 `STRICT` 判断字段 | 保留作展示标记，禁止用于 `STRICT` | 仅表达“该规格存在至少 1 个已审属性” |
| `schema_migrations` | 由 Flyway `flyway_schema_history` 管理（V1–V8） | 新增 `V5__catalog_releases_and_strict_verification`（SHA-256 `6fc1ea5f583d...`），V4 校验和 `59d3f139c46c...` 保持不变 | 幂等升级、防漂移 |

### 3.2 本地主库实测分布变化（V4 `v4.0.0-opus` → V5 `v5.0.0-neon`）

| 指标（N = 99 门店 / 9,095 规格 / 9,953 报价） | V4 历史实库 | V5 重算实库 | 变化说明 |
| --- | ---: | ---: | --- |
| `item_attribute_evidence` 总行数 | 43,962 | **44,278** | +316 条新增鱼类/贝甲/兜底证据 |
| `allergen_fish`（`CONFIRMED_PRESENT` / `LIKELY_PRESENT`） | 740 / 403 | **761 / 587** | **+205** 个鱼类/刺身规格完成风险标注，`CONFIRMED_ABSENT = 0` |
| `allergen_crustacea`（`CONFIRMED_PRESENT` / `LIKELY_PRESENT`） | 657 / 375 | **658 / 393** | +19（补齐 `crawfish` 与 `shellfish`） |
| `allergen_mollusc`（`CONFIRMED_PRESENT` / `LIKELY_PRESENT`） | 343 / 271 | **343 / 297** | +26（补齐 `shellfish` 与混合海鲜兜底） |
| `protein_seafood` 阳性但三类海鲜过敏原全 `UNKNOWN` | 29 | **0** | 全部闭环（含 4 条海蜇走 `guard_unspecified_seafood`） |
| `prices.price_condition = STANDARD` | 9,759 | **8,146** | 移出 1,611 非 `VALID` 行、1 条 `AFTER_4PM`、1 条中文 `优惠价` |
| `prices.price_condition = UNKNOWN` | 0 | **1,611** | 全部非 `VALID` 报价显式归为 `UNKNOWN` |
| `prices.price_condition = TIME_WINDOW` | 0 | **4** | Zhou Mum Cafe 全部 4 条 `BEFORE_4PM`/`AFTER_4PM` 规格 |
| `prices.price_condition = PROMO` | 3 | **1** | Lucky Oden `大黑冻 烧仙草`（`优惠价 $7.9`） |
| `prices.price_condition = GUEST` / `MEMBER_ONLY` | 107 / 84 | **107 / 84** | Sundeck 条件价稳定隔离 |
| `dish_filter_facets.has_conflict = 1` | 50 | **54** | +4 条新增鱼类/标签冲突进入人工复核队列 |

---

## 4. 盲标流程（Blind Review SOP）

1. **生成空白盲标工作表（本地执行，文件保持 gitignored，不入库 Git）**：
   ```bash
   python3 services/enrichment/eval_gold_set.py sample
   ```
   - 产出 `data/annotated/enrichment/gold_sample_300_blind.json`（若文件已存在将拒绝覆盖，须先归档旧表）。
   - 按 `cuisine_group × dish_type` 分层抽取 300 条规格并随机打乱顺序，仅包含 `dish_id`、`variant_key`、`name_original`、`description`、`variant_label` 与 5 个空白标注字段：`annotator`、`annotated_at`、`guideline_version`、`blind`、`gold`，**完全不含任何预测列、分层标签、热度分或派生翻译**。
2. **独立人工盲标**：
   - 将空白工作表副本交给**未查看模型预测与规则输出**的审核者（建议优先完成 100 条高风险分层：海鲜、花生、坚果、麸质）。
   - 审核者逐条填写：
     - `annotator`：非空审核者标识；
     - `annotated_at`：带时区的 ISO 8601 时间戳（例如 `2026-12-13T14:30:00+11:00` 或 `...Z`）；
     - `guideline_version`：本次盲标指南版本号（例如 `v5-blind-1.0`）；
     - `blind`：仅实际盲标时填布尔值 `true`；
     - `gold`：`{"proteins": [...], "allergens_positive": [...], "spice_level": "...", "portion_class": "..."}`（未知风险不得填作核实不含）。
3. **运行严格盲标验收评估**：
   ```bash
   python3 services/enrichment/eval_gold_set.py evaluate --gold data/annotated/enrichment/reviewed_blind.json
   ```
   - 只要任一条存在 `blind != true`、元数据缺失/无时区、泄漏任意预测列或规格缺失，命令立即返回退出码 **`2`** 并拒绝验收。
   - 全部条目满足盲标格式声明时，输出 `evaluation_mode = "BLIND_REVIEW_DECLARED"` 与 `Precision / Recall / F1`，并保留 `independence_verified = false` 提示须由团队复核独立性。
   - 如仅需回溯历史非盲标文件，须显式加 `--allow-self-check`，结果固定标记 `evaluation_mode = "SELF_CHECK_ONLY"`、`metric_label = "自检一致率"` 与 `acceptance_status = "REJECTED"`。
4. **与线上核实表的边界**：盲标评估集仅用于离线评测管线质量，**绝不自动写入 `facet_verification`**，也不直接放行 `STRICT` 模式。

---

## 5. 指标口径

| 指标名称 | 适用场景 | 计算口径 | 能否作为上线验收依据 |
| --- | --- | --- | :---: |
| **自检一致率（Self-Check Agreement）** | 历史非盲标 300 菜样本（`blind != true` 或采样含预测列） | `SELF_CHECK_ONLY` 下对全部匹配规格的所有标签位计算二元一致率（含双方均为阴性的字段）；历史 V4 报告的 **95.36% / 96.92%** 与 V5 重算后的自检二元一致率（蛋白 99.44%、过敏原 99.36%）均属此口径 | **严禁作为验收依据**（必然高估真实表现，无法发现系统性漏标） |
| **盲标蛋白 Precision / Recall / F1** | 独立人工盲标集（全部条目 `blind = true`、零预测列、独立性经复核） | 6 项 `protein_*` 微平均与分标签 TP/FP/FN（阳性 = `PRESENT`），分母为 0 输出 `null`；验收门槛：蛋白 **Precision ≥ 95.0%** | **可作为验收依据**（当前待独立人工盲标完成） |
| **盲标过敏原阳性 Precision / Recall / F1** | 同上 | 12 项 FSANZ PEAL `allergen_*` 微平均与分标签 TP/FP/FN（阳性 = `CONFIRMED_PRESENT` 或 `LIKELY_PRESENT`）；验收门槛：过敏原阳性 **Recall ≥ 85.0%** | **可作为验收依据**（当前待独立人工盲标完成） |
| **安全红线不变量** | `guard.py` + `test_live_db_invariants.py` + `verify_db.py` + Java 集成测试 | 全库越权 `CONFIRMED_ABSENT` = 0、越权认证 = 0、`LOW` OCR 标签 = 0、海鲜蛋白无海鲜过敏原 = 0、非 `VALID`/`4pm` 误标 `STANDARD` = 0、PII 违规 = 0、外键错误 = 0 | **强制阻断门槛（必须 100% PASS）** |

---

## 6. 跨团队契约（后端 / 导入器 / 前端 / AI / 运维）

### 6.1 价格条件映射与预算准入契约（DB → `import_catalog.py` → Java）

| DB `prices.price_condition` | `variant_key` 前缀 / `price_status` | `import_catalog.py` 输出 `condition` | Java `eligibleFrom` / `eligibleUntil` | 是否允许进入预算查询与推荐候选 |
| --- | --- | --- | --- | :---: |
| `STANDARD` | `price_status = VALID` | `STANDARD` | `0` / `1440` | **是**（需同时满足新鲜度与非占位） |
| `STANDARD`（历史脏行） | `price_status != VALID` | 强制降级为 `UNKNOWN` | `null` / `null` | **否** |
| `GUEST` | `price_status = VALID` | `GUEST` | `0` / `1440`（SQLite 中位价仍保守排除） | Java 视渠道窗口放行；本地门店预算档保守排除 |
| `TIME_WINDOW` / `PROMO` | `BEFORE_4PM*` | `BEFORE_4PM` | `0` / `960` | 仅 16:00 前预算查询可见 |
| `TIME_WINDOW` / `PROMO` | `AFTER_4PM*` | `AFTER_4PM` | `960` / `1440` | 仅 16:00 后预算查询可见 |
| `TIME_WINDOW`（无边界） | 其它 | 降级为 `UNKNOWN` | `null` / `null` | **否** |
| `MEMBER_ONLY` | 任意 | `MEMBER_ONLY` | `null` / `null` | **否（永不进预算）** |
| `PROMO`（无时段） | 其它 | `PROMO` | `null` / `null` | **否** |
| `UNKNOWN` / `NULL` / 空串 | 任意 | `UNKNOWN` | `null` / `null` | **否（永不进预算）** |

### 6.2 严格模式（`STRICT`）过滤契约

- **Java（MyBatis `CatalogMapper.xml`）**与 **Python（[strict_filter.py](../services/enrichment/strict_filter.py)）** 保持完全一致语义：
  - 过敏原排除：仅认可 `facet_verification(release_id, dish_id, variant_key, 'allergen_<k>')` 的 `verified_value = 'CONFIRMED_ABSENT'`；
  - 饮食认证：仅认可 `facet_verification(release_id, dish_id, variant_key, 'cert_<k>')` 的 `verified_value = 'CONFIRMED_PRESENT'`；
  - 严禁读取 `dish_filter_facets.has_human_verified` 或未核实的 `AUTO`（含 `MENU_LABEL`）字段来放行 `STRICT` 请求；零结果时返回明确 `emptyReason = STRICT_NO_VERIFIED_DATA`。

### 6.3 本地复现与验收命令

```bash
# 1. 运行全量 V5 数据挖掘管线（SQLite V5 迁移 + Phase 0 + Tier 1/2 + Guard + Reduce + 多格式导出）
python3 services/enrichment/run_pipeline.py

# 2. 运行全部 128 项 enrichment 单元测试与本地主库不变量
PYTHONPATH=. pytest -v services/enrichment/tests/

# 3. 运行 48 项 V1-V5 端到端数据与导出一致性校验，以及目录导入器只读校验
python3 services/annotation/verify_db.py
python3 tools/catalog-release/import_catalog.py

# 4. 盲标验收检查（默认拒绝 blind != true 并返回退出码 2；查看历史自检一致率须加 --allow-self-check）
python3 services/enrichment/eval_gold_set.py
python3 services/enrichment/eval_gold_set.py --allow-self-check

# 5. 运行 Java 全套 30 项集成测试（需 Java 21 与 Docker）
(cd services/business-api && ./mvnw -B -ntp verify)
```

---

## 7. V5 变更文件与代码索引

| 路径 | 归属问题 | 变更摘要 |
| --- | :---: | --- |
| [services/enrichment/rules/allergens_and_proteins.yaml](../services/enrichment/rules/allergens_and_proteins.yaml) | P0-A | 升级至 `1.4.0`，补齐鱼类/刺身/日文鱼名/繁体海鲜/`assorted sushi`/`shellfish`/`crawfish` 与 `魚香` 屏蔽 |
| [services/enrichment/tier1.py](../services/enrichment/tier1.py) | P0-A | 补齐 `contains shellfish` 显式标签（同时覆蓋 `allergen_crustacea` 与 `allergen_mollusc`） |
| [services/enrichment/reduce.py](../services/enrichment/reduce.py) | P0-A / P0-C | 增加海鲜过敏原纵深兜底；明确 `has_human_verified` 仅作展示；规范库导出同步 SQLite V5 与 `facet_verification` |
| [services/enrichment/eval_gold_set.py](../services/enrichment/eval_gold_set.py) | P0-B | 新增 `require_blind`、`evaluate_for_acceptance()`、CLI 默认退出码 `2` 拒收、`--allow-self-check` 与 `自检一致率` 口径 |
| [services/enrichment/migrate.py](../services/enrichment/migrate.py) | P0-C / P0-D | 新增校验和受控的 SQLite V5 迁移：建 `facet_verification`、重建 `prices` 实现 `DEFAULT 'UNKNOWN'` + `CHECK` |
| [services/enrichment/strict_filter.py](../services/enrichment/strict_filter.py) | P0-C | 新增 Python/SQLite `STRICT` 逐属性过滤参考实现（严格查询 `facet_verification`） |
| [services/enrichment/phase0.py](../services/enrichment/phase0.py) | P0-D | 移除隐式 `STANDARD` 兜底，支持 `TIME_WINDOW`、中文促销与上游受限条件保留，非 `VALID` 行归 `UNKNOWN` |
| [services/enrichment/run_pipeline.py](../services/enrichment/run_pipeline.py) | P0-A / P0-D | 升级至 `v5.0.0-neon`，接入 `apply_sqlite_v5_migration` |
| [tools/catalog-release/import_catalog.py](../tools/catalog-release/import_catalog.py) | P0-D | 新增 `normalize_condition()`，严禁隐式写 `STANDARD`，校验枚举并安全映射 `TIME_WINDOW` |
| [services/enrichment/tests/test_blind_review.py](../services/enrichment/tests/test_blind_review.py) | P0-B | 补齐 8 组非盲标/泄漏拒收测试与 CLI 默认退出码 `2` 测试 |
| [services/enrichment/tests/test_guard_and_phase0.py](../services/enrichment/tests/test_guard_and_phase0.py) | P0-D | 更新 `classify_price_condition` 回归测试（`TIME_WINDOW`/`PROMO`/`UNKNOWN`/保留上游 `MEMBER_ONLY`） |
| [services/enrichment/tests/test_v5_p0_fixes.py](../services/enrichment/tests/test_v5_p0_fixes.py) | P0-A/C/D | 新增 32 项独立合成端到端回归测试（无需本地主库，CI 直接运行） |
| [services/enrichment/tests/test_live_db_invariants.py](../services/enrichment/tests/test_live_db_invariants.py) | P0-A / P0-D | 新增 3 项本地全库不变量（海鲜过敏原、刺身鱼类非 `ABSENT`、V5 价格条件与预算隔离） |
| [CatalogReleaseTest.java](../services/business-api/llm-bootstrap/src/test/java/com/largelunch/catalog/CatalogReleaseTest.java) | P0-C | 新增 `strictAllergenModeRejectsAutoConfirmedAbsentWhenOnlyProteinIsVerified()`（MySQL 8.4 Testcontainers） |
| [CatalogSearchTest.java](../services/business-api/llm-bootstrap/src/test/java/com/largelunch/catalog/CatalogSearchTest.java) | P0-D | 新增 `v5PriceConditionDefaultsToUnknownAndExcludesMemberOrUnknownFromBudget()`（MySQL 8.4 Testcontainers） |
| [docs/data-mining-v5-spec-neon.md](data-mining-v5-spec-neon.md)、[docs/data-mining-enrichment-spec.md](data-mining-enrichment-spec.md)、[README.md](../README.md) | 全部 | V5 正式规范、V4 口径同步与 README 变更说明 |

---

## 8. 遗留问题与后续事项

1. **独立人工盲标仍待执行（P0-B 闭环最后一步）**：盲标采样、格式校验、验收拒收门禁与口径修正均已落地，但实际的 100–300 条独立人工盲标尚未由人工完成；在完成前，蛋白 Precision 与过敏原 Recall 状态保持“待验”。
2. **真实数据源合规授权仍为 `UNKNOWN`**：`source_policy` 中 `GOOGLE_MAPS` 与 `UBER_EATS` 默认 `UNKNOWN`，未获得正式展示/存储/LLM 处理授权前，真实菜单仅保留在本地 gitignored 库，不上传、不公开、不调用外部 LLM（`llm_calls_made = 0`）。
3. **Opus P1 / P2 议题（非本轮 V5 P0 范围，后续单独立项）**：
   - Sundeck 俱乐部场景下 `GUEST` 价是否纳入公开预算与预算档计算（当前仍保守排除，待产品确认）；
   - 名称内嵌多选项菜品（如 `炒拉面（素/鸡/牛/鸭）`）拆分为多规格或置 `OPTION_AVAILABLE`；
   - 带 `(VG)` 标签的素食菜与 `CUISINE_PRIOR`（如饺子皮蛋先验）的冲突细分策略；
   - 历史废弃列 `prices.delivery_fee` / `delivery_ubereats.delivery_fee` 的后续清理计划（须按前向兼容迁移原则评估是否需要独立 `V9`）。

---

## 9. V5 验证记录

| 验证项 | 命令 | 结果 |
| --- | --- | --- |
| **本地 V5 管线重算** | `python3 services/enrichment/run_pipeline.py` | **PASS**（`v5.0.0-neon`，`allergens:1.4.0`，9,095 规格，44,278 条证据，0 次外部 LLM 调用） |
| **Enrichment 单元测试与全库不变量** | `PYTHONPATH=. pytest -v services/enrichment/tests/` | **128 / 128 PASS**（含 P0-A/B/C/D 合成回归与 12 项本地主库不变量） |
| **多格式数据库一致性校验** | `python3 services/annotation/verify_db.py` | **48 / 48 PASS（TOTAL FAILURES: 0）** |
| **目录导入器只读校验** | `python3 tools/catalog-release/import_catalog.py` | **PASS**（`expectedRestaurants=99`，`expectedOffers=9910`） |
| **盲标默认拒收与自检模式** | `python3 services/enrichment/eval_gold_set.py` / `--allow-self-check` | 默认退出码 **`2`** 拒收非盲标金标；`--allow-self-check` 输出 `自检一致率`（`acceptance_status=REJECTED`）+ 10 店价格 **10 / 10 一致** |
| **Java 集成测试（MySQL 8.4 Testcontainers）** | `services/business-api`: `./mvnw -B -ntp verify` + Java 21 `spotless:check` | **30 / 30 PASS**（含 `CatalogReleaseTest` P0-C 与 `CatalogSearchTest` P0-D 新增测试、ArchUnit、OpenAPI 快照、Spotless 格式全绿） |
