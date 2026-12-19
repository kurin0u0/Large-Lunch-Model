# Large-Lunch-Model：已标注数据与 CV 菜单识别跨团队规范

- **文档版本**：v1.0
- **更新日期**：2026-12-10（Australia/Sydney）
- **数据标注批次**：`2026-12-10 UTC`（基于 `2026-12-02` 采集批次，覆盖悉尼 **Kingsford NSW 2032** 与 **Kensington NSW 2033 / UNSW 2052** 全部 99 家营业中正餐餐馆及 722 张菜单/菜品原图）
- **目标读者**：数据审核与运营团队、后端工程师（Java / Spring Boot / MyBatis）、前端工程师（Next.js / TypeScript）、算法与 AI 工程师（Python / FastAPI / CV）、运维与 DBA 工程师
- **上位规范**：[数据要求](../../01-requirements/data-requirements.md)、[已采集数据格式规范](collected-data-spec.md)、[技术栈与架构要求](../../../tech-stack-requirements.md)、[本地开发要求](../../05-delivery/local-development.md)
- **后续数据挖掘增强规范（V4）**：2026-12-12 已基于本版 V3 投影库完成 Phase 0 地基修复（`channel_fee_observation` 配送费迁出、条件价与占位行清洗、`base_price_cents`、照片价新鲜度 `UNKNOWN`、标签拆分）及规格级 FSANZ PEAL 12 过敏原 / 6 蛋白 / 辣度 / 份量 / 门店画像 / 内部时间衰减评论特征挖掘，详见 [数据挖掘与忌口过敏原增强规范（V4）](data-mining-enrichment-spec.md)。

---

## 1. 标注总览与双区覆盖跃升

本轮数据标注承接 [已采集数据格式规范](collected-data-spec.md) 第 4.2 节与第 7.3 节的 P0/P1 队列，完成了**两区全部 99 家餐馆的菜品结构化、722 张原图 100% CV 辨析与 OCR 抽取、18 类标准菜品类型全量归类、Uber Eats 脏数据清洗去重、25 家缺菜系门店补全**，并按“核心三表（**餐馆 / 菜品 / 价格**）+ 双渠道专表（**外卖 Uber Eats 来源 / 堂食 Google Maps 来源**）+ **图片 CV 溯源台账**”落地为 Flyway `V3` Schema 与本地可直查数据库。

### 1.1 分区覆盖与前后对比

| 区域标识 (`area_id`) | Suburb / Postcode | 餐馆总数 (`restaurants`) | 有外卖菜单门店 (`UBER_EATS`) | 有 Google Maps 图片门店 | 有堂食带价菜单门店 (`GOOGLE_MAPS`) | 外卖表行数 (`delivery_ubereats`) | 堂食表行数 (`dine_in_google_maps`) | 其中堂食带价行数 (`VALID`) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `sydney_kingsford` | Kingsford / `2032` | 57 | 28 | 51 | 46 | 2,441 | 4,184 | 3,216 |
| `sydney_kensington` | Kensington / `2033`, `2052` | 42 | 20 | 35 | 28 | 1,351 | 1,977 | 1,352 |
| **合计** | **2 个区域** | **99** | **48** | **86** | **74** | **3,792** | **6,161** | **4,568** |

**关键质量跃升**：

| 指标 | 采集原始态（2026-12-02） | CV 标注完成后（2026-12-10） | 变化说明 |
| --- | ---: | ---: | --- |
| 带有效 AUD 标价菜单的门店数 | 48 / 99（48.5%） | **82 / 99（82.8%）** | +34 家纯堂食菜单图门店获得结构化带价菜品；40 家双渠道门店同时补齐堂食原价 |
| 拥有结构化菜品的门店数 | 81 / 99（81.8%） | **89 / 99（89.9%）** | 仅剩 10 家原始采集既无 Uber Eats 也无 Google Maps 图片/Highlights 的门店 |
| 缺失菜系标签 (`cuisine_tags_json`) 门店数 | 25 / 99（25.3%） | **0 / 99（0.0%）** | 全部 25 家已基于菜品、原图与评论语义补全并赋予 `primary_cuisine` |
| Google Maps 堂食带价菜品数 | 0（仅 722 条无价 Highlights） | **4,568 条带价**（总计 6,161 条堂食菜品） | 覆盖 74 家门店真实菜单页标价，145 条反光遮挡项严格置 `NULL` 不编造 |
| 标准菜品类型 (`dish_type`) 覆盖率 | 0%（原始 340 个杂乱类目） | **100%**（99.8% 归入 17 个具体食饮类目，仅 15 条非餐品项落入 `OTHER`） | 全量统一至 18 类中英标准菜品字典 |
| 跨渠道同名带价对照样本 | 0 对 | **609 对**（对齐 792 道同名菜） | 92.8% Uber Eats 标价高于堂食（均高 +$4.56 AUD，中位 +$4.00 AUD） |

