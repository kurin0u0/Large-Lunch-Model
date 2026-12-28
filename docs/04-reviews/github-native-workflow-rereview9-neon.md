审阅结论：批准
审阅的提交：b9f29af3d16b3457cdb86ec270b9555d040d54d0

## 一、复查概述

- **复查对象**：`kurin0u0/Large-Lunch-Model` PR #13（分支 `docs/github-native-workflow-opus`，风险等级：高风险（权限 / 密钥），契约单，对应需求 Issue #11）。本轮审阅提交 `b9f29af3d16b3457cdb86ec270b9555d040d54d0`，上一轮（第九轮）审阅提交 `0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5`，基线 `origin/main` `c72450be0b9b67fbfc0ef5c8c81395285f41df61`。
- **变更规模**：本轮增量 `0f5bd4c..b9f29af` 包含 2 个提交：`64ad0a1` 存档第九轮两份复查原文并在 `docs/README.md` 补链接（3 个文件，+1219/−1）；`b9f29af` 按复查意见修改形成第十版（10 个文件，+150/−68）。TDD 用例从 315 条增加到 **326** 条。整个 PR 相对基线共 39 个文件，+10740/−37，18 个提交。
- **总体评价**：上一轮（第九轮）我方提出的全部 3 条 P3 建议（`R9-1` 到 `R9-3`）均已**完全解决**；处理记录「第九轮复查」中未照审阅建议原写法落地的 5 处偏离均逻辑自洽、权衡合理且**可接受**。第十版围绕四处主要改动和几项细节收口落地扎实、跨文档同步完整：
  1. 完整判定的 `external_id` 引入 PR 元数据指纹 `meta`（标题、正文、草稿状态、排序后的标签名经规范化 JSON + UTF-8 + SHA-256 取前 32 位小写十六进制），合并前核对在单独读、PR 列表比对和最后复核三处形成闭环（且显式校验打开、非草稿、正好一个风险标签），彻底堵住结果算完后风险标签升级/标题后缀或正文变更却按旧结果放行的缺口；
  2. 最后复核补齐按相同条件再列一次运行，比对运行集合及每个运行的 `run_attempt`、`status`、`conclusion`、`updated_at`，非 R/非写结果运行发生任何变化一律保守输出“等一下”并以 2 退出，同时诚实写明非快照语义与最后一次列运行之后的空档；
  3. 明确区分“这次不够（分批）”“容量异常（满额度也做不完）”和“收尾不可靠”三种情况：列现有结果触及停止线后先对已列 head 按第 7 步收尾，使下一次运行能继续推进；按 `limit - 本次列结果开销 - 50` 精确定义单 head 容量异常（区分旧通过清得掉与清不掉两种处理及全仓暂停/恢复顺序）及全仓容量异常；
  4. 列现有结果报错的 head 在全部 head 列过一遍、算第一个停止线前重列一次（照看停止线并计入开销），仍失败记为“不知道”（不细算、第 7 步不写、算他 PR 停止线时不计、运行标败），中途重新分组换到未列 head 时先列再重算停止线。
  5. 合并前核对限流打印规则、非完整摘要逐项字段、全仓“全量重算 / 重算一遍 / 三个令牌”旧表述以及 `ac-opus.md`、`hld-opus.md`、`spec-opus.md`、ADR 0024–0026、流程文档、`CONTRIBUTING.md`、PR 模板、`CHANGELOG.md`、`README.md` 与文档检查脚本均保持一致。
- **本轮结论**：未发现新的 P0、P1 或 P2 问题；仅提出 **3 条不阻塞批准的 P3 建议**（`R10-1` 到 `R10-3`），供审阅位检查与合并前核对实现单落地时顺手补齐。按结论规则，本轮结论为**批准**。

---

## 二、上一轮意见的逐条核对表

以下均直接对照 `b9f29af` 上的实际文件内容核实（不以处理记录的说法为准），编号沿用第九轮复查报告：

