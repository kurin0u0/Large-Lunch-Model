审阅结论：需修改（CR）
审阅的提交：ce1957ba83413732334562ec2ee5f905939fb1cb

# PR #13 第八轮独立复查报告

## 一、复查概述

| 项目 | 内容 |
| --- | --- |
| 仓库 | `kurin0u0/Large-Lunch-Model` |
| 需求 | Issue #11「用 GitHub 自带的看板、原生 Review 和规则集落地协作流程」 |
| PR | #13，契约单 |
| 分支 | `docs/github-native-workflow-opus` |
| 作者 | Claude（-opus） |
| 审阅身份 | ChatGPT（-astra），审阅方二 |
| 风险等级 | 高风险，权限 / 密钥 |
| 本轮 HEAD | `ce1957ba83413732334562ec2ee5f905939fb1cb` |
| 上轮 HEAD | `9b3864fd68b128bf70de4e5993c300fb269c676f` |
| 基线 | `origin/main`，`c72450be0b9b67fbfc0ef5c8c81395285f41df61` |
| 复查日期 | 2026-12-28 |
| 工作目录 | `<review-root>` |

### 总体判断

第八版已经修复第七轮的 P1 问题。合并前核对现在能够识别手动运行 R 在核对期间发生的 Re-run，按指定 attempt 读取 job，并通过 `external_id` 和最后一次运行状态复核确认写入者。

另有几项实质性改进。

- `GITHUB_TOKEN` 的 REST、GraphQL 和 gate App 的额度耗尽已经分别处理，写前无法确认 `main` 时停止写入。
- 同一 SHA 的检查记录随 POST、PATCH 和重新列出而更新，回应丢失后的确认条件更加严格。
- 增加了机器人账号首次登记流程，解决了 `bot_id` 尚未取得却要求正式探针依赖它的循环。
- 可信副本的建立、更新与启动前核对已经分开，错误工作区的负向测试不再要求执行 checkout。
- E-19 改为只读检查合并框，探针收尾增加仓库设置比对，消除了上一轮指出的仓库级配置恢复风险。

本轮仍发现一项可能导致合并前核对误放行的 P1 问题。脚本分别读取目标 PR 和打开着的 PR 列表，但后一次读取只用于排除其他 PR 共用提交，没有要求目标 PR 自己仍然存在、head 和目标分支仍然一致，也没有利用已经读到的 `base.sha` 识别核对过程中发生的 `main` 更新。

此外，次级限流的跨运行处理、GraphQL 停止线、gate App 的容量保证，以及可信副本的两项验收条件仍需修改。

### 本轮汇总

| 项目 | 数量 |
| --- | ---: |
| 第七轮意见已解决 | 7 |
| 第七轮意见部分解决 | 3 |
| 第七轮意见未解决 | 0 |
| 本轮 P0 | 0 |
| 本轮 P1 | 1 |
| 本轮 P2 | 5 |
| 本轮 P3 | 2 |
| 阻塞批准的问题 | 6 |

第七轮仍未闭环的内容统一纳入 R8 编号，不重复统计。

本 PR 是契约单。后续实现脚本、workflow、App、Environment、Project 和规则集尚未落地，符合当前阶段。本轮要求修改的是契约本身的判定条件、失败处理和验收设计，不要求提前实现这些组件。

## 二、R7-01 到 R7-10 逐条核对

已先阅读自己的第七轮复查报告 `docs/04-reviews/github-native-workflow-rereview6-astra.md` 全文，再阅读作者的 `docs/github-native-workflow/review-resolution-opus.md:345-395`，随后以本轮 HEAD 的实际文件逐条核对。

下文中的 `lld-opus.md`、`api-opus.md`、`tdd-opus.md`、`ac-opus.md`、`hld-opus.md`、`spec-opus.md` 和 `review-resolution-opus.md` 均位于 `docs/github-native-workflow/`。

ADR 0024、0025、0026 分别指以下文件。

