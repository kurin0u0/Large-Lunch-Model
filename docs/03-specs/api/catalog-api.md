# 目录查询、导入与发布

Spring Boot 从 MySQL 读取已发布的 V5 投影。V3/V4 SQLite 仅供离线导入。生产数据和合成数据应使用不同的数据库。空库查询默认返回空列表，启动应用不会自动发布任何菜单。

## 本地验证

在完成 Flyway migration 的**空白测试库**中加载 [demo.sql](../../../services/business-api/llm-bootstrap/src/test/resources/catalog/demo.sql)。这个脚本会切换活动 release，重复执行会重置演示数据。仅用于本地测试。它不会修改两个真实来源的授权。

```sh
curl -s 'http://127.0.0.1:8080/api/v1/restaurants?mode=DINE_IN&area=sydney_kingsford'
curl -s 'http://127.0.0.1:8080/api/v1/restaurants/demo-cafe/menu?mode=DINE_IN&excludeProteins=pork&maxPrice=12.00'
curl -s 'http://127.0.0.1:8080/api/v1/menu-items/search?allergens=peanut&allergenMode=STRICT'
```

第二个请求只匹配一份 AUD 12.00 的鸡肉咖喱。第三个请求在尚未逐项核实时返回 `STRICT_NO_VERIFIED_DATA`。合成样本使用装载时间作为观察时间，堂食价格有效 7 天，外卖价格有效 24 小时。

## 匿名查询

以下路径均相对于 `/api/v1`。列表位于 `data.items`。多选条件按逗号分隔，每个参数只传一次。

| GET 路径 | 用途 |
| --- | --- |
| `/taxonomy` | 首批区域、菜系、门店类型、菜品类型及饮食筛选选项 |
| `/restaurants` | 查门店。设置菜品条件时，同一规格必须满足全部约束 |
| `/restaurants/{id}` | 门店 profile、地图和平台链接、营业状态、另计费用。公开概览未发布时返回 `NOT_READY`，不触发模型 |
| `/restaurants/{id}/menu` | 指定门店的菜单 |
| `/menu-items` 或 `/menu-items/search` | 跨店检索。每项表示一个具体报价 |
| `/menu-items/{id}` | 按 dish ID 查询规格及渠道报价，采用相同分页契约 |

访问 `/restaurants/{id}/menu` 和 `/menu-items/{id}` 时，若当前获准展示的 release 中不存在对应门店或菜品，返回 HTTP 404。若资源存在但没有报价满足筛选条件，返回 HTTP 200，`data.items` 为空数组，`data.emptyReason` 为 `NO_MATCH`、`STRICT_NO_VERIFIED_DATA` 或 `REQUIRED_OPTIONS_UNKNOWN`。

