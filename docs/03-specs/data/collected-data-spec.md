# Large-Lunch-Model：已采集数据格式与跨团队对接规范

- **文档版本**：v1.0
- **更新日期**：2026-12-02（Australia/Sydney）
- **数据快照批次**：`2026-12-02 UTC`（首批覆盖悉尼 **Kingsford NSW 2032** 与 **Kensington NSW 2033 / UNSW 2052**）
- **目标读者**：数据标注与审核团队、后端工程师（Java / Spring Boot）、前端工程师（Next.js / TypeScript）、算法与 AI 工程师（Python / FastAPI / OCR）、运维工程师（DevOps / DBA）
- **上位规范**：[数据要求](../../01-requirements/data-requirements.md)、[技术栈与架构要求](../../../tech-stack-requirements.md)、[本地开发要求](../../05-delivery/local-development.md)、[VPS 与 Cloudflare 部署要求](../../05-delivery/deployment-requirements.md)
- **后续标注交付规范**：2026-12-10 已基于本批原始采集完成 722 张菜单原图 CV/OCR 识别、18 类菜品类型归类、脏数据清洗与 V3 分表（餐馆/菜品/价格 + 外卖/堂食双表）构建，详见 [已标注数据与 CV 识别规范](annotated-data-spec.md)。

---

## 1. 数据集总览与采集范围

### 1.1 覆盖区域与过滤口径

本批次覆盖 UNSW 周边两个核心区域，仅保留**营业中的正餐饭馆**，严格排除咖啡店（Cafe / Coffee Shop）、奶茶/茶饮/果汁店、甜品/冰淇淋店、面包房/蛋糕店、超市/便利店、酒铺、加油站、非餐饮地标与永久歇业门店（全部剔除记录保留于审计日志 `excluded_discovery.json` 与 `excluded_at_detail.json` 中供复核）。

| 区域标识 (`area_id`) | Suburb / Postcode | 独立门店 (`branch`) | 匹配 Uber Eats 门店 | 总 Offer (`offer`) | 店家评分 (`branch_rating`) | 菜品评分 (`menu_item_rating`) | 商家评论 (`merchant_review`) | 高清菜单图 (`menu_image`) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `sydney_kingsford` | Kingsford / `2032` | 57 | 28 | 3,046（GM 485 + UE 2,561） | 80 | 818 | 1,540 | 403 |
| `sydney_kensington` | Kensington / `2033`, `2052` | 42 | 20 | 1,683（GM 237 + UE 1,446） | 58 | 323 | 1,217 | 319 |
| **合计** | **2 个区域** | **99** | **48** | **4,729** | **138** | **1,141** | **2,757** | **722** |

### 1.2 四平台实测采集状态

| 平台 (`channel` / `provider`) | 采集状态 | 说明 |
| --- | --- | --- |
| `GOOGLE_MAPS` | **已完成**（99 店） | 使用已登录持久化浏览器解除 Limited View，完整抓取基础信息、坐标、营业时间、店家评分、Menu Highlights、高清菜单原图（无文字菜单时自动下载）及最多 30 条评论 |
| `UBER_EATS` | **已完成**（48 店精准匹配） | 基于 Google Maps 99 家主店匹配抓取，自动过滤跨区同名店；全部匹配置信度均为 `1.000`（1 家 `Churchills` 为 `0.791`），含精确 AUD 菜价、菜品点赞率、店家评分与评论 |
| `DOORDASH` | **已停止（Cloudflare 强拦截）** | 搜索与门店页触发 Cloudflare 验证并绑定自动化指纹；按合规要求不绕过，表中已注册 `source` 占位，暂为 0 条 |
| `HUNGRYPANDA` | **无公开 Web 端** | 澳洲区仅提供 iOS/Android App，官网无公开门店与菜单页；已注册 `source` 并提供 `--input-json` 离线导入入口，暂为 0 条 |

### 1.3 物理交付产物清单（均已 gitignored）

| 产物路径 | 类型与体量 | 用途 |
| --- | --- | --- |
| `data/exports/large_lunch_local.sqlite` | SQLite 3 数据库（**16.23 MB**，18 张表） | 本地即开即查数据库（前后端联调、算法原型、标注抽样） |
| `data/exports/large_lunch_local_mysql.sql` | MySQL 8.0 / 8.4 导入脚本（**19.58 MB**） | 含 Flyway V1+V2 DDL 与全量 `INSERT IGNORE` 语句，可直接导入 MySQL |
| `data/raw/google_maps/<branch_slug>/menu_<sha16>.{jpg,png}` | 高清菜单原图（**722 张**，**245.52 MB**） | 673 张 JPEG（均 307.7 KB）+ 49 张 PNG（均 904.1 KB），分辨率最高 1600px，0 缺失 |
| `data/processed/{google_maps,google_maps_kensington,uber_eats,uber_eats_kensington}/places/*.json` | 规范化单店 JSON（**147 份**） | 断点续爬中间产物（Pydantic `ScrapedPlace` 结构） |
| `data/processed/google_maps*/excluded_*.json` | 过滤审计 JSON | 记录每家被剔除门店的原始分类与剔除原因 |
| `services/business-api/src/main/resources/db/migration/V1__*.sql`, `V2__*.sql` | Flyway 迁移脚本（**已入 Git**） | 生产 MySQL 权威 DDL 定义 |

