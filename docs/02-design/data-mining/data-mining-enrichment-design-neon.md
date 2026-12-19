# Large-Lunch-Model：数据挖掘与标签增强设计方案（Neon 草案）

- **文档版本**：v0.1（设计草案，供跨 Agent 评审核对）
- **作者标识**：Neon
- **更新日期**：2026-12-12（Australia/Sydney）
- **适用范围**：基于当前已完成 CV 标注的 Kingsford + Kensington 两区数据集（99 家餐馆、8,160 道菜品、9,953 条报价、722 张菜单图、2,757 条商家评论），为后续 **Spring Boot 后端查询筛选、Next.js 前端展示、FastAPI AI 选餐推荐与人工审核**提供“高价值、不过度膨胀”的结构化增强字段。
- **上位基线**：[数据要求](../../01-requirements/data-requirements.md)、[Sprint 1 MVP 与 User Stories](../../01-requirements/sprint-1-mvp-and-user-stories.md)、[已采集数据格式规范](../../03-specs/data/collected-data-spec.md)、[已标注数据与 CV 识别规范](../../03-specs/data/annotated-data-spec.md)、[技术栈与架构要求](../../../tech-stack-requirements.md)

---

## 1. 设计背景与核心原则

截至 2026-12-10，我们已将两区 99 家门店的菜品与价格拆分落地为 `restaurants` / `dishes` / `prices` 与 `delivery_ubereats` / `dine_in_google_maps`（Flyway `V3`）。但要支撑真实的选餐筛选与 AI 推荐，当前表结构还存在四个明显短板：

1. **菜系扁平且混杂**：当前 `primary_cuisine` 把 29 家中餐（湘/川/粤/东北/新疆/兰州/台式）混在一个 `Chinese` 标签里，且混入了 `Chicken`、`Noodles`、`Ramen`、`Salads` 等“菜品类型”标签。
2. **忌口与过敏原几乎空白**：`dishes.dietary_tags_json` 当前覆盖率仅 **9.7%（788 / 8,160）**，且规范库 `menu_item_revision.dietary_facts_json` / `allergen_facts_json` 为 **0%**，后端无法支撑“不吃猪肉 / 不吃海鲜 / 不吃辣 / 花生过敏 / 清真 / 素食”等高频条件。
3. **单人午餐业务画像缺失**：菜单里混有 82 道明确的多人套餐/拼盘（如 `$69.80 四人餐`、`$188 整只澳龙`），营业时间未解析出是否开午餐，价格档还依赖粗糙的 Google Maps `$$`。
4. **高信息密度评论未被结构化利用**：本地库已有 **2,673 条带正文评论**（覆盖 92/99 家店，Google Maps 均长 276.6 字符），其中大量包含份量、性价比、出餐速度、辣度、招牌菜与忌口线索，但目前仍停留在非结构化长文本。

### 四条工程设计原则（“够用、安全、好开发、不事无巨细”）

1. **高信号优先，拒绝字段爆炸**：只挖“前后端直接用来做筛选/展示/排序、或 AI 用来避坑/解释”的维度；每个维度枚举数量严格克制（5–15 个），避免在 99 家店体量下出现严重稀疏标签。
2. **不对等安全原则（Asymmetric Safety Principle）**：
   - **正向标出“含有/可能含有”**（用于排除风险菜品与红标预警）——允许规则词典与 LLM 结合菜名/描述/菜系做高覆盖挖掘；
   - **负向背书“绝对不含某过敏原 / 严格清真 / 严格无麸质”**——**严禁** AI 脑补！仅当菜单原文/图标明示（如 `[GF]`、`Vegan`、`Halal`、`Nut Free`）或商家人工确认时，才允许写入 `CONFIRMED_ABSENT`（过敏原）或 `CONFIRMED_PRESENT`（饮食认证）；其余一律保持 `UNKNOWN`，严守 [data-requirements.md](../../01-requirements/data-requirements.md) 第 5.3 节红线。
3. **业务主表与挖掘画像解耦**：菜名、价格、外链等核心事实与数据挖掘衍生画像分表存放（1:1 卫星表），重跑挖掘算法时**绝不覆盖已人工审核的主表字段**，同时保持 Spring Boot / MyBatis 只需单次主键 `LEFT JOIN` 即可完成组合筛选。
4. **全链路可追溯 + 严格剥离 PII**：每一条非 `UNKNOWN` 的挖掘结果都记录证据来源类型与置信度；评论挖掘绝不把 `author_name` / `author_profile_url` 写入衍生表或 Prompt。

---

## 2. 现有数据实测信号盘点（为什么能挖、哪里有坑）

在设计字段前，对本机 `large_lunch_annotated.sqlite`（8,160 道菜、99 家店）与 `large_lunch_local.sqlite`（2,673 条有效正文评论）做了全量信号扫描，结果如下：

### 2.1 菜品文本中可直接挖掘的高频信号（N = 8,160，其中 56.0% 含描述）

