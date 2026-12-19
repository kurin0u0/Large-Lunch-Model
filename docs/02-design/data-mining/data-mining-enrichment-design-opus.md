# Large-Lunch-Model：数据挖掘与标签增强设计方案（Opus 评审版）

- **文档版本**：v0.1（对 [Neon 草案](data-mining-enrichment-design-neon.md) 的评审与替代提议）
- **作者标识**：Opus
- **更新日期**：2026-12-12（Australia/Sydney）
- **核对依据**：本机 `data/annotated/large_lunch_annotated.sqlite`（V3 投影库）、`data/exports/large_lunch_local.sqlite`（V1/V2 规范库）、`data/annotated/build_audit_report.json`、Flyway `V1`–`V3` 迁移脚本、[data-requirements.md](../../01-requirements/data-requirements.md)、[collected-data-spec.md](../../03-specs/data/collected-data-spec.md)、[annotated-data-spec.md](../../03-specs/data/annotated-data-spec.md)
- **一句话结论**：Neon 的方向（不对等安全、卫星表、三层漏斗、STRICT / EXCLUDE 双轨）是对的，应保留；但它把增强字段建在一个**尚未定型、价格口径有缺陷、且与 V1 规范库并行**的 V3 投影表上，并默认可以把数据送外部 LLM。建议先做 **Phase 0 数据地基修复**，再按“先确定性、后 LLM、LLM 受合规门禁”的顺序推进，同时把若干字段的粒度和存储方式改掉。

---

## 1. 总体评价：保留什么

以下设计判断正确，本方案直接沿用：

| Neon 设计 | 评价 |
| --- | --- |
| 不对等安全原则：算法/LLM 只能产出“含有/可能含有”，不能产出 `CONFIRMED_ABSENT` | 与 [data-requirements.md §5.3](../../01-requirements/data-requirements.md) 一致，是整套设计的底线 |
| `STRICT` 与 `EXCLUDE_PRESENT` 两种过滤语义 | 产品层面最有价值的一条，避免“不吃猪肉”零结果、“花生过敏”被放宽 |
| 挖掘结果与核心事实分表，重跑不覆盖人工审核字段 | 正确 |
| 三层漏斗（确定性 → 规则 → LLM）+ 代码级 Post-Guard | 正确，Guard 必须是代码而不是 Prompt |
| 8 类语义陷阱（Eggplant、Coconut Milk、鱼香、Mock Meat、Hot Drink、否定前缀等） | 很好，应直接变成单元测试用例 |
| Anti-Scope：不做卡路里/营养素、不做长尾配料列、不训练情感模型 | 正确 |
| Wilson Score 平滑 Uber Eats 点赞率 | 正确，确定性、零成本 |
| 评论挖掘剥离 `author_name` / `author_profile_url` | 正确 |

---

## 2. 关键问题：Neon 方案与仓库现状的冲突

### 2.1 V1 与 V3 两套目录并行，Neon 把 V4 挂在了“错误的那一套”上

- `V1` 建立了带版本与证据的规范模型：`menu_item` → `menu_item_revision`（immutable）、`offer` → `offer_version`、`menu_snapshot`、`field_evidence`、`publication_record`。[data-requirements.md §4](../../01-requirements/data-requirements.md) 明确要求“MenuSnapshot 必须冻结描述与饮食事实版本”。
- `V3` 又建了一套去规范化的 `restaurants / dishes / prices / delivery_ubereats / dine_in_google_maps`，没有版本、没有 `field_evidence`，`dishes` 与 `prices` 均是可原地更新的行。
- Neon 的 V4 对 `restaurants` 直接 `ALTER` 加 12 列，并让 `dish_dietary_profile` 外键指向 `dishes.dish_id`，只在“人工审核后”才投影到 `menu_item_revision`。这等于把**挖掘的主写入点放在无版本的投影表上**，而把规范库降级成“发布副本”，方向反了，会让 V1/V3 割裂进一步固化。

