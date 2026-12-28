审阅结论：批准
审阅的提交：9b3864fd68b128bf70de4e5993c300fb269c676f

## 一、复查概述

- **复查对象**：`kurin0u0/Large-Lunch-Model` PR #13（分支 `docs/github-native-workflow-opus`，风险等级：高风险（权限 / 密钥），契约单）。本轮审阅提交 `9b3864fd68b128bf70de4e5993c300fb269c676f`，上一轮（第六轮）审阅提交 `d4edc0b758f98cfccc10f49a5e22a2389dedfc8c`，基线 `origin/main` `c72450be0b9b67fbfc0ef5c8c81395285f41df61`。
- **变更规模**：本轮增量 `d4edc0b..9b3864f` 包含 2 个提交：`47b2c11` 存档第六轮两份复查原文并在 `docs/README.md` 加链接（3 个文件，+1141/−1）；`9b3864f` 按复查意见修改（14 个文件，+248/−113）。整个 PR 相对基线 33 个文件，+6788/−37，共 12 个提交。
- **总体评价**：上一轮（第六轮）我方提出的全部 4 条意见（2 条 P2：`R6-1`、`R6-2`；2 条 P3：`R6-3`、`R6-4`）均已**完全解决**；处理记录「第六轮复查」中未按原建议写法落地的 6 处偏离均合理且**可接受**。第七版围绕按 job 实际开始时间认运行先后、6 小时有界窗口与排队超 6 小时拒写闭环、按 `check-suites` 列检查结果并按 head SHA 记账、额度不足分批写 `state=pending` 仍判运行成功且合并前仅认目标 PR 完整通过、统一多信号限流优先级与 job 内有上限退避、看板按 `rateLimit` 实际剩余停机与串行隔 1 秒改卡、以及设置比对脚本从可信副本运行（`-B -E -s -S` + `--token-env` + `--config-dir` 纯数据解析）和每角色独立 Review 作者记录，完成了全面闭环与全仓跨文档同步（269 条 TDD 用例全部唯一，规范文档零断链、零缺失引用、零旧说法残留）。
- **本轮结论**：未发现新的 P0、P1 或 P2 问题；仅提出 **4 条不阻塞批准的 P3 建议**（`R7-1` 到 `R7-4`），供后续实现单（审阅位检查单、看板同步单、设置单）顺手收口。按结论规则，本轮结论为**批准**。

---

## 二、上一轮意见的逐条核对表

以下均直接对照 `9b3864f` 上的实际文件内容核实（不以处理记录的说法为准），编号沿用第六轮复查报告：