- `docs/adr/0024-role-github-apps-and-native-review-opus.md`
- `docs/adr/0025-rulesets-board-and-milestones-opus.md`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md`

除明确标注历史版本的内容外，行号均对应 `ce1957b`。

| 编号 | 原级别 | 复查结果 | 核对依据与判断 |
| --- | --- | --- | --- |
| R7-01 | P1 | 已解决 | `lld-opus.md:400,446-462`、`api-opus.md:233-245` 已按 workflow ID 认 R，绑定第 1 次 attempt 的 job，要求列表中 R 唯一、状态一致，`external_id` 带 `attempt`，最后复核 R 和写入者。`tdd-opus.md:148,154,162,166-167,180-185` 覆盖 R 被 Re-run、列表缺失或重复、job attempt 不符、写入者变化和允许的较早 Re-run。`ac-opus.md:21`、ADR 0026 第 38 行已同步。原来的误放行反例已修复。目标 PR 自己的跨请求一致性另见 R8-01。 |
| R7-02 | P2 | 已解决 | `lld-opus.md:308-311,330,334,343,347-357,369`、`api-opus.md:28-30,47-53` 已分开三份额度和停止线。REST 真用完时不再写，GraphQL 用完且 REST 可用时仍能写 `pending`，gate App 用完时停止写入。`tdd-opus.md:103-106,123-124,129,141` 覆盖主要组合，原有写前复核冲突已消除。 |
| R7-03 | P2 | 部分解决 | `lld-opus.md:147,172-173,358-361,367,431`、`api-opus.md:47-53,207` 已增加 120 分钟 job、四次递增退避、主要与次级限流的组合处理及共享额度说明。`tdd-opus.md:123-131,142,299-307` 补了多组 fixture。但当前 job 等不过来时，后续运行仍缺少可靠的恢复时间约束，“最多再发一个请求”的保证不能由现有设计推出，见 R8-02。 |
| R7-04 | P2 | 部分解决 | `lld-opus.md:334-346,422` 已修正 REST 共同读取、118 次的范围和 gate App 的分页及多结果成本，`tdd-opus.md:97,137-140` 覆盖上一轮提出的主要容量反例。但 GraphQL 恰好达到停止线时仍可能在复核轮停止，gate App 在额度恢复以后也可能长期无法细算任何 PR，见 R8-03、R8-04。 |
| R7-05 | P2 | 已解决 | `lld-opus.md:318,330-333,347-352`、`api-opus.md:42-43` 明确记录随成功写入更新，重新列出替换原记录，不确定 POST 要核对新增编号、整串 `external_id`、结论和标题。第 7 步会清除混合结果里的通过。`tdd-opus.md:111,119-120,132-136,140` 覆盖同一 SHA 再次写入、回应丢失和多个 PATCH 的恢复。 |
| R7-06 | P2 | 已解决 | `lld-opus.md:8-11,113-119,496,504-519,579` 已建立身份发现、登记单合入 `main`、重新执行 `--scope ids`、正式探针独立取证的顺序。`tdd-opus.md:252-258,332-333,336,352`、`ac-opus.md:10`、`hld-opus.md:40` 和 ADR 0024 第 20 行已同步。首次登记与正式验收之间不再循环依赖。 |
| R7-07 | P2 | 部分解决 | `lld-opus.md:188-214,482` 已分开建副本、更新和启动前核对，`tdd-opus.md:193-201,259` 已覆盖错误工作区、干净但路径错误、命令失败和不使用真实 Owner 令牌的负向测试。但启动前核对没有重复检查独立 clone 的 Git 目录，固定路径上的 linked worktree 仍可能通过，见 R8-05。云端 C-5 与角色私钥边界的冲突另见 R8-06。 |
| R7-08 | P2 | 已解决 | `tdd-opus.md:234,328,350-351` 将 E-19 改为只看合并框并演练手工编辑，配置差异由 S-5 验证。`lld-opus.md:574-583` 的统一收尾覆盖正常结束、异常中止和断开，要求从可信副本重新比对。ADR 0025 第 32 行同步。无需为 E-19 临时改动仓库级设置。 |
| R7-09 | P3 | 已解决 | `lld-opus.md:284,446-447,565-569`、`api-opus.md:233-237,243-244` 已采用 workflow ID、三种完整 `path` 写法以及达到 1,000 条即拒绝的策略。`tdd-opus.md:154,162,176,347-348` 覆盖格式和截断边界。可以接受 1,000 条仅用 fixture 验证。relay 的两处表述仍可统一，见 R8-08。 |
| R7-10 | P3 | 已解决 | `docs/00-workflow/collaboration-process-opus.md:143`、`CONTRIBUTING.md:80,84`、ADR 0026 第 3、38 行、`CHANGELOG.md:26-27` 和 `tdd-opus.md:323-324,350` 均已按上一轮建议修订。`tools/docs/check_workflow_docs.py:170-173,380-386` 增加两条旧说法检查。人工编辑合并提交信息的场景已补齐。 |

**复查结果为 7 条已解决、3 条部分解决、0 条未解决。**

## 三、对处理记录里几处偏离的判断

主要依据为 `review-resolution-opus.md:354-369,375-378,386-395`。

### 3.1 astra-R7-03 不保存跨运行的限流标记

**判断：不接受当前替代方案，P2，见 R8-02。**

保持当前 job 占用并发组，完整等到服务器要求的恢复时间，在单个 workflow 内可以减少提前重试。将 job 上限从 60 分钟放宽到 120 分钟，也能覆盖第七轮的部分反例。

但有三项依据仍不成立。

第一，120 分钟是整个 job 的上限。限流可能出现在 job 后半程，前面的业务读取和退避已经消耗了部分时间。一小时以内的 `retry-after` 同样可能等不完。

第二，两个 workflow 分属不同并发组。一个 workflow 正在等待时，另一个 workflow 不知道这段等待时间。后者的第一个请求成功，也不能证明之后的请求都不受原有限流影响。

第三，GitHub 官方的 [Dependency caching reference](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching) 和 [Workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#cache-mode) 已经区分默认只读和显式声明的 `cache-mode`。低信任触发器默认不能写默认分支缓存，但当前文档允许显式声明写模式，同时警告其安全风险。

因此，处理记录第 359、361 行把缓存描述为绝对无法写入，依据不完整。

本轮不要求打开低信任触发器的缓存写权限。保存限流标记也不是唯一可以接受的技术方案。需要解决的是已知恢复时间仍然有效时，后续自动运行如何避免提前重试，以及当前设计实际能保证的请求范围。

### 3.2 astra-R7-02 `GITHUB_TOKEN` 的 REST 真用完后停止写入

**判断：接受。**

`lld-opus.md:355-357` 已经解决上一轮最重要的冲突。

REST 无法使用时，程序无法按契约重新取得当前 `main` 的版本。此时停止后续写入、保留尚未更新的结果、运行标成失败，符合保守处理原则。

`lld-opus.md:369,427,447-459` 又要求合并前核对检查后续失败运行，能够拒绝继续采信此前的成功结果。

不需要为这一条增加 gate App 的 Contents 权限，也不用另引入一个能够读取 `main` 的凭据。

接受开头先执行 `GET /rate_limit` 作为预检。实际实现应注意 GitHub 官方说明中的限制，额度查询提供的是概览，后续 API 请求的响应头才是当前请求额度的权威依据。下一次运行也仍可能遇到次级限流，不能把额度查询当成次级限流已经恢复的证明。

### 3.3 astra-R7-04 不设历史检查数量的硬上限

**判断：可以接受不设硬上限，当前容量保证不能接受，P2，见 R8-03、R8-04。**

按实际 suite 页数、检查页数和待更新结果数计算预算，比固定假设每个 head 只有一个结果更加准确。

`lld-opus.md:336-342` 和 G-119 已经处理 101 个同名结果以及多个 suite 的情况。对列不全、写不完的情况保守失败，也可以接受。

剩余问题在于，同一份契约仍承诺额度恢复以后至少算完排在最前面的 PR、每个 PR 最后都能算到。

没有历史检查数量的限制，又没有把 gate App 的实际处理容量纳入这一保证的前提，就不能根据 REST 的 118 次上限推导整个系统一定能够前进。

可以保留无硬上限方案，但要限定保证成立的条件，并定义达到结构性容量上限后的诊断和恢复流程。

### 3.4 astra-R7-08 E-19 不修改仓库设置

**判断：接受。**

`lld-opus.md:492,574-583`、`tdd-opus.md:234,350-351` 已把几个验收目标分开。

| 验收目标 | 验证方式 |
| --- | --- |
| 实际合并框默认填入什么 | E-19，只读查看 |
| 合并人自己加了关闭关键字 | E-19，在点击合并前发现并删除 |
| 配置改变后比对脚本能否发现 | S-5，合成回应 |
| 探针结束时仓库设置是否一致 | LLD 9.5 第 8 步 |
| 误关 Issue 后如何恢复 | E-20 |

这种分工避免了主动修改仓库级默认合并设置，也保留了预期的验收覆盖。

建议 S-5 将 `merge_commit_message=PR_BODY` 也加入已有的 `BLANK` 和标题配置差异 fixture，使其与取消的旧 E-19 场景直接对应。该建议不阻塞批准。

### 3.5 neon-R7-2 查询窗口采用 6 小时 10 分钟

**判断：接受。**

`lld-opus.md:310,447` 分别规定运行自身的 6 小时排队限制和合并前核对的 6 小时 10 分钟查询窗口。

两者之间留出 600 秒余量，能够处理上一轮指出的边界时钟偏差问题。对于 GitHub 响应时间和运行创建时间之间的偏差，官方文档没有提供本轮可以确认的严格上限。

因此可以采用 10 分钟作为工程余量，保留 E-16、E-17 对时间字段的实测，不必固定扩大为 7 小时。

### 3.6 astra-R7-09 达到 1,000 条运行时直接拒绝，只用单元测试验证截断边界

**判断：接受。**

`lld-opus.md:447` 和 `tdd-opus.md:176` 已经把精确等于 1,000 条的情况也判为无法证明读取完整。

这一规则同时适用于两种可能的 API 行为。

- `total_count` 保留真实匹配数量，但返回对象被截断。
- `total_count` 和返回对象同时被截断至 1,000。

两种情况下都拒绝合并。为了确定实际接口属于哪一种而主动制造 1,000 次 workflow 运行，对当前契约验收没有必要。

### 3.7 neon-R7-3 mutation 从响应头读取额度，主要与次级限流分阶段处理

**判断：接受。**

`lld-opus.md:172-173,361`、`api-opus.md:47-53,207` 和 `tdd-opus.md:123-124,305-306` 已经给出可执行的分支。

GraphQL mutation 从 `x-ratelimit-remaining`、`x-ratelimit-reset` 判断剩余额度，能够避免在 mutation 根类型上选择查询专用的 `rateLimit` 字段。

同一个回应同时满足主要和次级限流条件时，先停止请求并等待次级限流时间，再判断主要额度是否已经恢复。恢复时间尚未到时，不对耗尽的那份额度继续重试。

这可以保留。跨运行的等待约束仍按 R8-02 处理。

### 3.8 neon-R7-4 `check_settings.py` 连 GitHub 时自行复核可信副本

**判断：接受增加自查，启动前的独立 clone 验证仍需补齐。**

`lld-opus.md:482`、`api-opus.md:221` 和 `tdd-opus.md:259` 已经增加启动后的第二层核对，能够在副本落后、目录不干净或更新失败时终止正式验收。

该机制应继续作为启动前核对的补充。当前启动前核对对 linked worktree 的覆盖不足，见 R8-05。

## 四、本轮新发现的问题

### R8-01 [P1] 合并前核对没有验证后续 PR 列表里目标 PR 自己仍与前一次读取一致

**位置**

- `lld-opus.md:442-465`
- `api-opus.md:231-246`
- `tdd-opus.md:148-162,180-185`
- `ac-opus.md:21`
- `hld-opus.md:30,56`
- ADR 0026 第 38 行

**问题**

第八版已经对 R 和实际写入者增加跨请求一致性校验，但目标 PR 自己尚未采用相同原则。

API 第 5 节规定的读取顺序包括以下步骤。

1. 读取 `main` 现在的提交。
2. 读取手动运行 R、job 和同一提交上的运行列表。
3. 读取目标 PR 的当前 head 和目标分支。
4. 读取该 head 上的 gate App 检查。
5. 列出所有打开着的 PR，排除其他 PR 使用同一个提交。
6. 最后重新读取 R 和写入者的状态。

第 5 步在 `lld-opus.md:460` 中只有一项判定，要求没有别的打开着的 PR 共用这个提交。

以下情况没有明确处理。

- 目标 PR 仍在列表里，但已经换了 head。
- 目标 PR 已经关闭，列表里不存在它。
- 目标 PR 的目标分支已经改变。
- 目标 PR 仍以 `main` 为目标，但返回的 `base.sha` 已经显示 `main` 有了新提交。

其中最后一种尤其值得注意，因为它不需要作者违反“PR 和派活单不再改”的合并前提。在多人协作时，另一张 PR 正常合入 `main` 就可能发生。

考虑以下顺序。

| 时间 | 已经发生或已经读到的状态 |
| --- | --- |
| 10 | `main` 是 M1，目标 PR A 的 head 是 H，R 在 M1 上成功 |
| 11 | 核对脚本读取 `main=M1`，可信副本也是 M1 |
| 12 | 脚本读取 A，得到 `head=H`、`base.ref=main`、`base.sha=M1` |
| 13 | 脚本读取 H 上的检查，结果属于 A，`main=M1`，写入者是 R 的第 1 次执行 |
| 14 | 另一张 PR 合入 `main`，当前版本变成 M2 |
| 15 | 脚本列出打开着的 PR，A 的 `base.sha` 已经是 M2，没有其他 PR 使用 H |
| 16 | 最后复核 R，R 的 attempt、状态、结论和更新时间都没变 |

按照现有逐项判定，第 15 步仍能满足“不共用提交”的条件，第 16 步也能通过。

在已经观察到 `main` 更新的情况下，仍可能按 M1 的审阅条件输出“可以合并”。

同理，若第 15 步的列表已经显示 A 换到了 H2，当前算法仍然可能只检查“有没有别的 PR 使用 H”，忽略 A 自己已经离开 H 的事实。

这里讨论的变化已经出现在脚本成功取得的回应里。第 465 行接受的核对结束以后到实际点击合并之间的空档，不能覆盖这种情况。

**要求修改**

1. 在打开着的 PR 列表里，要求目标 PR 编号存在且唯一。
2. 目标 PR 的 `head.sha`、来源仓库、`base.ref` 等身份字段，必须与此前的单独查询及正在核对的结果一致。
3. 对准备合进 `main` 的 PR，利用已读到的 `base.sha` 与本次核对使用的完整 `main` SHA 比较。不一致时拒绝采信旧结果。
4. 在最后复核时重新取得当前 `main`，并再次确认目标 PR 的 head 和目标分支。发现版本、head 或目标分支变化，按相应的过期或状态变化分支处理。
5. 写清多次读取不能构成原子快照。最后一次核对结束以后的变化继续按已经接受的人工合并空档处理。
6. 同步 API 第 5 节、AC-15、ADR 0026 及 M 系列测试。

至少增加以下组合。

| 场景 | 期望 |
| --- | --- |
| 单独查询 A 为 H1，打开的 PR 列表里 A 已经变成 H2 | 不合并 |
| 单独查询 A 成功，随后完整列表里没有 A | 不合并 |
| 列表里 A 的目标分支已经变化 | 不合并 |
| A 的 head 未变化，列表里的 `base.sha` 已从 M1 变成 M2 | 不合并，更新可信副本并重新计算 |
| R 和写入者都未变化，最后读取的 `main` 已变化 | 不合并 |
| 目标 PR、`main`、R 和写入者均一致 | 照常判断 |

GitHub 的 [REST API endpoints for pull requests](https://docs.github.com/en/rest/pulls/pulls) 提供了 PR 列表及详情中的 `head`、`base` 对象和 SHA 字段。本项可以利用已有读取的数据实现大部分校验。

### R8-02 [P2] 次级限流跨运行的等待没有可靠约束，120 分钟的 job 上限不能保证覆盖一小时的恢复时间

**位置**

- `lld-opus.md:147,172-173,358-361,367,431`
- `api-opus.md:28,47-53,207`
- `tdd-opus.md:99,123-131,142,301,305-307`
- `ac-opus.md:21`
- ADR 0026 第 27、39 行
- `review-resolution-opus.md:358-361,388`

**问题一，等待能否完成取决于 job 剩余时间。**

第 359 行写明，GitHub 写明的恢复时间在一小时以内，只有给出更长的 `retry-after` 时才可能等不过来。

这个推导遗漏了限流发生以前已经消耗的时间。

按照 120 分钟的 job 上限和 5 分钟收尾预留，可用于等待的时间为：

```text
max_wait = max(0, 120 × 60 - elapsed_seconds - 5 × 60)
```

本轮进程内推演得到以下结果。

| 限流发生时 job 已执行 | `retry-after` | 本次最多等待 | 尚未覆盖的等待 |
| --- | ---: | ---: | ---: |
| 10 分钟 | 3,600 秒 | 3,600 秒 | 0 秒 |
| 90 分钟 | 3,600 秒 | 1,500 秒 | 2,100 秒 |
| 刚开始 | 7,200 秒 | 6,900 秒 | 300 秒 |

第二行可以由正常业务读取时间加此前一次较长的退避产生。即使每次服务器要求的等待都不超过一小时，也可能出现。

**问题二，后续运行的第一个请求不一定再次被限流。**

`lld-opus.md:359-360,431` 的论证依赖下一次运行发出第一个请求，就再次收到次级限流信号。

G-106b 和 B-41 也都直接把这一条件写入 fixture。

GitHub 官方文档没有承诺次级限流发生后，同一仓库、所有凭据、所有接口的下一次请求都会被拒绝。

例如，前一次等待的原因是 gate App 的 PATCH 被限流。下一次 `review-gate` 运行首先使用 `GITHUB_TOKEN` 请求 `GET /rate_limit`。即使这个请求成功，也无法证明 gate App 的 PATCH 已经恢复。

程序仍可能继续读取 `main`、workflow run、PR、suite，然后在原先要求的等待时间结束以前再次尝试写结果。

因此“每个工作流隔一个 job 的时间最多多发一个请求”没有被现有算法保证。

**问题三，两个 workflow 的并发组没有共享停止状态。**

`review-gate` 和 `board-sync` 共用仓库级 `GITHUB_TOKEN` 的额度，却各自在自己的并发组里执行。

其中一个 workflow 在退避时，另一个 workflow 可以继续做查询。特别是已经开始运行的另一方，也不需要经过下一次启动时的额度预检。

当前契约在单次运行内部停止三个令牌的请求是有效的，但不能把这一保证扩展到仓库内的其他运行。

**问题四，个别旧 fixture 仍保留原来的退避表达。**

`tdd-opus.md:99` 的 G-84 仍写有 `retry-after` 就按它等待，没有明确取它与本次指数退避中的较大值。G-122 已经正确覆盖短 `retry-after`，应把 G-84 的预期一起修正。

**要求修改**

1. 改正 120 分钟一定能覆盖一小时恢复等待的说法，按实际剩余时间判断。
2. 为已知的恢复截止时间设计可执行的后续处理。可以选择受信任的跨运行状态、可靠的停止调度机制，或其他能够约束后续请求的设计。
3. 明确共享额度、独立凭据和不同 workflow 的处理范围。不能由一个接口恢复成功推断其他请求也恢复。
4. 若决定接受无法跨运行精确协调的剩余风险，需要删除“最多一个请求”的错误上界，明确可能提前重试的接口和次数范围、持续失败时自动停止的条件，以及 Owner 恢复流程。
5. 修正处理记录里关于 GitHub Actions Cache 绝对不能写的说明，保留低信任触发器默认只读这一安全前提。不得为了保存标记而未经评估地扩大写权限。
6. 增加以下 fixture，并同步 G-84、AC-15 和 ADR 0026。

| 场景 | 需要验证 |
| --- | --- |
| job 已执行 90 分钟，收到 `retry-after=3600` | 识别剩余等待超过 job 可用时间 |
| 下一次运行的 `GET /rate_limit` 成功，原来被限流的是 gate App 写请求 | 不把额度预检成功当成写请求已经恢复 |
| 一个 workflow 正在退避，另一个 workflow 已经执行到中途 | 校验实际共享的停止范围 |
| 多次等待分别不超过一小时，累计超过 job 上限 | 进入明确的跨运行恢复或停止流程 |
| 第四次次级限流同时带有更晚的主要额度恢复时间 | 不在恢复时间以前对耗尽的额度继续重试 |
| 多次连续收到 `retry-after=30` | 依次等待 60、120、240、480 秒，第四次等待后结束 |

官方依据见 [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)、[GraphQL rate limits](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api) 和 [Dependency caching reference](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching)。

### R8-03 [P2] GraphQL 恰好达到 20 点停止线时，目标 PR 仍无法满足完整计算保证

**位置**

- `lld-opus.md:323-329,335,337-345,422`
- `api-opus.md:28,55-78`
- `tdd-opus.md:76,92,103,113,137-138`
- `ac-opus.md:21`
- ADR 0026 第 27、36 行

**问题**

第八版将三份额度的停止判断放在每个 PR 和每一轮开始前，包括写前复核的第二、三轮。

其中 GraphQL 的停止线为剩下不到 20 点。

另一方面，第 345 行和第 422 行规定，算到目标 PR 时三份额度都过了停止线，输入保持不变，也没有次级限流及写入回应丢失，就一定完整算完并写好。

考虑以下输入。

- 手动指定目标 PR，且只有这一张 PR。
- REST 和 gate App 额度充足。
- 读完目标 PR 的 `GET /pulls/{n}` 时，GraphQL 恰好剩 20 点。
- 每轮只有一次关联 Issue 查询，实际成本为 1 点。
- 输入完全稳定，第二轮复核即可完成。
- 没有其他 workflow 争用额度。

按照当前规则：

| 步骤 | GraphQL 剩余 | 判定 |
| --- | ---: | --- |
| 第一轮开始前 | 20 | 没有低于停止线，允许开始 |
| 第一次关联查询以后 | 19 | 查询成功 |
| 第二轮复核开始前 | 19 | 低于停止线，停止细算 |
| 第 7 步 | 19 | 目标 PR 进入 `pending` |

这个反例不需要外部额度抢占、输入变化或 GitHub 接口异常。

第 345 行的条件已经满足，实际却不能完成第二轮复核。

REST 的停止判断使用剩余最坏成本，gate App 的停止判断也已考虑实际写入次数。GraphQL 仍采用每轮固定比较 20 点的写法，三者对“开始以后能否完成”的含义不一致。

**要求修改**

1. 明确 20 点是希望保留到计算结束的余量，还是开始处理一个 PR 的入场条件。
2. 若每一轮都要维持 20 点余量，开始处理目标 PR 时应同时计入剩余轮次的 GraphQL 预算。
3. 若 20 点只是入场条件，进入后应明确哪些已预留的复核请求可以继续执行，仍然遵守真实剩余额度和主要限流规则。
4. 不能把“约 1 点”的估算直接当成绝对上界。需要说明实际成本增加或者共享额度被其他运行使用时，保证如何降级。
5. 同步 AC-15、ADR 0026 和 G 系列测试。

建议至少覆盖初始 GraphQL 剩余 19、20、21、22、23 点，以及第二轮需要第三轮复核、查询实际成本高于估算的情况。

该项不要求取消 20 点的安全余量，也不要求改变第七轮已经接受的分批成功机制。

### R8-04 [P2] gate App 按实际结果数计算停止线以后，仍不能保证额度恢复就能完成至少一个 PR

**位置**

- `lld-opus.md:313-322,334-352,369,422-427`
- `api-opus.md:42-43`
- `tdd-opus.md:93,97-98,113-115,137-140`
- `ac-opus.md:21`
- ADR 0026 第 27、36、39 行

**问题一，达到停止线时未必还够写完所有 `pending`。**

第 342 行的两个前置阈值分别使用以下估算。

```text
开始列以前：3 × head 数 + 50
列到一半：已经列过的 head 数 + 50
```

到了真正计算 PR 以前，才根据第 4 步记录的实际结果数计算写入成本。

沿用第八版已有 G-119 的输入，只把 gate App 剩余额度从 150 改成 100。

- 需要处理一个 head。
- 两个 suite。
- 第一个 suite 有 101 个同名结果，第二个有 1 个。
- 每个结果都是原来的通过，需要全部改为 `pending`。

| 项目 | 次数 |
| --- | ---: |
| 初始额度 | 100 |
| 开始列以前的阈值 | 53 |
| 完整预读请求 | 4 |
| 预读完成后剩余 | 96 |
| 实际待更新结果 | 102 |
| 完成细算要求的 gate App 阈值 | 152 |

开始预读能够通过，预读也能够完整结束。随后触发实际计算停止线，但只剩 96 次写额度，连 102 个原有结果都无法全部改写。

`lld-opus.md:352` 和 G-82 已经允许写不完时运行失败，这一失败处理可以保留。

矛盾在于第 343 行仍声明达到停止线时 gate App 必然够写完“没算到”。这项保证不成立。

REST 也有类似的表述问题。开头剩余 10 到 199 次时允许继续第 1 步，但触发停止线时不可能保证仍有 200 次余量。

**问题二，额度恢复以后仍可能长期无法开始细算。**

现有算法要求计算每个 PR 以前，为其余所有未计算的 PR 同时保留写“没算到”的预算，并额外保留 50 次。

考虑一个有效的极端输入。

- 只有 5 张打开着的本仓库 PR，head 各不相同。
- 每个 head 有一个 gate App 的 suite。
- 每个 suite 有 980 个同名检查。
- gate App 的初始可用额度为 5,000。
- 没有其他请求消耗额度，REST 和 GraphQL 充足。
- 所有输入保持稳定，没有手动运行连续占用。

GitHub 官方允许单个 suite 保留最多 1,000 个同名 check runs，因此 980 个没有超过该项平台限制。

计算如下。

```text
预读请求 = 5 × (1 + ceil(980 / 100)) = 55
预读后余额 = 5,000 - 55 = 4,945
开始细算所需 = 5 × 980 + 50 = 4,950
```

有：

```text
4,945 < 4,950
```

于是每次额度恢复后仍会在第一个 PR 停止。

假设第 7 步成功把所有已有通过改为 `pending`，下一次运行的结果数量仍然没有减少。第 340 行按结果数量计算预算，没有把已有且无需重新写入的失败结果从其他 PR 的写入成本中排除。

于是即使下一次运行能够免去全部 `pending` 写入，也可能继续按 4,950 次的成本停止。手动指定目标 PR 同样不能解决。

这个例子只涉及停止线判断，不依赖 4,900 次实际 PATCH 能否避开次级限流。

**问题三，第 3 步与第 4 步的写入顺序和失败范围不够明确。**

第 3 步先处理作废和共用提交，第 345 行也明确把第 3 步列在目标 PR 计算以前。

但第 342 行和 G-82 在第 4 步预读额度不足时要求“这次运行不写任何结果”。如果第 3 步已经实际提交了作废或共用结果，这个条件无法追溯满足。

**要求修改**

1. 把停止前预估、已完整预读后的准确预算、实际额度耗尽分开描述。
2. 明确是否必须先预读全部相关 head 再执行第 3 步写入，或者调整失败条件为停止后续写入，保留此前已经成功的操作。
3. 计算第 7 步的真实必要写入次数。对于已经全部为本 PR 有效失败、按规则不需要改写的结果，可以按实际需要保留预算。
4. 为“额度恢复后至少算完第一张 PR”和“每个 PR 最后都算得到”增加 gate App 容量、共同读取、有效重试等前提。
5. 若稳定输入下完整额度仍不足，给出明确的诊断和恢复方式，避免永远只要求等待下一次额度恢复或者重复手动运行。
6. 同步 LLD 7.6、AC-15 和 ADR 0026，避免继续从单个 PR 的 REST 上限直接推导整个运行的处理能力。

至少增加以下测试。

| 场景 | 期望 |
| --- | --- |
| G-119 的 102 个结果，初始 gate App 剩 100 次 | 明确无法保证完成收尾，运行失败，不宣称旧通过已全部清除 |
| 5 个 head 各 980 个结果，恢复至 5,000 次 | 明确采用何种计算策略或进入容量异常恢复 |
| 同上，其他 head 全部是不用重写的本 PR 失败 | 不应因为虚计全部写入成本而永久无法计算第一个 PR |
| 第 3 步已经成功作废，随后预读额度不足 | 明确已完成的写入保留，后续停止，运行失败 |
| REST 开头只剩 10、50、199 次 | 不宣称触发停止线时仍保留了 200 次 |

本项接受按实际数量计算预算的总体方向。无需为了通过本轮复查强行设置每个 head 的历史结果数量上限。

### R8-05 [P2] 可信副本启动前没有验证 Git 目录，固定路径上的 linked worktree 仍可能通过

**位置**

- `lld-opus.md:188-214,444-445,482`
- `tdd-opus.md:189-201,219,259`
- `hld-opus.md:38`
- `CONTRIBUTING.md:130`
- ADR 0024 第 18 行
- ADR 0026 第 38 行

**问题**

第八版将可信副本的更新和启动前检查分开，修复了上一轮错误工作区可能先被 checkout 的问题。

但两个阶段对“独立 clone”的判断条件没有保持一致。

| 检查项 | 更新前 | 启动前 |
| --- | --- | --- |
| 固定路径 | 有 | 有 |
| `--show-toplevel` | 有 | 有 |
| `--absolute-git-dir` | 有 | 缺失 |
| 工作区干净 | 由启动前检查 | 有 |
| HEAD 等于远端 `main` | 更新后检查 | 有 |

C-1c 已经明确将放在固定路径上的 linked worktree 判为不符合可信副本要求。

考虑该 worktree 同时满足以下条件。

- 顶层目录正好是预定的固定路径。
- 工作区干净。
- HEAD 正好等于远端 `main`。
- Git 目录位于另一个开发仓库的管理目录中。

直接执行第 203–208 行的启动前核对，可以通过当前列出的所有条件。

此时不需要先执行更新，因为 HEAD 已经是最新的。更新前的 `--absolute-git-dir` 检查没有机会生效。

脚本自己的兜底同样主要检查工作区状态和 HEAD，不能证明这是独立 clone。

该反例本身不意味着已经发生密钥泄露。但既然契约明确禁止与开发仓库共用的 worktree，正式带凭据的启动流程必须能够识别这一情况。

**要求修改**

1. 在每次启动前核对中补上与更新前一致的 Git 目录检查。
2. 如实现需要同时识别共享管理目录，可额外验证 Git common directory，路径解析和规范化规则保持一致。
3. C-1c 增加直接执行启动前核对的测试，不先调用更新流程。
4. 增加固定路径上的 linked worktree 干净、HEAD 恰好等于 `main` 的情况，预期仍然拒绝启动。
5. 三个脚本采用同一套可信副本前置条件，正式验收的负向测试继续不使用真实令牌或私钥。

本轮没有创建 worktree，也没有执行 checkout。上述结论来自已经写明的命令顺序和 Git 目录判定条件的静态分析。

### R8-06 [P2] C-5 要求云端运行三个脚本并实际连接 GitHub，与角色 App 私钥只允许留在 Owner 本机的约束冲突

**位置**

- `tdd-opus.md:189,199-200`
- `lld-opus.md:181-182,213-220,482-486`
- `api-opus.md:7-22,211-223`
- `hld-opus.md:38-41`
- `ac-opus.md:10`
- `CONTRIBUTING.md:130`
- ADR 0024 第 18–19 行

**问题**

C-5 当前规定：

> 在 Owner 的 Mac 和云端会话上，用 `-B -E -s -S` 启动三个脚本，各连一次 GitHub。

三个脚本包括 `submit_review.py`、`merge_check.py` 和 `check_settings.py`。

后两个脚本可以在云端使用允许的只读访问路径。但 `submit_review.py` 的正式调用方式需要角色 App 的私钥和本机配置，`--check` 也需要使用该私钥签署 JWT。

同时，HLD 和 ADR 明确规定：

- 角色 App 私钥只放在 Owner 的 Mac 上。
- 云端会话不能携带角色 App 的令牌。
- 云端角色的 Review 由 Owner 本机的 Claude 代为提交。

所以按照当前正式 CLI，云端不能在遵守私钥约束的同时完成 `submit_review.py` 的真实 GitHub 身份检查。

`--dry-run` 也不能直接代替，因为 R-9 要求它不发送请求。

本轮加固了真实凭据的可信副本边界，应该同时消除这项互相冲突的验收要求。

**要求修改**

将 C-5 分成以下几类。

| 环境 | 验收内容 |
| --- | --- |
| Owner 本机 | 从可信副本启动三个脚本。角色 App 用 `--check` 验证 JWT、安装范围和 HTTPS，其他两个脚本按允许的只读方式连接 GitHub |
| 云端会话 | 从可信副本启动 `merge_check.py` 和 `check_settings.py`，验证 HTTPS 及允许的代理访问路径 |
| 云端的 Review 脚本 | 只做不接触真实私钥的启动、模块导入和 fixture 测试；若需要验证其网络客户端，可使用无凭据、只读且不涉及角色身份的独立 HTTPS 验证入口 |

明确云端无需取得角色 App 私钥或 installation access token，也不因缺少这些凭据判定 C-5 失败。

这是一项测试契约修订，不要求增加正式提交 Review 的云端运行权限。

### R8-07 [P3] AC-15 要求摘要带 attempt，LLD 的摘要字段和 G-49 尚未完全同步

**位置**

- `ac-opus.md:21`
- `lld-opus.md:399-412`
- `api-opus.md:43-45`
- `tdd-opus.md:81`
- ADR 0026 第 25 行

**问题及建议**

AC-15 明确要求 `external_id` 和摘要写明运行编号、第几次执行和读取时间。

LLD 第 400 行已经把 `attempt` 加入 `external_id`，但第 411–412 行列举的完整与非完整摘要字段仍只写了运行编号。G-49 也只对 `external_id` 明确要求 `attempt`。

建议统一为：

- 完整结果摘要同时写 `run` 和 `attempt`。
- `pending`、`void`、`shared`、`error` 摘要也保留这两个字段。
- G-49 对摘要和 `external_id` 分别断言。
- ADR 0026 第 25 行同步写明运行编号及其 attempt。

机器核对已经能够从 `external_id` 读取 attempt，因此本项主要影响人工追踪和验收一致性，不阻塞批准。

### R8-08 [P3] 两个 workflow 的 relay 路径说明和若干流程入口仍可进一步统一

**位置**

- `lld-opus.md:146-148,284,306,347-352,464-476`
- `api-opus.md:243-246`
- `tdd-opus.md:79,274,348`
- `docs/00-workflow/collaboration-process-opus.md:143,157,249`
- `docs/00-workflow/agent-workflow.md:65`
- `CONTRIBUTING.md:84`
- `.github/pull_request_template.md:58-60`
- `spec-opus.md:54,58`
- `ac-opus.md:20-21`

**建议**

1. `review-gate` 的 relay 路径判断已支持精确文件路径以及 `@ref` 形式，看板同步第 148 行仍只写原始路径。建议直接引用 7.1 的同一判断条件，并给 G-47、B-10 增加带 ref 的正向 fixture。
2. 流程文档第 157、249 行和 LLD 第 306 行仍容易被理解为每次运行都能完成全部 PR 的细算。建议统一为全量列举、按当前状态处理，额度不足时允许按规则分批，并引用 LLD 7.3。
3. `api-opus.md:246` 对合并前核对自身遇到限流规定稍后重新跑脚本，LLD 7.7 第 5 步可以显式补上这一分支，避免和重新手动运行 workflow 的三次上限混淆。
4. `spec-opus.md:58` 的 Owner 确认事项只有流程文档第 11 节第 11 条，AC-14 和流程文档第 237 行还包括第 4 条补充，建议同步。
5. `spec-opus.md:54` 可以补充按需执行的 9.0 身份登记步骤，保持四次正式探针与前置登记的区别。

以上属于文档一致性和可维护性建议，不单独阻塞批准。

## 五、实际执行的检查

### 5.1 Git 范围、提交和工作区

工作目录为 `<review-root>`。

实际执行的只读 Git 检查包括：

```sh
git --no-optional-locks status --short --branch
git rev-parse HEAD origin/main
git merge-base origin/main HEAD
git log --format='%h %s' origin/main..HEAD