---

## 2. 逻辑数据模型与存储结构

### 2.1 实体关系图（ER）

```mermaid
erDiagram
    source ||--o{ source_record : observes
    restaurant ||--o{ branch : owns
    branch ||--o{ menu_item : lists
    menu_item ||--o{ menu_item_revision : versions
    menu_item ||--o{ offer : sells_as
    offer ||--o{ offer_version : prices
    branch ||--o{ menu_snapshot : publishes
    menu_snapshot ||--o{ menu_snapshot_entry : freezes
    branch ||--o{ branch_rating : rated_on
    menu_item ||--o{ menu_item_rating : rated_on
    branch ||--o{ merchant_review : reviewed_on
    branch ||--o{ menu_image : menu_photos
    source_record ||--o{ external_mapping : evidences
    source_record ||--o{ offer_version : evidences
    source_record ||--o{ menu_image : evidences
    source_record ||--o{ merchant_review : evidences
```

### 2.2 全局通用约定

1. **主键 ID**：全部采用确定性 **UUIDv5 字符串**（36 字符，不携带业务含义），同一来源同一实体重复导入幂等，不产生重复行。外部 ID（Google Maps Hex Place ID、Uber Eats store slug/UUID、外部评论 ID）均按原样字符串存于 `external_id` / `external_mapping`。
2. **金额口径**：
   - MySQL 使用 `DECIMAL(12,2)`，SQLite 使用精确两位小数字符串（如 `"20.50"`），货币固定 `AUD`，预算口径 `budget_scope = 'MENU_SUBTOTAL'`。
   - **禁止**使用二进制浮点运算后写回。`NULL` 代表“未获取/未知”，**绝不**用 `"0.00"` 表示未知。
3. **时间与时区**：
   - 所有系统时间戳（`observed_at`、`created_at`、`updated_at`）均为 **UTC**（SQLite 为 ISO 8601 `YYYY-MM-DDTHH:MM:SS.ffffffZ`，MySQL 为 `DATETIME(6)`）。
   - 门店营业时间按 `branch.timezone = 'Australia/Sydney'` 解释。
4. **状态双轨**：
   - `workflow_state`：`DRAFT / REVIEWED / PUBLISHED / WITHDRAWN` — **当前采集数据全部为 `DRAFT`**，未经人工审核不得直接视为 `PUBLISHED`。
   - `freshness_state`：`FRESH / STALE / UNKNOWN` — 独立于审核状态，查询时应结合 `observed_at` 与来源刷新策略动态判定。

---

## 3. 核心表数据字典与实测质量画像

### 3.1 `source` 与 `source_record`（来源策略与观察证据）

- `source` 已登记 4 条记录：`src_google_maps_kingsford`、`src_uber_eats_kingsford`、`src_doordash_kingsford`、`src_hungrypanda_kingsford`。
- **重要权限标记现状**：`fetch_allowed = 'ALLOWED'`、`storage_allowed = 'ALLOWED'`，但 **`display_allowed = 'UNKNOWN'`**、**`llm_processing_allowed = 'UNKNOWN'`**、`redistribution_allowed = 0`。上线公开展示或接入外部付费 LLM 前，必须由项目负责人按 [data-requirements.md](../../01-requirements/data-requirements.md) 第 3 节完成合规确认并显式更新。
- `source_record`（147 行）：每次单店抓取生成一条观察记录，保存 `source_url`、`observed_at`、`content_sha256`、`parser_version`（如 `gmaps_playwright_v1`、`ubereats_playwright_v2`）与 `metadata_json`（含 `menu_status`、`review_dish_mentions`、`menu_external_url`、`discovery_queries`）。

### 3.2 `restaurant` 与 `branch`（品牌与实体门店，N = 99）

