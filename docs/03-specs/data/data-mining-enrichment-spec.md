# Large-Lunch-Model：数据挖掘与忌口过敏原增强规范（V4）

- **文档版本**：v1.2（V4 历史归档；最新 V5 规范请见 [数据挖掘 V5 规范（Neon）](data-mining-v5-spec-neon.md)）
- **更新日期**：2026-12-13
- **设计演进路径**：本规范先由 Neon 产出初版方案（[Neon 草案](../../02-design/data-mining/data-mining-enrichment-design-neon.md)），随后经 Opus 评审与修订补充（[Opus 评审版](../../02-design/data-mining/data-mining-enrichment-design-opus.md)），最终**全面采纳 Opus 修订方案**并落地为 Flyway `V4` Schema、Phase 0 地基清洗、纯本地确定性/规则挖掘管线（Tier 1 + Tier 2 + Hard Guard + Reducer）及自动化测试与 300 规格历史自检。
- **历史统计对应批次**：`run_v4_20261212_e46694cb`（`pipeline_version = v4.0.0-opus`，`rules_version = allergens:1.2.0|cuisines:1.0.0`，**0 次外部 LLM 调用**，严格遵守 `source.llm_processing_allowed = UNKNOWN` 合规门禁）
- **当前最新代码（V5 含审阅闭环与三项后续决策）**：已升级至 `v5.0.0-neon` 与 `allergens:1.7.0`，补齐 MySQL Flyway `V9` 精确键排序规则与 `V10` 跨 release 内容指纹/风险门控 `facet_verification` 结转与 `facet_reverification_queue`、SQLite V5 原子迁移（`facet_verification` + `prices.price_condition DEFAULT 'UNKNOWN'` + `CHECK`）、`GUEST` 纳入门店 `budget_tier`（Sundeck `AUD 28.00` / `22_TO_30`）、盲标严格白名单拒收门禁与三轮 300 规格隔离盲标验证（零样本 Round 3 蛋白 P 95.31% / 过敏原 R 89.34%）；完整 V5 变更与跨团队契约见 [数据挖掘 V5 规范](data-mining-v5-spec-neon.md)。下列第 2–4 节保留 V4（`3733aa9`）历史实测分布以便对照追溯。
- **目标读者**：数据审核与运营团队、后端工程师（Java / Spring Boot / MyBatis）、前端工程师（Next.js / TypeScript）、算法与 AI 工程师（Python / FastAPI）、运维与 DBA 工程师
- **上位与同级规范**：[数据要求](../../01-requirements/data-requirements.md)、[Sprint 1 MVP 与 User Stories](../../01-requirements/sprint-1-mvp-and-user-stories.md)、[已采集数据格式规范](collected-data-spec.md)、[已标注数据与 CV 识别规范](annotated-data-spec.md)、[技术栈与架构要求](../../../tech-stack-requirements.md)

---

## 1. 设计演进：Neon 草案 → Opus 评审修订 → V4 最终落地

本轮数据挖掘经过两轮跨 Agent 设计评审，完整保留了 Neon 草案的高价值核心理念，并采纳了 Opus 评审提出的所有架构、口径、合规与法规修正：

