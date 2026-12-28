审阅结论：需修改（CR）
审阅的提交：d4edc0b758f98cfccc10f49a5e22a2389dedfc8c

## 一、复查概述

- **复查对象**：`kurin0u0/Large-Lunch-Model` PR #13（分支 `docs/github-native-workflow-opus`，风险等级：高风险（权限 / 密钥），契约单）。本轮审阅提交 `d4edc0b758f98cfccc10f49a5e22a2389dedfc8c`，上一轮（第五轮）审阅提交 `325db4eff06d5e56506289d3f61aaab1c5a3f1ea`，基线 `origin/main` `c72450be0b9b67fbfc0ef5c8c81395285f41df61`。
- **变更规模**：本轮增量 `325db4e..d4edc0b` 包含 2 个提交：`5538f02` 存档第五轮两份复查原文并在 `docs/README.md` 加链接（3 个文件，+886/−1）；`d4edc0b` 按复查意见修改（15 个文件，+280/−133）。整个 PR 相对基线 31 个文件，+5513/−37，共 10 个提交。
- **总体评价**：上一轮（第五轮）我方提出的全部 3 条 P3 建议（`R5-1` 到 `R5-3`）均**已解决**。第六版围绕可信副本、`merge_check.py` 认运行、按等待时间排队与单 PR 成本硬上限、统一限流表、写前版本校验与多结果一致性、PR 标题关闭关键字、`check_settings.py --scope` 分范围验收与退出码优先级、以及探针权限恢复和异常收尾，做了大幅补强，跨文档同步完整（229 条 TDD 用例全部唯一、零断链、无缺失引用）。
- **本轮结论**：在第六版新增设计中发现了 **2 条 P2 级契约缺口**（`R6-1`、`R6-2`）和 **2 条不阻塞批准的 P3 建议**（`R6-3`、`R6-4`）。其中 `R6-1` 涉及 `merge_check.py` 无时间边界分页查询 `<main>` 上全部运行会触及 GitHub 1,000 条分页上限并导致合并核对死锁或截断，`R6-2` 涉及看板同步“连着两次因额度停下由摘要提示 Owner”与无状态设计及 API 第 3 节脱节。按结论规则，存在未闭环的 P2 问题，本轮结论为**需修改（CR）**。

---

## 二、上一轮意见的逐条核对表

以下均直接对照 `d4edc0b` 上的实际文件内容核实（不以处理记录的说法为准），编号沿用第五轮复查报告：

| 编号 | 原级别 | 上一轮问题摘要 | 复查状态 | 依据（`d4edc0b` 文件:行号） |
| --- | --- | --- | --- | --- |
| R5-1 | P3 | `merge_check.py` 查未完成运行只列了 `queued` 和 `in_progress`，漏掉 `requested`、`waiting`、`pending`；未显式写明按 `path` 识别 `review-gate.yml` | **已解决** | `docs/github-native-workflow/api-opus.md:224-225,231` 与 `docs/github-native-workflow/lld-opus.md:411-413` 改为列 `review-gate.yml` 的运行且不按 `status` 过滤，凡 `status != completed`（显式包含 `requested`、`queued`、`pending`、`waiting`、`in_progress`）均判“等一下”，并写明工作流按 `path == ".github/workflows/review-gate.yml"` 识别、不看显示名；`docs/github-native-workflow/tdd-opus.md:125-126`（M-7、M-8）同步覆盖。 |
| R5-2 | P3 | `api-opus.md` 第 2 节 `GET /rate_limit` 未说明 gate App 开头这份额度从哪里读 | **已解决** | `docs/github-native-workflow/api-opus.md:28` 与 `docs/github-native-workflow/lld-opus.md:314` 明确运行开始时用 `GITHUB_TOKEN` 和 gate App 读写结果用的令牌各调一次 `GET /rate_limit`（不占主要额度，同一安装换出的令牌共用额度），对应 `docs/github-native-workflow/tdd-opus.md:97`（G-82）。 |
| R5-3 | P3 | LLD 7.3 第 1 步先核对 gate App 再核对 `main` 版本，旧运行可能临时把打开 PR 标成 `error`；`external_id` 的 `read` 格式未定 | **已解决** | `docs/github-native-workflow/lld-opus.md:290-292` 将第 1 步调整为先核对 `main` 版本（不一致则不写任何结果直接失败退出），再核对 gate App；`docs/github-native-workflow/lld-opus.md:366`、`docs/github-native-workflow/api-opus.md:44` 与 `docs/github-native-workflow/tdd-opus.md:95,104`（G-80、G-89）明确 `read` 统一序列化为 `YYYY-MM-DDTHH:MM:SSZ`。 |