git diff --stat 9b3864f..fd73fcc
git diff --stat fd73fcc..ce1957b
git diff --stat c72450be0b9b67fbfc0ef5c8c81395285f41df61...ce1957ba83413732334562ec2ee5f905939fb1cb

git diff 9b3864fd68b128bf70de4e5993c300fb269c676f..ce1957ba83413732334562ec2ee5f905939fb1cb
git diff c72450be0b9b67fbfc0ef5c8c81395285f41df61...ce1957ba83413732334562ec2ee5f905939fb1cb

git diff --check 9b3864fd68b128bf70de4e5993c300fb269c676f..ce1957ba83413732334562ec2ee5f905939fb1cb
git diff --check c72450be0b9b67fbfc0ef5c8c81395285f41df61...ce1957ba83413732334562ec2ee5f905939fb1cb
```

两组完整 diff 在 `python3 -B -c` 启动的进程内读取，逐个解析 hunk，将新增行和上下文行与当前文件对应位置比较。另行查看本轮修改前的主要契约文字及整个 PR 中的入口文件、模板、ADR 修订说明和检查脚本差异。

| 检查 | 实际结果 |
| --- | --- |
| HEAD | `ce1957ba83413732334562ec2ee5f905939fb1cb` |
| `origin/main` | `c72450be0b9b67fbfc0ef5c8c81395285f41df61` |
| merge base | 与指定基线一致 |
| `9b3864f..fd73fcc` | 3 个文件，新增 1,201 行，删除 1 行 |
| `fd73fcc..ce1957b` | 14 个文件，新增 249 行，删除 116 行 |
| 本轮完整增量 | 2 个提交，17 个文件，新增 1,450 行，删除 117 行 |
| 整个 PR | 14 个提交，35 个文件，新增 8,121 行，删除 37 行 |
| 完整 diff 进程内核对 | 通过，两组计数与 Git 统计一致 |
| 两次 `git diff --check` | 退出码均为 0 |
| 工作区 | 检查前后均为 `## HEAD (no branch)`，没有文件变更 |