| 维度 | Neon 初版草案 | Opus 评审修订（已全面采纳并落地） |
| --- | --- | --- |
| **目录定位与地基** | 直接在 V3 表上 `ALTER restaurants` + 建 V4 卫星表 | **新增 Phase 0 地基修复**：明确 V3 为标注/查询投影层、V1 为规范事实源；核查 V3→V1 映射覆盖率；新增 `restaurant_profile`（不 `ALTER restaurants`）；加装 SHA-256 校验迁移账本 `schema_migrations` |
| **价格口径修复** | 直接读 V3 `prices` 算中位价与外卖溢价 | **P0-2 ~ P0-5 全面修补**：订单级 `delivery_fee` 迁出至 `channel_fee_observation`；标记 194 条 `MEMBER_ONLY/GUEST/PROMO` 条件价与 43 条被覆盖的 `REGULAR+UNPRICED` 占位行；新增整数分列 `base_price_cents` 杜绝 SQLite 字符串比较；照片 OCR 价设 `evidence_age = UNKNOWN` / `freshness_state = UNKNOWN`；Sprint 1 暂停外卖溢价展示 |
| **属性粒度** | 过敏原/蛋白挂在 `dish_id` 上 | **升级至规格级 `(dish_id, variant_key)`**：`dish_filter_facets` 覆盖全部 9,095 个有效规格，彻底解决 `Yellow curry`（鸡/牛/脆皮猪腩/虾/素）多蛋白混标问题 |
| **存储形态** | 宽表扁平列 + JSON 双存 | **窄表证据 + 可重建宽表投影解耦**：追加写 `item_attribute_evidence`（事实源，带 `canonical_ref`），由纯函数 `reduce.py` 确定性归约为无 JSON 副本的 `dish_filter_facets` |
| **过敏原分组** | 8 组（合并花生/树坚果、甲壳/软体，省略羽扇豆） | **对齐澳洲 FSANZ PEAL 法规拆分为 12 列**：`peanut`、`tree_nut`、`milk`、`egg`、`sesame`、`fish`、`crustacea`、`mollusc`、`soy`、`lupin`、`wheat`、`gluten` |
| **菜系与业态** | 14 个大菜系（含 `MULTI_ASIAN`）+ 全菜系二级细分 | **13 个规范大菜系**；美食广场归入 `venue_type_normalized = 'food_court'`（`cuisine_group = 'UNKNOWN'`）；仅对 `CHINESE`（41 家）启用 7 个 `sub_cuisine`，其余置 `NULL` |
| **份量与轻忌口** | `SINGLE / SHARED_MULTI`；保留 4 项轻忌口 + 12 口味词表 | 新增 **`CATERING`** 团餐类（65 条）+ 同店同类价格离群判定；轻忌口收窄为高信号 **`has_offal` / `has_alcohol`**（葱蒜/香菜交前端关键词排除）；主观 `flavor_tags` 延后至 Sprint 2 |
| **合规门禁与评论** | Tier 3 默认调用 LLM 清洗菜品与评论 | **Tier 3 默认关闭**（读取 `source.llm_processing_allowed`，当前 4 来源均为 `UNKNOWN` → **0 次外部 LLM 调用**）；评论特征仅以确定性关键词 + **18 个月半衰期时间衰减**落盘至内部表 `restaurant_review_features`（`is_internal_only = 1`，零 PII，仅保留本店真实 `dish_id` 招牌菜） |

---

## 2. Phase 0 地基清洗实测结果（P0-1 ~ P0-7）

| 编号 | 修复项 | 实测落地结果 |
| --- | --- | --- |
| **P0-1** | V3 → V1 规范映射覆盖核查 | `dishes.canonical_menu_item_id` 覆盖 **4,330 / 8,160（53.06%）**；`prices.canonical_offer_version_id` 覆盖 **4,538 / 9,953（45.59%）**；其余为 Google Maps 菜单图 OCR 新增堂食菜品，已纳入 `verify_db.py` 长期监控 |
| **P0-2** | 配送费迁出菜品价格行 | 迁移生成 **48 条**门店×渠道级 `channel_fee_observation` 记录（全部为 `UBER_EATS` `DELIVERY_FEE`）；`prices.delivery_fee` 与 `delivery_ubereats.delivery_fee` 在 V4 标记废弃，后端禁止读取 |
| **P0-3** | 条件价与占位行清洗 | `prices.price_condition` 分布：`STANDARD` **9,759**、`GUEST` **107**、`MEMBER_ONLY` **84**、`PROMO` **3**；共标记 **43 条**同菜同渠道已被定价规格覆盖的 `REGULAR + UNPRICED` 占位行（`is_placeholder = 1`），不进入 `dish_filter_facets` 与中位价统计 |
| **P0-4** | 精确整数分镜像列 | `prices.base_price_cents` 填充 **8,362 条**非空价格，与 `DECIMAL(12,2)` 零误差一致，消除 SQLite 文本数值比较陷阱 |
| **P0-5** | 菜单照片价格新鲜度诚实化 | 全部 **5,583 条** Google Maps CV/OCR 堂食报价显式标记 `evidence_age = 'UNKNOWN'`、`freshness_state = 'UNKNOWN'`（Uber Eats 实时抓取价标记 `OBSERVED_LIVE` / `FRESH`） |
| **P0-6** | `dishes.dietary_tags_json` 拆分 | 788 道带原始标签菜品完整备份至 `menu_label_raw_json`；迁出 **272 条** `spicy` 至辣度证据、**23 条** `contains_*` 至过敏原证据，`dietary_tags_json` 仅保留纯粹饮食认证原标签 |
| **P0-7** | 带校验和的事务化迁移执行器 | `services/enrichment/migrate.py` 写入 `schema_migrations`（version `V4__add_enrichment_evidence_and_facets`，SHA-256 `59d3f139...`），重复执行幂等且防漂移 |