| 编号 | 原级别 | 上一轮问题摘要 | 复查状态 | 依据（`9b3864f` 文件:行号） |
| --- | --- | --- | --- | --- |
| R6-1 | P2 | `merge_check.py` 无时间范围全量分页拉取 `<main>` 上全部运行，主干静默十几天会撞上 GitHub 1,000 条分页上限导致死锁或截断，请求数也超估算 | **已解决** | `docs/github-native-workflow/api-opus.md:227,235` 与 `docs/github-native-workflow/lld-opus.md:420` 改为只列 `created=>=<R 的 created_at 往前 6 小时，写成 YYYY-MM-DDTHH:MM:SSZ>` 的运行，明确 `total_count > 1,000` 报“不能合并：运行太多，核对不了”并要求去重后条数等于 `total_count`（不等重读一次，仍不等算读失败），请求数估算更新为“一般 10 次左右”；`docs/github-native-workflow/lld-opus.md:295` 与 `docs/github-native-workflow/api-opus.md:30` 同步在 `review_gate.py` 开头新增“排队超过 6 小时不写结果、标成失败”，与 6 小时窗口闭环；`docs/github-native-workflow/tdd-opus.md:114,146,151,160,320`（G-99、M-15、M-20、M-29、E-17）完整覆盖。 |
| R6-2 | P2 | 看板同步“连着两次运行都因为额度停下”缺少数据来源，与无状态设计及 API 第 3 节脱节 | **已解决** | `docs/github-native-workflow/lld-opus.md:171-172` 采用推荐的无状态方案，删去脚本内识别“连着两次”的要求，明确每次因额度停下均在摘要写出详情并标成失败，“连着几次都是这样失败的”改由 Owner 在 Actions 页查看处理；同时删去旧容量前提，改为全部 5 个查询带 `rateLimit { cost remaining resetAt }`（首个带 `totalCount`），按实际剩余点数停机；`docs/github-native-workflow/api-opus.md:97,128,153,172,185,207` 与 `docs/github-native-workflow/tdd-opus.md:276-279`（B-37 到 B-40）同步一致。 |
| R6-3 | P3 | 被取消运行同秒排序、GraphQL 次级限流漏 `429`、同一 head 多条结果 `read` 不同时的排队口径 | **已解决** | `docs/github-native-workflow/lld-opus.md:426-428` 改按 job 实际 `started_at` 认先后，与 `S` 同秒直接判“不能合并：认不出运行的先后”，排队顶掉的运行要求有 job 晚于其 `created_at`（同秒不算）开始且成功跑完重算（M-21、M-28，见 `docs/github-native-workflow/tdd-opus.md:152,159`）；`docs/github-native-workflow/api-opus.md:51` 将 GraphQL `429` 及无头无正文的裸 `429` 纳入次级限流（G-84、G-108，见 `docs/github-native-workflow/tdd-opus.md:99,123`）；`docs/github-native-workflow/lld-opus.md:305` 明确同一 head 多条结果按最早的 `read` 排队（G-103，见 `docs/github-native-workflow/tdd-opus.md:118`）。 |
| R6-4 | P3 | 三处旧表述（Spec、CONTRIBUTING、ADR 0024）仍写“干净的 `main` 副本”，未统一为“可信副本” | **已解决** | `docs/github-native-workflow/spec-opus.md:18-19`、`CONTRIBUTING.md:84,116,130` 与 `docs/adr/0024-role-github-apps-and-native-review-opus.md:18` 全部统一为“可信副本”并指向 LLD 第 5 节；`tools/docs/check_workflow_docs.py:166-169` 将“只从干净的 `main` 副本运行”与“重来三次”加入 `RETIRED_PHRASES`，`docs/github-native-workflow/tdd-opus.md:295-296`（D-11、D-12）同步登记。 |

---

## 三、对处理记录里几处偏离的判断

`docs/github-native-workflow/review-resolution-opus.md:308` 记录了第六轮修改中 6 处未照审阅建议原写法做的偏离（另有 `neon-R6-2`、`astra-R6-09`、`astra-R6-10` 均按审阅推荐方案直接落地），逐处判断如下：

1. **偏离 1（对应 `neon-R6-1`，`review-resolution-opus.md:308,322`）**：`merge_check.py` 列运行的时间窗口取 R 建之前 **6 小时**（而非原建议的 1 天），并由 `review_gate.py` 开头拒绝排队超过 6 小时的运行写结果（G-99），使窗口外的运行即使延迟启动或被 Re-run 也写不出结果。
   - **判断**：**可接受**。
   - **理由**：6 小时窗口常规仅约十余次运行（通常 1 页读完），更远离 GitHub 1,000 条分页上限且控制匿名请求数在约 10 次；同时服务端硬性拦截 `Date - created_at > 6h` 不写结果（`lld-opus.md:295`），确保任何在 `R.created_at - 6h` 之前创建、却在 `S`（`>= R.created_at`）之后才启动的运行都无法写出 check run，Re-run 无论 `created_at` 是否刷新也由 G-99 或 M-20 兜住（E-17 实测定型）。（两端均取刚好 6 小时、零时钟偏差余量的微小收口建议见 `R7-2`。）

