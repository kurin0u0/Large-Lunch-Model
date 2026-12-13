# 数据挖掘 V5 修复同行评审（Opus）

- **评审对象**：分支 `docs/data-mining-v5-spec-readme-neon`（HEAD `2923ffe`），含 `main` 上的 V5 合并 `85672a4`（`bd71919` / `c10ee54` / `e572da3` / `1fdf225`）与文档提交 `a3be2b0`、`2923ffe`
- **对照基线**：`docs/backend-development-proposal-opus.md` 第 1 部分（P0-A..P0-D）与 §2.4、§2.6.3
- **评审方式**：只读。未修改代码与测试，未提交，未切换分支。实库数字均以 `mode=ro` 直接查询 `data/annotated/large_lunch_annotated.sqlite`（`run_v5_20261213_e46694cb`）
- **日期**：2026-12-13
- **结论**：**REQUEST_CHANGES**。P0-B、P0-C、P0-D 已闭环；P0-A 对提案点名的 35 / 29 个规格已闭环，但同类过敏原漏标仍有约 26 个规格，其中 3 处是确定性代码缺陷，需在目录发布前补一个小修复。

---

## 0. 验证记录

| 项目 | 方式 | 结果 |
| --- | --- | --- |
| Enrichment 单测（不含实库） | 云端干净克隆同一 HEAD，`PYTHONPATH=. pytest -p no:cacheprovider services/enrichment/tests/` | **116 passed，12 skipped**（skip 的是需要本地库的 12 项） |
| 12 项实库不变量 | 本机无 pytest，用最小桩逐个调用 `test_live_db_invariants.py` 的测试函数，库以 `?mode=ro` 打开 | **12 / 12 PASS** |
| 合计 | | 128 项，与文档一致 |
| Java 集成测试 + Spotless | 云端 Docker 内 `mvn -B -ntp verify`（MySQL 8.4 Testcontainers） | **30 / 30 PASS，BUILD SUCCESS**，含新增 `CatalogReleaseTest` / `CatalogSearchTest` 用例 |
| 导入器只读校验 | `python3 tools/catalog-release/import_catalog.py`（无 `--stage`） | PASS，`expectedRestaurants=99`、`expectedOffers=9910`、`rulesVersion=allergens:1.4.0` |
| 盲标默认拒收 | `python3 services/enrichment/eval_gold_set.py` | 退出码 **2**，`Blind acceptance rejected: 0/300 ...` |
| **未运行** | `run_pipeline.py`（会改写实库）、`eval_gold_set.py --allow-self-check`（会覆盖 `gold_eval_report.json`）、`services/annotation/verify_db.py` | 为保持只读未执行，文档中的 48/48 与 10/10 未独立复现 |
| 迁移失败场景 | 云端用合成库，在 V4 库写入非法 `price_condition` 后调用 V5 迁移 | 复现非原子问题，见 P1-4 |

### 实库数字核对

文档（`data-mining-v5-spec-neon.md` §2、§3.2 与 README）中的下列数字全部与实库一致：

- `mining_run` 最新批次 `run_v5_20261213_e46694cb`，`v5.0.0-neon`，`allergens:1.4.0|cuisines:1.0.0`，`llm_calls_made = 0`
- `item_attribute_evidence` 44,278；`dish_filter_facets` 9,095；`has_conflict = 1` 共 54
- `allergen_fish` 761 / 587，`allergen_crustacea` 658 / 393，`allergen_mollusc` 343 / 297，`CONFIRMED_ABSENT` 均为 0
- `protein_seafood` 阳性且三类海鲜过敏原全 `UNKNOWN`：0
- `price_condition`：STANDARD 8,146，UNKNOWN 1,611（145 OBSCURED + 1,446 UNPRICED + 20 ZERO_REQUIRES_OPTIONS，全部非 VALID），GUEST 107，MEMBER_ONLY 84，TIME_WINDOW 4（Zhou Mum 全部 4 个 4pm 规格），PROMO 1（Lucky Oden `优惠价 $7.9`）
- `schema_migrations` 含 V4 `59d3f139…` 与 V5 `6fc1ea5f…`；实库 `prices` 已是 `DEFAULT 'UNKNOWN'` + CHECK；`facet_verification` 0 行；`has_human_verified` 全库 0
- 提案原检索（名称含 sashimi / salmon / tuna / fish 且 `allergen_fish` 非阳性）现为 14 行，与 spec 所述 14 行（6 小龙虾、5 Satay Shellfish、1 Vegan Fish、2 鱼香）逐条吻合