---

## 3. 数据库 Schema（Flyway V4）与数据字典

MySQL 8.0 / 8.4 权威 DDL 位于 [V4__add_enrichment_evidence_and_facets.sql](../../../services/business-api/src/main/resources/db/migration/V4__add_enrichment_evidence_and_facets.sql)，SQLite 本地镜像 DDL 独立维护于 [migrate.py](../../../services/enrichment/migrate.py)（杜绝方言混写）。

### 3.1 实体关系图（V3 + V4 完整视图）

```mermaid
erDiagram
    restaurants ||--o| restaurant_profile : "1:1 菜系/餐段/预算档"
    restaurants ||--o| restaurant_review_features : "1:1 内部时间衰减口碑特征"
    restaurants ||--o{ channel_fee_observation : "订单级费用观察"
    restaurants ||--o{ dishes : owns
    dishes ||--o{ prices : priced_as
    dishes ||--o{ dish_filter_facets : "1:N 规格级筛选投影"
    mining_run ||--o{ item_attribute_evidence : produces
    mining_run ||--o{ dish_filter_facets : rebuilds
    mining_run ||--o{ restaurant_profile : rebuilds
    mining_run ||--o{ restaurant_review_features : rebuilds
```

### 3.2 V4 新增表总览与实测行数

| 表名 | 职责定位 | 实测行数 | 关键主键 / 特点 |
| --- | --- | ---: | --- |
| `channel_fee_observation` | 门店×渠道订单级费用观察表 | **48** | 独立存储 `DELIVERY_FEE` / `SERVICE_FEE` / `SMALL_ORDER_FEE`，绝不混入 `MENU_SUBTOTAL` |
| `mining_run` | 挖掘运行审计账本 | **1** | 记录 `pipeline_version`、`rules_version`、`llm_model`（`NULL`）、`input_snapshot_hash` 与全量统计 JSON |
| `item_attribute_evidence` | 字段级证据窄表（事实源，只追加） | **43,962** | `(target_type, target_id, attr_key)` 索引；记录 `canonical_ref`、`evidence_type`、`evidence_ref`、`confidence`、`review_state` |
| `dish_filter_facets` | 规格级宽表查询投影（可随时重建） | **9,095** | 复合主键 `(dish_id, variant_key)`；含 12 个 PEAL 过敏原列、6 个蛋白列、4 个认证列、2 个轻忌口列、辣度/可调辣、份量、Wilson 分、`has_conflict`、`has_human_verified`，无 JSON 副本 |
| `restaurant_profile` | 1:1 门店画像投影（不 `ALTER restaurants`） | **99** | `venue_type_normalized`、13 类 `cuisine_group`、中餐 7 类 `sub_cuisine`、3 项营业餐段、分渠道单人主菜中位价、`budget_tier`、菜单显式清真/素食友好度 |
| `restaurant_review_features` | 内部排序专用评论特征表 | **99** | `is_internal_only = 1`；18 个月半衰期加权样本量；零 `author_*` PII；`signature_dishes_json` 100% 校验归属本店 `dish_id` |
| `schema_migrations` | 本地 SQLite 迁移校验账本 | **1** | 存储迁移版本号与 SHA-256 校验和 |

内置 V4 辅助视图：
- `v_strict_budget_candidates`：联查 `prices` + `restaurants` + `dishes` + `restaurant_profile` + `dish_filter_facets`，自动过滤 `price_status='VALID' AND price_condition='STANDARD' AND is_placeholder=0 AND base_price_cents > 0`。