| 字段 | 类型（MySQL / SQLite） | 实测填充率 (N=99) | 格式、枚举与注意事项 |
| --- | --- | ---: | --- |
| `branch_id` / `restaurant_id` | `VARCHAR(64)` / `TEXT` | 99 / 99 (100%) | 确定性 UUIDv5 主键 |
| `name_original` | `VARCHAR(255)` / `TEXT` | 99 / 99 (100%) | Google Maps 原文店名（含中英文混合，已解码 `&amp;`） |
| `area_id` | `VARCHAR(64)` / `TEXT` | 99 / 99 (100%) | `sydney_kingsford`（57）或 `sydney_kensington`（42） |
| `suburb` / `state` / `postcode` | `VARCHAR` / `TEXT` | 99 / 99 (100%) | `Kingsford`/`2032`、`Kensington`/`2033` 或 UNSW `2052` |
| `address_full` | `VARCHAR(512)` / `TEXT` | 99 / 99 (100%) | 完整街道地址，如 `297 Anzac Parade, Kingsford NSW 2032` |
| `latitude` / `longitude` | `DECIMAL(10,7)` / `TEXT` | 99 / 99 (100%) | 7 位小数经纬度（来源 `GOOGLE_MAPS`）；MySQL 另有 `location POINT SRID 4326` |
| `venue_type` | `VARCHAR(64)` / `TEXT` | 99 / 99 (100%) | `restaurant` / `fast_food` / `pub_bistro` |
| `cuisine_tags_json` | `JSON` / `TEXT` | 74 / 99 (74.7%) | JSON 字符串数组，如 `["Thai"]`；**25 家为空需标注补全** |
| `phone` | `VARCHAR(64)` / `TEXT` | 77 / 99 (77.8%) | 澳洲本地格式，如 `0423 013 562` / `(02) 9313 6373` |
| `website_url` | `VARCHAR(1024)` / `TEXT` | 51 / 99 (51.5%) | 商家官网或点餐外链（51 家有官网） |
| `google_maps_url` | `VARCHAR(1024)` / `TEXT` | 99 / 99 (100%) | 可直接用于堂食导航跳转的规范 Place URL |
| `opening_hours_json` | `JSON` / `TEXT` | 72 / 99 (72.7%) | 星期键值映射，如 `{"Monday": "11\u202fam–10\u202fpm"}`；**注意含窄不换行空格 `U+202F`** |
| `dine_in_status` / `delivery_status` / `pickup_status` | `VARCHAR(16)` / `TEXT` | 90 / 84 / 89 为 `SUPPORTED` | 枚举 `SUPPORTED` / `UNSUPPORTED` / `UNKNOWN` |
| `price_level` | `VARCHAR(32)` / `TEXT` | 79 / 99 (79.8%) | 原样字符如 `·$20–40`、`·$1–20`、`$$`；**注意部分值带前导中点 `·`** |
| `business_status` | `VARCHAR(32)` / `TEXT` | 99 / 99 | 均为 `OPERATIONAL`（已排除歇业店） |
| `workflow_state` | `VARCHAR(16)` / `TEXT` | 99 / 99 | 当前全为 `DRAFT` |

**真实样例（`branch`）**：
```json
{
  "branch_id": "7ec4d199-ac0e-5ba5-b421-f113ea0fe591",
  "name_original": "Ros Niyom Thai Restaurant (Kingsford)",
  "area_id": "sydney_kingsford",
  "suburb": "Kingsford",
  "postcode": "2032",
  "address_full": "297 Anzac Parade, Kingsford NSW 2032",
  "timezone": "Australia/Sydney",
  "latitude": "-33.9216864",
  "longitude": "151.2266448",
  "venue_type": "restaurant",
  "cuisine_tags_json": "[\"Thai\"]",
  "opening_hours_json": "{\"Monday\": \"11\u202fam–10\u202fpm\", \"Tuesday\": \"11\u202fam–10\u202fpm\"}",
  "dine_in_status": "SUPPORTED",
  "delivery_status": "SUPPORTED",
  "pickup_status": "SUPPORTED",
  "price_level": "·$20–40",
  "workflow_state": "DRAFT"
}
```

### 3.3 `menu_item`、`menu_item_revision`、`offer`、`offer_version`、`menu_snapshot`（菜单与报价）

按渠道分层的实测质量分布（**关键差异，各团队必读**）：

| `channel` | `fulfillment_type` | 门店数 | Offer 数 | 有价格 (`base_price IS NOT NULL`) | 价格区间 / 均值 (AUD) | 有描述 | 有分类 | 有菜图 URL | 有规格/加料 (`option_groups_json`) | 有配送费 (`delivery_fee`) |
| --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| `GOOGLE_MAPS` | `DINE_IN` | 74 | 722 | **0 (0%)** | N/A | 0 (0%) | 722 (`Highlights`) | 722 (100%) | 0 | 0 |
| `UBER_EATS` | `DELIVERY` | 48 | 4,007 | **4,007 (100%)** | `0.00` – `488.00` / 均 `19.89` | 2,953 (73.7%) | 3,537 (88.3%) | 1,784 (44.5%) | **0 (0%)** | 4,007（单店级） |

**核心注意事项**：
- **`GOOGLE_MAPS` 的 722 条 Offer 无价格**：它们来自 Google Maps 的 `Menu -> Highlights` 热门菜品卡片，仅可作为“店内推荐菜名/菜图/热门标签”展示，**严禁进入 `MENU_SUBTOTAL` 严格预算计算**。
- **`UBER_EATS` 的 `base_price = 0.00` 边界项**：少量自由搭配/基础选项菜（价格藏在必选规格弹窗中）基础价抓为 `"0.00"`；且当前所有 4,007 条 `option_groups_json` 均为 `NULL`（未逐项点开规格弹窗）。
- **`dietary_facts_json` / `allergen_facts_json`**：当前全部为 `NULL`（等价于三态中的 `UNKNOWN`），不可推断为不含某过敏原。
- **跨渠道 `menu_item` 未强行合并**：`menu_item.normalized_key = lower(category) + "::" + lower(name)`，同一家店的 Google Maps Highlights 与 Uber Eats 菜品目前保留各自独立记录，待后续实体对齐审核。