> **10 家原始无菜单资料门店说明**：`Canteen`、`Divide 8 Kensington`、`Mathews Food Court`、`New Orient`、`The Doncaster Hotel`、`杨记小厨`（Kensington，6 家）以及 `MyMighty fry rice noodles`、`Regent Hotel`、`So Good Kitchen`、`食在不一样 味道广场`（Kingsford，4 家）在原始采集中无 Uber Eats 匹配、无菜单图且无 Highlights，均已在 `restaurants` 表中完整保留并补齐菜系标签，菜品数为 0，待后续人工核查官网 PDF（如 `Regent Hotel`）或到店补采。

### 1.2 物理交付与代码产物清单

| 路径 | 类型 | 是否提交 Git | 用途 |
| --- | --- | :---: | --- |
| `services/business-api/src/main/resources/db/migration/V3__add_annotated_catalog_and_cv_tables.sql` | Flyway V3 DDL | **是** | 生产/本地 MySQL 8.0/8.4 权威标注分表 Schema |
| `services/annotation/*.{py,m}` | CV 预处理、分类、建库与校验管线 | **是** | 可复现标注流水线（含 Apple Vision OCR、自适应分片、规则+LLM 分类、建库导出与 32 项 QA 校验） |
| `data/annotated/large_lunch_annotated.sqlite` | SQLite 3 主标注库（~19 MB，7 表 + 3 视图） | 否（gitignored） | 本地即开即查标注数据库 |
| `data/annotated/large_lunch_annotated_mysql.sql` | MySQL 8.0 / 8.4 导入脚本（~15 MB） | 否（gitignored） | 含 `utf8mb4` DDL + 全量 `INSERT IGNORE` 语句 |
| `data/annotated/csv/*.csv` | 7 份 UTF-8-BOM CSV | 否（gitignored） | 人工审核与 Excel/Sheets 直接打开（零中文乱码） |
| `data/exports/large_lunch_annotated_canonical.sqlite` | V1+V2+V3 融合规范库（~35 MB，25 表） | 否（gitignored） | 保留全部 V1+V2 原始表并回填 `branch.cuisine_tags_json`、`menu_image.image_category`，同时内置全部 V3 标注表（不覆盖原始 `large_lunch_local.sqlite`） |
| `data/annotated/cv_jobs_out/*.json` | 278 份多模态 CV 原始输出检查点 | 否（gitignored） | 覆盖全部 722 张原图的逐图审计证据 |
| `data/annotated/build_audit_report.json` | 自动化构建审计报告 | 否（gitignored） | 清洗/去重/分布定量基线 |

---

## 2. 逻辑数据模型与分表架构

标注库明确拆分为三组职责清晰的物理表：**核心规范三表**（`restaurants`、`dishes`、`prices`）、**双渠道专表**（`delivery_ubereats` 外卖表、`dine_in_google_maps` 堂食表）与**字典/CV 溯源表**（`dish_type_taxonomy`、`menu_image_cv_annotations`）。

### 2.1 实体关系图（ER）

```mermaid
erDiagram
    dish_type_taxonomy ||--o{ dishes : classifies
    restaurants ||--o{ dishes : owns
    restaurants ||--o{ menu_image_cv_annotations : has_photos
    menu_image_cv_annotations ||--o{ dishes : cv_evidence
    menu_image_cv_annotations ||--o{ prices : price_evidence
    dishes ||--o{ prices : priced_by
    restaurants ||--o{ prices : quotes
    restaurants ||--o{ delivery_ubereats : uber_channel
    dishes ||--o{ delivery_ubereats : dish_ref
    prices ||--o{ delivery_ubereats : price_ref
    restaurants ||--o{ dine_in_google_maps : gmaps_channel
    dishes ||--o{ dine_in_google_maps : dish_ref
    prices ||--o{ dine_in_google_maps : price_ref
    menu_image_cv_annotations ||--o{ dine_in_google_maps : img_ref
```

