审阅结论：需修改（CR）
审阅的提交：9c09f73aa716586d1ed008047085986e5db045e0

# PR #13 第四轮独立复查报告

| 项目 | 内容 |
| --- | --- |
| 仓库 | `kurin0u0/Large-Lunch-Model` |
| 需求 | Issue #11「用 GitHub 自带的看板、原生 Review 和规则集落地协作流程」 |
| PR | #13，契约单 |
| 分支 | `docs/github-native-workflow-opus` |
| 本轮 HEAD | `9c09f73aa716586d1ed008047085986e5db045e0` |
| 上轮 HEAD | `33c774c5c6f071e81e485834bf38399a73356540` |
| 基线 | `origin/main`，`c72450be0b9b67fbfc0ef5c8c81395285f41df61` |
| 风险等级 | 高风险，权限 / 密钥 |
| 作者 | Claude（-opus） |
| 审阅身份 | ChatGPT（-astra），审阅方二 |
| 复查日期 | 2026-12-28 |

## 一、总体判断

本轮修改解决了第三轮提出的多项关键问题。角色 App 和 Owner 的身份核对已经引入稳定编号，方案原稿例外增加了路径、blob SHA 和人工确认，探针重新建立了基线，文档检查脚本也正确收窄了审阅存档的链接 fallback。

`review-gate` 的设计比上一轮完整。LLD 7.2–7.7 已经区分判定输入、写前复核、结果归属、机器保证和人工核对，明确承认 GitHub Checks API 的 SHA 级结果、非事务性读取和异步更新限制。这些修改可以保留。

仍有以下问题阻塞批准。

1. **合并前核对没有覆盖全部可能使旧结果失效的变化。** 同 SHA 的其他 PR、当前 `main` 上的角色表和检查程序版本发生变化时，原 PR 的时间线可能没有变化。旧的成功结果仍可能满足现有自查条件。
2. **部分失败处理和恢复路径没有闭合。** 手工关联无法从时间线确认时，7.7 可能形成重复手动运行的循环。文件列表读取不完整、gate App 自身额度耗尽、作废操作失败等情况，在 LLD、AC、TDD 和 ADR 中仍有不同的处理口径。
3. **部分 GitHub 探针不能独立证明预期结论。** 尤其是同名检查所在的实际 SHA、真实 PR 上的作者自审测试，以及跨 workflow 并发测试的前置状态。

第三轮 9 条意见的复查结果为 **5 条已解决、4 条部分解决、0 条未解决**。

本轮将剩余问题和新发现的问题统一编号，共 **0 项 P0、1 项 P1、6 项 P2、2 项 P3**。第三轮遗留问题通过对应的 R4 编号继续跟踪，不重复计数。

本次按契约单审阅。实现脚本、workflow、App、Environment、Project 和规则集尚未落地，本身不构成 CR。要求本 PR 修正的是契约、验收条件和测试设计，GitHub 实测仍由后续实现单完成。

## 二、R3-01 到 R3-09 逐条复查

已先阅读自己的第三轮复查报告 `docs/04-reviews/github-native-workflow-rereview2-astra.md:57-409`，再阅读作者处理记录 `docs/github-native-workflow/review-resolution-opus.md:124-180`，随后对照本轮 HEAD 的实际文件逐条检查。

下文中的 `spec-opus.md`、`ac-opus.md`、`tdd-opus.md`、`hld-opus.md`、`lld-opus.md`、`api-opus.md` 均位于 `docs/github-native-workflow/`。除明确标注历史提交的内容外，文件行号均对应 `9c09f73`。

| 编号 | 原级别 | 复查结果 | 实际修改与依据 |
| --- | --- | --- | --- |
| R3-01 | P1 | 部分解决 | `lld-opus.md:277-288,323-330,345,355` 已增加关闭 PR 的作废处理、fork 旧结果处理、不同 PR 的结果优先重算、写前重新分组及 `external_id`。`api-opus.md:29-40`、`tdd-opus.md:78-86,206` 补齐相应接口和测试。但合并前未核对当前 SHA 是否仍由唯一打开的 PR 使用，旧结果作废也没有覆盖所有无法更新的情况。见 R4-01、R4-03。 |
| R3-02 | P1 | 部分解决 | `lld-opus.md:258-270,283-291,321-361` 增加完整输入表、写前复核、读取区间和合并前核对。`tdd-opus.md:76,85-89,209` 增加标题、关联单、原稿登记和手工关联变化的测试。仍缺少合并前对其他 PR、当前程序和角色表版本的核对，手动运行成功后的退出条件也不完整。见 R4-01、R4-02。 |
| R3-03 | P2 | 已解决 | `lld-opus.md:146-147,296-297,342-344,357-359` 已明确跨 workflow 的 concurrency group 冲突、取消、定时任务延迟或丢弃，以及使用当前 `main` 新建运行的恢复方式。`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:36-39` 和 `tdd-opus.md:207-208` 已同步主要限制。E-16、E-17 的具体探针步骤仍需完善，另见 R4-06。 |
| R3-04 | P2 | 部分解决 | `lld-opus.md:170-171,277-291` 将 REST、GraphQL 和 gate App 额度分开，区分候选枚举与 PR 细算，增加分批、排序、读取不完整和分页处理。`api-opus.md:28-40,81-166`、`tdd-opus.md:71-89,164-169` 补充测试。gate App 自身额度不足时的恢复、分批前置读取成本和看板跨运行续算仍未闭合。见 R4-04、R4-09。 |
| R3-05 | P2 | 已解决 | `lld-opus.md:377-385,398-405,412-417` 明确 P2 从已包含审阅位检查实现的 `main` 重新建立 base 和 head，独立增加占位提交，P3 使用新 head，P4、P5 分开测试。旧基线导致 P2 混入实现单和错误排除审阅者的问题已解决。 |
| R3-06 | P2 | 部分解决 | `lld-opus.md:239-243,400-410` 将来源测试的批准数设为 0，移除无关规则，增加三组对照。`tdd-opus.md:194,203-204` 补齐 E-3 回退和 E-13 初始条件。但 E-12 直接假定 `pull_request` 生成的同名检查和 gate App 的检查位于相同 head SHA，尚未建立该前提。E-3 还有真实 PR 自审冲突。见 R4-05、R4-06。 |
| R3-07 | P2 | 已解决 | `lld-opus.md:303-308,328,355` 明确唯一契约单、登记的角色、路径、blob SHA、仅新增文件、非 merge commit、3,000 文件边界和人工核对。`docs/00-workflow/collaboration-process-opus.md:70,82,137`、`.github/pull_request_template.md:45`、`ac-opus.md:14`、`tdd-opus.md:18-21,28,51-56,89` 已同步。接受以 blob SHA 保留 rebase 后内容身份、由审阅方核对 Owner 拍板记录的方案。登记数量和重复项可进一步收紧，见 R4-08。 |
| R3-08 | P2 | 已解决 | `lld-opus.md:89-118,369,387` 已区分 `app_id`、`bot_id`、安装编号和 `owner.id`。`api-opus.md:35,96,132,165,176` 同时读取账号类型和稳定编号。`tdd-opus.md:57-60,112,129,166-168,192` 覆盖同名普通账号、不同 Bot、空身份、改名和真实回应核对。GraphQL login 的实际格式保留为 E-1 实测项，合理。 |
| R3-09 | P3 | 已解决 | `tools/docs/check_workflow_docs.py:259-320` 已限制 fallback 的目录、路径形式和首段，支持 `/` 开头的仓库根目录链接，并拒绝解析到仓库外的路径。`tdd-opus.md:179-184` 补齐 D-5 到 D-10。本轮独立内存回归符合预期，默认检查也按设计输出非阻塞 warning。 |