**本方案主张**：先在 Phase 0 明确 V3 的定位是**标注/展示投影层（staging + read model）**，规范事实仍以 V1 为单一事实源。挖掘产出按“字段级证据”写入，可同时引用 V3 `dish_id`（便于当前联调）和 V1 `menu_item_id` / `offer_id`（便于发布冻结），见 §4。

### 2.2 V3 价格口径有缺陷，Neon 的“客单价 / 预算档 / 外卖溢价”会被污染

实测问题（均可在 `large_lunch_annotated.sqlite` 复现）：

1. **`delivery_fee` 放在菜品价格行上**：全部 3,792 条 Uber Eats 价格行都带 `delivery_fee`（只有 14 个不同值，0.99–7.99）。配送费是门店 × 地址 × 时段级的动态费用，不属于某道菜。[data-requirements.md §2.1](../../01-requirements/data-requirements.md) 规定预算口径是 `MENU_SUBTOTAL`，配送费必须作为 excluded fee 单列。它留在菜品行上，后端很容易把它加进小计，或者被 Neon 的“外卖溢价率”误用。
2. **会员价混入**：`Sundeck Brasserie, The Juniors Kingsford` 有 151 行 `MEMBER / GUEST / VISITOR` 规格价。规范要求“首版不依赖会员价”，中位价计算必须排除。
3. **占位行与真实规格共存**：例如 `Yellow curry` 有 7 个已定价的蛋白规格（19.90–25.90），同时还有一行 `REGULAR + UNPRICED`。若按 dish 取价或计数，会被这行占位干扰。
4. **SQLite 中 `base_price` 以 TEXT 存储**：`base_price >= 40` 按字符串比较得到 1,532 行，按数值比较只有 262 行。任何在 SQLite 上做的价格统计必须先 `CAST`，否则 Neon §4.3 的中位价与预算档会算错。
5. **堂食价格的新鲜度失真**：`dine_in` 价格来自 Google Maps 菜单照片 OCR，`observed_at` 记录的是抓取时间（2026-12-02），而不是照片拍摄/上传时间。照片可能是几年前的旧菜单。把它和当前 Uber Eats 价格相减得到的“外卖溢价”并不可靠。
6. **价格行可变**：V3 `prices` 没有版本，重建时原地覆盖，不满足 OfferVersion immutable 的要求；挖掘结果若引用 `price_id`，重建后可能指向不同含义的价格。

### 2.3 属性粒度：很多“菜品”其实是“蛋白可选”的规格集合

- 680 道菜存在非 `REGULAR` 规格，典型如上面的 `Yellow curry`（素/鸡/牛/鸭/虾/海鲜/脆皮猪腩）。
- Neon 的 `pork_status` / `seafood_status` 等挂在 `dish_id` 上，那么这道咖喱要么被整体标为“含猪肉”（误杀鸡肉版），要么标为 `UNKNOWN`（漏掉猪腩版）。
- **本方案**：属性分两级，**菜品基底（base）+ 规格覆盖（variant override）**。过滤在规格（offer variant）级别执行。这与 [data-requirements.md §4.2](../../01-requirements/data-requirements.md) “按 base、所选规格与所有已选 options 的组合证据判断”一致。

### 2.4 LLM 合规门禁被跳过

- 规范库 `source` 表中，四个来源的 `llm_processing_allowed` 与 `display_allowed` 全部是 `UNKNOWN`。[collected-data-spec.md](../../03-specs/data/collected-data-spec.md) 已写明：接入外部付费 LLM 前必须由项目负责人确认。
- Neon 的 Tier 3 计划把 8,160 道菜和 2,673 条评论按批送 LLM，Q4 只讨论了“展示前”的合规，没讨论“处理前”的合规。
- 另需注意：现有 CV 标注已使用 `gemini-multimodal-cv`（见 `menu_image_cv_annotations.cv_model` 默认值），这一步事实上已经处理过来源图片，建议在合规确认时一并追认或记录。

**本方案**：Tier 3 默认关闭，只在 `llm_processing_allowed = ALLOWED` 的来源字段上运行；在确认前，只跑 Tier 1/Tier 2（纯本地、确定性），产出就已能覆盖绝大部分高价值字段。