### 2.2 全局通用约定

1. **确定性主键**：`restaurants.restaurant_id` 1:1 复用原规范库 `branch.branch_id`（UUIDv5），`menu_image_cv_annotations.menu_image_id` 1:1 复用原 `menu_image.menu_image_id`；`dishes.dish_id`、`prices.price_id` 及两张渠道表主键均使用固定命名空间的确定性 UUIDv5，重复建库完全幂等。
2. **金额与空值口径**：沿用 [data-requirements.md](../../01-requirements/data-requirements.md) 第 2 节 — MySQL 使用 `DECIMAL(12,2)`，SQLite 使用两位小数字符串（如 `"18.50"`），货币固定 `AUD`，预算口径 `budget_scope = 'MENU_SUBTOTAL'`。**严禁**用 `"0.00"` 表示未知价；反光遮挡、无标价页与纯实拍图菜品 `base_price` 严格为 `NULL` 并配合 `price_status` 明确区分原因。
3. **审核状态与证据类型**：
   - 全部记录当前保持 `workflow_state = 'DRAFT'`，**严禁**跳过人工审核直接当作 `PUBLISHED` 公开展示或纳入严格预算推荐。
   - 经 CV/OCR 从图片抽取的菜品与价格严格标记 `extraction_method = 'CV_VLM_OCR'` 或 `'CV_DISH_VISION'`、`evidence_type = 'INFERRED'`，并保留 `source_menu_image_id` 与 `confidence` 供人工核对原图。
4. **外键一致性**：`delivery_ubereats`（3,792 行）+ `dine_in_google_maps`（6,161 行）= `prices`（9,953 行），每条渠道记录同时持有有效的 `restaurant_id`、`dish_id`、`price_id` 外键，支持从渠道专表无损下钻至规范三表与原图证据。

---

## 3. 18 类标准菜品类型字典（`dish_type_taxonomy`）

针对悉尼 UNSW 周边中餐（川/湘/粤/东北/新疆/台式）、泰餐、印尼/马来餐、日料/拉面/寿司、韩餐、越南河粉/法棍、印度咖喱、意餐披萨意面、中东烤肉卷、汉堡快餐及澳式 Pub 混合业态，统一设计 18 个互斥标准类型：

| `dish_type` | `dish_type_zh` | `dish_type_en` | 去重菜品数 (`dishes`) | 外卖 (`delivery_ubereats`) | 堂食 (`dine_in_google_maps`) | 其中堂食带价 |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| `STIR_FRY_MAIN` | 热菜/炒菜/主菜 | Stir-Fry & Main Dishes | 1,607 | 722 | 1,308 | 1,012 |
| `NOODLES` | 面食/粉类 | Noodles & Rice Noodles | 885 | 353 | 735 | 558 |
| `APPETIZER_SNACK` | 小吃/炸物/前菜 | Appetizers, Snacks & Fried Food | 812 | 357 | 665 | 448 |
| `BEVERAGE` | 饮品 | Beverages & Drinks | 798 | 546 | 305 | 210 |
| `ADDON_SIDE` | 加料/配菜/主食单点 | Add-ons, Sides & Extras | 646 | 168 | 550 | 447 |
| `RICE_BOWL` | 米饭/盖饭/炒饭 | Rice Dishes & Donburi | 606 | 256 | 535 | 404 |
| `BURGER_SANDWICH_WRAP` | 汉堡/三明治/卷饼 | Burgers, Sandwiches & Wraps | 528 | 273 | 406 | 291 |
| `SET_COMBO` | 套餐/拼盘 | Set Menus & Combos | 365 | 159 | 272 | 226 |
| `PIZZA_PASTA` | 披萨/意面 | Pizza & Pasta | 283 | 151 | 226 | 184 |
| `BBQ_GRILL_SKEWER` | 烧烤/烤肉/烤串 | BBQ, Grill & Skewers | 260 | 149 | 173 | 91 |
| `SOUP_STEW` | 汤类/炖品/粥 | Soups, Stews & Congee | 244 | 123 | 178 | 134 |
| `SUSHI_SASHIMI` | 寿司/刺身 | Sushi & Sashimi | 216 | 173 | 77 | 42 |
| `DESSERT` | 甜品 | Desserts | 198 | 80 | 151 | 97 |
| `HOTPOT_MALATANG_ODEN` | 火锅/麻辣烫/关东煮 | Hotpot, Malatang & Oden | 192 | 51 | 174 | 146 |
| `SALAD_LIGHT` | 沙拉/轻食 | Salads & Light Meals | 173 | 101 | 106 | 65 |
| `DIM_SUM_DUMPLING` | 饺子/点心/包点 | Dumplings & Dim Sum | 169 | 51 | 130 | 95 |
| `CURRY` | 咖喱 | Curry | 163 | 75 | 159 | 115 |
| `OTHER` | 其他 | Other | 15 | 4 | 11 | 3 |
| **合计** | — | — | **8,160** | **3,792** | **6,161** | **4,568** |