| 编号 | 原级别 | 上一轮问题摘要 | 复查状态 | 依据（`b9f29af` 文件:行号） |
| --- | --- | --- | --- | --- |
| R9-1 | P3 | `submit_review.py` 的单元测试用例 `R-11` 未同步 LLD 第 5 节新增的“认副本”四行兜底校验，且漏 `git fetch origin main` 失败与 `C-7` 引用 | **已解决** | `docs/github-native-workflow/tdd-opus.md:247`（R-11）已补齐“脚本所在的目录不是固定路径、是建在固定路径上的 worktree、借用了别的仓库的 `commondir`，以及 `git fetch origin main` 失败”，明确都拒绝运行、不换令牌、不发请求，且引用已更新为 `C-1a 到 C-7`。 |
| R9-2 | P3 | `spec-opus.md`、`hld-opus.md` 与 `ADR 0026` 仍有三处沿用旧口径“把所有打开着的 PR 重算一遍 / 全量重算”，`spec-opus.md` 合并前核对未补最后复核 | **已解决** | `docs/github-native-workflow/spec-opus.md:18`、`docs/github-native-workflow/hld-opus.md:17,18,28,74`、`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:19,23,30` 已全部统一为“列出所有打开着的 PR，额度够就都重算，不够分批”/“定时任务从头重算”，且 `spec-opus.md:18` 已补上 PR 指纹和最后复核（重读运行、`main`、目标 PR 并再列一次运行）；`docs/github-native-workflow/lld-opus.md:283` 与 `docs/github-native-workflow/tdd-opus.md:78,373,382`（G-46、E-14）同步更新。全仓 16 份规范、ADR 与规则文件检索“重算一遍”为 0 残留，“全量重算”仅存于 `CHANGELOG.md:22,29` 与 `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:3` 的历史修订记录中。 |
| R9-3 | P3 | 次级限流说明里混用了“三个令牌 / 三份令牌”与实际“两个令牌（三份额度）” | **已解决** | `docs/github-native-workflow/lld-opus.md:372`、`docs/github-native-workflow/api-opus.md:51`、`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:27`、`docs/github-native-workflow/tdd-opus.md:99,144`（G-84、G-124）均已统一为“这次运行用的令牌都不发（审阅位检查是 `GITHUB_TOKEN` 和 gate App 的两个令牌、三份额度；看板同步是 `GITHUB_TOKEN` 和 `PROJECT_TOKEN`）”。全仓规范、ADR 与规则文件检索“三个令牌”“三份令牌”均为 0 残留。 |

---

## 三、对处理记录里几处偏离的判断

`docs/github-native-workflow/review-resolution-opus.md:469-473` 记录了第九轮修改中 5 处未照审阅建议原写法做的偏离，逐处判断如下：

1. **偏离 1（对应 `astra-R9-01`，`review-resolution-opus.md:469,496`）**：不在 `external_id` 里单独新增风险等级字段，改为将标题、正文、草稿状态和排序后的标签名合成 32 个小写十六进制字符的 SHA-256 指纹 `meta` 放入完整判定的 `external_id`，合并前核对按当前 PR 用同一算法重算比对，并在摘要中明文列出标题、草稿状态、标签与 `meta`（`lld-opus.md:296,416,474-475,477,483`，`api-opus.md:33,43,241-242`，`tdd-opus.md:81,161-162,169,212` G-49、G-141、G-142、M-1、M-44）。
   - **判断**：**可接受**。
   - **理由**：`meta` 的覆盖范围严格强于单独比对风险标签，一次性绑定了风险标签、标题末尾作者后缀、草稿状态和正文关闭关联，同时把 `external_id` 的长度增量固定在 38 字符（`;meta=<32 hex>`，常规整串约 169 字符，远低于 255 字符上限，超长仍有 `base=-` 兜底），避免长标题或多标签撑爆长度；合并前核对已单独前置校验草稿状态与风险标签唯一性，摘要也保留明文字段供作者定位差异，权衡得当。

