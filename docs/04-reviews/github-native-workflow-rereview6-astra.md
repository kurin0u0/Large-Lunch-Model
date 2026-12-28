审阅结论：需修改（CR）
审阅的提交：9b3864fd68b128bf70de4e5993c300fb269c676f

# PR #13 第七轮独立复查报告

| 项目 | 内容 |
| --- | --- |
| 仓库 | `kurin0u0/Large-Lunch-Model` |
| 需求 | Issue #11「用 GitHub 自带的看板、原生 Review 和规则集落地协作流程」 |
| PR | #13，契约单 |
| 分支 | `docs/github-native-workflow-opus` |
| 本轮 HEAD | `9b3864fd68b128bf70de4e5993c300fb269c676f` |
| 上轮 HEAD | `d4edc0b758f98cfccc10f49a5e22a2389dedfc8c` |
| 基线 | `origin/main`，`c72450be0b9b67fbfc0ef5c8c81395285f41df61` |
| 风险等级 | 高风险，权限 / 密钥 |
| 作者 | Claude（-opus） |
| 审阅身份 | ChatGPT（-astra），审阅方二 |
| 复查日期 | 2026-12-28 |
| 工作目录 | `<review-root>` |

## 一、总体判断

第七版解决了第六轮提出的两项主要设计缺陷。

- 合并前核对已经按 job 的实际开始时间判断先后，并要求 workflow run、job 和重算步骤都成功。第六轮中先创建、后执行的失败运行被漏掉的反例，现在能够正确拒绝。
- `check_settings.py` 使用真实凭据时已经纳入可信副本的执行要求，开发阶段的 fixture 测试与正式验收分开，待比对的配置也有了独立的数据输入边界。

分批计算的修改同样有实质效果。第六轮的 13 张大型 PR 容量反例，按第七版规则推演，每轮可以完整计算 11 张，另外两张成功写成 `pending` 后，整次运行可以成功。目标 PR 已经完整通过时，可以继续合并核对。

本轮仍发现一项能够误放行的 P1 问题。合并前核对先读取手动运行 R，再列出同一提交上的全部相关运行，但在第二次读取中直接排除了 R 自己。两次读取之间如果 R 被 Re-run，列表中已经可见的新 attempt 及其失败状态仍可能被忽略。

此外，REST 主额度耗尽后的写前复核、次级限流的跨运行恢复、计算预算的保证条件、检查结果的进程内记录、机器人编号首次登记、可信副本的负向验收和新增探针的收尾仍有需要修改的地方。

### 本轮汇总

| 项目 | 数量 |
| --- | ---: |
| 第六轮意见已解决 | 4 |
| 第六轮意见部分解决 | 7 |
| 第六轮意见未解决 | 0 |
| 本轮 P0 | 0 |
| 本轮 P1 | 1 |
| 本轮 P2 | 7 |
| 本轮 P3 | 2 |
| 阻塞批准的问题 | 8 |

第六轮遗留问题与本轮发现的关联问题统一使用 R7 编号跟踪，不重复计算级别和数量。

本 PR 是契约单。实现脚本、workflow、App、Environment、Project 和规则集尚未落地，符合当前开发阶段。本轮要求补齐的是可执行的契约、失败处理、验收条件和测试设计。需要真实 GitHub 环境才能确定的行为，继续由后续实现单实测。

## 二、R6-01 到 R6-11 逐条复查

已先阅读自己的第六轮复查报告 `docs/04-reviews/github-native-workflow-rereview5-astra.md` 全文，其中 R6-01 到 R6-11 位于第 142–716 行附近。随后阅读作者的第六轮处理记录 `docs/github-native-workflow/review-resolution-opus.md:288-343`，再逐项核对当前提交中的实际文件。

下文中的 `spec-opus.md`、`ac-opus.md`、`tdd-opus.md`、`hld-opus.md`、`lld-opus.md`、`api-opus.md` 和 `review-resolution-opus.md` 均位于 `docs/github-native-workflow/`。除明确标注历史版本的内容外，行号均对应本轮 HEAD。

| 编号 | 原级别 | 复查结果 | 核对依据与判断 |
| --- | --- | --- | --- |
| R6-01 | P1 | 部分解决 | `lld-opus.md:419-432`、`api-opus.md:233-242`、`tdd-opus.md:132-163` 已按 job 开始时间比较，覆盖早创建晚执行、同秒、job 缺失、跳过、排队取消和重算步骤未执行。`ac-opus.md:21`、`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:38` 已同步。原来的反例已修复，但 R 自己在核对期间出现新 attempt 时，后续列表中的记录被排除，见 R7-01。 |
| R6-02 | P1 | 已解决 | `lld-opus.md:187-199,454-468` 已把带真实凭据的设置比对纳入可信副本，区分正式验收、开发 fixture 和 `--config-dir` 数据输入。`api-opus.md:211-223`、`tdd-opus.md:171-177,225-227,305`、`ac-opus.md:12,16`、`hld-opus.md:16,38`、`CONTRIBUTING.md:116,130` 和 ADR 0025 已同步。原来缺少可信执行来源的问题已解决。启动前负向验收的独立问题见 R7-07。 |
| R6-03 | P2 | 已解决 | `lld-opus.md:295,303,420-428,447-448`、`api-opus.md:30,42,235-238` 已采用 6 小时窗口、运行自身的排队时间限制、`total_count` 和不同运行编号数量核对，并在超过 1,000 条时拒绝合并。Checks 改成先列 suite 再列 check runs。`tdd-opus.md:114,146,151,160,162,320` 覆盖主要边界。接受查询范围的修改。新增请求的严格预算保证另见 R7-04。 |
| R6-04 | P2 | 部分解决 | `lld-opus.md:322-331,343,396,430-432,442`、`tdd-opus.md:76,97,110-112,119,125,161` 和 `ac-opus.md:21` 已区分单个 PR 的完整通过与整次分批运行成功，并限定手动优先的公平性前提。第六轮的整批容量反例已修复。但启动额度达到文档给出的数值并不足以保证目标 PR 完成，见 R7-04。 |
| R6-05 | P2 | 已解决 | `lld-opus.md:170-173`、`api-opus.md:95-121,126-146,151-165,171-179,184-207`、`tdd-opus.md:272-279`、`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:39` 已取消旧的容量保证，改为按实际消耗停止，覆盖嵌套分页、写入预算、部分完成的摘要和人工恢复。连续不足由 Owner 从运行记录判断，做法可以接受。 |
| R6-06 | P2 | 部分解决 | `api-opus.md:47-53`、`lld-opus.md:171,333-335`、`tdd-opus.md:99,103,120-126,272-274` 已处理信号优先级、裸 `429`、看板停止 mutation、gate App 主额度耗尽及运行内的有限重试。但 `GITHUB_TOKEN` REST 用完以后仍要求写前复核，跨运行退避也没有可靠的执行保障，见 R7-02、R7-03。 |
| R6-07 | P2 | 部分解决 | `lld-opus.md:303-318`、`api-opus.md:42-43`、`tdd-opus.md:75,106-108,115-118,156` 已补充按 SHA 保存检查记录、重新分组后的首次读取、PATCH 回应丢失和部分更新失败。原反例基本修复。但一次运行内成功写入后的缓存状态及同一 SHA 再次写入时的确认条件仍不完整，见 R7-05。 |
| R6-08 | P2 | 部分解决 | `lld-opus.md:462,468,482,512`、`tdd-opus.md:223,228-232,304-305,308`、`ac-opus.md:10` 已要求三个角色分别提供身份记录，明确缺失编号和证据不足不能通过。仍缺少机器人账号接口始终不可读时，首次取得编号、登记到可信 `main`、再执行依赖该编号的探针的顺序，见 R7-06。 |
| R6-09 | P2 | 已解决 | `lld-opus.md:495-506,511-518` 明确探针 T 不加六项 CI，正式规则集的共同满足性由 E-3 验证。`tdd-opus.md:306,308-310` 已补齐 E-6 以后重新批准、恢复通过再做 E-7。与 `.github/workflows/ci.yml:3-8` 的触发范围一致。 |
| R6-10 | P3 | 部分解决 | `lld-opus.md:179-199,417,454` 已统一 `-B -E -s -S` 和可信解释器前提，实际启动检查也验证了 `site` 没有加载。`tdd-opus.md:171-177` 已拆分 C-1a、C-1b，但 C-1a 所述执行步骤与预期结果仍不相符，且影响 C-6 对正式验收的判断，见 R7-07。 |
| R6-11 | P3 | 部分解决 | `lld-opus.md:305-307,405,446`、`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:25,27,38`、`docs/00-workflow/collaboration-process-opus.md:143` 已统一排序与首次计入的三次上限。`tdd-opus.md:295-296,322-323,334` 和 `tools/docs/check_workflow_docs.py:160-169,376-382` 已增加旧说法与正向测试。新增 E-19 缺少异常收尾，E-20 仍未直接覆盖合并人手工增加关闭关键字的场景，见 R7-08、R7-10。 |