## 三、本轮新发现的问题

### R4-01 [P1] 合并前仍可能采用已经失效的成功结果

**位置**

- `lld-opus.md:264-270,277-288,295,326-330,336-349,353-359`
- `api-opus.md:29-31,39-40`
- `ac-opus.md:14-15,21`
- `tdd-opus.md:66-71,76-89,206`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:25-28,36-38`
- `docs/00-workflow/collaboration-process-opus.md:143`
- `CONTRIBUTING.md:83`
- `.github/pull_request_template.md:58`

**问题**

7.7 的人工核对已经覆盖当前 PR 的身份和关联派活单的主要变化，但仍遗漏其他会改变判定的输入。

#### 场景一：另一张 PR 后来使用同一个 SHA

| 顺序 | 状态 |
| --- | --- |
| 1 | 本仓库 PR A 使用 head H，已有有效批准，`review-gate` 成功，摘要和 `external_id` 均属于 A |
| 2 | PR B 打开或更新，head 同样是 H |
| 3 | 下一次 gate 尚未运行、被取消，或者写入失败 |
| 4 | 作者按 7.7 检查 A，原成功结果仍属于 A，读取时间仍晚于 A 和关联派活单的最后一次改动 |

此时 A 的结果可能满足 7.7 的全部明文要求。

然而，按 7.3 第 3 步和 G-39、G-40 的判定，H 应当失败。

B 可以是另一个本仓库 PR，也可以是 fork PR。B 发生变化，并不要求 A 的标题、标签、Review、head 或关联单同时发生变化。

G-69 已覆盖写前复核期间的重新分组，但没有覆盖成功写入以后、作者开始合并前核对以前发生的变化。

#### 场景二：`main` 上的审阅规则已经变化

7.2 将角色表和检查程序版本列为输入，7.5 将其写进摘要，但 7.7 没有要求确认这个版本是否仍然有效。

例如，旧版角色表对应的 Review 已被计入成功结果。随后另一张 PR 合入 `main`，更新了角色 App 的账号编号或高风险路径配置。当前 PR 自身没有任何变化，按照旧规则计算的成功结果仍可能满足 7.7。

这种情况还可能发生在旧 workflow 的 Re-run 或较早排队的运行中。禁止作者主动使用 Re-run 只能减少发生机会，不能证明最后写入结果的运行采用了当前有效配置。

另外，`lld-opus.md:295` 对新 head 尚无检查的表述过于绝对。7.6 已经承认相同 SHA 上可能存在历史结果。

**要求修改**

1. 合并前增加当前 head SHA 对应的打开 PR 集合核对，包含 fork。必须能够确认当前 PR 是这个 SHA 对应的唯一合格候选。
2. 明确摘要中的检查程序和角色表版本如何与当前 `main` 上的有效版本比较。允许比较相关文件的 blob SHA 或版本标识，避免无关文档提交导致所有 PR 无条件重新审批。
3. 将 `base` 分支名称、判定时的 base SHA、当前有效配置版本和候选集合变化纳入核对规则。无法确认时必须重新运行并验证对应结果。
4. 明确旧版本的运行是否允许更新现有成功结果，以及作者如何识别和拒绝过期版本的结果。
5. 将“新 head 上没有检查”修订为有条件的表述，明确历史同 SHA 的例外。

TDD 至少增加以下场景。

| 场景 | 期望 |
| --- | --- |
| A 通过后，B 使用相同 SHA，A 自身没有变化 | A 不得继续采用旧成功结果 |
| A 通过后，fork PR 使用相同 SHA，relay 被跳过 | 合并前核对能够发现，或者明确要求重新运行 |
| A 通过后，`main` 更新角色表，使原批准不再有效 | 旧版本结果不可用于合并 |
| 较旧版本的运行在新版本生效以后写入结果 | 能够识别旧版本并拒绝采用 |
| 其他 PR 关闭、导致共享 SHA 条件解除 | 新判定确认唯一候选以后才能恢复通过 |

这里接受最后一次核对与实际合并之间仍存在时间窗口。需要修正的是作者开始核对时已经存在、按现有步骤却检查不到的状态变化。

**依据**

GitHub 的 [REST API endpoints for check runs](https://docs.github.com/en/rest/checks/runs) 将结果关联到 commit SHA，`external_id` 可以用于标识和审计。官方没有承诺按该字段对 required check 进行 PR 级隔离。[Re-running workflows and jobs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs) 明确 Re-run 使用原始事件的 `GITHUB_SHA` 和 `GITHUB_REF`。

### R4-02 [P2] 侧栏关联无法确认时，7.7 的手动重算流程可能无法结束

**位置**

- `lld-opus.md:343,351-361`
- `tdd-opus.md:188,204,209`
- `ac-opus.md:21`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:38`
- `docs/00-workflow/collaboration-process-opus.md:143`