### 2.5 评论数据的质量比 Neon 估计的弱

- `merchant_review.published_at` 全部为 `NULL`，只有 `published_relative`（“a year ago”“7 years ago”）；相当一部分评论是 3–7 年前的。没有时间衰减，“出餐快”“分量大”可能早已失效。
- 每店有效正文评论 1–60 条，平均约 29 条，且来自 Google 排序后的采样（偏向“最相关”），不是随机样本。
- Uber Eats 的 345 条评论平均只有 33 个字符，信息量很低。
- Google Maps 评论内容的展示与派生使用受平台条款限制（`display_allowed = UNKNOWN`）。

**本方案**：评论信号在 Sprint 1 只作为**内部排序特征**，不作为对用户展示的门店标签；必须带时间衰减与样本量；`store_flavor_tags_json` 这类自由文本标签（如“锅气足”）不做。

### 2.6 过敏原分组与澳洲法规不一致

澳洲 FSANZ Plain English Allergen Labelling（PEAL，2024-02 起强制）要求单独声明：花生、各类树坚果、牛奶、蛋、芝麻、鱼、甲壳类、软体类、大豆、羽扇豆、小麦，以及含麸质谷物（大麦、燕麦、黑麦）。Neon 的 8 组合并了 **花生 + 树坚果**、**甲壳 + 软体**，并删除了 **羽扇豆**。

合并的问题：只对树坚果过敏的用户无法区分花生酱菜品；对虾过敏的人通常并不必然对贝类过敏。键名多几个几乎没有成本（大多数值都是 `UNKNOWN`），但合并后再拆分需要重新挖掘。**本方案按 PEAL 拆分**（见 §4.2）。

### 2.7 其它较小问题

| 问题 | 说明 |
| --- | --- |
| `dishes.dietary_tags_json` 混入口味 | 现有值中 `spicy` 出现在饮食标签里（206 + 多组组合），应在 Phase 0 迁出到辣度字段 |
| 多人份估计偏低 | Neon 统计 82 道；实测 `VALID` 且 ≥ $40 的价格有 262 行，包含 `Tabouli Salad Tray for 15`、`Hot Chips Pita Tray 25 wraps`、`30 X Fried Chicken` 等**团餐/catering**，需要单独的 `CATERING` 类 |
| 菜系枚举数量不一致 | 文中写“13 个大菜系”，表格实际列了 14 个（含 `MULTI_ASIAN`） |
| 二级菜系过细 | 除中餐（约 36 家）外，其它 `sub_cuisine` 多数只对应 1–2 家店，前端没有筛选意义 |
| “MySQL / SQLite 兼容”不成立 | `ALTER TABLE ... ADD COLUMN a, ADD COLUMN b`、`AFTER`、`COMMENT`、`ON UPDATE CURRENT_TIMESTAMP` 都不是 SQLite 语法 |
| 扁平列 + JSON 双存 | `pork_status` 与 `allergen_states_json` / `protein_tags_json` 两处存同一事实，没有约束保证一致 |
| 验收标准不可证 | 抽检 100 道菜无法证明“假阴性 = 0%”；0% 应由代码不变量 + 单元测试保证，抽样只用于估计精度 |
| `avg_delivery_markup` 放在评论信号表 | 这是价格派生统计，与评论无关，且受 §2.2 第 5 点影响 |
| `flavor_tags_json` 12 词表 | 主观性强、对筛选帮助小，Sprint 1 可延后 |

---

## 3. 修订后的总体路线

```text
Phase 0  数据地基修复（无挖掘，纯清洗与 schema 决策）
Phase 1  确定性 + 规则挖掘（本地、零 LLM、可重复）
Phase 2  LLM 消歧与补全（受 llm_processing_allowed 门禁）
Phase 3  人工审核与发布投影（进入 menu_item_revision / menu_snapshot）
```

每一阶段都有独立的产出和验收，不依赖下一阶段才能用。

---

## 4. 方案设计

### 4.1 Phase 0：数据地基修复（必须先做）

