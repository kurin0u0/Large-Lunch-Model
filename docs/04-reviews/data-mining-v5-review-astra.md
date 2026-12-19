# 数据挖掘 V5 独立代码与安全审阅

**REQUEST_CHANGES** · 2026-12-13 · Codex 独立同级审阅

共 **8 项 P0、11 项 P1、3 项 P2**。本次运行的 128 项 enrichment 测试和 30 项 Java 测试全部通过。以下按问题列出触发条件、实测影响和修复建议，文末附三版数据对照及验证范围。

审阅分支为 `docs/data-mining-v5-spec-readme-neon`，HEAD 为 `2923ffe`。以 `85672a4^1 = 854395a` 为合入前基线，审查 `main` 上的 `85672a4` 及后续 `a3be2b0`、`2923ffe`。后两次提交只改了三份文档。本文行号均指 HEAD，历史版本另行标明。评级按对 V5 验收和实际查询的影响确定，正文注明哪些问题来自既有实现。

**最需要阻断的是错误放行。** 只核实 `protein_chicken` 确实不能放行 AUTO 花生阴性。但在 MySQL 上，核实一个规格的花生阴性后，另一个原始记录明确为阳性的规格也能进入 `STRICT` 和推荐结果。另有上游会员价进入预算、实库贝甲类漏标，以及评估和迁移在异常情况下报告成功的问题。

| 核查项 | 确认有效的部分 | 阻断项 |
| --- | --- | --- |
| P0-A | 新增鱼类正例及标准 `Contains Shellfish` 标签生效，海鲜蛋白阳性且三列全未知降至 0 | A1–A2　真实复数词漏标，显式标签受标点和素食分支影响 |
| P0-B | 采样不输出预测列，历史文件默认退出 2，历史自检不输出 Precision、Recall、F1 | B1–B2　嵌套预测列被接收，缺文件或未完成独立性审核也能发出成功信号 |
| P0-C | Python 和 Java 均拒绝仅核蛋白的目标场景 | C1　MySQL 的标识比较让核实结果跨规格生效 |
| P0-D | 两端完成 V5 迁移后省略条件得到 `UNKNOWN`，明确保留的 `MEMBER_ONLY` 和 `UNKNOWN` 均被预算查询排除 | D1–D3　分类可先改写条件，SQLite 迁移失败或并发后可留下损坏的 schema |

## P0（阻断）

### C1　MySQL 把两个不同规格当成同一条人工核实记录