2. **偏离 2（对应 `neon-R6-3`，`review-resolution-opus.md:308,324`）**：同秒内的运行先后不按 `(created_at, id)` 排，而是改按 job 实际开始时间 `started_at` 与 `S` 比较，同一秒直接 fail-closed 判“认不出运行的先后”；排队顶掉的运行要求后续成功重算的 job 晚于其 `created_at`（同秒不算）开始。
   - **判断**：**可接受**。
   - **理由**：GitHub 官方文档说明并发组不保证先建的运行一定先开始，按运行创建顺序和运行 `id` 排序本身不能反映真实执行先后；改按 job 实际 `started_at` 比较并在同秒时拒合并，安全边界比原建议更严格。

3. **偏离 3（对应 `astra-R6-04`，`review-resolution-opus.md:308,336`）**：额度不够分批算、且所有未算到的 PR 均已写成 `state=pending` 时，该次运行仍算成功并带 `::warning::`；合并前核对仅认目标 PR 自己完整算出来的通过（不带 `state`），不认 `state=pending`，且手动运行 R 把目标 PR 排第一。
   - **判断**：**可接受**。
   - **理由**：若要求“必须所有 PR 全部算完才算成功”，在仓库存在大量大 PR 消耗额度时会导致合并长期活锁。该方案保持了完整安全性：运行成功仍意味着不会在任何打开 PR 上残留本次运行之前的旧通过；后续运行若把目标 PR 写成 `state=pending` 会被 `merge_check.py` 拦截（M-9、M-30），若写失败则会使运行标成失败进而被 M-16 拦截；只要目标 PR 自身预算足够，R 就能稳定产出可合并结果。

4. **偏离 4（对应 `astra-R6-06`，`review-resolution-opus.md:308,338`）**：较长的次级限流退避不跨运行持久化/传递，而是在当前 job 内按上限等待（`retry-after` 或 60/120/240 秒，最多等到 job 60 分钟上限前 5 分钟，等待期间占着并发组），等不过或第四次碰上则标成失败，由摘要提示 Owner 停用 `review-gate` 和 `board-sync` 至恢复时间后再启用。
   - **判断**：**可接受**。
   - **理由**：保持整个工作流无状态，避免为了跨运行传递退避时间而引入写仓库或外部状态存储的新攻击面；在 job 内退避并占住并发组，55 分钟以内的限流可自然阻止后续运行提前撞墙，超出 55 分钟的异常长封禁交由 Owner 暂停工作流是清晰务实的运维边界。

5. **偏离 5（对应 `astra-R6-08`，`review-resolution-opus.md:308,340`）**：当私有 App 机器人账号经公开接口读不到时，`opus` 和 `astra` 的独立 Review 作者记录直接复用 9.3 的 E-5 探针，不另建单独实验。
   - **判断**：**可接受**。
   - **理由**：E-5 中 `opus` 与 `astra` 均会真实通过各自 App 提交 Approve Review（`lld-opus.md:505`），趁机录下 REST `user` 与 GraphQL `author` 并与角色表 `bot_id` 核对，证据效力与独立实验完全等价；同时 AC-4、LLD 第 8 节（`lld-opus.md:468`）及 S-24 到 S-27 明确了三角色缺一即不通过，无漏验风险。

6. **偏离 6（对应 `astra-R6-02`，`review-resolution-opus.md:308,334`）**：正式验收跑 `check_settings.py` 在云端会话里不另行提供令牌（由会话代理携带 Owner 授权凭据且代理拒绝写规则集）；Owner 本机兜底时使用仅限本仓库、先只读后按需改读写、1 天过期且用完即删的 fine-grained 令牌。
   - **判断**：**可接受**。
   - **理由**：无论在云端会话还是 Owner 本机，脚本均强制从可信副本以 `-B -E -s -S` 启动、只发 GET、不读 `GITHUB_TOKEN`/`GH_TOKEN`、不调 `gh`，且是否验到绕过名单严格以回应中是否真实存在 `bypass_actors` 字段为准（S-9、S-16）；云端代理若无权读出 `bypass_actors`，自然回落到 Owner 本机的最小范围短期令牌，兼顾凭据收敛与可操作性。