> 仅有的 15 条 `OTHER` 均经抽检确认为非标准餐品或平台元数据噪声（如麦当劳慈善捐款 `Ronald McDonald House Donation`、Google Maps 评论热词 `Great Food and Service` / `Vegan Options`）。

---

## 4. CV 视觉标注流程、清洗规则与质量画像

### 4.1 两阶段 CV + 多模态 OCR 管线（722 张原图）

1. **阶段一：本地 Apple Vision OCR 预扫**（`services/annotation/apple_vision_ocr.m`）
   - 在本机使用 `VNRecognizeTextRequest`（`zh-Hans`、`zh-Hant`、`en-US`）全量预扫全部 722 张原图（722/722 成功），统计每张图的文本行数与价格正则命中数。
2. **阶段二：自适应密度分片与多模态视觉识别**（`services/annotation/prepare_cv_jobs.py`）
   - 为避免单次调用处理多页超长菜单导致截断，将 722 张图自适应划分为 **278 组**任务：
     - `dense_menu`（66 组，单图 1 页）：行密度 ≥ 110 或价格 token ≥ 35 的密集价目表逐页精抽；
     - `medium_menu`（92 组，170 图）：每组 ≤ 3 图且总 OCR 行数 ≤ 200；
     - `photo_batch`（120 组，486 图）：低文本实拍菜品/饮品/门头照，每组 ≤ 6 图逐张视觉辨析。
   - 多模态视觉模型直接读取原图，结合预扫文本交叉核验，输出严格符合 JSON Schema 的图片分类、可见菜品类型集合、视觉摘要、双语菜名、多规格拆分（如 `Small`/`Large`、`二人`/`四人套餐`）、AUD 标价、显式印刷饮食标签（仅限菜单明示图标/文字）与置信度。

### 4.2 722 张原图实测 CV 分类画像（`menu_image_cv_annotations`）

| `image_category` | 图片数 | 占比 | 原始抽取菜品条目 | 处理策略 |
| --- | ---: | ---: | ---: | --- |
| `DISH_PHOTO` | 420 | 58.2% | 609 | CV 视觉辨析菜品名称与 `dish_type`，写入 `dine_in_google_maps`（`record_origin='DISH_PHOTO_CV'`, `price_status='UNPRICED'`） |
| `MENU_PRICE_LIST` | 237 | 32.8% | 6,851 | 全量结构化抽取菜品与 AUD 价格（`record_origin='MENU_IMAGE_OCR'`），反光/裁切项标记 `OBSCURED_IN_IMAGE` |
| `DRINK_PHOTO` | 29 | 4.0% | 31 | CV 视觉辨析饮品，归入 `BEVERAGE`（`UNPRICED`） |
| `MENU_NO_PRICE` | 20 | 2.8% | 169 | 抽取菜名与菜品类型，无标价置 `base_price=NULL`、`UNPRICED` |
| `STOREFRONT` | 11 | 1.5% | 0 | 门头/环境照，过滤不产出菜品；同步将规范库 `menu_image.image_category` 修正为 `STOREFRONT` |
| `OTHER` | 5 | 0.7% | 0 | 模糊图/二维码/小票，过滤不产出菜品 |
| **合计** | **722** | **100.0%** | **7,660** | 0 缺失、0 外键断裂 |

### 4.3 数据清洗、去重与跨渠道对齐规则

