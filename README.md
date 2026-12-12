# Large-Lunch-Model

百模百味，寻找你最喜欢的赛博饭友。

面向悉尼 CBD 及周边的门店和菜品目录，以可追溯的菜单事实支持预算内选餐，逐步扩展不同 Model、Persona 与 Skill。

## 2026-12-12

完成了 Kingsford 与 Kensington 两区 99 家餐馆、9,095 个菜品规格的**数据挖掘、忌口/过敏原增强与 Phase 0 数据地基修复（Flyway V4）**，并产出了正式 [数据挖掘与忌口过敏原增强规范（V4）](docs/data-mining-enrichment-spec.md)：

- **跨 Agent 设计演进**：本轮挖掘**先由 Neon 提出初版设计草案**（[Neon 草案](docs/data-mining-enrichment-design-neon.md)，确立不对等安全原则、卫星表解耦、三层漏斗、`STRICT` / `EXCLUDE_PRESENT` 双轨过滤与 8 类语义陷阱防呆），**随后经 Opus 评审与补充修订**（[Opus 评审版](docs/data-mining-enrichment-design-opus.md)，补充 Phase 0 价格/配送费/新鲜度/占位行清洗、规格级 `(dish_id, variant_key)` 粒度、窄表证据 + 可重建宽表投影、澳洲 FSANZ PEAL 12 项过敏原拆分、美食广场归入 `venue_type`、仅中餐启用二级菜系、`CATERING` 团餐类、以及 `llm_processing_allowed` 合规门禁与 18 个月半衰期时间衰减内部评论特征）；**本轮实施全面采纳了 Opus 补充修订后的方案**，并已将两份设计分支完整合入 `main`。
- **数据库 Schema（Flyway V4）**：在 `services/business-api/src/main/resources/db/migration/V4__add_enrichment_evidence_and_facets.sql` 新增 `channel_fee_observation`（订单级配送费迁出）、`mining_run`、`item_attribute_evidence`（43,962 条字段级证据）、`dish_filter_facets`（9,095 行规格级筛选投影，含 12 项 PEAL 过敏原、6 蛋白、4 认证、内脏/酒精、辣度、份量与 Wilson 热度分）、`restaurant_profile`（99 家门店 13 菜系/中餐 7 细分/餐段/分渠道单人主菜预算档）与 `restaurant_review_features`（99 家内部时间衰减口碑特征，零 PII）；同时为 `prices` 增补 `price_condition`、`evidence_age`、`freshness_state`、`is_placeholder`、`base_price_cents`，为 `dishes` 增补 `menu_label_raw_json`。
- **纯本地合规挖掘管线与验收（`services/enrichment/`）**：严格遵守 `source.llm_processing_allowed = UNKNOWN` 门禁，**0 次外部 LLM 调用**即完成全量确定性 + 规则引擎挖掘与硬代码安全守卫（拦截 2 条 LOW OCR 标签、识别 50 条菜单/配料冲突、强制 5,278 条肉类排素与 1,087 条猪肉排清真）；**64 / 64 项 pytest 单元测试与全库不变量通过**（8 类语义陷阱实库 0 误判），**300 菜分层金标集实测蛋白 Precision 95.36%（门槛 ≥ 95%）、过敏原阳性 Recall 96.92%（门槛 ≥ 85%）**，**10 家门店中位价/预算档 10/10 一致**，`verify_db.py` **48 / 48 项全通过**。

### 数据挖掘管线运行与验收（本地）

```bash
# 1. 执行 Phase 0 清洗 + Tier 1/2 挖掘 + Guard 守卫 + Reducer 入库与 MySQL/CSV/规范库导出
python3 services/enrichment/run_pipeline.py

# 2. 运行 64 项语义陷阱、Guard 不变量与全库完整性单元测试
PYTHONPATH=. pytest -v services/enrichment/tests/

# 3. 运行 48 项 V1-V4 端到端数据与导出一致性校验，以及 300 菜金标集与 10 店价格复核
python3 services/annotation/verify_db.py
python3 services/enrichment/eval_gold_set.py
```

## 2026-12-10

完成了 Kingsford 与 Kensington 两区全部 99 家餐馆的**菜品数据标注、722 张菜单/菜品原图 CV 识别与分表数据库落地**，并产出了跨团队 [已标注数据与 CV 识别规范](docs/annotated-data-spec.md)：