---

## 1. 逐项验收

### P0-A 鱼类 / 海鲜过敏原漏标：**部分闭环**

已完成，且实现符合提案：

1. 词典 1.4.0 补齐提案点名的全部词（含 `sashimi|chirashi|nigiri` 进 `allergen_fish.likely`，以及连写复数、日文鱼名、繁体词），`inari/kappa/avocado/cucumber nigiri`、`鱼香/魚香`、`Vegan Fish` 反模式仍有效。
2. `reduce.py` 增加了提案要求的兜底（`protein_seafood` 阳性且三列全 UNKNOWN 时三列置 LIKELY），与 `guard_unspecified_seafood` 形成双层防护。
3. `test_live_db_invariants.py` 增加了提案要求的不变量，实库通过。
4. 提案列出的 35 / 29 个规格全部转为阳性。

**仍未闭环**：同一类漏标在实库中还有约 26 个规格（`allergen_fish / crustacea / mollusc` 三列都不是阳性），用户按 `EXCLUDE_PRESENT` 排除时仍会看到它们。按根因分四组：

| 组 | 规格（实库） | 根因 | 级别 |
| --- | --- | --- | :---: |
| A1 漏复数 | `Salt and Pepper Squids`（描述 "floured squids"），三列与 `protein_seafood` 全 UNKNOWN | 词典只有 `\bsquid\b`，`squids` 不匹配。`crabs`、`lobsters`、`shrimps`、`octopuses`、`calamaris` 同理（本库暂只命中 squids） | **P0** |
| A2 逻辑缺陷 1 | `Tom Yum Fried Rice` 的 `BEEF / CHICKEN / CRISPY_PORK_BELLY / DUCK` 四个规格 | `tier2.py` 过敏原分支是 `if 规格确认 / elif 菜名确认 / elif 描述确认 / else 可能` 的单链。描述含 "Seafood (prawns, squid…)" 命中"描述确认"分支，又因"非海鲜规格 + 海鲜选项说明"被正确跳过，但跳过后**不会再落到 `else` 的 `tom yum` 可能规则**。冬阴功酱通常含虾酱与鱼露 | **P0** |
| A2 逻辑缺陷 2 | `CURRY LAKSA [VEGETABLES_NOT_VEGETARIAN]`、`XN02 VEGETABLES NOT VEGETARIAN`（Curry Laksa Vegetables (Not Vegetarian)） | `is_veg_variant` 用 `\bvegetable\b` 判断，没有识别 "Not Vegetarian" 否定，于是跳过了 laksa 的鱼 / 甲壳可能规则。菜单特意写 "Not Vegetarian" 往往正是因为汤底含虾酱 | **P0** |
| A2 逻辑缺陷 3 | `CURRY LAKSA [REGULAR]` | Tier 1 从 OCR 得到 `cert_vegetarian = CONFIRMED_PRESENT`（`lbl_veg`），Tier 2 因此跳过海鲜可能规则；随后 Guard 因 chicken 把该认证翻成 ABSENT 并标冲突，但被跳过的海鲜风险没有补回 | P1 |
| A3 蟹柳卷 | `California Roll`（60b65b13，描述 "Nine pieces."）、`California Sushi Roll`、`T-California Hand Roll` | 同名另一家（描述写了 crab stick）已正确标注，说明规则依赖描述。California roll 的定义成分就是蟹柳（鱼糜） | P1 |
| A4 无鱼名寿司 | `Volcano Roll` ×2、`Volcano Maki`、`T-Cheesy Volcano`、`Dragon roll`、`Hawaii Roll`、`Philadelphia Sushi Roll`、`Tiger Sushi Roll`、`mix roll`、`B mixed roll`、`A mixed sushi & roll`、`KARAAGE / SUSHI` | 新增的 likely 只覆盖 `assorted sushi` 与 `sushi platter/set/combo/box`，没覆盖 `mixed sushi/roll` 和常见的含鱼招牌卷名 | P1 |
| A5 高汤复合词 | `Agedashi Tofu`（eddf8cbb）、`Dashimaki tamago` | `\bdashi\b` 不匹配 `agedashi` / `dashimaki`，日式高汤通常含柴鱼 | P1 |