| # | 任务 | 产出 / 验收 |
| --- | --- | --- |
| P0-1 | **定位 V3**：在文档与代码中明确 V3 是投影层；V1 是规范事实源。建立 `dishes.dish_id ↔ menu_item_id`、`prices.price_id ↔ offer_version_id` 的映射完整性检查（V3 已有 `canonical_menu_item_id`、`canonical_offer_version_id` 列，需统计空值率） | `verify_db.py` 增加映射覆盖率检查 |
| P0-2 | **配送费迁出**：新增门店渠道级费用观察表（如 `channel_fee_observation`：`restaurant_id, source_channel, fee_type, amount, observed_at, context_json`），从 `prices` / `delivery_ubereats` 中移除 `delivery_fee`，或至少在 V4 中标注废弃、后端禁止读取 | 菜品行不再携带任何订单级费用 |
| P0-3 | **价格规格清洗**：`MEMBER/GUEST/VISITOR` 标记为 `price_condition = MEMBER_ONLY` 等条件价，不进入严格候选；已有定价规格时删除/隐藏同 dish 的 `REGULAR + UNPRICED` 占位行 | 每个 dish 的可售规格集合无占位噪声 |
| P0-4 | **价格类型**：SQLite 导出改为数值（或 integer 分），统计代码统一 `Decimal` | 统计脚本无字符串比较 |
| P0-5 | **照片价格新鲜度**：`dine_in` 价格增加 `evidence_age = UNKNOWN`，`freshness_state` 默认 `UNKNOWN` 而非 `FRESH`；能从 Google 照片元数据拿到上传时间的补上 | 与 [data-requirements.md §6](../../01-requirements/data-requirements.md) 的 freshness 规则一致 |
| P0-6 | **`dietary_tags_json` 拆分**：`spicy` 迁出；`contains_dairy`、`contains_nuts` 迁入过敏原证据；`gluten_free_option` 等映射到 `OPTION_AVAILABLE` | 原字段只保留菜单原文标签（`menu_label_raw`） |
| P0-7 | **迁移执行器**：现有自写执行器按 `;` 切分、不校验 checksum，V4 之前换成真正的 Flyway（或至少加 checksum 与事务） | 迁移可重复、可校验 |

### 4.2 属性模型：字段级证据表 + 查询投影表

Neon 在“宽表”与“EAV”之间选了宽表，理由是查询方便。本方案两者都要，但职责分开：

1. **事实源：`item_attribute_evidence`（窄表，一条证据一行）**
   - 键：`target_type`（`RESTAURANT` / `DISH` / `VARIANT`）、`target_id`、`attr_key`、`attr_value`
   - 证据：`evidence_type`（`MENU_LABEL` / `NAME_KEYWORD` / `DESC_KEYWORD` / `CUISINE_PRIOR` / `LLM_INFERRED` / `HUMAN`）、`evidence_ref`（菜单图片 ID、文本片段 hash、规则 ID）、`confidence`
   - 溯源：`mining_run_id`、`rule_version`、`review_state`（`AUTO` / `HUMAN_VERIFIED` / `REJECTED`）、`created_at`
   - 只追加不覆盖；人工审核产生新行而不是改旧行。这与 V1 的 `field_evidence` 思路一致，后续可直接合并。
2. **查询投影：`dish_filter_facets`（宽表，可随时重建）**
   - 由代码从证据表按确定性规则**归约**生成（例如“存在 HUMAN_VERIFIED 则取之，否则取最高等级证据”），每次重建带 `mining_run_id`。
   - 键为 `(dish_id, variant_key)`，规格级覆盖在这里展开，后端过滤直接走这张表的索引列。
   - 不存 JSON 副本，避免两处事实不一致；需要细节时回查证据表。
3. **门店画像：`restaurant_profile`（1:1，不 ALTER `restaurants`）**
   - 菜系两层、餐段、客单价、预算档、饮食友好度，全部可重建。不改 V3 主表结构，避免与 Phase 0 的清洗冲突。

### 4.3 字段清单（相对 Neon 的增删改）

**菜品 / 规格级（`dish_filter_facets`）**

