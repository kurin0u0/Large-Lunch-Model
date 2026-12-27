审阅结论：需修改（CR）
审阅的提交：33c774c5c6f071e81e485834bf38399a73356540

# PR #13 第三轮独立复查报告

| 项目 | 内容 |
| --- | --- |
| 仓库 | `kurin0u0/Large-Lunch-Model` |
| 需求 | #11「用 GitHub 自带的看板、原生 Review 和规则集落地协作流程」 |
| PR | #13，契约单 |
| 分支 | `docs/github-native-workflow-opus` |
| 本轮 HEAD | `33c774c5c6f071e81e485834bf38399a73356540` |
| 上轮 HEAD | `8747d5262f76e7e433c9d5573cbd1b0827a84646` |
| 基线 | `origin/main`，`c72450be0b9b67fbfc0ef5c8c81395285f41df61` |
| 风险等级 | 高风险，权限 / 密钥 |
| 作者 | Claude（-opus） |
| 审阅身份 | ChatGPT（-astra），审阅方二 |
| 复查日期 | 2026-12-27 |

## 一、总体判断

本轮修改解决了第二轮提出的多项关键问题。`review-gate` 和 `board-sync` 改为按当前状态全量重算，消除了对 relay 中 PR 标识的依赖。gate App 的安装权限与正式令牌权限已经分开，角色 App 从 Contents 只读开始验证，关联 Issue 的 GraphQL 查询也补齐了分页检测和手工关联语义。这些修改可以保留。

仍有三类问题阻塞批准。

1. **审阅结果的有效性没有完全闭合。** 同一 SHA 先后用于不同 PR、运行期间候选 PR 集合变化、手工关联发生变化等情况，仍可能使旧的成功结果被错误采信。当前合并前的时间核对也没有覆盖全部判定依据。
2. **全量重算的运行保证写得过强。** 固定的 Actions concurrency group 存在跨 workflow 的相互影响，API 额度不足时的处理也存在无法恢复的情况。
3. **探针仍有不能独立判定的步骤。** 第二次探针的 base 与 head 可能包含审阅位检查实现单本身，来源绑定的负向验证又混入原生批准数、风险等级等其他阻塞条件。

第二轮 12 条意见的复查结果为 **6 条已解决、6 条部分解决、0 条未解决**。

本轮将遗留问题和新发现的问题合并编号，共 **0 项 P0、2 项 P1、6 项 P2、1 项 P3**。同一问题不重复计数。

本次按契约单审阅。实现脚本、workflow、App、Environment 和规则集尚未落地，本身不构成 CR。阻塞项要求在本 PR 中修正契约和验收设计，实际 GitHub 操作及测试结果由后续实现单完成。

## 二、R2-01 到 R2-12 逐条复查

已阅读上一轮自己的复查报告 `docs/04-reviews/github-native-workflow-rereview-astra.md`，以及作者的处理记录 `docs/github-native-workflow/review-resolution-opus.md`。以下判断以本轮 HEAD 的实际文件为准。

下文中的 `spec-opus.md`、`ac-opus.md`、`tdd-opus.md`、`hld-opus.md`、`lld-opus.md`、`api-opus.md` 均位于 `docs/github-native-workflow/`。所有引用行号均对应 `33c774c`。