**真实样例（`UBER_EATS` Offer + 菜品评分联查结果）**：
```json
{
  "menu_item_id": "e9c29744-d897-59cc-98c8-fa9aee3cfb66",
  "name_original": "Honey Chicken",
  "category_name": "Picked for you",
  "description": "Sweet and sticky honey glazed chicken.",
  "offer_id": "aee894ed-477c-5408-9a15-2863a4b1d005",
  "channel": "UBER_EATS",
  "fulfillment_type": "DELIVERY",
  "variant_key": "REGULAR",
  "base_price": "20.50",
  "currency": "AUD",
  "tax_status": "INCLUSIVE",
  "budget_scope": "MENU_SUBTOTAL",
  "delivery_fee": "0.99",
  "availability": "AVAILABLE",
  "workflow_state": "DRAFT",
  "thumbs_up_pct": "64.00",
  "rating_count": 28,
  "popularity_badge": null
}
```

### 3.4 `branch_rating` 与 `menu_item_rating`（店家评分与菜品评分）

| 表名 | 渠道 | 行数 (`is_current=1`) | 实测字段分布 |
| --- | --- | ---: | --- |
| `branch_rating` | `GOOGLE_MAPS` | 93 | `rating_score` 均 `4.24`（`2.60`–`5.00`），**93/93 有 `rating_count`**；`delivery_fee_text` 为空 |
| `branch_rating` | `UBER_EATS` | 45 | `rating_score` 均 `4.54`（`4.00`–`5.00`），**`rating_count` 均为 `NULL`**（网页端隐藏）；**45/45 有 `delivery_fee_text`**（如 `$0.99 Delivery Fee`） |
| `menu_item_rating` | `GOOGLE_MAPS` | 132 | `popularity_badge = "Popular on Google Maps"`，无数值百分比/投票数 |
| `menu_item_rating` | `UBER_EATS` | 1,009 | **849 条有 `thumbs_up_pct`**（0–100，如 `97.00`），**813 条有 `rating_count`**（投票数，最高 1,310），**160 条有 `popularity_badge`**（如 `#1 most liked`） |

### 3.5 `merchant_review`（商家评论，N = 2,757）

| 渠道 | 总行数 | 有星级 (`rating_score`) | 有正文 (`review_text`) | 平均字数 | 有商家回复 (`owner_reply_text`) | 有提及菜品 (`mentioned_dishes_json`) | 有评论附图 (`photo_urls_json`) | 时间字段说明 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `GOOGLE_MAPS` | 2,412 | 2,382 (98.8%) | 2,328 (96.5%) | 276.6 | 383 (15.9%) | 134 (5.6%) | 1,372 (56.9%) | `published_at = NULL`，存 `published_relative`（如 `"8 months ago"`）+ 抓取基准 `observed_at` |
| `UBER_EATS` | 345 | **0 (0%)** | 345 (100%) | 33.5 | 0 | 0 | 0 | 短评摘录，`published_relative` 如 `"15/02/24"` |

### 3.6 `menu_image`（菜单原图索引，N = 722）

- 当门店缺少结构化文字菜单（或 Google Maps `Menu` / `Photos > Menu` 存在实拍纸质/墙面菜单）时，自动下载原图并经 Pillow 校验后落盘至 `data/raw/google_maps/`，**数据库不存 BLOB / base64**。
- 关键字段：`local_rel_path`（相对 `data/raw/`）、`object_key`（目标 R2 键 `raw/google_maps/<hash>/<file>`）、`content_sha256`（同店同渠道去重）、`mime_type`（`image/jpeg` 673 张 / `image/png` 49 张）、`file_size_bytes`、`width_px`（310–1600）、`height_px`（320–1600）。
- **门店菜单覆盖矩阵（决定标注/OCR 优先级）**：

| 覆盖状态 | Kingsford | Kensington | 合计 | 处理建议 |
| --- | ---: | ---: | ---: | --- |
| **已有结构化带价菜单**（Uber Eats 48 家） | 28 | 20 | **48 (48.5%)** | 复核 `0.00` 异常价、补规格加料后即可发布 |
| **无文字价格，但已有高清菜单原图** | 25 | 16 | **41 (41.4%)** | **OCR + 人工标注优先队列**（共 342 张图） |
| **无文字菜单且无菜单图** | 4 | 6 | **10 (10.1%)** | 人工查官网/到店采集，或仅作基础目录门店展示 |

### 3.7 `external_mapping`（外部平台映射，N = 147）