**复查结果为 4 条已解决、7 条部分解决、0 条未解决。**

## 三、对处理记录中几处偏离的判断

主要依据为 `review-resolution-opus.md:308-316,322-325,333-343`。

### 3.1 neon-R6-1：查询窗口采用 6 小时，并限制旧运行写入

**判断：接受。**

第六轮主要担心的是无界历史查询和 GitHub 的 1,000 条搜索上限。窗口长度可以根据系统实际需要确定。

`lld-opus.md:295,420` 同时建立了两个条件。

- 合并前查询从 R 的创建时间往前 6 小时开始，包含边界当秒。
- 运行开始处理时，创建时间到 GitHub 回应时间超过 6 小时就不写结果。

设 R 的创建时间为 `T`。更早于 `T - 6h` 创建、在 `T` 以后才开始进行这项检查的运行，已经超过自身允许的排队时间。对于沿用原创建时间的 Re-run，同样适用。

6 小时与 1 天之间的选择不会改变这一推导。更短的窗口也有利于控制合并前的读取成本。

`lld-opus.md:526` 和 `tdd-opus.md:320` 保留了对 Re-run 时间字段的实测要求，可以接受。

超过 1,000 条运行时拒绝合并、交给 Owner 查异常触发来源，也是一条明确的保守恢复路径。后续实现单需要核实真实接口在截断时的 `total_count` 行为，见 R7-09。

### 3.2 neon-R6-3：同秒运行不按运行编号排序，改按 job 实际开始时间判断

**判断：接受。**

运行编号和 workflow 创建顺序都不能证明 job 实际获得执行机会的先后。

`lld-opus.md:419,424-430` 对同秒、缺少必要 job 信息、无法证明未开始执行的情况采取拒绝采信，符合本节点的风险等级。

`M-21`、`M-22`、`M-26` 到 `M-28`、`M-32` 也覆盖了第六轮提出的主要场景。

保留 E-16、E-17 实测是必要的，尤其是实际返回的 `started_at`、`runner_id` 和 `steps` 能否可靠地区分排队取消、条件跳过及执行中取消。

R7-01 涉及同一运行在两次读取之间产生新 attempt，不影响这里对 job 排序方案的认可。

### 3.3 astra-R6-04：额度不足时允许分批成功，只要求目标 PR 完整通过

**判断：接受方案，当前预算保证仍需修改，P2，见 R7-04。**

第七版采用了第六轮提出的第一种处理方式。

`lld-opus.md:326-331,343,430-432` 已经区分以下几种结果。

| 情况 | 是否允许继续判断合并 |
| --- | --- |
| R 成功，目标 PR 完整通过，其他 PR 已写好 `pending` | 允许 |
| R 成功，目标 PR 自身是 `pending` | 不允许 |
| 目标 PR 已通过，但其他 PR 的必要写入失败，R 失败 | 不允许 |
| R 以后有需要采信的实际运行失败 | 不允许 |
| 目标 PR 的检查带 `state`，或者多个结果不一致 | 不允许 |

这组条件解决了原来必须在一次运行中完成全部高成本 PR 的问题。

手动运行连续占满额度时不承诺其他 PR 的计算公平性，也已经写入 `lld-opus.md:323` 和 G-110，可以接受。

仍需修订的是“满足给出的启动额度就一定能把目标 PR 算完”这一具体保证。

### 3.4 astra-R6-06：退避时间不传给下一次运行，依靠当前 job 占用并发组，超时交给 Owner

**判断：不能接受当前写法，P2，见 R7-03。**

在等待时间能够完整落在当前 job 生命周期内，而且只需要约束同一个并发组时，保持 job 运行是有效的简化方式。

目前有三个条件使它不能完整替代跨运行退避。

1. `review-gate` 和 `board-sync` 使用不同的并发组，却共用部分额度。
2. 等待超过 job 上限时，下一次自动运行可以在恢复时间以前启动。
3. 第四次次级限流直接结束，下一次运行仍可能立即发送请求。

尤其是摘要中的 Owner 提示，要等运行结束后才有机会被看到和执行。当前规则没有保证人工停用发生在下一次请求之前。

可以保留 60 分钟的 job 上限和 Owner 恢复流程，但需要让超过上限的等待时间在后续运行中继续生效，或者给出能实际阻止提前重试的其他安排。

### 3.5 astra-R6-08：复用 E-5 取得 opus 和 astra 的机器人账号证据

**判断：接受证据复用，首次登记顺序需要补齐，P2，见 R7-06。**

E-5 已经实际使用 opus 和 astra 的 App 提交 Review。复用这两条 Review 的 REST 和 GraphQL 作者记录，可以验证各自的身份编号。

`lld-opus.md:468,482,512` 和 `tdd-opus.md:229-232,304,308` 现在明确要求每个角色有自己的记录，另一角色的记录不能代替。

没有必要再为三个角色分别重复完整的 Contents 权限决策实验。

剩余问题属于首次安装时的执行顺序。若机器人账号接口始终不可读，必须先说明如何把实际取得的编号登记到可信角色表，才能按角色表验证正式探针结果。

### 3.6 astra-R6-02：云端会话不另给令牌，Owner 本机使用短期 fine-grained token

**判断：接受。**

`lld-opus.md:454-458,461,468` 已经写明云端会话访问 GitHub 时应视为使用真实凭据，并要求使用可信副本。代理是否注入凭据、代理能否写规则集，都不能代替对启动来源的核对。

Owner 本机的 fallback 限定为本仓库、先用 Administration 只读、确实读不到绕过名单时再改为读写、一天过期、使用后删除，符合最小权限和缩短凭据暴露时间的方向。

`--scope rules` 未读到 `bypass_actors` 不能完成 AC-6，也没有因为令牌由 Owner 建立就推定名单为空。

本轮没有实际访问云端代理或 Owner 的令牌。代理行为仍需要由 E-2 验证。

### 3.7 neon-R6-2：不保存看板扫描进度和连续失败次数

**判断：接受。**

`lld-opus.md:171-173` 改为每次未完成就明确失败，摘要记录实际完成范围和额度恢复时间。连续异常由 Owner 在 Actions 页面查看。

对当前规模较小、且看板同步不阻塞合并的仓库，这种无状态方案足够清楚。

`B-37` 到 `B-40` 也已覆盖首页估算不足、嵌套分页超额、大量 mutation 和额度字段。

需要继续区分 mutation 的点数限制和 GitHub 其他次级限流，见 R7-03。

### 3.8 astra-R6-09、astra-R6-10：探针排除六项 CI，Python 增加 `-S`

**判断：两项都接受。**

探针规则集 T 只保留审阅、批准、对话和指定检查来源，有利于把每次阻塞原因分开。正式规则集再由 E-3 验证六项 CI 和 `review-gate` 能否共同满足。

Python 增加 `-S` 与可信解释器要求，可以消除上一轮指出的系统级 `site` 初始化问题。本轮实际启动检查的结果与修订后的说明一致。

C-1a 的步骤仍需修订，见 R7-07。

## 四、本轮新发现的问题

### R7-01 [P1] 合并前核对排除了 R 自己的后续记录，可能接受已经出现新 attempt 的旧成功结果

**位置**