| 字段 | 取值 | 相对 Neon |
| --- | --- | --- |
| 过敏原 `allergen_<key>` × 12 | `CONFIRMED_PRESENT` / `LIKELY_PRESENT` / `CONFIRMED_ABSENT` / `UNKNOWN` | **改**：按 PEAL 拆为 `peanut`、`tree_nut`、`milk`、`egg`、`sesame`、`fish`、`crustacea`、`mollusc`、`soy`、`lupin`、`wheat`、`gluten`。`lupin` 基本恒为 `UNKNOWN`，保留键是为了 STRICT 模式语义完整 |
| 蛋白 `protein_pork / beef / chicken / lamb_goat / seafood / duck_other_poultry` | `PRESENT` / `LIKELY_PRESENT` / `UNKNOWN`（不设 ABSENT） | **改**：独立列替代 `protein_tags_json` + 3 个扁平列；**增**：鸭/其它禽类（规格中常见）。素食由饮食认证表达 |
| 饮食认证 `vegetarian / vegan / halal / gluten_free` | `CONFIRMED_PRESENT` / `OPTION_AVAILABLE` / `CONFIRMED_ABSENT` / `UNKNOWN` | 保留 |
| `spice_level` + `is_spice_adjustable` | 同 Neon | 保留 |
| `portion_class` | `SINGLE` / `SHARED_MULTI` / `CATERING` / `UNKNOWN` | **改**：增加 `CATERING`（“for 15”“25 wraps”“30 X”）；判定结合数量正则与“同店同类价格离群” |
| 轻忌口 `offal / alcohol` | `PRESENT` / `LIKELY_PRESENT` / `UNKNOWN` | **改**：只保留内脏与酒精；葱蒜、香菜在中澳菜单几乎都不写，规则覆盖率极低，交给前端关键词排除 |
| `wilson_score` | 0–1 | 保留，仅 Uber Eats 有样本的菜品 |
| `flavor_tags` | — | **延后**到 Sprint 2 |

**门店级（`restaurant_profile`）**

| 字段 | 相对 Neon |
| --- | --- |
| `cuisine_group`（13 个，删掉 `MULTI_ASIAN`，改用 `FOOD_COURT` 作为 `venue_type`） | **改**：美食广场是业态不是菜系 |
| `sub_cuisine` 只对 `CHINESE` 启用（川/湘/粤/西北/东北/台江浙/综合），其它为 `NULL` | **改** |
| `serves_lunch / serves_dinner / open_weekends / hours_parse_status` | 保留；删 `serves_late_night`（午餐产品无用） |
| `typical_main_price_<channel>` + `budget_tier` | 保留，但只用 Phase 0 清洗后的 `VALID`、非条件价、`portion_class = SINGLE`、非饮品/加料/甜品，且**分渠道各算一份**；样本数 < 5 时为 `NULL` |
| `halal_venue_status / veg_friendly_status` | 保留，只汇总菜单显式证据；`REVIEW_MENTIONED` 状态挪到评论特征里 |

**评论特征（`restaurant_review_features`，内部使用）**

- 保留 `portion_signal`、`value_for_money`、`service_speed`、`solo_lunch_friendly`，增加 `weighted_sample_size`（按 `published_relative` 做时间衰减，例如半衰期 18 个月）与 `oldest_bucket` / `newest_bucket`。
- `signature_dishes`：只保留能匹配到本店 `dish_id` 的提及，未匹配的丢弃。
- 删除 `store_flavor_tags_json`（自由文本）、`supporting_review_ids_json` 的展示用途（仅审计内部保留）。
- 删除 `avg_delivery_markup_*`（价格统计，不属于评论；且受堂食价新鲜度影响，Sprint 1 不提供）。
- Sprint 1 不在前端展示；只用于推荐排序与 AI 解释时的“内部参考”。

### 4.4 挖掘管线