- 99 条 `GOOGLE_MAPS` 映射（`review_status = 'VERIFIED'`, `confidence = 1.000`）。
- 48 条 `UBER_EATS` 映射（47 条 `confidence = 1.000` `AUTO_MATCHED`，1 条 `Churchills Grill <-> Churchill's Bistro` 为 `0.791` `NEEDS_REVIEW`）。
- 含 `external_url`（可直接作为前端外卖模式跳转候选链接，需人工核验后放行）与 `evidence_json`（记录名称分、门牌号匹配、距离米数）。

---

## 4. 面向「数据标注与审核团队」的使用规范

### 4.1 审核发布底线

- 当前全部记录 `workflow_state = 'DRAFT'`。按 [data-requirements.md](../../01-requirements/data-requirements.md) 第 6 节，只有完成字段核对并写入 `review_record` 后才能推进至 `REVIEWED → PUBLISHED`。
- **禁止伪造数据**：价格不清、税费口径不明、必选加料价缺失、过敏原无明确依据的项，保留 `NULL` / `UNKNOWN` 或退回 `DRAFT`，不可填 `0.00` 或猜测“不含过敏原”。

### 4.2 标注工作优先级队列

1. **P0 — 41 家“有菜单图、无文字价格”门店结构化录入（342 张图）**：
   - 查询语句见第 5.4 节；按 `menu_image.local_rel_path` 打开 `data/raw/` 下原图（每家最多 12 张，如 `Kk烤冷面`、`Oldschool mate老班长`、`Xinjiang taste`、`长沙小炒`、`Oyama Ramen`、`Banh Mi Co Ba`、`Zhou Mum Cafe` 等）。
   - 录入结构化菜品时，写入 `channel = 'MERCHANT_DIRECT'` 或 `'GOOGLE_MAPS'`、`fulfillment_type = 'DINE_IN'`、`tax_status = 'INCLUSIVE'`，并在 `field_evidence` 中关联对应的 `source_record_id` 与 `locator = menu_image_id`。
   - 注意识别部分门店相册中混入的非菜单食物实拍图，非菜单页图片可将 `image_category` 改为 `'DISH'`，勿当作价格表录入。
2. **P0 — Uber Eats 菜品异常价与必选加料补齐**：
   - 复核 `UBER_EATS` 中 `base_price = '0.00'` 的条目（多为需在必选规格中选肉类/份量的组合菜），补全 `option_groups_json`（含 `min_select`、`max_select`、`price_delta`）或标记 `availability = 'UNKNOWN'`。
   - 优先对首批 MVP 推荐的 10–20 家核心门店补齐必选加料（如大/小份、选面条/肉类加价），保证预算计算零假阳性。
3. **P1 — 饮食禁忌与过敏原三态事实标注**：
   - 对 `menu_item_revision.dietary_facts_json` 与 `allergen_facts_json` 严格使用三态：`CONFIRMED_PRESENT`、`CONFIRMED_ABSENT`、`UNKNOWN`。
   - 仅当菜单原文显式标注（如 `[GF]`、`Vegan`、`Halal`、`Contains Peanuts`）或商家确认时才可标为 `CONFIRMED_*`，绝不凭菜名常识推断“无花生/无麸质”。
4. **P1 — 门店元数据补全与跨渠道实体复核**：
   - 复核 `external_mapping` 中 `review_status = 'NEEDS_REVIEW'` 的 1 条记录（`Churchills Grill`）。
   - 补全 25 家缺失 `cuisine_tags_json`、27 家缺失 `opening_hours_json` 的门店，并决定 10 家无菜单无图门店（含 2 个校内 Food Court 聚合点 `Mathews Food Court`、`Quad Food Court`）是否降级为非推荐目录项。
   - 针对同店在 `GOOGLE_MAPS` 与 `UBER_EATS` 均存在的菜品，按需建立 `dish_id` 或合并映射，禁止无依据覆写跨渠道价格。

---

## 5. 面向「后端工程师（Java / Spring Boot / MyBatis）」的对接规范

### 5.1 Schema 兼容与 MySQL 空间列回填

- 生产/本地 MySQL 使用仓库内 Flyway 脚本 `V1` + `V2`。
- `data/exports/large_lunch_local_mysql.sql` 由 SQLite 导出，**不包含 MySQL 专有的 `branch.location`（`POINT SRID 4326`）值**。导入 MySQL 8.0 / 8.4 后，必须执行以下回填（注意 MySQL 8 `POINT(lon, lat)` 顺序）：
  ```sql
  UPDATE branch
  SET location = ST_SRID(POINT(CAST(longitude AS DOUBLE), CAST(latitude AS DOUBLE)), 4326)
  WHERE latitude IS NOT NULL AND longitude IS NOT NULL AND location IS NULL;
  ```
- 回填后须用悉尼已知坐标（如 UNSW Main Walkway `-33.9173, 151.2313` 到 `Ros Niyom Thai -33.9217, 151.2266` 约 650m）验证 `ST_Distance_Sphere` 返回值正确。

### 5.2 业务查询与预算计算硬规则