---

## 三、对处理记录里几处偏离的判断

`docs/github-native-workflow/review-resolution-opus.md:253` 记录了第五轮修改中 5 处未照审阅建议原写法做的偏离，逐处判断如下：

1. **偏离 1（对应 `astra-R5-02`，`review-resolution-opus.md:253,278`）**：被取消（`cancelled`）的运行不一律算失败；仅排队时被顶掉（job 从未开始，字段认法以 E-16 实测为准）且它之后建的运行里有成功跑完的（`skipped` 不算）才不算没成功，job 开始过或之后无成功运行的仍算没成功。
   - **判断**：**可接受**。
   - **理由**：在 `concurrency` 固定单组、`cancel-in-progress: false` 的设计下，事件密集时排队中的旧运行被新运行顶掉是常态，若一律拒合并会造成频繁误拦；契约同时要求“job 从未开始”和“后续已有成功跑完的完整运行”两个条件都成立，既排除了中途被取消写半截的风险，也确保触发它的状态变化已被后续完整成功运行覆盖。（同秒并列排序的细化见 `R6-3`；列出全部运行本身的分页上限问题见 `R6-1`。）

2. **偏离 2（对应 `astra-R5-04`，`review-resolution-opus.md:253,280`）**：单个 PR 的成本不靠“连着失败交 Owner”，而是为文件（`>3,000` 不读）、提交（`>250` 不读）、Review（`>300` 判不过）和候选原稿提交（最多 3 条、每条只读第 1 页）设硬上限，把单 PR 三轮 REST 压到约 120 次以内，确保额度恢复后必能算完排在最前面的 PR；看板不做续算，改以容量前提（打开的 Issue 不超过 2,000 张、卡不超过 5,000 张）边界并删掉“最晚补上”承诺。
   - **判断**：**主体设计可接受，但看板“连着两次因额度停下由摘要提示”一处不可直接落地（定级 P2，见 `R6-2`）**。
   - **理由**：审阅位检查侧用硬上限封顶单 PR 请求数（三轮最多 118–124 次 REST，远低于恢复后留出 200 余量的 800 次可用额度），配合按等待时间（`read`）排序，确实消除了此前同档按编号循环导致的饥饿与单 PR 无限耗尽预算问题；看板侧本仓库当前打开的 Issue 不到 20 张，给出明确的容量前提并撤回无条件兜底承诺是务实的。但 LLD 4.2（`lld-opus.md:172`）与 TDD B-37（`tdd-opus.md:243`）顺带加入了“连着两次运行都因为额度停下，摘要提示 Owner 处理”，与 `lld-opus.md:171`“不保存进度”及 `api-opus.md` 第 3 节无历史运行查询接口冲突，详见 `R6-2`。

3. **偏离 3（对应 `astra-R5-06`，`review-resolution-opus.md:253,282`）**：不是每次写结果前都重新列现有检查，只在开头列失败过、或新建（`POST`）没收到回应时重新列，依据是“同一时间只有一个运行，只有 gate App 写”。
   - **判断**：**可接受**。
   - **理由**：`review-gate.yml` 单 job 串行执行，gate App 私钥仅在 `review-gate` 环境里，无正常并发写入源；开头已用 `filter=all` 全量列出，列失败时在写前强制重列且再失败则不写并标运行失败（G-91），`POST` 无回应先重列查本次 `run` 编号再决定是否补建（G-93），历史重复检查在下一次运行统一更新成一致内容（G-92），`merge_check.py` 也校验多条结果必须内容一致（M-25）。省去正常路径的写前重列能避免 gate App 额度翻倍消耗且不损失正确性。