提交历史如下。

```text
ce1957b docs: bind the merge check to run attempts and settle rate limit waits-opus
fd73fcc docs: store the round-seven reviews of PR 13-opus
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

14 条 commit subject 均以 `-opus` 结尾。

`fd73fcc` 的变更范围确认为第七轮两份审阅原文和 `docs/README.md`。`docs/README.md:74` 已登记两份第七轮报告。

`ce1957b` 修改的 14 个文件与任务描述一致。本轮另外检查了整个 PR 中的 `AGENTS.md`、根目录 README、PR 模板、流程文档、ADR 0021 和 0023 的修订说明、ADR 0024–0026、节点文档、现行 CI 及文档检查脚本。

报告引用的文件行号均使用 `grep -n` 或 `sed -n` 核对。

部分 Git 调用出现系统工具无法创建缓存的沙箱提示。相关 Git 命令正常完成，结果未受影响。未为消除提示而申请写权限。

### 5.2 指定文档检查

执行命令：

```sh
python3 -B tools/docs/check_workflow_docs.py
```

退出码为 `0`。

完整输出如下，原样保留 warning。

```text
links: ok
  warning: found only from the repository root, broken on GitHub: docs/04-reviews/github-native-workflow-rereview-neon.md -> docs/adr/0026-credentials-only-in-reviewed-main-opus.md
