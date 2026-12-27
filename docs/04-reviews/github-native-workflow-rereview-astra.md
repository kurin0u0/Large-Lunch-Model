审阅结论：需修改（CR）
审阅的提交：8747d5262f76e7e433c9d5573cbd1b0827a84646

# PR #13 第二轮独立复查报告

| 项目 | 内容 |
| --- | --- |
| 仓库 | `kurin0u0/Large-Lunch-Model` |
| 需求 | #11「用 GitHub 自带的看板、原生 Review 和规则集落地协作流程」 |
| PR | #13，契约单 |
| 分支 | `docs/github-native-workflow-opus` |
| 本轮 HEAD | `8747d5262f76e7e433c9d5573cbd1b0827a84646` |
| 上轮 HEAD | `2dc253d81f4c4fb3c49608b56984564246021a7c` |
| 基线 | `origin/main`，`c72450be0b9b67fbfc0ef5c8c81395285f41df61` |
| 风险等级 | 高风险，权限 / 密钥 |
| 作者 | Claude（-opus） |
| 审阅身份 | ChatGPT（-astra），审阅方二 |
| 复查日期 | 2026-12-25 |

## 一、总体判断

本轮修改解决了第一轮提出的多项关键问题。凭据迁入受限 Environment、审阅程序和角色表改读 `main`、Review 绑定审阅时的 SHA、规则集第二步改为编辑现有配置，这些修改都值得保留。

仍需修改的主要原因有三项。

1. **`review-gate` 的可信计算与触发机制尚未闭合。** PR 仍能改变 relay 的触发条件，关联派活单的风险变化也不会触发 gate 重算。同一个 SHA 上已有的成功结果可能继续有效。
2. **gate App 的权限与 GitHub 官方公布的 required check 来源条件不一致。** 目前不能保证按 LLD 创建的 App 能在规则集里成为指定来源。
3. **部分验收条件无法按现有步骤验证。** 包括情况 B 的零批准探针、App 实际安装范围、同一 head 上并发运行的结果有效性。

第一轮 15 条意见中，**6 条已解决、9 条部分解决、0 条完全未处理**。本轮把剩余问题和新增问题合并编号，共 **0 项 P0、3 项 P1、7 项 P2、2 项 P3**。

本次按契约单审阅。实现脚本、workflow、App 和规则集尚未落地，本身不构成 CR。阻塞项要求修订契约，明确实现和验收依据，无须在本 PR 提前完成所有实现单。

---

## 二、第一轮 15 条意见逐项复查

已对照第一轮报告 `docs/04-reviews/github-native-workflow-review-astra.md` 和处理记录 `docs/github-native-workflow/review-resolution-opus.md`，逐项检查本轮实际文件。

以下表格及后文中，`spec-opus.md`、`ac-opus.md`、`tdd-opus.md`、`hld-opus.md`、`lld-opus.md`、`api-opus.md` 均位于 `docs/github-native-workflow/`。所有行号均对应 `8747d52`。