**问题**

7.7 第 2 步要求，如果侧栏关联或解除关联不会出现在时间线上，每次都执行第 3 步。

第 3 步要求在当前 `main` 上手动运行一次，成功结束后从第 1 步再来。

如果 E-18 实测确认侧栏操作没有可靠的时间线记录，严格执行当前规则会得到以下循环。

```text
第 1 步：结果属于当前 PR
    ↓
第 2 步：侧栏关联无法从时间线确认
    ↓
第 3 步：手动运行成功
    ↓
回到第 1 步
    ↓
第 2 步：仍然无法从时间线确认
    ↓
再次手动运行
```

第 5 步规定了失败、取消、超时和结果未更新时的停止条件，但没有规定本次手动运行已经成功、当前 PR 的结果也更新以后，如何满足原先无法确认的条件。

E-18 目前只要求把第 2 步改成每次手动运行，仍未解决这一问题。

**要求修改**

- 明确区分普通时间线核对和强制手动重算两条合并前检查路径。
- 手动重算路径应记录本次运行的 run ID 或其他可核对的唯一标识，确认工作流确实从预期的 `main` 版本运行。
- 确认当前 head 上的成功结果由本次运行产生，并重新核对 PR 身份、关联单集合、当前配置和 R4-01 所列条件。
- 明确满足上述条件后允许进入合并步骤。仅当又出现相关变化或无法取得本次重算的有效结果时，才重新开始。
- 将这一完整流程加入 E-18，覆盖时间线可见和不可见两种情况。

现有 `external_id` 只保存读取时间。若保留以时间判断结果是否更新的方式，需要说明同时存在自动运行和手动运行时，如何辨认本次人工核对实际采用了哪一个结果。

### R4-03 [P2] 读取不完整、提前判失败和作废结果的契约存在冲突

**位置**

- `lld-opus.md:276-291,303-312,321-338`
- `api-opus.md:30-40`
- `ac-opus.md:14,21`
- `tdd-opus.md:28,47-50,66-83`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:25-27,36`

**问题**

当前有三处需要统一。

#### 1. PR 文件读取不完整时，是否仍允许通过

7.4 第 2 步规定，文件数量少于 `changed_files` 或超过 3,000 个时，按触及 `high_risk_paths` 处理。

G-37 和 G-52 也要求按高风险处理。

但 7.3 第 8 步规定读不全时直接判失败，7.6 和 AC-8 又承诺读不全不会写出通过。

例如，一张已经标记 `风险:高`、拥有两个有效批准的 PR，`changed_files` 为 120，实际只读到 100 个文件。按现有契约可以得到两种结果。

| 采用的规则 | 结果 |
| --- | --- |
| 7.4 第 2 步、G-52 | 按高风险处理，批准数足够时可能通过 |
| 7.3 第 8 步、7.6、AC-8 | 因文件读取不完整而失败 |

应当区分已知 API 上限下的保守判断与意外分页缺失。两者都可以采取保守处理，但必须给出唯一预期。

#### 2. G-49 要求所有结果都包含未必读取过的输入

G-49 和 7.5 要求任何结果的摘要都包含作者角色、各角色最新 Review、关联单、原稿例外、配置版本和读取区间。

共享 SHA、fork、已关闭、额度不足和 App 安装不符合要求等分支，本来就不会完整读取这些输入。部分分支甚至对应多张 PR，无法填写唯一的 `pr=<编号>`。

如果检查在读取 Review 时失败，也不存在完整的 Review 清单可以写入摘要。

#### 3. 作废旧成功结果的保证超过实际执行能力

7.3 对关闭的 PR 只回看最近七天内更新的记录。另外，列举关闭 PR 失败、写结果失败、没有可用的 Checks 写权限、运行超时等情况，都可能留下旧成功结果。

7.6 和 ADR 0026 对作废保证只突出运行被取消这一例外，AC-8、AC-15 和 HLD 的表述也比实际能力更强。

尤其是 G-45 中，安装权限不符合预期可能包含缺少 Checks 写权限的情况。这时程序无法保证所有打开的 PR 都已经被写成失败。

**要求修改**

1. 明确各种输入不完整时的优先级。建议至少让意外分页缺失直接失败。
2. 如果保留超过文件上限时按高风险继续判断的方案，明确它只替代特定路径分类判断，并同步修订 7.6、AC-8 和相关 TDD。
3. 区分完整判定结果、共享 SHA、`pending`、`void`、读取失败和运行级失败的摘要格式。未读取的字段明确标记为未读取，不能当成空集合。
4. 对无法写回失败或无法完成历史作废的情况，明确保留的旧结果不可直接作为合并依据，并给出识别运行不完整和恢复的方法。
5. 写清七天回看范围之外的旧结果如何处理，避免将有限回看解释为所有历史成功结果都已经作废。

建议增加已标记高风险且批准足够时的 G-37、G-52 变体，以及缺少 Checks 写权限、作废写入失败、关闭超过七天后复用 SHA 的测试。

### R4-04 [P2] gate App 的读取预算和跨运行恢复尚未形成闭环

**位置**

- `lld-opus.md:170-171,277-291`
- `api-opus.md:28-40,64,73-77,162-166`
- `tdd-opus.md:71-73,82-89,164-169`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:27,39`

**问题**

本轮已解决将所有打开 PR 按固定成本统一拒绝的问题，也正确分开了 `GITHUB_TOKEN` 的 REST 和 GraphQL 额度。

仍有三处不足。

**第一，gate App 在分批开始前就需要进行大量读取。**

7.3 第 3、4 步需要读取 fork、最近关闭的候选 SHA 和本仓库打开 PR 上已有的 check run，用来决定哪些需要作废以及细算顺序。