1. **Uber Eats 脏数据修复（4,007 原始行 → 3,792 洁净外卖行）**：
   - 修复 **103 条**原始抓取中因热门轮播 DOM 结构导致的 `"No. 1/2/3 most liked"` 伪菜名行：其中 **101 条**通过 `description` 精准匹配（86 条）或 Uber CDN 图片哈希匹配（15 条）回填 `popularity_badge` 到真实菜品，**2 条**无菜名无匹配孤立项予以剔除。
   - 合并 **109 条**同店同菜同价在 `Picked for you` / `Featured items` 与真实分类下重复出现的条目，保留更具体分类、最长描述、图片 URL 与最高投票数。
   - 全量 `html.unescape()` 解码 `&amp;` 等 HTML 实体（残余 0 条）；将 18 条 `base_price = "0.00"` 必选规格项标记为 `price_status = 'ZERO_REQUIRES_OPTIONS'`。
2. **Google Maps 堂食多源去重（7,020 OCR + 722 Highlights + 640 Dish Photo → 6,161 洁净堂食行）**：
   - 同一门店多张翻拍菜单页产生的 1,812 条同菜同规格重复记录自动归并，按 `(是否带有效价格, 置信度, 描述长度)` 优选主记录并合并双语译名。
   - 722 条 Google Maps `Highlights` 中 **141 条**命中同店 OCR 菜品，自动将 `image_url` 与 `popularity_badge` 合并至带价 OCR 记录；其余 **578 条**独立保留为 `GMAPS_HIGHLIGHT`（`UNPRICED`）。
   - 实拍图 CV 识别的菜品仅在同店 OCR 与 Highlights 均未覆盖时新增 **543 条** `DISH_PHOTO_CV`（`UNPRICED`），避免冗余膨胀。
3. **堂食来源与价格状态细分（`dine_in_google_maps` N = 6,161）**：

| `record_origin` | `price_status` | 行数 | 含义 |
| --- | --- | ---: | --- |
| `MENU_IMAGE_OCR` | `VALID` | **4,568** | 菜单原图清晰可辨的 AUD 堂食标价 |
| `MENU_IMAGE_OCR` | `UNPRICED` | 325 | 无价菜单页或未印单价的套餐子菜 |
| `MENU_IMAGE_OCR` | `OBSCURED_IN_IMAGE` | 145 | 原图存在标价但被反光/裁切/模糊遮挡（`base_price = NULL`） |
| `MENU_IMAGE_OCR` | `ZERO_REQUIRES_OPTIONS` | 2 | 菜单明示 `$0.00` 基础占位项 |
| `GMAPS_HIGHLIGHT` | `UNPRICED` | 578 | Google Maps 热门菜卡片（未在菜单图命中价格） |
| `DISH_PHOTO_CV` | `UNPRICED` | 543 | 实拍菜品/饮品图 CV 视觉识别菜品（无价） |

4. **全量菜品类型归类**：
   - 先用高精度规则分类器（`services/annotation/rule_classifier.py`）覆盖 84.9% 高置信度条目，再将 613 条低置信度/通用类目（如 `Picked for you`、`Highlights`）交由多模态/文本 LLM 批量精确归类并补全中英译名，实现 100% 标注覆盖。

---

## 5. 核心表数据字典

### 5.1 `restaurants`（餐馆表，N = 99）

| 字段 | 类型（MySQL / SQLite） | 关键说明与约束 |
| --- | --- | --- |
| `restaurant_id` | `VARCHAR(64)` / `TEXT` (PK) | 与 V1 `branch.branch_id` 完全一致的 UUIDv5 |
| `canonical_restaurant_id` | `VARCHAR(64)` / `TEXT` | 对应 V1 `restaurant.restaurant_id` |
| `name_original` / `name_zh` / `name_en` | `VARCHAR(255)` / `TEXT` | 原文店名与自动拆分中英文店名 |
| `area_id` / `suburb` / `postcode` | `VARCHAR` / `TEXT` | `sydney_kingsford`（`2032`）或 `sydney_kensington`（`2033` / `2052`） |
| `address_full` / `latitude` / `longitude` | `VARCHAR` / `DECIMAL(10,7)` | 完整地址与 7 位小数坐标 |
| `venue_type` / `primary_cuisine` / `cuisine_tags_json` | `VARCHAR` / `JSON` | `primary_cuisine` 与 `cuisine_tags_json` 100% 非空 |
| `opening_hours_json` / `price_level` | `JSON` / `VARCHAR(32)` | 已清洗 `U+202F` 窄空格与前导中点 `·` |
| `gmaps_rating` / `gmaps_rating_count` | `DECIMAL(3,2)` / `INT` | Google Maps 堂食评分与评分数 |
| `ubereats_rating` / `ubereats_delivery_fee_text` | `DECIMAL(3,2)` / `VARCHAR(64)` | Uber Eats 外卖评分与配送费文案 |
| `has_ubereats_menu` / `has_gmaps_menu_images` / `has_gmaps_priced_menu` / `has_gmaps_highlights` | `TINYINT(1)` / `INTEGER` | 0/1 菜单覆盖状态标记，便于前端分级渲染 |
| `ubereats_dish_count` / `gmaps_dish_count` / `gmaps_priced_dish_count` / `menu_image_count` / `menu_price_image_count` | `INT` / `INTEGER` | 冗余统计计数，与子表实时一致 |
| `workflow_state` | `VARCHAR(16)` / `TEXT` | 当前全为 `DRAFT` |