| 原编号 | 原级别 | 复查结果 | 实际修改与依据 |
| --- | --- | --- | --- |
| astra-1 | P1 | 已解决 | `lld-opus.md:71-82,129-143` 明确使用只允许 `main` 的 Environment，禁止 repository secret，不读取 PR 代码及 relay 产物，读取仓库数据使用只读 `GITHUB_TOKEN`。`hld-opus.md:40-43` 保留轮换及吊销要求。`tdd-opus.md:85,99,123` 覆盖 fork、读写分离和非 `main` 的 Environment 验证。建议继续扩充负向测试，见 R2-12。 |
| astra-2 | P1 | 部分解决 | `lld-opus.md:233-240` 和 `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:20-23` 已将 gate 程序、角色表和报告身份移出 PR 的控制范围。但 relay 仍由 PR 自己的 workflow 定义触发，已有成功结果的失效机制不完整，见 R2-01、R2-02。 |
| astra-3 | P1 | 部分解决 | `spec-opus.md:13`、`lld-opus.md:246`、`.github/pull_request_template.md:16,54`、`docs/00-workflow/collaboration-process-opus.md:80,136` 已统一风险标签规则。`tdd-opus.md:27-32` 增加正反例。但派活单单独升级风险不会触发 gate，GraphQL 也可能读不全，见 R2-01、R2-04。 |
| astra-4 | P1 | 已解决 | `lld-opus.md:166,175-176`、`api-opus.md:16-17` 明确必填 `--expected-head`，提交前比对，`commit_id` 固定使用审阅时的 SHA。`tdd-opus.md:49-51` 覆盖启动前及提交前的更新。`docs/adr/0024-role-github-apps-and-native-review-opus.md:17,29` 明确代提交要求。 |
| astra-5 | P2 | 部分解决 | `lld-opus.md:238-241`、`api-opus.md:32-33` 已改为专用 App 在 head 上维护单个 check run，`tdd-opus.md:120-126` 增加顺序及并发探针。但同一 SHA 的跨 PR 结果、同一 head 的状态变化和归因仍有缺口，见 R2-03、R2-05、R2-08。 |
| astra-6 | P2 | 部分解决 | `ac-opus.md:11-13`、`lld-opus.md:223-225,286-295` 和 `spec-opus.md:44` 已将 A/B 两种结果写入验收和过渡期条件。第二次探针仍沿用第一次要求一个批准的临时规则集，无法按步骤验证情况 B，见 R2-08。 |
| astra-7 | P2 | 已解决 | `lld-opus.md:12,222-228,295-296`、`hld-opus.md:15,58`、`CONTRIBUTING.md:114-118` 统一为首次导入、第二步编辑同一个规则集，明确普通回退和紧急停用的区别。指定 gate App 来源的前置条件另见 R2-02。 |
| astra-8 | P2 | 已解决 | `lld-opus.md:261-266`、`api-opus.md:51-54` 明确 normalization、排序、额外规则类型、缺失 `bypass_actors` 和退出码。`tdd-opus.md:63-72` 增加真实回应形状、权限不足及非空绕过名单的测试。 |
| astra-9 | P2 | 部分解决 | `lld-opus.md:115-119,139-143` 已关闭正式同步阶段的宽泛 Auto-add，保留过渡期人工清理。`ac-opus.md:8` 和 `tdd-opus.md:86,93,125,129` 已写明测试替代方案。缺少陌生账号的完整端到端验证，结合当前账号限制，剩余部分降为 P3，见 R2-12。 |
| astra-10 | P2 | 部分解决 | `lld-opus.md:134-143`、`api-opus.md:26-30` 已改用 GitHub 事件 metadata 和实时查询，增加来源及目标限制。`tdd-opus.md:87,91-92,97` 有对应测试。但非空关联数组的唯一性、SHA 校验及看板所需的完整数据链仍未写全，见 R2-04、R2-09。 |
| astra-11 | P2 | 部分解决 | `lld-opus.md:31-32,48-54,171-179` 已去掉角色 App 的 Issues 权限，要求受信版本运行，并检查安装和权限。`ac-opus.md:10`、`tdd-opus.md:55-57` 增加验收。安装令牌预先限定仓库导致安装范围证明不足，Contents 授权及正式令牌规则仍有矛盾，见 R2-06、R2-07。 |
| astra-12 | P2 | 部分解决 | `docs/00-workflow/collaboration-process-opus.md:137-138`、`lld-opus.md:103-105,245,253` 已处理未登记角色、merge commit、250 条提交上限及人工选人。`tdd-opus.md:19-26,35-37` 增加测试。方案原稿例外仍未限定在契约单，见 R2-10。 |
| astra-13 | P3 | 已解决 | `CONTRIBUTING.md:83,116`、`spec-opus.md:36`、`lld-opus.md:201,221` 均明确只允许 merge commit。 |
| astra-14 | P3 | 已解决 | `tools/docs/check_workflow_docs.py:143-149,327-333` 已将 PR 模板加入旧说法检查。`tdd-opus.md:106-107,136-137` 增加 D-3。本轮独立执行内存回归，确认 D-2、D-3 均能报错。 |
| astra-15 | P3 | 部分解决 | `spec-opus.md:48` 与 `api-opus.md:54` 已统一规则集只读，`docs/adr/0025-rulesets-board-and-milestones-opus.md:34` 已区分实际看板与期望配置，`lld-opus.md:288-291` 明确当前 head 由 gate 保证。流程正文和补充规则仍对契约单范围有不同说法，见 R2-11。 |

---

## 三、本轮阻塞意见

### R2-01 [P1] `review-gate` 缺少同一 head 上可靠的失效与重新计算机制

**位置**

- `docs/github-native-workflow/lld-opus.md:131-137,235-241,246-250,255`
- `docs/github-native-workflow/hld-opus.md:27`
- `docs/github-native-workflow/ac-opus.md:13-15`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:21,27-30`
- `docs/github-native-workflow/tdd-opus.md:29-30,120-124`

**问题**

本轮已经保护了执行 gate 的程序和报告结果的身份，但仍把 PR 和 Review 事件的转发交给 PR 自己那一版 `pr-events-relay.yml`。

GitHub 官方说明，`pull_request` 和 `pull_request_review` 使用 PR merge commit 中的 workflow 定义。`workflow_run` 可以在默认分支上执行特权任务，但前提是上游 workflow 实际产生了对应运行。

当前契约至少缺少两类处理。

- **上游触发不完整。** PR 修改 relay 的事件订阅时，可能影响后续标签变化、Review 提交和撤销事件能否到达 gate。`permissions: {}` 限制的是该次运行的权限，无法保证上游 workflow 必然运行。
- **关联派活单风险变化。** `issues` 事件目前只由 `board-sync` 接收。派活单从普通升级为高风险时，如果 PR 标签、Review 和 head 都没有变化，现有 gate 没有对应重算入口。

例如，一张普通 PR 已有一个有效批准并获得成功结果。关联派活单随后被改为高风险，按照 LLD 第 7 节应当重新阻塞，但当前设计没有规定谁使原成功结果失效。

ADR 0026 所说的“新的 head 上没有 `review-gate`”只覆盖新提交，无法覆盖同一个 head 上授权条件发生变化的情况。

**要求修改**

1. 为风险标签、PR 关联关系、Review 提交和撤销提供可信的重算机制。至少要处理派活单自身的标签变化，并能找到受影响的 PR。
2. 明确 relay 被修改、未运行、被取消、运行失败以及事件未送达时如何处理已有的成功结果。
3. 重新评估由可信事件源直接触发、独立 GitHub App 接收事件，或者其他能够覆盖上述变化的方案。若保留异步 relay，应明确其一致性窗口和补偿机制，收窄“PR 改不了它”的保证范围。
4. TDD 增加下列场景。
   - PR 已通过，只有派活单风险升级。
   - PR 已通过，随后 Review 被撤销或改为 CR，head 不变。
   - PR 修改 relay 的触发定义。
   - 同一 head 的重算失败，原来已有成功结果。
   - 自动化主体修改标签时，确认是否实际产生下游 workflow。

GitHub 对 `GITHUB_TOKEN` 产生的事件有递归触发限制，不能默认所有自动化写入都会触发新的 workflow。

**依据**

[Securely using pull_request_target](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target)、[Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)、[Triggering a workflow](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow)。

具体事件组合、成功结果保留时间和合并按钮的实际变化需要在 GitHub 上验证。

### R2-02 [P1] gate App 目前的权限无法依据官方契约保证成为 required check 的指定来源

**位置**

- `docs/github-native-workflow/lld-opus.md:58-69,223-227,238`
- `docs/github-native-workflow/api-opus.md:31-33`
- `docs/github-native-workflow/hld-opus.md:40`
- `docs/github-native-workflow/tdd-opus.md:127`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:22`