1. **金额类型**：Entity / DTO 一律用 `BigDecimal`，HTTP JSON 输出两位小数字符串（如 `"20.50"`）。
2. **严格预算候选过滤条件**（缺一不可）：
   - `branch.workflow_state = 'PUBLISHED'` 且 `offer_version.workflow_state = 'PUBLISHED'`
   - `offer_version.availability = 'AVAILABLE'`
   - `offer_version.base_price IS NOT NULL AND offer_version.base_price > 0.00`（排除 Google Maps 无价 Highlights 和未补规格的 `0.00` 占位菜）
   - `offer_version.currency = 'AUD'` 且 `offer_version.tax_status = 'INCLUSIVE'`
   - `source.status = 'ACTIVE'` 且根据场景检查 `display_allowed = 'ALLOWED'` / `llm_processing_allowed = 'ALLOWED'`
   - 按 `observed_at` 实时校验新鲜度（`UBER_EATS` 标价默认 24h，静态/商家菜单默认 7d），不依赖定时任务才失效。
3. **费用隔离**：`offer_version.delivery_fee` / `service_fee` 不计入 `MENU_SUBTOTAL`；为 `NULL` 时序列化为 JSON `null` 并返回状态 `UNKNOWN`，严禁转成 `"0.00"`。
4. **字段规范化清洗**：
   - `branch.price_level` 含前导 `·`（如 `"·$20–40"`），VO 映射层应 strip 前导 `·` 与空白。
   - `branch.opening_hours_json` 含 Unicode `U+202F`（narrow no-break space），解析营业时段时需先归一为普通空格。

### 5.3 目录与对外链接安全边界

- 匿名目录接口仅暴露 `PUBLISHED` 数据，不得透传 `menu_image.local_rel_path`、`source.permission_evidence_ref`、`source_record.metadata_json` 内部诊断字段或 `merchant_review.author_profile_url`。
- 外卖跳转链接取 `external_mapping.external_url`（校验协议为 `https://` 且域名在白名单 `ubereats.com` / `doordash.com` / `google.com/maps` 内）。

### 5.4 常用参考 SQL

```sql
-- 1) 查询需人工/OCR 标注的 41 家“无价但有菜单图”门店
SELECT b.branch_id, b.area_id, b.name_original, COUNT(mi.menu_image_id) AS img_cnt
FROM branch b
JOIN menu_image mi ON mi.branch_id = b.branch_id
WHERE NOT EXISTS (
    SELECT 1 FROM offer o
    JOIN offer_version ov ON ov.offer_version_id = o.current_offer_version_id
    WHERE o.branch_id = b.branch_id AND ov.base_price IS NOT NULL
)
GROUP BY b.branch_id, b.area_id, b.name_original
ORDER BY img_cnt DESC;

-- 2) 查询单店某渠道当前最新菜单 + 菜品评分（前端门店详情页核心查询）
SELECT mi.menu_item_id, mi.name_original, mir.category_name, mir.description, mir.image_url,
       o.offer_id, o.channel, o.fulfillment_type, o.variant_key,
       ov.offer_version_id, ov.base_price, ov.currency, ov.delivery_fee, ov.observed_at,
       ir.thumbs_up_pct, ir.rating_count AS dish_votes, ir.popularity_badge
FROM offer o
JOIN offer_version ov ON ov.offer_version_id = o.current_offer_version_id
JOIN menu_item mi ON mi.menu_item_id = o.menu_item_id
JOIN menu_item_revision mir ON mir.menu_item_revision_id = mi.current_revision_id
LEFT JOIN menu_item_rating ir
  ON ir.menu_item_id = mi.menu_item_id AND ir.channel = o.channel AND ir.is_current = 1
WHERE o.branch_id = :branch_id AND o.channel = :channel
ORDER BY mir.category_name, mi.name_original;
```

---

## 6. 面向「前端工程师（Next.js / TypeScript）」的对接规范

### 6.1 门店详情页菜单的三级降级展示

前端必须按门店实际数据完整度兼容以下三种状态，不得假定每家店都有完整文字菜单：

| 状态 | 判定条件 | 推荐 UI 展示 |
| --- | --- | --- |
| **A. 完整结构化带价菜单**（48 家） | `has_priced_offers = true` | 分区展示菜名、描述、AUD 价格、菜品点赞率（如 `97% · 732 人推荐`）或 `#1 Most liked` 徽标；附“菜单图片”折叠画廊（若有） |
| **B. 仅菜单图片 / 无价热门菜**（41 家） | `has_priced_offers = false` 且 `menu_images.length > 0` | 置顶展示**高清菜单原图画廊（支持缩放灯箱）**；下方若存在 Google Maps Highlights，展示“热门菜品（暂无结构化标价）”卡片，**隐藏价格筛选匹配标记** |
| **C. 暂无菜单资料**（10 家） | 无 Offer 且无菜单图 | 展示门店地址、评分、评论、营业时间、官网/导航入口，清晰提示“暂未收录菜单”，禁止展示空表格或报错 |

### 6.2 跨平台字段展示与防坑指南

