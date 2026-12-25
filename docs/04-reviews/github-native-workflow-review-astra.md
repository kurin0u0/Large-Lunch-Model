审阅结论：需修改（CR）

# PR #13 独立审阅报告

| 项目 | 内容 |
| --- | --- |
| 仓库 | `kurin0u0/Large-Lunch-Model` |
| 需求 | #11「用 GitHub 自带的看板、原生 Review 和规则集落地协作流程」 |
| PR | #13，契约单 |
| 分支 | `docs/github-native-workflow-opus` |
| HEAD | `2dc253d81f4c4fb3c49608b56984564246021a7c` |
| 基线 | `origin/main`，`c72450be0b9b67fbfc0ef5c8c81395285f41df61` |
| 风险等级 | 高风险，权限 / 密钥 |
| 作者 | Claude（-opus） |
| 审阅身份 | ChatGPT（-astra），审阅方二 |
| 审阅日期 | 2026-12-25 |

## 一、总体判断

九项节点文档齐全，流程 v2 的主体步骤、角色分工、作者合并、分歧裁决和高危操作审批都保留了。规则集分两步启用、先用探针验证 App 的批准、App 私钥只放本机、安装令牌按需缩权，这几个设计方向合理。

本次 CR 主要涉及三个问题。

- **权限边界没有闭合。** `PROJECT_TOKEN` 存成 repository secret 后，仅靠 `pull_request_target` 和 `workflow_run` 无法保证其他 workflow 读不到它。
- **审阅闸门存在误放行路径。** 高风险标签的写入对象和读取对象不一致，`review-gate` 又允许被审阅的 PR 修改自身检查逻辑。
- **切换和验收契约互相矛盾。** App 批准不计数时的 fallback、第二步如何更新规则集、何时停止接受评论，都需要统一。

本次审阅按契约单的范围判断。尚未提交的实现脚本、workflow 和配置文件本身不构成缺陷，但契约必须足够明确，让后续实现单能够按同一套规则开发和验收。

共 **0 项 P0、4 项 P1、8 项 P2、3 项 P3**。

---

## 二、审阅意见

### 1. [P1] `PROJECT_TOKEN` 的存放方式无法兑现“PR 改工作流也拿不到令牌”

**位置**：`docs/github-native-workflow/lld-opus.md:87-89`、`docs/github-native-workflow/hld-opus.md:37`、`docs/github-native-workflow/spec-opus.md:51`

LLD 要求把 classic PAT 存成本仓库的 Actions secret，并由 `main` 上的特权 workflow 使用。这个设计能够保护指定的 `board-sync` 执行路径，但没有限制仓库内其他 workflow 使用同一个 secret。

GitHub 官方明确指出，拥有仓库写权限的用户能够通过 workflow 接触仓库配置的 secrets。来自 fork 的 PR 默认拿不到这些 secrets，但本仓库分支提交的 workflow 改动不具备同样的隔离保证。

`project` scope 允许读写 Owner 有权访问的个人和组织 Projects，影响范围超过本仓库的看板。