**位置**　[Flyway V5](../../services/business-api/src/main/resources/db/migration/V5__catalog_releases.sql#L55-L93) 第 55–93 行、[CatalogValidation.java](../../services/business-api/llm-domain/src/main/java/com/largelunch/domain/catalog/CatalogValidation.java#L134-L162) 第 134–162 行、[ReleaseRepository.java](../../services/business-api/llm-infrastructure/src/main/java/com/largelunch/infra/catalog/ReleaseRepository.java#L157-L171) 第 157–171、225–249 行、[CatalogMapper.xml](../../services/business-api/llm-infrastructure/src/main/resources/mapper/catalog/CatalogMapper.xml#L15-L24) 第 15–24、54–76、100–103 行、[CatalogService.java](../../services/business-api/llm-application/src/main/java/com/largelunch/app/catalog/CatalogService.java#L213-L235) 第 213–235 行。既有 Java/MySQL 路径，V5 新测试没有覆盖。

**复现**　在隔离 MySQL 8.4.13 和 Redis 7 上，用同一 release、门店、菜品、渠道和两个不同 `price_id`，分别提供 `CHICKEN` 和 `chicken`。前者的 `allergen_peanut` 是 AUTO `CONFIRMED_ABSENT`，后者是 `CONFIRMED_PRESENT`。用实际 `ReleaseService` 完成合成批次的写入、审核与激活，查询 `allergens=peanut&allergenMode=STRICT`。

| 核实操作 | 实测结果 |
| --- | --- |
| 仅核 `CHICKEN / protein_chicken = PRESENT` | 返回空集和 `STRICT_NO_VERIFIED_DATA`，符合预期 |
| 再核 `CHICKEN / allergen_peanut = CONFIRMED_ABSENT` | `items` 和 `candidates` 都返回两个规格，`chicken` 的响应也变为 `CONFIRMED_ABSENT` |

`catalog_offer` 与 `facet_verification` 使用 `utf8mb4_0900_ai_ci`，SQL 的等号忽略大小写和重音。现有校验只要求规格文本非空且长度合规，批次完成检查也不拒绝这种冲突。查询和 `JSON_OBJECTAGG` 同时借用了另一条记录，`facets.putAll(verified)` 又覆盖了原阳性。SQLite 默认比较能区分这两项。当前本地库按同菜 `lower(variant_key)` 分组未发现大小写碰撞，所述放行由合成批次复现。

**建议**　为两端定义相同的标识等价规则，在入库前拒绝等价键下事实冲突的记录。对区分大小写的标识，在核实写入、查询及响应聚合统一采用精确比较，并用前向迁移对齐唯一键和索引。若业务规定统一大小写，应先归一化再拒绝冲突，不能静默合并。补测大小写、重音、同名不同 release、不同规格和多属性，覆盖查询与推荐。保持 Flyway V1–V8 原样。

### A1　现库 3 个规格、4 条报价明确出现贝甲类原料，四个相关字段却全是 `UNKNOWN`

**位置**　[allergens_and_proteins.yaml](../../services/enrichment/rules/allergens_and_proteins.yaml#L132-L137) 第 132–137、182–203 行、`services/enrichment/guard.py:121–138`、`services/enrichment/reduce.py:154–164`、`services/enrichment/tests/test_live_db_invariants.py:135–186`、`tools/catalog-release/import_catalog.py:94–101,141–143`。

**复现**　在 `run_v5_20261213_e46694cb` 按下列条件查得 2 个描述含 `shrimps` 的规格和 1 个菜名含 `squids` 的规格。核对上下文是原料或菜名，排除了备选配料说明。对应 4 条非占位报价经 `offers()` 后仍无预警。未在本报告抄录本地菜单明细。

```sql
SELECT COUNT(DISTINCT f.dish_id) AS dishes, COUNT(*) AS offers
FROM dish_filter_facets f
JOIN dishes d USING (dish_id)
JOIN prices p USING (dish_id, variant_key)
WHERE p.is_placeholder = 0
  AND (lower(d.description) LIKE '%shrimps%' OR lower(d.name_original) LIKE '%squids%')
  AND f.protein_seafood = 'UNKNOWN' AND f.allergen_fish = 'UNKNOWN'
  AND f.allergen_crustacea = 'UNKNOWN' AND f.allergen_mollusc = 'UNKNOWN'
```

规则的 `shrimp`、`squid` 后接单词边界，复数在蛋白和过敏原两路同时失配。`guard` 和 `reduce` 都依赖海鲜蛋白已命中，因而没有兜底。实库测试也以蛋白命中或有限菜名词表为起点。用合成描述 `with shrimps` 走 Java 默认 `EXCLUDE_PRESENT`，返回了该报价及 `ALLERGEN_UNKNOWN:crustacea` 警告。未观察到凭 `UNKNOWN` 通过 `STRICT` 的现象。

**建议**　同步增加 `shrimps?`、`squids?` 等受控词形，统一蛋白和对应过敏原的词表来源。用独立于预测结果的原料审计覆盖菜名、描述和规格，加入复数、混排及备选项反例，断言最终导入值。验收时分别统计“原料未命中”和“蛋白命中但风险未传递”。

### A2　`VEGETABLE` 规格上的显式过敏原声明会因一个冒号失效

**位置**　`services/enrichment/tier1.py:213–214,260–285,298–310`、`services/enrichment/tier2.py:146–148,166–194,238–262`、`services/enrichment/tests/test_v5_p0_fixes.py:180–196`、`services/enrichment/run_pipeline.py:166–215`。

**复现**　固定菜名 `Satay`、规格 `VEGETABLE`，分别只提供一种证据。以下为经过 Tier 1、Tier 2、guard、reduce 和 importer 的结果。

| 输入 | `allergen_crustacea` | `allergen_mollusc` |
| --- | --- | --- |
| 描述 `Contains Shellfish` 或仅原始标签 `["contains_shellfish"]` | `CONFIRMED_PRESENT` | `LIKELY_PRESENT` |
| 描述 `Contains: Shellfish` 或 `Contains milk and shellfish` | `UNKNOWN` | `UNKNOWN` |
| 仅原始标签 `["Contains Shellfish"]` | `UNKNOWN` | `UNKNOWN` |

文本规则只接受空白分隔，原始标签只识别下划线形式。Tier 2 在此规格跳过描述中的海鲜信号，连 `Contains fish sauce` 也会漏掉 `allergen_fish`。Java 默认排除甲壳或软体类时仍返回冒号用例。现有测试同时在名称、描述及 JSON 放入同一声明，任一路生效就能通过。

**建议**　先解析显式声明的标点、列表和规范化标签，区分“可选配料”与“本规格明确含有”。仅对前者应用素食选项屏蔽。把三个输入来源拆成独立用例，并覆盖 `TOFU`、否定语句和 `LOW` OCR。对只有泛称 `shellfish` 的标签保留两类风险，另行明确将其中一类定为 `CONFIRMED_PRESENT` 的证据标准。

### B1　盲标验收只检查部分顶层字段，含预测值的工作表仍能通过

**位置**　`services/enrichment/eval_gold_set.py:73–102,119–151,197–229`、`services/enrichment/tests/test_blind_review.py:37–105`、`docs/data-mining-v5-spec-neon.md:73–77,187–201`。

**复现**　从 `sample` 取一条存在的规格，填好合法的四项盲标声明和 `gold`。分别增加下列任一字段，运行 `evaluate --gold <副本>`。实测均退出 `0`，报告为 `BLIND_REVIEW_DECLARED`、`acceptance_passed=true`，包含 Precision、Recall 和 F1。

- 顶层 `predictions` 对象内含 `allergen_fish`，或 `gold.pred_allergen_fish`。
- 顶层 `Allergen_fish`，或当前投影已有的 `has_offal`、`has_conflict`、`wilson_score`。

`_declares_blind_review()` 只检查部分大小写敏感的顶层键，`gold` 允许任意附加键。把相同实验扩大到 300 个完整样本，仅在最后一行加入 `predictions.allergen_fish`，仍退出 `0`。把该字段移至顶层后，CLI 报 `299/300` 并退出 `2`。顶层 `pred_allergen_fish`、字符串 `"true"`、缺审核人、无时区时间和不存在的规格也都按预期被拒。

**建议**　验收采用严格的嵌套 schema，仅接受工作表定义的字段和类型，`gold` 仅允许四项标注。校验 ID 与原始输入是否属于本次发出的样本，禁止额外对象和重复 JSON 键。历史文件由独立自检入口处理。增加嵌套、大小写、派生列及混合批次反例。

### B2　评估缺席、独立性待审和指标不达标都可能给自动化留下成功信号

**位置**　`services/enrichment/eval_gold_set.py:189–229,232–234,306–323,326–368`、`services/enrichment/tests/test_blind_review.py:58–64,109–155`、`docs/data-mining-v5-spec-neon.md:200–214,289`、`README.md:29–30`。

**复现与影响**

1. 保留数据库，令默认 `gold_set_300.json` 缺失，不传 `--gold`。默认命令只输出十店价格检查并退出 `0`。显式指定不存在的文件才退出 `2`。拒收或缺文件后，前一次的 `gold_eval_report.json` 仍可带有 `acceptance_passed=true`。
2. 仅用一条存在的规格，令预测为 `UNKNOWN`、合成标注含 `allergen_fish`，其余声明合法。实测过敏原 Recall 为 `0.0`、`independence_verified=false`、状态仍为 `DECLARED_BLIND_PENDING_INDEPENDENCE_AUDIT`，而 `acceptance_passed=true`。再用完整 300 条工作表，全部填合成的空蛋白列表和 `allergen_lupin` 阳性，不加额外字段。蛋白 Precision 和过敏原 Recall 均为 `0.0`，仍退出 `0` 且标记通过。代码未将 V5 规范第 212–213 行的 95% / 85% 门槛用于判定。
3. 单独在临时库改变门店预算档，使 `all_10_match=false`，自检命令仍退出 `0`。当前仓库未发现生产自动发布依赖这份 JSON，风险在于它被当成验收凭证。

**建议**　分开 `format_valid`、独立性审核和最终验收。未审核、低于门槛、指标不可计算或未完成约定样本时，保持最终验收为未通过。纯评估可以正常给出指标，专用验收入口应对未通过返回非零。默认 `evaluate` 缺文件应返回 `2`，把价格复核做成独立命令。按输入摘要和运行 ID 原子写报告，失败时显式标记本次失败，避免复用旧成功记录。README 分列示范预期拒收、自检和真正的盲标评估。

### D1　上游 `MEMBER_ONLY` 被较弱的文本线索覆盖后进入 Java 预算

**位置**　`services/enrichment/phase0.py:24–41,96–118,212–249`、`tools/catalog-release/import_catalog.py:104–120,141–150`、[CatalogData.java](../../services/business-api/llm-domain/src/main/java/com/largelunch/domain/catalog/CatalogData.java#L141-L168) 第 141–168 行、[ReleaseRepository.java](../../services/business-api/llm-infrastructure/src/main/java/com/largelunch/infra/catalog/ReleaseRepository.java#L131-L153) 第 131–153 行、`CatalogMapper.xml:78–85`、`docs/data-mining-v5-spec-neon.md:125–136,226–232`。

**复现**　用新鲜、非占位、`VALID / OBSERVED / UBER_EATS` 的合成 $5.00 报价，运行 `run_phase0()` 和 `offers()`，把结果送入隔离的 Java service。悉尼时间 20:51 查询 `mode=DELIVERY&maxPrice=10.00`，同时核对推荐候选和实际落库窗口。

| 原条件与规格 | Phase 0 → importer | MySQL 可用分钟区间 | `items` 和 `candidates` |
| --- | --- | --- | --- |
| `MEMBER_ONLY` + `REGULAR` | `MEMBER_ONLY` → `MEMBER_ONLY` | 两端均 `NULL` | 均排除 |
| `MEMBER_ONLY` + `GUEST` | `GUEST` → `GUEST` | [0, 1440) | 均返回 |
| `MEMBER_ONLY` + `AFTER_4PM` | `TIME_WINDOW` → `AFTER_4PM` | [960, 1440) | 均返回 |

`existing_condition` 在文本规则之后才检查。最终 SQL 对仍是会员价的记录有效，但到达 Java 时原限制已丢失。另测 `PROMO + BEFORE_4PM` 会仅留下时段限制，`TIME_WINDOW + AFTER_4PMISH` 也被 `startswith` 当成合法窗口。

**建议**　把会员资格、促销和时间窗分别建模。单字段仍在使用时，上游排除条件优先，冲突或无法完整表达时保持排除并记录原因。窗口只接受定义过的完整键或分隔符后缀，遇到复合、矛盾或未知后缀拒绝放行。将以上样本通过真实导入和 `ReleaseRepository.store()` 回归，分别断言 15:59、16:00 和无预算的浏览行为。

### D2　默认和显式 `UNKNOWN` 经 Phase 0 变成 `STANDARD`，现有测试漏掉了自己的反例

**位置**　`services/enrichment/phase0.py:28–42,96–118,190–199,212–249`、`services/enrichment/tests/test_v5_p0_fixes.py:425–436,472–510`、`services/enrichment/tests/test_guard_and_phase0.py:160–175`、[CatalogSearchTest.java](../../services/business-api/llm-bootstrap/src/test/java/com/largelunch/catalog/CatalogSearchTest.java#L114-L229) 第 114–229 行。

**复现**　只读观察现有 Python 用例中 `p_default` 的值。第 473 行检查前，该 $5.00 报价是 `UNKNOWN`，预算视图只有 5 条。第 499 行执行 `run_phase0()` 后，它变为 `STANDARD`，进入视图，门店样本量从 5 增至 6。第 502 行的复查没有选择 `p_default`，所以测试仍绿。Java 测试第 205–218 行直接写入两个 `NULL` 窗口，也没有经过这一转换。

在独立合成批次中，默认条件、显式 `UNKNOWN`、标题 `Members-only Noodles`、描述仅写 `Members only` 或价格原文 `after 4:30 pm` 均得到 `STANDARD`。其中默认条件和带连字符的会员标题经过 Java 后均得到全天窗口，并出现在预算和推荐中。用 5 条 $20 标准价和 7 条上述类型的 $5 未知价复现，门店中位价从 $20 降为 $5。该反例证明路径存在，当前实库的 1,611 条 `UNKNOWN` 均为非 `VALID`，没有据此断言这批数据存在同等数量的错价。

**建议**　明确区分“尚未分类”与“上游明确未知”，为普通菜单价保留可审核的正向依据。规范第 128 行允许白名单渠道中无歧义的有效普通价，当前实现却把正则未命中直接视为无歧义。应保留上游未知判定，检查价格相关描述、连字符和带分钟的线索，无法确认则排除。遇到非 `VALID` 或非白名单渠道，应先按约定拒绝或置 `UNKNOWN`，目前有 `MEMBER`、`GUEST` 等线索会提前返回。对清洗后的 view、两类中位数、导入及 Java 查询统一断言。

### D3　SQLite 迁移失败会丢视图，并发时损坏的库仍可报告 `ALREADY_APPLIED`

**位置**　`services/enrichment/migrate.py:365–413,425–429,481–519`、`services/enrichment/tests/test_v5_p0_fixes.py:40–58,410–449`。以下均在独立 V4 数据库上运行，Python 3.13.7、SQLite 3.50.4，使用仓库默认连接方式。

| 触发方式 | 实测后果 |
| --- | --- |
| 在 V4 写入非法条件 `BOGUS`，调用 V5 | 复制时 `CHECK` 失败。旧 `prices` 还在，两个价格视图已删除，`prices_v5_new` 和 `facet_verification` 残留。修正条件重试成功，比较视图仍未恢复，因为重试时 `existing_views` 已不包含它 |
| 迁移前有悬空 `dish_id` | 先提交了 V5 账本，随后 `foreign_key_check` 才抛异常。再次运行直接返回 `ALREADY_APPLIED`，外键错误仍在 |
| 连接 A 读到 V5 未执行，在关闭外键前暂停。连接 B 完成迁移，再恢复 A | A 在插入账本时触发唯一键冲突。最终 V5 记录存在，两个价格视图都不在，临时表残留。第三次调用返回 `ALREADY_APPLIED` |
| 调用者有未提交的 DML | 第 389 行 `commit()` 一并提交，调用者事后 `rollback()` 无法撤回 |

**根因与建议**　这里的 `with conn` 没有在第一条 DDL 前开启事务，首次 DML 在删视图和建表之后。版本检查又发生在写锁之前。要求空闲的专用连接，保存外键开关，在事务外切换后显式 `BEGIN IMMEDIATE`，在锁内再次校验版本及对象。把重建、行数和依赖检查、`foreign_key_check`、账本写入都放在同一事务中，异常全量回滚，最后恢复原开关。对已记账但残缺的库提供可重复的前向修复。验收需覆盖失败、修正重试、双连接交错以及成功后的 schema 对比。

## P1（建议修改）

### A3　导入阶段撤销了反模式屏蔽，实库有 3 条误报

**位置**　`services/enrichment/rules/allergens_and_proteins.yaml:37–47`、`tools/catalog-release/import_catalog.py:24,94–101,141–143`、`CatalogValidation.java:13–16,165–180`、`services/enrichment/tests/test_live_db_invariants.py:148–186`、`docs/data-mining-v5-spec-neon.md:52–60`。

逐条比较 9,910 条非占位报价的 SQLite facets 与 `offers()` 输出，恰有 3 处 `allergen_fish` 从 `UNKNOWN` 改为 `LIKELY_PRESENT`，即 `Vegan Fish` 和两条含英文 `fish flavor/flavour` 的鱼香菜。合成 `Avocado / Inari / Kappa / Cucumber Nigiri` 也全部被改写，Java 默认排除鱼类时看不到 `Avocado Nigiri`。纯中文 `鱼香`、`魚香` 保持未知，`Avocado Nigiri with Salmon` 仍正确标为阳性。

这是原有 importer 与 Java 粗粒度 `FISH` 正则造成的。单改 importer 会让 Java 校验拒绝这些报价。建议两边共用版本化语义样例，先按短语屏蔽再检查剩余配料，对旧快照的修补记录原因。实库测试现在跳过整个含屏蔽词的标题，应对纯反例和同时含真实鱼类的正例分别断言，覆盖最终 payload。

### A4　海鲜兜底对“阴性加未知”的处理不一致，部分边界信号丢失

**位置**　`services/enrichment/guard.py:66–70,121–138`、`services/enrichment/reduce.py:43–62,154–164,253–284`、`services/enrichment/tier2.py:146–148`、`tools/catalog-release/import_catalog.py:94–101`、`services/enrichment/tests/test_v5_p0_fixes.py:214–279`。

合成 `protein_seafood=PRESENT`、人工 `allergen_fish=CONFIRMED_ABSENT`、另两列未知。guard 认为已有非未知值，reduce 也不补，`has_conflict=0`。这违反 `test_live_db_invariants.py:135–145` 要求至少一项阳性的断言。importer 又把三项全改为 `LIKELY_PRESENT`，连原阴性也改写。绕过 guard 单测中的 reducer 兜底只改宽表，不写对应的三条派生证据。

其他可复现边界包括 `No shellfish`、`Shellfish-free` 误触发海鲜蛋白和两类风险，`鮭魚壽司`、`炸魚餅` 及仅 `REGULAR.variant_label=Salmon` 无鱼类命中。`Sashimi拼盘` 在 Python 被单词边界漏掉，直到 importer 才获弥补。`LOW` OCR 的 `Contains Shellfish` 仍保留阳性，规范第 214 行“LOW OCR 标签为零”需说明实际禁止的是阴性和认证。

**建议**　统一以最终有效阳性为判断条件，只对未知项产生可追溯的风险证据，保留已核实值，矛盾无法解决时标冲突并送复核。补齐否定、CJK 混排和 `REGULAR` 标签测试。否定短语屏蔽不授予核实阴性。

### C2　SQLite 只给核实表分 release，当前投影仍会套用旧记录

**位置**　`services/enrichment/migrate.py:48–62,145–181`、`services/enrichment/strict_filter.py:47–90`、`services/enrichment/reduce.py:313–320,498–512`、`docs/data-mining-v5-spec-neon.md:96–105,144–160,236–239`。

在合成批次 r1 给规格核实花生阴性，随后在 r2 复用同一 `dish_id/variant_key` 并把花生更新为阳性。查询 `release_id="v2"` 正确为空，但传回旧 `"v1"` 会返回 **r2 的当前规格**。不传任何条件时，即使 release 不存在也返回全部规格。原因是 `dish_filter_facets` 没有 release，核实表只关联 `dishes`，重建也不会作废旧映射。当前本地 `facet_verification` 为 0 行，Python 是离线参考实现，此例不能推断 Java 可跨 release 放行。

**建议**　为每份快照绑定可校验的 `release_id` 与不可变内容摘要，或保留按 release 分区的投影。查询先校验快照归属，再按属性匹配。增加“同键改配方后读取旧 release”和空筛选测试。文档明确 Python 返回列表，Java 另有 active release、权限和 `emptyReason` 逻辑。

### B3　文档更换了历史指标名称，分母仍与新定义不符

**位置**　`README.md:14,86`、`docs/data-mining-enrichment-spec.md:148–168`、`docs/data-mining-v5-spec-neon.md:67,79,209–213`、`services/enrichment/eval_gold_set.py:129–174,206–218`。原始计算见 `3733aa9:services/enrichment/eval_gold_set.py:84–89,128–141` 及同提交 `docs/data-mining-enrichment-spec.md:153–154`。

对同一份历史 300 条标签，按旧代码重建的 V4 投影与现行 V5 投影分别复算。下表只追溯自检数字来源，不能用于独立质量验收。

| 统计方式 | 蛋白 | 过敏原 |
| --- | ---: | ---: |
| 旧报告原分母 | 185 / (185 + 9) = 95.36% | 472 / (472 + 15) = 96.92% |
| V4 按所有标签位计算二元一致率 | 1,790 / 1,800 = 99.44% | 3,580 / 3,600 = 99.44% |
| V5 按所有标签位计算二元一致率 | 1,790 / 1,800 = 99.44% | 3,577 / 3,600 = 99.36% |

旧报告分别以预测阳性、标注阳性为分母，未计双方均未报阳性的标签位。V5 规范第 211 行将两组数字归为同一口径有误。第 67 行的 `280/300` 可在原始采样预测中把 `PRESENT` 和 `LIKELY_PRESENT` 都算入蛋白集合时复现，若只算评估器定义的 `PRESENT` 则为 `286/300`。

**建议**　历史值保留“非盲标旧统计，仅供追溯”并注明原分母。跨版本比较使用同一算法复算的两行数字，明确预测快照与阳性定义。继续保留独立人工盲标待验声明。

### B4　固定采样与提前截断会系统性漏掉小分层

**位置**　`services/enrichment/eval_gold_set.py:34–84,344–352`、`services/enrichment/tests/test_blind_review.py:37–45`、`docs/data-mining-v5-spec-neon.md:182–195`。

实测 300 个唯一键与旧的含预测列工作表重合 **300/300**，顺序已打乱，十个输出字段和空白占位正确，第二次生成拒绝覆盖。当前共 172 个非空分层，样本只覆盖 100 个，遗漏的 72 层共 324 个规格。按层大小降序分配名额，达到 300 后后续层的最低配额失效。样本重合本身不能证明新审核者看过预测，但无法用来证明独立留出集效果。

**建议**　明确是重新盲标旧样本还是评估独立留出集。使用可记录的 seed 和快照摘要，先分配必覆盖层或风险层，再按剩余比例分配并随机处理并列项。单独记录分层覆盖、与旧集合重合率及审核者隔离情况，不把这些信息写进盲标工作表。

### D4　旧快照和迁移后的中间状态能以 `STANDARD` 通过 importer

**位置**　`services/enrichment/migrate.py:232–239,405–413`、`services/enrichment/run_pipeline.py:79–89,245–269`、`tools/catalog-release/import_catalog.py:104–120,123–150,163–201`、`docs/data-mining-v5-spec-neon.md:115–129,222–232`。

对重建的 V4 库只运行 V5 migration，原来的 1,611 条非有效 `STANDARD` 和 1 条 `4pm` 的有效 `STANDARD` 均原样保留，后者仍在预算视图中。完整 Phase 0 才会处理它们。当前 `build()` 直接读取旧版 `allergens:1.2.0` 库也校验成功，返回 99 家、9,910 条报价，其中 `AFTER_4PM_下午四點之後` 仍输出 `STANDARD`。直接调用 `normalize_condition("STANDARD", "MEMBER", "VALID")` 也返回 `STANDARD`。

这是导入器信任已有值导致的风险。当前这条历史 4pm 报价为 `INFERRED`，Java 仍因新鲜度排除它。不能据此声称该历史报价已进入线上预算。V5 Flyway 修改默认值也不会反向修正旧行。

**建议**　区分历史诊断和可发布导入，后者必须核对已完成的清洗批次、schema 版本、投影归属和价格条件冲突。遇到旧快照、会员或时段线索与 `STANDARD` 冲突时拒收或降为 `UNKNOWN`，不要仅依赖下游新鲜度。给 V4 升级增加“迁移后、清洗前导入”反例。

### D5　独立 MySQL dump 仍给新报价默认 `STANDARD`，48 项检查发现不了

**位置**　`services/enrichment/reduce.py:429–453,467–512`、`services/annotation/schema.py:280–286`、`services/business-api/src/main/resources/db/migration/V4__add_enrichment_evidence_and_facets.sql:22–29`、`services/annotation/verify_db.py:134–156,175–195`、`docs/data-mining-v5-spec-neon.md:144–160,250,305`。

将流水线生成的 SQL 仅取 DDL，在一次性 MySQL 8.4.13 实例中恢复到脚本指定的 `large_lunch_annotated` 库。新插入的合成报价省略条件时得到 `STANDARD`，找不到 `chk_prices_condition` 和 `facet_verification`。该脚本拼接 V3 与 V4，CSV 也是原有 13 张表。只有 canonical SQLite 额外复制了核实表。通过 Flyway V1–V8 建立的应用库则是 `UNKNOWN` 且有约束，两条路径需明确区分。

`verify_db.py` 对 dump 只看文件大小，CSV 对行数，canonical 对表名，迁移账本只要求至少一行。临时副本移除 `facet_verification` 和 V5 账本行后，实测仍然 **48/48 PASS**。

**建议**　明确 standalone dump 的用途和版本。若承诺可按 V5 恢复，应提供兼容其独立 schema 的前向 DDL 或仅导出数据到完成迁移的目标库，添加恢复后默认值、约束、外键及核实表检查。不要把依赖 `catalog_state` 的整份 Flyway V5 生拼到独立导出中。若继续保留 V4 导出，显式标注不能直接作为 V5 服务库。将“48 项 V1–V5 端到端一致性”改为实际覆盖范围。

### D6　SQLite checksum 只能发现部分漂移，重建会丢失附加对象

**位置**　`services/enrichment/migrate.py:242–244,360–385,398–425,481–510`、`docs/data-mining-v5-spec-neon.md:121,160`。

V5 摘要只包括两段 DDL 和列元组，未覆盖五个价格索引、两个视图或复制逻辑。直接改变账本摘要会抛错，但在已迁移的临时库删除 `idx_prices_cents` 和预算视图后重跑仍返回 `ALREADY_APPLIED`。V4 额外定义的 `prices(variant_key)` 索引和 trigger 在重建后消失，新增依赖 `prices` 的视图还可能使重命名失败。仓库标准的索引和视图在无错误的单进程迁移中均保留。

**建议**　固定已发布 V4/V5 摘要，通过新版本补充对象清单及结构检查。迁移前枚举 `sqlite_schema` 和相关外键，对未知依赖明确保留或在破坏性 DDL 前拒绝。重跑时核实实际 schema，包括默认值、约束、索引、视图可查询性和外键完整性。

### D7　SQLite 的预算视图没有执行 Java 的新鲜度限制

**位置**　`services/enrichment/migrate.py:468–479,481–505`、`services/enrichment/phase0.py:228–238`、`services/enrichment/tier1.py:367–397`、`services/enrichment/tier2.py:342–351`、`CatalogData.java:141–151`、`CatalogMapper.xml:78–85`、`docs/data-mining-v5-spec-neon.md:222–232`、`docs/catalog-api.md:34`。

V5 当前 `v_strict_budget_candidates` 有 8,146 条，全部 `price_condition=STANDARD`。其中 4,372 条为 `INFERRED` 且 `freshness_state=UNKNOWN`，另 3,774 条被 Phase 0 静态写为 `FRESH`，但观察日期为 12 月 2 日，到审阅日已超出 Java 的 24 小时外卖窗口。Java 使用 `evidence` 和 `observed_at` 计算有效期，前述两组在该日都不满足其预算新鲜度。四条实际时段报价及 107 条 `GUEST` 也都是 `INFERRED`，仅转换窗口不会使其可用。

这里的 `UNKNOWN` 是新鲜度，和 D2 的价格条件不同。另一个历史比价视图只检查 `VALID`，条件价也可参与求最小值，目前没有发现 Java 由它读取预算。

**建议**　把历史分析视图、门店统计与实时预算分列说明。若本地查询需要复现线上结果，应以固定的 `as_of`、观测类型和渠道 TTL 过滤，并加入过期及 OCR 报价的对照用例。历史比价视图明确标示条件价范围，避免把最小值用作公开预算。

### E1　同一天重跑可触发外键错误，新批次重算也会忽略旧人工证据

**位置**　`services/enrichment/run_pipeline.py:56–61,225–259`、`services/enrichment/reduce.py:43–48,108–142,253–284,313–347`、`services/enrichment/migrate.py:130–143`、`docs/data-mining-v5-spec-neon.md:151–152,166`、`docs/data-mining-enrichment-spec.md:22,70`。

`input_snapshot_hash` 只哈希三张表的行数。只改菜名或配方时哈希不变，同日 `mining_run_id` 也相同。用测试中的 `HUMAN_VERIFIED protein_chicken` 和 AUTO 花生证据写一次，原 ID 再执行时，删除 `mining_run` 被保留的人工记录外键拒绝。换新 ID 仅传新 AUTO 证据，旧人工证据虽仍在表中，投影中 `protein_chicken` 变回 `UNKNOWN`、`has_human_verified` 变回 0。实际 `run_pipeline` 没有把历史人工记录并入 reducer 输入。

同时，第 318 行删除所有批次的 AUTO 证据。当前主库可见 V4 与 V5 两条运行记录，证据只属于 V5，规范所写的“只追加”和“新增 316 条”应分别核实为存储策略和净行数变化。该问题属于既有 reducer 路径，不等于 Java 人工核实表被删除。

**建议**　对确定顺序的输入内容计算摘要，分开执行 ID 和内容标识，不删除仍被引用的运行记录。按快照关联并处理可继续使用的人工证据，有配方变化时要求复核。明确采用追加日志还是当前快照覆盖，并测试同日重跑、跨日复算、仅内容变化和人工证据留存。

### E2　分阶段提交和覆盖式导出允许读到混合批次

**位置**　`services/enrichment/phase0.py:141–143,242–249,304–318`、`services/enrichment/run_pipeline.py:64–84,218–269,354–358`、`services/enrichment/reduce.py:455–506,540–542`、`tools/catalog-release/import_catalog.py:163–201`。

Phase 0 独立提交，后续异常可留下新价格和旧 facets、旧门店画像。`build()` 的只读事务能保证一次读取内部一致，但不能证明已读到完整批次。它取最新 `mining_run` 后没有核对各投影的运行 ID。导出同时向固定 JSONL、CSV、SQL 和 canonical 文件直接写入，`copy2` 会在装载完成前覆盖上一份目标文件。两个进程交错或写入中断均有风险。这里的跨文件风险来自代码路径分析，实测的双连接故障见 D3。

**建议**　同一输出目录用单写者锁，按运行 ID 生成临时产物，完成完整性和内容校验后原子切换 manifest。导入只接受标为完成且各投影一致的批次。加入 Phase 0 后中断、导出中断和并发启动测试，确保失败后仍能读取上一完整批次。

## P2（优化）

### T1　为 CI 补充跨模块回归和历史迁移内容检查

**位置**　`.github/workflows/ci.yml:69–105,130–175,204–283,305–321`、`services/enrichment/tests/test_live_db_invariants.py:10–21,148–186`、`services/enrichment/tests/test_v5_p0_fixes.py:96–177,180–196,472–510`、[CatalogReleaseTest.java](../../services/business-api/llm-bootstrap/src/test/java/com/largelunch/catalog/CatalogReleaseTest.java#L74-L121) 第 74–121 行、[CatalogSearchTest.java](../../services/business-api/llm-bootstrap/src/test/java/com/largelunch/catalog/CatalogSearchTest.java#L203-L228) 第 203–228 行。

干净 checkout 仅执行 116 个 Python 测试，12 个实库测试按设计跳过。CI 检查 Flyway 文件名与版本唯一性并在新库执行，单凭这些检查无法发现已发布脚本内容被直接改写。Java 现有花生用例验证了精确属性路径，价格用例分别验证 domain 和手填窗口，没有覆盖价格从上游到落库的完整变换。

**建议**　保留本地数据隔离，新增纯合成的 Python → Java 契约样本和迁移故障样本。CI 从受保护基线校验历史 migration 内容，允许新增版本。对 Java fixture 的 `UPDATE` 检查影响行数并加阳性对照，配合上述各项反例防止空集误通过。

### T2　让工作表异常稳定返回可定位的拒收原因

**位置**　`services/enrichment/eval_gold_set.py:119–124,144–151,353–365`、`services/enrichment/tests/test_blind_review.py:71–155`。

缺 `dish_id` 抛 `KeyError`，数组中有 `null` 或标签列表中有对象时抛 `TypeError`，CLI 只捕获 `ValueError`。这些输入不会通过验收，但会得到 traceback。反过来，`spice_level=true` 和 `portion_class="  "` 只要为真值就能通过。

**建议**　在去重和构造集合前校验行、ID、列表元素与枚举，统一返回行号、字段名和退出码 2。对空表、重复键、异常类型和错误值补充 CLI 测试，错误信息不打印菜单内容。

### T3　修正文档版本指针、命令和返回值边界

| 位置 | 问题及建议 |
| --- | --- |
| `docs/data-mining-v5-spec-neon.md:19–27,162–176`、`README.md:9–16` | 本地完整 Git 历史无法解析 `4762974`、`e74f8f9`、`540f114`。改用可解析的 `854395a` 作为实际合入前基线，并把历史库与父提交的增量分开写。明确“+205”对应历史规则 1.2.0 |
| `docs/data-mining-enrichment-spec.md:7,207,213–227,237–245` | V4 归档仍列出 `allergens v1.3.0`，当前命令会运行 V5。为历史复现标注 commit。Java 允许 `GUEST` 和合规时段价，应更新“排除所有非 STANDARD”的现行说明 |
| `docs/data-mining-v5-spec-neon.md:76,200–202,236–239`、`services/enrichment/eval_gold_set.py:197–229`、`services/enrichment/strict_filter.py:83–90`、`CatalogService.java:185–210,389–392` | `require_blind=False` 只允许不合格声明转入自检，合格文件仍输出盲标指标。Python 过滤器仅返回列表，Java 明细无结果可返回 404，预算缺选项时原因码可为 `REQUIRED_OPTIONS_UNKNOWN`。分别描述这些分支 |
| `services/enrichment/run_pipeline.py:1–9,261–269`、`services/enrichment/migrate.py:1–4`、`services/enrichment/reduce.py:429–438`、`tools/catalog-release/import_catalog.py:1` | 多处模块说明仍指向 V4。按实际产物分别标明 SQLite 版本、独立 SQL 版本和旧快照兼容范围，避免操作人员误用 |

## 数据、测试与合规复核

### 基线和分布

使用 `git archive` 在隔离目录运行各版本代码，原工作区未切换分支。另用本地标注库副本的 V3 字段重建输入，优先用保留的 `menu_label_raw_json` 还原标签，置于相同的 canonical 基础数据上重放各版。下表前两列是可复现实验，不能代替对历史机器运行过程的审计。V5 重放与本地 `run_v5_20261213_e46694cb` 的下列分布一致。

| 指标 | 历史 `3733aa9` / 1.2.0 | 合入前 `854395a` / 1.3.0 | 当前 `2923ffe` / 1.4.0 |
| --- | ---: | ---: | ---: |
| 字段证据 | 43,962 | 44,174 | 44,278 |
| 鱼类确认 / 可能 | 740 / 403 | 741 / 582 | 761 / 587 |
| 甲壳类确认 / 可能 | 657 / 375 | 657 / 393 | 658 / 393 |
| 软体类确认 / 可能 | 343 / 271 | 343 / 291 | 343 / 297 |
| 海鲜蛋白阳性且三项过敏原全未知 | 29 | 0 | 0 |
| 冲突规格 | 50 | 54 | 54 |
| `STANDARD` / `UNKNOWN` | 9,759 / 0 | 9,759 / 0 | 8,146 / 1,611 |
| `GUEST` / `MEMBER_ONLY` | 107 / 84 | 107 / 84 | 107 / 84 |
| `TIME_WINDOW` / `PROMO` | 0 / 3 | 0 / 3 | 4 / 1 |

- **增量**　历史库到当前为鱼类阳性 +205、证据净增 316、冲突 +4。以合入前父提交为基线，对应为 **+25、+104、0**。历史标题宽搜 35 / 41 和当前 `LIKE '%fish%'` 仍未知的 14 条可复现。14 条中有 6 条甲壳阳性、5 条甲壳及软体风险、3 条屏蔽反例，最后 3 条的导入差异见 A3。
- **数量**　99 家门店、8,160 道菜、9,095 个规格、9,953 条价格记录。排除 43 条占位后为 9,910 条报价。1,611 条未知价格条件由 `OBSCURED_IN_IMAGE` 145、`UNPRICED` 1,446、`ZERO_REQUIRES_OPTIONS` 20 组成。当前库非 `VALID` 或 `4pm` 误标 `STANDARD` 各为 0。V4 归档第 2–4 节的核心分布、12 项过敏原、蛋白和认证统计与重放吻合。
- **数据库**　主库和 canonical SQLite 副本的 `integrity_check` 均为 `ok`，`foreign_key_check` 均为 0。标准 V4 升级后 `prices` 的 3 个外键、两个渠道表引用、5 个显式价格索引、主键索引和 4 个视图均保留。V4/V5 摘要前缀 `59d3f139c46c` / `6fc1ea5f583d` 与文档一致。纯 AUTO 数据连续跑两次分别为 `APPLIED` 和 `ALREADY_APPLIED`，两次与原快照 importer 的 `releaseId` 一致。
- **不可变迁移**　`854395a`、`85672a4`、`2923ffe` 的 `services/business-api/src/main/resources/db/migration` Git tree 均为 `60d9bad3d3c45b0b9eaf6c3544d12cad96ae6f2e`。区间内该目录无修改，Flyway V1–V8 零变更。应用库省略条件为 `UNKNOWN`，`INVALID_COND` 触发 `chk_prices_condition`。MySQL 同一 collation 下小写 `standard` 仍可通过该枚举检查，SQLite 则拒绝。若要求逐字符一致，应在写入边界统一规范化并加双端反例。

### 复验结果与范围限制

| 复验 | 本次结果 |
| --- | --- |
| Python 3.13.7、SQLite 3.50.4、pytest 8.3.4 | 无数据 116 通过、12 跳过。加入本地副本后 128/128 通过，含 32 个 `test_v5_p0_fixes.py` 用例。默认 Anaconda `pytest` 在载入 `pdb` 时崩溃，复验改用 Python 3.13.7 加载同一 pytest 包并关闭第三方插件自动加载。CI 配置为 Python 3.12，未触发远程 CI |
| `services/annotation/verify_db.py` 与 `tools/catalog-release/import_catalog.py` | 48 个 PASS、0 失败。只读导入检查为 99 / 9,910，覆盖限制见 D4–D5 |
| 盲标 CLI | 历史文件默认退出 2。`--allow-self-check` 返回 `SELF_CHECK_ONLY`、`REJECTED`、`acceptance_passed=false`，无 `precision`、`recall`、`f1` 键。十店中位价和预算档 10/10 一致。未进行独立人工盲标 |
| Java 21.0.8、MySQL 8.4.13、Redis 7 | 隔离副本运行 `./mvnw -o -B -ntp verify`，30/30 通过，Spotless 通过。含 4 个 `CatalogReleaseTest` 和 5 个 `CatalogSearchTest`，总数还包括架构与 OpenAPI 测试 |
| 补充验证 | 使用合成的 Python `offers()` 输出、demo 门店、实际 Java `ReleaseService`、`CatalogService`、MyBatis 和独立 Testcontainers 复现 C1、A1–A3、D1–D2。未走真实部署或外部 HTTP 发布 |

`run_pipeline.py:218–223` 调用的 `services/enrichment/tier3_llm.py:13–54` 当前为本地 stub，重放记录 `llm_calls_made=0`。Flyway V5 第 6–20 行的两条 `source_policy` 默认权限为 `UNKNOWN`，[ReleaseService.java](../../services/business-api/llm-application/src/main/java/com/largelunch/app/catalog/ReleaseService.java#L70-L155) 第 70–85、108–133、148–155 行 和 `CatalogMapper.xml:5–12` 有独立的存储、展示与外部处理检查。本次未执行 `--stage`，未把真实菜单送往外部服务。历史人工标注的独立性与数据授权无法由本次本地运行证明。

## 审阅结论

建议先修正跨规格核实、显式过敏原漏标及受限报价放行，再收紧盲标验收和 SQLite 迁移。合并前应复跑上述 8 项阻断反例，在真实查询结果、失败后的数据库状态和 CLI 报告三个层面验收。文档应分别列出已复核的历史分布、合入前后的实际增量和仍待独立盲标的指标。

**REQUEST_CHANGES**