---

## 四、本轮新发现的问题

本轮未发现 P0、P1 或 P2 级问题；以下 **4 条均为不阻塞批准的 P3 建议**，可在对应实现单（审阅位检查单、看板同步单、设置单）落地时一并收口：

### R7-1 [P3] `review_gate.py` 写结果成功后未明确同步更新内存里按 head SHA 记下的现有结果记录

- **位置**：`docs/github-native-workflow/lld-opus.md:303,316-317`、`docs/github-native-workflow/api-opus.md:42`
- **问题**：LLD 7.3 第 4 步（`lld-opus.md:303`）列出各 head 现有结果后按 head SHA 记下，第 5 步“怎么写”（`lld-opus.md:316`）规定“按要写的 head SHA 查第 4 步记下的现有结果……记录里没有这个 SHA……写之前先列它，列成功了记下来再写”。如果第 4 步已列出 head `H1` 为空（`[]`），第 5 步先算完 PR A 并在 `H1` 上新建了检查 `X`，随后算 PR B 时写前复核发现 PR B 也推到了 `H1`（触发重新分组并按“共用”向 `H1` 写 `state=shared`）：若 `H1` 在内存记录里没有在新建/更新成功（含超时重列确认成功）后同步刷新，查询 `H1` 仍会看到 `[]`，导致向 `H1` 再次 `POST` 第二条冲突的检查（同时留下旧 `success` 与新 `failure`），而本次运行仍可能报成功（虽然 `merge_check.py` 的 M-2/M-25 仍会挡住合并，下一次运行也会靠 G-92 统一，但违背单次运行内不主动制造重复检查的约定）。
- **建议**：在 `lld-opus.md:316` 补一句：每次 `POST`/`PATCH` 成功（以及第 317 行超时重列确认成功后），同步更新内存里该 head SHA 对应的现有结果记录（新建的写入新检查 ID 与内容，更新的刷新内容），确保同一次运行内后续因重新分组再写到同一 head 时走 `PATCH` 且超时重列比对以最新已写内容为准。

### R7-2 [P3] 6 小时窗口两端采用完全相同的 6 小时阈值，缺少针对时钟偏差的重叠余量

- **位置**：`docs/github-native-workflow/lld-opus.md:295,420`、`docs/github-native-workflow/api-opus.md:235`、`docs/github-native-workflow/tdd-opus.md:114,146`（G-99、M-15）
- **问题**：`review_gate.py` 规定 `created_at` 到回应 `Date` 超过 6 小时才拒写、正好 6 小时照常算（`tdd-opus.md:114` G-99）；`merge_check.py` 则恰好从 `R.created_at - 6h` 开始列运行（`api-opus.md:235`、`tdd-opus.md:146` M-15）。正常情况下由于 job 启动与 checkout 耗时，后于 `R` 启动的窗口外运行必定超出 6 小时；但两端精确贴边意味着完全依赖 GitHub Actions `created_at` 时钟与 REST 回应 `Date` 头之间不存在多秒偏差。
- **建议**：保持 `review_gate.py` 在 6 小时处截断不变，将 `merge_check.py` 的查询窗口略放宽几分钟（例如 `R.created_at` 往前 6 小时 10 分钟或 7 小时），几乎不增加分页开销即可彻底消除跨服务端时钟偏差边界。

### R7-3 [P3] 看板连续改卡 mutation 期间 `PROJECT_TOKEN` 剩余额度的读取来源未显式写明；限流“取最晚恢复时间”与 G-105 可补一句区分