- **数据库 Schema（Flyway V3）**：在 `services/business-api/src/main/resources/db/migration/V3__add_annotated_catalog_and_cv_tables.sql` 新增拆分的**核心三表**（`restaurants` 餐馆、`dishes` 菜品、`prices` 价格）、**双渠道专表**（`delivery_ubereats` 外卖/Uber Eats 来源、`dine_in_google_maps` 堂食/Google Maps 来源）、**图片 CV 溯源台账**（`menu_image_cv_annotations`）与 **18 类标准菜品字典**（`dish_type_taxonomy`），继续统一 `utf8mb4`、`DECIMAL(12,2)` AUD、`MENU_SUBTOTAL` 与 `DRAFT` 审核红线。
- **CV 识别与标注管线（`services/annotation/`）**：采用本地 Apple Vision OCR 预扫 + 自适应密度分片（278 组任务）+ 多模态视觉辨析完成全部 **722/722** 张原图分类（`MENU_PRICE_LIST` 237、`MENU_NO_PRICE` 20、`DISH_PHOTO` 420、`DRINK_PHOTO` 29、`STOREFRONT` 11、`OTHER` 5）与菜品抽取，并结合规则+LLM 完成全部菜品 18 类 `dish_type` 归类、25 家缺菜系门店补全，以及 Uber Eats 103 条错位徽章行与 109 条跨类目重复行清洗。
- **本机标注交付里程碑（数据均 gitignored，不入库 Git）**：产出 `data/annotated/` 下的 SQLite、MySQL 8.0/8.4 `.sql`、7 份 UTF-8-BOM CSV 及 `data/exports/large_lunch_annotated_canonical.sqlite`（V1+V2+V3 融合库），覆盖 **99** 家餐馆、**8,160** 道标准菜品、**9,953** 条报价（外卖表 **3,792** 条 + 堂食表 **6,161** 条，其中 CV/OCR 提取 **4,568** 条有效堂食标价；有价门店覆盖率由 48.5% 提升至 **82.8%**，跨渠道对齐 609 对带价菜品），`verify_db.py` 32/32 项自动化校验零失败。

### 标注数据库重建与校验（本地）

```bash
# 从本地采集库与 CV 标注检查点幂等重建 SQLite / MySQL .sql / CSV 与融合规范库
python3 services/annotation/build_annotated_db.py

# 运行 32 项数据完整性、外键、价格合约与多格式对账校验
python3 services/annotation/verify_db.py
```

## 2026-12-02

完成了首批数据基础设施、Flyway SQL 表结构迁移脚本与多区域采集入库管线，并产出了面向数据标注、前后端、算法与运维的 [已采集数据格式规范](docs/collected-data-spec.md)：

- **数据库 Schema（Flyway V1 + V2）**：在 `services/business-api/src/main/resources/db/migration/` 下实现符合 [数据要求](docs/data-requirements.md) 的核心目录/溯源表（`V1`）与店家评分、菜品评分、商家评论、菜单原图索引、断点续爬表（`V2`），统一 `utf8mb4`、`DECIMAL(12,2)` AUD、`MENU_SUBTOTAL`、UTC 时间与 `Australia/Sydney`。
- **采集与入库引擎**：在 `services/ingestion/` 与 `tools/ingestion/` 实现支持多区域（`kingsford` / `kensington`）的 Playwright 采集、正餐过滤（排除咖啡店/奶茶/甜品/面包房与歇业店）、跨平台地址与名称匹配、原图落盘校验（`data/raw/` + `SHA-256` + R2 `object_key`），支持写入本地 SQLite 并导出 MySQL 8.0 / 8.4 兼容 `.sql`（同时支持配置 `.env.local` 直写 MySQL）。
- **本机首轮采集里程碑（数据均 gitignored，不入库 Git）**：已完成悉尼 **Kingsford (NSW 2032)** 与 **Kensington (NSW 2033 / UNSW 2052)** 的本地采集，累计 **99** 家正餐饭馆（Google Maps 99 + Uber Eats AU 精准匹配 48）、**4,729** 条菜品/Offer、**138** 条店家评分、**1,141** 条菜品评分、**2,757** 条商家评论与 **722** 张高清菜单原图（均处于 `DRAFT` 状态待人工审核/OCR 补价）。DoorDash 触发 Cloudflare 验证已按合规要求停止未绕过；HungryPanda 澳洲区无公开 Web 端，已预留 `--input-json` 离线导入入口。
- **尚未实现的模块**：Next.js 前端、Spring Boot 业务服务、FastAPI AI 服务、Docker Compose 与线上 VPS / Cloudflare 部署仍处于待实现阶段。

### 采集管线快速开始（本地）