| 编号 | 原级别 | 复查结果 | 实际修改与依据 |
| --- | --- | --- | --- |
| R2-01 | P1 | 部分解决 | `lld-opus.md:244-268` 增加 `issues`、`schedule`、`workflow_dispatch` 和全量重算，明确写失败时旧结果保留。`tdd-opus.md:56-64,169-174` 增加同一 head 状态改变及 relay 失效用例。但合并前的核对未覆盖手工关联等全部输入，且 relay 对其他运行的影响被低估。见 R3-02、R3-03。 |
| R2-02 | P1 | 部分解决 | `lld-opus.md:64-68,230-236` 补齐 `statuses:write`、近期成功记录、指定来源、读回 `integration_id` 和失败回退。`api-opus.md:36-39,63` 正式令牌只授予 Checks 写，符合最小权限原则。`lld-opus.md:321-328` 增加绑定探针，但同名检查的负向验证尚不能独立判定。见 R3-05、R3-06。 |
| R2-03 | P1 | 部分解决 | `lld-opus.md:252-257`、`api-opus.md:29`、`tdd-opus.md:54-55` 明确同一 SHA 存在多个打开的 PR 时统一判失败，包含 fork。仍缺少先后复用同一 SHA、分组后候选集合改变的处理。见 R3-01。 |
| R2-04 | P2 | 已解决 | `api-opus.md:5,43-62` 在关联 Issue 和标签两层均增加 `pageInfo`，明确手工关联和 GitHub 认可的关闭关键字都算。`lld-opus.md:274-278` 定义风险标签异常及读取不完整时的失败条件。`tdd-opus.md:42-45` 覆盖相应负向用例。 |
| R2-05 | P2 | 部分解决 | `lld-opus.md:252-259` 已改为固定串行组，写前重新读取部分状态，分别规定读失败、写失败、取消和超时的处理。`tdd-opus.md:35,56-59,164,169` 分开验证 head 和同一 head 的变化。写前仍未完整复核判定依据，且固定组不能隔离其他 workflow。见 R3-01 至 R3-04。 |
| R2-06 | P2 | 已解决 | `lld-opus.md:48-54,183-184,255`、`api-opus.md:11-22,36-37` 已分开安装审计令牌和正式令牌。审计不限定仓库，完整读取安装范围。`tdd-opus.md:60,84-87` 增加一个安装实际选择两个仓库的 fixture，以及两类令牌的请求检查。 |
| R2-07 | P2 | 已解决 | `lld-opus.md:26-32,183,308-319` 改为 Contents 只读起步，必要时只在一个 App 上提升安装权限，情况 B 恢复只读，正式令牌始终不带 Contents 写。`api-opus.md:14-22`、`hld-opus.md:36-38`、`docs/adr/0024-role-github-apps-and-native-review-opus.md:15-18,30` 已统一。 |
| R2-08 | P2 | 部分解决 | `lld-opus.md:302-338` 将探针拆为三次，第三次明确 A/B 配置、风险标签替换、对话要求、失败回退和清理前记录。`tdd-opus.md:163-172` 修正了多项测试顺序。但第二次探针的分支基线和来源负向验证仍有问题。见 R3-05、R3-06。 |
| R2-09 | P2 | 已解决 | `api-opus.md:71-125` 补齐 Issue `id`、`closedByPullRequestsReferences`、Review、已关闭 Issue 的状态读取和看板分页。`lld-opus.md:150-166` 明确多 PR 优先级和关闭、重开规则。`tdd-opus.md:126-139` 补齐 B-19 等 fixture。新的 GraphQL 身份识别问题另见 R3-08。 |
| R2-10 | P2 | 部分解决 | `lld-opus.md:99-102,272-273` 新增契约单标签、仅新增文件、非 merge commit、非作者及完整文件列表限制。`tdd-opus.md:18-19,28,38-41` 增加原稿与普通维护单的区分。但仍无法确认提交属于 Owner 已拍板的三份原稿，也未规定文件数恰好达到 API 上限时如何证明完整。见 R3-07。 |
| R2-11 | P3 | 已解决 | `docs/00-workflow/collaboration-process-opus.md:82,237-242` 统一契约单范围，补上 TDD，并注明新增范围待 Owner 确认。`hld-opus.md:65`、`lld-opus.md:287`、`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:33` 统一管理员受规则集约束的表述。`lld-opus.md:294` 也已明确以实际回应判断绕过名单能否验证。 |
| R2-12 | P3 | 已解决 | `lld-opus.md:80-83,127`、`tdd-opus.md:166,168,174`、`ac-opus.md:8` 增加同仓 PR、同名 tag、Environment 的权限边界和过渡期卡片清理检查，明确陌生账号及 fork 的端到端测试尚未执行。现阶段接受这套替代验证。 |

## 三、本轮新发现的问题

### R3-01 [P1] 同一 SHA 先后用于不同 PR 时，旧的成功结果仍可能被复用

**位置**