- `mode` 取 `DINE_IN` 或 `DELIVERY`，也可用 `channel=GOOGLE_MAPS|UBER_EATS`。两者同时传入时须一致。门店列表的 `q` 搜门店名，菜单的 `q` 搜原文、译名和规格。
- 门店条件包括 `area`、`restaurantId`、`excludeRestaurants`、`cuisine`、`subCuisine`、`venueType`、`budgetTier`、`servesLunch`、`openOnly`。可用 `openAt=2026-12-16T02:00:00Z` 指定时间，按 Australia/Sydney 解析。营业时间采用门店观察时间 `hoursObservedAt`。从观察时间起默认有效 90 天，`CATALOG_HOURS_MAX_AGE_DAYS` 可设为 1–365。查询时间早于观察时间、达到失效时间或缺少时间窗时标记 `HOURS_UNKNOWN`。使用 `near=-33.92,151.23` 后可以设置 `radiusMeters`。距离是直线距离，地址证据超过 90 天不参与计算。
- 菜品条件包括 `dishType`、`portion`、`spiceMax`、`excludeProteins`、`allergens`、`diet` 和 `maxPrice`。门店支持 `sort=distance|rating|price`，按价格排序使用对应渠道的主菜中位价。菜品支持 `sort=price`。每页 `limit` 默认 20，最多 50。使用响应中的 `cursor` 与原条件读取下一页，revision 改变后返回 HTTP 409 `DATA_CHANGED`。
- 搜索与 AI 推荐默认采用 `EXCLUDE_PRESENT`，排除明确或可能含有指定过敏原或蛋白的菜品。未知项附 `PROTEIN_UNKNOWN:<key>` 或 `ALLERGEN_UNKNOWN:<key>`。设置 `allergenMode=STRICT` 后，每个被排除的过敏原与蛋白都须在相同 release、dish、variant 和 attribute 上经人工核实为 `CONFIRMED_ABSENT`。
- 指定 `diet` 时，普通浏览可采信菜单标出的 `CONFIRMED_PRESENT`。严格搜索与任何模式下的 AI 推荐均要求每项饮食认证经人工核实为 `CONFIRMED_PRESENT`。`OPTION_AVAILABLE` 不能代替认证。筛选结果不能保证食品安全或排除交叉接触。
- 预算为含税 AUD 菜品小计，按整数分计算，返回十进制字符串。配送、平台及小额订单费用另计，未知费用为 null。仅使用新鲜报价。会员、优惠、必选项不明和未知条件均不能作为预算候选。GUEST 附带入场提示，16 点前后按悉尼时间分段。照片推断价保持 `UNKNOWN`，普通浏览可见，不能进入严格预算或 AI 推荐。

### HTTP 缓存

匿名 GET 在成功时返回基于业务数据的 weak ETag。客户端可用 `If-None-Match` 条件读取，数据未变时返回空体 304。`/taxonomy` 允许共享缓存 60 秒。动态菜单和门店使用 `public, no-cache, must-revalidate`，每次复用前重查授权、核实结果与时间窗。带 Authorization、Cookie、调用方 X-Request-Id 或位置、关键词、忌口、排除门店条件的请求及错误响应保持 `private, no-store`。

## 从 V4 快照导入

在仓库根目录、已安装 `services/enrichment/requirements.txt` 的 Python 环境中运行。

```sh
python3 tools/catalog-release/import_catalog.py
```

默认只读校验本地 SQLite 的完整性、来源证据、价格分值、规格关联和数量，输出 manifest 摘要。程序跳过占位行，对刺身、混合海鲜缺失信号做保守补齐。Python importer 与 Java API 分别检查原名、中英文译名、规格键和规格标签，每个字段单独排除“鱼香”“Vegan Fish”等误报。默认命令不会改写 SQLite、上传记录或授予来源权限。

实际上传前，operator 经 `GET /api/v1/admin/source-policies/{channel}` 核对权限及 revision，再按授权证据用同路径 `PATCH` 提交 `expectedRevision`、`storageAllowed`、`displayAllowed`、`llmProcessingAllowed`、`expiresAt` 和 `evidenceRef`。权限值为 `ALLOWED`、`DENIED` 或 `UNKNOWN`。授权必须有未来的 UTC 截止时间。V4 会合并多个来源的属性，因此对真实快照同时检查 GOOGLE_MAPS 和 UBER_EATS。两者均准许存储才可导入，均准许展示才可发布及读取，外部模型还需两者均准许 inference。

仅在授权完成后，在当前进程安全注入短时 operator Access Token 到 `CATALOG_TOKEN`，明确指定受信的 Java API origin。命令行无需提供凭证。非 loopback 地址须使用 HTTPS。CLI 拒绝 HTTP redirect。

```sh
python3 tools/catalog-release/import_catalog.py --stage http://127.0.0.1:8080
```

## 审核和发布

管理路径相对于 `/api/v1/admin`，须带 Bearer Token。角色由 Java 根据服务端记录判断。