```powershell
# 1. 创建虚拟环境并安装依赖与 Chromium
cd services\ingestion
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\playwright.exe install chromium

# 2. 启动独立 Chrome 配置窗口完成 Google / Uber Eats 登录（不读取个人 Chrome）
powershell -ExecutionPolicy Bypass -File "..\..\scripts\open-login-chrome.ps1"

# 3. 按区域发现、抓取并同步写入本地 SQLite + 导出 MySQL .sql（支持 kingsford / kensington）
.\.venv\Scripts\python.exe -m ingestion.cli discover-gmaps --suburb kingsford
.\.venv\Scripts\python.exe -m ingestion.cli scrape-gmaps --suburb kingsford --headed --profile-dir ..\..\data\raw\.browser_profile
.\.venv\Scripts\python.exe -m ingestion.cli scrape-ubereats --suburb kingsford --headed --profile-dir ..\..\data\raw\.browser_profile
.\.venv\Scripts\python.exe -m ingestion.cli sync-db --backend sqlite
.\.venv\Scripts\python.exe -m ingestion.cli status
```

## 2026-11-26

这次把线上运行从 AWS 改成 **一台 Linux VPS 上的 Docker Compose**，边缘使用 **Cloudflare（DNS / WAF / Rate Limiting / Turnstile / Tunnel / R2）**。身份认证改为 **Spring Boot 自建闭环**：Spring Security 6、短效 Access JWT、HttpOnly Refresh Token 轮换、Redis、MySQL、BCrypt，以及邮箱 6 位验证码（Resend / SMTP）。`docs/aws-requirements.md` 由 [VPS 与 Cloudflare 部署要求](docs/deployment-requirements.md) 取代，技术基线、数据、本地开发、Sprint 1 和交付文档已按同一口径同步。

服务、数据库、Compose、测试、VPS、Cloudflare 和发信接入都还没有实现。文档里的命令、API 和目录是初始化约定。VPS 公网不开放业务端口，由 `cloudflared` 主动连出 Cloudflare。注册、登录和发验证码位于自家域名的 `/api/v1/auth/*`，与 AI 接口使用同一套 WAF、Rate Limiting 和 Turnstile。

开发方式仍按一人开发、AI 辅助实现与 review 来排。本轮包含浏览和聊天两条路径。每周投入确认之前不设日期，也不能直接承诺两周全部完成。

用户已确认的预算规则：**按菜品小计计算，包含所选规格、必选加料、实际选择的可选加料和数量；配送费与平台 service fee 等订单级费用另列。** 页面使用“菜品小计，配送费及平台费用另计”。持久化口径是 `MENU_SUBTOTAL`，首版货币为 `AUD`。

继续保留的底线：

- 匿名用户可浏览、搜索、查看详情和跳转地图 / 外卖平台。新的付费 AI chat、推荐和概览生成要求登录、邮箱已验证、有效账号和 Turnstile 服务端验证。
- MySQL 仍是跨实例 admission 的权威记录，限制同一用户多 tab、全局与 provider 并发，并预留每日 request / token quota。重试、取消、重启或扩容后额度仍然有效。Redis 负责验证码、登录撤销加速、防爆破和可重建缓存。
- 云端路径是 **Cloudflare Edge → Cloudflare Tunnel → VPS 内网 Nginx → Next.js / Spring Boot / FastAPI**。公开素材和私有原始文件、备份使用 Cloudflare R2。并发和额度数值是可配置初值，要在压测之后调整。
- 私人会话按 owner 保存并隔离。菜单 provenance、版本复核、审核发布和 Java 最终校验继续沿用。

## 文档导航

| 文件 | 解决的问题 |
| --- | --- |
| [MVP 与 User Stories](docs/sprint-1-mvp-and-user-stories.md) | 两条用户流程、S1-US01–18、安全 / 并发 enablers、单人开发顺序与验收 |
| [技术栈与架构要求](tech-stack-requirements.md) | 阶段范围、服务边界、预算、Spring Boot 认证、admission、API 与验收 |
| [数据要求](docs/data-requirements.md) | 来源权限、菜单版本、账号 / 会话 / 私人对话、quota ledger、导入审核发布与质量 |
| [已采集数据格式规范](docs/collected-data-spec.md) | Kingsford & Kensington 实采数据字典、实测空值画像及标注 / 前后端 / 算法 / 运维对接要求 |
| [已标注数据与 CV 识别规范](docs/annotated-data-spec.md) | V3 餐馆/菜品/价格三表与外卖/堂食双表 Schema、722 图 CV 辨析结果、18 类菜品字典与跨团队对接规范 |
| [数据挖掘与忌口过敏原增强规范（V4）](docs/data-mining-enrichment-spec.md) | 采纳 Opus 修订后的 V4 规范：Phase 0 地基修复、FSANZ PEAL 12 过敏原、规格级筛选、时间衰减评论特征与 300 菜金标评估 |
| [数据挖掘设计草案（Neon / Opus）](docs/data-mining-enrichment-design-neon.md) | 先出 [Neon 草案](docs/data-mining-enrichment-design-neon.md)，再经 [Opus 评审补充](docs/data-mining-enrichment-design-opus.md) 的跨 Agent 设计演进存档 |
| [VPS 与 Cloudflare 部署要求](docs/deployment-requirements.md) | Compose、Tunnel / WAF / Turnstile / R2、Nginx、发信、CI/CD、备份恢复与成本 |
| [本地开发要求](docs/local-development.md) | Host + Docker Compose（MySQL / Redis / Mailpit）、Turnstile mock、fixture、多实例验收与排障 |
| [交付实践与团队组织](docs/delivery-model-comparison-au-us-cn.md) | 团队 ownership、Discovery / Alpha / Beta、Sprint 与交付协作建议 |
| [协作、分支与 CI 规范](CONTRIBUTING.md) | 多 Agent 草案分支 → 拍板合并 → 实现落地的 Git 流程、Commit/PR 约定与 GitHub Actions CI 说明 |