2. **偏离 2（对应 `astra-R9-02`，`review-resolution-opus.md:470,497`）**：最后复核按同样条件再列一次运行时，不对核对途中新出现或 `run_attempt` 变大的非 R/非写结果运行在同一次调用内重新判定，而是采用保守做法：集合或 `run_attempt`、`status`、`conclusion`、`updated_at` 任一处不一致即输出“等一下：核对的时候又有运行”并以 2 退出，由作者再跑一次脚本从头核对（`lld-opus.md:481,487`，`api-opus.md:242,245`，`tdd-opus.md:183,213` M-15、M-45）。
   - **判断**：**可接受**。
   - **理由**：R 和写结果的运行仍优先按直接重读处理（Re-run 直接以 1 拒绝）；对其余运行的半路变化保守退出 2 既避免单次脚本调用引入循环与复杂增量状态机，又不会把被 `if` 跳过（M-22）或排队顶掉（M-21）的正常新运行误判为必须重做手动运行，下一次脚本调用即可按最新状态给出准确结论，且有 30 分钟“等一下”上限交 Owner 兜底，简洁可靠。

3. **偏离 3（对应 `astra-R9-03` 第 2 项，`review-resolution-opus.md:471,498`）**：未改列现有结果时的停止线公式，改为停下以后对已经列过的 head 按第 7 步顺序写成“没算到”（逐个看额度，写得完才写），使其下一次运行在第 7 步写成本降为 0，从而推进列表进度（`lld-opus.md:350`，`tdd-opus.md:97,152,155` G-82、G-132、G-135）。
   - **判断**：**可接受**。
   - **理由**：原有停止线 `sum(已列 head 的第 7 步写次数) + 50` 保证了停下时剩余额度足以覆盖前面已列 head 的收尾写入（当最后一个 head 的列开销不超过 50 次时，常规仅 2 次），无需削弱停止线安全边界；停下后把已列 head 清为“没算到”并照旧将未列完的运行标成失败，既不放行合并，又根治了满额度下反复卡在同一批 head 的死循环（G-135）。

4. **偏离 4（对应 `astra-R9-03` 第 5 项，`review-resolution-opus.md:472,498`）**：针对容量异常的 head（G-134）是否阻断其他 PR 合并，按旧通过是否清得掉分成两种：旧通过已清掉（或本来就没有）的，运行算成功并带 `::error::`，不阻断其他 PR；清不掉的，运行标成失败、全仓库暂停合并，写明恢复顺序（作者或 Owner 推新提交 → 对 `main` 手动运行成功 → 待合并 PR 从 7.7 第 1 步重来）（`lld-opus.md:351-356,385,497`，`tdd-opus.md:154,156-157` G-134、G-136、G-137）。
   - **判断**：**可接受**。
   - **理由**：严格守住了本方案的核心安全不变量——“一次运行成功，则每个本仓库分支开的打开着的 PR 的 head 上都没有旧通过”（`lld-opus.md:385`）。清不掉旧通过时标败并暂停整仓合并是必要的 fail-closed 护栏；而旧通过已清掉或原本全为本 PR 不过时允许其余 PR 正常合并并输出 `::error::`，避免了单个已无安全隐患的异常 PR 长期拖停全仓。

5. **偏离 5（对应 `astra-R9-04` 第 4 项，`review-resolution-opus.md:473,499`）**：重列一次后仍失败（记成“不知道”）的 head 整个不参加本次运行：不细算、第 7 步不写、算其他 PR 停止线时不计它、运行标成失败，摘要写明该提交与 PR 上面可能留着旧通过（`lld-opus.md:320,333`，`api-opus.md:42`，`tdd-opus.md:98,109,158-159` G-83、G-91、G-138、G-139）。
   - **判断**：**可接受**。
   - **理由**：列不出结果的 head 其真实写入次数未知，用任意常数估算都可能低估；既然本次运行明确不写该 head，在其余 PR 的停止线中不计其写成本与实际执行完全一致，同时运行必定标败（不放行任何 PR 合并）且在摘要中诚实声明无完整收尾保证，兼顾了不误新建重复检查与 fail-closed。

---

## 四、本轮新发现的问题