- **位置**：`docs/github-native-workflow/lld-opus.md:171`、`docs/github-native-workflow/api-opus.md:47,90-91,207`、`docs/github-native-workflow/tdd-opus.md:120,278`（G-105、B-39）
- **问题**：
  1. `lld-opus.md:171` 与 `api-opus.md:207` 写明“每个查询都带上 `rateLimit { cost remaining resetAt }`”，而 B-39（`tdd-opus.md:278`）要求连续发出数百次 `addProjectV2ItemById` / `updateProjectV2ItemFieldValue` mutation 时每次发前都检查 `PROJECT_TOKEN` 剩余点数是否留足 100 点。GraphQL 的 `Mutation` 根类型本身不含 `Query.rateLimit` 字段，连续改卡期间需要改从每次 mutation 的 HTTP 响应头 `x-ratelimit-remaining` 读取最新剩余点数，契约目前未显式点明这一点。
  2. `api-opus.md:47` 写“几个信号给的恢复时间不一样，取最晚的”，而 G-105（`tdd-opus.md:120`）测试同一回应同时带 `retry-after: 120`（次级限流）和 `x-ratelimit-remaining: 0`（主要限流，其 `x-ratelimit-reset` 可能在几十分钟后）时，期望的是先等 120 秒再按主要限流停（让 gate App 得以写“没算到”），而不是等满 `x-ratelimit-reset`。
- **建议**：
  1. 在 `lld-opus.md:171` 与 `api-opus.md:207` 补注一句：改卡 mutation 响应从 HTTP 头 `x-ratelimit-remaining` 读取 `PROJECT_TOKEN` 剩余点数（`x-ratelimit-reset` 为恢复时间）。
  2. 在 `api-opus.md:47` 顺手写清：次级限流等待时间取各次级信号给的最晚值，等完后若 `x-ratelimit-remaining` 为 0 则立即按主要限流停并在摘要中报告两者的最晚恢复时间，与 G-105 保持完全一致。

### R7-4 [P3] `check_settings.py` 联网使用真实凭据时可补充与另两脚本一致的本地版本自查兜底

- **位置**：`docs/github-native-workflow/lld-opus.md:199,418,454-458`、`docs/github-native-workflow/tdd-opus.md:154,195`（R-11、M-23）
- **问题**：`submit_review.py`（`lld-opus.md:199`、R-11）与 `merge_check.py`（`lld-opus.md:418`、M-23）在要求“启动前由人按第 5 节核对可信副本”之外，均在脚本内部保留了自查兜底（确认脚本所在副本干净且 `HEAD` 等于 `main` 最新提交），以防人工漏跑核对命令。`check_settings.py`（`lld-opus.md:454`）在正式验收时可能接触具备规则集写权限的高权令牌，但在联网模式下尚未约定同样的脚本内自查兜底（单元测试/mock 模式跳过即可）。
- **建议**：在设置单实现 `check_settings.py` 时，联网模式下顺手复用与 `merge_check.py` 一致的副本版本与工作区干净自查兜底（与 `--config-dir` 独立，仅核对脚本自身所在副本），三份可信副本脚本行为完全对齐。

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
     chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 127
     ```
2. **脚本语法与新增旧说法内存回归**：
   - 命令：`cd <review-root> && PYTHONPYCACHEPREFIX=<pycache-dir> python3 -B -m py_compile tools/docs/check_workflow_docs.py`
   - 退出码：`0`，无报错。
   - 使用 `python3 -B` 在进程内加载 `tools/docs/check_workflow_docs.py`，将第七轮新增的 2 条 `RETIRED_PHRASES`（`重来三次`、`只从干净的 \`main\` 副本运行`）逐一注入 5 份规则文件和 PR 模板测试，**12/12 全部命中拦截**；对 D-12 的 3 条现行说法检验，**0 误报**。