- `lld-opus.md:247-260,265-267`
- `api-opus.md:29-39`
- `tdd-opus.md:35-36,54-55,63-64`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:24-25`

**问题**

现有设计解决了同一次全量读取中多个打开的 PR 共享 SHA 的情况，但 Checks API 的结果仍然绑定 commit，而审阅条件属于具体 PR。

以下情况没有被 G-39、G-40 覆盖。

| 顺序 | 状态 |
| --- | --- |
| 1 | PR A 使用 SHA H，普通风险，一个有效批准，`review-gate` 通过 |
| 2 | PR A 关闭，G-48 规定关闭的 PR 不算、不写 |
| 3 | PR B 使用相同的 SHA H，风险、目标分支、关联派活单或 Review 与 A 不同 |
| 4 | B 尚未完成重算，或者重算写入失败，H 上仍可能保留 A 的成功结果 |

整个过程中可以始终只有一个打开的 PR，因此不会触发同 SHA 多 PR 的失败规则。

`lld-opus.md:256,260` 所写的 fork 自己没有检查、新 head 上没有检查，也都依赖于该 SHA 从未有过可采信的同名检查。当前契约没有建立这个前提。

还有一种运行期间的变化。开始时已经按 SHA 分组，之后某个 PR 推送到另一个打开的 PR 正在使用的 SHA。G-25 要求按新 head 重算，但 LLD 没有要求重新建立候选 PR 集合，可能重新引入同一轮运行中的覆盖问题。

**要求修改**

1. 明确每个成功结果对应的仓库、PR number、base、head SHA，至少在 check run 的 `external_id` 或摘要中保留可核对的身份信息。
2. 写入前确认 PR 仍然打开、来源及目标仍然符合条件，并重新核对该 SHA 对应的全部打开 PR。head 改变时必须重新分组。
3. 明确关闭后重新开 PR、重开 PR、先后复用 SHA、fork 使用已有 SHA 时旧结果的处理。
4. 合并前要求核对成功结果确实属于当前 PR 和当前判定条件。不能只核对 SHA 和时间。
5. 增加上述场景的单元测试及 GitHub 探针。实际规则集是否采信旧结果需要实测。

需要明确，`external_id` 有助于识别和审计，不能据此认定 GitHub 的 required check 已经实现 PR 级隔离。

**依据**

[REST API endpoints for check runs](https://docs.github.com/en/rest/checks/runs)、[Troubleshooting required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks)、[Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)。

### R3-02 [P1] 写前复核和合并前的时间检查没有覆盖全部授权条件

**位置**

- `lld-opus.md:257-268,272-283`
- `ac-opus.md:14-15,21`
- `docs/00-workflow/collaboration-process-opus.md:136-143`
- `CONTRIBUTING.md:83`
- `.github/pull_request_template.md:58`
- `tdd-opus.md:56-64,169-172`

**问题**

LLD 第 7 节已经承认旧结果存在一致性窗口，但为弥补这个窗口而设计的两次核对仍有缺口。

第一，写前要求重新读取 head、标签、Review 和关联单的风险标签，没有明确覆盖以下输入。

- PR 标题中的作者角色。
- PR 是否仍然打开、目标分支是否变化。
- 关联 Issue 的完整集合、所属仓库、作者关系、类型标签和 `契约单` 标签。
- 当前 SHA 的候选 PR 集合。
- 本次判定使用的角色表及程序版本。

第二，合并前只要求读取时间晚于最后一次推送、Review 和标签改动。LLD 自己已把侧栏手工关联列为可能没有事件的变化，却没有把它列入合并前必须核对的事项。

例如，一张普通 PR 已有一个有效批准并通过检查。随后在 Development 侧栏关联了一张已经带有 `风险:高` 的派活单。这个操作不需要改变任何风险标签、Review 或 head。按当前 PR 模板，原来的读取时间仍可能满足自查条件。

第三，REST 和 GraphQL 的多次读取没有事务性快照。一次运行可以在不同时间读到不同对象。只记录最后一次读取完成的时间，无法证明全部判定依据在该时间点同时成立。

另外，当前文档没有明确写出检查更新失败、手动运行失败或被取消以后，作者必须停止合并。旧的成功 check run 仍有可能留在 head 上。

**要求修改**

1. 在 LLD 中列出完整的判定输入，定义初次计算和写前复核使用相同的比较范围。
2. 摘要至少记录当前 PR 身份、head、base、作者角色、有效 Review、关联单及其类型和风险、采用的配置版本、读取区间。
3. 合并前核对所有影响判定的变化，包括正文关闭关键字、手工关联及解除关联、作者后缀、目标分支和关联单标签变化。
4. 无法可靠确认上述状态时，从当前 `main` 发起一次新的手动重算，确认运行成功且当前 PR 的结果已更新。运行失败、取消、超时或无法确认结果时停止合并。
5. 明确区分机器能保证的条件与仍依靠作者执行的条件。保留异步方案可以接受，但 AC-9、AC-15 和 ADR 不应承诺它无法提供的实时一致性。
6. TDD 增加手工关联高风险派活单、移除契约单标签、变更 PR 标题、变更 base、读取期间状态变化、旧成功结果存在时手动重算失败等用例。

`review-gate` 目前提供的是基于一组读取结果的审阅判定。即使补齐上述检查，由最终读取到合并之间仍存在时间窗口，应在契约中保留这一限制。

### R3-03 [P2] 固定 concurrency group 存在跨 workflow 的相互影响

**位置**

- `lld-opus.md:139-142,244-246,252-254,266-267,287`
- `ac-opus.md:15,21`
- `tdd-opus.md:61-62,122,169,172`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:22-23,32-35`

**问题**

`review-gate` 和 `board-sync` 分别使用固定的 concurrency group，设置 `cancel-in-progress: false`。就这两个受信任的 workflow 自身而言，串行执行和仅保留一个 pending 运行的设计成立，也适合全量重算。

但是，GitHub Actions 的 concurrency group 在同一个仓库中可以跨 workflow 生效，名称还不区分大小写。其他 workflow 使用相同组名，可能替换正在排队的任务，并可能影响已经开始的运行。

PR 可以修改自己那一版 workflow。当前设计没有依据保证 PR 修改 relay 只会让它自己的事件晚一点被重算。对其他 PR 的检查和看板同步也可能产生影响。

`permissions: {}` 和 Environment 权限限制保护的是凭据及 API 访问范围，不能隔离 Actions 调度队列。

另外，GitHub 对 `schedule` 明确说明高负载时任务可能延迟，部分排队任务可能被丢弃。因此每 30 分钟配置一次定时任务，不能作为最长 30 分钟内一定恢复的保证。

**要求修改**