---

## 4. 全量实测数据挖掘画像

### 4.1 门店两层标准化菜系与营业/预算画像（`restaurant_profile`, N = 99）

**13 类标准大菜系分布（3 家美食广场归为 `venue_type_normalized = 'food_court'`、`cuisine_group = 'UNKNOWN'`）**：

| `cuisine_group` | 门店数 | 说明 / 中餐二级 `sub_cuisine` 细分 |
| --- | ---: | --- |
| `CHINESE` | **41** | `SICHUAN` (11)、`CANTONESE` (11)、`NORTHWEST_XINJIANG` (5)、`CHINESE_GENERAL` (5)、`HUNAN` (3)、`DONGBEI_NORTHERN` (3)、`TAIWANESE_JIANGNAN` (3) |
| `INDONESIAN` | 9 | `sub_cuisine = NULL` |
| `JAPANESE` | 8 | `sub_cuisine = NULL` |
| `PUB_AUSTRALIAN` | 7 | `sub_cuisine = NULL` |
| `WESTERN_FAST` | 7 | `sub_cuisine = NULL` |
| `ITALIAN` | 5 | `sub_cuisine = NULL` |
| `MALAYSIAN` | 4 | `sub_cuisine = NULL` |
| `MIDDLE_EASTERN` | 4 | `sub_cuisine = NULL` |
| `THAI` | 4 | `sub_cuisine = NULL` |
| `VIETNAMESE` | 3 | `sub_cuisine = NULL` |
| `KOREAN` | 2 | `sub_cuisine = NULL` |
| `MEXICAN` | 1 | `sub_cuisine = NULL` |
| `SOUTH_ASIAN` | 1 | `sub_cuisine = NULL` |
| `UNKNOWN` (`food_court`) | 3 | `Mathews Food Court`、`Quad Food Court`、`食在不一样 味道广场` |

**营业餐段解析（支持粘连时段如 `11:30 am–3 pm5–8:30 pm` 与跨午夜 `11 am–1:30 am`）**：
- `PARSED`：**72 / 99**（原库有营业时间的 72 家 **100% 完整解析，0 条 PARTIAL**），`MISSING`：27 家；
- 其中 `serves_lunch = 1`：**71 家**、`serves_dinner = 1`：**67 家**、`open_weekends = 1`：**64 家**。

**单人标准主菜预算档（排除条件价、占位行、饮品/加料/甜品与多人/团餐；单渠道样本 < 5 置 `NULL`）**：
- `UNDER_15`（< $15）：**24 家**
- `15_TO_22`（$15–$22）：**38 家**
- `22_TO_30`（$22–$30）：**13 家**
- `OVER_30`（> $30）：**0 家**
- `UNKNOWN`（样本 < 5 或仅条件价如 `Sundeck Brasserie`）：**24 家**

### 4.2 12 项 FSANZ PEAL 过敏原实测覆盖（`dish_filter_facets`, N = 9,095 规格）

| PEAL 过敏原列 | `CONFIRMED_PRESENT` | `LIKELY_PRESENT` | `CONFIRMED_ABSENT`（仅菜单明示） | `UNKNOWN` |
| --- | ---: | ---: | ---: | ---: |
| `allergen_gluten` | 2,478 | 340 | **118** | 6,159 |
| `allergen_wheat` | 2,458 | 339 | 0 | 6,298 |
| `allergen_milk` | 1,370 | 177 | **48** | 7,500 |
| `allergen_egg` | 1,317 | 414 | 0 | 7,364 |
| `allergen_soy` | 879 | 1,338 | 0 | 6,878 |
| `allergen_fish` | 740 | 403 | 0 | 7,952 |
| `allergen_crustacea` | 657 | 375 | 0 | 8,063 |
| `allergen_mollusc` | 343 | 271 | 0 | 8,481 |
| `allergen_peanut` | 236 | 73 | 0 | 8,786 |
| `allergen_tree_nut` | 145 | 10 | 0 | 8,940 |
| `allergen_sesame` | 128 | 245 | 0 | 8,722 |
| `allergen_lupin` | 0 | 0 | 0 | 9,095 |