第 6 步只给出 `GITHUB_TOKEN` 的 REST 和 GraphQL 两条停止线，没有给出 gate App 的停止条件，也没有规定读取候选结果时额度耗尽的处理。

即使本仓库只有少量需要细算的 PR，每次运行仍可能在准备阶段消耗大量 gate App 请求。高频事件会重复产生这些成本。

**第二，每个 PR 的写前复核成本随打开 PR 总量增加。**

7.3 第 6 步估算普通 PR 需要约 9 次 REST，这个估算只在打开 PR 列表一页就能读完时成立。

按当前接口设计，每次细算至少需要两轮各 4 次读取，再加写前复核时重新枚举打开的 PR。

在没有文件、提交和 Review 额外分页的情况下，基础成本为：

```text
8 + ceil(打开的 PR 数量 / 100)
```

100 张打开的 PR 需要约 9 次，101 张需要约 10 次，201 张需要约 11 次。候选集合包含 fork，因此 fork 虽然不做详细判断，仍影响每个本仓库 PR 的复核成本。

原稿文件查询和多轮复核还会继续增加开销。剩余 200 次 REST 只是停止开始下一张 PR 的阈值，无法保证正在计算的 PR 可以完成。

**第三，下一次运行能否继续取得进展，仍有未定义的情况。**

G-73 覆盖了三个 PR、额度够算两个的情况。对于持续有新 PR、长期没有结果的 PR、读取已有结果时发生错误、单个 PR 多次耗尽额度的情况，当前“没有结果的永远排在最前”没有定义稳定的次级排序或恢复办法。

看板侧的 4.2 也要求额度恢复以后接着计算，但没有说明如何保留进度。后续运行如果每次从第一页开始，长期超出额度的尾部对象仍可能得不到处理。

**要求修改**

- 给 gate App 增加独立的预算和剩余额度处理，覆盖读取已有结果、作废、正常写入和必要的错误报告。
- 明确读取现有 check run 失败时如何处理，不得将接口失败当成没有历史结果。
- 将完整 PR 集合分页、文件和 Review 分页、原稿提交文件和最多三轮复核纳入成本说明。
- 给无法在一次运行内完成的对象定义明确的处理方式，例如拆单、人工恢复或可验证的分批策略。
- 规定持续出现新对象时的公平性和恢复条件。看板如果承诺跨运行续算，需要定义进度保存或等效的轮转机制。
- 补充 gate App 单独耗尽、预读取阶段耗尽、写入时耗尽、连续两次预算不足、长期存在未处理对象等测试。

**依据**