另外，回归测试的覆盖方式重复了 P0-B 的问题：`test_v5_p0_fixes.py` 的 27 个参数化用例和实库不变量的 LIKE 列表，基本都是**已经发现的漏标菜名**。上表这些没被发现，说明测试只能防回退，不能证明召回。

### P0-B 金标集不独立：**闭环**（人工盲标本身仍待执行）

- 采样不含预测列，元数据（`annotator`、带时区 `annotated_at`、`guideline_version`、`blind is True`）校验到位，顶层出现 `protein_*` / `allergen_*` / `cert_*` / `pred_*` 等任何列都会被拒绝。
- CLI 默认 `require_blind=True`，历史文件实测退出码 2；`--allow-self-check` 输出固定标 `SELF_CHECK_ONLY` / `自检一致率` / `REJECTED`，且不含 precision / recall 键（有单测）。
- README 与 V4 规范的 95.36% / 96.92% 已统一改称"自检一致率"。
- 遗留问题见 P1-1、P2-4。

### P0-C `has_human_verified` 粒度：**闭环**

- Java `CatalogMapper.xml` 在 STRICT（以及推荐）模式下只认 `facet_verification` 中同一 `release_id / dish_id / variant_key / attr_key` 的 `CONFIRMED_ABSENT`，饮食认证只认 `CONFIRMED_PRESENT`，不读 `has_human_verified`。
- 新增的 `strictAllergenModeRejectsAutoConfirmedAbsentWhenOnlyProteinIsVerified` 正是提案描述的越权路径：payload 里放 AUTO 的 `allergen_peanut = CONFIRMED_ABSENT`，只核实 `protein_chicken`，STRICT 返回空且 `emptyReason = STRICT_NO_VERIFIED_DATA`；核实为 PRESENT 仍为空；只有核实为 ABSENT 才放行。已在 MySQL 8.4 上实跑通过。
- `ReleaseService.verify` 会校验 `attr_key` / `verified_value` 合法性，并要求目标规格存在于该 release。
- 与提案 §2.4 的设计差异见 P1-3。

### P0-D `price_condition` 默认值：**闭环**（有一个导出件残留，见 P1-2）

- MySQL：Flyway `V5__catalog_releases.sql`（Astra `70dc318`，早于 Neon）已设 `DEFAULT 'UNKNOWN'` 与 `chk_prices_condition`；之前"main 上的 V5 已改默认值并有 `facet_verification`"的说法属实。新 Java 测试在 MySQL 8.4 上验证了默认值与 CHECK。
- SQLite：V5 迁移重建 `prices`，实库已生效。
- Phase 0：非 VALID 全部归 UNKNOWN，4pm 规格归 TIME_WINDOW，`优惠价` 归 PROMO，上游受限条件不会被覆盖回 STANDARD。
- 导入器：`normalize_condition()` 空值转 UNKNOWN、非法值报错、非 VALID 的 STANDARD 降级、TIME_WINDOW 只有能映射到 `BEFORE_4PM` / `AFTER_4PM` 才进预算。Java `Offer.eligibleFrom/Until` 对 UNKNOWN、MEMBER_ONLY、PROMO、TIME_WINDOW 返回 null，预算 SQL 因此排除它们。
- 提案 P1 中 "Before 4pm 午市价" 与 "GUEST 并入预算" 两项也顺带在 Java 侧落地（BEFORE_4PM 0–960、AFTER_4PM 960–1440，GUEST 全天）。

---

## 2. 问题清单与修复建议

### P0（目录发布前修复）

**P0-1 海鲜复数漏词。** 在 `allergens_and_proteins.yaml` 的 `protein_seafood.present`、`allergen_crustacea.confirmed`、`allergen_mollusc.confirmed` 中统一改为可选复数：`squids?`、`calamar(i|is)`、`octopus(es)?`、`crabs?`、`lobsters?`、`shrimps?`、`prawns?`、`cuttlefish(es)?`、`scallops?`、`eels?` 等。加一条单测：把词典里每个单数词自动加 `s` 后仍须命中。

**P0-2 `tier2.py` 跳过后不回落。** 描述确认分支因"非海鲜规格 + 海鲜选项说明"或素规格被跳过时，应继续执行 likely 分支（把 `elif d_clean and …` 改成先算 `desc_confirmed_allowed`，不允许时落到 likely）。回归用例：`Tom Yum Fried Rice [BEEF]`（描述含 `Seafood (prawns, squid…)`）须为 `allergen_fish` / `allergen_crustacea = LIKELY_PRESENT`。