- 保留全量重算和串行设计，明确固定组的适用范围及跨 workflow 冲突风险。
- 将“PR 改 relay 只能让自己的事件晚一点被重算”收窄为对受信任程序、凭据和报告身份的保证，另行说明可用性风险。
- 为运行连续取消、长时间没有成功重算、定时任务未执行定义恢复和禁止合并条件。
- 记录当前 `main` 的 workflow 版本。人工补偿应明确使用当前 `main` 的新运行，避免把旧 workflow 的 Re-run 当成当前配置的重算。
- 在 E-11、E-14 之外增加跨 workflow 同组、pending 被替换、定时运行缺失等验证。

**依据**

[Control the concurrency of workflows and jobs](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)、[Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)、[Re-running workflows and jobs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)。

### R3-04 [P2] 全量重算的 API 预算存在无法自行恢复的情况

**位置**

- `lld-opus.md:139-143,163-166,252-259`
- `api-opus.md:5,28-39,71-95,123-125`
- `tdd-opus.md:57-61,138-139`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:35`

**问题**

LLD 规定按每张打开的 PR 需要 10 次请求估算额度，不够时所有打开的 PR 判失败。

这里存在两个不同的问题。

**第一，估算值无法覆盖文件分页和契约单提交读取。**

一个契约单可能包含多条提交。API 要求逐条读取提交的文件列表，还需要读取 PR 文件、Review、关联单并在写入前复核。仅提交文件查询就可能超过 10 次。

REST 和 GraphQL 也分别有自己的 primary rate limit。只看 REST 请求剩余额度不能证明 GraphQL 查询仍可完成。

**第二，按所有打开的 PR 数量统一设置失败条件，可能导致持续不可用。**

按照当前每小时 1,000 次、每张 PR 估算 10 次的契约，即使额度完全恢复，101 张打开的 PR 也会使预检查始终不通过。

候选集合包含 fork PR，但独立的 fork PR 又不需要完整执行角色和文件判断。把它们按相同成本计算，会使当前公开仓库的合并能力受到无关 PR 数量的影响。

当连 PR 列表或剩余分页都无法读取时，程序也无法知道所有需要写失败结果的 SHA。这时不能保证 G-44 所说的所有打开 PR 都已经被判失败。

看板侧也存在类似的恢复问题。某张 Issue 的关联 PR 或 Review 数量持续超过查询上限时，下一次执行相同查询仍会跳过它，定时重算无法自动补齐。

**要求修改**

1. 分开计算 REST、GraphQL 和 gate App 的预算，明确分页、重读、提交文件查询和看板查询的成本。
2. 分开处理 PR 候选枚举、共享 SHA 判断和需要详细计算的 PR，避免无关候选统一占用完整计算预算。
3. 定义预算不足时的分批处理、重试和待处理状态，保证合法 PR 在额度恢复后有机会完成计算。
4. 如果无法枚举全部 PR 或无法写入失败结果，明确标记本次运行不完整，保留人工禁止合并和恢复步骤。
5. 对看板长期超过查询上限的对象，提供继续分页或明确的人工恢复方式。
6. 补充超过预算阈值、运行中额度耗尽、GraphQL 单独耗尽、PR 列表读取失败和长期分页超限的测试。

**依据**

[Rate limits for the REST API](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)、[Rate limits and query limits for the GraphQL API](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api)、[REST API endpoints for commits](https://docs.github.com/en/rest/commits/commits)。

### R3-05 [P2] 第二次探针的分支基线可能使 P2 无法取得预期成功结果

**位置**

- `lld-opus.md:8-11,272-281,304-309,321-333`
- `tdd-opus.md:46-48,159-165,170`
- `ac-opus.md:11-14`

**问题**

三次探针分开安排是合理的，第一次单独判断 App 批准是否计数的设计可以保留。

第二次探针的前置状态仍有问题。

1. 第一次探针在 Review 脚本单合并后，从当时的 `main` 创建 `probe/approval-base-opus`。
2. 第二次探针在审阅位检查单合并后，从新的 `main` 创建 `probe/gate-head-opus`。
3. P2 的目标仍是第一次创建的 `probe/approval-base-opus`。

如果两个阶段之间 `main` 已经合入审阅位检查实现单，P2 的 diff 就可能包含新增 workflow、`tools/github/` 和相关配置。

这些文件全部属于 `high_risk_paths`。按照本轮新增的风险判断，P2 打 `风险:普通` 必须失败。审阅位检查单又由 Gemini 负责，其提交还可能使 neon 被排除在有效审阅者之外。

因此 `lld-opus.md:324` 要求 neon 批准后 `review-gate` 变成通过，在上述正常实施顺序下无法满足。

反过来，如果两个阶段使用相同版本的 `main`，P2 又没有明确要求新增独立的占位提交，可能没有可供创建 PR 的差异。

**要求修改**

- 在第二次探针开始时，从同一个已包含审阅位检查实现的 `main` 创建全新的 base 和 head。
- 使用独立、符合后缀规则的普通占位提交，确认 diff 不触及 `high_risk_paths`，提交角色不会排除计划使用的审阅者。
- 为新的 base 配置临时规则集，记录实际生效的规则。
- 第三次探针使用干净的 PR 和 head，或者明确列出 P2 在来源测试结束后的完整状态重置步骤。
- 对三个阶段明确记录 base SHA、head SHA、改动路径、提交角色、初始有效 Review 和风险标签。

这些条件应在探针开始前核对，避免把探针自身的分支差异误判成 App 权限或规则集问题。

### R3-06 [P2] 来源绑定的负向验证仍混入其他阻塞条件

**位置**

- `lld-opus.md:230-236,306-310,321-338`
- `tdd-opus.md:159-172`
- `ac-opus.md:13-15`
- `.github/workflows/ci.yml:3-8`

**问题**

本轮已经补齐指定来源的权限前提、成功记录、`integration_id` 读回和失败回退。这些修改解决了 R2-02 的主要配置问题。

剩余问题集中在 E-12 如何证明同名 GitHub Actions 检查不能替代 gate App。

按照当前步骤，第二次探针沿用第一次探针要求 1 个批准的临时规则集，只增加必过 `review-gate`。直到第三次探针才改成对应 A/B 的完整配置。

因此情况 B 下，即使来源绑定完全没有生效，原生批准数不足也可能使合并框保持阻塞。

另外，9.2 第 5 步要求在 P2 中新增一个 workflow 来报告同名成功检查。此操作同时产生新的 head，并使 PR 触及 `high_risk_paths`。原有批准不再满足当前 head 要求，原有普通风险标签也不再有效。

此时看到合并受阻，无法单独证明阻塞原因来自错误的检查来源。

E-13 也需要补充初始条件。如果选中的真实 PR 本来就是高风险、已有两个有效批准，关联派活单从普通升级为高风险未必导致 gate 失败。

最后，现有 CI 的 `pull_request` 只针对 `main`。探针分支不能自然复现六个 CI 检查与 head 上 `review-gate` 共存时的合并条件。E-3 已经安排真实 PR 验证，但缺少该组合不被采信时明确的停止和回退条件。

**要求修改**

1. 来源绑定探针临时使用不要求原生批准、没有其他无关阻塞条件的规则配置。
2. 将同名检查的产生方式固定在探针准备阶段，避免测试过程中同时改变 head 和风险等级。记录两个检查的 App ID、SHA、check run ID 和 conclusion。
3. 至少完成以下两组对照。

| gate App 的检查 | GitHub Actions 同名检查 | 预期 |
| --- | --- | --- |
| 缺失或失败 | 成功 | 必过检查仍不满足，记录来源或指定检查的阻塞原因 |
| 成功 | 成功 | 在其他条件满足时放行 |

4. 第三次探针再启用 A/B 对应的原生批准、对话解决要求，分别验证 E-5、E-6、E-7。每项开始前写明有效 Review 和当前 head 的状态。
5. E-13 明确选择普通风险、只有一个有效批准、不涉及高风险路径、关联普通风险派活单的 PR。
6. E-3 明确检查 head 与 test merge commit 的实际采信结果。如果两类检查不能共同满足保护要求，停止切换或恢复第一步规则集，记录处理结果。

**依据**

[Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)、[Troubleshooting required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks)。

### R3-07 [P2] 方案原稿例外仍缺少对已拍板原稿的确认

**位置**

- `docs/00-workflow/collaboration-process-opus.md:69-72,137-138`
- `lld-opus.md:99-108,272-273`
- `api-opus.md:30-33`
- `tdd-opus.md:18-19,28,38-41`
- `docs/adr/0025-rulesets-board-and-milestones-opus.md:20`

**问题**

本轮已经将例外限制到关联了契约单的 PR，并要求提交只包含新增的原稿路径文件。这解决了普通维护单和修改历史原稿时的误判。

流程允许例外的理由仍然是 Owner 已经看过并拍板的三份原稿。

现有判断只能确认文件路径、文件状态和 PR 关联标签。它不能区分以下两种提交。

- 合成时保留下来的、Owner 已经看过的三份原稿提交。
- Owner 拍板以后额外新增、名称和路径同样符合 `draft_paths` 的其他方案文档提交。

两者都可能得到审阅例外。当前 `contract_label` 也没有明确谁确认它，以及多个派活单同时关联时如何确定本 PR 的契约单身份。

文件完整性还有一个边界。GitHub 的 Get a commit 接口最多返回 3,000 个文件。仅凭实际收到 3,000 个文件并且没有下一页，不能当然证明提交恰好只有 3,000 个文件。

G-18 当前只描述超过 3,000 个文件的场景，没有定义如何识别可能被截断的回应。

**要求修改**

1. 为原稿例外增加可信的确认依据。例如，由 Owner 确认对应契约单和允许例外的三份原稿提交 SHA、角色及文件清单。
2. 明确该依据的读取位置和修改权限，避免只依靠当前 PR 可以自行改写的内容决定例外。
3. 无法确认属于已拍板原稿时，按参与编写处理。
4. 文件列表达到 API 上限且无法独立证明完整时，不适用原稿例外。
5. 补充拍板后新增第四份原稿、关联多张派活单、原稿角色不符、恰好返回 3,000 个文件等测试。

如果当前阶段不准备把 Owner 确认过程自动化，也可以保留人工核对，但必须写入流程、AC 和合并前检查，明确 gate 自身能够证明的范围。

**依据**

[Get a commit](https://docs.github.com/en/rest/commits/commits#get-a-commit)、[List pull requests files](https://docs.github.com/en/rest/pulls/pulls#list-pull-requests-files)。

### R3-08 [P2] GraphQL 的 Review 身份只按 login 匹配，无法充分证明角色身份

**位置**

- `lld-opus.md:87-113,144-147,159-161,279-282`
- `api-opus.md:86-93,123-126`
- `tdd-opus.md:25,124,131,140`
- `ac-opus.md:8,14`

**问题**

LLD 写明 REST 的机器人账号带 `[bot]`，GraphQL 不带，两种写法都按角色表识别。

看板的 GraphQL 查询目前只读取 `author { login }`，没有读取 `__typename` 或稳定的 actor ID。

GitHub GraphQL 中 Review 的 `author` 是 `Actor`，可能由 `User`、`Bot` 等不同类型实现。当前契约缺少依据证明一个不带 `[bot]` 的 login 一定属于期望的角色 App。

即使已确认真实 GraphQL 回应中的机器人 login 不带后缀，也应区分普通用户与机器人身份。B-32 目前只验证正向名称匹配，没有覆盖同名但身份类型不同的情况。

LLD 第 3 节的“两种写法都按角色表认”还可能被审阅位检查的 REST 实现复用，使原本应该严格验证的机器人身份退化为字符串匹配。

**要求修改**

- 在 GraphQL 查询中读取 `author.__typename` 和可用的稳定身份标识，明确角色 App 要求 Bot 身份，Owner 要求对应的用户身份。
- 在角色表或者受信配置中记录已经验证过的角色机器人账号标识。需要区分 App ID、installation ID 和机器人账号 ID。
- REST 的 Review 身份核对同时检查账号类型和稳定标识，分别定义 REST 与 GraphQL 的 login 规范化规则。
- 增加普通 User 与角色名称相同、其他 Bot、身份字段为空、角色 App 改名等测试。不确定的身份不能用于批准计数或移动看板。
- GraphQL 返回的实际机器人名称格式保留为实现阶段的实测项。

**依据**

[GraphQL Pull requests](https://docs.github.com/en/graphql/reference/pulls)、[GraphQL Actor](https://docs.github.com/en/graphql/reference/users#actor)、[REST API endpoints for pull request reviews](https://docs.github.com/en/rest/pulls/reviews)。

### R3-09 [P3] 审阅存档的链接 fallback 范围偏宽

**位置**

- `tools/docs/check_workflow_docs.py:6-8,33-34,270-290`
- `tdd-opus.md:151,183`
- `docs/github-native-workflow/review-resolution-opus.md:122`

**问题**

我接受逐字保存审阅原文，也接受将存档文档与现行规范文档区别检查。

当前修改保留了文件存在性和锚点检查，并且没有放宽其他目录，方向合理。

但是，fallback 对 `docs/04-reviews/` 下所有找不到的相对路径都生效，没有区分明确按当前目录书写的路径和审阅者按仓库根目录书写的路径。

本轮内存验证确认，审阅目录中的 `./CONTRIBUTING.md` 会因为仓库根目录存在同名文件而通过。GitHub 实际渲染时仍按当前文件所在目录解析这个链接。

相反，GitHub Markdown 支持以 `/` 开头的仓库根目录链接，目前脚本没有按该规则解析。

**建议**

- 将兼容处理限制到明确的存档原文和允许的仓库根目录路径形式，例如 `docs/`。
- 明确以 `./`、`../` 开头的路径仍按其原始相对语义检查。
- 对使用兼容 fallback 才通过的链接打印非阻塞警告，说明原文保留但 GitHub 页面上的链接可能不可点击。
- 独立处理以 `/` 开头的仓库根目录链接，使其与 GitHub Markdown 行为一致。
- D-5 增加上述边界测试。

本项不阻塞批准。无需改写任何已经保存的审阅原文。

**依据**

[Basic writing and formatting syntax — Relative links](https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax#relative-links)。

## 四、实际执行的检查

### 4.1 Git 范围核对

工作目录为 `<review-root>`。

执行了以下只读检查，并按文件分组检查增量 diff。

```sh
git rev-parse HEAD origin/main
git merge-base origin/main HEAD
git --no-optional-locks status --short --branch
git log --format='%h %s' origin/main..HEAD
git diff --stat 8747d5262f76e7e433c9d5573cbd1b0827a84646..33c774c5c6f071e81e485834bf38399a73356540
git diff --stat origin/main...HEAD
git diff --check 8747d5262f76e7e433c9d5573cbd1b0827a84646..33c774c5c6f071e81e485834bf38399a73356540 -- . ':(exclude)docs/04-reviews/**'
git diff --check origin/main...HEAD -- . ':(exclude)docs/04-reviews/**'
```

审阅存档目录从正文 diff 和上述 `--check` 范围排除。没有打开另一位审阅方的报告。报告中的文件行号均通过 `grep -n` 或 `sed -n` 核对。

| 检查 | 结果 |
| --- | --- |
| HEAD | `33c774c5c6f071e81e485834bf38399a73356540`，符合指定值 |
| `origin/main` | `c72450be0b9b67fbfc0ef5c8c81395285f41df61`，符合指定值 |
| merge base | 与指定 `origin/main` 一致 |
| 本轮增量 | 20 个文件，新增 1176 行，删除 174 行 |
| 两份第二轮审阅存档 | 合计新增 743 行 |
| 排除两份存档后的增量 | 18 个文件，新增 433 行，删除 174 行 |
| 整个 PR | 25 个文件，新增 2477 行，删除 31 行 |
| 两次 `git diff --check` | 排除审阅存档后均未报告差异格式问题 |
| 工作区 | 检查前后均为 `## HEAD (no branch)`，没有文件变更 |