| 信号类别 | 规则初筛命中菜品数 | 占全库比例 | 挖掘价值判断 |
| --- | ---: | ---: | --- |
| 鸡肉 (`CHICKEN`) | 1,565 | 19.2% | 极高 — 日常蛋白偏好/筛选核心 |
| 含辣信号 (`SPICY`) | 1,553 | 19.0% | 极高 — 吃辣/不吃辣是高频决策条件 |
| 乳制品 (`DAIRY`) | 1,024 | 12.5% | 极高 — 乳糖不耐受/忌奶高发 |
| 猪肉 (`PORK`) | 1,000 | 12.3% | 极高 — 宗教/个人不吃猪肉核心排除项 |
| 牛肉 (`BEEF`) | 948 | 11.6% | 极高 — 不吃牛肉人群核心排除项 |
| 甲壳/软体海鲜 (`SHELLFISH`) | 916 | 11.2% | 极高 — 严重过敏原 + 忌海鲜 |
| 葱/蒜/洋葱/香菜 (`ALLIUM/CORIANDER`) | 817 | 10.0% | 高 — 华人圈极高频个人忌口 |
| 蛋类 (`EGG`) | 786 | 9.6% | 高 — 常见过敏原与纯素排除项 |
| 大豆/芝麻 (`SOY/SESAME`) | 672 | 8.2% | 中高 — 澳洲法定过敏原 |
| 鱼类 (`FISH`) | 669 | 8.2% | 高 — 过敏原 + 素食排除项 |
| 显式菜单饮食标牌 (`V/VG/GF/Halal`) | 317 | 3.9% | 极高 — 硬安全认证的权威事实来源（合原 CV 标牌后达 788 条） |
| 花生/坚果 (`PEANUT/TREE_NUT`) | 259 | 3.2% | 极高 — 致死级高危过敏原，必须高亮预警 |
| 内脏/蹄筋 (`OFFAL`) | 134 | 1.6% | 中高 — 强个人忌口（牛肚/肥肠/猪肝/鸭血/鸡爪） |
| 羊肉 (`LAMB`) | 127 | 1.6% | 中 — 个人蛋白忌口 |
| 多人分享/套餐 (`FOR_2+`) | 82 | 1.0% | 极高 — 防止单人午餐推荐误召回多人大餐 |
| 含酒精 (`ALCOHOL`) | 34 | 0.4% | 中 — 宗教/工作日午餐排除 |

### 2.2 商家评论中的高价值信号（N = 2,673 条正文评论，覆盖 92/99 家店）

| 评论信号主题 | 命中评论数 | 覆盖门店数 | 可支撑场景 |
| --- | ---: | ---: | --- |
| 口味与辣度 (`spicy/mala/oily/salty/fresh`) | 682 | 84 / 99 | 门店口味标签、AI 门店概览 |
| 份量与性价比 (`portion/generous/cheap/value`) | 561 | 84 / 99 | 学生预算午餐核心卖点排序 |
| 午餐/学生/单人堂食 (`lunch/UNSW/solo/quick`) | 426 | 79 / 99 | 场景推荐与“适合一人快吃”标签 |
| 出餐速度与排队 (`fast/quick/wait/queue`) | 291 | 71 / 99 | 课间/午休赶时间选餐 |
| 饮食限制提及 (`halal/veg/allergy/no pork`) | 69 | 41 / 99 | 仅作“评论提及线索”，不冒充官方认证 |
| 支付/附加费 (`cash only/surcharge/card fee`) | 39 | 29 / 99 | 堂食实用避坑提示 |

### 2.3 实测中澳菜单 8 大典型语义陷阱（为什么不能只跑正则）

本库实测存在以下高频误报陷阱，挖掘管线必须显式防呆：

1. **`Eggplant`（70 道）≠ 含蛋 `EGG`**：如 `Terong Balado (V)`、`Medium Baba Ghanouj`。
2. **`Coconut Milk / Coconut Cream`（29 道）≠ 含乳制品 `DAIRY`**：如 `Lontong Sayur`、`Gang Dang Chicken Curry`。
3. **`鱼香茄子 / 鱼香肉丝`（14 道）≠ 含鱼 `FISH`**：传统川菜“鱼香”不含鱼，但常含**猪肉末**与葱姜蒜。
4. **`Vegan Beef / Vegetarian Mutton / Mock Duck`（10 道）≠ 真肉**：如 `Vegan Beef Deluxe Pizza (VG)`、`ROTI VEGETARIAN CURRY MUTTON`。
5. **`Hot Chocolate / Hot Tea / Hot Dog`（23 道）≠ 辣 `SPICY`**：`Hot` 仅表示温度而非辣味。
6. **`Gluten Free Soy Sauce` / `Peanut-Free` / `Dairy-Free`（13 道）**：否定前缀不可反触发对应过敏原阳性。
7. **营业时间粘连格式**：如 `Betawi's Kitchen` 存在 `"11:30 am–3 pm5–8:30 pm"`（两段营业时间中间缺分隔符），时间解析器须支持多段拆解。
8. **菜品名含糊但菜系决定默认风险**：如中式凉拌/麻辣烫/泰式炒粉默认常含花生碎、芝麻或鱼露，规则没抓到时可按菜系常识标为 `UNKNOWN`（绝不标 `CONFIRMED_ABSENT`），只在确有强特征时标 `LIKELY_PRESENT`。

---

## 3. 范围边界：做什么 vs 明确不做（Anti-Scope）

为确保“信息足够好用，但不陷入事无巨细的无底洞”，明确划定本轮挖掘范围：