```text
services/enrichment/
  rules/         # 关键词词典、反例词典、否定前缀（版本化 YAML）
  tier1.py       # 营业时间、价格统计、Wilson、菜单显式标签
  tier2.py       # 规则引擎：蛋白、过敏原阳性、辣度、份量、内脏/酒精
  tier3_llm.py   # 默认关闭；读取 source 权限后才执行
  guard.py       # 不变量检查（见下）
  reduce.py      # 证据 → dish_filter_facets / restaurant_profile
  tests/         # 8 类陷阱 + 不变量 + 金标集回归
```

要点：

1. **纯函数 + 输出文件**：每层输入为只读数据库快照，输出为 JSONL 证据，再由 `reduce.py` 一次性入库。重跑完全可重复，可直接 diff 两次运行的结果。
2. **规则中加入“菜系先验”只能产出 `LIKELY_PRESENT`**，例如泰式炒河粉 → 花生、鱼露（`fish`）；从不产出 ABSENT。
3. **跨渠道一致性**：792 道菜同时出现在 Uber Eats 与 Google Maps；两边证据冲突（一边写 `(V)`，另一边描述含 bacon）时，取更危险的一侧并标记 `CONFLICT` 待审。
4. **Guard 不变量（单元测试 + 入库前断言）**：
   - 任何 `CONFIRMED_ABSENT`（过敏原）或 `CONFIRMED_PRESENT`（halal / vegan / gluten_free）都必须有 `evidence_type ∈ {MENU_LABEL, HUMAN}`；
   - 来自 OCR 的 `MENU_LABEL` 还需 `ocr_quality ≠ LOW`，否则降为 `UNKNOWN`；
   - 命中肉类词典（且未命中 mock / vegan 反例）时，`vegetarian` / `vegan` 必须为 `CONFIRMED_ABSENT`，猪肉命中时 `halal` 必须为 `CONFIRMED_ABSENT`；
   - Tier 3 输出中出现 ABSENT 类值一律丢弃并计数；
   - 评论输入中不含 `author_*` 字段；输出中引用的 `dish_id` 必须属于该门店。
5. **Tier 3 的使用范围收窄**：只处理 Tier 2 无法判定的菜品（预计 20–30%），并且只补 `LIKELY_PRESENT`、菜系二级分类与份量判断；评论汇总在合规确认前不做。

### 4.5 过滤语义（对后端的契约）

沿用 Neon §7.1 的双轨，补充三点：

1. **STRICT 只读 `review_state = HUMAN_VERIFIED` 或已发布到 `menu_item_revision` 的证据**。自动挖掘出的 `MENU_LABEL` 也要人工确认后才能参与 STRICT。现实结果是 Sprint 1 的 STRICT 过敏原筛选几乎会是空集，这是正确行为，前端需提前设计空结果文案（“目前没有经核实不含花生的菜品，请直接向商家确认”）。
2. **即使 `CONFIRMED_ABSENT`，也提示交叉污染**：菜单写 “Nut Free” 不等于厨房无坚果。
3. **过滤在规格级执行**：`EXCLUDE_PRESENT` 排除的是含猪肉的规格，而不是整道菜；推荐结果需返回具体 `variant_key`。

### 4.6 验收方式

| 指标 | 方法 | 门槛 |
| --- | --- | --- |
| 不越权（无证据的 ABSENT / 认证） | Guard 不变量 + CI 单元测试，全量检查 | 0 例（代码保证，不靠抽样） |
| 8 类语义陷阱 | 每类 ≥ 5 条固定用例的回归测试 | 全部通过 |
| 蛋白 / 过敏原阳性 / 辣度 / 份量 | **金标集**：分层抽样约 300 道菜（按菜系 × dish_type），人工标注一次，长期复用 | 每个标签报告 precision 与 recall；蛋白 precision ≥ 95%，过敏原阳性 recall ≥ 85% |
| 价格派生 | 对 10 家店人工核对中位价与预算档 | 预算档全部一致 |
| PII | 扫描所有派生表与 LLM 请求日志 | 0 例 |

金标集同时作为后续换模型、改规则时的回归基线。

---

## 5. Schema 草案（Flyway V4，MySQL 8.4）

> 仅示意结构；SQLite 本地库由 Python 脚本单独建表，不追求同一份 DDL 兼容两端。