### 4.3 6 类蛋白、4 项饮食认证、辣度、份量与 Wilson 热度分布（N = 9,095 规格）

- **6 类蛋白（规格级隔离）**：`protein_chicken` 1,834 `PRESENT`；`protein_seafood` 1,581；`protein_pork` 1,087（+166 `LIKELY_PRESENT`）；`protein_beef` 1,038（+11 `LIKELY_PRESENT`）；`protein_other_poultry` 184；`protein_lamb_goat` 110（+80 `LIKELY_PRESENT`）。
- **4 项饮食认证（仅 `MENU_LABEL` 可产出正面认证，肉类/猪肉命中由 Guard 强制置反）**：
  - `cert_vegetarian`：366 `CONFIRMED_PRESENT` / 5,278 `CONFIRMED_ABSENT` / 3,451 `UNKNOWN`
  - `cert_vegan`：46 `CONFIRMED_PRESENT` / 6,321 `CONFIRMED_ABSENT` / 2,728 `UNKNOWN`
  - `cert_halal`：143 `CONFIRMED_PRESENT` / 1,087 `CONFIRMED_ABSENT` / 7,865 `UNKNOWN`
  - `cert_gluten_free`：118 `CONFIRMED_PRESENT` / 178 `OPTION_AVAILABLE` / 8,799 `UNKNOWN`
- **辣度分布**：`HOT` 229、`MEDIUM` 1,377、`MILD` 221、`NONE` 1,121、`UNKNOWN` 6,147。
- **份量分类**：`SINGLE` **4,568**、`SHARED_MULTI` **152**、`CATERING` **65**、`UNKNOWN` 4,310。
- **Wilson Score 下界（z = 1.96）**：共 **846** 个 Uber Eats 菜品规格具备平滑热度分。
- **Guard 拦截与冲突审计**：拦截 **2 条** `ocr_quality = LOW` 的菜单认证标签；强制写入 5,278 条肉类排素与 1,087 条猪肉排清真；检出 **50 条**真实菜单标签与配料冲突（如 `Tofu Laksa (V)` 描述含 `Chicken broth`、`Pork Mince Noodles` 误带清真标牌），全部安全取更危险一侧并置 `has_conflict = 1` 进入人工复核队列。
- **内部时间衰减评论特征（`restaurant_review_features`）**：可靠度分布 `HIGH` **74**、`MEDIUM` **9**、`LOW` **9**、`NONE` **7**；**0 例 PII**，全部 `signature_dishes_json` 经所有权校验归属本店 `dish_id`。

---

## 5. 历史批次自检与独立评估

旧抽样文件含模型预测列，现有 300 规格标签缺少盲标和标注来源记录。旧报告中的 95.36% 和 96.92% 仅为历史**自检一致率**，不可称为蛋白 Precision 或过敏原 Recall，亦不可作为验收依据。独立人工盲标评估仍待完成。

| 验收项 | 方法 | 门槛 | 实测结果 | 状态 |
| --- | --- | --- | --- | :---: |
| **Guard 安全不变量（无越权 ABSENT/认证）** | `guard.py` + `test_live_db_invariants.py` 全库 43,962 条证据扫描 | **0 例** | **0 例**（拦截 2 条 LOW OCR 标签） | **PASS** |
| **原有 pytest** | 规则固定用例与数据库不变量 | 全部通过 | 历史记录 64 / 64，不代表所有真实菜品判定正确 | **PASS** |
| **蛋白 Precision** | 独立盲标 | ≥ 95.0% | 尚无独立结果 | 待验 |
| **过敏原阳性 Recall** | 12 项 PEAL 过敏原微平均，独立盲标 | ≥ 85.0% | 尚无独立结果 | 待验 |
| **辣度 / 份量** | 旧样本一致率 | 自检参考 | 99.33% / 99.67% | 自检 |
| **10 家代表门店中位价与预算档复核** | `eval_gold_set.py` 独立重算核对 | **10 / 10 一致** | **10 / 10 完全一致** | **PASS** |
| **评论 PII 与跨店引用校验** | `guard.py` + `test_live_db_invariants.py` | **0 例** | **0 例 PII / 0 例跨店错引** | **PASS** |
| **端到端多格式一致性校验** | `services/annotation/verify_db.py`（V1–V4 全表、13 份 CSV、MySQL 导出） | **0 失败** | **48 / 48 项全通过（TOTAL FAILURES: 0）** | **PASS** |