| 类别 | ✅ 本轮纳入挖掘（精简、高 ROI） | ❌ 本轮明确不做（防过度工程） |
| --- | --- | --- |
| **菜系** | 2 层固定枚举：13 个大菜系 `cuisine_group` + 约 18 个高频 `sub_cuisine` | 不做 50+ 细粒度地域菜系树（如把粤菜再拆潮汕/顺德/客家） |
| **过敏原** | 聚焦澳洲高频 **Top 8 组**（花生坚果、甲壳海鲜、鱼、乳制品、蛋、麸质、大豆、芝麻）四态标注 | 不做羽扇豆 (lupin)、亚硫酸盐 (sulphites)、芹菜、芥末等在澳洲普通菜单几乎零标注的冷门项 |
| **忌口与蛋白** | 7 类核心蛋白 `protein_tags` + 4 项高频个人忌口（内脏/香菜/葱蒜/酒精）+ 4 项饮食认证（蛋奶素/纯素/清真/无麸质） | 不做 30+ 细碎配料列（如不吃胡萝卜、不吃香菇、不吃青豆）——长尾配料走 `description` 全文排除 |
| **口味与份量** | 5 级辣度 `spice_level` + 可调辣布尔 + `portion_for_n`（单人/多人）+ 最多 3 个简明口味标签 | **绝不估算卡路里、碳水/蛋白/脂肪克数**，不做完整食材 BOM 克重拆解 |
| **营业与价格** | 从已有 `opening_hours_json` 派生 4 个餐段布尔；从已有 `prices` 算主菜中位价、预算档与外卖溢价率 | 不做实时“此刻是否营业”强承诺、不做动态排队分钟数或实时库存 |
| **评论挖掘** | 仅 6 个结构化门店口碑维度 + Top 3–5 评论招牌菜（带样本数与脱敏证据 ID） | 不训练自研情感分类模型、不做细粒度评论情绪打分矩阵、不保留评论者 PII |

---

## 4. 核心维度详细设计

### 4.1 门店两层标准化菜系（清洗现有混乱标签）

解决当前 `primary_cuisine` 混入 `Ramen`/`Chicken`/`Salads` 且 `Chinese` 过粗的问题，引入规范两层结构（原有 `cuisine_tags_json` 保留作搜索别名）：

| `cuisine_group`（大菜系，13 枚举） | 中文展示名 | 对应典型 `sub_cuisine`（仅高频细分，其余用 `GENERAL`） |
| --- | --- | --- |
| `CHINESE` | 中餐 | `SICHUAN`（川菜/麻辣）、`HUNAN`（湘菜）、`CANTONESE`（粤菜/烧腊/茶餐厅）、`NORTHWEST_XINJIANG`（西北/新疆/兰州）、`DONGBEI_NORTHERN`（东北/北方）、`TAIWANESE_JIANGNAN`（台式/沪/江浙）、`CHINESE_GENERAL`（综合中餐） |
| `JAPANESE` | 日料 | `RAMEN`、`SUSHI`、`DONBURI_IZAKAYA` |
| `KOREAN` | 韩餐 | `KOREAN_BBQ_CHICKEN`、`KOREAN_GENERAL` |
| `THAI` | 泰餐 | `THAI_GENERAL` |
| `VIETNAMESE` | 越餐 | `PHO_BANH_MI`、`VIETNAMESE_GENERAL` |
| `INDONESIAN` | 印尼菜 | `INDONESIAN_GENERAL` |
| `MALAYSIAN` | 马来/南洋菜 | `MALAYSIAN_GENERAL` |
| `SOUTH_ASIAN` | 印度/南亚 | `INDIAN_CURRY` |
| `MIDDLE_EASTERN` | 中东/烤肉 | `KEBAB_SHAWARMA`、`LEBANESE_PIZZA` |
| `ITALIAN` | 意餐 | `PIZZA_PASTA` |
| `WESTERN_FAST` | 西式快餐/轻食 | `BURGERS_CHICKEN`、`SANDWICH_SALAD` |
| `PUB_AUSTRALIAN` | 澳式 Pub / Bistro | `PUB_BISTRO` |
| `MEXICAN` | 墨西哥菜 | `MEXICAN_GENERAL` |
| `MULTI_ASIAN` | 综合亚洲 / 美食广场 | `FOOD_COURT`、`ASIAN_FUSION` |

> **开发收益**：前端一级筛选用 `cuisine_group`（每类均有充足门店），用户点开“中餐”后仅对中餐展开二级风味胶囊（川/湘/粤/西北/东北等），完美贴合 UNSW 周边 35+ 家中餐的真实分布。

---

### 4.2 菜品忌口与过敏原双层模型（核心设计）

将“可能致命/宗教硬约束”与“日常饮食偏好”清晰分层，彻底避免把所有概念揉成一团 JSON 数组。

#### Layer A：硬安全与认证层（Hard Safety & Certification）

1. **Top 8 过敏原状态（`allergen_states_json`）** — 统一采用**内部四态**（对外严格 API 可按规则映射为三态）：
   - `CONFIRMED_PRESENT`：菜名、菜单印刷说明或官方标注明确含该过敏原（如 `Peanut Satay`、`Cheese Burger`、`Prawn Dumpling`）。
   - `LIKELY_PRESENT`：规则/LLM 根据菜品固有成分或菜系常识高度确信含有，但菜单未逐字写明（如 `Pad Thai` 通常含花生/鱼露、`Carbonara` 含蛋奶麸质、`Mapo Tofu` 含大豆）。**用途**：主动排除或前端橙色“可能含有”预警。
   - `CONFIRMED_ABSENT`：**仅允许来自菜单显式标注**（如 `[GF]`、`Dairy Free`、`Nut Free`、`Vegan` 对蛋奶/海鲜的显式排除）或人工商家确认。**算法/LLM 严禁产出此状态！**
   - `UNKNOWN`：证据不足时的唯一合法默认态。

   8 组固定键名：
   - `peanut_tree_nut`（花生/坚果）
   - `shellfish`（甲壳/软体海鲜）
   - `fish`（鱼类）
   - `dairy`（乳制品）
   - `egg`（蛋类）
   - `gluten`（麸质/麦类）
   - `soy`（大豆）
   - `sesame`（芝麻）