```sql
-- 订单级费用从菜品价格中迁出
CREATE TABLE channel_fee_observation (
    fee_observation_id VARCHAR(64) PRIMARY KEY,
    restaurant_id VARCHAR(64) NOT NULL,
    source_channel VARCHAR(32) NOT NULL,
    fee_type VARCHAR(32) NOT NULL,          -- DELIVERY_FEE, SERVICE_FEE, SMALL_ORDER_FEE
    amount DECIMAL(12,2) NULL,              -- NULL 表示未知，不用 0.00
    context_json JSON NULL,                 -- 观察时的地址/时段等
    observed_at DATETIME(6) NOT NULL,
    KEY idx_cfo_rest (restaurant_id, source_channel, observed_at),
    CONSTRAINT fk_cfo_rest FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id)
);

ALTER TABLE prices ADD COLUMN price_condition VARCHAR(24) NOT NULL DEFAULT 'STANDARD';
-- STANDARD, MEMBER_ONLY, GUEST, PROMO；delivery_fee 列标记废弃，后端不得读取

CREATE TABLE mining_run (
    mining_run_id VARCHAR(64) PRIMARY KEY,
    pipeline_version VARCHAR(32) NOT NULL,
    rules_version VARCHAR(32) NOT NULL,
    llm_model VARCHAR(64) NULL,
    input_snapshot_hash CHAR(64) NOT NULL,
    stats_json JSON NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
);

CREATE TABLE item_attribute_evidence (
    evidence_id VARCHAR(64) PRIMARY KEY,
    target_type VARCHAR(16) NOT NULL,       -- RESTAURANT, DISH, VARIANT
    target_id VARCHAR(128) NOT NULL,        -- VARIANT 为 dish_id + ':' + variant_key
    canonical_ref VARCHAR(64) NULL,         -- V1 menu_item_id / offer_id
    attr_key VARCHAR(48) NOT NULL,
    attr_value VARCHAR(32) NOT NULL,
    evidence_type VARCHAR(24) NOT NULL,
    evidence_ref VARCHAR(255) NULL,
    confidence DECIMAL(4,3) NOT NULL,
    review_state VARCHAR(16) NOT NULL DEFAULT 'AUTO',
    mining_run_id VARCHAR(64) NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    KEY idx_iae_target (target_type, target_id, attr_key),
    KEY idx_iae_run (mining_run_id),
    CONSTRAINT fk_iae_run FOREIGN KEY (mining_run_id) REFERENCES mining_run(mining_run_id)
);

CREATE TABLE dish_filter_facets (
    dish_id VARCHAR(64) NOT NULL,
    variant_key VARCHAR(128) NOT NULL,
    restaurant_id VARCHAR(64) NOT NULL,
    allergen_peanut VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_tree_nut VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_milk VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_egg VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_sesame VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_fish VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_crustacea VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_mollusc VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_soy VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_lupin VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_wheat VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    allergen_gluten VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    protein_pork VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    protein_beef VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    protein_chicken VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    protein_lamb_goat VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    protein_seafood VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    protein_other_poultry VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    cert_vegetarian VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    cert_vegan VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    cert_halal VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    cert_gluten_free VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN',
    has_offal VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    has_alcohol VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    spice_level VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    is_spice_adjustable TINYINT(1) NOT NULL DEFAULT 0,
    portion_class VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    wilson_score DECIMAL(5,4) NULL,
    has_human_verified TINYINT(1) NOT NULL DEFAULT 0,
    mining_run_id VARCHAR(64) NOT NULL,
    PRIMARY KEY (dish_id, variant_key),
    KEY idx_dff_rest (restaurant_id),
    KEY idx_dff_common (protein_pork, spice_level, portion_class)
);

CREATE TABLE restaurant_profile (
    restaurant_id VARCHAR(64) PRIMARY KEY,
    cuisine_group VARCHAR(32) NOT NULL DEFAULT 'UNKNOWN',
    sub_cuisine VARCHAR(32) NULL,
    serves_lunch TINYINT(1) NULL,
    serves_dinner TINYINT(1) NULL,
    open_weekends TINYINT(1) NULL,
    hours_parse_status VARCHAR(16) NOT NULL DEFAULT 'MISSING',
    typical_main_price_delivery DECIMAL(12,2) NULL,
    typical_main_price_dinein DECIMAL(12,2) NULL,
    price_sample_size_delivery INT NOT NULL DEFAULT 0,
    price_sample_size_dinein INT NOT NULL DEFAULT 0,
    budget_tier VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    halal_venue_status VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN',
    veg_friendly_status VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN',
    mining_run_id VARCHAR(64) NOT NULL,
    KEY idx_rp_filter (cuisine_group, serves_lunch, budget_tier)
);
```