**P0-3 "Not Vegetarian" 否定。** `is_veg_variant` 在匹配前先剔除 `not\s+veg(etarian|an)?`、`non[- ]?veg`、`非素`；回归用例：`CURRY LAKSA [VEGETABLES_NOT_VEGETARIAN]` 须为甲壳 / 鱼 LIKELY。

三项修完后重跑管线，并新增一项实库不变量：名称或描述命中 `laksa|tom yum|冬阴功|叻沙|california roll` 的非素规格，`allergen_fish` 或 `allergen_crustacea` 至少一项为阳性。

### P1（建议本迭代内修复）

**P1-1 `acceptance_passed = True` 不看指标。** `BLIND_REVIEW_DECLARED` 分支无条件返回 `acceptance_passed: True`，没有检查 spec §5 的门槛（蛋白 Precision ≥ 95%、过敏原 Recall ≥ 85%），也和 `independence_verified = False` 矛盾。建议改为 `acceptance_status = "PENDING_INDEPENDENCE_AUDIT"`、`acceptance_passed = None`，另给 `thresholds_met: {protein_precision: bool, allergen_recall: bool}`；只有独立性审核通过且阈值满足时才算通过。

**P1-2 MySQL 导出件仍是 V4 语义。** `reduce.export_all_v4_artifacts` 生成的 `large_lunch_annotated_mysql.sql` 由 V3 + V4 DDL 拼接，实测第 256 行仍是 `price_condition … DEFAULT 'STANDARD'`，没有 CHECK，也没有 `facet_verification`。现有行都带显式值，不影响已有数据；但如果有人把这个 dump 当作独立 MySQL 库使用，P0-D 会在新插入时复现。建议导出时追加 V5 的 `ALTER … SET DEFAULT 'UNKNOWN'` + CHECK，或在文件头注明"仅数据，不可作为 schema 来源，schema 以 Flyway 为准"，并让 `verify_db.py` 校验该默认值。

**P1-3 核实记录按 release 隔离，换版即清零。** 提案 §2.4 的设计是核实结果独立于挖掘 release、换 release 时按 `(dish_id, variant_key)` 继承。现在 `facet_verification` 主键含 `release_id`，`verify()` 只允许写当前锁定的 release，发布新 release 时没有继承逻辑，`release_id` 又是内容哈希，所以每次重跑规则后人工核实都会全部失效。方向是安全的（STRICT 变空），但会让 STRICT 长期不可用。建议发布时按 `(dish_id, variant_key, attr_key)` 继承上一版核实，同时比较该规格的菜名、描述、规格标签哈希，变化则作废并进复核队列。这是产品与运营决策，需要你确认。

**P1-4 SQLite V5 迁移不是原子的。** Python `sqlite3` 默认不会在 DDL 前隐式 BEGIN，`with conn:` 只包住了 INSERT。合成复现：V4 库有一行非法 `price_condition` 时调用 V5，CHECK 报错后旧 `prices` 还在，但 `v_strict_budget_candidates` 和 `v_price_comparison_dinein_vs_delivery` 已被删除，`facet_verification` 与 `prices_v5_new` 残留；修正数据后重试能成功，但因为 `existing_views` 已不含比较视图，**该视图永久丢失**。建议在函数开头显式 `conn.execute("BEGIN")`（或 Python 3.12+ 用 `autocommit=False`），把所有 DDL 放进同一事务，并把"需重建的视图集合"写死，不依赖当前状态。补一项失败回滚单测。

**P1-5 OCR 素食标签压制海鲜风险。** 即上表 A2 缺陷 3。Tier 2 用 `has_explicit_vegan_or_veg_label` 跳过动物过敏原 likely 规则，但该标签后来可能被 Guard 判为冲突并翻转。建议 Guard 翻转素食认证后补发被跳过的 likely 证据；或者 Tier 2 只在规格自身没有任何肉类命中时才因素食标签跳过。

**P1-6 A3 / A4 / A5 词典扩充。** `california\s+(sushi\s+)?roll|hand\s+roll.*california` → fish CONFIRMED（鱼糜）+ crustacea LIKELY；`mix(ed)?\s+(sushi|roll)`、`volcano|dragon|hawaii|philadelphia|rainbow|spider`（限 `SUSHI_SASHIMI` 菜型）→ fish LIKELY；`\w*dashi\w*` → fish LIKELY（`dashi` 屏蔽表里加 "kombu dashi" / "vegan dashi"）。这些是启发式，误报代价只是少显示几道菜，方向安全。