- **预算与费用文案**：固定显示 **“菜品小计，配送费及平台费用另计”**；金额由后端提供十进制字符串，前端仅做格式化展示，不做 JS 浮点加减。`delivery_fee === null` 显示“配送费未知 / 以平台为准”，**不可显示 `$0.00`**。
- **双平台店家评分**：
  - `GOOGLE_MAPS`：展示星级 + 评论总数，如 `4.5 ★ (1,459)`。
  - `UBER_EATS`：因 `rating_count` 为 `null`，仅展示 `4.6 ★ (Uber Eats)` + `delivery_fee_text`，**不可显示 `(0)`**。
- **菜品评分**：`thumbs_up_pct` 与 `rating_count` 同时存在时显示 `👍 97% (732)`；仅 `popularity_badge` 存在时显示标签徽章（如 `Popular` / `#1 most liked`）；均为空时不占位。
- **评论安全渲染**：`merchant_review.review_text` 与 `owner_reply_text` 含换行符、Emoji 与中英混合文本，必须作为纯文本渲染（`whitespace-pre-line`），**严禁 `dangerouslySetInnerHTML`**；评论日期在 `published_at === null` 时回退展示 `published_relative`（并可提示观察日期）。
- **图片访问**：前端只消费后端返回的受控图片 URL（本地开发走受控代理接口，线上走获准公开的 Cloudflare R2 `assets` 域名），绝不直接拼写文件系统路径或 `data/raw/`。
- **店名与菜名**：中英文并存（如 `状元烤场 Z Top Grill & Fish`），保留 `name_original` 原文，不强制截断或覆盖译名。

---

## 7. 面向「算法 / AI 工程师（Python / FastAPI / LangChain / OCR）」的对接规范

### 7.1 数据访问边界与防 Prompt 注入

1. **权限门禁**：按 [tech-stack-requirements.md](../../../tech-stack-requirements.md) 第 2、6 节，AI 服务不直连数据库或 `data/raw/`；只消费 Java 过滤后的候选 JSON，且只有 `source.llm_processing_allowed = 'ALLOWED'` 的字段可发送至外部 Model Provider。
2. **PII 剥离**：严禁将 `merchant_review.author_name`、`author_profile_url` 或门店联系电话原样拼进公开 Prompt 或日志追踪。
3. **不可信文本隔离**：`merchant_review.review_text`、`menu_item_revision.description`、`name_original` 均为外部不可信文本，可能包含 Prompt Injection 文本。传入 LLM 时必须置于结构化 JSON / 明确分隔的数据块中，并由 Java 最终校验返回的 ID、版本、预算和禁忌。

### 7.2 推荐排序、特征工程与防幻觉规则

- **菜品评分平滑（强烈建议）**：1,009 条 Uber Eats 菜品评分中，存在 `100% (1 vote)` 与 `97% (732 votes)` 并存的典型长尾分布。排序/推荐打分时应使用 **Wilson Lower Bound** 或 **贝叶斯平滑**（结合 `thumbs_up_pct` 与 `rating_count`），而非按百分比裸排。
- **跨平台评分校准**：实测 Uber Eats 门店均分（`4.54`）系统性高于 Google Maps（`4.24`），且 Uber Eats 缺失 `rating_count`。融合排序时应按渠道 Z-score 归一化或以 Google Maps 评分+评论数为基础口碑权重。
- **AI 门店概览（RAG / 摘要）素材质量**：
  - Google Maps 的 **2,412 条评论**（均值 276.6 字符，含 134 条显式 `mentioned_dishes_json`、383 条老板回复）信息密度极高，适合离线/按需抽取菜品口碑、份量、上菜速度、环境优缺点。
  - **防幻觉约束**：AI 概览与聊天回复中，涉及价格、过敏原、营业状态时**必须仅引用结构化业务表事实**，禁止从评论中“猜价”（评论里的历史价格已过期）或把评论未提及某食材推断为“无过敏原”。
- **冷启动兜底**：41 家仅有菜单图的门店当前在 `offer_version` 中无价格，预算选餐召回器应明确将其排除并计入“当前覆盖率说明”，不编造价格强行召回。

### 7.3 视觉 / 多模态 OCR 管线输入输出约定（针对 722 张菜单图）

- **优先任务池**：41 家无价门店的 **342 张**菜单图（全部在 `data/raw/google_maps/`，宽/高 310–1600px，JPEG/PNG，按 `content_sha256` 已去重）。
- **前置分类步骤**：建议先用轻量视觉分类过滤掉少数非菜单页（食物实拍/门头照），仅对真正的菜单价目表页执行结构化抽取。
- **输出回写要求**：
  - OCR / VLM 提取的所有菜品与价格必须标记 `extraction_method = 'VLM_OCR'`、`evidence_type = 'INFERRED'`、`workflow_state = 'DRAFT'`，**绝不可自动发布**，必须落入标注/审核队列经人工核对后发布。
  - 每条抽取结果必须附带 `source_record_id` 与 `menu_image_id`（及页码/坐标框若支持），满足字段级 provenance 追溯。