4. **偏离 4（对应 `astra-R5-07`，`review-resolution-opus.md:253,283`）**：不改用 GitHub 默认的合并提交标题，保留 `merge: … (#n)-<后缀>` 约定，改为由 `review-gate` 查 PR 标题、`check_settings.py` 核对 `merge_commit_title=MERGE_MESSAGE` 与 `merge_commit_message=PR_TITLE`、合并人按规则填写合并提交并事后核对关掉的单。
   - **判断**：**可接受**。
   - **理由**：本仓库规则 2 要求包括合并提交在内的每条提交标题以模型后缀结尾，改用 GitHub 默认标题会破坏仓库提交命名规范；把 PR 标题纳入关闭关键字检查并由 `check_settings.py` 锁定默认合并提交配置，能堵住合并框预填正文带入未核对关闭关键字的路径，同时各文档也诚实写清了“合并提交是合并时才写的，检查看不到，靠合并人核对及事后检查关单”，边界清晰。

5. **偏离 5（对应 `astra-R5-03`，`review-resolution-opus.md:253,279`）**：改动超过 3,000 个文件时不读文件列表（直接按改到高风险路径算），候选原稿提交改为每条只读第一页、超过 3 个文件或还有下一页就判非原稿，废弃旧的“读到 3,000 个文件”规则。
   - **判断**：**可接受**。
   - **理由**：`changed_files > 3,000` 时无论读不读文件列表都已判定触及 `high_risk_paths`，直接跳过读取可省下每轮 30 次无效 REST 请求，同时与 `changed_files <= 3,000` 严格校验实读数形成清晰无死角的边界；契约单最多登记 3 个原稿文件，真正的原稿提交不可能超过 3 个文件，只读第一页并 fail-closed 既消除了旧截断漏洞，又将每次候选提交读取成本锁定为 1 次 REST。（注：若某契约单同时有 DeepSeek 接手并产生多条非作者非合并提交，总候选提交超 3 条会使同单其他角色的原稿例外一并失效，但属 fail-closed 安全保守行为，可通过压缩提交或 Owner 指定审阅位解决，不构成缺陷。）

---

## 四、本轮新发现的问题

### R6-1 [P2] `merge_check.py` 无时间范围地全量分页拉取 `<main>` 上全部运行，主干静默约 15–21 天后会撞上 GitHub 1,000 条分页上限并导致合并核对死锁或截断

- **位置**：`docs/github-native-workflow/api-opus.md:218,225,232`、`docs/github-native-workflow/lld-opus.md:266,334,412-415,421`、`docs/github-native-workflow/tdd-opus.md:138`（M-20）
- **问题**：
  1. `review-gate.yml` 按 `schedule: 7,37 * * * *` 每 30 分钟自动在 `main` 上跑一次（`lld-opus.md:266`），仅定时任务每天就在同一个 `<main 的提交>` 上产生 **48 次**运行，叠加 PR/Review/Issue 事件与手动运行，只要 `main` 连续约 **15–21 天**没有合入新提交（个人/小团队项目间歇期完全常见，契约本身在 `lld-opus.md:334` 也考虑了 60 天无活动），同一 `<main 的提交>` 上的运行总数就会超过 **1,000 条**。
  2. GitHub REST API 的 `GET /repos/{owner}/{repo}/actions/workflows/{workflow_id}/runs` 存在 **1,000 条分页硬上限**（`per_page=100` 最多翻 10 页，第 11 页无法继续翻出结果，即使 `total_count > 1000`）。而 `api-opus.md:225` 与 `lld-opus.md:412` 要求对 `GET /repos/{repo}/actions/workflows/review-gate.yml/runs?head_sha=<main 的提交>`“逐页读完 / 读到最后一页”，且 `api-opus.md:232`、`lld-opus.md:421` 规定“任何一个请求报错、分页读不全，都输出‘不能合并：读失败’”：
     - 若实现以 `读到的条数 < total_count` 判“分页读不全”，超过 1,000 条后 **`merge_check.py` 会永久报“不能合并：读失败”**，而推进 `main` 又必须先合并 PR，形成合并死锁；
     - 若实现停在第 10 页不报错，则会静默截断 1,000 条以外的历史运行，导致 M-20（“R 以前的运行在 R 以后被 Re-run”）对更早的历史运行失效。
  3. 即便尚未达到 1,000 条（例如 `main` 10 天未合入，约 500 条运行占 5 页），每次调用 `merge_check.py` 的请求数也会膨胀到 12–17+ 次，超出 `api-opus.md:218` 估算的“一般 8 到 10 次”，连续核对几次就会耗尽匿名 60 次/小时额度。