| 角色 | 操作 |
| --- | --- |
| OPERATOR | CLI 依次 POST `/ingestion/batches`、`/ingestion/batches/{id}/records`、`/ingestion/batches/{id}/complete`。一个 release 对应完整快照。每个 chunk 最多 100 条、512 KiB，按 index 连续提交。完全相同的 chunk 可重传 |
| REVIEWER | GET `/catalog-releases/{id}` 对照原快照和 manifest。POST `/catalog-releases/{id}/review`，请求体包含 `manifestHash`、`approved` 和 `note`。只有 VALIDATED 才能审核 |
| PUBLISHER | POST `/catalog-releases/{id}/publish` 切换到已审核版本。可对历史 ARCHIVED 版本 POST `/catalog-releases/{id}/rollback`。POST `/catalog-releases/{id}/withdraw` 撤回当前或归档版本，撤回后不能直接回滚到该版本 |
| REVIEWER | GET `/facet-review-queue` 查看冲突。POST `/facet-verifications` 提交 `releaseId`、`dishId`、`variantKey`、`attrKey`、`verifiedValue`、`evidenceRef`，只对当前版本生效。批量接口为 POST `/facet-verifications/batch` |

manifest 是按 index 拼接各 chunk 原始请求体 SHA-256 小写十六进制摘要后，再取 SHA-256。记录写入与状态变更分别使用短事务。非合成 release 的创建、上传或完成导入人员不能审核、发布或回滚该 release，即使拥有 ADMIN 角色。缺少 CREATE 审计同样拒绝，返回 403 `SEPARATION_OF_DUTIES`。V11 前未被审计的历史上传者需要人工核对。查看复核队列与核实真实数据前也会检查存储和展示授权。

`GET /facet-review-queue?offset=0&limit=100` 在只读事务中读取活动版本和来源权限，不申请发布写锁。`offset` 从 0 起，`limit` 取 1–100，默认值分别为 0 和 100。响应的 `data` 是数组，优先列出逐项失效的核实证据。每个待复核属性在该属性得到明确核实后单独销项。无属性键的 `CONFLICT` 按规格汇总，当前版本对该规格有直接、非 `UNKNOWN` 的人工核实后从队列移除。继承记录不消除此类冲突，队列销项也不会改写原始冲突标记，AI 仍会排除带有该标记的报价。

批量接口接受 1–100 个与单条相同的 JSON 对象组成的数组。只能处理当前 release，同一批内 `(dishId, variantKey, attrKey)` 不得重复。成功时返回 `data=true`。输入无效返回 400，目标未激活返回 409，规格不存在返回 404。任意一项失败则回滚整批。每次核实或每一批只增加一次 `verification_revision`，每条属性独立写入证据和审计。

发布、回滚、撤回或权限变更更新 `catalog_revision`。人工核实不再中断分页，后续页面按新证据实时过滤。Caffeine、Redis 仅按版本缓存门店资料，查询每次都回查 MySQL 权限。

向前发布时按 `(dish_id, variant_key, attr_key)` 顺序每批读取最多 500 项核实记录，批量查询前后版本的多渠道报价并批量写入。仅在来源授权有效、门店和规格匹配、内容指纹一致且未发现新增风险或冲突时继承核实，保留最初的来源版本和核实时间。旧版指纹缺少 `restaurantId`，会先由前一版本的报价校验，再按含门店的指纹比较。仍存在但核实失效的规格进入复核队列。

对 `CONFIRMED_PRESENT` 或 `OPTION_AVAILABLE` 的饮食认证，除了检查认证本身是否遭到否定，还逐项比较相关成分的风险变化。

| 认证 | 触发复核的新增或增强信号 |
| --- | --- |
| `cert_halal` | 猪肉 |
| `cert_gluten_free` | 麸质、小麦 |
| `cert_vegetarian` | 任一 `protein_*`、鱼类、甲壳类、软体动物 |
| `cert_vegan` | 上述素食限制及奶、蛋 |

集成测试使用真实 MySQL 8.4 和 Redis 7，执行方式如下。

```sh
cd services/business-api
./mvnw -B -ntp '-Dtest=Catalog*Test' -Dsurefire.failIfNoSpecifiedTests=false test
```