- `lld-opus.md:416-432,436-437`
- `api-opus.md:233-242`
- `tdd-opus.md:132,138-139,146-153,157-163`
- `ac-opus.md:21`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:38`

**问题**

当前的核对顺序为：

1. 读取作者提供的运行 R，确认首次执行、成功。
2. 读取 R 最近一次执行的 job，确认 job 和重算步骤成功。
3. 列出同一个 `main` 提交上、时间窗口内的运行。
4. 对“R 以外的每一个”检查是否尚未完成、是否发生 Re-run、是否有后续失败。
5. 检查 head 上的结果，允许 `external_id.run` 等于 R。

GitHub 的 Re-run 会保留 `run_id`，增加 `run_attempt`。`external_id` 目前只有运行编号，没有 attempt。

这使下面的顺序能够通过现有判定。

| 时间 | 发生的事情 |
| --- | --- |
| 10 | 作者创建手动运行 R，编号为 5 |
| 12 | R 的第 1 次 attempt 开始执行 |
| 14 | R 给目标 PR 写入通过，`run=5` |
| 20 | R 的第 1 次 attempt 成功结束 |
| 21 | `merge_check.py` 读取 R，看到 `run_attempt=1`、`success` |
| 22 | 脚本读取 R 的 job，看到重算步骤成功 |
| 23 | 有人对 R 点 Re-run，运行编号仍是 5，`run_attempt=2` |
| 24 | 脚本列出窗口中的运行，已经看到编号 5 的新 attempt，状态为 `in_progress` |
| 25 | 因为编号等于 R，按第 420 行的规则跳过它 |
| 26 | 目标 PR 上仍是 `run=5` 的旧通过，其余条件满足 |

第 24 步也可以换成新 attempt 已经失败，且因为权限或写入失败没有更新目标 PR 的检查。

两种情况下，现有规则都可能输出“可以合并”。

这里的变化已经出现在脚本实际取得的回应中。它发生在核对过程中，不属于第 437 行接受的核对完成以后到点击合并之间的空档。

第七版新增的 `filter=latest` 还需要注意同一问题。读取某次运行的基本信息和读取它最近一次的 job 是两个请求，两个回应有可能属于不同 attempt。

**要求修改**

1. 从窗口列表中找到 R 自己，要求其存在且唯一，并再次确认 `run_attempt=1`、`status=completed`、`conclusion=success`，与前面读取的身份和状态一致。
2. 两次读取之间发现 R 产生新 attempt，拒绝采信该次手动运行。不能因为运行编号相同就忽略。
3. R 的 job 应明确绑定第 1 次 attempt。其他需要读取 job 的运行也应绑定前面已经确认的 attempt，或者核实返回的 job 与相应 attempt 一致。
4. 在最终给出允许合并的结论以前，对 R 和实际写入者补一次必要的状态一致性核对。对已观察到的变化，按未完成、Re-run 或读取不一致处理。
5. 明确 `external_id` 是否记录 `attempt`。可以保留当前字段格式，但必须说明如何从运行记录证明这个结果属于允许采信的 attempt。
6. 同步 AC-15、ADR 0026 和 M 系列测试。

至少增加以下场景。

| 场景 | 期望 |
| --- | --- |
| 初次读取 R 是首次成功，列表中 R 已经是第 2 次 attempt、正在运行 | 不合并 |
| 初次读取 R 是首次成功，列表中 R 已经是第 2 次 attempt、失败 | 不合并 |
| 初次读取 R 是首次成功，随后读取到的 job 属于另一次 attempt | 不合并 |
| R 的单独查询成功，但限定范围的完整列表中没有 R | 读失败或状态不一致，不合并 |
| 实际写入者 F 在读取运行信息和 job 之间被 Re-run | 不合并 |
| 所有信息来自同一 attempt，其他条件均满足 | 照常判断 |

GitHub 官方依据见 [Variables reference](https://docs.github.com/en/actions/reference/workflows-and-actions/variables)、[REST API endpoints for workflow runs](https://docs.github.com/en/rest/actions/workflow-runs) 和 [List jobs for a workflow run attempt](https://docs.github.com/en/rest/actions/workflow-jobs#list-jobs-for-a-workflow-run-attempt)。

### R7-02 [P2] `GITHUB_TOKEN` 的 REST 主额度耗尽以后，不能同时满足写前复核 `main` 和照常写 `pending`

**位置**

- `lld-opus.md:294-295,315,319-335,343`
- `api-opus.md:28-30,47-53`
- `tdd-opus.md:95,103,120,124`
- `ac-opus.md:21`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:26-27`

**问题**

第七版已经正确区分 gate App 的写入额度和 `GITHUB_TOKEN` 的读取额度，但仍有两项要求不能同时执行。

`lld-opus.md:315` 要求第 7 步写“没算到”以前必须重新读一次当前 `main`。

`api-opus.md:29` 指定这个请求使用 `GITHUB_TOKEN`。

与此同时，`lld-opus.md:333` 和 `api-opus.md:52` 规定 `GITHUB_TOKEN` 用完以后，已经在算的 PR 当成没算到，第 7 步照常用 gate App 写结果。

考虑以下状态。

| 项目 | 当前状态 |
| --- | --- |
| `GITHUB_TOKEN` REST | 剩余 0，尚未到 `x-ratelimit-reset` |
| `GITHUB_TOKEN` GraphQL | 仍有额度 |
| gate App | 仍有超过 200 次可用额度 |
| 目标 PR | 原来有通过，需要改写为 `pending` |
| `main` | 第 7 步写前尚未重新确认 |

此时程序有三个选择。

- 继续请求 `GET /branches/main`，违反主额度耗尽后的停止要求。
- 不重新确认 `main`，直接用 gate App 写 `pending`，违反每批写前核对版本的要求。
- 停止写入、保留旧结果并把运行标成失败，违反目前 G-88 和第 333 行要求照常执行第 7 步的描述。

同样的问题也出现在第 7 步写前确认 `main` 的那个请求本身返回主限流时。

`GITHUB_TOKEN` 的 GraphQL 额度耗尽则不同。只要 REST 仍可用，可以继续完成 `main` 版本核对，再用 gate App 写入。这两个场景必须拆开。

**要求修改**

1. 分别规定 `GITHUB_TOKEN` REST、`GITHUB_TOKEN` GraphQL、gate App REST 三份额度耗尽时的行为。
2. `GITHUB_TOKEN` REST 已耗尽，且无法取得新的 `main` 版本确认时，不再要求本批次照常写入。可以等待到恢复时间以后重新确认，或者停止、保留原结果并标记运行失败。
3. 若使用其他独立的只读来源核对 `main`，必须在 API 文档中写清身份、权限、额度和读取失败的处理。不应为此直接扩大 gate App 的权限。
4. 区分达到预留停止线与实际已经耗尽额度。前者可以安排必要的收尾读取，后者没有这个保证。
5. G-88 拆成 REST 和 GraphQL 两类，并补充第 7 步版本核对本身被限流、同时命中主限流和次级限流等组合。