### 5.2 `dishes`（菜品表，N = 8,160）

| 字段 | 类型（MySQL / SQLite） | 关键说明与约束 |
| --- | --- | --- |
| `dish_id` | `VARCHAR(64)` / `TEXT` (PK) | 确定性 UUIDv5（按 `restaurant_id + normalized_name_key` 唯一） |
| `restaurant_id` | `VARCHAR(64)` / `TEXT` (FK) | 关联 `restaurants.restaurant_id` |
| `name_original` / `name_zh` / `name_en` | `VARCHAR(512)` / `TEXT` | 菜品原文名及中英译名 |
| `dish_type` / `dish_type_zh` | `VARCHAR(64)` / `TEXT` (FK) | 关联 `dish_type_taxonomy`，100% 非空 |
| `original_category` | `VARCHAR(255)` / `TEXT` | 菜单原始分区名 / Uber Eats 类目 / `Highlights` / `Dish Photo (CV)` |
| `description` / `dietary_tags_json` | `TEXT` / `JSON` | 菜单原始描述与显式饮食标签（未明示时为 `NULL`） |
| `source_channels` | `VARCHAR(32)` / `TEXT` | `UBER_EATS` / `GOOGLE_MAPS` / `BOTH`（792 道跨渠道统一） |
| `cv_annotated` | `TINYINT(1)` / `INTEGER` | `1` 表示经 CV 菜单/菜图识别，`0` 表示纯 DOM 文本采集 |
| `extraction_method` | `VARCHAR(64)` / `TEXT` | `PLAYWRIGHT_DOM` / `CV_VLM_OCR` / `CV_DISH_VISION` / `MERGED` |
| `canonical_menu_item_id` / `source_menu_image_id` | `VARCHAR(64)` / `TEXT` | 回溯 V1 `menu_item_id` 与 V2/V3 `menu_image_id` |

### 5.3 `prices`（价格表，N = 9,953）

| 字段 | 类型（MySQL / SQLite） | 关键说明与约束 |
| --- | --- | --- |
| `price_id` | `VARCHAR(64)` / `TEXT` (PK) | 确定性 UUIDv5 |
| `restaurant_id` / `dish_id` | `VARCHAR(64)` / `TEXT` (FK) | 分别关联 `restaurants` 与 `dishes` |
| `source_channel` / `fulfillment_type` | `VARCHAR` / `TEXT` | `UBER_EATS` + `DELIVERY`（3,792 行）或 `GOOGLE_MAPS` + `DINE_IN`（6,161 行） |
| `variant_key` / `variant_label` | `VARCHAR` / `TEXT` | 规格键与标签（如 `REGULAR`、`LARGE`、`SMALL`、`FOR_TWO`） |
| `base_price` / `price_raw_text` | `DECIMAL(12,2)` / `VARCHAR` | 精确两位小数 AUD 或 `NULL`；MySQL 带 `CHECK (base_price IS NULL OR base_price >= 0.00)` |
| `currency` / `tax_status` / `budget_scope` | `CHAR(3)` / `VARCHAR` | `AUD`、`INCLUSIVE`/`UNKNOWN`、`MENU_SUBTOTAL` |
| `delivery_fee` | `DECIMAL(12,2)` / `TEXT` | 订单级配送费（仅外卖表有单店级值，不计入菜品小计） |
| `price_status` | `VARCHAR(32)` / `TEXT` | `VALID` / `ZERO_REQUIRES_OPTIONS` / `UNPRICED` / `OBSCURED_IN_IMAGE` |
| `extraction_method` / `evidence_type` / `confidence` | `VARCHAR` / `DECIMAL(4,3)` | 明确区分 `OBSERVED` 与 CV `INFERRED` 及置信度 |
| `source_menu_image_id` | `VARCHAR(64)` / `TEXT` (FK) | CV 抽价记录的菜单原图 ID |