- **建议**：
  1. 将 `merge_check.py` 对运行的查询改为带时间范围的有界查询：用 `created=>=<R.created_at 减缓冲（如前 1 天或当天）>` 拉取 R 及之后创建的全部运行（通常仅 1 页），避免无界翻读数周前的历史定时运行。
  2. 对“存在未完成运行”的检查，明确用 `created=>=<当前时间前 2 天>`（GitHub Actions 排队/运行超期会被平台终止）或针对未完成状态查询覆盖。
  3. 对 M-20“R 之前的旧运行在 R 之后被 Re-run”：明确核对窗口（或说明因 GitHub 1,000 条上限只能检查最近窗口内/前 N 条；且任何旧运行若在 `current_main` 上被 Re-run 并写出结果，其 `external_id.run` 不在 `created >= R.created_at` 集合内，已会被 M-19 拦下，若仍在跑也会被未完成运行检查拦下），并在 `api-opus.md:225`、`lld-opus.md:412-415` 和 TDD 中写明单次查询命中 1,000 条上限时的确定行为，避免死锁。

### R6-2 [P2] 看板同步“连着两次运行都因为额度停下”缺少数据来源，与“不保存进度”及 API 第 3 节脱节

- **位置**：`docs/github-native-workflow/lld-opus.md:148,171-172`、`docs/github-native-workflow/api-opus.md:85-90`、`docs/github-native-workflow/tdd-opus.md:243`（B-37）
- **问题**：
  - `lld-opus.md:172` 写明：“超出前提，或者**连着两次运行都因为额度停下**，摘要提示 Owner 处理（关掉不用的 Issue，或者先手动拖卡），这时不保证没挪的卡会自动补上。”
  - `tdd-opus.md:243`（B-37）也将“另测连着两次运行都因为额度停下”列为 `board_sync.py` 的单元测试场景，期望“摘要提示 Owner 处理，运行标成失败；不承诺下一次自动补上”。
  - 然而 `lld-opus.md:171` 明确规定看板同步“不保存进度，下一次运行照样从头全量核对”，`api-opus.md:85-90` 列出的看板同步全部接口仅有 5 个 GraphQL 查询和 2 个看板变更接口，没有任何读取历史工作流运行或上次停机原因的接口或存储机制（`lld-opus.md:148` 给 `board-sync.yml` 的权限也只有 `contents/pull-requests/issues: read`）。因此 `board_sync.py` 在单次运行内根本无从判断上一次运行是否也因额度停下，B-37 的这一分支无法照契约实现。
- **建议**：二选一收口：
  - **推荐（保持无状态）**：在 `lld-opus.md:172` 与 B-37 中明确，**单次**运行超出容量前提（打开的 Issue 超过 2,000 张或看板卡超过 5,000 张）或因额度停下时，摘要即提示原因、标成失败并说明若超出前提则不保证自动补上；“连续两次运行都因额度失败时由 Owner 介入处理”写为 Owner 巡检/排障动作，不再要求无状态的 `board_sync.py` 自行判断前一次失败原因并写入单测 B-37。
  - 若确实要由脚本自动识别连续两次因额度停下，需在 `api-opus.md` 第 3 节补齐读取 `board-sync.yml` 上一次运行结果/状态的接口（及判断“上次是因额度停下而非其他错误”的依据），再对应更新 B-37。