提交历史符合指定范围。

```text
33c774c docs: recompute the review gate from live state on every run-opus
b8f0d14 docs: store the round-two reviews of PR 13-opus
8747d52 docs: address both PR 13 reviews and keep credentials on main-opus
2dc253d docs: carry the workflow on GitHub issues, reviews and rulesets-opus
```

本轮两个 commit subject 均符合 `-opus` 后缀规则。

Git 启动时出现只读环境导致的系统缓存创建警告，相关只读命令正常返回，未影响 SHA、工作区和差异统计核对。

### 4.2 指定文档检查

工作目录为 `<review-root>`。

执行命令：

```sh
python3 -B tools/docs/check_workflow_docs.py
```

退出码为 `0`。

完整输出：

```text
links: ok
flow chart in prose: ok
flow chart in diagrams: ok
retired rules: ok
templates: ok
chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 119
```

**检查通过。**

该命令按脚本默认范围执行全仓库 Markdown 自动检查，只取检查结果。没有单独展开其他审阅方的报告内容。

脚本验证了链接、流程图文字、旧说法和模板。它没有验证 GitHub 的规则集采信、App 身份、事件调度、API 预算和审阅判定的一致性。

### 4.3 Python 内存回归

使用 `python3 -B -c`，通过 `runpy.run_path` 加载检查脚本，并在进程内临时替换 `Path.read_text` 提供合成输入。没有创建测试文件或修改仓库文件。