`restaurant_review_features` 结构同 §4.3，Phase 2 合规确认后再建。

---

## 6. 对 Neon 待核对清单（§8）的回应

| # | Neon 推荐 | Opus 意见 |
| --- | --- | --- |
| Q1 双轨过滤 | 过敏原/宗教 STRICT，日常 EXCLUDE | **同意**，补充：STRICT 只认人工核实证据；过滤在规格级执行 |
| Q2 四态 vs 三态 | 库内四态 | **同意库内四态**；对外 API 按 [data-requirements.md §5.3](../../01-requirements/data-requirements.md) 映射为三态 + `evidence_type` |
| Q3 扁平列 vs JSON | 扁平列 + JSON 双存 | **改**：证据窄表为事实源，扁平投影表可重建，不存 JSON 副本 |
| Q4 评论挖掘节奏 | 本机先跑入库，展示前再等合规 | **改**：处理前就需 `llm_processing_allowed`；Sprint 1 只用确定性关键词统计做内部排序特征 |
| Q5 V1/V4 同步 | 挖掘写 V3 卫星表，审核后投影 V1 | **部分同意**：发布流向一致，但前置 Phase 0 明确 V3 只是投影层，证据表同时记录 `canonical_ref` |
| Q6 中餐二级 & 客单价 | 中餐 7 个二级；主菜中位价 | **同意**中餐二级；其它菜系不做二级；客单价分渠道、排除条件价与多人份、样本 < 5 不出值 |
| Q7 葱蒜/香菜/内脏 | 显式提及才标 | **进一步收窄**：只保留内脏与酒精字段，葱蒜/香菜交前端关键词排除 |

---

## 7. 实施顺序与工作量估计

| 步骤 | 内容 | 依赖 | 粗估 |
| --- | --- | --- | --- |
| 1 | Phase 0：P0-1 ~ P0-7 | 无 | 2–3 天 |
| 2 | 金标集 300 道菜人工标注 + 8 类陷阱用例 | 无，可与 1 并行 | 1–2 天 |
| 3 | Tier 1 + Tier 2 + Guard + reduce，跑出第一版 `dish_filter_facets` / `restaurant_profile` | 1 | 3–4 天 |
| 4 | 用金标集评估，调规则 | 2、3 | 1–2 天 |
| 5 | 后端接入双轨过滤（规格级）与前端空结果文案 | 3 | 跟随 Sprint 1 |
| 6 | 合规确认后：Tier 3 补全、评论特征 | `llm_processing_allowed = ALLOWED` | 待定 |
| 7 | 人工审核流与 `menu_item_revision` 投影 | 业务 API 就绪 | 待定 |

步骤 1–4 全部在本地完成，不调用外部 LLM，也不需要等后端代码存在，可以马上开始。

---

## 8. 参考

- [FSANZ：Allergen labelling（PEAL）](https://www.foodstandards.gov.au/consumer/labelling/allergen-labelling)
- [Queensland safefood：Understanding PEAL](https://safefood.qld.gov.au/newsroom/understanding-plain-english-allergen-labelling-peal-for-packaged-food)
- 仓库内：[data-requirements.md](../../01-requirements/data-requirements.md) §2.1、§4.2–4.3、§5.3、§6；[collected-data-spec.md](../../03-specs/data/collected-data-spec.md) 权限标记一节；Flyway `V1`–`V3`