先读 MVP 与 User Stories，再读总体技术栈和三份专题。User Stories 定义用户体验；技术基线第 5、7 节定义 Spring Boot 认证、admission 和 API contract；数据文档定义 schema；部署与本地文档规定各环境怎么执行和验收。相关 API、fixtures 和验收要一起改。

## 按文档的开发顺序

下面的 A–F 来自 Sprint 1 文档第 8.1 节：先让一条真实浏览路径可访问，再补查询，然后才接站内注册登录和固定模型。技术基线第 1.1 节仍划分启动准备、本地 walking skeleton、受控 Alpha、后续增量和 Production / Beta。团队人数、Sprint 长度和上线时间尚未确定。

```mermaid
flowchart TD
    a["A：最早部署。VPS 与 Cloudflare Tunnel 上的真实 URL，选择 mode 并打开门店与菜品"]
    b["B：浏览闭环。搜索、门店、菜品、返回、导航或外卖链接"]
    c["C：查询能力。类型、菜系、距离和组合条件"]
    d["D：AI 访问门槛。邮箱验证码注册登录、Turnstile、owner 隔离、共享额度，先用 mock"]
    e["E：固定 AI。一个 provider 的门店概览和聊天，经 Java 复核"]
    f["F：试用发布。两条 E2E、真实 provider smoke、备份恢复与受保护 HTTPS"]
    a --> b --> c --> d --> e --> f
```

匿名浏览可以先闭合。付费 AI 要等身份、Turnstile、owner 隔离和并发 / 额度控制一起通过，再打开真实 endpoint。本地用 Mailpit 接收验证码；真实发信、live Turnstile、Tunnel 和 R2 备份恢复在 staging 单独验收。

```mermaid
flowchart LR
    home["首页"] --> mode["选择堂食或外卖"]
    mode --> search["搜索门店或菜品"]
    search --> branch["门店详情"]
    branch --> item["菜品详情"]
    item --> branch
    branch --> out["地图导航或已核验的外卖平台页"]
```

```mermaid
flowchart LR
    chat["进入 AI 聊天"] --> login["站内邮箱验证码注册或登录"]
    login --> send["用户主动发送"]
    send --> gate["Turnstile 与 Java 身份 / 配额 / 并发校验"]
    gate --> model["一个 provider，Java 复核后的推荐卡片"]
    model --> detail["进入与浏览相同的门店和菜品详情"]
```

首轮是单人、单店、单渠道选餐，使用一个 provider 和一个 model。门店概览和聊天是同一 AI 服务的两个任务，页面不提供 model、Persona 或 Skill 切换。上线前仍按可审核质量发布（MVP 最小发布量级 5–10 家审核通过门店、30–50 个 MenuItems；本机已完成 Kingsford + Kensington 99 家门店的原始采集、722 张菜单图 CV/OCR `DRAFT` 标注与纯本地 V4 忌口/过敏原数据挖掘，详见 [已采集数据格式规范](docs/collected-data-spec.md)、[已标注数据与 CV 识别规范](docs/annotated-data-spec.md) 与 [数据挖掘与忌口过敏原增强规范（V4）](docs/data-mining-enrichment-spec.md)）。多模型比较、收藏、多人点菜、站内下单、全自动无人审核发布、embedding、复杂 LangGraph、Live2D 和 3D 留在后续 backlog。

图使用 Markdown 的 `mermaid` 代码块。GitHub 和 Cursor 预览会直接渲染。