**P1-7 召回测试应独立于已知漏标。** 建议从实库按 `dish_type ∈ {SUSHI_SASHIMI, NOODLES, SOUP_STEW}` 且菜系 ∈ {JAPANESE, THAI, MALAYSIAN} 再随机抽 100 条做海鲜盲标，作为盲标的第一批高风险分层（提案 P0-B 修复第 3 点）。

### P2（文档与卫生）

**P2-1 spec 引用了仓库中不存在的提交。** `data-mining-v5-spec-neon.md` §1.1、§1.2 中的 `4762974`、`e74f8f9`、`540f114` 在本仓库 `git cat-file` 均无效；V5 前的 main 实际是 `854395a`，MySQL V5 来自 `70dc318`。建议改为真实哈希。

**P2-2 "彻底移除隐式 STANDARD" 措辞过强。** `classify_price_condition` 对所有 VALID 且渠道为 UBER_EATS / GOOGLE_MAPS、无线索的行仍返回 STANDARD；而全库只有这两个渠道，所以白名单检查实际不起作用。这个行为本身合理（菜单公开价即标准价），但 spec §2.4 与 docstring 应写成"VALID 且无受限线索时推定为 STANDARD"，不要写成"仅在显式证据下"。

**P2-3 GUEST 口径前后不一。** spec §6.1 写 Java 让 GUEST 全天进预算，§8 又写"GUEST 当前仍保守排除，待产品确认"；SQLite `v_strict_budget_candidates` 与门店预算档确实排除 GUEST，Java 搜索却放行。结果是 Sundeck 的预算档显示 UNKNOWN，但按预算搜索能搜到它。建议在 spec 中明确一个口径（我仍建议 GUEST 视为公开价并进入预算档），并让两侧一致。

**P2-4 金标评估没有绑定批次。** `evaluate_gold_file` 对比的是当前 `dish_filter_facets`，报告里没有 `mining_run_id` / `rules_version`。管线重跑后同一金标会得到不同指标。建议报告写入批次号，盲标工作表记录采样时的 `mining_run_id`，不一致时告警。

**P2-5 `v_strict_budget_candidates` 仍缺 7 个过敏原列。** 视图只暴露 peanut / tree_nut / milk / egg / gluten，没有 fish / crustacea / mollusc / soy / sesame / wheat / lupin，同时暴露了 `has_human_verified`。这是 V4 遗留（提案 P2 已提），V5 重建视图时没有处理。名字里的 "strict" 也容易让人误以为可用于 STRICT。建议改名为 `v_budget_candidates`，去掉 `has_human_verified`，补齐 12 项过敏原，或在 DDL 注释写明"仅供离线分析"。

**P2-6 SQLite `facet_verification` 与 `strict_filter.py` 没有写入方。** 全仓库只有 Java 写 MySQL 的核实表；SQLite 侧为空表，`dish_filter_facets` 也没有 `release_id`，所以 `strict_filter_variants` 传任何 release 都只按核实表过滤当前规格，旧 release 的核实可能套在已变化的规格上。目前 0 行，没有实际风险。建议在模块文档写明"仅为离线参考实现，权威来源是 MySQL"，或者直接删除，避免两处真相源。

**P2-7 测试卫生。** `CatalogSearchTest` 新用例用 `INSERT IGNORE` 插入的 `v5-rest` / `v5-dish` 没有清理（类级 `@Sql` 只重置 demo 数据）；测试菜名 "Steak" 用了 `CURRY` 菜型。不影响结果。

---

## 3. 结论

**REQUEST_CHANGES。**

- P0-B、P0-C、P0-D 按提案要求闭环，双端测试真实可跑（Python 128 项、Java 30 项都由我独立跑通），文档数字与实库一致。
- P0-A 的修复做对了，但修法是"补已知漏标的词"，同一类漏标还有约 26 个规格。其中 P0-1..P0-3 是确定性缺陷（复数正则、Tier 2 分支不回落、"Not Vegetarian" 被当作素规格），改动量小，应在任何真实目录 release 发布前修掉并重跑管线。
- 修完 P0-1..P0-3 并补对应回归与实库不变量后，我会改为 APPROVE；P1 项可以单独跟进，其中 P1-3（核实是否跨 release 继承）需要你拍板。