2. **4 项饮食体系认证（`dietary_cert_json`）**：
   - 键名：`vegetarian`、`vegan`、`halal`、`gluten_free`
   - 枚举值：`CONFIRMED_PRESENT`（菜单显式标明）、`OPTION_AVAILABLE`（如菜单标 `(GFO)` / `(VO)` / `(VGO)`）、`CONFIRMED_ABSENT`（如明显含猪肉对 `halal`/`vegetarian` 必定为 `CONFIRMED_ABSENT`）、`UNKNOWN`。
   - **关键推论边界**：含猪肉菜品可以确定地将 `halal` 与 `vegetarian`/`vegan` 标为 `CONFIRMED_ABSENT`（正向排除，安全）；但“没看到猪肉字样”**绝不能**把 `halal` 标为 `CONFIRMED_PRESENT`！

#### Layer B：日常偏好与轻忌口层（Soft Preferences & Avoidances）

1. **核心蛋白/肉类标签（`protein_tags_json`，多选枚举，共 7 项）**：
   - `PORK`、`BEEF`、`CHICKEN`、`LAMB_GOAT`、`SEAFOOD_FISH`、`PLANT_TOFU_EGG`、`NONE_OR_DRINK`
   - 同步提供 4 个高频查询衍生标志位（或枚举列），让 MySQL 直接走索引免解析 JSON：`pork_status`、`beef_status`、`seafood_status`、`veg_signal`（取值 `PRESENT` / `LIKELY_PRESENT` / `ABSENT_BY_EXPLICIT_CERT` / `UNKNOWN`）。
2. **辣度等级（`spice_level` + `is_spice_adjustable`）**：
   - `spice_level`：`UNKNOWN` | `NONE`（明确不辣/清淡/甜品/饮品）| `MILD`（微辣）| `MEDIUM`（中辣）| `HOT`（重辣/麻辣）
   - `is_spice_adjustable`：`0 / 1`（菜单或描述写明“辣度可选/微辣中辣特辣/可免辣”）
3. **4 项高频个人忌口（`avoidance_flags_json`）**：
   - `OFFAL`（内脏/蹄筋/鸭血/鸡爪）
   - `CORIANDER`（香菜 — 仅菜名/描述明示时标 `CONFIRMED_PRESENT`，典型必放香菜菜式如兰州拉面/越南河粉可标 `LIKELY_PRESENT`）
   - `ALLIUM`（葱/蒜/洋葱/韭菜 — 仅明示时标）
   - `ALCOHOL`（含酒精饮品或酒类烹调）
4. **份量人数与简明口味（直接服务单人午餐 AI 推荐）**：
   - `portion_for_n`：`SINGLE`（单人份主餐/饮品/小吃）| `SHARED_MULTI`（2 人及以上套餐/大拼盘/整条烤鱼/大份合菜）| `UNKNOWN`
   - `flavor_tags_json`：每道菜最多 **3 个**精简口味/烹调标签（从 12 个受控词表中选择：`SAVORY` 咸鲜、`SWEET_SOUR` 酸甜、`SPICY_NUMBING` 麻辣、`SOUR_SPICY` 酸辣、`CRISPY_FRIED` 油炸酥脆、`CHARGRILLED` 炭烤烟熏、`LIGHT_BROTH` 清汤清淡、`RICH_CREAMY` 浓郁芝士奶油、`CURRY_AROMATIC` 咖喱香料、`SWEET` 甜味、`COLD_REFRESHING` 冰爽凉拌、`GARLIC_PEPPER` 蒜香黑椒）。

---

### 4.3 门店级实用画像（零成本确定性派生 + 评论轻量挖掘）

#### A. 确定性派生字段（直接挂在 `restaurants`，零 LLM 成本）

1. **营业餐段（从 `opening_hours_json` 72/99 家解析）**：
   - `serves_lunch`（`1/0/NULL`：11:30–14:30 有营业）
   - `serves_dinner`（`1/0/NULL`：17:30–20:30 有营业）
   - `serves_late_night`（`1/0/NULL`：21:30 后仍营业）
   - `open_weekends`（`1/0/NULL`：周六或周日营业）
   - `hours_parse_status`（`PARSED` / `PARTIAL` / `MISSING`）
2. **真实客单价与预算档（从 `prices` 剔除 `BEVERAGE`/`ADDON_SIDE`/`DESSERT`/`SHARED_MULTI` 后计算主菜/主食中位价）**：
   - `typical_main_price_dinein`（`DECIMAL(12,2)` 或 `NULL`）
   - `typical_main_price_delivery`（`DECIMAL(12,2)` 或 `NULL`）
   - `budget_tier`：`UNDER_15` | `15_TO_22` | `22_TO_30` | `OVER_30` | `UNKNOWN`
3. **门店级饮食友好度（汇总旗下菜品显式认证 + 门店名称/分类）**：
   - `halal_venue_status`：`CONFIRMED_HALAL` | `HALAL_OPTIONS` | `REVIEW_MENTIONED` | `UNKNOWN`
   - `veg_friendly_status`：`VEG_ONLY` | `MANY_OPTIONS`（≥5 道显式素食菜）| `SOME_OPTIONS`（1–4 道）| `REVIEW_MENTIONED` | `UNKNOWN`