**问题**

LLD 为 `large-lunch-gate` 申请 `Checks: write` 和几项只读权限，换取的安装令牌也只有 `checks: write`。这足以调用 Checks API 创建 check run。

但 GitHub 官方的 [Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) 在指定 required status check 来源 App 时，还明确列出以下条件。

- App 安装具有 `statuses:write` 权限。
- App 最近提交过 check run。
- App 与规则集里已有的 required status check 存在对应关系。

`Checks` 和 `Commit statuses` 是不同的 GitHub App permissions。[Create a check run](https://docs.github.com/en/rest/checks/runs#create-a-check-run) 要求前者，[Create a commit status](https://docs.github.com/en/rest/commits/statuses#create-a-commit-status) 要求后者。

另外，官方的 [Troubleshooting required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks) 说明必过检查需要在最近七天内成功完成过。

因此，LLD 第 6 节的“先在 PR 上报过一次结果，网页上才选得到”条件不够完整。E-12 目前只检查最终配置中的 App ID，没有验证按上述权限能否完成首次配置。

**要求修改**

- 在 LLD 和 TDD 中加入独立的来源绑定探针，记录实际 App permissions、成功 check run、网页可选来源和最终读取的 `integration_id`。
- 按官方公布条件补齐安装权限，或者明确把 `Checks: write` 单独可用作为待实测假设，并写出不满足时的最小权限调整方案。
- 即使安装权限需要增加，正式运行的 installation token 仍应按实际 API 调用缩权。
- 明确无法绑定指定来源时停止第二步启用，保留第一步保护，不能改为接受任意来源。
- 验证同名、不同 App 的检查无法替代 gate App 的结果。

是否存在 GitHub 当前实现接受仅有 `Checks: write` 的情形，需要实测。现有官方说明不足以支持直接认定该配置可用。

### R2-03 [P1] 每个 head 只保留一个 check run，无法隔离不同 PR 的审阅条件

**位置**

- `docs/github-native-workflow/lld-opus.md:135-137,238-240,245-250`
- `docs/github-native-workflow/api-opus.md:26-33`
- `docs/github-native-workflow/tdd-opus.md:33-34,91`

**问题**

`review-gate` 的判定依赖 PR 标题、风险标签、关联派活单和 Review。上述数据都属于具体 PR，GitHub Checks API 的 `head_sha` 则绑定 commit。

两个 PR 可以指向同一个 commit，同时拥有不同的风险等级、关联 Issue 和审阅状态。现有设计按 SHA 查找并更新唯一一个同名检查，却按 PR 号设置 `concurrency`。

这会产生两个问题。

1. 一个 PR 的计算结果可能覆盖另一个 PR 对同一 SHA 的计算结果。
2. 不同 PR 的并发组互相独立，不能防止它们同时更新同一个 check run。

LLD 仅在 `workflow_run.pull_requests` 为空并回查得到多个 PR 时要求退出。对于数组本身已有多个条目，或者两个 PR 各自收到事件的情况，没有规定如何判断。

GitHub 原生 required reviews 在一些共享 head 的场景也有额外阻塞规则，但这些规则无法代替项目自身的风险标签和双审阅位判断，尤其是在情况 B 下。

**要求修改**

- 明确一个 SHA 对应多个 PR 时的处理策略。可以保守地要求相关目标分支上只有一个有效候选 PR，出现歧义时将该 SHA 的 gate 判失败。
- 对 `workflow_run.pull_requests` 非空及为空两条路径采用一致的来源、仓库、head 和候选唯一性验证。
- 若允许多 PR 共享 SHA，需定义对所有相关 PR 的统一判定语义和写入协调策略，不能直接复用某个 PR 的成功结果。
- 增加两张 PR 共享 SHA、风险不同、批准不同、关闭其中一张以及并发更新的测试。

**依据**

[REST API endpoints for check runs](https://docs.github.com/en/rest/checks/runs)、[List pull requests associated with a commit](https://docs.github.com/en/rest/commits/commits#list-pull-requests-associated-with-a-commit)、[Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)。

同一检查在两个具体 PR 合并框中的最终采信行为需要 GitHub 探针确认。

### R2-04 [P2] 风险查询存在 GraphQL 截断和关联语义不一致

**位置**

- `docs/github-native-workflow/api-opus.md:30,37`
- `docs/github-native-workflow/lld-opus.md:143,158,246`
- `docs/github-native-workflow/ac-opus.md:14`
- `docs/github-native-workflow/tdd-opus.md:27-32,84,97`

**问题**

API 第 2 节使用 `closingIssuesReferences(first: 20)`，内部又使用 `labels(first: 20)`，两层都没有查询 `pageInfo`。

当关联 Issue 或标签超过这一范围时，脚本无法知道是否已经读完。特别是未返回的类型标签可能导致派活单被错误归类为无关 Issue，或者漏掉后续高风险派活单。

AC-8 要求读不全就失败，当前 API 契约无法完整实现这一条。

另外，GitHub 的 `closingIssuesReferences` 默认包含手工关联的 Issue，`excludeUserLinked` 默认值为 `false`。这与 LLD 多次强调只处理使用 `Closes` 关联的单，以及 B-7 所要求的无 `Closes` 就不挪卡，存在语义差异。

**要求修改**

- 两层 connection 都增加 cursor pagination 和 `pageInfo`，或者发现还有下一页时直接停止并明确失败。
- 明确是否接受手工关联。只接受关闭关键字时，至少设置 `excludeUserLinked: true`，并明确是否接受其他 GitHub 支持的关闭关键字。
- 明确关联派活单缺少风险标签、同时带两个风险标签、GraphQL 返回部分数据或 `errors` 时 gate 的处理。
- 增加超过 20 个关联单、超过 20 个标签、手工关联、关联单风险标签异常的测试。

**依据**

[GraphQL PullRequest](https://docs.github.com/en/graphql/reference/pulls)、[Using pagination in the GraphQL API](https://docs.github.com/en/graphql/guides/using-pagination-in-the-graphql-api)、[Linking a pull request to an issue](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue)。

### R2-05 [P2] 同一 head 上的并发策略无法实现 E-11 的保证

**位置**

- `docs/github-native-workflow/lld-opus.md:239-241`
- `docs/github-native-workflow/api-opus.md:32-33`
- `docs/github-native-workflow/tdd-opus.md:33-34,126`

**问题**

LLD 规定新运行取消旧运行，写结果前再读一次 head。E-11 则要求旧运行能够发现 head **或状态**已经变化，不覆盖更新后的结果。

当两个运行的 head 一致，只有 Review、风险标签或关联 Issue 发生变化时，再读一次 head 无法发现旧计算已经过期。

GitHub Actions 的 `concurrency` 可以取消运行，但官方没有保证事件按照产生的时间执行，也没有提供针对 Checks API 外部写入的事务性撤销。

**要求修改**

- 写入前重新核对影响判定的完整状态，至少包括 head、标签、关联派活单风险及有效 Review。
- 定义已存在成功结果时，重算开始、读取失败、运行取消和 API 写入失败分别怎样处理。
- 串行化策略应与实际写入对象一致，并与 R2-03 的共享 SHA 处理一起设计。
- E-11 拆成 head 变化和同一 head 状态变化两类测试。后者至少检查批准后 CR、撤销批准、风险升级。

异步检查能否完全消除事件到达与合并之间的时间窗口，仍需验证。契约应写明能提供的实际保证。

**依据**

[Control the concurrency of workflows and jobs](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)、[Update a check run](https://docs.github.com/en/rest/checks/runs#update-a-check-run)。

### R2-06 [P2] `--check` 预先缩小了仓库范围，无法证明 App 只安装在本仓库

**位置**

- `docs/github-native-workflow/lld-opus.md:48-54`
- `docs/github-native-workflow/api-opus.md:11-15`
- `docs/github-native-workflow/ac-opus.md:10`
- `docs/github-native-workflow/tdd-opus.md:56-57`

**问题**

API 第 1 节为安装令牌指定了 `repositories: ["Large-Lunch-Model"]`，随后使用该令牌调用 `GET /installation/repositories`，检查是否只能访问本仓库。

假如 Owner 实际安装时选择了两个仓库，安装本身仍然可以只有一个，`repository_selection` 也仍然是 `selected`。提前限制到本仓库的安装令牌不能证明原始安装范围中没有第二个仓库。

官方明确允许创建 installation access token 时进一步缩小可访问的 repository 集合。

**要求修改**

将两种用途的授权流程分开。

- 正式提交 Review 时继续限定本仓库和必要的 `Pull requests: write`。
- `--check` 审计安装范围时，使用不预先限定 repository 集合、权限尽量小的临时安装令牌，完整读取可访问仓库清单，核对仓库标识和数量。
- 若拟使用的接口无法证明完整安装范围，则由 Owner 在安装设置页核对，并在 AC-4 明确记录验证方式。

R-12 应增加“一个 installation、`selected`、实际选了两个仓库、正式 Review 令牌只授权一个仓库”的 fixture。

**依据**

[Generating an installation access token for a GitHub App](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app)、[List repositories accessible to the app installation](https://docs.github.com/en/rest/apps/installations#list-repositories-accessible-to-the-app-installation)。

### R2-07 [P2] Contents 最小权限和正式安装令牌的决策仍有冲突

**位置**

- `docs/github-native-workflow/lld-opus.md:26,31,176-178,276-278`
- `docs/github-native-workflow/api-opus.md:14`
- `docs/github-native-workflow/hld-opus.md:36-38`
- `docs/adr/0024-role-github-apps-and-native-review-opus.md:15,18`
- `docs/github-native-workflow/tdd-opus.md:116`

**问题**

角色 App 默认注册 `Contents: write`，探针再降成只读测试。本轮处理记录已承认这里没有完全采纳第一轮的最小权限建议。

更重要的是，LLD 第 9 节新增了一条可能的正式运行路径。如果只有带 Contents 写权限的安装令牌才能让批准计数，就在正式运行时一直申请该权限。

这与 LLD 第 5 节、API、HLD 和 ADR 0024 中正式令牌只带 `Pull requests: write` 的规定冲突。

情况 B 也没有说明，当所有授权组合都不能让批准计数时，三个角色 App 是否撤回已经授予的 Contents 写权限。

GitHub 官方确认创建 Review 支持 installation access token，所需写权限为 Pull requests。原生批准计数的额外条件需要实测，现阶段没有依据认定三个角色 App 从注册时开始就必须持有 Contents 写权限。

**要求修改**

- 默认以 Contents 只读或经核实更小的权限开始，先在一个探针 App 上验证，必要时再提高权限。
- 把探针结果整理成统一的权限决策表，区分 App 安装权限和正式 installation token 权限。
- 若进入情况 B，撤回经证明无助于批准计数的额外写权限。
- 若确需正式令牌携带 Contents 写权限，应同步修改 API、HLD、ADR 和测试，并记录选择该方案相较于情况 B 的理由。

**依据**

[Best practices for creating a GitHub App](https://docs.github.com/en/apps/creating-github-apps/about-creating-github-apps/best-practices-for-creating-a-github-app)、[Create a review for a pull request](https://docs.github.com/en/rest/pulls/reviews#create-a-review-for-a-pull-request)。

### R2-08 [P2] 第二次探针无法按现有步骤独立验证 A/B 两种情况

**位置**

- `docs/github-native-workflow/lld-opus.md:274-282,286-295`
- `docs/github-native-workflow/tdd-opus.md:112,116-127`
- `docs/github-native-workflow/ac-opus.md:11-13`

**问题**

第一次探针的临时规则集只要求一个原生批准。第二次探针写的是在同一临时规则集上增加必过 `review-gate`。

按现有步骤执行有四处缺口。

| 场景 | 当前问题 |
| --- | --- |
| 情况 B | 没有把临时规则集的原生批准数从 1 改为 0，App 不计数时始终存在额外阻塞 |
| E-7 | 第一次规则集只要求批准，第二次只写增加 gate，未要求开启 conversation resolution |
| E-5 | 第一次探针已经提交过批准，第二次却从“没批准”开始，没有清理前置状态 |
| E-5 风险升级 | 在撤销批准后直接增加高风险标签，前后都应阻塞，无法单独证明一个有效批准在风险升级后失效 |

此外，E-5 写“加 `风险:高`”，按照当前互斥标签规则，还需要处理原有 `风险:普通`。同时存在两个标签造成的失败不能证明双审阅位要求确实生效。

**要求修改**

1. 第二次探针开始前，按第一次探针结果将临时规则集调整为对应的 A 或 B 完整配置，包含指定来源的 gate 和对话解决要求。
2. 清理第一次探针产生的有效 Review，或者使用新的探针 PR 和独立 head。
3. 单独验证普通风险一个有效批准已经放行，再将风险标签切换为唯一的高风险标签，确认重新阻塞，第二个合格批准后恢复。
4. 单独验证一条未解决的行内对话，其他全部条件满足，解决后能够放行。
5. 将 E-11、E-12 和指定来源绑定验证纳入探针收尾条件，在删除临时规则集之前保留结果。
6. 为情况 B 下 conversation resolution 不生效的结果写出明确处理。可以要求 gate 补充对话验证，或者暂不启用第二步，保留第一步保护。

GitHub 原生 stale approval 以可审阅的 diff 变化为依据。项目要求每次 head 变化都重新批准，仍应由 `review-gate` 保证。

**依据**

[Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)、[Managing rulesets for a repository](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/managing-rulesets-for-a-repository)。

### R2-09 [P2] 看板同步 API 缺少 Issue node ID 和其他关联 PR 的查询契约

**位置**

- `docs/github-native-workflow/api-opus.md:26-30,37-43`
- `docs/github-native-workflow/lld-opus.md:135-143,151-158`
- `docs/github-native-workflow/tdd-opus.md:91-97`

**问题**

本轮 API 修改将关联 Issue 的 GraphQL 查询移到第 2 节，并让看板同步复用这套接口。但调整时去掉了上一轮查询中的 `id`，现在只保留 `number`、仓库、标签和作者关系。

`addProjectV2ItemById` 的 `contentId` 需要 Issue 的全局 node ID。一个 PR 事件需要把尚未入板的关联 Issue 加入 Project 时，现有查询没有返回该值，也没有列出补查该 Issue 的 REST 接口。

另外，B-19 要求关闭一个未合并 PR 后，如果还有另一个打开的关联 PR，就按另一张 PR 的状态定列。目前 API 只定义了从 PR 查可能关闭的 Issue，没有定义如何从 Issue 反查其他打开的 PR。

**要求修改**

- 关联 Issue 查询恢复 `id`，或明确补充获取 `node_id` 的 REST 请求。
- 增加 Issue 反查关联 PR 的接口契约，例如 GraphQL `closedByPullRequestsReferences`，包含必要的分页、来源及状态验证。
- 明确多个打开的 PR 同时关联同一张派活单时的状态优先级。
- 对关闭、重开、撤销关联及迟到事件，明确已关闭 Issue 的“已完成”状态不被旧 PR 事件重新覆盖。
- 补充 B-19 的 API fixture，验证另一张 PR 的真实状态参与计算。

**依据**

[Using the API to manage Projects](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-api-to-manage-projects)、[GraphQL Issue](https://docs.github.com/en/graphql/reference/issues)。

另需注意，GitHub 的 [List pull requests associated with a commit](https://docs.github.com/en/rest/commits/commits#list-pull-requests-associated-with-a-commit) 对不同 commit 状态返回的关联范围有区别。关闭但未合并的 PR 在 `workflow_run.pull_requests` 为空时能否可靠回查，需要实测。

### R2-10 [P2] 方案原稿的审阅例外仍然仅按路径判断

**位置**

- `docs/00-workflow/collaboration-process-opus.md:137-138`
- `docs/github-native-workflow/lld-opus.md:98-100,245`
- `docs/github-native-workflow/tdd-opus.md:16-17,36`
- `docs/adr/0025-rulesets-board-and-milestones-opus.md:20`

**问题**

流程允许的例外是契约单合入的三份、已经经过 Owner 拍板的方案原稿。

LLD 当前的判断条件是非 merge commit、所有文件匹配 `draft_paths`、提交角色不同于 PR 作者。它没有检查当前 PR 是否为契约单，也没有检查这些提交是否确实属于已经确认的原稿。

因此，普通维护单中修改历史方案文档的非作者角色，也可能被错误地排除在参与编写的角色集合之外。

本轮增加 PR 标题后缀判断，解决了作者自己只改原稿时的误判，但没有覆盖其他角色。

**要求修改**

- 定义可信的契约单识别方式和原稿例外范围，明确可排除哪些提交。
- 无法确认时保守地计入参与编写的角色。
- 增加普通 PR 只改原稿路径、契约单修改历史原稿、文件清单无法完整确认等测试。

REST 提交文件列表还需要注意 300 个文件后的分页和 3000 个文件的上限。无法证明完整时应执行 G-18 的保守处理。

**依据**

[List commits on a pull request](https://docs.github.com/en/rest/pulls/pulls#list-commits-on-a-pull-request)、[Get a commit](https://docs.github.com/en/rest/commits/commits#get-a-commit)。

---

## 四、非阻塞建议

### R2-11 [P3] 流程正文和补充规则对契约单范围仍不一致

**位置**

- `docs/00-workflow/collaboration-process-opus.md:82,237-242`
- `docs/github-native-workflow/lld-opus.md:7`
- `docs/github-native-workflow/review-resolution-opus.md:65`

第 5 节已允许契约单修改 `tools/docs/` 中检查这些文档的脚本，第 11 节第 4 条仍写“契约单只改文档”。

第 11 节又说明前十条已经 Owner 确认，后续 Agent 有可能按不同条款判断同一个 PR。

建议统一两处范围，注明配套文档检查脚本和流程模板是否包含在契约单内，同时在第 5 节列举节点文档时补上 TDD。

另有一处类似的措辞差异。`hld-opus.md:65` 和 ADR 0026 第 27 行写管理员 Owner 能直接修改 `main`，ADR 0025 第 19、29 行则明确管理员也受规则集约束。建议统一为 Owner 可以编辑或停用规则集，规则集处于 Active 且没有 bypass actor 时，Owner 的普通推送同样受约束。

### R2-12 [P3] 补充权限边界及看板准入的负向验收

**位置**

- `docs/github-native-workflow/tdd-opus.md:85-87,93,123-129`
- `docs/github-native-workflow/lld-opus.md:80-82,115-119`
- `docs/github-native-workflow/ac-opus.md:8,15`

现有 E-8 已使用占位值验证非 `main` 分支引用 Environment，方向正确。建议继续覆盖同仓库 PR、fork PR、同名 tag、非预期 workflow 引用 Environment 的情况，并验证日志和产物中没有测试值。

陌生账号的看板准入实测受当前账号条件限制，本轮采用 B-9、B-16 与 E-10 的组合，我接受作为现阶段契约的替代验证。

建议在验收记录中保留以下两项。

- 正式切换关掉 Auto-add 时，确认过渡期进入看板的陌生 Issue 已清理。
- 将陌生账号新建、关闭和重开 Issue 的端到端验证记为尚未执行，后续具备条件时补测。

GitHub 的 Auto-add 和内置状态自动化独立运行，关闭 Auto-add 不会自动清理已经加入的卡片。

依据：[Adding items automatically](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/adding-items-automatically)、[Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)。

---

## 五、跨文档一致性检查

| 契约主题 | 复查结果 | 说明 |
| --- | --- | --- |
| 节点九项文档 | 通过 | Spec、AC、TDD、HLD、LLD、API、ADR 0024–0026、CHANGELOG、README 已齐全 |
| Risk label 的写入位置 | 通过 | Spec、流程、`CONTRIBUTING.md`、PR 模板均要求 PR 自身带一个风险标签且不低于派活单 |
| Risk label 的持续有效性 | 需修改 | Issue 风险升级的重算入口及完整读取条件缺失，见 R2-01、R2-04 |
| Review SHA 绑定 | 通过 | CLI、API、ADR、流程和测试使用一致的预期 SHA |
| 角色 App 授权 | 需修改 | 安装范围证明及正式令牌 Contents 权限存在冲突，见 R2-06、R2-07 |
| Environment 凭据隔离 | 契约通过，待实测 | 两个 Environment 均限制 `main`，未要求把敏感凭据放入 repository secret |
| gate App 来源绑定 | 需修改 | 官方前置条件与当前 App 权限未对齐，见 R2-02 |
| 当前 head 的有效批准 | 需修改 | SHA 相同但 PR、风险或 Review 条件变化的处理不完整，见 R2-01、R2-03、R2-05 |
| 人工选择审阅位 | 基本通过 | 未登记角色顺延、merge commit 计入，机器核对人数和作者排除。原稿例外见 R2-10 |
| 规则集导入及回退 | 通过 | 首次导入、第二步编辑、优先恢复第一步、紧急停用后恢复的描述一致 |
| A/B 两种情况与过渡期 | 设计一致，验收需修改 | 两种结果都能结束过渡期，探针操作步骤仍有缺口，见 R2-08 |
| 看板准入 | 基本通过 | 正式同步时关闭宽泛 Auto-add，陌生账号实测缺口已记录 |
| 看板状态同步 | 需修改 | API 无法覆盖全部预期状态转换，见 R2-09 |
| merge commit | 通过 | 规则集、流程、`CONTRIBUTING.md` 均不再允许 squash |
| 契约单文件范围 | 建议统一 | 见 R2-11 |
| 文档检查脚本 | 通过 | 当前目录实际运行及 D-2、D-3 内存回归均符合预期 |

另有一点需要保留在后续验收里。`docs/github-native-workflow/lld-opus.md:262` 把云端会话的 Owner 令牌视为具有完整核对能力，而 `hld-opus.md:39` 又说明该会话写不了规则集。代理禁止写入与令牌本身授权不足可能是不同情况。实际验收应以 `bypass_actors` 是否出现在真实回应中为准，不能仅凭账号身份认定已验证。

---

## 六、GitHub 可行性核对

本轮仅查阅 GitHub 官方公开文档，没有登录、调用仓库 API 或修改远端配置。

| 核对项 | 判断 | 官方依据或待验证条件 |
| --- | --- | --- |
| 注册独立角色 App，禁用 Webhook | 可行 | [Registering a GitHub App using URL parameters](https://docs.github.com/en/apps/sharing-github-apps/registering-a-github-app-using-url-parameters) 支持预填权限、公开状态及 Webhook 设置 |
| App installation token 提交 Review | 可行 | [Create a review](https://docs.github.com/en/rest/pulls/reviews#create-a-review-for-a-pull-request) 支持安装令牌及指定 `commit_id` |
| App 批准满足原生 required approvals | **必须实测** | [Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) 规定合格审阅者的写权限条件，未充分保证本方案中的 App 身份计数 |
| Environment 仅允许 `main` | 官方支持，配置待测 | [Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) 说明 deployment branch policy 按 `GITHUB_REF` 匹配 |
| `workflow_run` 在默认分支取得特权 | 官方支持 | [Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows) 支持上游无权限、下游持有凭据的执行方式 |
| PR 改不了 relay | 不成立 | [Securely using pull_request_target](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target) 明确 PR 和 Review 事件使用 PR merge commit 中的 workflow |
| 专用 App 创建、更新 check run | 可行 | [Checks API](https://docs.github.com/en/rest/checks/runs) 支持创建及更新，创建时绑定 commit SHA |
| `integration_id` 指定 required check 来源 | 官方支持，当前配置需调整 | [REST API endpoints for rules](https://docs.github.com/en/rest/repos/rules) 支持 integration ID，网页选择来源的条件见 R2-02 |
| head 上的 gate 与 test merge commit 上的 CI 同时满足保护 | **必须实测** | [Troubleshooting required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks) 明确区分 head 和 test merge commit |
| `cancel-in-progress` 保证旧结果不会覆盖新结果 | 无此完整保证 | [Actions concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency) 未保证事件执行顺序及外部副作用的原子撤销 |
| 批准数为 0 时 conversation resolution 的实际效果 | **必须实测** | 原生规则提供该配置，情况 B 需要独立验证 |
| 按 REST schema 生成规则集 JSON | 静态检查通过 | [REST API endpoints for rules](https://docs.github.com/en/rest/repos/rules) 支持 merge method、required checks 等字段 |
| 在网页直接导入当前 JSON | **必须实测** | [Managing rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/managing-rulesets-for-a-repository) 支持导入 JSON，LLD 已给出无法导入时的手动配置方案 |
| 读取 `bypass_actors` | 有权限条件 | [Get a repository ruleset](https://docs.github.com/en/rest/repos/rules#get-a-repository-ruleset) 明确仅向具有规则集写权限的请求者返回 |
| classic PAT 只带 `project` | 有官方依据，完整链路待测 | [Using the API to manage Projects](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-api-to-manage-projects) 支持使用 `project` scope 查询和修改，E-4 仍需验证个人 Project 和仓库关联对象的完整操作 |
| 个人 Project 的 REST 写入使用 App installation token | 当前方案不应依赖 | [Add item to user owned project](https://docs.github.com/en/rest/projects/items#add-item-to-user-owned-project) 明确列出不支持的 token 类型 |
| `Closes` 自动关闭派活单 | 可行，有目标分支限制 | [Linking a pull request to an issue](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue) 要求 PR 指向默认分支 |

由于 `Closes` 对非默认目标分支不会建立同样的关闭关联，探针分支上的测试不能直接替代真实目标为 `main` 的 Issue 关联验收。后续测试设计应明确区分这两个环境。

---

## 七、实际执行的检查

### 7.1 Git 范围核对

在 `<review-root>` 内只读检查了以下内容。

```sh
git rev-parse HEAD 2dc253d origin/main
git merge-base origin/main HEAD
git log --format='%h %s' origin/main..HEAD
git diff --stat 2dc253d..8747d52
git diff --stat origin/main...HEAD
git diff --check 2dc253d..8747d52
git diff --check origin/main...HEAD
git --no-optional-locks status --short --branch
```

另按文件分组检查了两轮 diff，并使用 `grep -n`、`sed -n` 核对报告引用的行号。

| 检查 | 结果 |
| --- | --- |
| 当前 HEAD | `8747d5262f76e7e433c9d5573cbd1b0827a84646`，符合指定值 |
| 上轮提交 | `2dc253d81f4c4fb3c49608b56984564246021a7c`，符合指定值 |
| `origin/main` | `c72450be0b9b67fbfc0ef5c8c81395285f41df61` |
| merge base | 与指定 `origin/main` 一致 |
| 本轮增量 | 20 个文件，新增 1097 行，删除 213 行 |
| 整个 PR | 23 个文件，新增 1473 行，删除 29 行 |
| 两轮 `git diff --check` | 均通过 |
| 工作区 | `## HEAD (no branch)`，没有文件变更 |

提交历史如下。

```text
8747d52 docs: address both PR 13 reviews and keep credentials on main-opus
2dc253d docs: carry the workflow on GitHub issues, reviews and rulesets-opus
```

两条 commit subject 均符合作者后缀规则。

Git 启动时出现只读环境导致的系统缓存创建警告，相关命令正常返回，未影响差异读取和 SHA 核对。

### 7.2 指定文档检查

工作目录为 `<review-root>`。

执行命令：

```sh
python3 -B tools/docs/check_workflow_docs.py
```

退出码为 `0`。

实际输出：

```text
links: ok
flow chart in prose: ok
flow chart in diagrams: ok
retired rules: ok
templates: ok
chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 117
```

**检查通过。**

该脚本确认链接、流程图文字、旧说法和模板检查通过。它没有执行 GitHub 权限验证、事件模拟、规则集导入或合并条件验证，因此不能覆盖本轮发现的授权和一致性问题。

### 7.3 额外的 Python 内存验证

使用 `python3 -B -c`，通过 `runpy.run_path` 加载文档检查脚本，仅在 Python 进程内临时替换 `Path.read_text`。没有修改实际文件。

| 验证 | 方法 | 结果 |
| --- | --- | --- |
| D-2 | 模拟 `CONTRIBUTING.md` 重新出现“没法点 Approve” | 返回 `1`，正确报出旧说法 |
| D-3 | 模拟 PR 模板重新出现同样的旧说法 | 返回 `1`，正确报出旧说法 |
| 规则集 JSON | 从 LLD 第 6 节提取 JSON，用 `json.loads` 解析 | 通过 |
| merge method | 断言 `allowed_merge_methods` 只有 `merge` | 通过 |
| CI contexts | 从 `.github/workflows/ci.yml` 提取六个 job name，与规则集逐项比较 | 六项及顺序完全一致 |

内存回归的实际输出如下。

```text
CONTRIBUTING.md 1 ['  retired rule still in CONTRIBUTING.md: 没法点 Approve']
.github/pull_request_template.md 1 ['  retired rule still in .github/pull_request_template.md: 没法点 Approve']
ruleset JSON, allowed merge methods, CI contexts: ['repo-hygiene', 'enrichment-unit-tests', 'mysql-migrations', 'ai-service', 'business-api-verify', 'web']
```

### 7.4 未执行的验证

本轮没有修改、新增或删除仓库文件，没有使用凭据，没有登录 GitHub，没有提交 Review、评论、推送或修改 PR。

未创建或修改 App、Environment、PAT、Project、规则集和探针分支。未运行需要真实授权的 workflow。

没有读取另一位审阅方本轮的复查结果。

所有需要 GitHub 实际运行才能确认的事项，均保留为待实测项。

---

## 八、再次送审条件

本轮 CR 的关闭条件如下。

| 编号 | 合并前需要完成的契约修订 |
| --- | --- |
| R2-01 | 明确可信触发、关联 Issue 风险升级、同一 head 旧成功结果的失效和补偿机制 |
| R2-02 | 对齐 gate App 来源绑定的官方前置条件，增加独立探针和失败处理 |
| R2-03 | 定义同 SHA 多 PR 的处理方式，避免跨 PR 复用或覆盖授权结果 |
| R2-04 | 补齐关联 Issue 和标签查询的完整性验证，统一手工关联语义 |
| R2-05 | 明确同一 head 的状态复核、并发写入及失败处理 |
| R2-06 | 将安装范围审计与正式 Review 令牌缩权分开 |
| R2-07 | 统一角色 App 最小权限、探针结果及正式令牌的授权决策 |
| R2-08 | 修复 A/B 探针前置配置和测试状态，使各项验收能够独立判定 |
| R2-09 | 补全看板同步所需的 Issue ID 和反向 PR 查询契约 |
| R2-10 | 将原稿例外限制到可确认的契约单及原稿提交 |

R2-11、R2-12 为非阻塞建议。

本轮已经确认节点文档完整、文档检查通过、第一轮多项修订有效。完成上述 P1、P2 契约修订并同步相关 Spec、AC、TDD、HLD、LLD、API 和 ADR 后，可以再次送审。涉及权限和密钥的后续实现单仍须执行高风险双审阅流程，GitHub 实测结果应由对应实现单补入 TDD 和 AC。

— ChatGPT（-astra），审阅方二