本轮未发现 P0、P1 或 P2 级问题；以下 **3 条均为不阻塞批准的 P3 建议**，可在审阅位检查与合并前核对的实现单落地时顺手收口：

### R10-1 [P3] “整个仓库的容量异常”仅限定在“还没列完且超过 `limit - 50`”，漏掉在最后一个 head 刚好列完时 `list_cost >= limit - 50` 的边界

- **位置**：`docs/github-native-workflow/lld-opus.md:350,351,356`、`docs/github-native-workflow/tdd-opus.md:163`（G-143）
- **问题**：
  - `lld-opus.md:356` 规定：“**还没列完**、列现有结果花的次数就已经超过 `limit` 减 50 的，是整个仓库的容量异常……这时不再逐个 head 报容量异常……运行标成失败，摘要和 `::error::` 写明列了几个 head、花了几次”。
  - 若恰好在**最后一个** head 上把所有 head 列完，同时本次列现有结果的总开销 `list_cost >= limit - 50`（例如 `limit = 5,000`，前 450 个 PR 各有 980 个自己的不过、各花 11 次共 4,950 次，第 451 个是一个 0 结果的普通 PR 花 1 次列完，`list_cost = 4,951`，剩余 49 次；或恰好 450 个 PR 花完 4,950 次列完），由于已经“列完”且不再满足“还没列完”，逻辑不会走全仓容量异常，而是落入 `lld-opus.md:351` 的逐 head 容量异常检查：`limit - list_cost - 50 <= 0 < w(h)` 对所有 head 恒成立——于是连 0 结果的普通 PR 也会被误判为单 head 容量异常（报 `::error::` 要求作者推新提交，推了也无济于事）；若各 head 旧通过恰好都已清掉，运行甚至会按 `lld-opus.md:356` 报成功而非全仓容量异常失败（不会写出错误通过，无安全越权，但诊断和运行状态与设计本意不符）。
  - 另外，若打开着的 PR 数量极端大导致 `3 * head 数 + 50 > limit`（如超过 1,650 个），在 `lld-opus.md:350` 开始列之前就会直接失败，也尚未触发全仓容量异常提示。
- **建议**：在实现 `review_gate.py` 时将全仓容量异常的判定条件收口为“**无论是否列完，只要这次列现有结果花的次数不小于 `limit - 50`**（以及开始列以前 `3 * 要列的 head 数 + 50 > limit`）”，统一按全仓容量异常报一次 `::error::` 并标败，不再逐个 head 误报；顺手在 G-143 中补一个“恰好在最后一个 head 列完时 `list_cost >= limit - 50`”的边界断言。

### R10-2 [P3] “容量异常”作用域与括号内“PR 已经关了的”表述略微错位，且细算前清理容量异常批次的写前看版本未在共同读取中列明

- **位置**：`docs/github-native-workflow/lld-opus.md:332,339,351-354`
- **问题**：
  1. `lld-opus.md:351` 将容量异常检查限定在“每个**要细算的 PR** 的 head”，但紧接着的 `lld-opus.md:354` 仍保留了上一版的括号说明“（新的 head 上没有旧结果；**PR 已经关了的，先重开，推完再关**）”。7 天内关闭的 PR 在第 3 步作废处理、不在“要细算的 PR”之列；若关闭 PR（或第 3 步的 fork/共用 head）上真有超过 `limit` 的旧通过，第 3 步按第 5 步“怎么写”会跳过并标败（fail-closed），但不会走第 6 步的容量异常 `::error::` 诊断，使“PR 已经关了的，先重开，推完再关”与前文作用域略有错位。
  2. `lld-opus.md:353` 规定对容量异常 head“列完以后、细算别的 PR 以前，先按第 7 步的规则写它”。若该批次确有需要清理的旧通过，按 `lld-opus.md:332`“每写一批结果之前都读一次 `main` 的提交”应在写前看一次 `main` 版本，但 `lld-opus.md:332` 的批次列举与 `lld-opus.md:339`“每次运行的共同读取和写”目前只列了第 3、7、8 步，未顺手提及这一提前写入批次。