### R6-3 [P3] `merge_check.py` 同秒运行排序、限流表 GraphQL `429` 及重复检查排序的边界可进一步写明确

- **位置**：`docs/github-native-workflow/lld-opus.md:301,414`、`docs/github-native-workflow/api-opus.md:51`
- **问题**：
  1. `lld-opus.md:414` 判定被取消（`cancelled`）的运行是否有“它以后建的运行里有成功跑完的”时，GitHub 的 `created_at` 只精确到秒。若 `R`（已成功）与被手动取消的运行 `C` 创建在同一秒内，`created_at >= C.created_at` 会把更早的 `R` 误当成 `C` 之后建的成功运行而放过 `C`。
  2. `api-opus.md:51` 的限流表中，REST 次级限流列了 `403` 或 `429`，而 GraphQL 次级限流仅列了 `200` 或 `403`，未顺手覆盖 `429`。
  3. `lld-opus.md:301` 按现有结果里的 `read` 排序，未注明若某 head 恰好存在多条历史重复的 `review-gate`（G-92/G-93）且 `external_id` 不同时，排序应取最早的 `read` 还是视作“没有一致结果”。
- **建议**：
  1. 在 `lld-opus.md:414` 约定比较运行先后时按 `(created_at, id)` 严格大于（即同秒按运行 `id` 递增排先后）。
  2. 在 `api-opus.md:51` 的 GraphQL 次级限流中一并纳入 `429`（`200`、`403` 或 `429`）。
  3. 在 `lld-opus.md:301` 补注一句：同一 head 有多条本 App 检查且 `external_id` 不一致时，取最早的 `read`（或归入“没有一致结果”统一重写）。

### R6-4 [P3] 三处旧表述尚未与第六版“可信副本”统一措辞

- **位置**：`docs/github-native-workflow/spec-opus.md:18`、`CONTRIBUTING.md:130`、`docs/adr/0024-role-github-apps-and-native-review-opus.md:18`
- **问题**：第六版已在 LLD 第 5 节、7.7、HLD、AC-15、ADR 0026、流程 6.3 第 9 步、`CONTRIBUTING.md:84`、PR 模板和 Agent 规则中统一为“从可信副本（启动前用 `git` 核对与 GitHub 上的 `main` 一致的独立干净 clone）运行”，但以下三处仍保留了第五版或更早的措辞：
  - `docs/github-native-workflow/spec-opus.md:18`：“再从一个干净的 `main` 副本跑只读的核对脚本”；
  - `CONTRIBUTING.md:130`：“提交 Review 的脚本只从干净的 `main` 副本运行。”（同文件第 84 行已改为“可信副本”）；
  - `docs/adr/0024-role-github-apps-and-native-review-opus.md:18`：“只从和 `origin/main` 一致、没有任何改动的副本运行”（未同步启动前用 `git ls-remote` 核对可信副本的做法，仅描述了旧版的脚本自查口径）。
- **建议**：顺手将上述三处措辞统一为“从可信副本运行（启动前按 LLD 第 5 节用 `git` 核对）”，消除前后表述差异。

---

## 五、实际执行的检查

以下均在只读的 `<review-root>` 目录中执行，未改动、创建或删除仓库内任何文件：

1. **文档检查脚本**：
   - 命令：`cd <review-root> && python3 -B tools/docs/check_workflow_docs.py`
   - 退出码：`0`
   - 完整输出：
     ```text
     links: ok
       warning: found only from the repository root, broken on GitHub: docs/04-reviews/github-native-workflow-rereview-neon.md -> docs/adr/0026-credentials-only-in-reviewed-main-opus.md
     flow chart in prose: ok
     flow chart in diagrams: ok
     retired rules: ok
     templates: ok
     chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 125
     ```