GitHub 官方的 [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 要求主额度耗尽后等待恢复时间。[Get a branch](https://docs.github.com/en/rest/branches/branches#get-a-branch) 也支持在访问公开资源时采用独立的未认证读取路径，但是否采用需要契约明确决定。

### R7-03 [P2] 次级限流的等待仍可能在下次自动运行中提前结束，持续限流时的退避也不完整

**位置**

- `lld-opus.md:145-146,171-172,333-335,341`
- `api-opus.md:47-53,207`
- `tdd-opus.md:99,120-126,274,278`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:23,27,39`

**问题一：超过 job 时间上限时，下一次运行仍可能提前发送请求。**

G-106 规定遇到 `retry-after: 3600` 时，等待到 60 分钟 job 只剩 5 分钟，再结束并提示 Owner 停用两个 workflow。

即使假设限流发生在 job 刚开始时，最长等待也只有：

```text
(60 - 5) × 60 = 3,300 秒
```

与服务器要求等待的 3,600 秒之间仍有至少 300 秒的空档。

若限流在 job 已经执行 20 分钟以后发生，空档还会更长。

排队中的下一次运行在前一次结束以后即可获得执行机会。Owner 尚未看到摘要或还没有完成停用操作时，新的请求已经可能发出。

**问题二：两个 workflow 的并发组不同。**

`review-gate` 使用 `review-gate` 组，`board-sync` 使用 `board-sync` 组。

其中一个 job 在等待时，另一个 workflow 仍能运行。对于同一仓库共用的 `GITHUB_TOKEN` 额度，单个并发组不能提供跨 workflow 的停止保证。

不要求两个 workflow 的所有限流状态一律互相传递。需要明确哪些限制由它们共用，以及共用限制如何执行。

**问题三：有 `retry-after` 时没有递增退避，第四次失败以后没有跨运行等待。**

第 334 行只在没有 `retry-after` 时采用 60、120、240 秒。

如果连续多次收到相同的短 `retry-after`，目前的规则会让每次等待保持相同长度。第四次直接结束，新的运行还可能立即重新开始。

GitHub 的官方说明另外要求持续出现次级限流时增加退避时间，并限制重试次数。

**问题四：同时出现多种恢复时间时，测试还不够明确。**

`api-opus.md:47` 已写明取最晚的恢复时间，但 G-105 只明确等待 120 秒，随后按主额度耗尽处理。

需要增加 `x-ratelimit-reset` 晚于 `retry-after`、早于 `retry-after` 两种具体 fixture，避免实现只使用其中一个值。

另外，`lld-opus.md:172` 中每分钟 300 点的计算只能说明低于该项 GraphQL 点数限制。GitHub 还存在内容创建频率等次级限制。B-39 的 300 张新卡需要 600 次 mutation，不能仅凭每秒一次就推导所有次级限制都不会触发。

**要求修改**

1. 明确每种可复用凭据或共享额度的最早恢复时间，以及当前 job 无法等待到该时间时，下一次运行如何继续服从该时间。
2. 选择可执行的恢复方式。例如保存不包含凭据的限流时间标记，或者建立其他可靠的自动停止机制。若采用人工停用，应说明在人工完成以前如何阻止排队中的自动运行提前重试。
3. 连续次级限流的等待采用有上限的递增退避，同时不得短于服务器要求的等待时间。
4. 第四次限流结束时，同样处理仍然有效的 `retry-after` 和 `x-ratelimit-reset`。
5. 同时命中主限流和次级限流时，明确等待结束后是重新确认额度、结束运行，还是继续处理其他仍有额度的凭据。
6. 添加跨运行、跨 workflow 和多种恢复时间的 fixture，并把 B-39 的假设限定在所计算的点数限制内。

官方依据见 [Rate limits for the REST API](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 和 [Rate limits and query limits for the GraphQL API](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api)。

### R7-04 [P2] 目标 PR 的启动额度保证遗漏共同读取成本，gate App 的请求上限也没有覆盖分页和多个结果

**位置**

- `lld-opus.md:297-305,315-324,331,396`
- `api-opus.md:5,28-43,235-238`
- `tdd-opus.md:76,97,106-108,110,115-119,161-162`
- `ac-opus.md:21`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:27,36`

**问题一：启动时达到目标 PR 的成本上限加 200，仍可能在目标 PR 开始前触发停止线。**

第 320 行按三轮读取计算的单个 PR 最大 REST 成本，在以下前提下计算正确。

- 打开的 PR 不超过 100 张。
- 文件 3,000 个。
- 提交和 Review 各需三页。
- 有三个原稿候选提交。
- 最多三轮读取。

```text
3 × (1 + 30 + 3 + 3) + 3 + 2 × (1 + 1) = 118
```

第 324 行进一步声称，R 开始时 REST 剩余够这个 PR 的上限加 200，就一定能先完整算完目标 PR。

取启动额度为 320 次，已经比 118 加 200 多两次。

在开始计算目标 PR 以前，最少还要读取：

| 共同请求 | 次数 |
| --- | ---: |
| 当前 `main` | 1 |
| 本次 workflow run | 1 |
| 打开的 PR 列表 | 1 |
| 关闭的 PR 列表 | 1 |
| 合计 | 4 |

然后读取目标 PR 自身一次，取得 `changed_files` 和 `commits`。

```text
320 - 4 - 1 - 200 = 115
```

此时，即使已经扣掉目标 PR 的第一次读取，剩余的最坏成本仍为 117。

```text
115 < 117
```

按第 322 行的停止线，目标 PR 应进入“没算到”。按第 324 行的启动保证，却必须完整算完。

这个反例不需要其他 workflow 抢占额度，也不需要重试或输入变化。

**问题二：每个 head 两次列请求没有覆盖多个 suite 和分页。**

`api-opus.md:42` 要求先列所有 gate App 的 suite，再列每一个 suite 内的全部同名检查，列表接口 `per_page=100`。

`lld-opus.md:321-324` 却仍然把每个 head 两次请求写成预算依据，并将它用于目标 PR 的保证条件。

例如：

- 只有一个需要处理的 head。
- gate App 还有 202 次额度。
- 该 head 有一个 gate App 的 suite。
- suite 中有 101 个同名 check runs，需要两页。

实际预读至少三次。

```text
202 - 1 - 2 = 199
```

已经低于第 322 行规定的 200 次停止线。

之后还要更新多个已有结果，写入成本也显然超过一个请求。多个 suite、某次 PATCH 回应丢失后重新分页读取，也会使第 321 行“一个 head 最多再加 4 次”的上限失效。

这种情况的频率可以很低，但当前文档明确支持重复检查修复，也要求在已有较多 suite 时保证读取完整，因此不能把正常情况的成本当成全部输入条件下的上限。

**要求修改**

1. 把“运行开始时额度足够”的判断改成扣除共同读取、已发生的作废处理、预读检查结果等必要成本以后，再判断目标 PR 的剩余预算。
2. 明确 118 或约 120 次只对应单个 PR 在所列条件下的读取成本。
3. gate App 按实际 suite 页数、check run 页数、待 PATCH 的结果数和可能的恢复读取计算成本。
4. 允许设置明确的历史检查数量上限或保守停止条件。无法在剩余额度内完成时，标记运行失败或按规定降级，不承诺一定能完成。
5. 区分通常容量估算与机器保证。同步第 396 行、AC-15 和 ADR 0026。
6. 增加启动额度恰好等于上限加 200、共同请求超过预期、多个 suite、101 个同名结果、多个 PATCH 分别需要恢复读取等测试。

本项不要求重新引入全量成功条件。第七版已经解决的分批成功机制应当保留。

### R7-05 [P2] 同一次运行中已经写过的 SHA 再次成为写入目标时，缓存和不确定 POST 的确认条件不完整

**位置**

- `lld-opus.md:303-318,326-331,343,374-380`
- `api-opus.md:42-43`
- `tdd-opus.md:35-36,89,106-108,115-118,156`
- `ac-opus.md:21`

**问题**

第七版已经修复重新分组后从来没有列过的新 SHA 的问题。

仍需处理另一种情况。某个 SHA 在本次运行中已经列过，而且已经写过，随后又成为新的写入目标。

例如：

1. PR A 的 head 是 H1，PR B 的 head 是 H2。
2. 第 4 步确认 H1 上没有 gate App 的结果，将空列表记入进程内记录。
3. A 完整通过，程序在 H1 上 POST 了检查 X。
4. 计算 B 时发现 B 也推到了 H1。
5. 重新分组，H1 现在应写成 `state=shared`。

第 316 行要求查询第 4 步保存的记录，并且已经列过的 SHA 不用每次重新列出。

但目前没有明确规定第 3 步成功 POST 以后，必须把返回的检查 X 加入 H1 的记录。若记录仍为空，第 5 步会再次 POST。

此外，第 317 行对新建结果回应丢失的确认条件为：

> 有 `external_id` 里带着这次运行编号的，就当写好了。

在上面的例子中，原来 A 的通过和后来要写的 `shared` 有相同的运行编号。

如果第二次 POST 没有成功，重新列出时仍然能看到第一次写入的 X。只核对 `run` 就可能把原来 A 的通过误认成已经写好的 `shared`。

第七版的合并前共用提交核对能够挡住仍然有两张 PR 使用该提交的情况，但不能因此宣称本次运行已经成功写完全部必要结果。规则集看到的旧通过也可能仍然存在。

**要求修改**

1. 将第 4 步的记录定义为随本次运行持续更新的状态。
2. POST 成功后登记返回的 `check_run.id` 和实际内容；PATCH 成功后更新对应记录。
3. 重新列出成功后，用完整的新列表替换旧记录。无法确认当前列表是否有效时，将其标为不可采信。
4. 同一 SHA 因重新分组、作废、共用或其他原因再次写入时，使用更新后的记录。必要时重新列出。
5. POST 回应丢失后，不能只比对 `run`。还要确认对应的 PR、base、head、`state`、结论及本次预期写入内容。存在同一运行早先写出的不同结果时，应继续核对或判定失败。
6. 对保留已有失败结果的第 7 步，明确同一 SHA 上通过和失败混合时不得保留任何仍然有效的旧通过。

补充以下组合测试。

| 场景 | 期望 |
| --- | --- |
| H1 最初没有结果，A 成功 POST，随后 B 也推到 H1 | 更新 A 创建的检查为 `shared`，不重复 POST |
| 上述 `shared` 写入回应丢失，重新列出只有 A 的旧通过，运行编号相同 | 不得认作 `shared` 已写成功 |
| 一个 SHA 本次运行已经 PATCH，随后再次成为写入对象 | 使用更新后的状态 |
| 同一 SHA 上已有通过和失败混合，额度不足进入第 7 步 | 不得留下旧通过并把运行标为成功 |
| 重新查询得到本次预期写入的完整结果 | 可以认作已写成功 |

### R7-06 [P2] 机器人账号查询始终不可读时，首次登记与 E-5 的成功条件存在循环依赖

**位置**

- `lld-opus.md:8-10,91-116,205,362-365,462,468,482,499,511-512`
- `api-opus.md:211-221`
- `tdd-opus.md:60,217-232,304-305,308`
- `ac-opus.md:10`
- `docs/adr/0024-role-github-apps-and-native-review-opus.md:15-20`

**问题**

本轮已经解决“只有 neon 的记录却验证三个角色”的问题。

现在需要进一步区分两件事。

- 已经填好 `bot_id`，需要独立验证它是否正确。
- 从未取得过 `bot_id`，需要首次发现并登记它。

LLD 的设置单要求先填好四个 App 的相关编号。`--scope ids` 对已经登记 App、但 `bot_id` 为 null 的角色以 1 退出。

另一方面，若 `GET /users/{slug}[bot]` 对某个私有 App 始终返回 `403` 或 `404`，当前文档为取得真实作者记录安排的最晚步骤是 E-5。

E-5 又要求以下行为成立。

- neon 的批准能够使普通风险 P3 通过。
- astra 的批准能够使已经升级为高风险的 P3 通过。
- 对应角色的批准撤销、重新批准能够正确改变结果。

`lld-opus.md:116,362` 则规定，角色表中编号没有填好的 Review 不计入批准。角色表从可信 `main` 读取，不能在探针分支直接改成刚刚发现的值。

因此如果 neon 的编号最初不可取得，E-1 录下真实编号以后，还需要先更新 `main` 上的角色表，才能继续要求 9.2 中 neon 的批准让 gate 通过。

如果 astra 的编号最初不可取得，E-5 第一次取得 astra 的真实作者记录时，程序仍然不会把它计入批准。当前 E-5 期望的状态转换无法在一次连续实验中完成。

**要求修改**

1. 在设置单和探针之间补充首次取得 `bot_id` 的流程。
2. 优先从已经存在的可信账号信息取得编号。如果该路径不可用，允许使用独立的、无需 gate 判定通过的探针 Review 取得实际作者记录。
3. 取得编号以后，经受审阅的配置单更新 `main` 上的角色表，再重新运行 `--scope ids` 和后续依赖身份的正式探针。
4. 如果复用 E-1 或 E-5 的首次提交，应明确这一轮只用于发现身份，登记完成以后从干净前提重新执行功能验收。
5. 首次登记完成以前，AC-4 保持待验收。不得放宽 `bot_id` 的核对，也不得用 `app_id`、安装编号或名字代替。
6. 增加三个机器人接口从首次安装到验收始终不可读、只有 astra 不可读、配置更新以后重新执行 E-5 的测试流程。

本项可以保留现有逐角色证据复用的设计，只需补齐首次登记和重新验证的阶段。

### R7-07 [P2] 可信副本负向验收 C-1a 会先改变被检查副本，不能证明错误工作区被拒绝

**位置**

- `lld-opus.md:184-199,417-418,454-458`
- `tdd-opus.md:165-177,195,225-226`
- `hld-opus.md:38`
- `CONTRIBUTING.md:116,130`

**问题**

第七版已经明确带真实凭据的三个脚本只从专用可信 clone 运行。

但是 C-1a 的测试步骤为：

> 在作者的 PR 分支工作区里照着跑核对的几行。

预期是 `rev-parse HEAD` 和远端 `main` 对不上，因此不启动。

LLD 第 5 节给出的这几行中，在读取 HEAD 以前已经执行了：

```sh
git -C "$copy" fetch --quiet origin main
git -C "$copy" checkout --quiet --detach FETCH_HEAD
```

这里有两种解释，均无法复现 C-1a 的预期。

**第一种，`$copy` 仍指向正确的独立可信副本。**

从 PR 工作区的 shell 执行这些命令，实际核对的是独立可信副本。正常情况下结果应当通过，与 C-1b 相同。

**第二种，`$copy` 被错误指定为作者的 PR 工作区。**

若该工作区干净，而且 fetch、checkout 都正常完成，则核对 HEAD 以前已经切换到 `main` 的提交。

此时：

- 原来的 PR 分支已经不再是当前检出的提交。
- `rev-parse HEAD` 可以与远端 `main` 一致。
- `status` 可以没有输出。
- C-1a 所要求的提交不一致并不会发生。

这还会改变本来只用于开发或审阅的工作区状态。

C-6 又引用 C-1a 作为正式设置验收误用开发副本时的拒绝依据，因此该问题已经影响高权限凭据的验收契约。

**要求修改**

1. 将可信副本的初始化、更新和启动前只读核对分成独立步骤。
2. 在执行更新以前，确认目标是预先约定的独立可信副本。不能对任意传入的开发工作区直接执行更新流程。
3. C-1a 只对错误工作区执行不会切换提交的检查，验证其路径或身份不符合要求、HEAD 不符等条件能够拒绝启动。
4. 增加错误工作区刚好干净且 HEAD 恰好等于 `main` 的场景，核实专用副本要求如何执行。
5. C-1b 继续验证可以从 PR 工作区的 shell 按正确路径启动独立可信副本。
6. C-6 明确误用开发工作区时，不能使用真实 Owner 令牌尝试验证拒绝行为。使用测试凭据或启动前的独立检查完成负向验收。
7. 所有启动前必要命令异常退出时均停止，不能只检查命令是否打印了内容。

本轮没有实际执行 checkout。以上结论来自对命令顺序和引用目标的静态核对，符合本轮只读要求。

### R7-08 [P2] E-19 临时修改的是仓库级合并设置，异常收尾没有恢复这一项

**位置**

- `tdd-opus.md:210,300,322-323`
- `lld-opus.md:360,437,464,472,529-539`
- `docs/adr/0025-rulesets-board-and-milestones-opus.md:32`
- `CONTRIBUTING.md:80,84`
- `.github/pull_request_template.md:58-60`

**问题**

本轮新增 E-19，要求 Owner 在探针期间临时把仓库设置 `merge_commit_message` 从 `PR_TITLE` 改成 `PR_BODY`，观察预填内容、确认设置比对报告差异，再改回 `PR_TITLE`。

这个场景可以验证默认合并信息变化产生的影响，但它修改的是仓库级设置。

临时规则集 T 和探针分支不能把这项设置的影响限制在探针 PR 上。实验期间其他真实 PR 打开合并框时，也可能取得 PR 正文作为默认合并信息。

`lld-opus.md:529-539` 已经规定探针正常结束、中途停止或者 Owner 断开时的统一收尾，包括恢复 App 权限、重新启用 workflow、删除探针分支和临时规则集。

该清单没有包含 E-19 改动的仓库级合并设置。

如果测试中途失败，或在改成 `PR_BODY` 以后断开，后续真实 PR 的默认合并信息就可能与本节点规定的设置不一致。第 360 行依赖的“预填正文是已经检查过的 PR 标题”这一前提也不再成立。

**要求修改**

1. E-19 开始以前记录实际 `merge_commit_title`、`merge_commit_message` 及预期值，原设置已经存在异常时先停止测试。
2. 明确实验时间和影响范围，实验期间不执行其他真实 PR 合并。
3. 将恢复仓库级合并设置加入 9.5，覆盖正常完成、中途失败、断开和后续恢复。
4. 恢复后从可信副本执行 `check_settings.py --scope rules`，确认该项已经恢复且必要设置一致。
5. 恢复未完成或无法确认时，不将探针及相关验收判为通过，并在下一次真实合并以前优先恢复。
6. 也可以将修改仓库设置的负向验证放在隔离的测试仓库，当前仓库保留配置比对和合并框只读确认。

仓库级合并配置的官方说明见 [Configuring commit merging for pull requests](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/configuring-commit-merging-for-pull-requests) 和 [REST API endpoints for repositories](https://docs.github.com/en/rest/repos/repos)。

### R7-09 [P3] 建议把 workflow path 和查询截断时的真实响应形状加入探针

**位置**

- `lld-opus.md:267-269,419-420,522-526`
- `api-opus.md:233-242`
- `tdd-opus.md:138,146,160,319-320`

**问题及建议**

第七版合并前核对要求 R 的 `path` 精确等于 `.github/workflows/review-gate.yml`。

GitHub 当前 [Get a workflow run](https://docs.github.com/en/rest/actions/workflow-runs#get-a-workflow-run) 和 [List workflow runs for a workflow](https://docs.github.com/en/rest/actions/workflow-runs#list-workflow-runs-for-a-workflow) 的官方示例中，存在带 `@main` 后缀的 workflow path。

官方示例不足以证明本仓库实际的 `workflow_dispatch`、`workflow_run` 和 `issues` 事件一定使用这种格式。当前的精确比较属于保守拒绝，但若实际返回格式不同，可能造成正常的 R 无法通过核对。

建议 E-16、E-17 增加以下原始字段的记录。

- 运行详情和运行列表里的 `path`。
- `workflow_id`、`head_branch`、`head_sha`、`event`。
- 不同 attempt 下的路径和提交字段。
- relay 事件中 `workflow_run.path` 的实际形式。

如需支持带 ref 的格式，应仅接受经过验证的文件路径和允许的 ref，避免用简单字符串前缀匹配放宽工作流身份核对。

另一个需要实测的边界是按 `head_sha`、`created` 查询超过 1,000 个匹配对象时，真实回应中的 `total_count` 是否始终保留完整匹配数量。官方文档明确了返回上限，没有在本轮取得的说明中找到对所有截断状态下计数字段的完整保证。

当前 M-29 可以继续作为 fixture。后续若发现接口会同时截断计数，应对刚好返回 1,000 条且无法证明完整性的情况保守拒绝，或进一步缩小查询区间。

本项作为实现阶段的兼容性验证建议，不单独阻塞批准。

### R7-10 [P3] 少数流程表述和人工合并测试仍可再统一

**位置**

- `docs/00-workflow/collaboration-process-opus.md:143,157`
- `docs/00-workflow/agent-workflow.md:65`
- `CONTRIBUTING.md:80,84`
- `.github/pull_request_template.md:58-60`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:3,27,38`
- `lld-opus.md:326-331,343,436-448`
- `tdd-opus.md:295-296,322-323`
- `CHANGELOG.md:26`

**建议**

1. 流程文档第 143 行把没有取得“可以合并”的情况概括为重新手动运行。LLD 7.7 已经区分“等一下”、重新核对、等待额度恢复、重新手动运行和直接交给 Owner。建议流程入口改为明确引用这些分支，避免把“等一下”也执行成再次触发 workflow。
2. ADR 0026 的状态摘要使用“只要要合的 PR 算完了运行就算成功”。LLD 第 343 行仍要求其他必要的作废、写入和未计算对象处理成功。建议把摘要改成“未计算对象已按规则处理成功时，允许分批运行成功，目标 PR 仍须完整通过”。
3. `CONTRIBUTING.md:80` 中“由审阅位检查查”可以整理为“由审阅位检查核对”。
4. E-19 验证了默认合并信息变化，E-20 验证了误关恢复。建议再补一项合并人主动在最终标题或正文加入关闭关键字、提交以前发现并删除的演练，覆盖上一轮提出的手工编辑场景。
5. `CHANGELOG.md:26` 中“每个角色的机器人账号编号都要有自己的 Review 记录”比 AC-4 的替代验收条件更绝对。可以说明这些记录用于逐角色核对，尤其是机器人账号接口读不到时的独立证据。

本项属于一致性和可维护性建议，不单独阻塞批准。

## 五、实际执行的检查

### 5.1 Git 范围、提交和工作区

工作目录为 `<review-root>`。

实际执行了以下只读核对。完整 diff 在 `python3 -B -c` 启动的进程中通过 Git 读取，逐个解析 hunk，并将新增行和上下文行与当前文件对应位置逐行比较。

```sh
git rev-parse HEAD origin/main
git merge-base origin/main HEAD
git status --short --branch
git --no-optional-locks status --short --branch
git log --format='%h %s' origin/main..HEAD

git diff --shortstat d4edc0b..47b2c11
git diff --shortstat 47b2c11..HEAD
git diff --shortstat d4edc0b..HEAD
git diff --stat origin/main...HEAD

git diff d4edc0b758f98cfccc10f49a5e22a2389dedfc8c..9b3864fd68b128bf70de4e5993c300fb269c676f
git diff c72450be0b9b67fbfc0ef5c8c81395285f41df61...9b3864fd68b128bf70de4e5993c300fb269c676f

git diff --check d4edc0b758f98cfccc10f49a5e22a2389dedfc8c..9b3864fd68b128bf70de4e5993c300fb269c676f
git diff --check c72450be0b9b67fbfc0ef5c8c81395285f41df61...9b3864fd68b128bf70de4e5993c300fb269c676f
```

| 检查 | 实际结果 |
| --- | --- |
| HEAD | `9b3864fd68b128bf70de4e5993c300fb269c676f`，与指定值一致 |
| `origin/main` | `c72450be0b9b67fbfc0ef5c8c81395285f41df61`，与指定值一致 |
| merge base | 与指定基线一致 |
| `d4edc0b..47b2c11` | 3 个文件，新增 1,141 行，删除 1 行 |
| `47b2c11..9b3864f` | 14 个文件，新增 248 行，删除 113 行 |
| 本轮完整增量 | 2 个提交，17 个文件，新增 1,389 行，删除 114 行 |
| 整个 PR | 12 个提交，33 个文件，新增 6,788 行，删除 37 行 |
| 两组完整 diff 的进程内逐行核对 | 通过，文件数、增加及删除行数与 Git 统计一致 |
| 两次 `git diff --check` | 退出码均为 0，无差异格式错误 |
| 工作区 | 检查前后均为 `## HEAD (no branch)`，没有文件变更 |

提交历史如下。

```text
9b3864f docs: order runs by job start and bound the merge check window-opus
47b2c11 docs: store the round-six reviews of PR 13-opus
d4edc0b docs: run merge checks from a trusted copy and queue the gate fairly-opus
5538f02 docs: store the round-five reviews of PR 13-opus
325db4e docs: recompute before every merge and bound the gate's budgets-opus
aafef63 docs: store the round-four reviews of PR 13-opus
9c09f73 docs: tie gate results to their PR and add a merge-time check-opus
db44880 docs: store the round-three reviews of PR 13-opus
33c774c docs: recompute the review gate from live state on every run-opus
b8f0d14 docs: store the round-two reviews of PR 13-opus
8747d52 docs: address both PR 13 reviews and keep credentials on main-opus
2dc253d docs: carry the workflow on GitHub issues, reviews and rulesets-opus
```

12 条 commit subject 均以 `-opus` 结尾。

`47b2c11` 的文件范围确认为第六轮两份审阅原文与 `docs/README.md`。`docs/README.md:74` 已登记这两份报告，第 92 行保留本节点文档入口。

`9b3864f` 修改的 14 个文件与任务描述一致。本轮另外核对了整个 PR 中的根目录入口、AGENTS、ADR 0021 和 0023 的修订说明、PR 模板、现有 CI、节点文档、历史意见处理记录及文档检查脚本。

报告中的文件行号均使用 `grep -n` 或 `sed -n` 核对。

直接运行 Git 时，系统工具出现只读沙箱禁止创建缓存的提示。相关 Git 命令正常完成，未影响提交范围、diff 和工作区状态核对。

### 5.2 指定文档检查

工作目录为 `<review-root>`。

执行命令：

```sh
python3 -B tools/docs/check_workflow_docs.py
```

退出码为 `0`。

完整输出如下，保留原始 warning。

```text
links: ok
  warning: found only from the repository root, broken on GitHub: docs/04-reviews/github-native-workflow-rereview-neon.md -> docs/adr/0026-credentials-only-in-reviewed-main-opus.md
flow chart in prose: ok
flow chart in diagrams: ok
retired rules: ok
templates: ok
chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 127
```

**文档检查通过，包含 1 条非阻塞 warning。**

该 warning 来自历史审阅原文中的仓库根目录相对链接。检查脚本在审阅归档的限定 fallback 中找到了目标文件，同时保留该链接在 GitHub 页面无法正确解析的提示。

行为符合 `tools/docs/check_workflow_docs.py:274-336,496-524` 和 `tdd-opus.md:289-294` 约定。本轮不要求修改存档的历史审阅原文。

### 5.3 文档检查脚本的进程内回归

使用 `python3 -B -c`、`runpy.run_path` 和 `unittest.mock.patch` 为脚本提供合成文本，全部在进程内完成，未创建临时 Markdown 文件。

退出码为 `0`。

实际检查范围为 `tools/docs/check_workflow_docs.py:41-47,160-169,376-382` 中的五份规则文件和 PR 模板。

第六、七轮登记的六条旧说法为：

```text
连着几次都过期
跑完用只读的 `tools/github/merge_check.py`
用 `tools/github/merge_check.py` 核对
- [ ] commit 信息里没有 Closes
重来三次
只从干净的 `main` 副本运行
```

正向样例为：

```text
从可信副本跑只读的 `tools/github/merge_check.py`
第一次也算，一共最多三次
只从可信副本运行
```

进程内回归结果如下。

```text
D-11: 36/36; D-12: 18/18
D-5..D-10: 7/7
```

| 检查 | 结果 |
| --- | --- |
| 六条旧说法分别置入五份规则文件和 PR 模板 | 36 组均正确报错 |
| 三条现行说法分别置入五份规则文件和 PR 模板 | 18 组均未误报 |
| 审阅存档有效的仓库根目录相对链接 | 通过，保留 warning |
| 审阅存档使用 `./CONTRIBUTING.md` | `missing file` |
| 审阅存档使用 `../CONTRIBUTING.md` | `missing file` |
| 以 `/` 开头的有效仓库根目录链接 | 通过，无 warning |
| 编码后解析到仓库外的链接 | `outside repository` |
| 普通节点文档使用仅仓库根目录 fallback 才能找到的链接 | `missing file` |
| 审阅归档 fallback 找到文件但锚点不存在 | `missing anchor`，保留 warning |

共 61 组检查符合预期。未发现本轮文档检查脚本修改引入的阻塞性回归。

### 5.4 规则集、CI 与 GraphQL 静态核对

使用 `python3 -B -c` 在内存中解析 LLD 第 6 节 JSON、当前 CI 文件和 API 文档中的 GraphQL 查询。

退出码为 `0`。

实际输出如下。

```text
contexts ['repo-hygiene', 'enrichment-unit-tests', 'mysql-migrations', 'ai-service', 'business-api-verify', 'web'] ['merge']
queries 6 pageInfo 6 board rateLimit 5
```

| 检查 | 结果 |
| --- | --- |
| LLD 规则集 JSON | `json.loads` 解析成功 |
| `allowed_merge_methods` | `["merge"]` |
| 必过 CI context | 六项与现有 CI job 名称完全一致，顺序一致 |
| CI 的 `pull_request` 目标分支 | `[main]` |
| CI 的 `push` 分支 | `[main]` |
| GraphQL 查询 | 6 段全部包含 `pageInfo` |
| 看板查询 | 5 段全部包含 `rateLimit { cost remaining resetAt }` |
| 看板首页查询 | 包含 `totalCount` |
| 探针 T | LLD 9.3 明确排除六项 CI，9.4 沿用 |
| 逐角色身份记录 | E-1 覆盖 neon，E-5 覆盖 opus 和 astra |

对应配置见 `lld-opus.md:213-245,511-518`、`api-opus.md:57-72,95-201` 和 `.github/workflows/ci.yml:3-8,18-19,126-127,172-173,291-292,311-312,333-334`。

本项验证的是规则集 JSON 语法、CI 名称和触发范围，以及 GraphQL 查询的静态结构。没有向 GitHub 提交查询，没有使用实际 GraphQL schema 执行验证。

### 5.5 job 顺序、运行窗口和 Re-run 的内存推演

依据 `lld-opus.md:295,419-432` 和 `tdd-opus.md:132-163`，使用 `python3 -B -c` 建立最小状态模型。

退出码为 `0`。

固定 R 的创建时间为 10，job 开始时间 S 为 12，首次执行成功，目标 PR 上的通过由 R 写入。

| 场景 | 按当前规则推演 |
| --- | --- |
| F 创建于 9，实际开始于 23，执行失败 | 拒绝 |
| F 创建于 9，与 R 的 job 同秒开始 | 拒绝 |
| F 在 R 以前已经执行并失败结束，R 随后完整重算 | 可以继续判断 |
| 初次读取 R 是 attempt 1 成功，窗口列表中 R 已变成 attempt 2、`queued` | 排除 R 后仍可能允许 |
| 初次读取 R 是 attempt 1 成功，窗口列表中 R 已变成 attempt 2、`in_progress` | 排除 R 后仍可能允许 |
| 初次读取 R 是 attempt 1 成功，窗口列表中 R 已变成 attempt 2、`failure` | 排除 R 后仍可能允许 |

后三种情况的额外核对输出如下。

```text
queued other runs: 0 writer matches R: True R unchanged: False
in_progress other runs: 0 writer matches R: True R unchanged: False
failure other runs: 0 writer matches R: True R unchanged: False
```

这说明运行编号一致不能证明本次观察到的 R 仍然是先前已经验证的那一次执行，对应 R7-01。

运行列表和时间边界推演如下。

| 输入 | 结果 |
| --- | --- |
| 999 个运行 | 10 页，按其他条件继续核对 |
| 1,000 个运行 | 10 页，按当前契约继续核对 |
| 1,001 个运行 | 超出上限，拒绝合并 |
| 创建到运行开头经过 21,599 秒 | 未超过 6 小时 |
| 经过 21,600 秒 | 正好 6 小时，可以继续 |
| 经过 21,601 秒 | 超过 6 小时，不写结果 |

1,000 条运行的边界仍需以真实 `total_count` 响应形状验证，见 R7-09。

### 5.6 分批计算、停止线和退避时间的内存推演

使用第六轮的容量输入，以及第七版新增的停止条件进行 `python3 -B -c` 推演。

退出码为 `0`。

#### 第六轮 13 张大型 PR 反例

固定以下输入。

- 13 张本仓库 PR，head 各不相同。
- 每张修改 3,000 个文件。
- 提交和 Review 各一页。
- 没有原稿候选提交。
- 输入稳定，每张按实际两轮共 68 次 REST 计算。
- 每次从 1,000 次额度开始，先扣四次共同读取。
- 单个 PR 的三轮保守预算为 109 次。
- 预留 200 次。
- gate App 正常，未计算对象的必要写入全部成功。

三次推演结果如下。

```text
batch 1 11 pending 2 rem 248 target allow reject
batch 2 11 pending 2 rem 248 target allow reject
batch 3 11 pending 2 rem 248 target allow reject
```

其中 `allow` 表示目标 PR 完整通过时可以继续合并核对，`reject` 表示目标 PR 自身处于 `pending` 时拒绝。

该反例已经不再造成所有手动运行必然失败。分批成功的主要修改有效。

#### 新增的额度边界反例

| 场景 | 推演结果 |
| --- | --- |
| 最大输入、三轮读取、三个原稿候选 | 118 次 REST |
| 开始时剩 320 次，四次共同读取、一次目标 PR 读取并预留 200 | 实际可用 115 次，剩余最坏成本 117 次 |
| 关闭列表需要两页 | 实际可用 114 次 |
| 关闭列表需要三页 | 实际可用 113 次 |
| gate App 剩 202 次，一个 suite 中有 101 个同名结果 | 预读需要三次，剩 199 次，低于停止线 |
| `retry-after=3600`，job 最长 60 分钟并预留 5 分钟收尾 | 最少还有 300 秒等待时间未覆盖 |
| 新增 300 张卡且每张都设置一次 Status | 共需 600 次 mutation |

上述结果支持 R7-03 和 R7-04。

所有推演均为文档规则的最小状态模型，没有使用任何实际 GitHub 额度，也没有把推演结果作为真实接口测量值。

### 5.7 Python 启动环境检查

使用 `python3 -B -E -s -S -c` 读取解释器 flags，检查 `site` 是否加载、模块搜索路径中是否包含 site-packages，并在进程内导入 `ssl`、`json` 和 `urllib.request`。

退出码为 `0`。

```text
1 1 1 False False
```

| 检查项 | 结果 |
| --- | --- |
| `sys.flags.ignore_environment` | 1 |
| `sys.flags.no_user_site` | 1 |
| `sys.flags.no_site` | 1 |
| `site` 已加载 | 否 |
| 搜索路径包含 site-packages | 否 |
| 指定标准库模块能够导入 | 是 |

与第六轮的启动状态相比，增加 `-S` 已经解决当时实际观察到的 `site` 初始化问题。

本次只检查当前解释器的启动状态，没有使用真实凭据，也没有发起 HTTPS 网络请求。Owner 的 Mac 和云端会话对 GitHub 的证书验证仍由 C-5 实测。

### 5.8 本轮未执行的操作

- 未修改、新建或删除任何仓库文件。
- 未切换提交，未执行 commit、stash、reset、clean 或 push。
- 未使用 GitHub 凭据，未登录 GitHub。
- 未调用 GitHub 仓库 REST API、GraphQL API 或任何写入接口。
- 未提交 Review、评论或修改 PR。
- 未建立、编辑、停用或删除 App、Environment、Project、规则集和 workflow。
- 未执行真实 GitHub 探针。
- 未向外部服务发送仓库文件或真实业务数据。
- 未获取或参考另一位审阅方的第七轮审阅结果。
- 所有实际执行的 Python 命令均使用 `-B`。
- 脚本行为验证和状态模型推演均在进程内完成。

## 六、GitHub 可行性核对

本轮外部核对仅使用 `docs.github.com` 的公开官方文档。未通过账号、仓库 API 或其他外部服务核对仓库实际状态。

| 核对项 | 本轮判断 | 官方依据或后续条件 |
| --- | --- | --- |
| workflow 创建顺序与 job 执行顺序 | 第七版改法正确 | [Control workflow concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency) 说明排队依据是进入并发组等待的时间，workflow 发起顺序不能保证实际执行顺序 |
| job 和重算步骤核对 | 方向正确 | [REST API endpoints for workflow jobs](https://docs.github.com/en/rest/actions/workflow-jobs) 支持读取 job、步骤和不同执行记录，E-16、E-17 仍需实测 |
| `filter=latest` | 接口支持，需要绑定 attempt | [Workflow jobs API](https://docs.github.com/en/rest/actions/workflow-jobs) 明确 `latest` 对应最近一次执行，并提供按 attempt 读取 job 的接口，见 R7-01 |
| Re-run 保留编号 | 已确认，当前核对存在遗漏 | [Variables reference](https://docs.github.com/en/actions/reference/workflows-and-actions/variables) 明确 `GITHUB_RUN_ID` 保持不变，`GITHUB_RUN_ATTEMPT` 随重新执行增加 |
| 条件跳过的 job | 第七版处理方向正确 | [Using conditions to control job execution](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-jobs-with-conditions) 说明跳过的 job 可以报告成功，不能仅凭 workflow 成功认定执行过重算 |
| workflow runs 搜索上限 | 已正确识别 | [List workflow runs for a workflow](https://docs.github.com/en/rest/actions/workflow-runs#list-workflow-runs-for-a-workflow) 明确按 `head_sha`、`created` 等过滤时一次搜索最多提供 1,000 条 |
| workflow path 的实际格式 | 需要实测 | [Get a workflow run](https://docs.github.com/en/rest/actions/workflow-runs#get-a-workflow-run) 的示例存在带 `@main` 的 path，见 R7-09 |
| 按 Git reference 直接列 check runs | 第七版已修正覆盖范围 | [REST API endpoints for check runs](https://docs.github.com/en/rest/checks/runs) 说明直接查询只考虑最近的 1,000 个 suite，并建议枚举 suite 后分别读取 |
| 按 App 过滤 suite | 接口支持 | [REST API endpoints for check suites](https://docs.github.com/en/rest/checks/suites) 支持 `app_id`，各层仍须分别分页 |
| 同名 check runs | 支持多条，成本需要重算 | [Checks API](https://docs.github.com/en/rest/checks/runs) 说明单个 suite 可保留多条同名结果，超过 1,000 条后会自动删除较旧记录，见 R7-04 |
| REST 主额度 | 数值正确，耗尽后的处理需要修改 | [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 说明普通仓库 `GITHUB_TOKEN` 每仓库每小时 1,000 次，主额度耗尽后需要等待恢复，见 R7-02 |
| GraphQL 主额度和分页 | 第七版改法正确 | [GraphQL rate limits](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api) 支持通过 `rateLimit` 取得实际成本和剩余额度 |
| 次级限流 | 需要修改 | [REST 限流说明](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 和 [GraphQL 限流说明](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api) 要求遵守恢复时间，持续出现限流时增加退避并限制重试次数，见 R7-03 |
| 看板 mutation | 间隔一秒的方向合理 | [GraphQL 限流说明](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api) 还列有内容创建频率等其他限制，实际响应仍须处理 |
| 规则集绕过名单 | 第七版凭据边界正确 | [REST API endpoints for rules](https://docs.github.com/en/rest/repos/rules) 明确 `bypass_actors` 仅对规则集具有写权限的调用者返回 |
| 正文及侧栏关联 | 当前查询方向正确 | [GraphQL Pull requests](https://docs.github.com/en/graphql/reference/pulls) 和 [GraphQL Issues](https://docs.github.com/en/graphql/reference/issues) 的关联字段支持包含手动关联，继续保留 E-13、E-18 |
| GraphQL 机器人账号编号 | 字段可用，首次取得顺序需补齐 | [GraphQL GitHub Apps](https://docs.github.com/en/graphql/reference/apps) 的 `Bot` 对象提供 `databaseId`，具体 App 的登录名和可见性继续由探针核实 |
| 个人访问令牌读取公开标签和里程碑 | 公开资源具备读取路径 | [Labels API](https://docs.github.com/en/rest/issues/labels) 和 [Milestones API](https://docs.github.com/en/rest/issues/milestones) 说明公开资源可以无需相应的额外权限读取，E-2 仍需验证实际凭据组合 |
| 默认 merge commit 设置 | E-19 有可执行的设置项，需增加收尾 | [Repositories API](https://docs.github.com/en/rest/repos/repos) 支持 `PR_BODY`、`PR_TITLE`、`BLANK` 等值，配置影响整个仓库 |
| REST API 版本 | 本轮无阻塞问题 | [API Versions](https://docs.github.com/en/rest/about-the-rest-api/api-versions) 列出的 `2022-11-28` 支持期截至 2028-03-10，当前契约指定版本仍在支持期内 |
| App 批准能否满足原生批准数 | 必须实测 | 保留 E-1 的 Contents 权限决策及恢复流程 |
| 指定 gate App 是否能够作为检查来源 | 必须实测 | 保留 E-12，无法确认时不上第二步 |
| 情况 B 的 conversation resolution | 必须实测 | 保留 E-7，无效时不上第二步 |
| 两个 Environment 的部署分支限制 | 必须实测 | 保留 E-8，在真实凭据进入 Environment 以前用占位值验证 |
| CI 六项与 gate App 检查的共同满足性 | 必须实测 | 探针 T 排除六项 CI，正式规则集由 E-3 验证 |

### 合并前的关闭条件

| 编号 | 级别 | 需要完成的契约修订 |
| --- | --- | --- |
| R7-01 | P1 | 核对 R 自己在后续读取中的 attempt 和状态，防止把 Re-run 后的旧成功误认为仍然有效 |
| R7-02 | P2 | 区分 REST、GraphQL 和 gate App 额度耗尽，解决无法复核 `main` 时仍要求写入的冲突 |
| R7-03 | P2 | 补齐跨运行、共享额度及持续次级限流的恢复机制 |
| R7-04 | P2 | 修正目标 PR 的启动预算保证，计入共同请求、suite、分页及多个检查的写入成本 |
| R7-05 | P2 | 明确进程内检查记录随成功写入更新，不确定 POST 必须核实本次预期结果 |
| R7-06 | P2 | 补齐机器人账号接口不可读时首次取得编号、登记到 `main` 和重新执行探针的顺序 |
| R7-07 | P2 | 分开可信副本更新和只读核对，修正 C-1a、C-6 的错误工作区验收 |
| R7-08 | P2 | 将 E-19 修改的仓库级合并设置纳入异常收尾和恢复验证 |
| R7-09 | P3 | 增加 workflow path 与查询截断回应的兼容性实测，不阻塞批准 |
| R7-10 | P3 | 统一少数流程文字，补充手工修改合并信息的验收，不阻塞批准 |

本轮文档检查、两组 Git 差异格式检查以及文档检查脚本的进程内回归均通过。

第七版的 job 排序、6 小时查询窗口、可信副本执行边界、分批成功机制、看板按实际额度停止、逐角色身份记录和探针排除六项 CI 的主体设计可以保留。

当前仍有 **1 项 P1 和 7 项 P2** 未闭环，维持需修改（CR）。完成上述八项阻塞修订并同步受影响的 LLD、API、TDD、AC 和 ADR 后，可以再次送审。

— ChatGPT（-astra），审阅方二