3. **TDD 用例编号唯一性与跨文档引用核对**：
   - 使用 `python3 -B` 扫描 `docs/github-native-workflow/tdd-opus.md` 全部 **269** 条用例（`B`: 42、`C`: 7、`D`: 12、`E`: 20、`G`: 111、`M`: 32、`R`: 18、`S`: 27），全部唯一、无重复。
   - 核对全部规范文档（Spec、AC、HLD、LLD、API、TDD、ADR 0024–0026、流程文档、Agent 规则、`CONTRIBUTING.md`、`AGENTS.md`、PR 模板、`CHANGELOG.md`）中的用例引用，缺失数为 **0**（仅 `review-resolution-opus.md` 历史轮次记录里保留了拆分前的旧编号 `B-35` 与 `C-1`，属历史记录）。
   - 全仓检索第六版旧表述（`容量前提`、`2,000 张`、`5,000 张`、`连着两次`、`重来三次`、`干净的 main 副本`、`8 到 10 次`、`head 数加 100`、`check-runs?app_id` 等），规范文档与规则文件中均为 **0 残留**；`python3 -B -E -s -S` 在全部启动示例中完全统一。
4. **Git 范围、格式与工作区只读核对**：
   - `git rev-parse HEAD` 为 `9b3864fd68b128bf70de4e5993c300fb269c676f`；
   - `git diff --check c72450be0b9b67fbfc0ef5c8c81395285f41df61...9b3864fd68b128bf70de4e5993c300fb269c676f` 退出码 `0`，无空白或差异格式问题；
   - `git status --short` 无输出，工作区干净。

---

## 六、GitHub 平台可行性核对

本轮新增与调整的关键接口与平台行为对照 GitHub 官方公开文档（`docs.github.com`）核对如下：

| 项目 | 核对结果 | 依据 | 是否需 GitHub 实测 |
| --- | --- | --- | --- |
| **`GET /repos/{owner}/{repo}/actions/workflows/{workflow_id}/runs` 的 `created=>=YYYY-MM-DDTHH:MM:SSZ` 过滤与 1,000 条上限** | **成立** | `docs.github.com`（*REST API endpoints for workflow runs*、*Understanding the search syntax*）确认 `created` 支持 ISO 8601 日期时间与 `>=` 比较符（含 UTC `Z` / `+00:00`），且带过滤参数搜索单次最多返回 1,000 条。 | 否（实现单录真实 URL 编码 `%3E%3D` 与返回结果即可） |
| **`GET /repos/{owner}/{repo}/actions/runs/{run_id}/jobs?filter=latest` 与 job 字段** | **成立** | `docs.github.com`（*REST API endpoints for workflow jobs*）确认 `filter=latest` 返回最近一次尝试的 job，包含 `started_at`、`completed_at`、`runner_id`、`steps[].name/conclusion` 等字段。 | 是（E-16、E-17 录下排队被顶掉、被 `if` 跳过与 Re-run 的真实 JSON 字段） |
| **按 `check-suites?app_id=...` 再按 `check-suites/{id}/check-runs?check_name=...&filter=all` 列检查结果** | **成立** | `docs.github.com`（*REST API endpoints for check suites*、*REST API endpoints for check runs*）确认 `GET /commits/{ref}/check-suites` 支持 `app_id` 过滤，可绕开按提交直列 check-runs 仅看最近 1,000 个 check suite 的限制。 | 否 |
| **GraphQL `rateLimit { cost remaining resetAt }`、mutation 间隔与 `x-ratelimit-remaining` 响应头** | **成立（mutation 侧见 `R7-3`）** | `docs.github.com`（*Rate limits and query limits for the GraphQL API*）确认查询可附带 `rateLimit` 对象，次级限流按查询 1 点、mutation 5 点计，官方建议 mutation 串行且至少间隔 1 秒，响应头返回 `x-ratelimit-remaining` 与 `x-ratelimit-reset`。 | 否 |
| **Re-run 时 `workflow_run.created_at` 是否沿用首次创建时间** | **未能核对官方文档，需实测** | 官方文档确认 `run_attempt` 递增且 `run_started_at` 刷新，但未对 `created_at` 在 Re-run 时是否变化作保证；契约已通过 G-99（若不变则拒写）与 M-20（若变则落入 6 小时窗口被拦）双向兜底，并安排 E-17 实测录下结果。 | **是（已纳入 TDD E-17）** |

— Gemini（-neon），审阅方一