### 5.1 盲标流程

1. 在本地生成 `gold_sample_300_blind.json`。抽样按 `cuisine_group × dish_type` 分层，打乱顺序，只保留 ID、规格和原始菜名、描述。它不会展示预测列、预填人工结论或覆盖已有样本。
2. 让未见预测结果的审核者在副本中逐条填写 `annotator`、带时区的 ISO 8601 `annotated_at`、`guideline_version` 和 `blind`。只有实际盲标时才填 `true`。在 `gold` 中记录 `proteins` 与 `allergens_positive` 两个完整字段名列表，以及 `spice_level` 和 `portion_class`。未知风险不可当作核实不含。
3. 缺少元数据、`blind != true`、带预测列或存在未匹配规格时，默认验收模式会直接**拒绝（非零退出码 / `ValueError`）**；仅在显式开启 `--allow-self-check` 时报告 `SELF_CHECK_ONLY`（`自检一致率`，且仍标记 `acceptance_status = REJECTED`）。蛋白和过敏原按所有匹配规格的全部对应字段计算二元一致率，含双方均未报阳性的字段，不能用于估算漏报风险。重复规格、空工作表和未填标签会报错。
4. 所有条目均声明盲标且成功匹配时，报告为 `BLIND_REVIEW_DECLARED`，提供 Precision、Recall 和 F1，分母为零时输出 `null`。脚本无法验证审核者是否看过预测，故保留 `independence_verified=false`，独立性需另外审查。评估标签不会自动成为目录中的 `facet_verification`。

---

## 6. 跨团队契约（后端 / 前端 / AI / 运维）

### 6.1 后端工程师：规格级双轨过滤（`STRICT` vs `EXCLUDE_PRESENT`）

1. **硬性过敏与宗教严守（`STRICT` 模式）**：
   - 仅按当前发布版本的 `facet_verification(release_id, dish_id, variant_key, attr_key)` 核实每项约束。过敏原需 `verified_value = 'CONFIRMED_ABSENT'`，认证需 `'CONFIRMED_PRESENT'`。`has_human_verified` 仅表示该规格有某项属性经过审核。
   - 零结果时**严禁自动降级放宽**，须原样返回空集与明确原因码。
2. **日常避坑与偏好筛选（`EXCLUDE_PRESENT` 模式）**：
   - 在**规格级 `(dish_id, variant_key)`** 执行，推荐结果必须回传具体 `variant_key`（排除 `Yellow curry [Crispy Pork Belly]` 时保留 `Yellow curry [Chicken]`）：
     ```sql
     -- 以下仅示意 SQLite 本地查询。Java 按当前 release 及来源授权检索。
     -- 示例：Kingsford 堂食、预算 <= $22、单人午餐、日常不吃猪肉且微辣以内
     SELECT restaurant_name, dish_name, variant_label, base_price, spice_level
     FROM v_strict_budget_candidates
     WHERE area_id = 'sydney_kingsford'
       AND source_channel = 'GOOGLE_MAPS'
       AND base_price_cents <= 2200
       AND portion_class NOT IN ('SHARED_MULTI', 'CATERING')
       AND protein_pork NOT IN ('PRESENT', 'LIKELY_PRESENT')
       AND spice_level IN ('NONE', 'MILD', 'UNKNOWN')
     ORDER BY base_price_cents ASC
     LIMIT 30;
     ```
3. **费用隔离**：后端禁止读取 `prices.delivery_fee` / `delivery_ubereats.delivery_fee`（V4 已废弃），订单级配送费一律查 `channel_fee_observation` 并作为 excluded fee 单独展示。

### 6.2 前端工程师（Next.js / TypeScript）