- **建议**：在实现单中顺手明确：（1）第 3 步遇到结果数超过 `limit`（或 `limit - 已列开销 - 50`）而写不完的关闭/fork/共用 head 时，一并输出同样的容量异常 `::error::` 与恢复提示（或删去第 6 步仅针对打开 PR 的括号）；（2）在 `lld-opus.md:332,339` 注明容量异常 head 细算前确需写入时同样在写前读一次 `main`（+1 次 REST）。

### R10-3 [P3] 第十版三处细部边界可在实现与单测中一并补明

- **位置**：`docs/github-native-workflow/lld-opus.md:296,333,477,481`、`docs/github-native-workflow/api-opus.md:241`、`docs/github-native-workflow/tdd-opus.md:118,122,211`（G-100、G-104、M-43）
- **问题**：
  1. **重新分组换 head 后的 gate App 停止线重算缺少对应单测**：`lld-opus.md:333` 新增“记录里没有这个 SHA（比如重新分组以后换成了一个没列过的 head）：先列它（次数照算），列成功了记下来，按新的记录重算这一轮的停止线（第 6 步），够了再写”；目前 `G-100` 覆盖了列出并更新/列报错/共用，`G-104` 覆盖了换 head 后的 REST 停止线重算，尚未补一条换 head 后新 head 上结果数很多导致 gate App 停止线不够的用例。
  2. **单读与列表比对 `labels` 未写明忽略顺序**：`lld-opus.md:416` 算 `meta` 时明确把标签名按字符串从小到大排好，而 `lld-opus.md:296,477` 与 `api-opus.md:241` 比对 `GET /pulls/{n}` 与 `GET /pulls?state=open` 的标签名时未注明忽略数组顺序，若 GitHub 两个接口返回标签顺序偶发不同，直接按列表顺序比较会误判“PR 还在变”。
  3. **最后复核再列一次运行时的缺字段与缺 R 兜底**：`tdd-opus.md:211`（M-43）已明确第一次列运行时 R 以外运行缺 `run_attempt` 算读失败（退出 1）；实现 `lld-opus.md:481` 最后复核再列一次运行时，应保持同样 fail-closed 口径（缺 `run_attempt` 或列表里 R / 写结果的运行不见了，均以 1 报读失败，不误退 2）。
- **建议**：在审阅位检查实现单中将上述三点一并落实到代码与 `G-100`/`G-104`/`M-43`/`M-45` 的单元测试断言里。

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
     chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 133
     ```
2. **脚本编译检查**：
   - 命令：`cd <review-root> && PYTHONPYCACHEPREFIX=<pycache-dir> python3 -B -m py_compile tools/docs/check_workflow_docs.py`
   - 退出码：`0`，无报错。
3. **TDD 用例唯一性、跨文档引用、旧说法扫描与第十版算法/算术核对**：
   - 使用 `python3 -B` 扫描 `docs/github-native-workflow/tdd-opus.md` 全部 **326** 条用例（`B`: 43、`C`: 9、`D`: 12、`E`: 21、`G`: 148、`M`: 45、`R`: 18、`S`: 30），全部唯一、无重复。
   - 核对全部 16 份规范、ADR 与规则文档中的 TDD 用例引用，缺失引用数为 **0**。
   - 扫描全部 16 份规范、ADR 与规则文档中的第九轮已清旧说法（`重算一遍`、`三个令牌`、`三份令牌`、`恢复时间（\`retry-after\` 或者 \`x-ratelimit-reset\`）` 为 0 命中；`全量重算` 与 `结果比每小时额度还多` 仅存于 `CHANGELOG.md` 与 `ADR 0026` 状态栏的历史记录中）。
   - 本地以 `python3 -B` 独立复现 `meta` 指纹算法：验证 `body=None` 与 `body=""` 哈希一致、标签顺序无关、UTF-8 中文正常编码、分别仅改动正文/草稿状态/标签/标题后缀均产生不同 32 位小写十六进制指纹，完整 `external_id` 常规长度 169 字符（远小于 255 上限）。
   - 独立复核第十版新增算术用例：`G-135`（5×11=55 -> 剩 4,945 < 4,900+50 停并清 5 个；次轮 55+1=56 -> 剩 4,944 >= 980+1+50=1,031）、`G-136`（1+5×10=51，5,000-51-50=4,899 < 4,900）、`G-137`（5,000 vs 4,899 边界，后者列完剩 4,949 == 4,899+50）、`G-138`（1+1+50=52、1+0+50=51、1+102+50=153 > 100）、`G-139`（1+50=51）、`G-140`（重列前 1+50=51 <= 54；花 2 次剩 52 == 1+1+50 够，花 3 次剩 51 < 52 停）、`G-143`（开头 3×500+50=1,550 <= 5,000；451×11=4,961 剩 39 < 50 停且 4,961 > 4,950），全部精确无误。