依据：[Secure use reference](https://docs.github.com/en/actions/reference/security/secure-use)、[Deployment branches and tags](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)、[Scopes for OAuth apps](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/scopes-for-oauth-apps)。

**要求修改**

- 把 `PROJECT_TOKEN` 放入专用 GitHub Environment 的 environment secret，deployment branch policy 明确只允许 `main`，不允许任意分支或 tag。
- 只有运行可信代码的特权 job 引用该 Environment。限制该 job 的 `GITHUB_TOKEN` 权限，不执行来自 PR 的代码。
- 明确 Owner、同仓库分支写入者、fork 作者各自的信任边界。必要时采用独立的受保护 automation repository。
- TDD 加入同仓库非 `main` 分支、fork PR、未授权 workflow 均无法获得该 Environment secret 的验证，使用无实际权限的测试值，不打印真实 secret。

保留 classic PAT 只勾 `project`、90 天轮换和泄露后吊销的要求。

### 2. [P1] `review-gate` 可以被它正在审阅的 PR 修改

**位置**：`docs/github-native-workflow/lld-opus.md:161,171-180`、`docs/github-native-workflow/hld-opus.md:15,50`、`docs/adr/0025-rulesets-board-and-milestones-opus.md:19`

`review-gate` 使用 `pull_request` 和 `pull_request_review`，两种事件都会运行 PR merge commit 中的 workflow 定义。若检查脚本和角色表也从该版本读取，PR 就能同时改变审阅规则、角色映射和检查结果。

即使设置了 `integration_id: 15368`，规则集也只约束检查结果来自 GitHub Actions 这个 App，无法把结果绑定到一份经过审阅的 workflow 文件或脚本版本。

这一点对专门检查权限和审阅身份的闸门尤其重要。普通 CI 接受 PR 中的测试修改本来就很常见，审阅授权规则则需要独立的可信来源。

依据：[Securely using pull_request_target](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target)、[REST API endpoints for rules](https://docs.github.com/en/rest/repos/rules)。

**要求修改**

明确 `review-gate` 的可信执行边界。可采用由受保护分支上的 workflow 或独立 GitHub App 计算结果，并把检查结果明确关联到目标 commit 的方案。审阅规则、角色表和检查程序应读取已经生效的可信版本。

如果保留现有 Actions 方案，需要明确它能防范的范围，并为修改检查 workflow、检查程序及角色表的 PR 增加独立保护措施。

TDD 必须增加“PR 修改自己的 gate 或角色表，仍然不能绕过现行审阅条件”的用例。

### 3. [P1] `风险:高` 打在 Issue 上，`review-gate` 却读取 PR 标签

**位置**：`docs/00-workflow/collaboration-process-opus.md:80,136`、`docs/github-native-workflow/hld-opus.md:20-21`、`docs/github-native-workflow/lld-opus.md:176`、`docs/github-native-workflow/api-opus.md:14`、`.github/pull_request_template.md:14-21`

流程要求 Claude 在派活 Issue 上打 `风险:高`，作者开 PR 时只要求填写风险等级、写 `Closes` 和挂同一个里程碑。API doc 给 `review_gate.py` 的读取接口只有 PR、提交和 Review，没有读取派活 Issue 风险标签的步骤。

GitHub 的 Issue 和 PR 是独立的标签对象。通过 `Closes` 建立关联不会自动继承 Issue 标签，PR 模板里勾选高风险也不会自动生成标签。

按当前契约执行，一张高风险派活单可以关联一张没有 `风险:高` 标签的 PR，最终只需一个批准就能通过 gate。

依据：[Linking a pull request to an issue](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue)、[REST API endpoints for labels](https://docs.github.com/en/rest/issues/labels)。

**要求修改**

统一风险等级的权威来源，并同步更新流程、PR 模板、HLD、LLD、API 和 TDD。

推荐明确在 PR 上设置风险标签，同时校验关联派活单的风险等级。两边不一致、风险信息缺失或无法确认时应阻止通过，不能直接按普通单处理。没有派活 Issue 的契约单和独立小单也要规定风险来源。

增加以下测试。

- Issue 高风险，PR 漏标。
- PR 已经获得一个批准，随后风险升级。
- 高风险 PR 的标签被移除。
- 高风险契约单没有关联派活 Issue。

### 4. [P1] `submit_review.py` 缺少审阅开始时的 SHA 输入，可能把旧审阅提交到新版本

**位置**：`docs/github-native-workflow/lld-opus.md:110-119`、`docs/github-native-workflow/api-opus.md:12-13`、`docs/github-native-workflow/tdd-opus.md:35`

LLD 要求审阅开始时记录 head，提交前发现变化就拒绝，但 CLI 只有角色、PR 号、正文文件等参数，没有 `--expected-head` 或其他可验证的审阅版本记录。

实际工作中，审阅方可能先完成报告，再由 Owner 本机上的 Claude 调用脚本。若报告基于 SHA A，调用脚本前 PR 已更新到 SHA B，脚本在启动后读取到的两次 head 都可能是 B。此时把 B 写入 `commit_id`，会让旧结论看起来批准了新代码。

GitHub 的 Create a review API 支持指定 `commit_id`，允许客户端明确绑定审阅版本。

依据：[Create a review for a pull request](https://docs.github.com/en/rest/pulls/reviews#create-a-review-for-a-pull-request)。

**要求修改**

- 提交 Review 时必须提供审阅开始时记录的完整 SHA，例如 `--expected-head <sha>`，或读取随报告保存的可信 metadata。
- 发送前验证远端当前 head 和预期 SHA 相同。
- `commit_id` 始终使用实际审阅的 SHA。若提交期间恰好发生更新，旧 SHA 的批准也不能被 gate 计入新 head。
- R-7 分成脚本启动前已更新、脚本执行期间更新两个场景，并增加代提交场景。

---

### 5. [P2] `review-gate` 对同名检查和最新结果的判断缺少平台保证

**位置**：`docs/github-native-workflow/lld-opus.md:171`、`docs/github-native-workflow/tdd-opus.md:84`

GitHub 官方文档说明，`pull_request` 和 `pull_request_review` 的 `GITHUB_SHA` 通常指向 PR 的 test merge commit。存在 test merge commit 检查结果时，GitHub 优先依据该 commit 判断必过检查。

因此，LLD 中“规则集按 head 上最新的一次结果判断”不够准确。两个事件使用相同 job name，也不足以证明并发运行、旧任务晚结束、重新运行或撤销批准时都能获得期望结果。

App installation token 产生的事件可以触发新的 workflow，这一点有官方依据。但这和多个同名 check run 的最终选取规则是两个问题。

依据：[Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)、[Troubleshooting required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks)、[Triggering a workflow](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow)。

**要求修改**

把“最新一次必然生效”改成待验证条件，定义 gate 关联的 SHA、并发策略和过期结果处理办法。每次计算应重新读取当前 PR、标签和 Review 状态。

E-5 至少补充以下顺序并在 GitHub 探针上验证。

| 事件顺序 | 期望 |
| --- | --- |
| 未批准 → 批准 | 从阻塞变为允许合并 |
| 批准 → Request changes | 重新阻塞 |
| 批准 → Dismiss | 重新阻塞 |
| 一个批准 → 加高风险标签 | 重新阻塞 |
| 旧运行晚于新运行结束 | 旧结果不能覆盖当前判断 |
| 批准后推新 commit | 新 head 必须重新满足审阅条件 |

探针规则集需要实际包含 `review-gate` 必过检查，才能验证对合并按钮的影响。

### 6. [P2] App 批准不计数时，fallback 和 AC-7 无法同时成立

**位置**：`docs/github-native-workflow/lld-opus.md:164-167,194-206`、`docs/github-native-workflow/ac-opus.md:11-14`、`docs/github-native-workflow/spec-opus.md:17,42`、`docs/github-native-workflow/hld-opus.md:47-50`

GitHub 支持通过 App installation token 提交 Review，Create a review 要求 `Pull requests: write`。规则集的 required approving reviews 则要求合格的写权限审阅者。官方文档没有充分保证本方案中的 App 批准一定满足这一条件。

安排探针是正确的，但当前 fallback 写成批准数留 0、只增加 `review-gate`，同时 AC-7 仍要求规则集至少一个批准、旧批准作废和对话解决。两者不能同时按原文验收。

此外，`review-gate` 当前只处理 Review、角色和批准数量，没有核对未解决的 review threads。不能直接断言 fallback 的把关效果完全一样。

依据：[Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)、[REST API endpoints for pull request reviews](https://docs.github.com/en/rest/pulls/reviews)。

**要求修改**

明确两个可验收的结果分支。

| 项目 | App 批准计数成功 | App 批准不计数 |
| --- | --- | --- |
| 原生 required approvals | 1 | 0 |
| 当前 head 的合格批准 | `review-gate` 校验 | `review-gate` 校验 |
| 高风险双人批准 | `review-gate` 校验 | `review-gate` 校验 |
| 对话解决 | 规则集要求 | 保留规则集要求并实测，必要时由 gate 补足 |
| 过渡期结束 | 对应配置生效且探针通过 | 对应 fallback 生效且探针通过 |

探针还应记录 App 身份、实际安装权限、Review 状态、`reviewDecision`、有效规则以及具体阻塞原因。`mergeable_state` 是多个合并条件的综合结果，仅凭一次 `blocked` 或 `clean` 不足以定位所有失败原因。应等待 GitHub 完成异步计算，并明确超时处理。

### 7. [P2] 第二步同时要求编辑现有规则集和重新导入

**位置**：`docs/github-native-workflow/lld-opus.md:12,165-166,205`、`docs/github-native-workflow/api-opus.md:18`

LLD 第 6 节明确写了第二步在网页上编辑现有规则集，不删除、不重新导入。这是可行的。

第 1 节的任务表和第 10 节却仍要求 Owner 导入或重新导入。GitHub 的 Import a ruleset 是基于 JSON 创建规则集的入口，编辑已有规则集则是另一个入口。重复导入可能产生多个同时生效的规则集，也会与 TDD S-3 对同名规则集的要求冲突。

依据：[Managing rulesets for a repository](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/managing-rulesets-for-a-repository)。

**要求修改**

统一为第一次导入 JSON，第二次在网页上编辑同一个 ruleset，保存后执行配置比对。明确启用 `review-gate` 前须已有可供选择的检查结果。

普通的第二步故障优先回退到第一步配置，保留既有 CI、PR、禁止删除和禁止强推保护。整个 ruleset 设置为 Disabled 应仅作为紧急处理方式，并记录恢复步骤。

### 8. [P2] `check_settings.py` 不能按照当前契约可靠比对规则集

**位置**：`docs/github-native-workflow/lld-opus.md:184-190`、`docs/github-native-workflow/api-opus.md:15-16`、`docs/github-native-workflow/tdd-opus.md:44-48`

官方 `GET /repos/{owner}/{repo}/rulesets/{ruleset_id}` 示例返回 `source_type`，LLD 的字段剔除列表没有包含它，而仓库 JSON 样例里没有该字段。直接逐项比对会产生误报。

更重要的是，GitHub 只向具有 ruleset 写权限的请求者返回 `bypass_actors`。API doc 写的“任何能读仓库的令牌”可以读取公开配置的一部分，但无法据此证明绕过名单为空。

依据：[Get a repository ruleset](https://docs.github.com/en/rest/repos/rules#get-a-repository-ruleset)。

**要求修改**

- 定义按有效配置字段进行比较的 normalization 规则，处理 `source_type`、服务端默认值和无语义差异的数组顺序。
- 将 `bypass_actors` 缺失与空数组区分开。权限不足时明确报告“无法验证绕过名单”，不能默认为空。
- 普通只读检查和 Owner 的完整验收分别定义可验证范围。
- S-1 增加真实 REST 响应形状的 fixture，并增加权限不足、绕过名单非空、字段顺序变化的测试。

### 9. [P2] Projects 内置 Auto-add 绕过了陌生 Issue 的过滤条件

**位置**：`docs/github-native-workflow/lld-opus.md:74-77,89,94-101`、`docs/github-native-workflow/tdd-opus.md:61-64`、`docs/github-native-workflow/ac-opus.md:8`

看板内置 Auto-add 使用 `is:issue is:open`，会把符合条件的新 Issue 自动加入看板。它不经过 `board-sync` 的 Owner / collaborator 检查。

同步上线后只关闭 `Item added to project`，Auto-add、Item closed 和 Item reopened 仍然存在。即使 B-9 的 Python 单元测试成功，陌生人开的 Issue 仍有机会进入看板，并通过关闭或重开改变自身卡片状态。

GitHub 官方文档确认 Auto-add 按过滤条件独立运行，GitHub Free 每个 Project 支持一条自动加入规则，启用时不会追溯加入已有条目。

依据：[Adding items automatically](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/adding-items-automatically)、[Using the built-in automations](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-built-in-automations)。

**要求修改**

如果业务要求只有 Owner 和协作者提交的 Issue 才能进入正式看板，建议在 `board-sync` 上线后同时关闭宽泛的 Auto-add，由可信同步任务负责准入。

如果允许公开 Issue 入板，则要明确公开条目的隔离和分流规则，调整 B-9 的预期，不能同时承诺陌生 Issue 不改任何卡。

AC-2 和 E-4 应加入陌生账号新建、关闭、重开 Issue 的端到端验证，检查整个 Project 的实际变化。

### 10. [P2] `workflow_run` 只校验纯数字 PR 号，不能证明来源和目标一致

**位置**：`docs/github-native-workflow/lld-opus.md:88-89,97-102`、`docs/github-native-workflow/api-opus.md:26`、`docs/github-native-workflow/tdd-opus.md:61-63`

通过 `workflow_run` 将非特权 Review 事件转交给可信 workflow，再由后者自行读取 GitHub 数据，方向正确。

但纯数字校验只保证输入格式。它不能证明这个 PR 号确实属于产生该事件的 workflow run。仅重新读取目标 PR、确认它来自本仓库，仍然缺乏对原始事件与目标 PR 的绑定。

此外，`closingIssuesReferences(first: 20)` 只读取 Issue ID 和编号，无法验证目标 Issue 是否属于本仓库、是否带 `类型:派活单`、是否由可信账号创建。GitHub 支持跨仓库关联 Issue，GraphQL 返回的关联对象也不能简单等同于模板指定的那张派活单。

依据：[Securely using pull_request_target](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target)、[GraphQL PullRequest](https://docs.github.com/en/graphql/reference/pulls)、[Linking a pull request to an issue](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue)。

**要求修改**

- 验证上游 workflow 身份、来源仓库、事件类型、关联 PR 和 SHA。能从可信事件 metadata 取得 PR 号时优先使用该数据。
- 来源无法关联、信息缺失或转交号码与实际关联 PR 不符时拒绝处理。
- 特权任务自行查询当前 PR 状态及有效 Review，避免使用过期事件直接决定列状态。
- 对目标 Issue 重新核对 repository、类型标签、可信作者及关联关系，排除需求 Issue、陌生 Issue 和跨仓库 Issue。
- 增加 B-14 及后续用例，覆盖格式合法但来源不匹配的 PR 号、关联其他仓库、关联需求 Issue 和迟到事件。

需要保留“不 checkout、不执行 PR 代码、不把 artifact 当可信代码”的限制。

### 11. [P2] App 权限超出当前用途，AC-4 的验证也无法证明安装范围正确

**位置**：`docs/adr/0024-role-github-apps-and-native-review-opus.md:15-17`、`docs/github-native-workflow/hld-opus.md:32-34`、`docs/github-native-workflow/lld-opus.md:24,38-44,115-121`、`docs/github-native-workflow/ac-opus.md:10`

目前 App 注册时申请 Contents、Pull requests、Issues 三项写权限，实际调用只需要 `Pull requests: write` 和必要的读取权限。

`Issues: write` 没有对应的业务用途。`Contents: write` 用于尝试满足 required reviews 的计数条件，但尚未实测。安装令牌缩权值得保留，不过私钥持有人仍然能够在安装授权范围内生成其他令牌。

现有 `--check` 只验证 JWT、App 名和本仓库存在安装，无法证明 App 只安装在这个仓库，也没有验证实际授权与预期一致。

依据：[Best practices for creating a GitHub App](https://docs.github.com/en/apps/creating-github-apps/about-creating-github-apps/best-practices-for-creating-a-github-app)、[Create a review for a pull request](https://docs.github.com/en/rest/pulls/reviews#create-a-review-for-a-pull-request)。

**要求修改**

- 去掉当前无用途的 `Issues: write`。
- 先以最小权限验证 Review 提交和批准计数，只有实测确有必要时再增加 `Contents: write`，并记录依据。
- AC-4 补充安装仓库清单、实际授权、Webhook 状态的核验方法。若脚本无法验证完整范围，明确由 Owner 在网页上核验。
- 明确本机代提交只运行受信任版本的 `submit_review.py`，避免用正在审阅的 PR 版本接触私钥。

目录 700、文件 600、JWT 短时有效、安装令牌只驻留内存、不打印令牌和异常脱敏等要求可以保留。

### 12. [P2] 审阅位识别存在无法落实流程 6.3 的场景

**位置**：`docs/00-workflow/collaboration-process-opus.md:137-140`、`docs/github-native-workflow/lld-opus.md:55-64,173-180`、`docs/github-native-workflow/tdd-opus.md:16-23`、`docs/github-native-workflow/api-opus.md:14`

这里有三个需要在契约阶段明确的边界。

**其一，未登记角色。** 审阅方一顺序为 Gemini → DeepSeek → Claude → ChatGPT。当 Gemini 是作者时，按流程下一位是 DeepSeek，但角色表中 DeepSeek 的 `app` 为 `null`，只能使用过渡期评论。第二步启用后，流程没有说明如何处理这个位置。

**其二，跳过全部 merge commit。** G-11 规定两个父提交一律跳过。merge commit 可能包含实际的冲突处理或额外改动，完全跳过可能漏掉参与编写代码的角色。方案原稿的排除范围也应限定在契约单及规定的原稿提交上。

**其三，REST 分页存在上限。** GitHub 的 List commits on a pull request 最多返回 250 个提交。单个 commit 的文件列表也存在 3000 个文件的上限。G-15 的超过 100 条只验证分页，不能证明取到了完整数据。

依据：[List commits on a pull request](https://docs.github.com/en/rest/pulls/pulls#list-commits-on-a-pull-request)、[Get a commit](https://docs.github.com/en/rest/commits/commits#get-a-commit)。

**要求修改**

- 明确第二步启用后未登记角色的顺延、补建身份或 Owner 指定机制，不能让合格审阅位无法产生有效批准。
- 明确实际参与代码合并、冲突解决的角色如何排除。保留契约单方案原稿例外，但限制适用条件。
- 数据截断时使用完整读取方案，或明确失败并要求人工核实，不允许在作者集合不完整时直接放行。
- AC-8 与 LLD 明确区分人工选审阅位和机器核对批准数，避免宣称已经自动执行全部审阅顺序。

---

### 13. [P3] `CONTRIBUTING.md` 仍允许 squash，与第一步规则集冲突

**位置**：`CONTRIBUTING.md:82,115`、`docs/github-native-workflow/lld-opus.md:143,163`、`docs/00-workflow/collaboration-process-opus.md:143`

`CONTRIBUTING.md` 仍写着只有作者自己的提交时可以选择 Squash and merge。第一步规则集已经设置 `allowed_merge_methods: ["merge"]`。

建议删除允许 squash 的现行描述，或者明确该例外只适用于规则集启用前。节点启用后统一使用 merge commit。

### 14. [P3] 文档检查脚本没有覆盖 PR 模板中的旧说法

**位置**：`tools/docs/check_workflow_docs.py:33-39,144-149,327-329`、`docs/github-native-workflow/ac-opus.md:16`、`docs/github-native-workflow/tdd-opus.md:73`

`RULE_FILES` 没有包含 `.github/pull_request_template.md`。现有模板检查只验证标题结构。

本次通过内存模拟验证，把“没法点 Approve”加回 `CONTRIBUTING.md` 时检查失败，把相同文字加回 PR 模板时检查仍然通过。

建议把 PR 模板加入旧说法检查范围，并为 D-2 增加模板回归用例。AC-10 已经包含人工通读，所以这一项作为非阻塞建议。

### 15. [P3] 几处契约描述需要统一

**位置**：`docs/github-native-workflow/spec-opus.md:19,46`、`docs/github-native-workflow/api-opus.md:18,21`、`docs/github-native-workflow/lld-opus.md:7,81,104`、`docs/adr/0025-rulesets-board-and-milestones-opus.md:32`、`docs/00-workflow/collaboration-process-opus.md:82,242`

建议统一以下表述。

- Spec 写脚本会读写规则集，API doc 规定脚本只读、写入由 Owner 在网页上操作。
- Spec 与 LLD 说明 `.github/board.yml` 保存看板编号和列名，ADR 0025 则写看板的列和自动化不在 Git 里。可以明确区分 Git 中的期望配置和 GitHub 上的实际对象。
- 流程 v2 规定契约单只改文档，本 PR 同时修改了文档检查脚本。该改动仅扩充旧说法检查，风险较低，建议明确文档配套校验是否属于契约单允许范围。
- GitHub 原生规则对 stale approval 的处理与 diff 变化有关，当前 head 必须重新批准这一更严格的要求应明确由 `review-gate` 保证。

---

## 三、GitHub 可行性核对

| 核对项 | 判断 | 依据或待验证项 |
| --- | --- | --- |
| 每个角色注册独立 GitHub App | 可行 | [Registering a GitHub App using URL parameters](https://docs.github.com/en/apps/sharing-github-apps/registering-a-github-app-using-url-parameters) 支持预填权限、公开状态和 Webhook 设置 |
| App 使用安装令牌提交 Review | 可行 | [Create a review](https://docs.github.com/en/rest/pulls/reviews#create-a-review-for-a-pull-request) 支持 installation access token 和 `Pull requests: write` |
| App 批准计入 required reviews | **必须实测** | 官方规定合格审阅者的写权限条件，尚不能据此保证本方案中的 App 批准计数 |
| LLD 第 6 节 JSON 语法 | 通过 | 已在内存中使用 `json.loads` 解析 |
| `allowed_merge_methods: ["merge"]` | REST schema 支持 | [REST API endpoints for rules](https://docs.github.com/en/rest/repos/rules) 明确允许 `merge`、`squash`、`rebase` |
| `~DEFAULT_BRANCH`、四类规则、六个检查名 | 静态核对通过 | 六个 context 与现有 `ci.yml` 一致 |
| JSON 原样由网页导入 | **必须实测** | 官方支持导入导出的 JSON，未找到保证任意 REST create payload 可原样导入的说明 |
| 第二步网页编辑现有规则集 | 可行 | [Managing rulesets for a repository](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/managing-rulesets-for-a-repository) 明确支持修改规则并保存 |
| `integration_id` 限制来源 App | 可行，有边界 | 需在仓库实际 check run 上核对 App ID。来源 App 不能证明 workflow 文件可信 |
| 两种事件触发同名 `review-gate` | 可触发，最终采信行为待测 | 必须验证 test merge commit、并发、撤销批准和旧运行晚结束 |
| 个人账号 Projects 使用 classic PAT | 方案合理 | [Automating Projects using Actions](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/automating-projects-using-actions) 推荐个人 Project 使用 PAT，`GITHUB_TOKEN` 无法访问 Projects |
| classic PAT 只勾 `project` | 有官方依据，完整调用链待测 | [Using the API to manage Projects](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-api-to-manage-projects) 支持 `project` scope 查询和修改。公开仓库关联对象的完整查询和修改需在 E-4 验证 |
| App installation token 或 fine-grained PAT 操作个人 Project | 当前方案不应依赖 | [Add item to user owned project](https://docs.github.com/en/rest/projects/items#add-item-to-user-owned-project) 明确列出这些 token 不受支持 |
| Projects 自动加入和关闭移列 | 可行 | 官方支持 Auto-add 和内置关闭、合并工作流，公开 Issue 的准入需要另行处理 |
| `pull_request_target`、`workflow_run` 处理特权事件 | 可行，有安全前提 | 只执行可信代码，验证来源和目标，限制 secret 所在 Environment |
| `Closes` 合并后关闭 Issue | 可行 | [Linking a pull request to an issue](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue) 要求 PR 指向默认分支 |

关于 `PROJECT_TOKEN`，建议坚持先验证仅有 `project` scope 的方案。GitHub 官方 Actions 示例同时请求 `project` 和 `repo`，但这不足以证明本公开仓库必须申请完整 `repo` 权限。实测失败时应先查明具体缺失权限，避免直接扩大授权。

## 四、流程 v2 与节点完整性

### 4.1 泳道图和流程

已直接查看 `docs/00-workflow/collaboration-flow.webp`，并对照流程正文及 Mermaid 图。

| 项目 | 核对结果 |
| --- | --- |
| Owner 提需求、定稿、排优先级 | 保留 |
| 数据需求、抽检、报告 | 保留 |
| 三方独立方案、Claude 合成、Owner 拍板 | 保留 |
| 设计稿、交互文案评审、接口契约、拆单 | 保留 |
| 一单一分支、冲突由作者 rebase | 保留 |
| 审阅方一、高风险增加审阅方二、不自审 | 流程保留，自动执行存在意见 2、3、12 的缺口 |
| CR 复查、分歧裁决和 Owner 回避机制 | 保留 |
| 自动检查和作者合并 | 保留，检查结果采信需补验证 |
| 预发、Owner 高危审批、验收、灰度、全量 | 保留 |
| 上线后分析、复盘和 DeepSeek 顶班 | 保留 |

`review-gate` 在流程中被明确列为额外的审阅位检查，没有替代泳道图中的五类自动检查。这一点处理正确。

正常路径的过渡期已经有明确的结束条件，即 App 批准实测通过且第二步规则集生效。fallback 路径尚缺等价的结束条件，见意见 6。

### 4.2 九项节点文档

| 项目 | 文件 | 结果 |
| --- | --- | --- |
| Spec | `docs/github-native-workflow/spec-opus.md` | 齐全 |
| AC | `docs/github-native-workflow/ac-opus.md` | 齐全，部分条件需调整 |
| TDD | `docs/github-native-workflow/tdd-opus.md` | 齐全，需补充权限、并发和异常场景 |
| HLD | `docs/github-native-workflow/hld-opus.md` | 齐全 |
| LLD | `docs/github-native-workflow/lld-opus.md` | 齐全，存在阻塞性契约问题 |
| ADR | `docs/adr/0024-role-github-apps-and-native-review-opus.md`、`docs/adr/0025-rulesets-board-and-milestones-opus.md` | 齐全 |
| API doc | `docs/github-native-workflow/api-opus.md` | 齐全，需补充权限和完整性约束 |
| Change log | `CHANGELOG.md:18-21` | 已更新 |
| README | `README.md:7-14` | 已更新 |

`docs/README.md:91` 已加入节点索引，ADR 0021、0023 已添加修订说明。节点文件命名和 commit subject 的 `-opus` 后缀符合规则。

AC-11 的文档齐全条件成立。AC-4 至 AC-9 中依赖 GitHub 实际配置的验收结果仍需等对应实现单完成，当前不能判定已经通过。

## 五、实际执行的检查

所有本地操作均在 `<review-root>` 内完成。只读取文件和 Git 元数据，Python 均使用 `-B`。没有修改工作区、创建文件、执行真实 GitHub API 请求或查看其他审阅方的本次审阅结果。

### 5.1 Git 范围和状态检查

```sh
git rev-parse HEAD origin/main
git merge-base origin/main HEAD
git log --format='%h %s' origin/main..HEAD
git diff --stat origin/main...HEAD
git diff --check origin/main...HEAD
git --no-optional-locks status --short --branch
```

结果如下。

- HEAD 和 `origin/main` 均与指定值一致。
- merge base 为 `c72450be0b9b67fbfc0ef5c8c81395285f41df61`。
- 差异包含一条提交 `2dc253d docs: carry the workflow on GitHub issues, reviews and rulesets-opus`。
- 19 个文件，新增 584 行、删除 24 行。
- `git diff --check` 通过，没有报告 whitespace 问题。
- 工作区为 detached HEAD，没有文件变更。

Git 启动时出现只读环境导致的系统缓存创建警告，以上命令均正常返回，未影响差异读取和结果核对。

### 5.2 文档和代码检查

使用以下命令及对应的 `cat -n`、`grep -n`、`sed -n` 分段读取和核对报告引用的行号。

```sh
cat CONTRIBUTING.md docs/00-workflow/collaboration-process-opus.md docs/00-workflow/agent-workflow.md
file docs/00-workflow/collaboration-flow.webp
cat -n docs/github-native-workflow/lld-opus.md
cat -n .github/pull_request_template.md
cat tools/docs/check_workflow_docs.py
git diff origin/main...HEAD -- .github/pull_request_template.md AGENTS.md CHANGELOG.md CONTRIBUTING.md README.md docs/00-workflow docs/README.md docs/adr/002[13]* tools/docs/check_workflow_docs.py
python3 -B tools/docs/check_workflow_docs.py
```

另逐份读取了六份节点文档及 ADR 0024、0025，并核对 `.github/workflows/ci.yml` 的触发条件和 job 名称。

文档检查脚本退出码为 `0`，实际输出如下。

```text
links: ok
flow chart in prose: ok
flow chart in diagrams: ok
retired rules: ok
templates: ok
chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 113
```

### 5.3 Python 内存验证

使用 `python3 -B -c` 执行两组只读验证。

| 验证 | 方法 | 结果 |
| --- | --- | --- |
| 规则集 JSON | 从 LLD 第 6 节提取 JSON，以 `json.loads` 解析，读取 `ci.yml` 的六个 job name 并断言匹配 | 通过，四类规则、六个 context、`allowed_merge_methods: ["merge"]` 均符合样例 |
| D-2 正向回归 | 用 `runpy.run_path` 加载检查脚本，仅在进程内替换 `Path.read_text`，模拟 `CONTRIBUTING.md` 出现旧说法 | 检查函数返回 `1`，正确报告旧说法 |
| D-2 模板覆盖 | 同样仅在内存中模拟 PR 模板出现旧说法 | 检查函数返回 `0`，确认意见 14 的覆盖缺口 |

JSON 解析通过只能证明语法和静态字段符合预期，无法代替 GitHub 网页导入、规则集生效或 App 批准计数的实测。

### 5.4 未执行的验证

本次为只读独立审阅，未登录 GitHub，未创建 App、PAT、Project、规则集、探针分支或 PR，未提交 Review，也未运行需要真实凭证的 workflow。

E-1 至 E-5 及本报告新增的 GitHub 端到端场景均保留为待实测项。平台可行性判断依据 GitHub 官方公开文档，无法由文档保证的行为已单独标明。

## 六、复查条件

本 PR 可以在修订契约后重新送审，无需提前实现后续所有派活单。复查重点如下。

1. `PROJECT_TOKEN` 和审阅 gate 都有明确、可验证的可信执行边界。
2. 高风险识别、审阅 SHA 绑定、角色排除能够阻止误放行。
3. App 批准计数成功和失败均有完整、可验收的切换方案。
4. 规则集第二步统一为编辑现有配置，设置比对能区分权限不足与配置差异。
5. 看板自动化覆盖陌生 Issue、fork PR、事件来源及目标 Issue 校验。
6. AC、TDD、HLD、LLD、API 和 ADR 对上述条件保持一致，文档检查重新通过。

P3 为非阻塞建议。P1、P2 修订完成后由审阅方二复查。

— ChatGPT（-astra），审阅方二