### 5.4 `delivery_ubereats`（外卖表，N = 3,792）与 `dine_in_google_maps`（堂食表，N = 6,161）

两张渠道专表均冗余携带常用展示字段（`area_id`、`suburb`、`restaurant_name`、`dish_name_*`、`dish_type`、`dish_type_zh`、`variant_*`、`base_price`、`price_status`），同时强制关联 `restaurant_id`、`dish_id`、`price_id` 外键：
- **`delivery_ubereats` 独有字段**：`delivery_fee`、`thumbs_up_pct`、`rating_count`、`popularity_badge`、`external_item_id`、`ubereats_store_url`。
- **`dine_in_google_maps` 独有字段**：`price_raw_text`、`record_origin`（`MENU_IMAGE_OCR` / `GMAPS_HIGHLIGHT` / `DISH_PHOTO_CV`）、`source_menu_image_id`、`source_image_rel_path`、`popularity_badge`、`extraction_method`、`evidence_type`、`confidence`。

### 5.5 `menu_image_cv_annotations`（菜单图片 CV 台账，N = 722）

核心字段：`menu_image_id` (PK)、`restaurant_id` (FK)、`local_rel_path`、`object_key`、`width_px`、`height_px`、`image_category`、`is_menu_page`、`has_prices`、`detected_dish_types_json`、`visual_summary`、`extracted_dish_count`、`ocr_quality`、`prescan_line_count`、`prescan_price_tokens`、`cv_model`、`notes`、`annotated_at`。

---

## 6. 跨团队对接规范与常用 SQL

### 6.1 数据审核团队（`DRAFT → REVIEWED → PUBLISHED`）

1. **优先抽检清单**：
   - 使用 `data/annotated/csv/dine_in_google_maps.csv` 过滤 `record_origin = 'MENU_IMAGE_OCR'`，按 `confidence < 0.92` 或 `price_status = 'OBSCURED_IN_IMAGE'`（145 条）优先核对 `source_image_rel_path` 对应原图。
   - 核对 `delivery_ubereats.csv` 中 18 条 `price_status = 'ZERO_REQUIRES_OPTIONS'`，补全必选加料或下架占位项。
2. **禁止直接改状态上线**：严禁直接 `UPDATE ... SET workflow_state = 'PUBLISHED'` 跳过审阅；审核通过须按 [data-requirements.md](../../01-requirements/data-requirements.md) 第 6、8 节记录 `review_record` 与 `publication_record`。

### 6.2 后端工程师（Java / Spring Boot / MyBatis）

1. **Flyway 迁移**：仓库内已提供 `V1`、`V2`、`V3` 三份顺序迁移脚本；本地联调可直接导入 `data/annotated/large_lunch_annotated_mysql.sql`。
2. **预算筛选硬条件**（缺一不可）：
   - 按用户所选 mode 路由至对应渠道表：外卖模式查 `delivery_ubereats`，堂食模式查 `dine_in_google_maps`（或通过 `prices` 按 `source_channel + fulfillment_type` 统一过滤）。
   - 严格预算候选必须满足：`workflow_state = 'PUBLISHED'`、`price_status = 'VALID'`、`base_price IS NOT NULL AND base_price > 0.00`、`currency = 'AUD'`。
   - `OBSCURED_IN_IMAGE`、`UNPRICED`、`ZERO_REQUIRES_OPTIONS`、`DISH_PHOTO_CV` 与 `GMAPS_HIGHLIGHT` **绝不可进入严格预算计算**，仅可作为门店详情展示素材。
3. **敏感字段隔离**：公开 API 严禁透传 `menu_image_cv_annotations.local_rel_path` 或 `dine_in_google_maps.source_image_rel_path`（仅由内部审核工具使用）。

### 6.3 前端工程师（Next.js / TypeScript）