#### B. 评论与跨渠道口碑派生表（`restaurant_review_signals`，1:1 关联 `restaurants`）

覆盖 92/99 家有评论门店，样本数 `< 3` 条自动标记 `signal_reliability = 'LOW'`：
- `portion_signal`：`GENEROUS` | `NORMAL` | `SMALL` | `UNKNOWN`
- `value_for_money`：`HIGH` | `AVERAGE` | `LOW` | `UNKNOWN`
- `service_speed`：`FAST` | `NORMAL` | `SLOW_OR_QUEUE` | `UNKNOWN`
- `solo_lunch_friendly`：`YES` | `MIXED` | `GROUP_ORIENTED` | `UNKNOWN`
- `store_flavor_tags_json`：2–5 个客观高频口味/体验标签（如 `["锅气足", "偏辣", "分量大"]`）
- `signature_dishes_json`：Top 3–5 评论高频点名招牌菜（含提及次数）
- `review_notices_json`：结构化实用提醒（仅存 `cash_only_mentioned`、`card_surcharge_mentioned`、`halal_mentioned`、`veg_friendly_mentioned`、`long_queue_lunch`，全部显式标注“来自顾客评论，以门店为准”）
- `avg_delivery_markup_aud` / `avg_delivery_markup_pct`：来自 `v_price_comparison_dinein_vs_delivery` 的实测堂食 vs 外卖溢价统计
- `review_sample_count` + `supporting_review_ids_json`（仅存内部 `review_id`，零 PII！）

#### C. 菜品热度平滑分（`wilson_popularity_score`）

针对 `menu_item_rating`（1,141 条），落地 [collected-data-spec.md](../../03-specs/data/collected-data-spec.md) 第 7.2 节的 **Wilson Score Lower Bound（z = 1.96）**：
- 输入 Uber Eats `thumbs_up_pct` 与 `rating_count`，把 `100% (1 vote)` 平滑降权至约 `0.207`，而 `97% (732 votes)` 保持在约 `0.955`，彻底消除长尾小样本霸榜问题；
- 叠加 `popularity_badge`（如 `#1 most liked`、`Popular on Google Maps`）与评论点名次数，供后端默认排序与 AI 选菜加权。

---

## 5. 数据库 Schema 演进方案（Flyway V4 草案）

### 5.1 为什么采用“主表轻量增量列 + 2 张 1:1 卫星表”？

- **对比方案 A（全塞进 `dishes` 表）**：`dishes` 会膨胀至 45+ 列，且每次迭代规则词典/LLM 挖掘都要 `UPDATE` 主表，容易与人工审核字段冲突。
- **对比方案 B（全拆成多对多 EAV 关联表）**：写一条“预算 ≤ $20 + 不吃猪肉 + 不含花生 + 微辣以内”的 SQL 需要 JOIN 4–5 张关联表，MyBatis-Plus 编写和索引调优成本飙升。
- **推荐方案（本设计：Flyway V4）**：
  1. `restaurants` 仅增加 10 个高频筛选标量列（菜系两层、餐段 4 布尔、客单价与预算档、门店清真/素食状态）；
  2. 新增 **`dish_dietary_profile`**（与 `dishes` 1:1 共享 `dish_id` 主键）：承载过敏原、饮食认证、蛋白、辣度、轻忌口、份量、口味、Wilson 热度分与证据溯源；
  3. 新增 **`restaurant_review_signals`**（与 `restaurants` 1:1 共享 `restaurant_id` 主键）：承载评论挖掘与跨渠道溢价画像；
  4. 新增 **`data_mining_run`**（轻量批次审计表）：记录挖掘版本号、词典/模型版本与质量指标。

```mermaid
erDiagram
    restaurants ||--o| restaurant_review_signals : "1:1 口碑与场景画像"
    restaurants ||--o{ dishes : owns
    dishes ||--o| dish_dietary_profile : "1:1 忌口过敏原与口味画像"
    dishes ||--o{ prices : priced_by
    data_mining_run ||--o{ dish_dietary_profile : produces
    data_mining_run ||--o{ restaurant_review_signals : produces
```

### 5.2 Flyway `V4` 核心表结构草案（MySQL 8.4 / SQLite 兼容口径）