flow chart in prose: ok
flow chart in diagrams: ok
retired rules: ok
templates: ok
chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 129
```

**文档检查通过，包含 1 条非阻塞 warning。**

该 warning 来自已存档的历史审阅原文。检查脚本在审阅归档的限定 fallback 中找到了仓库根目录下的目标文件，并保留该链接在 GitHub 页面无法按原写法解析的提示。

行为符合 `tools/docs/check_workflow_docs.py:278-340,502-528` 和 `tdd-opus.md:317-322` 的约定。本轮不要求修改历史审阅原文。

### 5.3 文档检查脚本的进程内回归

使用 `python3 -B -c`、`runpy.run_path` 和 `unittest.mock.patch`，在进程内替换文档读取函数，提供合成 Markdown，不创建临时文件。

退出码为 `0`。

实际覆盖 `tools/docs/check_workflow_docs.py:41-47,160-173,380-386` 中的五份规则文件和 PR 模板。

参与回归的八条旧说法如下。

```text
连着几次都过期
跑完用只读的 `tools/github/merge_check.py`
用 `tools/github/merge_check.py` 核对
- [ ] commit 信息里没有 Closes
重来三次
只从干净的 `main` 副本运行
运行没成功就不合并
没得到“可以合并”的重新手动运行
```

四条现行说法如下。

```text
从可信副本跑只读的 `tools/github/merge_check.py`
第一次也算，一共最多三次
只从可信副本运行
按 LLD 7.7 第 5 步分情况处理
```

实际输出：

```text
retired 48
current 24
link cases 7
```

| 检查 | 结果 |
| --- | --- |
| 八条旧说法分别放入五份规则文件及 PR 模板 | 48/48 正确报错 |
| 四条现行说法分别放入五份规则文件及 PR 模板 | 24/24 未误报 |
| 审阅归档根目录相对链接 | 通过，保留 warning |
| 审阅归档 `./` 链接找不到文件 | `missing file` |
| 审阅归档 `../` 链接找不到文件 | `missing file` |
| 仓库根目录绝对链接 | 通过，无 warning |
| percent-decoding 后落到仓库外的链接 | `outside repository` |
| 普通节点文档尝试使用审阅归档 fallback | `missing file` |
| 审阅归档 fallback 找到文件但锚点不存在 | `missing anchor`，保留 warning |

共 79 组检查符合预期。本轮文档检查脚本的新增旧说法没有发现阻塞性回归。

### 5.4 规则集 JSON、CI 和 GraphQL 静态核对

使用 `python3 -B -c` 在内存中解析 LLD 第 6 节 JSON、当前 CI 文件和 API 文档中的 GraphQL 查询。

退出码为 `0`。

实际输出：

```text
CI ['repo-hygiene', 'enrichment-unit-tests', 'mysql-migrations', 'ai-service', 'business-api-verify', 'web'] ['merge']
queries 6 pageInfo 6 rateLimit 5
```

| 检查 | 结果 |
| --- | --- |
| LLD 规则集 JSON | `json.loads` 解析成功 |
| `allowed_merge_methods` | `["merge"]` |
| 必过 CI context | 六项与现有 CI job 名称、顺序一致 |
| CI 的 `pull_request` 目标分支 | `[main]` |
| CI 的 `push` 分支 | `[main]` |
| GraphQL 查询 | 6 段均含 `pageInfo` |
| 看板查询 | 5 段均含 `rateLimit { cost remaining resetAt }` |
| 看板首页 | 包含 `totalCount` |
| mutation 的剩余额度来源 | API 和 LLD 均已明确使用响应头 |
| 临时规则集 T | 正式审阅探针不加入现有六项 CI，正式规则集由 E-3 验证 |

对应配置见 `lld-opus.md:228-265,554`、`api-opus.md:57-72,95-207` 和 `.github/workflows/ci.yml:3-8,18-19,127,173,292,312,334`。

本项验证 JSON、CI 名称和 GraphQL 文档结构。没有连接 GitHub，也没有对真实 GraphQL schema 执行查询。

### 5.5 R、attempt、运行窗口与写入记录的进程内推演

根据 `lld-opus.md:400,446-462` 和 `tdd-opus.md:148-185`，使用 `python3 -B -c` 建立简化判定模型。

退出码为 `0`。

实际输出：

```text
attempt predicate: 11/11
999 eligible for further checks True
1000 eligible for further checks False
1001 eligible for further checks False
same SHA post then update {'H1': {1: ('-', 'shared', 1)}}
```

11 组 attempt 判定如下。

| 场景 | 推演结果 |
| --- | --- |
| R 首次成功，写入者为 R 的第 1 次执行 | 允许继续 |
| R 首次成功，结果写的是 attempt 2 | 拒绝 |
| 初次读取 R 成功，列表中已是 attempt 2、运行中 | 拒绝 |
| 初次读取 R 成功，列表中已是 attempt 2、失败 | 拒绝 |
| 列表缺少 R | 拒绝 |
| 列表中 R 重复 | 拒绝 |
| R 的 job 返回 attempt 2 | 拒绝 |
| 最后复核时 R 已经被 Re-run | 拒绝 |
| 最后复核时实际写入者 F 已经被 Re-run | 拒绝 |
| F 首次执行晚于 R 的 job，成功写结果 | 允许继续 |
| F 在 R 创建前已被 Re-run，指定 attempt 的 job 晚于 R 开始并成功 | 允许继续 |

这部分推演支持 R7-01 已解决的判断。

运行数达到 1,000 时拒绝继续核对，符合 M-29。

同一 SHA 的记录推演中，A 首次创建检查后，B 又使用同一 SHA，原记录被更新为 `shared`，保留原检查编号，没有再次创建检查。这与 G-112 的修订一致。

上述模型只验证所列判定分支，不代表实现脚本已经通过单元测试。

### 5.6 合并前目标 PR 一致性的反例推演

使用 `python3 -B -c`，固定第一次读取的目标 PR 为编号 7、head H1、目标分支 `main`、base SHA M1。

分别比较当前第 460 行的“不存在其他共用提交的 PR”条件，以及增加目标 PR 自身一致性核对后的结果。

实际输出：

```text
same no other True consistent True
moved no other True consistent False
closed no other True consistent False
base changed no other True consistent False
shared no other False consistent False
```

| 后续列表 | 现有共用提交条件 | 目标 PR 自身仍一致 |
| --- | --- | --- |
| A 保持 H1、M1 | 满足 | 是 |
| A 已换成 H2 | 满足 | 否 |
| A 已关闭，列表中没有 A | 满足 | 否 |
| A 仍是 H1，但 `base.sha` 已是 M2 | 满足 | 否 |
| 另一张 PR 也使用 H1 | 不满足 | 否 |

结果表明，排除其他 PR 共用提交不能证明目标 PR 自己仍然对应正在核对的版本，支持 R8-01。

### 5.7 REST、GraphQL、gate App 和退避时间的边界推演

使用 `python3 -B -c` 进行进程内计算。

退出码为 `0`。

实际输出：

```text
max rest 1 118
max rest 2 120
REST 320 available 115 need 117
REST 330 available 125 need 117
graphql 19 ['pending', 'pending']
graphql 20 ['start', 'pending']
graphql 21 ['start', 'start']
app 202 after 198 preflight ok True compute True write all True
app 150 after 146 preflight ok True compute False write all True
app 100 after 96 preflight ok True compute False write all False
5 heads 980 checks 4945 threshold 4950 can write all True
job elapsed 10 wait 3600 gap 0
job elapsed 90 wait 1500 gap 2100
job elapsed 0 wait 6900 gap 300
short retry-after [60, 120, 240, 480]
```

#### 单个 PR 的 REST 上限

打开着的 PR 不超过 100 个时：

```text
3 × (1 + 30 + 3 + 3) + 3 + 2 × (1 + 1) = 118
```

其中包含三轮 PR、文件、提交和 Review 读取，最多三条候选原稿提交，以及后两轮的打开 PR 列表和 `main` 版本读取。

打开着的 PR 有 120 个时，两轮复核分别需要多读一页：

```text
3 × (1 + 30 + 3 + 3) + 3 + 2 × (2 + 1) = 120
```

G-117 和 G-118 的数字正确。

#### 上轮 320 次 REST 的反例

| 初始 REST | 共同读取 | 已读目标 PR | 扣除预留 200 后可用 | 剩余最坏成本 | 结果 |
| --- | ---: | ---: | ---: | ---: | --- |
| 320 | 4 | 1 | 115 | 117 | `pending` |
| 330 | 4 | 1 | 125 | 117 | 可以细算 |

第八版已正确修复上一轮共同读取遗漏的问题。

#### GraphQL 停止线

固定每轮消耗 1 点，比较开始前的剩余额度。

| 初始 GraphQL | 第一轮 | 第二轮 |
| --- | --- | --- |
| 19 | 停止 | 不进入 |
| 20 | 开始 | 停止 |
| 21 | 开始 | 开始 |

支持 R8-03。

#### gate App 的多结果预算

固定两个 suite、102 个同名结果、预读四次。

| 初始额度 | 预读后剩余 | 满足细算阈值 152 | 足够改写 102 个结果 |
| --- | ---: | --- | --- |
| 202 | 198 | 是 | 是 |
| 150 | 146 | 否 | 是 |
| 100 | 96 | 否 | 否 |

G-119 已覆盖前两行，第三行仍需补充。

五个 head 各有 980 个结果时，5,000 次初始额度扣除预读后仅剩 4,945 次，低于当前要求的 4,950 次。支持 R8-04。

#### 次级限流

连续四次收到 `retry-after=30` 时，按第八版取最大值的规则依次等待 60、120、240、480 秒，运行内部的递增退避正确。

job 已执行 90 分钟时收到 3,600 秒的服务器等待要求，扣除 5 分钟收尾预留，本次只能等待 1,500 秒，尚有 2,100 秒未覆盖。

支持 R8-02。

以上均为基于契约的计算和最小状态模型，没有使用任何真实 GitHub 额度。

### 5.8 Python 启动环境检查

使用 `python3 -B -E -s -S -c` 检查当前解释器 flags、`site` 加载状态，并在进程内导入 `ssl`、`urllib.request` 和 `json`。

退出码为 `0`。

实际输出：

```text
1 1 1 False
```

| 检查项 | 结果 |
| --- | --- |
| `sys.flags.ignore_environment` | 1 |
| `sys.flags.no_user_site` | 1 |
| `sys.flags.no_site` | 1 |
| `site` 已加载 | 否 |
| 指定标准库模块能够导入 | 是 |

与 LLD 第 5 节的 Python 启动要求一致。

本轮没有实际建立可信 clone，没有执行 fetch 或 checkout，也没有使用真实凭据进行 HTTPS 请求。可信副本启动流程的剩余问题由静态分析得出，见 R8-05、R8-06。

### 5.9 本轮未执行的操作

- 未修改、新建或删除任何仓库文件。
- 未切换提交，未执行 commit、stash、reset、clean 或 push。
- 未使用 GitHub 凭据，未登录 GitHub。
- 未调用 GitHub 仓库 REST API、GraphQL API 或任何写入接口。
- 未提交 Review、评论或修改 PR。
- 未建立、修改、停用或删除 App、Environment、Project、规则集及 workflow。
- 未执行真实 GitHub 探针。
- 未将仓库文件、代码、凭据或业务数据发送给外部服务。
- 未获取或参考另一位审阅方的第八轮复查结论。
- 所有实际执行的 Python 命令均带 `-B`。
- 脚本行为验证和状态推演均在进程内完成。

## 六、GitHub 可行性核对

本轮外部核对只使用 `docs.github.com` 的公开官方文档。没有通过账号、仓库 API 或其他外部服务核实本仓库的实际配置。

### 6.1 Workflow、运行身份和合并前核对

| 核对项 | 本轮判断 | 官方依据及后续条件 |
| --- | --- | --- |
| 按 workflow 文件名取得工作流编号 | 可行 | [REST API endpoints for workflows](https://docs.github.com/en/rest/actions/workflows) 支持以 workflow 文件名查询工作流对象 |
| Re-run 保留运行编号 | 已确认 | [Variables reference](https://docs.github.com/en/actions/reference/workflows-and-actions/variables) 明确 `GITHUB_RUN_ID` 不变，`GITHUB_RUN_ATTEMPT` 从 1 开始递增 |
| 按 attempt 读取 job | 可行 | [List jobs for a workflow run attempt](https://docs.github.com/en/rest/actions/workflow-jobs#list-jobs-for-a-workflow-run-attempt) 提供指定 attempt 的读取接口，公开资源存在无需认证的读取路径 |
| R 的三种 `path` 写法 | 设计可接受，实际格式待测 | [Workflow runs API](https://docs.github.com/en/rest/actions/workflow-runs) 的示例包含带 `@main` 的路径。继续由 E-16、E-17 记录本仓库不同事件的实际字段 |
| job 顺序 | 第八版处理方向正确 | [Control the concurrency of workflows and jobs](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency) 说明等待并发组的先后和 workflow 发起顺序可能不同 |
| workflow runs 查询上限 | 第八版保守处理可接受 | [List workflow runs for a workflow](https://docs.github.com/en/rest/actions/workflow-runs#list-workflow-runs-for-a-workflow) 明确使用 `head_sha`、`created` 等过滤时一次搜索最多返回 1,000 条 |
| `run_started_at`、`updated_at` 和缺失字段 | 需要实测 | 保留 E-16、E-17。影响 attempt 或运行先后判断的必要字段缺失时，应保守拒绝 |
| PR 详情和列表的一致性 | 接口支持，契约需修改 | [Pull requests API](https://docs.github.com/en/rest/pulls/pulls) 提供 `head`、`base` 及对应 SHA，可用于 R8-01 的一致性核对 |
| 同一提交上的多个检查 | 第八版处理方向正确 | [Check runs API](https://docs.github.com/en/rest/checks/runs) 支持 `filter=all`，并说明同一 suite 的同名检查达到数量上限后会清理旧记录 |
| 按 gate App 枚举 check suite | 可行 | [Check suites API](https://docs.github.com/en/rest/checks/suites) 支持 `app_id` 过滤。直接按 reference 查询 check runs 的 1,000 个 suite 限制仍应通过分层枚举避免 |

对 R、窗口及 attempt 的改法，本轮没有发现仍能复现 R7-01 原反例的路径。R8-01 是目标 PR 与 `main` 在核对过程中的另一类状态一致性问题。

### 6.2 额度、限流与并发

| 核对项 | 本轮判断 | 官方依据及后续条件 |
| --- | --- | --- |
| `GITHUB_TOKEN` REST 额度 | 数值正确 | [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 说明普通仓库每仓库每小时 1,000 次 |
| `GITHUB_TOKEN` GraphQL 额度 | 数值正确，停止线保证需修改 | [GraphQL rate limits](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api) 说明普通仓库每仓库每小时 1,000 点，见 R8-03 |
| `GET /rate_limit` | 可作为预检 | [REST API endpoints for rate limits](https://docs.github.com/en/rest/rate-limit/rate-limit) 提供 `core`、`graphql` 等资源信息。响应头与额度查询不一致时，应以实际请求的响应头为准 |
| 主要额度耗尽 | 第八版改法可以接受 | [REST 限流说明](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 和 [GraphQL 限流说明](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api) 要求耗尽后等待恢复时间 |
| 次级限流查询 | 无法通过额度预检确定是否恢复 | [REST 限流说明](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 明确没有查询次级限流状态的接口，见 R8-02 |
| 连续次级限流 | 运行内递增退避正确，跨运行仍需修改 | 同一官方说明要求遵守服务器等待时间，持续失败时增加等待并限制重试次数 |
| 低信任触发器的缓存权限 | 作者处理记录的依据需要修正 | [Dependency caching reference](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching) 和 [Workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#cache-mode) 区分默认限制和显式 `cache-mode`，并警告扩大写权限带来的安全风险 |
| gate App installation access token 时效 | 1 小时正确 | [Generating an installation access token](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app) 说明有效期为一小时。等待后重新换令牌的方向正确 |
| 每个 suite 的同名检查数量 | 允许存在大量重复结果 | [Check runs API](https://docs.github.com/en/rest/checks/runs) 允许同一 suite 中最多 1,000 个同名检查，R8-04 的容量输入没有超过这一上限 |
| 改卡 mutation 的响应头 | 可行 | [GraphQL rate limits](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api) 支持通过响应头检查所用额度 |
| 每秒一次 mutation | 只能说明所计算的点数限制 | [REST 限流说明](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 还列出一般性的内容创建频率限制。第八版已在 B-39 中正确缩小保证范围 |

### 6.3 身份、规则集、设置与看板

| 核对项 | 本轮判断 | 官方依据及后续条件 |
| --- | --- | --- |
| App 提交原生 Review | API 支持 | [Pull request reviews API](https://docs.github.com/en/rest/pulls/reviews) 支持指定 `commit_id`、`APPROVE` 和 `REQUEST_CHANGES`，要求 Pull requests 写权限 |
| GraphQL 机器人账号编号 | 有对应字段 | [GitHub Apps GraphQL reference](https://docs.github.com/en/graphql/reference/apps) 提供 Bot 的 `databaseId`，具体账号的 login 形式和可见性由 E-21、E-1、E-5 确认 |
| App 的批准计入原生批准数 | 必须实测 | 继续保留 E-1 的 Contents 权限决策表、Owner 确认和异常恢复 |
| gate App 的检查来源 | 前提正确，实际绑定必须实测 | [Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) 明确安装权限、近期 check run 和已有 required status check 等条件，保留 E-12 |
| 规则集绕过名单 | 第八版处理正确 | [REST API endpoints for rules](https://docs.github.com/en/rest/repos/rules) 明确 `bypass_actors` 仅在调用者对规则集具有写权限时返回。字段缺失不能按空名单处理 |
| Environment 分支和 tag 限制 | 设计有官方依据，仍需真实负向测试 | [Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) 说明部署分支和 tag 条件与运行的 `GITHUB_REF` 匹配。继续保留 E-8 占位值验证 |
| PR 文件和提交读取上限 | 数值正确 | [Pull requests API](https://docs.github.com/en/rest/pulls/pulls) 说明文件列表最多返回 3,000 个文件，提交列表最多 250 条 |
| 正文和侧栏关联 Issue | 查询方向正确 | [GraphQL Pull requests](https://docs.github.com/en/graphql/reference/pulls) 和 [GraphQL Issues](https://docs.github.com/en/graphql/reference/issues) 的关联字段默认包含手动关联，仍应执行 E-13、E-18 |
| 默认 merge commit 信息 | E-19 修订可接受 | [Repositories API](https://docs.github.com/en/rest/repos/repos) 支持 `MERGE_MESSAGE`、`PR_TITLE`、`PR_BODY`、`BLANK` 等配置值 |
| CI 与 gate App 检查能否共同满足 | 必须实测 | 保留 E-3，正式 PR 上不能共同满足时回退第一步 |
| 情况 B 的 conversation resolution | 必须实测 | 保留 E-7，不生效时不上第二步 |
| 个人 Project 的实际令牌权限与代理行为 | 必须实测 | 保留 E-4，先用最小 `project` scope，记录实际缺失权限 |
| REST API 版本 | 本轮没有阻塞问题 | [API Versions](https://docs.github.com/en/rest/about-the-rest-api/api-versions) 列明 `2022-11-28` 的支持期截至 2028-03-10，当前契约指定版本仍在支持期内 |

### 合并前需要关闭的问题

| 编号 | 级别 | 需要完成的契约修订 |
| --- | --- | --- |
| R8-01 | P1 | 合并前核对目标 PR 自身在后续列表中的存在性、head、目标分支和 `main` 版本，拒绝已经观察到的不一致 |
| R8-02 | P2 | 修正次级限流等待时间的推导，补齐跨运行和共享额度的恢复约束，删除没有依据的请求次数上界 |
| R8-03 | P2 | 统一 GraphQL 每轮停止线与目标 PR 完整计算保证 |
| R8-04 | P2 | 修正 gate App 收尾预算及额度恢复后的处理能力保证，明确结构性容量不足的恢复方式 |
| R8-05 | P2 | 启动前也验证可信副本的独立 Git 目录，覆盖固定路径上的 linked worktree |
| R8-06 | P2 | 修正 C-5 云端验收，使其与角色 App 私钥只留在 Owner 本机的约束一致 |
| R8-07 | P3 | 摘要中的 attempt 字段与 AC-15、G-49 同步，不阻塞批准 |
| R8-08 | P3 | 统一 relay 路径判断、分批处理及少数流程入口文字，不阻塞批准 |

本轮指定文档检查、两组 Git 差异格式检查、79 组文档检查脚本回归和静态配置核对均通过。

第八版对 R 的 attempt 绑定、REST 耗尽后的停止写入、检查记录更新、首次身份登记以及 E-19 的修改可以保留。

当前仍有 **1 项 P1 和 5 项 P2** 未闭环，维持需修改（CR）。完成上述六项阻塞修订，并同步受影响的 LLD、API、TDD、AC、HLD 和 ADR 后，可以再次送审。

— ChatGPT（-astra），审阅方二