| 验证项 | 实际结果 |
| --- | --- |
| LLD 第 6 节规则集 JSON | `json.loads` 解析成功 |
| 合并方式 | `allowed_merge_methods` 仅包含 `merge` |
| 六个 CI contexts | 与 `.github/workflows/ci.yml` 中实际 job name 完全一致，顺序一致 |
| D-2，规则文件重新出现旧说法 | 正确报出 `retired rule still in CONTRIBUTING.md` |
| D-3，PR 模板重新出现旧说法 | 正确报出 `retired rule still in .github/pull_request_template.md` |
| D-5，审阅目录使用存在的仓库根目录路径 | 通过 |
| D-5，普通节点文档使用相同路径 | 正确报 `missing file` |
| D-5，审阅目录使用不存在的文件 | 正确报 `missing file` |
| D-5，fallback 目标存在但锚点不存在 | 正确报 `missing anchor` |
| 审阅目录使用 `./CONTRIBUTING.md` | 通过，确认 fallback 范围偏宽 |
| 审阅目录使用 `/docs/github-native-workflow/spec-opus.md` | 报 `missing file`，与 GitHub 仓库根目录链接语义不一致 |

内存验证进程退出码为 `0`。最后两项记录的是实际脚本行为，相关建议见 R3-09。

规则集中六个 CI contexts 的核对结果如下。