GitHub 的 [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 区分 `GITHUB_TOKEN` 和 App installation token 的额度，并规定 secondary rate limits。[GraphQL rate limits](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api) 单独计算查询成本。

### R4-05 [P2] E-12 尚未证明同名检查与 gate App 的检查位于同一个被采信的 SHA

**位置**

- `lld-opus.md:239-243,400-410`
- `tdd-opus.md:194,203`
- `ac-opus.md:13`
- `.github/workflows/ci.yml:3-8`

**问题**

本轮把同名 workflow 放进探针 base，移除了原生批准数和高风险路径变化等干扰。这解决了上一轮来源测试的主要前置状态问题。

但 9.2 第 1 步仍规定同名工作流在合到探针 base 的 PR 上运行，第 3 步直接要求确认 head 上有两个 `review-gate`。

GitHub 官方文档说明，通常的 `pull_request` workflow 使用 PR merge ref，`GITHUB_SHA` 对应 test merge commit。gate App 则明确将结果写到 PR head SHA。

仅凭两个检查的名称、workflow 成功和同一张 PR 上可见，无法证明两者实际挂在同一个 SHA，也无法证明规则集正在采信预期的 SHA。

如果实际状态如下，负向结果的原因就有歧义。

| 检查 | 实际提交 |
| --- | --- |
| gate App 的 `review-gate` | PR head H |
| GitHub Actions 的同名检查 | test merge commit M |

另外，GitHub 对同名 check 和 commit status 同时存在时还有额外的通过要求。增加同名 commit status 后出现阻塞，也需要分别记录来源限制和同名状态要求。

**要求修改**

1. 在 E-12 开始对照之前，读取并记录两个 check run 实际返回的 `head_sha`、所属 App ID、check run ID 和 conclusion，同时记录 PR 的 head SHA、test merge SHA 和合并框实际采信的提交。
2. 来源绑定测试必须先建立同 SHA 的可比较条件。可以让探针 workflow 在指定 head 分支的 `push` 事件上产生同名成功检查，并在执行前确认两个检查实际归属相同 SHA。
3. 如果平台行为导致不能建立该前提，停止本次来源验证，记录为无法判定，不能计为通过。
4. 将同名 check 的来源验证和同名 commit status 的组合验证分别记录。对于 gate App 没有结果的场景，应明确该 App 的检查不存在，并记录实际存在的其他检查和 status。
5. 9.2 的任何必要对照失败或无法判定时，都应明确不上第二步，恢复启用 `review-gate`，再执行探针清理。

E-3 现有的真实 PR 组合验证及其回退条件应保留。E-3 和 E-12 验证的是两个不同问题，不能互相替代。

**依据**

- [Events that trigger workflows — pull_request](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request) 说明 merge ref 和 `GITHUB_SHA` 的语义。
- [Troubleshooting required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks) 说明 head 与 test merge commit 的采信规则，以及同名 check 和 commit status 的要求。
- [Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) 支持指定预期 GitHub App 作为 required check 的来源。

上述文档不足以直接断定本仓库探针创建的两个 check run 最终一定挂在不同提交上。因此本项要求先验证前提，再进行对照。

### R4-06 [P2] 部分探针仍存在自审冲突或缺少独立判定条件

**位置**

- `lld-opus.md:377-387,405-431`
- `tdd-opus.md:188,194-209`
- `docs/00-workflow/collaboration-process-opus.md:137-143`
- `CONTRIBUTING.md:83`
- `ac-opus.md:13,15,19`

**问题**

四次探针的总体顺序已经合理，但以下用例还需要补齐。

#### E-3 在真实 PR 上要求作者角色批准自己的改动

`tdd-opus.md:194` 要求第二步生效后的第一张真实 PR 先只有作者角色批准，再补够批准。

这一操作直接违反流程 6.3 第 4 步的“不审自己写过代码的 PR”。即使 gate 能够识别并排除作者的批准，也会留下真实的自审 Review 记录。

情况 A 下，这条 Review 是否意外满足原生批准数，还会给首次真实 PR 的验收增加无关变量。

建议把作者批准的负向验证保留在 G-2 和独立探针分支上。真实 PR 从没有有效批准或高风险缺少第二个批准开始即可，同时保留六个 CI 和 gate 共存的验证。

#### E-9 只检查合并被挡住，不能充分证明使用了 `main` 上的程序

P4 修改 `review_gate.py`，属于高风险路径。当前没有明确固定 P4 的风险标签、Review 状态以及要观察的 gate 自身结果。

一张风险标签错误、没有有效批准、原生批准数不足或存在未解决对话的 PR，即使错误地运行了 PR 里的程序，也可能因为其他规则不能合并。

E-9 应直接检查 gate App 返回的 conclusion、失败原因、程序版本及实际读取的 head。合并框只能作为附加观察。

#### E-16、E-17 的并发实验缺少稳定的前置状态

9.4 第 3 步中，P8 的探针 workflow 占用并发组，同时手动触发多个 gate 运行。P8 自身的 PR 事件又可能通过 relay 触发额外运行。

第 4 步在 P8 增加同名 relay workflow，但没有明确将上一项的 `cancel-in-progress: true` 恢复到什么状态，也没有规定如何排除正常 relay 和定时任务对 pending 运行的影响。

若不记录实际执行顺序，仅观察某个运行被取消，难以区分 pending 替换、运行中取消、正常 relay 触发及被 `if` 跳过的运行产生的影响。

#### E-18 缺少与 E-13 一致的初始状态

E-18 要求关联一张高风险派活单后 gate 失败，解除关联后恢复。

如果选中的真实 PR 已经是高风险且有两个有效批准，增加高风险派活单不一定改变结论。E-13 已明确限定普通风险和一个有效批准，E-18 应复用相同条件或提供等效的独立基线。

**要求修改**

| 用例 | 需要补齐的条件 |
| --- | --- |
| E-3 | 移除真实 PR 的作者自审步骤，保留正常审批补齐前后的对照 |
| E-9 | 固定风险、提交角色和 Review 初始状态，直接检查 gate App 的失败原因及程序版本 |
| E-16 | 分开验证 pending 替换与运行中取消，记录每个 run ID、触发来源、开始及结束时间和被取消状态 |
| E-17 | 重置 P8 的并发配置，确保只有预期探针事件进入实验，明确正常 relay 和定时运行的排除方式 |
| E-18 | 固定普通风险、一个有效批准、无高风险路径和初始 gate 成功的条件 |
| 9.5 | 写清正常完成、提前停止和探针异常中断时的清理顺序，特别是重新启用 gate、结束占组运行和删除临时规则集 |

探针尚未执行属于预期状态。这里需要在契约阶段解决的是可判定性和操作顺序。

### R4-07 [P2] commit message 中的关闭关键字没有纳入关联单契约

**位置**

- `lld-opus.md:164,266-269,303,309-313`
- `api-opus.md:33,42-64,89-99,162-165`
- `tdd-opus.md:30-35,43-46,138-142,158-159`
- `docs/00-workflow/collaboration-process-opus.md:136`
- `.github/pull_request_template.md:5`

**问题**

当前 gate 和看板依靠 `closingIssuesReferences`、`closedByPullRequestsReferences` 识别单据关系，明确覆盖 PR 正文中的关闭关键字和侧栏手工关联。

GitHub 官方文档另外支持在 commit message 中使用关闭关键字。包含该提交的 PR 不会因此被列为关联 PR，但提交进入默认分支时对应 Issue 可以被自动关闭。

这会产生一个与当前设计相关的边界。

1. 某张高风险派活单没有通过 PR 正文或侧栏关联。
2. PR 的某条 commit message 带有关闭这张单的关键字。
3. PR 没有命中自动高风险路径，按自身普通风险标签只获得一个批准。
4. 合并以后派活单可能自动关闭，看板直接进入已完成。

当前 7.4 只读取提交标题来识别角色。关闭关键字也可能出现在 commit message 正文中。仅凭 PR 的关联查询不能证明所有将在合并时关闭的 Issue 都已经接受风险核对。

现有 PR 模板要求作者填写 `Closes #<派活单号>`，但没有明确禁止通过提交信息另外关闭未登记的单。

**要求修改**

建议选择一种明确的契约。

- 限定自动关闭派活单的方式，只允许 PR 正文或侧栏关联。提交信息中不得额外关闭未关联的派活单，检查读取完整 commit message，发现此类指令时要求作者改正。
- 或者将提交信息导致的额外关闭关系纳入风险核对，并明确跨仓库引用、多个关键字及无法准确识别时的处理。

至少增加以下测试。

| 场景 | 期望 |
| --- | --- |
| PR 正文未关联，某条提交正文关闭高风险派活单 | 不能按无派活单的普通 PR 直接通过 |
| PR 正文关联普通派活单，提交另外关闭高风险派活单 | 不能遗漏额外的高风险单 |
| PR 正文和提交信息均引用同一张派活单 | 保持一致，不重复计数 |
| 普通引用 Issue 编号，没有关闭语义 | 不产生额外的关闭关系 |

如果选择仅由流程约束提交信息，也应在 AC 和 ADR 中明确 gate 对该类关闭关系的能力边界，避免将当前查询描述为覆盖所有合并时会关闭的单据。

**依据**

GitHub 的 [Linking a pull request to an issue](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue) 明确区分 PR 描述中的关闭关键字和 commit message 中的关闭关键字。后者能够关闭 Issue，但相关 PR 不会因此显示为 linked pull request。

### R4-08 [P3] 建议明确原稿登记的数量、唯一性和变更后的重新确认

**位置**

- `lld-opus.md:304-308,328,355`
- `tdd-opus.md:51-56,89`
- `docs/adr/0025-rulesets-board-and-milestones-opus.md:20,30`
- `docs/00-workflow/collaboration-process-opus.md:70,82,137`
- `.github/pull_request_template.md:45`

**问题**

新增的原稿例外已经满足上一轮允许采用人工确认的要求。

但 7.4 对登记列表的结构仍然比较宽松。当前规定每行格式必须有效，没有明确限定以下情况。

- 登记了第四份原稿，而且其路径、角色和 blob SHA 都有效。
- 同一路径重复登记，存在不同 blob SHA。
- 相同的文件被登记给多个角色。
- 已经取得批准后，派活单正文更新了原稿登记，新增例外仍沿用此前未明确确认该例外的 Review。

G-54 覆盖了未登记的第四份原稿，G-74 覆盖了修改登记触发重算。两者还没有覆盖登记内容本身发生扩张时，人工确认如何重新建立。

当前已有批准前和合并前两次人工核对，因此本项不阻塞批准。

**建议**

- 按流程明确三份原稿的登记上限、路径唯一性和重复记录的处理。DeepSeek 顶班时允许替换实际角色。
- 在摘要中列出适用例外的提交 SHA、实际角色、路径和 blob SHA。
- 登记发生变化后，如果适用例外集合有变化，要求重新确认新增或变更的部分。
- 增加登记第四份原稿、重复路径和冲突 blob SHA 的测试。

### R4-09 [P3] 看板 GraphQL 分页示例可进一步补齐

**位置**

- `api-opus.md:81-138,162-166`
- `lld-opus.md:164-171`
- `tdd-opus.md:164-169`

**问题**

第一个 GraphQL 查询读取 Issue 标签时只请求 `pageInfo { hasNextPage }`。后文要求超过 50 个标签时使用 `labels(first: 100, after:)` 继续读取，但示例没有返回标签连接的 `endCursor`。

实现可以重新从第一页读取标签，仍能完成判断。若按现有示例直接续页，则缺少起始 cursor。

另外，第二个查询返回后续关联 PR 的编号和 head 等字段，没有同时返回 Review。第三个查询可以通过空 cursor 获取这些 PR 的第一页 Review，但当前说明只强调继续读取已有 Review 的上一页。

这些问题可以在实现时直接补齐，不阻塞批准。

**建议**

1. 标签的 `pageInfo` 同时读取 `hasNextPage` 和 `endCursor`。
2. 明确第二个查询新增的每张 PR 都要从空 cursor 开始读取 Review，随后按 `hasPreviousPage` 和 `startCursor` 继续。
3. B-30 增加第 21 张关联 PR 才出现有效 `CHANGES_REQUESTED` 的 fixture。
4. 增加关键类型或风险标签出现在第 51 个标签以后的 fixture。

**依据**

GitHub 的 [Using pagination in the GraphQL API](https://docs.github.com/en/graphql/guides/using-pagination-in-the-graphql-api) 说明了 `endCursor`、`startCursor` 和前后翻页参数的对应关系。

## 四、实际执行的检查

### 4.1 Git 范围及工作区核对

工作目录为 `<review-root>`。

执行了以下只读检查，并分组检查本轮增量及整个 PR 的正文 diff。审阅存档目录从正文 diff 和差异格式检查中排除，自己的第三轮报告单独读取。

```sh
git rev-parse HEAD origin/main
git merge-base origin/main HEAD
git --no-optional-locks status --short --branch
git log --format='%h %s' origin/main..HEAD

git diff --name-status 33c774c..db44880
git diff --stat db44880..9c09f73

git diff --name-only 33c774c5c6f071e81e485834bf38399a73356540..9c09f73aa716586d1ed008047085986e5db045e0
git diff --name-status c72450be0b9b67fbfc0ef5c8c81395285f41df61...9c09f73aa716586d1ed008047085986e5db045e0

git diff --numstat 33c774c5c6f071e81e485834bf38399a73356540..9c09f73aa716586d1ed008047085986e5db045e0 -- . ':(exclude)docs/04-reviews/**'
git diff --numstat c72450be0b9b67fbfc0ef5c8c81395285f41df61...9c09f73aa716586d1ed008047085986e5db045e0 -- . ':(exclude)docs/04-reviews/**'

git diff --check 33c774c5c6f071e81e485834bf38399a73356540..9c09f73aa716586d1ed008047085986e5db045e0 -- . ':(exclude)docs/04-reviews/**'
git diff --check c72450be0b9b67fbfc0ef5c8c81395285f41df61...9c09f73aa716586d1ed008047085986e5db045e0 -- . ':(exclude)docs/04-reviews/**'
```

| 检查 | 结果 |
| --- | --- |
| HEAD | `9c09f73aa716586d1ed008047085986e5db045e0`，与指定值一致 |
| `origin/main` | `c72450be0b9b67fbfc0ef5c8c81395285f41df61`，与指定值一致 |
| merge base | 与指定基线一致 |
| 本轮增量 | 2 个提交，19 个文件，包含两份第三轮审阅存档 |
| `33c774c..db44880` | 文件清单为两份审阅存档和 `docs/README.md` |
| `db44880..9c09f73` | 16 个文件，新增 432 行，删除 159 行 |
| 本轮排除审阅存档后的增量 | 17 个文件，新增 433 行，删除 160 行 |
| 整个 PR | 6 个提交，27 个文件，包含六份审阅存档 |
| 整个 PR 排除审阅存档后 | 21 个文件，新增 1,409 行，删除 36 行 |
| 两次 `git diff --check` | 均通过，没有报告差异格式问题 |
| 工作区 | 检查前后均为 `## HEAD (no branch)`，没有文件变更 |

包含全部审阅存档的整个 PR 行数采用送审说明中的 `+3453/−36`。为遵守独立审阅要求，没有展开另一位审阅方的存档正文重新统计。

提交历史如下。

```text
9c09f73 docs: tie gate results to their PR and add a merge-time check-opus
db44880 docs: store the round-three reviews of PR 13-opus
33c774c docs: recompute the review gate from live state on every run-opus
b8f0d14 docs: store the round-two reviews of PR 13-opus
8747d52 docs: address both PR 13 reviews and keep credentials on main-opus
2dc253d docs: carry the workflow on GitHub issues, reviews and rulesets-opus
```

六条 commit subject 都符合 `-opus` 后缀规则。

另外，通过进程内解析 `git diff -U0`，逐行核对两个范围内非审阅存档文件的新增内容与当前工作区文件一致。报告所引用的文件行号均通过 `grep -n` 或 `sed -n` 核对。

Git 启动时出现只读沙箱导致的系统缓存创建警告。相关 Git 命令正常返回，未影响 SHA、差异和工作区核对。

### 4.2 指定文档检查

工作目录为 `<review-root>`。

执行命令：

```sh
python3 -B tools/docs/check_workflow_docs.py
```

退出码为 `0`。

完整输出如下，包含原始 warning。

```text
links: ok
  warning: found only from the repository root, broken on GitHub: docs/04-reviews/github-native-workflow-rereview-neon.md -> docs/adr/0026-credentials-only-in-reviewed-main-opus.md
flow chart in prose: ok
flow chart in diagrams: ok
retired rules: ok
templates: ok
chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 121
```

**文档检查通过，包含 1 条非阻塞 warning。**

该 warning 符合本轮新增的存档链接规则。脚本在文件所在目录没有找到目标，随后通过允许的仓库根目录 fallback 找到目标，并明确提示 GitHub 页面上的原始链接可能无法正常使用。

此处仅记录指定命令的自动检查输出，没有打开对应审阅存档的正文。

### 4.3 Python 内存回归

使用 `python3 -B -c`，通过 `runpy.run_path` 加载文档检查脚本，在进程内临时替换 `Path.read_text` 提供合成 Markdown 内容。没有创建测试文件，没有修改仓库文件。

进程退出码为 `0`。

| 检查 | 实际结果 |
| --- | --- |
| LLD 第 6 节规则集 JSON | `json.loads` 解析成功 |
| 合并方式 | `allowed_merge_methods` 为 `["merge"]` |
| 六个 CI contexts | 与 `.github/workflows/ci.yml` 的实际 job name 完全一致，顺序一致 |
| D-2，规则文档重新出现旧说法 | 正确报出 `retired rule still in CONTRIBUTING.md` |
| D-3，PR 模板重新出现旧说法 | 正确报出 `retired rule still in .github/pull_request_template.md` |
| D-5，审阅存档使用 `docs/` 开头的有效仓库根目录路径 | 通过并输出 warning |
| D-6，审阅存档使用 `./CONTRIBUTING.md` | `missing file` |
| D-6，审阅存档使用 `../CONTRIBUTING.md` | `missing file` |
| D-6，审阅存档使用不带目录前缀的 `CONTRIBUTING.md` | `missing file` |
| D-6，使用实际存在的 `../README.md` | 通过，无 warning |
| D-7，使用 `/docs/github-native-workflow/spec-opus.md` | 通过，无 warning |
| D-8，使用 `/../x` | `outside repository` |
| D-8，使用 `../../../../x` | `outside repository` |
| D-8，使用 `/%2e%2e/x` | `outside repository` |
| D-8，首段是 `docs`、后续路径逃出仓库 | `outside repository` |
| D-9，普通节点文档使用仅能通过仓库根目录 fallback 找到的路径 | `missing file` |
| D-10，fallback 找到文件，但锚点不存在 | `missing anchor` |
| D-10，`/README.md` 指向不存在的锚点 | `missing anchor` |

CI contexts 的实际核对结果如下。

```text
['repo-hygiene', 'enrichment-unit-tests', 'mysql-migrations', 'ai-service', 'business-api-verify', 'web']
```

`tools/docs/check_workflow_docs.py:259-320` 在本轮要求的路径、fallback、warning 和锚点边界上符合预期。

### 4.4 契约静态核对及预算推演

另外使用 `python3 -B -c` 在内存中提取 API 文档中的 GraphQL 查询，并按 LLD 7.3 的请求计数规则进行预算推演。

进程退出码为 `0`。

| 核对项 | 结果 |
| --- | --- |
| Issue 标签第一页 | 查询包含 `hasNextPage`，未包含 `endCursor` |
| 后续关联 PR 查询 | 包含 PR 编号、草稿状态、head、来源仓库，没有内嵌 Review |
| 独立 Review 查询 | `$cursor` 可为空，可以用于首次读取后续 PR 的 Review |
| 100 张打开 PR | 每次写前复核重新读取 1 页 PR 列表 |
| 101 张打开 PR | 每次写前复核重新读取 2 页 PR 列表 |
| 201 张打开 PR | 每次写前复核重新读取 3 页 PR 列表 |

在初始 REST 额度为 1,000、先读取全部打开 PR 和一页关闭 PR、剩余不足 200 时不开始下一张 PR、没有额外分页和第三轮复核的假设下，推演结果如下。

| 打开的 PR 数量 | 重读 PR 列表页数 | 本轮可开始并完成细算的 PR 数量 | 剩余 REST 额度 |
| --- | --- | --- | --- |
| 100 | 1 | 89 | 197 |
| 101 | 2 | 80 | 197 |
| 201 | 3 | 73 | 193 |

这是对文档规则的静态推演，不代表真实 GitHub 请求结果。计算没有包含 gate App 自身的预读取和写入额度，也没有模拟 secondary rate limits。

### 4.5 未执行的操作

- 未修改、新增或删除任何仓库文件。
- 未切换提交，未执行 commit、stash、reset、clean 或 push。
- 未使用任何凭据，未登录 GitHub。
- 未调用 GitHub 仓库 API，未提交 Review、评论或修改 PR。
- 未创建或修改 App、Environment、PAT、Project、规则集和探针分支。
- 未运行需要真实授权的 workflow。
- 未打开另一位审阅方的任何报告正文。
- 所有 Python 命令均使用 `-B`。

GitHub 平台行为的外部核对仅使用 `docs.github.com` 的公开官方文档。

## 五、GitHub 可行性核对

| 核对项 | 本轮判断 | 官方依据或后续验证条件 |
| --- | --- | --- |
| Check run 的 SHA 归属和 `external_id` | 接口支持，不能据此推导 PR 级隔离 | [REST API endpoints for check runs](https://docs.github.com/en/rest/checks/runs) |
| 按 App ID 和检查名称读取 check run | 支持 | [List check runs for a Git reference](https://docs.github.com/en/rest/checks/runs#list-check-runs-for-a-git-reference) 支持 `app_id`、`check_name` 和分页 |
| 更新已有 check run | 接口支持 | [Update a check run](https://docs.github.com/en/rest/checks/runs#update-a-check-run) 支持更新 conclusion、`external_id` 和 output，实际规则集重新采信行为由探针确认 |
| gate App 作为指定检查来源 | 配置方向正确 | [Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) 明确 `statuses:write`、近期 check run 和已有 required check 等条件 |
| 同名检查和 commit status | 需要分别验证 | [Troubleshooting required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks) 明确同名 check 和 status 同时存在时的要求 |
| `pull_request` 的实际 SHA | E-12 需补前置核对 | [Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request) 说明工作流通常采用 PR merge ref |
| 原生 stale approval | 有条件成立 | [Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) 说明可审阅 diff 变化时的失效语义。每次 head 变化都要求重新批准仍由 gate 核对 |
| App 的批准是否满足原生批准数 | 必须实测 | 保留 LLD 9.1 的 Contents 只读起步及 A/B 决策表 |
| 情况 B 的 conversation resolution | 必须实测 | 已有要求不生效时不上第二步的方案 |
| 同 SHA 先后用于不同 PR 的实际采信 | 必须实测 | 保留 E-15，同时补充 R4-01 的成功写入后候选集合变化 |
| App Bot 和 Owner 身份 | GraphQL 字段支持 | [GraphQL GitHub Apps — Bot](https://docs.github.com/en/graphql/reference/apps#bot)、[GraphQL Users](https://docs.github.com/en/graphql/reference/users) 均提供身份字段，实际 login 格式由 E-1 确认 |
| 手工关联 Issue | 查询方向正确 | [GraphQL Pull requests](https://docs.github.com/en/graphql/reference/pulls) 和 [GraphQL Issues](https://docs.github.com/en/graphql/reference/issues) 的 `excludeUserLinked` 默认值为 `false` |
| 手工关联及解除关联的时间线和事件 | 必须实测 | 公开文档不足以确认本节点所需的时间线可观测性，保留 E-18，并修改手动核对的退出条件 |
| 提交信息中的关闭关键字 | 当前契约遗漏 | [Linking a pull request to an issue](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue) 明确其与 PR 关联的不同语义 |
| 单个 commit 文件上限 | 本轮处理正确 | [Get a commit](https://docs.github.com/en/rest/commits/commits#get-a-commit) 最多返回 3,000 个文件，达到上限时不授予原稿例外是合理的保守处理 |
| PR 提交数量上限 | 本轮处理正确 | [List commits on a pull request](https://docs.github.com/en/rest/pulls/pulls#list-commits-on-a-pull-request) 最多返回 250 条 |
| REST、GraphQL 和 App installation 额度 | 分开计算正确，恢复契约仍需完善 | [REST rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)、[GraphQL rate limits](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api) |
| 跨 workflow 并发组 | 风险识别正确 | [Control workflow concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency) 说明组名大小写和 pending 运行行为 |
| 定时任务保证每 30 分钟恢复 | 不成立，本轮已修订 | [Events that trigger workflows — schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) 说明延迟和丢弃风险 |
| Re-run 自动采用最新 `main` | 不成立，本轮已修订 | [Re-running workflows and jobs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs) |
| 当前选用的 REST API 版本 | 仍在支持期 | [GitHub REST API versions](https://docs.github.com/en/rest/about-the-rest-api/api-versions) 列出 `2022-11-28` 的支持截止日期为 2028-03-10 |
| Markdown 相对路径 | 本轮处理正确 | [Basic writing and formatting syntax — Relative links](https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax#relative-links) 明确 `/`、`./`、`../` 的解析语义 |

### 合并前的关闭条件

| 编号 | 级别 | 需要完成的契约修订 |
| --- | --- | --- |
| R4-01 | P1 | 合并前核对当前 SHA 的候选 PR 集合、有效配置版本及过期运行结果 |
| R4-02 | P2 | 明确强制手动重算成功后的结果归属、退出和重新核对条件 |
| R4-03 | P2 | 统一读取不完整、提前失败、摘要字段及无法作废旧结果的处理 |
| R4-04 | P2 | 补齐 gate App 预算、候选结果预读取、分批公平性和跨运行恢复 |
| R4-05 | P2 | 来源绑定探针先确认检查的实际 SHA 和规则集采信对象，补齐无法判定时的处理 |
| R4-06 | P2 | 移除真实 PR 自审测试，补齐 E-9、E-16、E-17、E-18 的独立判定和异常清理条件 |
| R4-07 | P2 | 明确 commit message 关闭 Issue 的允许范围、风险核对及能力边界 |
| R4-08 | P3 | 建议收紧原稿登记数量、重复项和变更后的确认，不阻塞批准 |
| R4-09 | P3 | 建议补齐看板 GraphQL 分页示例和边界 fixture，不阻塞批准 |

本轮文档检查通过。角色身份、原稿登记、审阅存档链接和探针分支基线的主要修改均可保留。

当前仍有 P1、P2 契约问题未闭环，维持需修改（CR）。完成上述七项阻塞修订，并同步受影响的 Spec、AC、TDD、HLD、LLD、API、ADR 和合并前检查说明后，可以再次送审。后续实现单继续按高风险双审阅流程完成 GitHub 实测，并将真实结果补入 TDD 和 AC。

— ChatGPT（-astra），审阅方二