```sql
-- 1) restaurants 轻量增量列（高频筛选直接走 B-Tree 索引，零额外 JOIN）
ALTER TABLE restaurants
    ADD COLUMN cuisine_group VARCHAR(32) NULL AFTER primary_cuisine,
    ADD COLUMN sub_cuisine VARCHAR(64) NULL AFTER cuisine_group,
    ADD COLUMN serves_lunch TINYINT(1) NULL,
    ADD COLUMN serves_dinner TINYINT(1) NULL,
    ADD COLUMN serves_late_night TINYINT(1) NULL,
    ADD COLUMN open_weekends TINYINT(1) NULL,
    ADD COLUMN hours_parse_status VARCHAR(16) NOT NULL DEFAULT 'MISSING',
    ADD COLUMN typical_main_price_dinein DECIMAL(12,2) NULL,
    ADD COLUMN typical_main_price_delivery DECIMAL(12,2) NULL,
    ADD COLUMN budget_tier VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN',
    ADD COLUMN halal_venue_status VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN',
    ADD COLUMN veg_friendly_status VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN',
    ADD KEY idx_rest_cuisine_group (area_id, cuisine_group, sub_cuisine),
    ADD KEY idx_rest_lunch_budget (area_id, serves_lunch, budget_tier);

-- 2) 菜品忌口、过敏原、蛋白与口味画像表（1:1 关联 dishes）
CREATE TABLE IF NOT EXISTS dish_dietary_profile (
    dish_id VARCHAR(64) NOT NULL PRIMARY KEY,
    restaurant_id VARCHAR(64) NOT NULL,
    -- 高频硬筛选扁平索引列（便于 MySQL/SQLite 直接走索引，避免全表扫 JSON）
    pork_status VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'CONFIRMED_PRESENT, LIKELY_PRESENT, CONFIRMED_ABSENT, UNKNOWN',
    beef_status VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN',
    seafood_status VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'Covers shellfish & fish for quick exclusion',
    peanut_nut_status VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN',
    dairy_status VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN',
    gluten_status VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN',
    vegetarian_status VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'CONFIRMED_PRESENT, OPTION_AVAILABLE, CONFIRMED_ABSENT, UNKNOWN',
    vegan_status VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN',
    halal_status VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN',
    spice_level VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'UNKNOWN, NONE, MILD, MEDIUM, HOT',
    is_spice_adjustable TINYINT(1) NOT NULL DEFAULT 0,
    portion_for_n VARCHAR(16) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'SINGLE, SHARED_MULTI, UNKNOWN',
    -- 完整结构化细节（覆盖全部 7 蛋白、8 过敏原、4 轻忌口、最多 3 口味）
    protein_tags_json JSON NULL,
    allergen_states_json JSON NULL,
    dietary_cert_json JSON NULL,
    avoidance_flags_json JSON NULL,
    flavor_tags_json JSON NULL,
    -- 排序与溯源
    wilson_popularity_score DECIMAL(5,4) NULL,
    evidence_summary_json JSON NULL COMMENT 'Field-level source (MENU_ICON/NAME_KEYWORD/DESC_KEYWORD/LLM_INFERRED) & confidence',
    mining_run_id VARCHAR(64) NULL,
    review_state VARCHAR(24) NOT NULL DEFAULT 'AUTO_MINED' COMMENT 'AUTO_MINED, HUMAN_VERIFIED, REJECTED',
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    KEY idx_ddp_rest (restaurant_id),
    KEY idx_ddp_spice_portion (spice_level, portion_for_n),
    KEY idx_ddp_dietary_fast (pork_status, vegetarian_status, halal_status, peanut_nut_status),
    CONSTRAINT fk_ddp_dish FOREIGN KEY (dish_id) REFERENCES dishes(dish_id),
    CONSTRAINT fk_ddp_rest FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 3) 门店评论与跨渠道口碑画像表（1:1 关联 restaurants，不含任何评论者 PII）
CREATE TABLE IF NOT EXISTS restaurant_review_signals (
    restaurant_id VARCHAR(64) NOT NULL PRIMARY KEY,
    portion_signal VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'GENEROUS, NORMAL, SMALL, UNKNOWN',
    value_for_money VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'HIGH, AVERAGE, LOW, UNKNOWN',
    service_speed VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'FAST, NORMAL, SLOW_OR_QUEUE, UNKNOWN',
    solo_lunch_friendly VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN' COMMENT 'YES, MIXED, GROUP_ORIENTED, UNKNOWN',
    store_flavor_tags_json JSON NULL,
    signature_dishes_json JSON NULL,
    review_notices_json JSON NULL,
    avg_delivery_markup_aud DECIMAL(12,2) NULL,
    avg_delivery_markup_pct DECIMAL(6,2) NULL,
    matched_price_pairs INT NOT NULL DEFAULT 0,
    review_sample_count INT NOT NULL DEFAULT 0,
    signal_reliability VARCHAR(16) NOT NULL DEFAULT 'NONE' COMMENT 'HIGH (>=10), MEDIUM (3-9), LOW (1-2), NONE (0)',
    supporting_review_ids_json JSON NULL,
    mining_run_id VARCHAR(64) NULL,
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    CONSTRAINT fk_rrs_rest FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 4) 挖掘批次审计表
CREATE TABLE IF NOT EXISTS data_mining_run (
    mining_run_id VARCHAR(64) NOT NULL PRIMARY KEY,
    pipeline_version VARCHAR(32) NOT NULL,
    model_name VARCHAR(64) NULL,
    stats_json JSON NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
```

### 5.3 与现有 V1 规范表（`menu_item_revision`）的 SSOT 同步策略

`V1` 表 `menu_item_revision` 已预留 `dietary_facts_json` 与 `allergen_facts_json`（当前全为 `NULL`）。为防止 `V1/V2` 与 `V3/V4` 割裂：
- **单一事实源约定**：在标注/挖掘阶段，以 `dish_dietary_profile` 为挖掘产出主表；当进入 Spring Boot 审核发布（`DRAFT → REVIEWED → PUBLISHED`）时，仅将 `review_state = 'HUMAN_VERIFIED'` 且有显式依据的字段**向下投影写入** `menu_item_revision.dietary_facts_json` / `allergen_facts_json`（并同步冻结进 `menu_snapshot`），满足 [data-requirements.md](../../01-requirements/data-requirements.md) 第 4.1 节的版本不可变冻结要求。
- 未经人工核验的 `AUTO_MINED` 结果**绝不**直接覆写已发布的 `menu_item_revision`。

---

## 6. 三层漏斗挖掘管线与防幻觉代码守卫