```text
['repo-hygiene', 'enrichment-unit-tests', 'mysql-migrations', 'ai-service', 'business-api-verify', 'web']
```

### 4.4 未执行的操作

- 未修改、新增或删除仓库文件。
- 未切换提交，未执行 commit、stash、reset、clean 或 push。
- 未使用凭据，未登录 GitHub，未调用 GitHub 仓库 API。
- 未提交 Review、评论或修改 PR。
- 未创建 App、Environment、PAT、Project、规则集或探针分支。
- 未运行需要实际授权的 workflow。
- 未阅读另一位审阅方的报告正文。

所有 GitHub 平台行为的外部核对均限于 `docs.github.com` 的公开官方文档。

## 五、GitHub 可行性核对

| 核对项 | 本轮判断 | 官方依据或待验证条件 |
| --- | --- | --- |
| gate App 安装权限 | 契约已对齐 | [Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) 列出 `statuses:write`、近期 check run 和已有 required check 的条件 |
| 正式 gate 令牌只带 Checks 写 | 可行 | [Checks API](https://docs.github.com/en/rest/checks/runs) 支持创建和更新 check run |
| `integration_id` 绑定 App | 官方支持 | [REST API endpoints for rules](https://docs.github.com/en/rest/repos/rules) 明确指定检查来源的 integration ID |
| 最近七天成功记录 | 契约已对齐 | [Troubleshooting required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks) 说明近期成功要求 |
| 同名不同来源的检查不能替代指定 App | 官方支持，探针需修订 | 合并框应能识别非预期 App，具体测试前置条件见 R3-06 |
| App 的 Review 绑定指定 SHA | 可行 | [Create a review for a pull request](https://docs.github.com/en/rest/pulls/reviews#create-a-review-for-a-pull-request) 支持 installation token 和 `commit_id` |
| App 的批准是否满足原生批准数 | 必须实测 | 安装权限和正式令牌的组合不能仅从文档推断，保留 9.1 的决策表 |
| 原生 stale approval | 有条件成立 | [Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) 主要按可审阅 diff 的变化处理。每次 head 变化都要求重新批准仍由 gate 核对 |
| 情况 B 的 conversation resolution | 必须实测 | 已有不生效时保留第一步保护的处理 |
| 安装令牌按仓库缩权 | 官方支持 | [Generating an installation access token](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app) 支持限制仓库集合，审计时不限定仓库的方向正确 |
| `pull_request` 和 `pull_request_review` 使用 PR 版本 workflow | 成立 | [Securely using pull_request_target](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target) 明确使用 PR merge commit 中的 workflow 定义 |
| 固定 concurrency group 串行执行 | 有条件成立 | [Actions concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency) 支持一个运行中任务和默认一个 pending 任务，同时存在跨 workflow 相互影响 |
| 定时任务保证每 30 分钟一定恢复 | 不成立 | [Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows) 明确存在延迟和丢弃 |
| 重新运行旧 workflow 自动采用最新 `main` | 不成立 | [Re-running workflows and jobs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs) 说明 Re-run 沿用原始事件的 SHA 和 ref |
| 同 SHA 的检查能否区分先后不同的 PR | 必须实测 | Checks API 绑定 SHA，当前契约缺少历史结果处置，见 R3-01 |
| 手工关联 Issue | 接口契约已对齐 | [GraphQL Pull requests](https://docs.github.com/en/graphql/reference/pulls) 和 [GraphQL Issues](https://docs.github.com/en/graphql/reference/issues) 均提供排除手工关联的参数，默认包含手工关联 |
| 非默认目标分支上的关闭关键字 | 契约已识别限制 | [Linking a pull request to an issue](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue) 说明关闭关键字对目标分支的限制 |
| GraphQL 的机器人身份 | 必须补充验证 | `Actor` 可以有不同实现类型，仅靠 login 不足以证明角色身份 |
| REST 和 GraphQL 额度 | 需修订预算设计 | 两套接口分别计算请求和查询成本，见 R3-04 |
| 审阅存档中的相对链接 | 兼容范围建议收窄 | GitHub 按当前文件目录解析普通相对链接，以 `/` 开头的链接才按仓库根目录解析 |

### 合并前的关闭条件

| 编号 | 级别 | 需要完成的契约修订 |
| --- | --- | --- |
| R3-01 | P1 | 补齐同 SHA 历史复用、运行中重新分组及当前 PR 身份核对 |
| R3-02 | P1 | 补齐全部判定输入、写前复核、合并前核对和重算失败时的禁止合并条件 |
| R3-03 | P2 | 收窄跨 workflow 调度和定时恢复保证，补充取消及恢复设计 |
| R3-04 | P2 | 分开 API 预算，处理长期超限、枚举失败和全量重算无法恢复的情况 |
| R3-05 | P2 | 为第二次和第三次探针建立可验证的干净基线 |
| R3-06 | P2 | 隔离来源绑定的负向验证，补齐 E-13 初始条件和 E-3 失败回退 |
| R3-07 | P2 | 明确 Owner 已确认的原稿范围及文件列表完整性边界 |
| R3-08 | P2 | 用可验证的 actor 类型和稳定身份标识核对角色 App 与 Owner |
| R3-09 | P3 | 建议收窄审阅存档链接 fallback，保留逐字归档能力，不阻塞批准 |

本轮文档检查通过，角色 App 最小权限、安装范围审计、关联 Issue 查询、规则集绑定前提和看板状态计算均有实质改进。

当前仍有 P1、P2 契约问题未闭环，维持需修改（CR）。完成上述阻塞项并同步相关 Spec、AC、TDD、HLD、LLD、API、ADR 和合并前检查说明后，可以再次送审。后续实现单应按高风险双审阅流程完成 GitHub 实测，并将真实结果补入 TDD 和 AC。

— ChatGPT（-astra），审阅方二