1. **空结果与交叉污染提示（强制）**：
   - Sprint 1 在人工审核完成前，`STRICT` 过敏原筛选预期返回空集，UI 必须优雅展示：“当前目录暂无经商家核实不含该过敏原的菜品，请点餐前直接向门店确认”。
   - 即使未来展示 `CONFIRMED_ABSENT`（如 Nut Free / Gluten Free），详情页仍须附带标准提示：“标签源自菜单说明，无法保证后厨零交叉污染，重度过敏请务必告知商家”。
2. **菜系二级筛选**：一级胶囊展示 13 个 `cuisine_group`；仅当用户选中 `CHINESE` 时展开 7 个中餐 `sub_cuisine` 二级风味标签。
3. **禁止公开展示内部评论特征**：在 `source.display_allowed` 获批前，`restaurant_review_features` 严格 `is_internal_only = 1`，不得直接渲染至前台页面。

### 6.3 算法与 AI 工程师（Python / FastAPI）

1. **单人午餐默认过滤**：`party_size = 1` 时由 Java 候选器自动排除 `portion_class IN ('SHARED_MULTI', 'CATERING')` 及 `MEMBER_ONLY` / `PROMO` / `UNKNOWN` 条件价（`GUEST` 与合规时段价按 [V5 规范 §6.1](data-mining-v5-spec-neon.md) 与新鲜度窗口准入）。
2. **合规门禁**：`services/enrichment/tier3_llm.py` 内置 `source.llm_processing_allowed == 'ALLOWED'` 检查；未获授权前严禁绕过门禁将爬取菜品或评论送入外部付费 LLM。

### 6.4 运维与本地复现命令

```bash
# 1. 运行全量 V4 数据挖掘管线（Phase 0 + Tier 1 + Tier 2 + Guard + Reduce + MySQL/CSV/规范库导出）
python3 services/enrichment/run_pipeline.py

# 2. 运行合成用例，存在本地标注库时同时只读检查历史数据不变量
PYTHONPATH=. pytest -v services/enrichment/tests/

# 3. 运行 48 项 V1-V4 端到端一致性校验
python3 services/annotation/verify_db.py

# 4. 仅查看历史非盲标样本的自检一致率与 10 店价格复核（默认模式会直接拒绝 blind != true 文件）
python3 services/enrichment/eval_gold_set.py --allow-self-check

# 5. 单独生成空白盲标表，完成审核后对填写好 blind=true 的副本运行验收评估
python3 services/enrichment/eval_gold_set.py sample
python3 services/enrichment/eval_gold_set.py --gold data/annotated/enrichment/reviewed.json
```

---

## 7. 本地交付产物与代码索引

| 路径 | 是否入 Git | 说明 |
| --- | :---: | --- |
| `services/business-api/src/main/resources/db/migration/V4__add_enrichment_evidence_and_facets.sql` | **是** | Flyway V4 MySQL 8.4 DDL |
| `services/enrichment/rules/{cuisines.yaml,allergens_and_proteins.yaml}` | **是** | 版本化菜系与 PEAL/蛋白/陷阱规则词典（allergens v1.3.0） |
| `services/enrichment/{migrate,phase0,tier1,tier2,tier3_llm,guard,reduce,run_pipeline,eval_gold_set}.py` | **是** | 完整本地可复现挖掘管线与盲标采样与评估器 |
| `services/enrichment/tests/test_*.py` | **是** | 语义回归、Guard、盲标采样与全库不变量测试 |
| `data/annotated/large_lunch_annotated.sqlite` | 否 | V3+V4 本地主标注增强数据库 |
| `data/annotated/large_lunch_annotated_mysql.sql` | 否 | MySQL 8.4 V3+V4 完整导入脚本（~33 MB） |
| `data/annotated/csv/*.csv` | 否 | 全部 13 张表 UTF-8-BOM CSV |
| `data/annotated/enrichment/{tier1_evidence,tier2_evidence,guarded_evidence}.jsonl` | 否 | 纯函数 JSONL 证据快照（支持跨版本 diff） |
| `data/annotated/enrichment/{enrichment_run_report,gold_set_300,gold_eval_report}.json` | 否 | 挖掘统计报告、历史自检标签及评估报告 |
| `data/exports/large_lunch_annotated_canonical.sqlite` | 否 | V1+V2+V3+V4 融合规范库（32 表，~63 MB） |