遵循“能用确定性算就不用规则、能用规则算就不用 LLM、LLM 输出必经代码级硬校验”的三层漏斗设计：

```mermaid
flowchart TD
    A["输入：restaurants(99) + dishes(8,160) + prices(9,953) + reviews(2,673) + ratings(1,141)"] --> T1
    T1["Tier 1：确定性解析（0 LLM 成本）\n营业餐段 / 主菜中位价 / 溢价率 / Wilson 热度分 / 显式 (V)(GF)(Halal) 标牌"] --> T2
    T2["Tier 2：带反例词典的正向规则引擎（0 LLM 成本）\n高置信肉类蛋白 / 过敏原阳性 / 辣度 / 多人份 / 内脏酒精\n内置 Eggplant/CoconutMilk/鱼香/MockMeat/HotDog 防误报"] --> T3
    T3["Tier 3：按餐厅分批 LLM 语义消歧与评论汇总\n1) 99 家菜系二级规范化（1 批）\n2) 8,160 道菜按店分批消歧补全（~90 批）\n3) 92 家脱敏评论信号汇总（~30 批）"] --> G
    G{"硬编码后置安全守卫 Post-Guard"}
    G -->|"拦截任何 LLM 越权输出 CONFIRMED_ABSENT → 强制降级 UNKNOWN"| DB["写入 V4 表 + CSV 审核清单 + 自动化 QA 校验"]
    G -->|"拦截评论含 PII / 无效 review_id / 非法枚举"| DB
```

### 关键防幻觉硬约束（代码级强制执行，而非仅靠 Prompt 叮嘱）

1. **`CONFIRMED_ABSENT` 白名单锁**：`post_guard.py` 检查每一条 `allergen_states_json` 和 `dietary_cert_json`：除非 `evidence_summary` 中存在 `MENU_ICON` 或 `EXPLICIT_TEXT_TAG`（例如菜名/描述正则匹配 `\b(vegan|gluten[- ]?free|dairy[- ]?free|nut[- ]?free|halal)\b` 或 `(V)/(VG)/(GF)` 且已排除否定冲突），否则任何 LLM 输出的 `CONFIRMED_ABSENT`（过敏原）或 `CONFIRMED_PRESENT`（清真/纯素/无麸质）**一律由代码强制重写为 `UNKNOWN`** 并记录拦截日志。
2. **明确食材正向排除守卫**：若菜名明确命中猪肉词典（且非 `mock/vegan`），即使菜单误标或模型漏标，也强制锁定 `pork_status = 'CONFIRMED_PRESENT'`、`halal_status = 'CONFIRMED_ABSENT'`、`vegetarian_status = 'CONFIRMED_ABSENT'`。
3. **评论脱敏守卫**：送入 Tier 3 评论聚合前，代码剥离 `author_name`、`author_profile_url` 与电话号码，并将 `review_text` 封装在严格分隔的 JSON 块中防御 Prompt Injection；聚合输出的 `supporting_review_ids_json` 必须校验全部 ID 真实属于该 `restaurant_id`。
4. **抽检验收标准**：管线完成后人工/交叉抽检 100 道跨菜系菜品与 15 家门店，要求：
   - 过敏原“误报安全（假阴性写入 `CONFIRMED_ABSENT`）” = **0%**（硬门禁）；
   - 肉类蛋白与辣度分类准确率 ≥ **95%**；
   - 8 大语义陷阱（`Eggplant`/`Coconut Milk`/`鱼香`/`Mock Meat`/`Hot Drink` 等）误判率 = **0%**。

---

## 7. 对后续开发（后端 / 前端 / AI）的直接契约

### 7.1 两种筛选语义的清晰区分（解决“严格零结果”与“日常避坑”的矛盾）

这是选餐产品最容易踩坑的地方，建议后端 API 显式区分两种过滤模式（见 [sprint-1-mvp-and-user-stories.md](../../01-requirements/sprint-1-mvp-and-user-stories.md) 第 4.3 节）：

| 用户场景 | 对应过滤模式 | SQL 过滤逻辑示例（以花生过敏 / 不吃猪肉为例） | UI 文案要求 |
| --- | --- | --- | --- |
| **硬性过敏 / 宗教严守**（如严重花生过敏、严格清真、严格无麸质） | `STRICT`（硬约束） | 花生过敏：`peanut_nut_status = 'CONFIRMED_ABSENT'`<br>严格清真：`halal_status = 'CONFIRMED_PRESENT'` | 仅展示有商家明示依据的菜品；零结果时**绝不自动放宽**，明确提示“当前目录已确认无花生的菜品较少，建议到店向商家核实” |
| **日常忌口 / 偏好避坑**（如平时不吃猪肉、不吃辣、尽量避开海鲜） | `EXCLUDE_PRESENT`（避坑排除） | 不吃猪肉：`pork_status NOT IN ('CONFIRMED_PRESENT', 'LIKELY_PRESENT')`<br>不吃辣：`spice_level IN ('NONE', 'UNKNOWN')` | 展示“已为您排除明确含猪肉的菜品（部分未标注配料的菜品请以商家实际配料为准）” |

> **为什么这个区分极重要？** 如果把日常“不吃猪肉”也强走 `STRICT`（必须商家印了“不含猪肉”才展示），95% 的正常鸡肉/牛肉/素菜都会因为菜单没写“不含猪肉”而被过滤成零结果！而把“花生严重过敏”走 `EXCLUDE_PRESENT` 又会危及生命安全！区分 `STRICT` 与 `EXCLUDE_PRESENT` 一次性兼顾安全底线与产品可用性。