2. **脚本语法与新增旧说法内存回归**：
   - 命令：`cd <review-root> && PYTHONPYCACHEPREFIX=<pycache-dir> python3 -B -m py_compile tools/docs/check_workflow_docs.py`
   - 退出码：`0`，无报错。
   - 使用 `python3 -B` 在进程内加载 `tools/docs/check_workflow_docs.py`，对本轮新增的 4 条 `RETIRED_PHRASES`（`tools/docs/check_workflow_docs.py:162-165`）在 5 份规则文件和 PR 模板上逐一注入测试，**24/24 全部正确拦截**。
3. **TDD 用例编号唯一性与跨文档引用核对**：
   - 使用 `python3 -B` 扫描 `docs/github-native-workflow/tdd-opus.md` 全部 **229** 条用例（`G`: 98、`M`: 25、`C`: 4、`R`: 18、`S`: 19、`B`: 37、`D`: 10、`E`: 18），全部唯一、无重复；核对全部 15 份本节点文档、ADR、流程文档、`CONTRIBUTING.md`、`AGENTS.md` 与 PR 模板中的用例引用，缺失数为 **0**。
4. **Git 范围、格式与工作区只读核对**：
   - `git rev-parse HEAD` 为 `d4edc0b758f98cfccc10f49a5e22a2389dedfc8c`；
   - `git diff --check c72450be0b9b67fbfc0ef5c8c81395285f41df61...d4edc0b758f98cfccc10f49a5e22a2389dedfc8c` 退出码 `0`，无空白或差异格式问题；
   - `git status --short` 无输出，工作区干净。

---

## 六、GitHub 平台可行性核对

本轮涉及的关键接口与限制对照 GitHub 官方公开文档（`docs.github.com`）核对如下：

| 项目 | 核对结果 | 依据 | 是否需 GitHub 实测 |
| --- | --- | --- | --- |
| **`GET /repos/{owner}/{repo}/actions/workflows/{workflow_id}/runs` 的分页上限与 `created` 过滤** | **存在 1,000 条硬上限（见 `R6-1`）** | `docs.github.com`（*REST API endpoints for workflow runs*）确认 `per_page` 最大 100、分页最多返回前 1,000 条记录（第 11 页无法翻出），支持 `created` 日期时间范围过滤与 `head_sha` 过滤。 | 否 |
| **`workflow_run` 触发的 `review-gate.yml` 在 REST API `runs` 列表里的 `head_sha` 字段值** | **未能核对官方文档，需实测** | `docs.github.com`（*Events that trigger workflows — `workflow_run`*）明确运行环境内 `GITHUB_SHA` 为默认分支最新提交，但 REST API 响应对象 `workflow_runs[].head_sha` 对 `pull_request` vs `push` 上游触发的 `workflow_run` 是否一律为默认分支提交，官方文档未作逐一承诺。 | **建议在审阅位检查单与 E-17 中录下真实 JSON 核对** |
| **Workflow run 未完成状态枚举** | **成立** | `docs.github.com`（*REST API endpoints for workflow runs*）确认除 `queued`、`in_progress` 外，Actions 还可设置 `requested`、`waiting`、`pending`。 | 是（E-16、E-17 录下 job 级并发下的真实状态） |
| **`GET /repos/{owner}/{repo}/commits/{ref}/check-runs` 的 `filter=all` 与 `app_id`** | **成立** | `docs.github.com`（*REST API endpoints for check runs*）确认支持 `filter=all`、`app_id` 与 `check_name` 联合过滤。 | 否 |
| **REST 与 GraphQL 主要/次级限流状态码与响应头** | **成立（GraphQL 侧可顺手补 `429`，见 `R6-3`）** | `docs.github.com`（*Rate limits for the REST API*、*Rate limits and query limits for the GraphQL API*）确认 REST 限流回 `403`/`429`，GraphQL 主要限流回 `200` 且 `x-ratelimit-remaining: 0`，次级限流回 `200`/`403`，无 `retry-after` 时至少退避 1 分钟。 | 否 |
| **仓库 `merge_commit_title` / `merge_commit_message` 字段** | **成立** | `docs.github.com`（*REST API endpoints for repositories — Get a repository*）确认返回 `MERGE_MESSAGE`、`PR_TITLE` 等枚举值。 | 否 |

— Gemini（-neon），审阅方一