1. **模式切换与菜品类型筛选**：首页支持 `外卖（Uber Eats）` / `堂食（Google Maps）` 切换，并使用 `dish_type_taxonomy` 的 18 类 `dish_type_zh` 作为统一菜品类型筛选项。
2. **堂食菜品三级标签提示**：
   - `MENU_IMAGE_OCR` + `VALID`：展示 AUD 堂食标价并附注“来自菜单实拍，以店内最新价目为准”；
   - `MENU_IMAGE_OCR` + `OBSCURED_IN_IMAGE`：显示“菜单已收录（原图反光价格待核对）”，**不显示 `$0.00`**；
   - `DISH_PHOTO_CV` / `GMAPS_HIGHLIGHT`：作为“店内实拍/热门推荐（暂无标价）”展示。

### 6.4 算法与 AI 工程师（Python / FastAPI）

1. **防幻觉与口径隔离**：AI 推荐仅消费 Java 过滤后的候选 JSON，不可跨渠道混拼同一餐单（单人、单店、单渠道），亦不可将堂食价误报为 Uber Eats 外卖价（实测外卖均值高出 +$4.56 AUD）。
2. **结构化特征**：可直接利用 `dishes.dish_type`（18 类）、`restaurants.primary_cuisine`（100% 完整）、`delivery_ubereats.thumbs_up_pct` + `rating_count`（结合 Wilson Lower Bound 平滑）及 `menu_image_cv_annotations.detected_dish_types_json` 构建召回与重排特征。

### 6.5 常用参考 SQL

```sql
-- 1) 查询两区覆盖汇总（内置视图）
SELECT * FROM v_area_summary;

-- 2) 查询 18 类菜品分布（内置视图）
SELECT * FROM v_dish_type_distribution;

-- 3) 预算 <= 20 AUD 的 Kingsford 堂食面食候选（按价格升序）
SELECT restaurant_name, dish_name_original, dish_name_zh, variant_label, base_price, source_menu_image_id
FROM dine_in_google_maps
WHERE area_id = 'sydney_kingsford'
  AND dish_type = 'NOODLES'
  AND price_status = 'VALID'
  AND CAST(base_price AS REAL) <= 20.00
ORDER BY CAST(base_price AS REAL) ASC
LIMIT 20;

-- 4) 同一餐馆堂食 vs Uber Eats 外卖价差对照（内置视图）
SELECT area_id, restaurant_name, dish_name, dish_type_zh,
       dine_in_min_aud, ubereats_min_aud, delivery_markup_aud
FROM v_price_comparison_dinein_vs_delivery
ORDER BY delivery_markup_aud DESC
LIMIT 20;
```

---

## 7. 可复现管线与自动化验收标准

在仓库根目录执行以下命令即可从本地采集库与 CV 检查点幂等重建全部 SQLite / MySQL / CSV / 融合规范库并跑完 32 项自动化 QA 校验：

```bash
# 1. 重建全部标注数据库、MySQL 8.0+ 导出脚本、7 份 CSV 及 V1+V2+V3 融合规范库
python3 services/annotation/build_annotated_db.py

# 2. 运行 32 项完整性校验（外键、两区门店数、722 图覆盖、价格正则、脏数据清零、CSV/MySQL 对账）
python3 services/annotation/verify_db.py

# 3. 本地导入 MySQL 8.0 / 8.4
mysql --default-character-set=utf8mb4 -u <migration_user> -p < data/annotated/large_lunch_annotated_mysql.sql
```

**已验证验收基线（`verify_db.py` 实测 `TOTAL FAILURES: 0`）**：
- `PRAGMA foreign_key_check`：0 错误；
- 餐馆覆盖：99/99（Kingsford 57 + Kensington 42），缺菜系门店 0；
- 菜单图 CV 覆盖：722/722，漏标 0；
- 数据清洗：`"No. X most liked"` 伪菜名 0、`&amp;` 残余 0、`U+202F` 残余 0、`price_level` 前导中点 0；
- 价格合约：全部非空 `base_price` 严格匹配 `^\d+\.\d{2}$` 且无负值，无 `$0.00` 误标 `VALID`；
- 跨表与多格式一致：`delivery_ubereats` (3,792) + `dine_in_google_maps` (6,161) == `prices` (9,953)，7 份 CSV 行数与 SQLite 逐表 100% 相等。