### 7.2 单人午餐 AI 推荐与门店概览收益

- **AI 聊天选餐**：Java 召回候选时默认加 `portion_for_n != 'SHARED_MULTI'`（当 `party_size = 1` 时），再结合 `cuisine_group`、`budget_tier`、`serves_lunch`、`spice_level` 与 `wilson_popularity_score` 排序，极大提升单人 `$15–$25` 预算内的命中质量。
- **AI 门店概览**：直接消费 `restaurant_review_signals` 中已脱敏、可溯源的 `portion_signal`、`value_for_money`、`service_speed`、`signature_dishes_json` 与 `avg_delivery_markup_aud`，避免每次实时把 30 条原始长评论塞进 Prompt 浪费 token 与触发注入风险。

---

## 8. 待与其它 Agent 核对的关键决策清单（Cross-Agent Review Checklist）

以下 7 个决策点特意开放供与**架构 / 后端 / 前端 / AI / 安全 Agent** 交叉核对，每项已给出 Neon 推荐默认值：

| # | 核对议题 | Neon 推荐方案（默认） | 备选方案 / 权衡焦点 | 重点核对对象 |
| --- | --- | --- | --- | --- |
| **Q1** | **过滤模式双轨 (`STRICT` vs `EXCLUDE_PRESENT`)** | 过敏原与宗教认证默认 `STRICT`（不把 `UNKNOWN` 当安全），日常肉类忌口/辣度允许 `EXCLUDE_PRESENT` 并配免责文案 | 全部走 `STRICT`（极安全但日常筛选召回率会暴跌至 <10%） | 产品 / 安全 / 后端 Agent |
| **Q2** | **过敏原状态枚举：四态 vs 三态** | 数据库存四态（增加 `LIKELY_PRESENT` 区分“菜单明写”与“菜系/AI 风险预警”），对外硬约束校验将 `CONFIRMED_PRESENT + LIKELY_PRESENT` 统一视为风险项 | 库内强制三态（`CONFIRMED_PRESENT` / `CONFIRMED_ABSENT` / `UNKNOWN`），靠 `evidence_type='INFERRED'` 区分 | 后端 / 数据架构 Agent |
| **Q3** | **高频筛选列形态：扁平索引列 vs JSON Generated Columns** | 在 `dish_dietary_profile` 中为最常用的 9 个字段建扁平标量列 + B-Tree 索引，同时保留完整 `allergen_states_json`（兼顾 SQLite 与 MySQL 8.4 兼容性） | 纯 JSON 存储 + MySQL 8.4 虚拟生成列索引（DDL 更短但 SQLite 本地联调语法有差异） | 后端 / DBA Agent |
| **Q4** | **评论挖掘信号 (`restaurant_review_signals`) 的合规与上线节奏** | 本机先跑完挖掘入库（标记 `REVIEW_MINED` + `DRAFT`），线上公开展示前等待 `source.display_allowed` / `llm_processing_allowed` 合规确认 | Sprint 1 暂不建评论挖掘表，仅在本地离线分析用 | 合规 / 架构 / AI Agent |
| **Q5** | **V1 (`menu_item_revision`) 与 V4 (`dish_dietary_profile`) 的同步边界** | 挖掘阶段单写 `dish_dietary_profile`，仅审核通过 (`HUMAN_VERIFIED`) 后由 Java 发布流同步投影至 `menu_item_revision` 并冻结进 `menu_snapshot` | 直接把挖掘结果写进 `menu_item_revision`（风险：污染 V1 原始抓取版本、难与人工修订隔离） | 后端 / 数据架构 Agent |
| **Q6** | **中餐 `sub_cuisine` 粒度与“无主菜店”客单价口径** | 中餐保留 7 个高频二级风味（川/湘/粤/西北/东北/台江浙/综合）；客单价仅取单人主菜/主食中位价（排除饮品/加料/多人套餐） | 不做二级风味只留 `CHINESE`（缺点：UNSW 周边中餐占 35%+，筛选区分度不够） | 前端 / 产品 Agent |
| **Q7** | **个人轻忌口（葱蒜/香菜/内脏）的数据覆盖预期** | 仅在菜名/描述显式提及或强典型菜式时标注，其余留 `UNKNOWN`，不强求 100% 覆盖；前端同时支持关键词排除作为兜底 | 引入完整配料知识图谱补全每道菜是否有葱蒜（缺点：幻觉率高、维护重，违背“不事无巨细”原则） | AI / 前端 Agent |

---

## 9. 建议实施顺序（核对定稿后执行）

1. **Step 1（定稿 `V4` DDL）**：各 Agent 对齐第 8 节 7 项决策后，落盘 `V4__add_dietary_profile_and_review_signals.sql`。
2. **Step 2（Tier 1 + Tier 2 确定性挖掘）**：实现并运行营业餐段、主菜中位价/溢价率、Wilson 热度分、显式标牌与防误报正向词典引擎（预计运行时间 < 10 秒）。
3. **Step 3（Tier 3 受控批量 LLM 挖掘 + Post-Guard）**：完成 99 家菜系规范化、8,160 道菜语义消歧与 92 家脱敏评论信号汇总，经代码级硬守卫写入数据库。
4. **Step 4（自动化 QA + 100 条人工抽检）**：扩展 `verify_db.py` 校验 0 例越权 `CONFIRMED_ABSENT`、8 大语义陷阱 0 误判、0 评论 PII 泄露，产出最终增强库与审核 CSV。