---

## 8. 面向「运维 / DevOps / DBA 工程师」的对接规范

### 8.1 仓库与环境安全红线

- 以下路径已在 [.gitignore](../../../.gitignore) 中强制忽略，**严禁 `git add -f` 提交**：
  - `.env.local`、`.env.*.local`（本地数据库密码与密钥）
  - `data/raw/`（含 245.52 MB 原图及 `data/raw/.browser_profile` 个人登录态）
  - `data/processed/`（147 份原始抓取 JSON 与审计日志）
  - `data/exports/`（16.23 MB SQLite、19.58 MB MySQL `.sql` 及融合规范库导出）
  - `data/annotated/`（19 MB 标注 SQLite、15 MB MySQL `.sql`、CSV 与 CV 标注检查点）
  - `services/ingestion/.venv/`（Python 虚拟环境）
- 若需向测试环境分发小规模种子数据，按 [local-development.md](../../05-delivery/local-development.md) §7.2 单独制作标记 `synthetic` 的小 fixture 放进 `data/fixtures/`。

### 8.2 数据库迁移、导入与校验标准流程

1. **MySQL 8.0 / 8.4 导入步骤**（建议由一次性 migration 容器或受控 DBA 账号执行）：
   ```bash
   # 1) 执行 Flyway 迁移（或直接导入完整导出的 .sql）
   mysql --default-character-set=utf8mb4 -u <migration_user> -p < data/exports/large_lunch_local_mysql.sql

   # 2) 回填 SRID 4326 空间坐标列
   mysql -u <migration_user> -p large_lunch_local -e "
     UPDATE branch
     SET location = ST_SRID(POINT(CAST(longitude AS DOUBLE), CAST(latitude AS DOUBLE)), 4326)
     WHERE latitude IS NOT NULL AND longitude IS NOT NULL AND location IS NULL;
   "

   # 3) 导入后行数基线核对（应与第 1.1 节一致）
   mysql -u <app_user> -p large_lunch_local -e "
     SELECT area_id, COUNT(*) AS branches FROM branch GROUP BY area_id;
     SELECT channel, COUNT(*) AS offers FROM offer GROUP BY channel;
     SELECT COUNT(*) AS images FROM menu_image;
   "
   ```
2. **字符集与权限**：确认库与连接统一 `utf8mb4` / `utf8mb4_0900_ai_ci`（含中英文店名、Emoji 评论）；应用运行时账号（`DB_APP_USER`）不授予 DDL 权限。

### 8.3 对象存储迁移映射（本地文件系统 → Cloudflare R2）

- 本地菜单原图位于 `data/raw/<menu_image.local_rel_path>`；表中已预生成与线上一致的 `menu_image.object_key`（格式 `raw/google_maps/<branch_hash>/menu_<sha256>.<ext>`）。
- 迁至线上 VPS + Cloudflare R2 时：
  1. 将 `data/raw/` 按 `object_key` 同步上传至 **私有桶** `llm-<env>-raw`（严禁直接丢入公网 CDN 桶 `llm-<env>-assets`，未获授权的原始菜单图不得公网裸露）。
  2. 同步后执行 `UPDATE menu_image SET storage_backend = 'r2' WHERE storage_backend = 'filesystem';`，并按 `content_sha256` 校验对象完整性。
  3. 仅当某来源经确认 `display_allowed = 'ALLOWED'` 时，再通过受控流水线派生合规展示图至 `llm-<env>-assets`。

### 8.4 增量刷新、断点续爬与反爬运维边界

- **CLI 常用命令**（工作目录 `services/ingestion/`）：
  - 查看当前状态：`.\.venv\Scripts\python.exe -m ingestion.cli status`
  - 新增/复扫区域：`discover-gmaps --suburb <kingsford|kensington>` → `scrape-gmaps --suburb <...> --headed --profile-dir ..\..\data\raw\.browser_profile` → `scrape-ubereats --suburb <...> --headed --profile-dir ..\..\data\raw\.browser_profile`
  - 幂等写库与导出：`sync-db --backend sqlite`（或配置 `.env.local` 后 `sync-db --backend mysql`）
- **定时调度与反爬边界**：
  - **禁止**在无人值守的 VPS cron 中盲跑高并发抓取：Google Maps 未登录会降级为 Limited View（丢菜单与评论），Uber Eats 遇到异常流量或 `/brand/` 重定向会触发 Cloudflare 验证，DoorDash 在自动化驱动下直接强拦截。
  - 所有爬虫均内置 `AntiBotBlockedError` 熔断机制与单店级 JSON + `scrape_checkpoint` 断点：触发验证即停，不重试、不绕过。
- **保留与撤回联动**：若未来某来源被标记 `source.status = 'REVOKED'` 或授权到期，运维须按 [data-requirements.md](../../01-requirements/data-requirements.md) §3.3 联动清理对应 R2 对象、刷新 `catalog_state.catalog_revision`、并在备份恢复演练时重放删除/撤回清单。