4. **Git 范围、空白格式与只读核对**：
   - `git rev-parse HEAD` 为 `b9f29af3d16b3457cdb86ec270b9555d040d54d0`；
   - `git diff --check c72450be0b9b67fbfc0ef5c8c81395285f41df61...b9f29af3d16b3457cdb86ec270b9555d040d54d0` 退出码 `0`；
   - `git status --short` 无输出，工作区干净。

---

## 六、GitHub 可行性核对

本轮新增与修订的关键平台依据对照 GitHub 官方公开文档（`docs.github.com`）核对如下：

| 项目 | 核对结果 | 依据 | 是否需 GitHub 实测 |
| --- | --- | --- | --- |
| **REST API 限流重试建议（`retry-after`、`x-ratelimit-reset`、无头至少等 1 分钟并指数退避）** | **成立** | `docs.github.com`（*Best practices for using the REST API*、*Rate limits for the REST API*）确认：有 `retry-after` 须等满该秒数；`x-ratelimit-remaining` 为 `0` 时须等过 `x-ratelimit-reset`（UTC epoch 秒）；均无时至少等 1 分钟，仍遇次级限流则指数增加等待时间。与 LLD 7.7 第 3 步、API 第 5 节和 M-14 完全一致。 | 否 |
| **REST PR 列表与单独读返回 `title`、`body`（可为 `null`）、`draft`、`labels`** | **成立** | `docs.github.com`（*REST API endpoints for pull requests*）确认 `GET /repos/{owner}/{repo}/pulls`（`pull-request-simple`）与 `GET /repos/{owner}/{repo}/pulls/{pull_number}` 均返回 `title`、`body`（`string \| null`）、`draft` 和 `labels`（含 `name`）；`meta` 将 `body` 为 `null` 归一化为空字符串并排序 `labels`，无需额外请求。 | 否（实现单录真实回应校验） |
| **REST Check Suites 按 `app_id` 过滤（`per_page=100`）与默认自动建 suite（`auto_trigger_checks`）** | **成立** | `docs.github.com`（*REST API endpoints for check suites*）确认 `GET /repos/{owner}/{repo}/commits/{ref}/check-suites` 支持 `app_id` 过滤、`per_page` 最大 100；仓库可通过 `PATCH /repos/{owner}/{repo}/check-suites/preferences` 的 `auto_trigger_checks` 开关推送时自动创建 check suite，默认开启，因此提交上可能出现 gate App 的空 suite 并多花一次分页查询（G-140）。 | 否 |
| **REST Workflow Runs 列表字段（`run_attempt`、`status`、`conclusion`、`updated_at`、`total_count`）与非快照一致性** | **成立（`updated_at` 自变需 E-16 实测）** | `docs.github.com`（*REST API endpoints for workflow runs*）确认列表返回 `run_attempt`、`status`、`conclusion`、`updated_at`、`total_count`，且跨请求不提供一致性快照；契约已将“跑完后 `updated_at` 会不会自变”纳入 E-16 实测，并诚实写明最后一次列运行后的空档。 | 是（已纳入 E-16） |

— Gemini（-neon），审阅方一
