# 审阅意见处理记录：GitHub 原生协作契约单（Opus）

2026-12-25，PR #13 的 `2dc253d` 送两位审阅：审阅方一 Gemini（Antigravity），审阅方二 ChatGPT（Codex）。两位都在 Owner 的 Mac 上、只读的临时副本里审，互不看对方的结果，结论都是需修改（CR）。

| 审阅方 | P0 | P1 | P2 | P3 | 原文 |
| --- | --- | --- | --- | --- | --- |
| Gemini（-neon），审阅方一 | 0 | 2 | 6 | 4 | [github-native-workflow-review-neon.md](../04-reviews/github-native-workflow-review-neon.md) |
| ChatGPT（-astra），审阅方二 | 0 | 4 | 8 | 3 | [github-native-workflow-review-astra.md](../04-reviews/github-native-workflow-review-astra.md) |

两份原文逐字保存，也贴在了 PR #13 的评论里；报告里本机的临时目录由审阅方写成了 `<review-root>`。App 还没建好，这一轮按过渡期的写法，审阅结论是固定格式的 PR 评论。

改之前对照 GitHub 文档核实了几条关键依据，都成立：

- 本仓库分支开的 PR 触发 `pull_request`、`pull_request_review` 时，跑的是 PR 自己那一版的工作流，读得到仓库级 secret；只有 fork 来的 PR 读不到。
- 环境 secret 可以用部署分支限制，只给 `main` 上的任务。
- 规则集的必过检查用 `integration_id` 只能限定是哪个 App 报的，GitHub Actions 是 15368，限定不了是哪个工作流。
- `bypass_actors` 只返回给对规则集有写权限的令牌；`GET /rulesets/{id}` 的回应带 `source_type`。
- 个人账号的仓库规则集里没有“要求工作流通过”这一项。

这个 PR 是 Claude 写的。按流程 6.3 第 7 步，Claude 是当事方，不裁决本 PR 的分歧，有分歧交 Owner。两位的意见没有互相冲突，27 条都采纳，其中 3 条只做了一部分（neon-1 的细节、astra-9、astra-11），原因写在表里。两位提的问题有一半重合，表里各记一行，处理相同的写“同 neon-x”。

改动最大的是三处：

1. **带凭据的任务只跑 `main` 上的代码**（新的 [ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)）：看板令牌和审阅位检查的私钥放进只允许 `main` 的环境；PR 和 Review 事件先由一个不带权限的 relay 工作流接住，再经 `workflow_run` 交给 `main` 上的工作流；审阅位检查的结果由专用的 `large-lunch-gate` App 报告，规则集只认它。
2. **风险等级以 PR 的标签为准**：新增 `风险:普通`，派活单和 PR 都正好带一个风险标签，PR 不低于派活单，缺了、两个都有或者比派活单低都不过。
3. **第二步按 App 的批准算不算数分两种情况**（[LLD 第 10 节](lld-opus.md#10-切换与回退)），都在网页上编辑同一个规则集，过渡期在任一种情况生效时结束。

“验证”一列里，“脚本”指 `tools/docs/check_workflow_docs.py`，“人工”是通读改后的文字确认的；G、R、S、B、D、E 开头的编号是 [TDD](tdd-opus.md) 里的用例，由对应的实现单照着写测试、在 GitHub 上实测。

## Gemini（-neon），审阅方一

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| neon-1 | P1 | `PROJECT_TOKEN` 放成仓库级 secret，同仓 PR 改工作流就能拿走；看板同步只规划了一个工作流文件 | 令牌改存在只允许 `main` 的环境 `board-sync`（LLD 2.3、4.2）。拆成 `pr-events-relay.yml`（不带权限、什么都不做）和 `board-sync.yml`（`workflow_run` 和 `issues`，跑在 `main` 上）。没用 `pull_request_target`，理由见 ADR 0026 选项 1。建议里的“校验 relay 的 `conclusion`”没照做：relay 什么都不做，结论说明不了什么；改为校验 `workflow_run` 的路径、事件和来源仓库，再按 PR 现在的状态算 | E-8、B-10、B-14、B-22 |
| neon-2 | P1 | 陌生人对本仓 PR 提交“要求修改”就能挪卡；读 PR 时没查 Review 和 head；Auto-add 会把陌生人的 Issue 拉进看板 | 看板同步只认角色表里的机器人账号和 Owner 的 Review，只认自己人开的 Issue（LLD 4.2）。读 PR、Review 和 Issue 改用 `GITHUB_TOKEN` 走 REST，带上 head 和每条 Review 的 `commit_id`（API 第 2、3 节）。草稿 PR 推新提交留在“开发中”。同步上线后关掉 Auto-add 和 Item added，上线前陌生人的卡由 Owner 删（LLD 4.1） | B-6、B-9、B-16、B-17、E-10 |
| neon-3 | P2 | 第二步一处写“网页上编辑”，两处写“重新导入”；清理过渡期文字的文件列不全 | 统一为第一次导入、第二步在网页上编辑同一个规则集，改完跑比对脚本（LLD 第 1、6、10 节，HLD 第 4 节，ADR 0025，`CONTRIBUTING.md` §5）。LLD 第 10 节列全五处：流程 6.3 第 5 步、`CONTRIBUTING.md` §3、规则文档的“推送前检查”、PR 模板的审阅说明、本节点 Spec 第 5 节 | 人工 |
| neon-4 | P2 | `CONTRIBUTING.md` §3 还允许 squash，和规则集打架；Spec 差异表漏了这一项 | `CONTRIBUTING.md` §3 改成一律 merge commit；Spec 第 4 节加一行 | 人工 |
| neon-5 | P2 | `submit_review.py` 没有传入审阅时 SHA 的参数；令牌裁掉 Contents 写可能影响批准算不算数 | 加必填的 `--expected-head`，`commit_id` 用它（LLD 第 5 节，API 第 1 节）。探针在 Contents 只读、读写下各测一次，都不算数时再用 `--probe-contents-write` 换带 Contents 写的令牌测一次，排除令牌裁剪的影响（LLD 第 9 节） | R-7a、R-7b、R-7c、E-1 |
| neon-6 | P2 | 流程文档没写什么时候建、挂里程碑；派活单挂里程碑会被误挪；PR 关闭没合并时派活单去哪 | 流程第 3 节“领一个需求”：Claude 建里程碑、挂上需求 Issue，需求随之到“方案中”。LLD 4.2 的规则表：只有需求 Issue 挂里程碑才挪；PR 关闭没合并，派活单回“待开发”，除非还有别的打开着的 PR 关联它 | B-3、B-18、B-19、B-21 |
| neon-7 | P2 | `review-gate` 的事件类型没写全；PR 能改检查自己；同名检查并发乱序 | relay 显式列出 `pull_request` 的 9 种和 `pull_request_review` 的 3 种活动，含 `labeled`、`unlabeled`、`dismissed`（LLD 第 7 节）。检查改到 `main` 上运行，程序和角色表都读 `main` 的版本，同 neon-1。按 PR 分组排队，新的取消旧的；写结果前再读一次 head，变了就不写；每个 head 只留一个检查 | E-5、E-9、E-11、G-25、G-26 |
| neon-8 | P2 | AC-6 漏了 merge commit；AC-7 没兼顾备选方案，也没测旧批准作废和对话要解决；过渡期在备选方案下结束不了 | AC-6 补上只能用 merge commit；AC-7 按情况 A、B 写，对应 E-3、E-5 到 E-7、E-11、E-12。过渡期的结束条件统一成“规则集第二步（情况 A 或 B）生效之前”，流程 6.3 第 5 步、`CONTRIBUTING.md` §3、Spec 第 5 节、ADR 0024、LLD 第 10 节一起改 | E-6、E-7；人工 |
| neon-9 | P3 | 比对规则集时漏了 `source_type` | LLD 第 8 节去掉的字段加上 `source_type`；只比文件里写了的字段，GitHub 补的默认参数不比 | S-1、S-7 |
| neon-10 | P3 | Spec 第 6 节写“读写规则集”，也没提 GraphQL | 改成 REST 和 GraphQL，规则集只读不写 | 人工 |
| neon-11 | P3 | App 的 Issues 写权限用不上；探针规则集要写完整的 ref；`mergeable_state` 是异步算的；建 App 前要核对表单 | 三个角色 App 去掉 Issues 权限（LLD 2.1、ADR 0024、HLD 第 3 节、`CONTRIBUTING.md` §5），已经建了的改成 No access。探针 ref 写成 `refs/heads/probe/approval-base-opus`；轮询 `mergeable_state` 最多 2 分钟，以合并框的提示为准（LLD 第 9 节）。LLD 2.1 加了点 **Create GitHub App** 前的核对 | 人工 |
| neon-12 | P3 | 文档检查脚本的旧说法检查没覆盖 PR 模板 | `check_retired()` 也检查 PR 模板 | D-3：把“没法点 Approve”写进 PR 模板，脚本报出并以 1 退出；改回后通过 |

## ChatGPT（-astra），审阅方二

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| astra-1 | P1 | `PROJECT_TOKEN` 的存放方式兑现不了“PR 改工作流也拿不到令牌” | 同 neon-1。看板同步的 `GITHUB_TOKEN` 只给读权限，不 checkout PR 的代码，不读 relay 的产物。信任边界写进 LLD 4.2 和 ADR 0026 的后果：Owner、本仓库分支、fork 各自能做什么。单独的 automation 仓库列为 ADR 0026 的选项 3，没选，因为要多维护一个仓库。实测只用占位值 | E-8、B-8、B-22 |
| astra-2 | P1 | `review-gate` 能被它正在审的 PR 改掉 | 检查改由 `main` 上的 `review-gate.yml` 经 `workflow_run` 运行，程序和角色表都读 `main` 的版本；结果由 `large-lunch-gate` 写在 PR 当前 head 上，规则集只认这个 App 的 ID，不认 15368（LLD 第 6、7 节，ADR 0026）。PR 自己报的同名检查不算数 | E-9、E-12 |
| astra-3 | P1 | `风险:高` 打在 Issue 上，`review-gate` 却读 PR 的标签 | 新增 `风险:普通`，已在 GitHub 上建好。PR 必须正好带一个风险标签，不低于用 `Closes` 关联的本仓库派活单；缺了、两个都有、比派活单低都不过；没有派活单的小单以 PR 的标签为准（LLD 第 7 节第 2 步，API 第 2 节读关联单的标签）。流程第 5 节第 5 步、6.3 第 2 步、PR 模板、HLD 第 2 节同步 | G-19 到 G-24 |
| astra-4 | P1 | `submit_review.py` 没有审阅时的 SHA，可能把旧审阅提交到新版本 | 同 neon-5。比对之后、提交之前 head 又变了，Review 仍绑定审阅过的 SHA，审阅位检查不把它算到新 head 上。代提交的人只把审阅方交来的原文和 SHA 原样提交（ADR 0024） | R-7a、R-7b、R-7c、G-7 |
| astra-5 | P2 | “规则集按最新一次结果判断”没有平台保证 | 改成由 gate App 在 PR 的 head SHA 上建或更新唯一的 `review-gate`，每次运行重新读 head、标签、提交和 Review，写之前再读一次 head（LLD 第 7 节）。会不会受测试用合并提交的影响，在探针上实测：探针规则集带上必过的 `review-gate`，按建议的六种顺序试 | E-5、E-6、E-11 |
| astra-6 | P2 | App 的批准不算数时，备选方案和 AC-7 不能同时成立 | 照建议的表写成情况 A、B（LLD 第 10 节）。两种情况都要求对话解决，情况 B 下批准数为 0 时对话解决是否生效要实测。探针记下 App 身份、安装权限、Review 状态、合并框里的审阅状态、生效的规则和阻塞原因，轮询最多 2 分钟（LLD 第 9 节） | E-1、E-7 |
| astra-7 | P2 | 第二步同时要求编辑现有规则集和重新导入 | 同 neon-3。另写明 `review-gate` 要先在 PR 上报过一次才选得到；第二步出问题先改回第一步，只有紧急情况才 Disabled，事后改回 Active、跑比对脚本、记 `CHANGELOG.md`（LLD 第 6 节） | 人工 |
| astra-8 | P2 | `check_settings.py` 比对不可靠，也证明不了绕过名单为空 | 同 neon-9，再加：规则按 `type`、必过检查按 `context` 排序再比；GitHub 上多出的规则类型要报；回应里没有 `bypass_actors` 时报“无法验证绕过名单”，以 2 退出，不当成空的。完整核对用 Owner 的令牌（LLD 第 8 节，API 第 4 节） | S-1、S-6 到 S-10 |
| astra-9 | P2 | 看板的 Auto-add 绕过了对陌生 Issue 的过滤 | 同 neon-2。Item closed、Item reopened 只作用于已经在看板上的卡，Auto-add 关掉以后陌生人的 Issue 进不来，也就动不了。**只做了一部分**：建议的“陌生账号新建、关闭、重开 Issue”的端到端测试没法做，Owner 没有第二个账号可用（GitHub 条款也限制一人一个免费个人账号），改由单元测试和 E-10 核对看板设置（TDD 第 6 节末尾） | B-9、B-16、E-10 |
| astra-10 | P2 | `workflow_run` 只校验纯数字的 PR 号，证明不了来源和目标一致 | 不再从 relay 转数据：只接路径是 relay、事件是 `pull_request` 或 `pull_request_review`、来源是本仓库的运行；PR 号取 GitHub 填的 `workflow_run.pull_requests`，为空时按 `head_sha` 查，必须正好一个本仓库分支的 PR；按 PR 现在的状态定列。关联的单要在本仓库、带派活单或数据需求的类型标签、作者是自己人（LLD 4.2，API 第 2 节） | B-10、B-14、B-15、B-20、G-24 |
| astra-11 | P2 | App 的权限超出用途；AC-4 证明不了安装范围 | 去掉 Issues 权限，同 neon-11。`--check` 核对只有一个安装、`repository_selection` 是 `selected`、能访问的只有本仓库、权限和预期一致；Webhook 由 Owner 在设置页核对（LLD 2.1，AC-4）。脚本只从干净的 `main` 副本运行，不用 PR 里的版本碰私钥（LLD 第 5 节）。**只做了一部分**：建 App 时 Contents 先给读写，因为必需审阅只算有写权限的审阅者；探针先降成只读测，只读够用就三个都降成只读，结果和依据记进 TDD | R-11、R-12、R-13、E-1 |
| astra-12 | P2 | 未登记的角色占着审阅位；合并提交一律跳过；分页有上限 | 还没登记的角色（现在是 Grok、DeepSeek）选审阅位时跳过，顺延到下一位（流程 6.3 第 3 步，LLD 第 3 节）。合并提交和普通提交一样认角色，不适用原稿的例外，没后缀就判失败。原稿的例外再收紧：PR 标题的后缀是作者角色，一定算写过代码。提交超过 250 条直接判失败，要求拆单；文件列表被截断就当它写过代码。AC-8 和 LLD 第 7 节写明：人选审阅位，检查只核对 | G-11、G-12、G-17、G-18、G-27 到 G-29 |
| astra-13 | P3 | `CONTRIBUTING.md` 还允许 squash | 同 neon-4 | 人工 |
| astra-14 | P3 | 文档检查脚本没覆盖 PR 模板里的旧说法 | 同 neon-12 | D-3 |
| astra-15 | P3 | 几处描述要统一 | Spec 第 6 节改成规则集只读，同 neon-10。ADR 0025 写明看板本身在 GitHub 上，`.github/board.yml` 只记同步任务要用的期望值。流程第 5 节写明契约单可以改检查这些文档的脚本（`tools/docs/`）。“当前 head 才算”由 `review-gate` 保证，写进 LLD 第 10 节的表和 ADR 0024 | 人工 |

## 第二轮复查

2026-12-25，`8747d52` 送两位复查，做法和第一轮一样：只读的临时副本，互不看对方的结果。两位的结论都是需修改（CR），原文逐字保存，也贴在了 PR #13 的评论里。

| 审阅方 | 第一轮意见的复查 | 新的 P1 | 新的 P2 | 新的 P3 | 原文 |
| --- | --- | --- | --- | --- | --- |
| Gemini（-neon），审阅方一 | 12 条里 11 条已解决，neon-7 部分解决 | 0 | 4 | 3 | [github-native-workflow-rereview-neon.md](../04-reviews/github-native-workflow-rereview-neon.md) |
| ChatGPT（-astra），审阅方二 | 15 条里 6 条已解决，9 条部分解决 | 3 | 7 | 2 | [github-native-workflow-rereview-astra.md](../04-reviews/github-native-workflow-rereview-astra.md) |

改之前核实的依据：

- [Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)：要把一个 App 选成必过检查的来源，这个 App 的安装要带 `statuses:write`，最近报过检查，并且对应规则集里已有的一项必过检查。astra-R2-02 成立。
- `pull_request_target` 从 2025-12-08 起总是跑默认分支上的工作流，环境也按默认分支判断（[changelog](https://github.blog/changelog/2025-11-07-actions-pull_request_target-and-environment-branch-protections-changes/)）；2026-12-02 起 GitHub 在公开仓库默认禁用它（[changelog](https://github.blog/changelog/2026-11-02-pull_request_target-blocked-by-default-december-2)）。所以没有换成它，理由写进 ADR 0026 的选项 1。
- GraphQL 的 `closingIssuesReferences` 和 `closedByPullRequestsReferences` 都有 `excludeUserLinked`，默认 `false`；后者还有 `includeClosedPrs`，默认 `false`。
- `GITHUB_TOKEN` 每个仓库每小时 1,000 次 REST 请求，`GET /rate_limit` 不占这个额度（[Rate limits for the REST API](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)）。`GITHUB_TOKEN` 产生的事件一般不再触发工作流，例外是 `workflow_dispatch`、`repository_dispatch` 和要人批准的几种 `pull_request` 事件（[Trigger a workflow](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow)）。

两位的意见没有互相冲突，全部采纳。有两处没照建议的写法做，用了能同时解决几条的办法，写在表里：neon-R2-2 建议按 PR 号或分支分组排队，改成了全量重算加一个固定的串行组；neon-R2-3 建议用 `pulls?state=all&head=` 补查关闭的 PR，全量核对以后不再从事件认 PR，用不上了。

改动最大的是四处：

1. **不信任何事件，每次全量重算**：`review-gate` 和 `board-sync` 不再从事件里认是哪个 PR、哪张卡，每次都按当前状态把所有打开着的 PR（看板是所有的卡）重算一遍，串行运行、排队的只留最新一个。触发多了 `issues` 事件、定时任务（审阅位检查每 30 分钟，看板每天）和手动运行。同一个 head 上的变化（撤销批准、改成要求修改、派活单升成高风险）都有了重算的入口；relay 被 PR 改坏、没跑、事件丢了，由定时重算补上。
2. **写明能保证什么**：结论只代表读取那一刻的状态，摘要写读取时间，作者合并前核对；改到工作流、`tools/github/`、角色表、看板或规则集配置的 PR 必须是高风险；一个提交同时是几个打开着的 PR 的 head 时判不过。
3. **gate App 加 Commit statuses 写，第二步先绑定来源**：新增绑定探针，选不到 `large-lunch-gate` 就不上第二步。
4. **探针拆成三次，角色 App 的 Contents 从只读开始**：9.1 测批准、9.2 绑定来源、9.3 按情况 A 或 B 的完整配置测审阅位检查和对话；决策表区分安装权限和正式令牌，正式令牌不带 Contents 写，去掉了 `--probe-contents-write`。

### Gemini（-neon），第二轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| neon-7（剩下的） | P2 | 见 neon-R2-2、neon-R2-4 | 同这两条 | 同这两条 |
| neon-R2-1 | P2 | `--check` 用限定本仓库的令牌读安装能访问的仓库，永远只看到本仓库 | `--check` 另换一个不带 `repositories`、只要 Metadata 只读的令牌，逐页读 `GET /installation/repositories`，`total_count` 必须是 1（LLD 2.1、第 5 节，API 第 1 节）。提交 Review 的令牌照旧限定本仓库 | R-12、R-12b、R-14 |
| neon-R2-2 | P2 | `pull_requests` 为空时 `concurrency` 拿不到 PR 号；写前只重读 head，拦不住同一 head 上的状态变化 | 不再按 PR 分组：每次运行全量重算所有打开着的 PR，job 上的 `concurrency` 固定一组、`cancel-in-progress: false`，同时只有一次在写，排队的只留最新一个，采纳了建议里的串行。写前复核 head、标签、Review 和关联单的风险，变了就重算（LLD 第 7 节）。E-11 改成同一 head 上的连续变化 | G-25、G-41、G-46、E-11 |
| neon-R2-3 | P2 | 看板同步缺 Issue 的 `id` 和从 Issue 反查 PR 的接口；`commits/{sha}/pulls` 查不到关闭没合并的 PR；“要求修改”按谁算没写 | 看板同步也改成全量核对（LLD 4.2）。读 Issue 的 GraphQL 带 `id`，经 `closedByPullRequestsReferences` 反查打开着的 PR 和它们的 Review（API 第 3 节）；不再从事件认 PR，`commits/{sha}/pulls` 不用了。“还没处理的要求修改”按每个受信任的审阅者各自的最新一条算，`commit_id` 还是当前 head 才算；几个 PR 关联同一张单时“开发中”优先 | B-19、B-23、B-25、B-31 |
| neon-R2-4 | P2 | relay 跑的是 PR 自己那一版，“改工作流合并前不生效”说过头了，同一 SHA 上旧的通过结果可能一直留着 | 改正说法：合并前不生效的是 `main` 上的 `review-gate.yml`、`board-sync.yml`、`review_gate.py` 和角色表；relay 跑 PR 自己那一版，PR 改它能让自己的事件不触发（LLD 第 7 节，ADR 0026）。加了手动运行和每 30 分钟的全量重算来补；改到工作流、`tools/github/`、角色表、看板和规则集配置的 PR，由检查强制要 `风险:高`（角色表的 `high_risk_paths`，流程 6.2） | G-36、G-37、E-14 |
| neon-R2-5 | P3 | gate App 要了用不上的读权限，换令牌没限定仓库；PR 关闭时怎么办没写 | gate App 去掉 Pull requests、Contents、Issues 只读；为了规则集能选它当来源，按 GitHub 文档加 Commit statuses 写（同 astra-R2-02）。写结果的令牌限定本仓库、只要 Checks 写（API 第 2 节）。全量重算只算打开着的 PR，关闭的不算、不写 | G-48、G-50 |
| neon-R2-6 | P3 | `issues` 的 demilestoned、unlabeled、reopened 没写规则，reopened 还和看板自带的 Item reopened 重叠 | 看板同步按当前状态定列：需求去掉里程碑回“需求池”，改了类型标签按新类型算，重开的按表重算；同步上线后连 Item reopened 一起关掉（LLD 4.1、4.2） | B-27、B-28、B-29、E-10 |
| neon-R2-7 | P3 | “干净的 `main` 副本”在 LLD 和 TDD 里说法不一 | 统一为先 `git fetch origin main`，`HEAD` 和 `origin/main` 是同一个提交，`git status --porcelain --untracked-files=all` 没有输出（LLD 第 5 节） | R-11 |

### ChatGPT（-astra），第二轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| astra-R2-01 | P1 | 同一个 head 上没有可靠的失效和重算：relay 由 PR 控制，派活单升级风险也没有重算入口 | 同 neon-R2-2、neon-R2-4：每次全量重算、串行运行；`review-gate.yml` 另接 `issues` 的 labeled、unlabeled，派活单改风险会触发重算；relay 改坏、没跑、被取消、事件没送到，由每 30 分钟的全量重算和手动运行补上。写明能保证什么：结论只代表读取时的状态，摘要写读取时间；有事件的改动一般一两分钟内、没有事件的等定时重算；作者合并前核对读取时间（流程 6.3 第 9 步、PR 模板）。读失败判不过；写失败时旧结果留着、运行标成失败、下一次重试。`GITHUB_TOKEN` 的递归限制写进 LLD 第 7 节，本仓库的工作流不用它改标签和 Review。评估过 `pull_request_target` 和接 Webhook 的 App 服务（ADR 0026 选项 1、3），都没选 | G-41 到 G-46、E-11、E-13、E-14 |
| astra-R2-02 | P1 | gate App 只有 Checks 写，按 GitHub 文档选不成必过检查的来源 | 核实成立。gate App 加 Commit statuses 写，只为满足这个前提，不调用 statuses 接口；运行时的令牌仍只要 Checks 写（LLD 2.2，API 第 2 节）。新增绑定探针（LLD 9.2）：先让 gate App 报一次成功的检查，七天内把 `review-gate` 加进必过检查、选来源，记下权限、check run、来源列表和读回来的 `integration_id`；选不到就不上第二步，不改成“任何来源”（LLD 第 6 节）。同名、不同来源的检查不算数，在 9.2 第 5 步实测 | E-12、S-11 |
| astra-R2-03 | P1 | 每个 head 只有一个检查，分不开共享同一个提交的几个 PR | 一个提交同时是几个打开着的 PR（含 fork 来的）的 head 时，这个提交上判不过，不替其中任何一个算（LLD 第 7 节）。全量重算每次都从全部打开着的 PR 分组，不再分事件里给没给 PR 号，两条路径的问题一起没了；写结果的只有串行的那一次运行 | G-39、G-40 |
| astra-R2-04 | P2 | GraphQL `first: 20` 会截断；`closingIssuesReferences` 默认包含手动关联；派活单的风险标签异常没写 | 两层都带 `pageInfo`，还有下一页或者回应里有 `errors`，就判不过（API 第 2 节）。手动关联的单合并时也会被关掉，不算它就能绕过派活单的风险，所以明确都算，`excludeUserLinked` 用默认的 `false`；GitHub 认的关闭关键字都算。派活单自己也必须正好带一个风险标签，缺了或两个都有判不过（LLD 第 7 节第 2 步） | G-32 到 G-35 |
| astra-R2-05 | P2 | 同一 head 上的并发策略做不到 E-11 | 同 neon-R2-2。写前复核完整的状态；读失败、取消、写失败分别怎么处理写进 LLD 第 7 节；E-11 改成同一 head 上的连续变化，head 变化由 E-6、G-25 覆盖 | G-25、G-41 到 G-43、E-6、E-11 |
| astra-R2-06 | P2 | `--check` 预先缩小了仓库范围 | 同 neon-R2-1；R-12 加上“一个安装、`selected`、实际选了两个仓库”的 fixture。gate App 由每次运行开头的同样核对覆盖 | R-12、R-12b、R-14、G-45 |
| astra-R2-07 | P2 | Contents 的最小权限和正式令牌的决定有冲突 | 角色 App 从 Contents 只读开始，先在 neon 一个 App 上测，不算再改读写；决策表分开写 App 的安装权限和正式令牌（LLD 9.1）。正式令牌任何时候都只带 Pull requests 写，“只有带 Contents 写的令牌才算数”这条路去掉了，`--probe-contents-write` 也去掉；读写也不算就走情况 B，neon 改回只读。API、HLD、ADR 0024 和 `CONTRIBUTING.md` 同步 | E-1、R-14 |
| astra-R2-08 | P2 | 第二次探针验证不了情况 B | 探针拆成三次（LLD 9.1 到 9.3）。9.3 开始前把临时规则集改成对应情况的完整配置：批准数、对话解决、指定来源的 `review-gate`；用新的探针 PR，从没有有效批准开始；风险标签用一次请求整个替换，单独验证一个批准在风险升级后失效、第二个批准后恢复；单独验证一条没解决的对话。E-11、E-12 和绑定的结果在删临时规则集之前写进 TDD（9.4）。情况 B 下对话要求不生效，就不上第二步，另开单让 `review-gate` 查 `reviewThreads` | E-5、E-7、E-11、E-12 |
| astra-R2-09 | P2 | 看板同步缺 Issue 的 node ID 和反查 PR 的接口 | 同 neon-R2-3。用 `closedByPullRequestsReferences`（`includeClosedPrs: false`，带 `pageInfo`）；几个打开着的 PR 时“开发中”优先；关闭的 Issue 只会在“已完成”，旧事件挪不回去；B-19 的 fixture 用这个接口的回应 | B-19、B-25、B-26、B-30、B-31 |
| astra-R2-10 | P2 | 方案原稿的例外只按路径判断 | 只在契约单上适用：PR 关联了本仓库里、自己人开的、带新标签 `契约单` 的派活单。被排除的提交还要不是合并提交、不是作者角色、文件逐页读全（最多 3,000 个）、全部落在 `draft_paths` 里而且都是新增的。确认不了就算写过代码（LLD 第 7 节第 1 步，角色表的 `contract_label`） | G-8、G-9、G-18、G-30、G-31 |
| astra-R2-11 | P3 | 第 11 节第 4 条和第 5 节对契约单的范围说法不一；第 5 节漏了 TDD；Owner 能不能直接改 `main` 说法不一 | 第 4 条补上“和检查这些文档的脚本（`tools/docs/`）”，在第 11 节开头写明这是本节点补的、待 Owner 验收时确认；第 5 节补上 TDD。Owner 的说法统一为：能编辑或停用规则集；规则集是 Active、绕过名单为空时，Owner 的推送和合并也照样受约束（HLD 第 5 节、LLD 第 7 节、ADR 0026）。另一条：比对脚本有没有核对到绕过名单，以回应里有没有 `bypass_actors` 为准，不按令牌是谁的认定（LLD 第 8 节） | S-9；人工 |
| astra-R2-12 | P3 | 权限边界和看板准入的负向验收 | E-8 加上本仓库分支的 PR、叫 `main` 的 tag、`main` 上的各种触发方式，核对日志和产物里没有占位值，并记下环境限制不了工作流文件。fork 来的 PR 和陌生账号的端到端测试记为“未执行”（TDD 第 6 节末尾、AC-2）。关 Auto-add 之前清掉过渡期进来的陌生人卡，E-10 核对 | E-8、E-10 |

另外改了一处自己的疏漏：`b8f0d14` 存第二轮原文时，没发现 Gemini 的原文里有一个按仓库根目录写的链接（`docs/adr/0026-…`），文档检查脚本的链接检查因此报错。原文要逐字保存，不改；改成让检查脚本对 `docs/04-reviews/` 下的文件，按所在目录找不到链接时再按仓库根目录找（TDD D-5）。

## 第三轮复查

2026-12-27，`33c774c` 送两位复查，做法和前两轮一样：只读的临时副本，互不看对方的结果。两位的结论都是需修改（CR），原文逐字保存，也贴在了 PR #13 的评论里。

| 审阅方 | 第二轮意见的复查 | 新的 P1 | 新的 P2 | 新的 P3 | 原文 |
| --- | --- | --- | --- | --- | --- |
| Gemini（-neon），审阅方一 | neon-7 剩下的和 R2-1 到 R2-7，8 条全部已解决 | 0 | 2 | 4 | [github-native-workflow-rereview2-neon.md](../04-reviews/github-native-workflow-rereview2-neon.md) |
| ChatGPT（-astra），审阅方二 | 12 条里 6 条已解决，6 条部分解决，并进第三轮的编号 | 2 | 6 | 1 | [github-native-workflow-rereview2-astra.md](../04-reviews/github-native-workflow-rereview2-astra.md) |

改之前核实的依据：

- [Control the concurrency of workflows and jobs](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)：组名在整个仓库里通用、不分大小写；新来的排队运行顶掉原来排队的那个；`cancel-in-progress: true` 不管是哪个工作流的，同组正在跑的都取消。astra-R3-03 成立。job 上的 `if` 跳过的运行会不会顶掉排队中的那次，文档没有写，留给 E-17 实测（Gemini 在平台核对表里也提了）。
- [Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)：定时任务在高峰时会晚到，排队的任务可能被丢掉；公开仓库 60 天没有动静，定时任务会被停掉。
- [Re-running workflows and jobs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)：Re-run 沿用原来那次事件的 `GITHUB_SHA` 和 `GITHUB_REF`，跑的不是 `main` 上最新的程序。
- [Rate limits and query limits for the GraphQL API](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api)：`GITHUB_TOKEN` 的 GraphQL 每个仓库每小时 1,000 点，和 REST 的 1,000 次分开算，每个查询至少 1 点；回应头和 `rateLimit` 都能看剩下多少。neon-R3-4、astra-R3-04 成立。
- [Get a commit](https://docs.github.com/en/rest/commits/commits#get-a-commit)：超过 300 个文件分页，最多 3,000 个，回应里没有文件总数，`stats` 是行数。neon-R3-2 成立。
- [Troubleshooting required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks)：必过检查要在最近七天内成功过；测试合并提交上有 status 时认测试合并提交，否则认 head；同名的检查和 commit status 都要通过；以前的提交上的检查不算。E-3、E-12 按这几条设计。
- [GraphQL Actor](https://docs.github.com/en/graphql/reference/users#actor)：Review 的 `author` 是 `Actor`，`User` 和 `Bot` 等都实现它；`Bot` 有 `login` 和 `databaseId`。astra-R3-08 成立。
- [Relative links](https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax#relative-links)：GitHub 按文件所在目录解析相对链接，以 `/` 开头的按仓库根目录解析。neon-R3-5、astra-R3-09 成立。

两位的意见没有互相冲突，全部采纳。有几处没照建议的写法做，写在表里：astra-R3-07 建议由 Owner 确认原稿的提交 SHA，改成登记 blob SHA（rebase 不变），并按建议里给的第二条路保留人工核对；astra-R3-01 建议 `external_id` 带上仓库，检查本来就只在本仓库，没有另写；astra-R3-03 要的“连续取消、长时间没重算”的处置，写成作者合并前核对时的停止条件（LLD 7.7 第 5 步），不另做自动检测；neon-R3-5 建议只在兜底时拦住逃出仓库的路径，改成所有链接都拦。

改动最大的是五处：

1. **判定输入写全，写前复核同样的范围**（LLD 7.2、7.3）：新增判定输入表；写之前把 PR 列表、PR、文件、提交、Review 和关联的单再读一遍，PR 列表变了就重新分组，别的变了就重算，最多三轮。
2. **同一个提交先后给不同的 PR 用**（7.3、7.5）：结果的 `external_id` 写明 PR、目标分支、head 和读取时间；关闭了没合进 `main` 的 PR 和 fork 来的 PR 留下的通过改成不过；结果属于别的 PR 的当成没有，先算。
3. **分开写机器保证的和不保证的，加合并前核对**（7.6、7.7）：不保证实时、准时、一定跑得起来和按 PR 隔开；作者合并前核对结果属于这个 PR、读取时间晚于最后一次改动，拿不准就对 `main` 手动运行，不用 Re-run，运行没成功就不合并。
4. **额度分开、分批**（7.3）：REST、GraphQL 和 gate App 分开看，按上次读取时间分批算，没算到的不留通过；列不全打开着的 PR 时什么都不写。
5. **身份按编号认，原稿按登记认，探针换干净的基线**（第 3 节、7.4、第 9 节）：角色表记机器人账号和 Owner 的编号；原稿例外只认契约单上登记过路径和 blob SHA 的；第二次探针起从带审阅位检查的 `main` 重新推 base 和 head，来源绑定单独测，新增第四次测旧结果和并发组。

### Gemini（-neon），第三轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| neon-R3-1 | P2 | 9.2 沿用 9.1 从旧 `main` 推出的 base，P2 会带上审阅位检查单的 `-neon` 提交和高风险路径；9.2 没去掉 9.1 的批准数；9.3 里 E-9 改了 `review_gate.py` 又接着测 E-11 | 9.2 从已经带着审阅位检查的 `main` 重新推出 `probe/gate-base-opus` 和 head，head 上加一条只新增 `docs/probe/` 文件的 `-opus` 占位提交，T 改指新的 base，只要求走 PR、批准数为 0，再加 `review-gate`；9.3 用新的 P3 测 E-5 到 E-7、E-11，E-9 和 E-14 各开 P4、P5。每个探针 PR 开始前记下 base、head、改动的路径、提交角色、有效 Review 和风险标签（LLD 第 9 节开头、9.2、9.3） | E-5、E-9、E-12、E-14 |
| neon-R3-2 | P2 | `GET /commits/{sha}` 没有文件总数，最多 3,000 个，“超过 3,000 个”永远不会出现 | 核实成立。改成读到 3,000 个就算读不全，哪怕没有下一页；PR 的 `changed_files` 才有总数，G-37 照旧按超过 3,000 判（LLD 7.4，API 第 2 节） | G-18、G-37 |
| neon-R3-3 | P3 | `high_risk_paths` 没核对重命名前的路径 | `filename` 和 `previous_filename` 有一个在里面就算改到；读到的文件比 `changed_files` 少也按改到算（LLD 7.4 第 2 步，API 第 2 节） | G-51、G-52 |
| neon-R3-4 | P3 | 启动核对没比 gate App 的安装权限，和 AC-4 对不上；额度只看 REST | 启动核对加上权限正好是 Checks 写、Commit statuses 写、Metadata 只读；`GET /rate_limit` 同时看 `core` 和 `graphql`，两份额度分开设线（LLD 7.3 第 1、6 步，API 第 2 节，AC-4） | G-45、G-72 |
| neon-R3-5 | P3 | 审阅目录的兜底让人以为链接在 GitHub 上能点；路径能逃出仓库 | 兜底只在 `docs/04-reviews/`、不以 `./`、`../`、`/` 开头、第一段是仓库顶层目录时用，命中时打印一行不挡的提示；以 `/` 开头的按仓库根目录解析；所有链接解析到仓库外面都报 `outside repository`（文档检查脚本） | D-5 到 D-10 |
| neon-R3-6 | P3 | 合并前核对只列了推送、Review 和标签，漏了侧栏关联派活单 | 新增 LLD 7.7：读取开始时间晚于 PR 和每张派活单的最后一次改动，看 `updated_at` 或网页时间线；侧栏关联会不会留下痕迹由 E-18 实测，拿不准就手动运行。流程 6.3 第 9 步、`CONTRIBUTING.md`、PR 模板和 Agent 规则都改成引用 7.7 | E-18 |

### ChatGPT（-astra），第三轮

第二轮部分解决的 6 条（R2-01、R2-02、R2-03、R2-05、R2-08、R2-10），由第三轮合并后的编号覆盖，按下表处理。

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| astra-R3-01 | P1 | 同一个 SHA 先后给不同的 PR 用，旧 PR 留下的通过会被采信；运行中 head 变了没有重新分组 | 每个结果的 `external_id` 写 `pr`、`base`、`head` 和读取开始时间，摘要写同样的内容。每次运行读最近 7 天更新过的关闭了的 PR：没合进 `main`、head 也不是打开着的 PR 的 head 的，本 App 留下的通过改成不过；fork 来的 PR 的 head 上的通过也改成不过；结果属于别的 PR 的当成没有，先算；写前复核连同 PR 列表一起读，变了就重新分组（LLD 7.3、7.5）。合并前核对结果的 PR 编号、目标分支和 head（7.7 第 1 步）。写明 `external_id` 只帮人和程序认，做不到按 PR 隔开（7.6） | G-25、G-63 到 G-66、G-69、E-15 |
| astra-R3-02 | P1 | 写前复核和合并前核对都没覆盖全部判定输入；给不出同一时刻的快照；手动运行失败以后怎么办没写 | 新增 LLD 7.2 判定输入表，第一次读和写前复核用同样的范围（候选原稿提交的文件不重读：同一个 SHA 的提交不会变），最多三轮。摘要写全 7.5 列的内容，含程序版本和读取区间。新增 7.7：结果属于这个 PR，读取开始时间晚于 PR 和每张派活单的最后一次改动；拿不准对 `main` 手动运行，失败、取消、超时、结果没更新就不合并，交给 Owner。7.6 分开写机器保证的和不保证的，写明没有快照、发现不了改了又改回去；Spec、AC-9、AC-15 和 ADR 0026 不再承诺实时 | G-49、G-70、G-71、G-74、E-13、E-18 |
| astra-R3-03 | P2 | 固定的并发组会被别的工作流顶掉；定时任务会晚到、被丢掉 | 核实成立。7.6 写明组名全仓库通用、不分大小写，PR 自己那一版的工作流用同样的组名，能顶掉排队中的、取消正在跑的检查；这只影响结果多快更新，写不出错误的通过。本仓库别的工作流不能用这两个组名，改工作流的 PR 由两位审阅方核对。定时任务写成尽力而为。流程 6.4、ADR 0026 和 AC-9 里“只能让自己的事件晚一点被重算”改成“只能让结果更新得慢”。人工补偿用 **Run workflow**，不用 Re-run；程序版本写进摘要 | E-16、E-17 |
| astra-R3-04 | P2 | 预算估算偏小、只看 REST；按所有 PR 一起判失败会一直不可用；列不全 PR 时不知道该写哪些失败；看板超限的单永远补不上 | REST、GraphQL 和 gate App 三份额度分开看，写明一个 PR 大约 9 次 REST、2 点 GraphQL，以及分页和原稿提交的额外成本（LLD 7.3 第 6 步）。fork 来的、共享 SHA 的不细算。按上次读取时间从早到晚分批，额度线以下不再开始新的 PR，没算到的通过改成带 `state=pending` 的不过，下一次先算（第 4、7 步）。打开着的 PR 列不全，这次运行什么都不写、标成失败，作者按 7.7 不合并。看板对超过上限的单接着翻页读完，翻完还读不全才跳过并列出（LLD 4.2，API 第 3 节） | G-44、G-67、G-68、G-72、G-73、B-30、B-35 |
| astra-R3-05 | P2 | 第二次探针的 base 可能带上审阅位检查单 | 同 neon-R3-1 | 同 neon-R3-1 |
| astra-R3-06 | P2 | 来源的负向验证混了批准数、新的 head 和风险；E-13 缺初始条件；E-3 缺回退 | 9.2 的 T 只要求走 PR、批准数为 0；同名检查由 base 上的探针工作流产生，不在 PR 的改动里，不改 head 和风险。三组对照：gate App 通过、同名检查成功，放行；gate App 不过、同名检查成功，挡住；gate App 没有结果（停用工作流、推占位提交）、同名检查成功，挡住，再加一个用户报的同名 commit status 也挡住。撤销批准由 Owner 在网页上做，不用“要求修改”。E-13 写明初始条件；E-3 记下合并框认的是 head 还是测试合并提交上的检查，满足不了就改回第一步（LLD 第 6 节） | E-3、E-12、E-13 |
| astra-R3-07 | P2 | 原稿例外确认不了是 Owner 拍板的那几份；关联几张派活单时认不出契约单；读到 3,000 个文件证明不了读全 | Claude 在 Owner 拍板、开契约单时，把三份原稿逐行登记在派活单正文的「已拍板的原稿」里：后缀、路径、blob SHA。例外要求正好关联一张契约单，文件都是新增的，文件名后缀和提交的角色一致，路径和 blob SHA 都登记过；读到 3,000 个文件、登记格式不对都不适用。登记由 Claude 用 Owner 的账号写，GitHub 分不出是谁写的，所以按建议里的第二条路保留人工核对：审阅方对照拍板记录核对摘要里列出的例外并写进结论，作者合并前确认（LLD 7.4、7.7，流程第 4、5 节和 6.3 第 3 步，AC-8，PR 模板）。原稿作者推送前压成一条只新增文件的提交 | G-8、G-18、G-53 到 G-58、G-74 |
| astra-R3-08 | P2 | GraphQL 只按 login 认身份 | 角色表记 `app_id`、`bot_id` 和 `owner.id`；安装编号不记，运行时核对只有一个。REST 要 `type` 是 `Bot`、`id` 等于 `bot_id`、`login` 是 `<app>[bot]`；GraphQL 要 `__typename` 是 `Bot`、`databaseId` 等于 `bot_id`、`login` 是 `<app>`；Owner 是 `User`，编号对上。任何一项对不上、作者是空的、编号没填都不算，App 改名的在摘要里提示更新角色表（LLD 第 3 节；API 第 3 节的查询带上 `__typename` 和 `databaseId`）。比对脚本核对这些编号；9.1 录下真实回应 | G-59 到 G-62、B-32、B-34、S-12、E-1 |
| astra-R3-09 | P3 | 审阅目录的兜底范围偏宽；以 `/` 开头的链接没按 GitHub 的规则解析 | 同 neon-R3-5 | D-5 到 D-10 |

## 第四轮复查

2026-12-27，`9c09f73` 送两位复查，做法和前三轮一样：只读的临时副本，互不看对方的结果。两位的结论都是需修改（CR），原文逐字保存，也贴在了 PR #13 的评论里。

| 审阅方 | 第三轮意见的复查 | 新的 P1 | 新的 P2 | 新的 P3 | 原文 |
| --- | --- | --- | --- | --- | --- |
| Gemini（-neon），审阅方一 | R3-1 到 R3-6，6 条全部已解决 | 0 | 2 | 3 | [github-native-workflow-rereview3-neon.md](../04-reviews/github-native-workflow-rereview3-neon.md) |
| ChatGPT（-astra），审阅方二 | 9 条里 5 条已解决，4 条部分解决，并进第四轮的编号 | 1 | 6 | 2 | [github-native-workflow-rereview3-astra.md](../04-reviews/github-native-workflow-rereview3-astra.md) |

改之前核实的依据：

- [REST API endpoints for GitHub Apps](https://docs.github.com/en/rest/apps/apps#get-an-app)：`GET /apps/{app_slug}` 只在读公开资源时可以不带令牌，回应码列了 `403` 和 `404`，没写私有 App 用什么令牌读得到。neon-R4-1 成立。
- [Linking a pull request to an issue](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue)：关闭关键字是 close、closes、closed、fix、fixes、fixed、resolve、resolves、resolved，可以带冒号、可以大写；写在提交信息里的，提交合进默认分支时会关掉那张单，包含这条提交的 PR 却不会列成关联的 PR。astra-R4-07 成立。
- [Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request)：`pull_request` 的 `GITHUB_SHA` 是测试合并提交，不是 PR 的 head；gate App 的结果写在 head 上。astra-R4-05 成立。
- [REST API endpoints for check runs](https://docs.github.com/en/rest/checks/runs)：`external_id` 只说是“集成方系统里的引用”，没写长度上限；`output.summary` 最多 65,535 个字符。所以 `external_id` 的 255 个字符是检查程序自己定的上限，不说成 GitHub 的（LLD 7.5）。
- [Rate limits for the REST API](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)：`GITHUB_TOKEN` 每个仓库每小时 1,000 次，App 的安装令牌至少 5,000 次；主额度用完回 `403` 或 `429`，`x-ratelimit-remaining` 是 0；次级限流也回 `403` 或 `429`，有 `retry-after` 要等够秒数，限流时接着请求可能被封；`GET /rate_limit` 不占主额度，但算次级限流。astra-R4-04 成立。

两位的意见没有互相冲突，全部采纳。有几处没照建议的写法做，写在表里：astra-R4-07 给了两条路，选了第一条（只认 PR 正文和侧栏的关联），而且 PR 正文和提交信息写同一张单的也判不过，不按建议的“保持一致、不重复计数”，规则只有一条，不用比对两边是不是同一张；astra-R4-01 建议比较相关文件的 blob SHA，改成比较 `main` 的提交：`main` 变了只要求再手动运行一次，不用重新批准；astra-R4-02 建议确认结果由作者那次手动运行写出，改成要求读取时间晚于那次运行的创建时间、`main` 是现在的提交，同组后来的运行写的结果同样新，也认；astra-R4-04 要求看板保存进度或者轮转，改成停下的运行标成失败，下一次从头全量核对，额度每小时恢复，恢复后的第一次运行读得完；neon-R4-5 建议两个探针工作流用两种 PR 事件分开，改成不开 PR，两个分支各自只接推送。

改动最大的是五处：

1. **合并前每次都重算，用脚本核对**（LLD 7.7，API 第 5 节，TDD 1.3）：作者对 `main` 手动运行一次 `review-gate`，`pr` 填这个 PR；跑完用只读的 `tools/github/merge_check.py` 核对运行、结果的归属、`main` 的版本、同一个提交上别的 PR 和排队中的运行。输出“可以合并”才合；过期和没跑上的重来次数有上限，其余交给 Owner。
2. **结果带上版本，旧的运行不写**（7.3 第 1、5 步，7.5）：`external_id` 加上 `main` 和 `run`，读取时间取 GitHub 回应的 `Date` 头；运行开头和每次写前核对 `main` 还是 `GITHUB_SHA`，不是就什么都不写。
3. **读不全和作废写清楚**（7.3、7.4、7.5、7.6）：GitHub 本身的上限各有固定的处理，意外读不全是读失败；摘要分完整判定和其余几种，没读的写“未读取”；作废要哪些条件都满足才做得到，做不到的旧通过合并前核对不认。
4. **三份额度各有停止线**（7.3 第 4、6、7 步，4.2）：gate App 开头要够“要读的 head 数加 100”，每个 PR 读完 `pulls/{n}` 按最坏的用量估，排序分三档；看板同步给审阅位检查留 200 点 GraphQL。
5. **提交信息里不写关闭关键字**（7.4 第 2 步）：合并时关掉哪张单只以 PR 正文和侧栏为准，流程、`CONTRIBUTING.md`、PR 模板和 Agent 规则都写明了。

### Gemini（-neon），第四轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| neon-R4-1 | P2 | 比对脚本对四个私有 App 调 `GET /apps/{slug}`，写成“公开信息”，读不到时没有兜底；审阅位检查开头没用 JWT 核对 gate App 的编号 | 核实成立。API 第 4 节去掉“公开信息”，写明四个 App 都不公开，比对脚本的令牌能不能读到，在设置单上实测（E-2）；`GET /apps/{slug}`、`GET /users/{slug}[bot]` 返回 `403`、`404` 报“无法验证”，以 2 退出，不当成一致也不报差异（LLD 第 8 节）。审阅位检查开头用 JWT 读 `GET /app`，`id` 要等于角色表的 `gate_app.app_id` 和环境变量 `GATE_APP_ID`（LLD 7.3 第 1 步，API 第 2 节，AC-4） | G-45、S-12、S-13、E-2 |
| neon-R4-2 | P2 | 看板的第二个 GraphQL 查询漏了 `reviews`，第 21 个以后的 PR 上的“要求修改”读不到 | 第二个查询的 `nodes` 带上和第一个查询一样的 `reviews`；某个 PR 的 Review 还有更早的一页，用第三个查询接着读（API 第 3 节） | B-30 |
| neon-R4-3 | P3 | 原稿登记没写空行和 `_No response_` 怎么读；空提交会让“每个文件都是新增的”空着也成立 | 跳过空行和 `_No response_`，其余每一行都要合格式，至少一行、最多三行；候选原稿提交至少改了一个文件（LLD 7.4 第 1 步） | G-57、G-79 |
| neon-R4-4 | P3 | 只改了目标分支的 PR 不会先算；几个 PR 共用一个 SHA 时 `external_id` 怎么写没说 | 第 4 步第 2 档改成 `external_id` 里的 `pr` 或 `base` 对不上（LLD 7.3）；共用的写 `state=shared`，`pr` 和 `base` 写 `-`（7.5） | G-39、G-65 |
| neon-R4-5 | P3 | E-17 的两个探针工作流用同一种事件触发，会一起被叫醒；占组的探针没改回 `cancel-in-progress: false` | 9.4 第 3、4 步不开 PR：占组的探针在 `probe/holder-opus` 上、同名工作流在 `probe/same-name-opus` 上，都只接推到自己分支的 `push`，PR 的事件和 relay 都叫不醒它们；第 4 步开始前，占组的探针先改回 `cancel-in-progress: false`（LLD 9.4） | E-16、E-17 |

### ChatGPT（-astra），第四轮

第三轮部分解决的 4 条（R3-01、R3-02、R3-04、R3-06），由第四轮的编号覆盖，按下表处理。

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| astra-R4-01 | P1 | 合并前核对查不到：别的 PR（含 fork）后来用上同一个 SHA，`main` 上的角色表或程序变了，旧版本的运行写了结果 | 合并前不再翻时间线判断，每次都对 `main` 手动运行一次，再跑只读的 `merge_check.py`：运行是对 `main` 的手动运行且成功，没有运行在排队或在跑；head 上 gate App 写的通过属于这个 PR 现在的目标分支和 head；`read` 晚于这次运行的创建时间，`main` 是现在的提交；打开着的 PR（含 fork）里没有别的 PR 用同一个提交（LLD 7.7，API 第 5 节）。`external_id` 加上 `main` 和 `run`（7.5）；运行开头和每次写前核对 `main`，旧的运行不写结果（7.3 第 1、5 步）。“新的 head 上还没有检查”改成有条件的说法（7.3 末尾）。比较的是 `main` 的提交，不是相关文件的 blob SHA：`main` 变了只要求再手动运行一次，不用重新批准 | M-1 到 M-11、M-13 到 M-15、G-80 |
| astra-R4-02 | P2 | 侧栏关联在时间线上看不出来时，7.7 会一直手动重算下去 | 去掉翻时间线这一步，每次都走同一条路：手动运行、脚本核对、输出“可以合并”就合。还有运行在排队，等它们跑完再跑一次脚本；过期的回到手动运行，最多再来两次；被后来的运行顶掉的回到手动运行，连着两次就不合并；失败的看原因，`main` 已更新的再来，其余不合并，交给 Owner（LLD 7.7 第 3、5 步）。手动运行可以填 `pr`，这个 PR 排在最前面算（7.3 第 4 步）。E-18 改成照 7.7 走 | M-4 到 M-8、G-81、E-18 |
| astra-R4-03 | P2 | 读不全时 7.3 和 7.4 给的结论不一样；所有摘要都要写没读过的输入；作废旧通过的保证说过了头 | 读不全分两种：GitHub 本身的上限各有固定的处理（改动超过 3,000 个文件按改到了高风险路径算，只替这一项判断；提交超过 250 条判不过；候选原稿提交读到 3,000 个文件当它写过代码）；意外读不全（还有下一页却读不到，`changed_files` 不到 3,000、读到的却比它少）是读失败，判不过（LLD 7.3 第 8 步、7.4 第 2 步、7.6）。摘要分完整判定和其余几种（`pending`、`void`、`shared`、`error`），没读的写“未读取”（7.5）。7.6 写明作废要哪些条件都满足：关闭超过 7 天的、写失败的、安装少了 Checks 写的、运行被取消的，会留下旧的通过，合并前核对不认。AC-8、AC-15、HLD 和 ADR 0026 同步 | G-37、G-49、G-52、G-83、G-85、G-86、M-5、M-6 |
| astra-R4-04 | P2 | gate App 的额度没有停止线；每个 PR 的成本随打开着的 PR 变多而涨；下一次能不能接着算没定 | gate App 开头要够“要读的 head 数加 100”，不够就什么都不写、运行标成失败；算到一半剩下不到 100 就停，留下的写“没算到”。每个 PR 读完 `pulls/{n}` 以后，按文件数和提交数估三轮最多要多少 REST（含复核时重读的 PR 列表和 `main`），剩下的减去 200 不够就停。排序分三档，同一档按 PR 编号：手动运行指定的 PR；没有结果的、结果不是给它和它现在的目标分支算的、`state=pending` 的、读现有结果报错的；其余按上次读取的时间从早到晚（LLD 7.3 第 4、6、7 步）。读 fork 来的和关闭了的 PR 的现有结果报错，不当成没有结果；碰上额度用完不算读失败，当没算到；写结果碰上次级限流不重试，后面的不再写。看板同步在 GraphQL 剩下不到 200 点时停，留给审阅位检查，不保存进度，下一次从头全量核对（LLD 4.2） | G-44、G-72、G-73、G-82 到 G-84、G-88、B-35 |
| astra-R4-05 | P2 | E-12 没证明同名检查和 gate App 的检查挂在同一个提交上 | 核实成立。同名检查改由推到 `probe/gate-head-opus` 的 `push` 产生，不用 `pull_request`。对照前先读两个检查的 `head_sha`、App ID、check run 编号和结论，和 PR 的 head、测试合并提交比对；`head_sha` 不都是 head，记为“无法判定”，第二步不上。每组对照开始前再确认一次；同名检查和同名 commit status 分开记；任何一组不符或者前提确认不了，按 9.5 收尾（LLD 9.2） | E-12 |
| astra-R4-06 | P2 | E-3 要作者批准自己的改动；E-9 只看合并框；E-16、E-17 的前置状态不稳；E-18 的初始状态和 E-13 不一样；收尾顺序没写 | E-3 从没有有效批准开始，由审阅方补够，作者不批准自己的改动（作者的批准不算数，由 G-2 和探针上的 E-5 覆盖）。E-9 固定 P4 是 `风险:高`、提交都是 `-opus` 的、没有 Review，直接看 gate App 写的结论、原因和 `main`。E-16、E-17 不开 PR，记下每个运行的编号、事件、创建、开始和结束的时间、结论，避开每小时 7 分和 37 分的定时任务，`schedule` 触发的不算进结果。E-18 用 E-13 的初始状态，按 7.7 核对。新增 9.5：正常做完、中途停下、出了意外都按同一个顺序收尾，先恢复 `review-gate`（LLD 9.3 到 9.5，TDD 第 6 节） | E-3、E-5、E-9、E-16 到 E-18 |
| astra-R4-07 | P2 | 提交信息里的关闭关键字会在合并时关掉 PR 没关联的单，绕过风险核对 | 核实成立。选了第一条路：合并时关掉哪张单只以 PR 正文和侧栏的关联为准；某条提交的完整信息里，关闭关键字（不分大小写，可以带冒号）紧跟一个单号（`#12`、`GH-12`、`owner/repo#12` 或 Issue 的网址），判不过，摘要列出是哪条提交（LLD 7.4 第 2 步）。和 PR 正文写同一张单的也判不过（和建议不同，见上）。`see #12`、`refs #12` 和标题 `fix: handle the #12 …` 不算。流程 6.3 第 2 步、`CONTRIBUTING.md`、PR 模板和 Agent 规则写明关闭关键字只写在 PR 正文里；ADR 0025、AC-8 同步 | G-75 到 G-78 |
| astra-R4-08 | P3 | 原稿登记的数量、重复和登记改了以后的重新确认 | 至少一行、最多三行，同一个路径只能出现一次（不能登记两次，也不能登记给两个角色），有一条不满足，整张单都不适用。审阅方在结论里列出核对过的提交、路径和 blob SHA；批准以后登记改了、适用的例外跟着变了，要重新核对，核对完之前不合并（LLD 7.4 第 1 步、7.7 第 1 步，流程第 5 节和 6.3 第 3 步，PR 模板，ADR 0025）。核对脚本把摘要里的例外逐条打印出来 | G-57、G-74、M-12 |
| astra-R4-09 | P3 | 看板读标签没要 `endCursor`；第二个查询读回来的 PR 没有 Review | 标签的 `pageInfo` 带上 `endCursor`，新增第四个查询接着读标签；第二个查询带上 `reviews`（同 neon-R4-2）。B-30 加上只有第 21 个 PR 有“要求修改”的用例，新增 B-36 测排在第 51 个以后的类型标签（API 第 3 节） | B-30、B-36 |

## 第五轮复查

2026-12-27，`325db4e` 送两位复查，做法和前四轮一样：只读的临时副本，互不看对方的结果。Gemini 批准，ChatGPT 需修改（CR）。原文逐字保存，也贴在了 PR #13 的评论里。

| 审阅方 | 第四轮意见的复查 | 新的 P1 | 新的 P2 | 新的 P3 | 原文 |
| --- | --- | --- | --- | --- | --- |
| Gemini（-neon），审阅方一，批准 | R4-1 到 R4-5，5 条全部已解决 | 0 | 0 | 3 | [github-native-workflow-rereview4-neon.md](../04-reviews/github-native-workflow-rereview4-neon.md) |
| ChatGPT（-astra），审阅方二，需修改 | 9 条里 4 条已解决，5 条部分解决，并进第五轮的编号 | 2 | 7 | 1 | [github-native-workflow-rereview4-astra.md](../04-reviews/github-native-workflow-rereview4-astra.md) |

改之前核实的依据：

- [REST API endpoints for workflow runs](https://docs.github.com/en/rest/actions/workflow-runs)：没跑完的状态除了 `queued`、`in_progress`，还有 `requested`、`waiting`、`pending`，后三种只有 GitHub Actions 能设；列运行可以按 `head_sha`、`created` 过滤，回应里有 `path`、`run_attempt`、`run_started_at`。astra-R5-02、neon-R5-1 成立。
- [Variables reference](https://docs.github.com/en/actions/reference/workflows-and-actions/variables)：Re-run 时 `GITHUB_RUN_ID` 不变，`GITHUB_RUN_ATTEMPT` 从 1 开始，每 Re-run 一次加 1。所以作者那次手动运行要是第 1 次，之后的 Re-run 要认出来。
- [Rate limits for the REST API](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)、[Rate limits and query limits for the GraphQL API](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api)：GraphQL 的主要限流也回 `200`，带错误信息，`x-ratelimit-remaining` 是 0；次级限流回 `200` 或 `403`；没有 `retry-after` 时至少等一分钟。astra-R5-05 成立。
- [Configuring commit merging for pull requests](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/configuring-commit-merging-for-pull-requests)：合并提交的默认信息可以设；本仓库 `GET /repos` 读到 `merge_commit_title` 是 `MERGE_MESSAGE`、`merge_commit_message` 是 `PR_TITLE`，合并框预填的正文就是 PR 标题。astra-R5-07 成立。
- [REST API endpoints for check runs](https://docs.github.com/en/rest/checks/runs)：按提交列检查结果时 `filter` 可以是 `latest`（默认）或 `all`；列重复的结果用 `all`。
- [Managing your personal access tokens](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)：fine-grained 令牌都能只读公开仓库，选最窄的仓库范围。核对脚本要带令牌时，用这种只能读公开仓库的。
- 在云端会话里试过：`git ls-remote https://github.com/kurin0u0/Large-Lunch-Model.git refs/heads/main` 读到的和 `origin/main` 一样，启动前的核对在这里能跑。

两位的意见没有互相冲突，全部采纳。有几处没照建议的写法做，写在表里：astra-R5-02 被取消的运行不一律算失败：排队时被顶掉、它以后又有运行成功跑完的不算（并发组里这是常事），开始过的、它以后没有成功跑完的运行的才算，认法以 E-16 录下的为准；astra-R5-04 单个 PR 的成本不靠“连着失败交给 Owner”，而是给文件、提交、Review 和候选提交都定了上限，一个 PR 最多约 120 次，额度恢复以后一定算得完；看板不做续算，写明容量前提，超出交给 Owner；astra-R5-06 不是每次写前都重新列，只在列失败过、新建没收到回应时重新列：同一时间只有一个运行，只有 gate App 写；astra-R5-07 不改成 GitHub 默认的合并提交标题，保留 `merge: … (#n)-<后缀>` 的写法，由检查查 PR 标题、合并的人查合并提交、合并以后核对关掉的单；astra-R5-03 改动超过 3,000 个文件的不读文件列表，候选原稿提交改成每条只读一页、超过三个文件就不是原稿，原来“读到 3,000 个文件”的规则不要了。

改动最大的是五处：

1. **合并前核对认准运行**（LLD 7.3 末尾、7.7，API 第 5 节，TDD 1.3）：作者那次手动运行 R 要是 `review-gate.yml` 在现在的 `main` 上的第 1 次运行；结果的 `run` 是 R 或者 R 以后成功的运行；R 以后没有没成功的运行（被 `if` 跳过的，和排队时被顶掉、它以后又有运行成功跑完的除外），没有 Re-run，没有没跑完的（`status` 不是 `completed` 的都算）；一个提交上的几个结果要一样。审阅位检查写明运行什么时候算成功：成功就说明每个 PR 的结果都是它或者之后的运行写的。
2. **核对脚本从可信副本跑**（LLD 第 5 节、7.7，TDD 1.4）：只用来跑这类脚本的单独 clone，启动前用系统的 `git` 核对它干净、等于 GitHub 上的 `main`，用 `python3 -B -E -s` 启动；脚本自查只是兜底。默认不带令牌，不读 `GITHUB_TOKEN`；要带时用 `--token-env` 指定一个只能读公开仓库的 fine-grained 令牌。`submit_review.py` 照同样的做法。
3. **排队和额度有上限**（LLD 7.3 第 4、6、7 步，4.2）：按等了多久排队，没算到的写成“没算到”、读取时间不变，从没算过的记下这次运行的开始时间；一个 PR 最多约 120 次 REST，额度恢复以后至少算得完排在最前面的那个；看板写明容量前提。
4. **怎么写结果**（LLD 7.3 第 5、8 步，API 第 2 节）：每一批写之前都看一次 `main`；一个提交上有几个结果都更新成一样的；列不出现有结果的不写；新建没收到回应先重新列；限流和读失败按一张表认，限流先于读失败，次级限流以后整次运行不再发请求。
5. **关闭关键字和设置比对**（LLD 7.4 第 2 步、7.7 第 4 步、第 8 节）：PR 标题也查；合并提交由合并的人照规则写，合并以后核对关掉的单；比对脚本分范围，有差异时以 1 退出、优先于无法验证，规则集第一步只看 `--scope rules`，还核对合并提交的两项设置。

### Gemini（-neon），第五轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| neon-R5-1 | P3 | 合并前核对只查 `queued` 和 `in_progress`；没写按 `path` 认工作流 | 列 `review-gate.yml` 在现在的 `main` 提交上的全部运行，不按 `status` 过滤，读回来以后 `status` 不是 `completed` 的都算没跑完（含 `requested`、`waiting`、`pending`）；工作流按 `path` 认，不看名字（LLD 7.7 第 3 步，API 第 5 节） | M-7、M-8 |
| neon-R5-2 | P3 | gate App 开头的额度从哪里读没写 | 运行开始时 gate App 的令牌也读一次 `GET /rate_limit`，同一个安装换出来的令牌共用额度（API 第 2 节，LLD 7.3 第 6 步） | G-82 |
| neon-R5-3 | P3 | 7.3 第 1 步先查 gate App 再查版本，旧运行可能把所有 PR 判成 `error`；`read` 的写法没定 | 第 1 步先看版本，`main` 变了就什么都不写，再看 gate App；`read` 写成 `YYYY-MM-DDTHH:MM:SSZ`（LLD 7.3、7.5，API 第 2 节） | G-80、G-89 |

### ChatGPT（-astra），第五轮

第四轮部分解决的 5 条（R4-01、R4-03、R4-04、R4-06、R4-07），由第五轮的编号覆盖，按下表处理。

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| astra-R5-01 | P1 | 合并前核对脚本可能是 PR 分支里的版本，还会自动带上环境里的令牌 | 新增“可信副本”（LLD 第 5 节）：只用来跑这类脚本的单独 clone，每次启动前用系统的 `git` 拉最新的 `main`，`status --porcelain --untracked-files=all --ignored` 没有输出，HEAD 等于 `git ls-remote` 读到的 GitHub 上的 `main`；用 `python3 -B -E -s` 启动，导入的只有标准库和副本里的模块。脚本自查（HEAD 是 `main` 现在的提交、副本干净）只是兜底，核对脚本的版本也算进合并条件，不是就“不能合并”，更新副本再跑。默认不带令牌，不读 `GITHUB_TOKEN`；`--token-env` 指定的环境变量里放只能读公开仓库的 fine-grained 令牌。`submit_review.py` 照同样的做法；LLD 7.7、API 第 5 节、ADR 0026、HLD、Spec、流程 6.3 第 9 步、`CONTRIBUTING.md`、PR 模板和 Agent 规则同步 | M-15、M-23、M-24、C-1 到 C-4、R-11 |
| astra-R5-02 | P1 | 手动运行成功以后，后面的运行失败了，旧的通过还能被认；排队状态只查了两种；没核对写结果的运行；Re-run 沿用原来的编号 | R 要是 `path` 为 `.github/workflows/review-gate.yml`、`workflow_dispatch`、`head_sha` 是现在的 `main`、`run_attempt` 是 1 的成功运行。列这个提交上的全部运行：没跑完的（任何不是 `completed` 的状态）“等一下”；R 以后建的运行有不是成功也不是跳过的，“不能合并”，取消的再看 job，排队时被顶掉、它以后又有运行成功跑完的不算；R 以后有 Re-run，“不能合并”。结果的 `run` 要是 R 或者 R 以后成功的运行。审阅位检查写明运行什么时候算成功（额度不够停下、写失败都算失败），所以成功的运行之后，每个 PR 的结果都是它或者更晚的运行写的（LLD 7.3 末尾、7.7）。不能合并时统一回到第 2 步，一共最多三次 | M-1、M-7、M-8、M-16 到 M-22、G-97 |
| astra-R5-03 | P2 | `changed_files` 正好 3,000 时读少了没规则；提交数没核对；AC、HLD 说没算到的不留通过；“写的时候 `main` 还是这一版”说过了头 | `changed_files` 不超过 3,000（含正好 3,000），读到的个数要等于它；超过的不读文件列表，按改到高风险路径算。`commits` 不超过 250，读到的条数要等于它；超过的不读，判不过（LLD 7.3 第 8 步、7.4）。AC-15、HLD 改成没算到的写成“没算到”，写不进的留着、运行标成失败、合并前核对不认。版本只保证写之前最后一次读到的 `main`；作废、共用、没算到、读失败这几种写之前也各读一次 `main`（7.3 第 5 步、7.6，ADR 0026） | G-17、G-37、G-52、G-80、G-90 |
| astra-R5-04 | P2 | 没有结果和 `pending` 同一档按编号排，三个 PR 时第三个一直轮不到；单个 PR 每次都耗尽额度没有出路；看板“最晚补上”没有容量前提 | 手动指定的 PR 以外，按等了多久排：有自己结果的按 `read` 从早到晚，没有的排在后面；没算到的写成“没算到”，`read` 不变，从没算过的记下这次运行的开始时间，同一秒的按编号（LLD 7.3 第 4、7 步，7.5）。一个 PR 最多约 120 次 REST：文件超过 3,000 不读，提交超过 250 不读，Review 超过 300 判不过，候选原稿提交最多三条、每条只读一页；停止线按这个上限算，不是估计；额度恢复以后至少算得完排在最前面的 PR，连它都不够就什么都不细算，摘要写明恢复时间（7.3 第 6 步）。看板写明容量前提（打开着的 Issue 不超过 2,000 张、卡不超过 5,000 张），超出或者连着两次因为额度停下，交给 Owner，删掉“最晚补上”的说法（4.2） | G-18、G-44、G-73、G-95、G-96、B-37 |
| astra-R5-05 | P2 | REST 和 GraphQL 的限流认不全：没有 `retry-after` 的次级限流、权限不够的 `403`、回 `200` 的 GraphQL 限流、它和字段错误的先后 | API 第 2 节加一张表，审阅位检查和看板同步共用：`x-ratelimit-remaining` 是 0 的是主要限流（GraphQL 回 `200` 也一样），按停止线停下，不算读失败；带 `retry-after` 或者错误信息写着 secondary rate limit 的是次级限流，整次运行不再发请求，等够再结束；别的 `403`、`404`、`5xx`、GraphQL 别的 `errors`（哪怕带着部分 `data`）是读失败。一个回应对得上几行时，限流先于读失败（LLD 7.3 第 8 步，4.2） | G-34、G-84、G-88、G-98、B-35 |
| astra-R5-06 | P2 | 列现有结果失败以后不知道更新哪个；重复的结果；新建没收到回应；核对脚本碰上几个结果 | 列现有结果用 `filter=all`。没有就新建，有一个就更新，有几个都更新成一样的，摘要写明；列失败的写之前重新列，还失败就不写这个提交，运行标成失败；新建没收到回应先重新列，有带这次运行编号的就当写好了，没有再新建一次，还不知道就停（LLD 7.3 第 5 步）。核对脚本要求这个提交上 gate App 的几个结果内容都一样（7.7 第 3 步） | G-26、G-83、G-91 到 G-93、M-25 |
| astra-R5-07 | P2 | 合并提交会带进没核对过的关闭关键字（PR 标题是它的默认正文，合并时还能改） | 审阅位检查也查 PR 标题（LLD 7.4 第 2 步）。合并提交是合并时才写的，检查看不到：合并的人照 `CONTRIBUTING.md` 写标题、正文，不写关闭关键字，合并以后看关掉的单，多关了就重开（7.7 第 4 步）。比对脚本核对 `merge_commit_title`、`merge_commit_message` 两项设置（第 8 节）。PR 模板、`CONTRIBUTING.md`、流程 6.3 第 2、9 步、Agent 规则、AC-8、ADR 0025 同步 | G-94、S-5 |
| astra-R5-08 | P2 | 9.1 临时提高的 Contents 权限中途停下不恢复；9.5 要求运行还不存在的 `review-gate` | 9.1 开始前和每次改权限以后用 `--check` 记下申请的和安装的权限；没按决策表定下来就停下，改回只读；要三个都留读写的，要有两次实测记录和 Owner 的确认。9.5 先恢复角色 App 的权限，三个都跑 `--check` 核对；还不存在的东西（只做了 9.1 时的 `review-gate`、没导入的 T）跳过，写明跳过了（LLD 9.1、9.5） | E-1 |
| astra-R5-09 | P2 | 私有 App 读不到时比对脚本以 2 退出，AC-6、E-2 却要 0；1 和 2 的先后没定 | 选了第一条路：比对脚本加 `--scope rules|ids|all`。AC-6 和 E-2 用 `--scope rules`，要以 0 退出，绕过名单读不到不算；`--scope ids` 以 0 退出，或者只因为私有 App 的编号、机器人账号读不到以 2 退出，这时以 `--check`、gate 开头的核对和 E-1 录下的 Review 作者为准，`owner.id` 读不到不算通过。有差异以 1 退出，优先于无法验证，两种都列出来（LLD 第 8 节，API 第 4 节，AC-4、AC-6、AC-10） | S-14 到 S-19、E-2 |
| astra-R5-10 | P3 | 并发探针会被别的真实运行干扰 | 记下发起、创建、开始、取消和结束的时间，被取消的运行录下 job 的字段；每组开始前确认占组的探针在跑、目标运行在排队或在跑；混进来别的运行，或者要取消的先跑完了，记为“无法判定”，重做。E-17 录下被跳过的 job 和运行的状态，给合并前核对用（LLD 9.4） | E-16、E-17 |

## 第六轮复查

2026-12-28，`d4edc0b` 送两位复查，做法和前五轮一样：只读的临时副本，互不看对方的结果。两位都要求修改（CR）。原文逐字保存，也贴在了 PR #13 的评论里。

| 审阅方 | 第五轮意见的复查 | 新的 P1 | 新的 P2 | 新的 P3 | 原文 |
| --- | --- | --- | --- | --- | --- |
| Gemini（-neon），审阅方一，需修改 | R5-1 到 R5-3，3 条全部已解决 | 0 | 2 | 2 | [github-native-workflow-rereview5-neon.md](../04-reviews/github-native-workflow-rereview5-neon.md) |
| ChatGPT（-astra），审阅方二，需修改 | 10 条里 5 条已解决，5 条部分解决，并进第六轮的编号 | 2 | 7 | 2 | [github-native-workflow-rereview5-astra.md](../04-reviews/github-native-workflow-rereview5-astra.md) |

改之前核实的依据：

- [REST API endpoints for workflow runs](https://docs.github.com/en/rest/actions/workflow-runs)：按 `head_sha`、`created` 这些参数过滤时，一次搜索最多给 1,000 条；`created` 精确到秒，`>=` 含当秒。neon-R6-1、astra-R6-03 成立。
- [Control workflow concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)：同一个组里排队的按先进先出处理，但 job 和运行实际开始的时间会有出入，顺序不保证；默认只留一个排队的，新来的顶掉旧的；组名不分大小写。运行建的先后不等于跑的先后，astra-R6-01 成立。
- [REST API endpoints for workflow jobs](https://docs.github.com/en/rest/actions/workflow-jobs)：job 有 `created_at`、`started_at`、`completed_at` 和每一步的结论，`filter` 是 `latest` 或 `all`。合并前核对改按 job 认先后。
- [Using conditions to control job execution](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-jobs-with-conditions)：被 `if` 跳过的 job 报成功，必过检查也不挡。只看运行的结论不够，要看 job 和 `重算并写结果` 这一步。
- [REST API endpoints for check runs](https://docs.github.com/en/rest/checks/runs)：按提交列检查结果时，一个提交上的 check suite 超过 1,000 个就只看最近的 1,000 个，官方建议先列 check suite，再列每个里面的检查结果；[REST API endpoints for check suites](https://docs.github.com/en/rest/checks/suites)：按提交列 check suite 可以按 `app_id` 过滤。astra-R6-03 成立。
- [REST API endpoints for rules](https://docs.github.com/en/rest/repos/rules)：`bypass_actors` 只返回给对规则集有写权限的请求；读规则集只要 Metadata 读（公开仓库可以不带令牌），改要 Administration 写。比对脚本要读绕过名单，碰到的就是有写权限的令牌，astra-R6-02 成立。
- [Rate limits and query limits for the GraphQL API](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api)：主要限流也回 `200`，`x-ratelimit-remaining` 是 0；次级限流回 `200` 或 `403`（没提 `429`，照 neon-R6-3 也按次级限流认）；改动的请求之间至少隔 1 秒，不要并发；次级限流按查询 1 点、改动 5 点算，每分钟最多 2,000 点；`rateLimit` 读得到 `cost`、`remaining`、`resetAt`；嵌套分页的点数是各层请求数加起来除以 100。astra-R6-05、astra-R6-06 成立。
- 在云端会话里试过：不带令牌的 `curl` 读到 REST 额度 15,000、GraphQL 10,000，说明代理替会话带上了凭据，这里做不了真正的匿名测试；写规则集被代理拒绝。本仓库现在没有规则集（`GET /rulesets` 是空的），绕过名单看不看得到，到 E-2 再录。

两位的意见没有互相冲突，全部采纳。有几处没照建议的写法做，写在表里：neon-R6-1 的时间窗口用 R 建之前 6 小时，不是建议的 1 天，另由审阅位检查不让排队超过 6 小时的运行写结果，窗口外的运行就算现在才跑也写不出结果；neon-R6-3 同一秒的先后不按运行编号排，改按 job 实际开始的时间认，同一秒的认不出就不合并（astra-R6-01 说明了建的先后本来就不等于跑的先后）；astra-R6-04 选了第一条路：额度不够分批算、“没算到”都写好了的运行算成功，合并前核对只认要合的 PR 自己完整算出来的通过；astra-R6-06 较长的退避不传给下一次运行，在 job 里有上限地等，等的时候占着并发组，等不过的交给 Owner 停用工作流；astra-R6-08 opus、astra 的编号记录复用 E-5，不另做实验；astra-R6-02 在云端会话里做正式验收不另给令牌（代理带凭据，也写不了规则集），Owner 本机兜底用只限本仓库、一天过期、用完就删的 fine-grained 令牌。neon-R6-2 采用推荐的无状态做法，astra-R6-09 采用 T 不含六项 CI 的做法，astra-R6-10 采用 `-S`。

改动最大的是五处：

1. **合并前核对按 job 认先后**（LLD 7.3 第 1 步、7.7 第 3 和 5 步，API 第 5 节，TDD 1.3）：读 R 的 job，开始时间记作 S；只列 R 建之前 6 小时以来的运行，超过 1,000 个不合并，读到的不同运行要等于 `total_count`；别的运行没跑完的等一下，Re-run 的不合并，`updated_at` 早于 S 的不用管，其余读最新的 job：跳过的不管，排队时被顶掉的要有一个 job 在它建了以后才开始、成功跑完重算的运行，别的按 `started_at` 和 S 比，同一秒的认不出先后，不合并。“成功跑完了重算”要运行、job 和 `重算并写结果` 这一步都成功；写结果的运行要是 R，或者 job 晚于 S 开始、成功跑完重算的运行。审阅位检查开头加一条：排队超过 6 小时的运行不写结果。
2. **设置比对也从可信副本跑**（LLD 第 8 节，API 第 4 节，TDD 第 3 节和 1.4）：用到真实凭据时照第 5 节核对、启动；令牌只从 `--token-env` 读，不读 `GITHUB_TOKEN`、`GH_TOKEN`，不调 `gh`；PR 里改过的目标配置用 `--config-dir` 当数据读，只解析 JSON 和受限的 YAML；出错只打印路径、状态码和 GitHub 的信息；开发时只用录好的回应测。
3. **检查结果按 check suite 列，写结果按提交记账**（LLD 7.3 第 4、5 步，API 第 2 节）：先按 gate App 的 `app_id` 列 suite，再列每个 suite 里的 `review-gate`；列到的按 head SHA 记下，重新分组以后没列过的先列再写；新的 head 给几个 PR 用的写“共用”；写了没收到回应的先重新列再认，认不准就不再写这个 head、运行标成失败；明确被拒的，原来的结果不变；几个结果只更新了一部分的，运行标成失败，合并前核对不认。
4. **额度不够也有能用的运行**（LLD 7.3 第 6、7 步和末尾，7.6）：“没算到”都写好了的运行算成功、带提醒；R 先把要合的 PR 完整算完，别的 PR 没算到不挡合并；停止线每一轮按最新的 `changed_files`、`commits` 重算；分开写“每个 PR 最后都算得到”和“合并前有一次能用的运行”两条保证和各自的前提。
5. **限流和看板额度**（API 第 2、3 节，LLD 4.2、7.3 第 8 步）：几种信号同时出现按更严的认，取最晚的恢复时间；次级限流时三份令牌都停，按 `retry-after` 或者 60、120、240 秒等，第四次碰上就停，等的时间超出 job 的上限交给 Owner；gate App 的额度用完了不再写；看板每个查询带 `rateLimit`，按实际剩余的停，改卡一次一个、隔 1 秒，不再承诺容量，连着几次读不完由 Owner 看。

### Gemini（-neon），第六轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| neon-R6-1 | P2 | 合并前核对不限时间地列 `main` 上的全部运行，`main` 十几天不动就会碰到 1,000 条的上限，要么一直读失败，要么漏掉更早的运行；请求次数也会超出估计 | 只列 R 建之前 6 小时以来建的运行（`created=>=`），一般一页。审阅位检查开头不让排队超过 6 小时的运行写结果（7.3 第 1 步），更早建的就算现在才跑也写不出结果；Re-run 要是沿用 `created_at`，由这一条管住，不沿用的落在窗口里，由 M-20 管住，E-17 录下是哪一种。`total_count` 超过 1,000，“不能合并：运行太多，核对不了”，交给 Owner；读到的不同运行要等于 `total_count`，不等就重读一次，还不等算读失败。请求次数改成“一般 10 次左右”（LLD 7.7 第 3、5 步，API 第 5 节） | M-29、G-99、M-20、E-17 |
| neon-R6-2 | P2 | 看板“连着两次运行都因为额度停下”没有数据来源 | 采用推荐的无状态做法：每次读不完、因为额度停下，摘要当次写明，运行标成失败；“连着几次都这样”由 Owner 在 Actions 页上看，不由脚本认。另按 astra-R6-05 去掉容量前提，改成按每个查询回应里的实际额度停（LLD 4.2，API 第 3 节） | B-37、B-38 |
| neon-R6-3 | P3 | 被取消的运行和 R 在同一秒建时会被误放过；GraphQL 次级限流没列 `429`；一个 head 上几个结果的 `read` 不一样时按哪个排 | 先后不再按建的时间认，按 job 实际开始的时间：和 S 同一秒的“认不出运行的先后”，不合并；排队时被顶掉的，要有一个运行的 job 晚于它的 `created_at`（同一秒不算）开始、成功跑完重算（LLD 7.7 第 3 步）。GraphQL 的 `429`，和只回一个 `429` 的，都按次级限流（API 第 2 节）。几个结果按最早的 `read` 排（7.3 第 4 步） | M-21、M-28、G-84、G-108、G-103 |
| neon-R6-4 | P3 | 三处还是旧的“干净副本”说法 | Spec 第 2 节第 6、7 条，`CONTRIBUTING.md` 两处，ADR 0024 都改成“可信副本”，链到 LLD 第 5 节；“只从干净的 `main` 副本运行”登记为旧说法 | D-11、D-12，脚本 |

### ChatGPT（-astra），第六轮

第五轮部分解决的 5 条（R5-02、R5-04、R5-05、R5-06、R5-09），由第六轮的编号覆盖，按下表处理。

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| astra-R6-01 | P1 | 按运行建的时间认先后，先建、后跑的失败运行会被漏掉，旧的通过还能被认；替代被取消运行的成功运行没确认真的重算过 | 合并前核对读 R 的 job：正好一个、成功、`重算并写结果` 这一步成功，开始时间记作 S。别的运行：没跑完的“等一下”；Re-run 的不合并；`updated_at` 早于 S 的，在 R 的 job 开始以前就结束了，不用管；其余读最新的 job：跳过的不管；排队时被顶掉、一直没开始的（按 E-16 录下的认），要有一个运行的 job 在它建了以后才开始、成功跑完重算（R 也算）；别的看 `started_at`，早于 S 的不用管，同一秒的认不出先后，晚于 S 的要成功跑完重算；job 没有、不止一个、`started_at` 是空的，认不出先后。“成功跑完了重算”要运行、job、这一步都成功。写结果的运行要是 R，或者 job 晚于 S 开始、成功跑完重算的运行（LLD 7.7 第 3、5 步，API 第 5 节）。AC-15、ADR 0026、HLD 同步 | M-21、M-26 到 M-28、M-32、E-16 |
| astra-R6-02 | P1 | 设置比对脚本会碰 Owner 有规则集写权限的令牌，却没要求从可信副本跑 | 用到真实凭据时只从可信副本跑，照第 5 节核对、照那样启动；令牌只从 `--token-env` 指定的变量读，不读 `GITHUB_TOKEN`、`GH_TOKEN`，不调 `gh`，只发 GET；出错只打印路径、状态码和 GitHub 的信息，不打印请求头和令牌；连不上、`5xx`、限流算读失败，以 2 退出。PR 里改过的目标配置用 `git archive` 取出 `.github`，经 `--config-dir` 当数据读：只认普通文件，JSON 用标准库解析，YAML 只认映射、列表、字符串、整数、布尔和 null，锚点、别名、标签报“配置读不了”；别的文件不读、不导入、不执行。开发时只用录好的回应测；设置单合并以后，Owner 从 `main` 导入规则集，再从可信副本做正式验收。云端会话不用另给令牌；Owner 本机兜底用只限本仓库的 fine-grained 令牌，先只给 Administration 读，看不到绕过名单再改读写，一天过期，用完就删（LLD 第 8 节，API 第 4 节，AC-6、AC-10，ADR 0025） | S-20 到 S-22、C-1a、C-1b、C-6、E-2 |
| astra-R6-03 | P2 | 按 `head_sha` 列运行最多给 1,000 条，读到最后一页也证明不了读全；按提交列检查结果只看最近的 1,000 个 check suite | 运行：同 neon-R6-1，读不全的算读失败，超过 1,000 个交给 Owner。检查结果：先 `GET /commits/{sha}/check-suites?app_id=<gate App>`，再对每个 suite 列 `check_name=review-gate&filter=all`，审阅位检查和核对脚本都这样读；gate App 每个 head 按两次列算，开头要“要列的 head 数的两倍加 200”（LLD 7.3 第 4 步，API 第 2、5 节） | M-29、M-31、G-99、G-82 |
| astra-R6-04 | P2 | 分批算能轮转，但合并要的“整次成功”的运行可能永远等不到 | 选第一条路：额度不够分批算、“没算到”都写好了的运行算成功，带 `::warning::`，摘要列出没算到的 PR；合并前核对只认要合的 PR 自己完整算出来的通过，“没算到”的不认。R 把要合的 PR 排在第一个，开头的额度够它的上限加 200 就一定先算完。停止线每一轮按最新的 `changed_files`、`commits` 重算。两条保证分开写：每个 PR 最后都算得到（前提含手动运行不连着占满额度），合并前有一次能用的运行（LLD 7.3 第 6、7 步和末尾，7.6，AC-15） | G-82、G-95、G-97、G-104、G-110、M-30 |
| astra-R6-05 | P2 | 看板的容量前提没算嵌套分页和改卡的点数，连着几次额度不够怎么认没定 | 去掉“容量前提”，改成“规模”：每个查询带 `rateLimit { cost remaining resetAt }`，读 Issue 的第一个查询带 `totalCount`，按实际剩余和实际花的点数停；`GITHUB_TOKEN` 留 200 点，`PROJECT_TOKEN` 留 100 点；改卡一次一个、至少隔 1 秒；读完第一页估出整轮超出剩下的，摘要开头写明“这次核对不完”。摘要列出挪了的卡、读到第几页、额度恢复的时间。“连着几次”同 neon-R6-2。ADR 0026 同步（LLD 4.2，API 第 3 节） | B-35a、B-37 到 B-40 |
| astra-R6-06 | P2 | 几种限流信号同时出现时按哪个停；15 分钟的等待不能提前解除 GitHub 的禁止重试时间；看板次级限流时还在改卡；gate App 用完了还要写“没算到”；只回一个 `429` 怎么认 | 按更严的那行认：次级限流先于主要限流，再先于读失败，恢复时间取最晚的。次级限流：三份令牌都停下，没发的看板改动也停；按 `retry-after` 等，没有的按 60、120、240 秒倍增，等完重发，第四次碰上就停、运行标成失败；要等的超出 job 还能跑的（60 分钟减 5 分钟），等到只剩 5 分钟就结束，运行标成失败，摘要请 Owner 在恢复时间以前停用 `review-gate` 和 `board-sync`；等的时候 job 占着并发组，gate App 的令牌过期就重新换。主要限流：`GITHUB_TOKEN` 用完按第 6 步停，第 7 步的“没算到”照写；gate App 用完不再写，运行标成失败。只回一个 `429`、认不出的按次级限流（API 第 2 节，LLD 7.3 第 8 步，4.2） | G-84、G-105 到 G-109、G-111、B-35b、B-35c |
| astra-R6-07 | P2 | 重新分组以后写的对象没确认过；`PATCH` 超时也不能说原来的结果不变 | 列到的结果按 head SHA 记下，只用这个 SHA 自己的；重新分组后没列过的 SHA 先列再写，不当成没有结果，旧 head 的 check run 编号不再用；新的 head 给几个 PR 用的写“共用”。列失败、重列成功的照常写，不让运行失败。写了没收到回应（`POST` 或 `PATCH`）先重新列再比，认不准就不再写这个 head、运行标成失败，不说原来的结果不变；明确被拒的，原来的结果不变，运行标成失败；几个结果只更新了一部分的，运行标成失败，合并前核对不认（M-25）。几个结果按最早的 `read` 排队。重新列的请求算进 gate App 的预算（LLD 7.3 第 4、5 步） | G-43、G-91、G-100 到 G-103、M-25 |
| astra-R6-08 | P2 | 机器人账号读不到时，E-1 只有 neon 的 Review 作者记录，另外两个角色没有 | 每个角色用自己的 Review 作者记录：neon 看 E-1（9.1），opus、astra 看 E-5（9.3），都录 REST 的 `user` 和 GraphQL 的 `author`；哪个登记了的角色还没有自己的记录，AC-4 就还没通过。`--scope ids` 对 `app` 不是 null 的角色，缺 `app_id`、`bot_id` 就报“<后缀> 缺 …”，以 1 退出；`gate_app.app_id`、`owner.id` 是 null 也报；`app` 是 null 的角色不报（LLD 第 8 节、9.1、9.3，AC-4） | S-18、S-23 到 S-27、E-1、E-2、E-5 |
| astra-R6-09 | P2 | 9.3 的临时规则集要是带着六项 CI，探针分支上不一定跑得出来；E-6 到 E-7 之间没恢复有效的批准 | 9.3、9.4 的 T 不含六项 CI，只有 PR、批准、旧批准作废、对话解决和指定来源的 `review-gate`；六项 CI 和 `review-gate` 一起能不能满足，由 E-3 在第一张真实 PR 上验证。E-6 以后 neon、astra 对新的 head 重新批准，`review-gate` 先变成通过，再做 E-7（LLD 9.3） | E-3、E-6、E-7 |
| astra-R6-10 | P3 | 第 5 节开头的示例不是可信副本的启动方式；`-B -E -s` 挡不住系统的 site-packages | 开头的示例改成 `python3 -B -E -s -S "$copy/tools/github/submit_review.py"`，并写明启动前先核对副本；加上 `-S`，把可信的解释器写成前提；7.7 和第 8 节照同样的写法（LLD 第 5 节） | C-1a、C-1b、C-4、C-5 |
| astra-R6-11 | P3 | ADR 0026 和 LLD 7.6 还有“先算”，流程文档和 ADR 还有“重来三次”；合并提交的人工核对可再补两个验收场景；D 系列没登记新的旧说法 | “先算”改成按等了多久排队：别的 PR 的结果当成没有，这个 PR 按没有结果的排；“重来三次”改成“第一次也算，一共最多三次”；新增 E-19（默认合并信息改成 PR 正文时，比对脚本报差异，合并的人先删掉关闭关键字）和 E-20（第一次真实合并以后看关掉的单，在一次性的单上演练误关后重开）；D-11 登记第六、七轮的旧说法，D-12 是现行说法不报；“重来三次”“只从干净的 `main` 副本运行”加进旧说法 | D-11、D-12、E-19、E-20，脚本 |

## 第七轮复查

2026-12-28，`9b3864f` 送两位复查，做法和前六轮一样：只读的临时副本，互不看对方的结果。Gemini 批准，ChatGPT 要求修改（CR）。原文逐字保存，也贴在了 PR #13 的评论里。

| 审阅方 | 第六轮意见的复查 | 新的 P1 | 新的 P2 | 新的 P3 | 原文 |
| --- | --- | --- | --- | --- | --- |
| Gemini（-neon），审阅方一，批准 | R6-1 到 R6-4，4 条全部已解决；第六轮的 6 处偏离都可以接受 | 0 | 0 | 4 | [github-native-workflow-rereview6-neon.md](../04-reviews/github-native-workflow-rereview6-neon.md) |
| ChatGPT（-astra），审阅方二，需修改 | 11 条里 4 条已解决，7 条部分解决，并进第七轮的编号；偏离里 astra-R6-06 的写法不接受（R7-03），astra-R6-04、astra-R6-08 接受做法、要补细节（R7-04、R7-06），其余接受 | 1 | 7 | 2 | [github-native-workflow-rereview6-astra.md](../04-reviews/github-native-workflow-rereview6-astra.md) |

改之前核实的依据：

- [List jobs for a workflow run attempt](https://docs.github.com/en/rest/actions/workflow-jobs#list-jobs-for-a-workflow-run-attempt)：`GET /actions/runs/{run_id}/attempts/{attempt_number}/jobs` 按某一次执行读 job；job 里的 `run_attempt` 不一定有；按运行列 job 时 `filter=latest` 只给最近一次执行的。R 被 Re-run 以后，“最近一次”就不是写结果的那一次，astra-R7-01 成立。
- [REST API endpoints for workflow runs](https://docs.github.com/en/rest/actions/workflow-runs)：运行的 `workflow_id`、`path` 一定有，例子里的 `path` 带着 `@` 和 ref（比如 `.github/workflows/build.yml@main`）；`run_attempt`、`run_started_at` 不一定有，`run_started_at` 在 Re-run 时重置。所以按工作流编号认 R，`path` 整段比三种写法，实际是哪种以 E-16、E-17 录下的为准。
- [Rate limits for the REST API](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)：次级限流包括同时最多 100 个请求，REST 每分钟 900 点、GraphQL 2,000 点，每 60 秒最多 90 秒 CPU，还有每分钟约 80 个、每小时约 500 个产生内容的请求；碰上了有 `retry-after` 按它等，`x-ratelimit-remaining` 是 0 的等到 `x-ratelimit-reset`，都没有的至少等 1 分钟，接着碰上要倍增地等、重试次数有上限，继续发可能被封；`GET /rate_limit` 不占主要额度，但可能算进次级限流；`GITHUB_TOKEN` 每个仓库每小时 1,000 次。astra-R7-02、astra-R7-03 成立，B-39 只说得上每分钟 2,000 点那一项。
- [Dependency caching reference](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching) 的 Cache access for low-trust workflow triggers 一节：只有 `push`、`workflow_dispatch`、`repository_dispatch`、`delete`、`registry_package`、`page_build`、`schedule` 触发的运行能写默认分支的缓存，`workflow_run` 这类触发只能读，`issues` 也不在能写的里面。跨运行的限流标记存不进缓存（第八轮更正：这只是默认的权限，`cache-mode: write` 能打开写，但 GitHub 写明这样会重新带来缓存投毒的风险，见第八轮一节）。

两位的意见没有互相冲突，全部采纳。有几处没照建议的写法做：astra-R7-03 不存跨运行的限流标记，缓存在 `workflow_run`、`issues` 触发的运行里写不了（第八轮更正：默认写不了，显式打开有缓存投毒的风险），存进仓库变量或者评论要多给一份写权限，写标记本身也是一次请求；改成两个工作流的 job 都放宽到 120 分钟（GitHub 写明的恢复时间都在一小时以内；第八轮更正：这只对主要额度成立，次级限流要等多久 GitHub 没写上限，能等多久还要扣掉 job 已经跑的时间），按 `retry-after` 和退避里长的那个等，第四次等完才结束；等不过来的，Owner 停用以前，下一次运行最多先发一个请求，碰上就照样占着并发组等，每个工作流隔一个 job 的时间最多多发一个请求，这一条写进 LLD 7.6 不保证的部分（第八轮更正：这个上限推不出来，下一次运行不知道还在限流期内，碰上以前可能先发好几个请求，已删掉，见第八轮一节）。astra-R7-02 选了停止那条路：REST 真用完了不等它恢复（可能要一小时），也不另找来源确认 `main`，什么都不写、运行标成失败，下一次运行开头读 `GET /rate_limit` 就知道还没恢复。astra-R7-04 不设历史检查数量的硬上限，gate App 的停止线按每个提交上实际的结果数算，列不完就什么都不写。astra-R7-08 让 E-19 不改仓库设置，也就没有要恢复的设置；设置被改了查不查得出来由 S-5 覆盖，探针收尾时再比对一次。neon-R7-2 的窗口取 6 小时 10 分钟，没取 7 小时。

改动最大的是五处：

1. **合并前核对认准 R 的第 1 次执行**（LLD 7.5、7.7 第 3 和 5 步，API 第 5 节，TDD 1.3）：先读 `review-gate.yml` 的工作流编号，R 的 `workflow_id` 要等于它，`path` 只认三种写法；R 的 job 读 `attempts/1/jobs`，别的运行按列表里那一次执行读 job，job 里带着的 `run_attempt` 对不上是读失败；列表里要正好有一个 R，还是第 1 次执行、成功，执行次数变大是“有人用了 Re-run”；`external_id` 加上 `attempt`，写结果的要是 R 的第 1 次执行，或者列表里那一次执行的 F；读完再复核一次 R 和写结果的运行，执行次数变大是 Re-run，别的变了是“核对的时候运行还在变”。窗口放宽到 R 建之前 6 小时 10 分钟，到了 1,000 个运行就不合并。
2. **额度分三份处理**（LLD 7.3 第 1、6、7、8 步，API 第 2 节）：开头先读 `GET /rate_limit`，REST 不到 10 次什么都不发；`GITHUB_TOKEN` 的 GraphQL 用完照常写“没算到”，REST 真用完了什么都不写、运行标成失败，gate App 用完不再写。分开写“到了停止线”和“真用完了”。一个 PR 自己最多 118 次，共同读取另列；R 的保证按算到它的时候的实际额度说，开头要多少只给估算。gate App 的停止线按每个提交上的结果数算。
3. **次级限流按退避等**（LLD 7.3 第 8 步、7.6、4.2，API 第 2、3 节）：等 `retry-after` 和 60、120、240、480 秒的退避里长的那个，第四次等完不再发；两个工作流的 job 都放宽到 120 分钟，等不过来的等到只剩 5 分钟，请 Owner 停用两个工作流；写明两个工作流共用哪些额度；次级和主要限流一起来的先等次级，等完恢复时间过了的用 `GET /rate_limit` 确认。改卡的 mutation 按回应头看 `PROJECT_TOKEN` 剩下的。
4. **写结果按这次运行的记录**（LLD 7.3 第 4、5、7 步，API 第 2 节）：记录随新建、更新和重新列一起更新，同一个提交再写一次照记录更新；新建没收到回应时，多出来的检查整串 `external_id`、结论和标题都对上才认，认不出就不再写这个 head；第 7 步 head 上有通过或者别的 PR 的结果，全部改成这个 PR 的“没算到”，不留通过。
5. **登记编号、可信副本和人工验收**（LLD 第 5、8 节、9.0、9.5，TDD 1.4、第 3 和 6 节）：读不到的机器人账号先在探针上登记、经登记单进角色表，再录各角色的记录；可信副本固定放在 `~/.cache/large-lunch-model/main-copy`，建副本、更新、启动前核对分开写，每条命令都要以 0 退出，反面测试不碰 Owner 的令牌；`check_settings.py` 连 GitHub 时自己再查一遍副本；E-19 只看合并框，演练合并的人自己加了关闭关键字再删掉，探针收尾时从可信副本再比对一次设置。

### Gemini（-neon），第七轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| neon-R7-1 | P3 | 写结果成功以后没写明要更新按 head SHA 记下的现有结果，重新分组以后可能在同一个提交上再新建一个 | 和 astra-R7-05 一起改：记录随这次运行的写一起更新，新建成功记下检查编号和内容，更新成功换成新内容，重新列成功整份换掉；同一个 SHA 再写一次照记录更新，包括这次运行刚新建的（LLD 7.3 第 4、5 步，API 第 2 节） | G-112、G-113、G-115 |
| neon-R7-2 | P3 | 两边都正好用 6 小时，没留时钟偏差的余量 | 审阅位检查照旧在 6 小时处截断，合并前核对列 R 建之前 6 小时 10 分钟以来的运行（LLD 7.3 第 1 步、7.7 第 3 步，API 第 5 节，AC-15，ADR 0026） | M-1、M-15、M-20、M-29 |
| neon-R7-3 | P3 | 改卡的 mutation 带不了 `rateLimit`，没写从哪里读 `PROJECT_TOKEN` 剩下的；“取最晚的恢复时间”和次级、主要限流同时出现的那条用例对不上 | 改卡时按回应头的 `x-ratelimit-remaining`、`x-ratelimit-reset` 看（LLD 4.2，API 第 3 节）；“取最晚的”改成先等次级限流，等完恢复时间过了的用 `GET /rate_limit` 确认、接着算，还没过的按主要限流处理，摘要写明两个时间（LLD 7.3 第 8 步，API 第 2 节） | B-40、G-105a、G-105b |
| neon-R7-4 | P3 | `check_settings.py` 连 GitHub 时没有和另两个脚本一样的自查兜底 | 连 GitHub 跑时先 `git fetch origin main`，确认所在副本干净、HEAD 是 `origin/main`，不满足就以 1 退出、不发请求；单元测试不走这一查（LLD 第 8 节，API 第 4 节，ADR 0025） | S-30 |

### ChatGPT（-astra），第七轮

第六轮部分解决的 7 条（R6-01、R6-04、R6-06、R6-07、R6-08、R6-10、R6-11），由第七轮的编号覆盖，按下表处理。

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| astra-R7-01 | P1 | 合并前核对跳过了 R 自己的后续记录：核对途中 R 被 Re-run，列表里已经看得到新的执行，还是会认 R 第 1 次写的通过；按“最近一次”读 job，可能和读到的运行不是同一次执行 | 按工作流编号认 R，`path` 只认三种写法；R 的 job 读 `attempts/1/jobs`，别的运行按列表里那一次执行读，job 里带着的 `run_attempt` 对不上是读失败；列表里要正好有一个 R，还是第 1 次执行、成功，执行次数变大“有人用了 Re-run”，没有或者不止一个是读失败；`external_id` 加 `attempt`，写结果的要是 R 的第 1 次执行，或者列表里那一次执行的 F；读完再复核一次 R 和写结果的运行（LLD 7.5、7.7 第 3、5 步，API 第 5 节）。AC-15、ADR 0026、HLD、spec 同步 | M-1、M-7、M-15、M-17、M-19、M-33 到 M-38 |
| astra-R7-02 | P2 | `GITHUB_TOKEN` 的 REST 用完了，写前没法看 `main` 的版本，却还要照常写“没算到” | 三份额度分开：GraphQL 用完照常写“没算到”；REST 真用完了什么都不写、运行标成失败、摘要写明恢复时间，不等；gate App 用完不再写。开头先读 `GET /rate_limit`，REST 不到 10 次什么都不发。分开写“到了停止线”（留着收尾用的 200 次）和“真用完了”（LLD 7.3 第 1、6、7、8 步，API 第 2 节） | G-88a 到 G-88d、G-105b、G-121 |
| astra-R7-03 | P2 | 等不过来的次级限流，下一次自动运行会提前重试；两个工作流共用额度；第四次碰上就直接结束 | 等 `retry-after` 和 60、120、240、480 秒的退避里长的那个，第四次等完才结束；两个工作流的 job 都放宽到 120 分钟；等不过来的等到只剩 5 分钟，摘要请 Owner 停用两个工作流；写明共用的额度，次级限流当成共用；次级和主要一起来的先等次级。不存跨运行的标记（见上），把“限流期间一个请求都不多发”写进不保证的一条。B-39 只说碰不到每分钟 2,000 点那一项（LLD 7.3 第 8 步、7.6、4.2，API 第 2、3 节） | G-105a 到 G-107、G-122、B-35c、B-39、B-41 |
| astra-R7-04 | P2 | R 一定先算完要合的 PR 的保证没扣共同读取；gate App 没算分页和一个提交上的几个结果 | 一个 PR 自己最多 118 次，共同读取另列；保证改成按算到它的时候的实际额度说，举了开头剩 320 次时写成“没算到”的例子，开头要多少只给估算；gate App 的停止线按记录里每个提交上的结果数算，开头要“head 数的三倍加 50”，列到一半不够就什么都不写（LLD 7.3 第 6 步、7.6，AC-15，ADR 0026） | G-82、G-95、G-117 到 G-120 |
| astra-R7-05 | P2 | 同一次运行里刚新建过的 SHA 再写时记录没更新，会再新建一个；新建没收到回应时只看 `run` 认不准 | 同 neon-R7-1；新建没收到回应，多出来的检查整串 `external_id`、结论和标题都对上才认，认不出就不再写这个 head；第 7 步 head 上有通过或者别的 PR 的结果，全部改成这个 PR 的“没算到”，不留通过（LLD 7.3 第 4、5、7 步，API 第 2 节） | G-93、G-112 到 G-116 |
| astra-R7-06 | P2 | 机器人账号一直读不到时，`bot_id` 填不上，E-1、E-5 又要靠它，首次登记没有路可走 | 新增 LLD 9.0：在不合并、不导入临时规则集的 P0 上，每个缺 `bot_id` 的角色提交一条只用来登记的 Review，录下 REST 和 GraphQL 的作者字段，经高风险的登记单填进角色表，再跑 `--scope ids`；各角色的记录登记以后另录，9.0 的不算；登记以前 AC-4 待验收，不拿别的编号顶（LLD 第 1、3、8 节、9.0、9.5，AC-4，ADR 0024，HLD） | S-28、S-29、E-1、E-2、E-5、E-21 |
| astra-R7-07 | P2 | C-1a 照着跑会先 fetch、checkout，把被核对的工作区改掉；C-6 的反面测试会碰真实凭据 | 可信副本固定放在 `~/.cache/large-lunch-model/main-copy`；建副本、更新、启动前核对分开写，更新前先确认路径、顶层目录和 `.git` 都在这个路径上，启动前核对只读；每条命令都要以 0 退出。C-1a 改成路径不对就在第一行停下，C-6 不拿 Owner 的令牌，云端不启动脚本做反面测试（LLD 第 5 节，HLD，CONTRIBUTING，ADR 0024、0026） | C-1a、C-1c、C-2、C-6、C-7 |
| astra-R7-08 | P2 | E-19 临时改了仓库的合并设置，中途停下时没有改回来这一步 | E-19 不改设置，只看合并框预填的内容，再演练合并的人自己加关闭关键字、点合并以前删掉；9.5 加第 8 步，收尾时从可信副本跑 `--scope rules`，要以 0 退出（LLD 9.5，ADR 0025） | E-19、S-5 |
| astra-R7-09 | P3 | 运行的 `path` 和列表截断的回应形状要实测 | relay 的 `if` 也认 `path` 后面接 `@` 和 ref 的写法；E-16、E-17 在运行详情和列表里各录一次 `path`、`workflow_id`、`head_branch`、`head_sha`、`event`、`run_attempt`，再录 job 有没有 `run_attempt`、relay 运行的 `path` 和 Re-run 前后两次执行的 job；1,000 个运行在探针上造不出来，到了 1,000 个就不合并，只做单元测试（LLD 7.1、7.7、9.4） | M-29、E-16、E-17 |
| astra-R7-10 | P3 | 流程文档把没得到“可以合并”都写成重新手动运行；ADR 0026 的状态摘要说得太宽；几处文字和人工合并的演练 | 流程文档、`CONTRIBUTING.md`、HLD、spec、AC-15、ADR 0026 都改成按 LLD 7.7 第 5 步分情况处理：“等一下”的再跑脚本，要重新手动运行的第一次也算、一共最多三次，别的交给 Owner；ADR 0026 的状态改成没算到的 PR 都按规则写好了时分批的运行也算成功，要合的 PR 仍要完整算出通过；“由审阅位检查查”改成“核对”；CHANGELOG 第六轮一条改了机器人编号记录的说法；E-19 加上合并的人自己加关闭关键字的演练；`运行没成功就不合并`、`没得到“可以合并”的重新手动运行` 登记为旧说法 | D-11、D-12、E-19，脚本 |

## 第八轮复查

2026-12-28，`ce1957b` 送两位复查，做法和前七轮一样：只读的临时副本，互不看对方的结果。Gemini 批准，ChatGPT 要求修改（CR）。原文逐字保存，也贴在了 PR #13 的评论里。

| 审阅方 | 第七轮意见的复查 | 新的 P1 | 新的 P2 | 新的 P3 | 原文 |
| --- | --- | --- | --- | --- | --- |
| Gemini（-neon），审阅方一，批准 | R7-1 到 R7-4，4 条全部已解决；第七轮的 5 处偏离都可以接受 | 0 | 0 | 3 | [github-native-workflow-rereview7-neon.md](../04-reviews/github-native-workflow-rereview7-neon.md) |
| ChatGPT（-astra），审阅方二，需修改 | 10 条里 7 条已解决，R7-03、R7-04、R7-07 部分解决，并进第八轮的编号；偏离里 astra-R7-03 的写法不接受（R8-02），astra-R7-04 不设硬上限可以、容量保证不接受（R8-03、R8-04），其余接受 | 1 | 5 | 2 | [github-native-workflow-rereview7-astra.md](../04-reviews/github-native-workflow-rereview7-astra.md) |

改之前核实的依据：

- [Workflow syntax 的 `cache-mode`](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#cache-mode) 和 [Dependency caching reference](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching)：`cache-mode` 可以写在工作流顶层，也可以写在 job 上，取值 `read`、`write`、`write-only`、`none`；不写时按触发方式取默认值，`workflow_run` 这类低信任的触发默认只读。显式写 `write` 或 `write-only` 会绕过默认的只读限制，GitHub 写明这样会重新带来缓存投毒的风险；被拒的缓存操作只记日志、不让运行失败。所以第七轮“写不了”的说法不准，astra 的 3.1 成立。
- [Rate limits for the REST API](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)：没有查次级限流状态的办法；`GET /rate_limit` 给的是定期的概况，不占主要额度，但可能算进次级限流，应当尽量看回应头；同时最多 100 个请求这一项是 REST 和 GraphQL 共用的，别的几项没写按什么范围算；次级限流要等多久没写上限。第七轮“GitHub 写明的恢复时间都在一小时以内”只对主要额度成立，astra-R8-02 成立。
- [Rate limits and query limits for the GraphQL API](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api)：一个查询的点数，按每一层 connection 用 `first` 或 `last` 的上限算要几次请求，加起来除以 100，四舍五入，最少 1 点；查询根上的 `rateLimit { cost remaining resetAt }` 给出这次实际花的和剩下的。审阅位检查读关联单的查询是 1 + 50 = 51 次请求，1 点。
- [REST API endpoints for pull requests](https://docs.github.com/en/rest/pulls/pulls)：单独读和列表都给 `head`、`base` 和它们的 SHA，但没写打开着的 PR 的 `base.sha` 什么时候跟着目标分支更新。
- 本地用 Git 2.43 试过：建在别处的 worktree，`git rev-parse --absolute-git-dir` 指到原仓库的 `.git/worktrees/<名字>`；`.git/commondir` 指到别的仓库的 clone，`--absolute-git-dir` 还是自己的 `.git`，`--path-format=absolute --git-common-dir` 才指到别处；`rev-parse` 不认的选项会原样打出来、仍以 0 退出，所以老版本的 `git` 在第 4 行对不上、停下。`--path-format` 是 Git 2.31 加的。

两位的意见没有互相冲突，全部采纳。有几处没照建议的写法做：

- astra-R8-01 建议拿 PR 列表里的 `base.sha` 和 M 比。没这样做：GitHub 没写打开着的 PR 的 `base.sha` 什么时候更新，它停在旧提交上时，比它会让核对一直过不了，只能推新提交、重新审阅。改成最后复核再读一次 `main`：规则集禁止强推（`non_fast_forward`），`main` 只会往前走，两次都读到 M，中间就没变过。astra 举的 `base.sha` 从 M1 变成 M2 的例子，最后复核读到 M2，照样不合并（M-40）；`base.sha` 停在旧提交、`main` 没变的，不拦（M-41）。
- astra-R8-02 没加跨运行的状态，选了第 4 种做法：接受运行之间协调不了，删掉“最多多发一个请求”，写明下一次运行和另一个工作流的运行可能提前发哪些请求（照常从头发，哪个先碰上都有可能）、一次运行里什么时候自动停（第四次等完，或者等不过来），再加上 Owner 的恢复步骤。没存标记的原因照旧：缓存要显式开 `cache-mode: write`，GitHub 警告有缓存投毒的风险；仓库变量或者评论要多给写权限；写标记本身也是一次请求。
- astra-R8-04 第 2 项选了“停止后续写入，保留此前已经成功的操作”：第 3 步照旧先写作废和共用，列现有结果时额度不够就不再列、不再写，第 3 步写好的留着。第 5 项没设结果数的上限：一个提交上的结果比 gate App 每小时的总额度还多，摘要和 `::error::` 写明，由作者推一个新提交解决，算别的 PR 的停止线时不计它。
- 两条判断里的建议也照做了：3.2 说 `GET /rate_limit` 只是概况，API 第 2 节写明以回应头为准、也看不出次级限流；3.4 建议 S-5 加上 `PR_BODY`，已加。

改动最大的是四处：

1. **合并前核对再读 `main` 和这个 PR**（LLD 7.7 第 3、5 步，API 第 5 节，TDD 1.3）：开头读到的 `main` 记作 M；单独读一次这个 PR，要是打开着的，记下 head、来源仓库和目标分支，结果按它们比；PR 列表里这个 PR 要正好出现一次、三项都一样；最后复核除了 R 和写结果的运行，再读一次 `main`（还是 M）和这个 PR（三项没变、还开着）。写明这些读不是同一时刻的快照。第 5 步加上“核对的时候 `main` 更新了”回到第 2 步、PR 还在变从第 1 步再来、脚本自己读失败只重跑脚本（不算三次）。列表里 R 以外的运行缺 `run_attempt`，或者执行次数大于 1 却缺 `run_started_at`，是读失败。
2. **次级限流按 job 剩下的时间等**（LLD 7.3 第 8 步、7.6、4.2，API 第 2 节）：每次等以前按 120 分钟减去已经跑的、再减去 5 分钟算能等多久；哪个请求碰上都算整个运行碰上，后来有请求成功也不说明过去了；写明运行之间不协调，能保证和保证不了的各是什么；两个工作流共用的范围；Owner 的恢复步骤（停用两个工作流、等过最晚的时间、启用、各手动运行一次）。
3. **三份额度同一种停止线**（LLD 7.3 第 5 到 7 步、7.6，API 第 2 节）：剩下的减去留着的，不够这个 PR 剩下几轮最多要的就停。GraphQL 留 20 点，每轮按这次运行里这个查询上一次实际花的点数算，查询带上 `rateLimit`；gate App 留 50 次，按写这个 PR 的 head 和其余 PR 在第 7 步实际要写的次数算，自己 PR 的不过不用写就算 0。分开写开始列以前的估算、列的时候、列完以后的停止线和真用完了；每个提交写之前看够不够写完，不够就不动它；一个 PR 都没开始就停下的不保证收尾。各项保证都写明前提。
4. **认副本**（LLD 第 5、8 节、7.7，TDD 1.4）：更新和启动前核对都先跑同样四行：固定路径、顶层目录、Git 目录、共用的 Git 目录；脚本自己的兜底也先认副本。C-5 按环境分开：Owner 的 Mac 上三个脚本都跑，角色 App 用 `--check`；云端只跑 `merge_check.py` 和 `check_settings.py`，不取角色 App 的私钥。

### Gemini（-neon），第八轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| neon-R8-1 | P3 | 看板同步的 `if` 没跟上 7.1 认 `path` 后面接 `@` 和 ref 的写法 | 看板同步用和 7.1 同一个条件（LLD 4.2）；G-47、B-10 加上 `@main` 的正向用例 | G-47、B-10 |
| neon-R8-2 | P3 | 列表里别的运行缺 `run_attempt` 或 `run_started_at` 时怎么判没写 | 缺 `run_attempt`，或者执行次数大于 1 却缺 `run_started_at`，是读失败，不拼 job 的网址、不当成没被 Re-run；第 1 次执行的不看 `run_started_at`（LLD 7.7 第 3 步，API 第 5 节） | M-43 |
| neon-R8-3 | P3 | 启动前核对少了 `--absolute-git-dir`；第 8 节说和 7.7 的兜底一样不准；9.0 的登记 Review 没提署名 | 同 astra-R8-05；第 8 节改成“和第 5 节的兜底一样（7.7 的不 fetch，是和 `GET /branches/main` 比）”；9.0 第 2 步加上最后一行照第 5 节署名 | C-1c、S-30 |

### ChatGPT（-astra），第八轮

第七轮部分解决的 3 条（R7-03、R7-04、R7-07），由第八轮的编号覆盖，按下表处理。

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| astra-R8-01 | P1 | 合并前核对没确认目标 PR 自己在后来的 PR 列表里还是原样，也没发现核对途中 `main` 更新了 | 单独读一次这个 PR，PR 列表里它要正好出现一次、head、来源仓库和目标分支都一样；最后复核再读一次 `main` 和这个 PR；`base.sha` 不比（见上）；写明不是快照；第 5 步分情况处理（LLD 7.7 第 3、5 步，API 第 5 节）。AC-15、HLD、ADR 0026、流程文档同步 | M-1、M-15、M-39 到 M-42 |
| astra-R8-02 | P2 | 等多久没扣掉 job 已经跑的时间；“最多多发一个请求”推不出来；两个工作流没有共同的停止状态；G-84 的说法旧了 | 能等多久按 job 剩下的时间算；删掉一小时以内和最多一个请求的说法；写明运行之间不协调、碰上一次算整个运行碰上、请求成功不说明过去了、共用的范围；加 Owner 的恢复步骤（LLD 7.3 第 8 步、7.6、4.2，API 第 2 节）。处理记录第七轮一节的旧说法就地更正。AC-15、ADR 0026 同步 | G-84、G-106a、G-106b、G-122 到 G-126、B-35c、B-41 |
| astra-R8-03 | P2 | GraphQL 剩 20 点时能开始，到了第二轮又停下，和“一定算完”对不上 | 20 点是要留到最后的余量：每一轮开始前按剩下几轮要的点数加 20 算，每轮的点数按这次运行里实际花的，查询带上 `rateLimit`；“一定算完”加上别的工作流不用掉额度、实际花的不超过估的两个前提，不满足时写成“没算到”或者按第 8 步处理（LLD 7.3 第 6 步，API 第 2 节） | G-72、G-127、G-128 |
| astra-R8-04 | P2 | 到了 gate App 的停止线不一定够写完“没算到”；结果多的提交让额度恢复以后也一直算不了；第 3 步写过以后“什么都不写”做不到 | 按第 7 步实际要写的算其余 PR，自己 PR 的不过算 0；列的时候按已经列过的 head 在第 7 步要写的次数加 50 停，停下以后不再写、第 3 步写好的留着；每个提交写之前看够不够写完；一个 PR 都没开始就停下的不保证收尾；结果比每小时额度还多的提交写明原因、不计进别的 PR 的停止线；“每个 PR 最后都算得到”加上 gate App 的前提（LLD 7.3 第 5 到 7 步、7.6）。AC-15、ADR 0026 同步 | G-82、G-129 到 G-134 |
| astra-R8-05 | P2 | 启动前核对没认 Git 目录，固定路径上干净、HEAD 正好是 `main` 的 worktree 能过 | 更新和启动前核对都先跑“认副本”四行，第 3 行认 Git 目录，第 4 行认共用的 Git 目录；三个脚本的兜底也先认副本（LLD 第 5、8 节、7.7，API 第 4 节，HLD，ADR 0024、0025、0026，CONTRIBUTING） | C-1c、C-7、M-23、S-30 |
| astra-R8-06 | P2 | C-5 要在云端跑 `submit_review.py` 连 GitHub，和私钥只在 Owner 的 Mac 上冲突 | C-5 按环境分开：Mac 上三个脚本都跑，角色 App 用 `--check`；云端只让 `merge_check.py`、`check_settings.py` 连 GitHub，Review 脚本只跑 `--help` 和单元测试，缺私钥不算不过（ADR 0024，HLD，CONTRIBUTING） | C-5 |
| astra-R8-07 | P3 | 摘要没写第几次执行，G-49 只查了 `external_id` | 完整判定和其余几种摘要都写运行编号和第几次执行（LLD 7.5）；G-49 分开核对摘要和 `external_id`；ADR 0026 同步 | G-49 |
| astra-R8-08 | P3 | 看板同步的 relay 条件、“全量重算”的说法、核对脚本自己限流时怎么办、spec 的两处入口 | 看板同步同 neon-R8-1；流程文档和 LLD 7.3 开头改成全量列出、额度够就都细算，不够按规则分批；核对脚本读失败（含限流）只重跑脚本，不算进三次（LLD 7.7 第 5 步，API 第 5 节，流程文档 6.3 第 9 步）；spec 加上 9.0 和第 11 节第 4 条的补充 | G-47、B-10、M-14，脚本 |

## 第九轮复查

2026-12-28，`0f5bd4c` 送两位复查，做法和前八轮一样：只读的临时副本，互不看对方的结果。Gemini 批准，ChatGPT 要求修改（CR）。原文逐字保存，也贴在了 PR #13 的评论里。

| 审阅方 | 第八轮意见的复查 | 新的 P1 | 新的 P2 | 新的 P3 | 原文 |
| --- | --- | --- | --- | --- | --- |
| Gemini（-neon），审阅方一，批准 | R8-1 到 R8-3，3 条全部已解决；第八轮的 4 处偏离都可以接受 | 0 | 0 | 3 | [github-native-workflow-rereview8-neon.md](../04-reviews/github-native-workflow-rereview8-neon.md) |
| ChatGPT（-astra），审阅方二，需修改 | 8 条里 7 条已解决，R8-04 部分解决，并进 R9-03、R9-04；偏离里 3.4（不设结果数的硬上限）部分接受：超额 head 的处理保留，满额度也做不完的情况还要补（R9-03、R9-04），其余都接受 | 1 | 3 | 3 | [github-native-workflow-rereview8-astra.md](../04-reviews/github-native-workflow-rereview8-astra.md) |

改之前核实的依据：

- [Best practices for using the REST API](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api)：有 `retry-after` 的，过了这么多秒再重试；`x-ratelimit-remaining` 是 0 的，过了 `x-ratelimit-reset`（UTC 的 epoch 秒）再发；都没有的至少等一分钟；还是碰上次级限流的，每次等得更久。合并前核对打印什么时候再跑，按这个写。
- [REST API endpoints for pull requests](https://docs.github.com/en/rest/pulls/pulls)：列表和单独读都给 `title`、`body`、`draft` 和 `labels`（每个带 `name`），所以合并前核对不用多发请求，就能比标题、草稿状态和标签，正文从单独读的回应里取。文档的例子里 `body` 是字符串，没写能不能是 `null`；`meta` 把 `null` 当成空字符串算，两种都一样。
- [REST API endpoints for check suites](https://docs.github.com/en/rest/checks/suites)：默认每次推送都自动建 check suite，可以按 App 关掉（`auto_trigger_checks`）；列 suite 能按 `app_id` 过滤，每页最多 100 个。所以一个 head 上可能有 gate App 的空 suite，列它也要多花一次（TDD G-140）。
- 本地用 Python 3.13 试过 `meta` 的算法：正文是 `null` 和空字符串算出来一样，标签换个顺序一样，标题、正文、草稿状态、标签各改一处，都算出不同的值。

两位的意见没有互相冲突，全部采纳。有几处没照建议的写法做：

- astra-R9-01 建议在结果里放一个稳定的、机器能读的字段，至少比风险等级。没有单独加风险字段，用的是 PR 的指纹 `meta`：把标题、正文、草稿状态和标签一起算成 32 个十六进制字符，放进完整判定的 `external_id`；合并前核对按现在的 PR 用同样的算法算一遍，对不上就是结果算完以后这几项改过。这样风险标签、作者后缀、草稿状态和正文里的关联都比到了，`external_id` 也不会因为标签多、标题长而超过 255 个字符；代价是看不出改的是哪一项，摘要里照样写着标题、草稿状态和标签，供作者对。
- astra-R9-02 建议对新出现的、`run_attempt` 变了的运行按现有规则重新判，也接受保守的做法。选了保守的：最后复核再按同样的条件列一次运行，R 和写结果的运行以外，集合或者 `run_attempt`、`status`、`conclusion`、`updated_at` 有一处不一样，就输出“等一下：核对的时候又有运行”，以 2 退出，不在这一次里重新判。再跑一次脚本时按那时的状态从头核对：被 `if` 跳过的、排队时被顶掉的，到那时再按 M-22、M-21 判，不用再手动运行。一次调用不会循环，也不用逐种想清楚半路的变化怎么判。
- astra-R9-03 第 2 项要修改列现有结果的停止线。停止线没改，改的是停下以后：已经列过的 head 按第 7 步写成“没算到”，下一次运行它们要写 0 次，就能往下列（G-135）。停止线本身保证停下的时候剩下的够写完前面列过的。
- astra-R9-03 第 5 项问 G-134 挡不挡别的 PR 合并。分成两种：容量异常的 head 上的旧通过清掉了（或者本来就没有），运行算成功、带着 `::error::`，别的 PR 照常能合并；清不掉的，运行标成失败，全仓库暂停合并，写明恢复顺序（作者或 Owner 推新提交，对 `main` 手动运行成功，要合并的 PR 从 7.7 第 1 步重来）。清不掉的不算成功：那样规则集会一直认那个 head 上的旧通过，而“写不完就标成失败”是前几轮定下的。
- astra-R9-04 第 4 项允许记录不知道时接着算别的 PR，但要写明没有完整的收尾保证。做法是重列一次以后还不知道的 head 整个不参加：不细算，第 7 步不写，算停止线时不计，运行标成失败，摘要写明它上面可能还留着旧的通过。别的 PR 的停止线只按知道的 head 算，不会把不知道的成本当成低的；不知道的 head 这次本来就不写，不用给它留额度。

改动最大的是四处：

1. **结果带 PR 的指纹，合并前核对比它**（LLD 7.2、7.5、7.7 第 3、5 步，API 第 2、5 节，TDD G-141、G-142、M-1、M-44）：完整判定的 `external_id` 末尾加 `;meta=<32 个十六进制字符>`，按最后一轮单独读的 PR 的标题、正文、草稿状态和标签算；细算时 PR 列表里的标题、草稿状态和标签要和单独读的一样，不一样就当成还在变，再读一轮。合并前核对：这个 PR 要打开着、不是草稿、正好带一个风险标签，按单独读的算出的 `meta` 要等于结果里的；PR 列表里的它，标题、草稿状态和标签也要和单独读的一样；最后复核再读这个 PR，`meta` 也不能变。
2. **最后复核再列一次运行**（LLD 7.7 第 3 步，API 第 5 节，TDD M-15、M-45）：R 和写结果的运行照旧直接读；再按同样的条件列一次运行，比运行的集合和每个运行的 `run_attempt`、`status`、`conclusion`、`updated_at`，不一样的输出“等一下”，再跑一次脚本从头核对。写明最后一次列以后才出现的、列表里还没显示出来的运行检查不到。
3. **三种不够，列结果停下以后收尾，容量异常**（LLD 7.3 第 5 到 7 步、7.6、7.7 第 5 步，TDD G-82、G-132、G-134 到 G-137、G-143）：分成临时不够（分批）、容量异常（满额度也做不完）和收尾不可靠三种。列现有结果到了停止线就不再列、不细算，已经列过的 head 按第 7 步写成“没算到”。列完以后，`limit` 减去这次列结果花的次数、再减 50，不够写某个 head 的，是容量异常：不细算，细算别的 PR 以前先按第 7 步写它，`::error::` 和摘要写明提交、PR、结果数、列结果花的次数和 `limit`，要作者推新提交；处理结果见上面的偏离。还没列完、列结果花的就超过 `limit` 减 50 的，是整个仓库的容量异常，交给 Owner。
4. **列不出结果的 head 重列一次**（LLD 7.3 第 4、6、7 步，API 第 2 节，TDD G-83、G-91、G-138 到 G-140）：所有 head 列过一遍以后、算第一个停止线以前，列失败的重列一次（照样先看列结果的停止线，花的次数算进去）；成功的按列到的算停止线，还失败的记成“不知道”。记录分成三种：列到了有结果、列到了没有、不知道。中途重新分组才要列的 head，先列，再重算停止线。

### Gemini（-neon），第九轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| neon-R9-1 | P3 | `submit_review.py` 的 R-11 没跟上认副本的四行兜底，引用也漏了 C-7 | R-11 加上不是固定路径、建在固定路径上的 worktree、借用别的仓库的 `commondir`、`git fetch origin main` 失败，都拒绝运行，不换令牌、不发请求；引用改成 C-1a 到 C-7 | R-11 |
| neon-R9-2 | P3 | spec、HLD 和 ADR 0026 还有“重算一遍”“全量重算”的说法；spec 的合并前核对没写最后复核 | spec 第 2 节第 6 条、HLD 第 2 节第 5 条和第 6 节、ADR 0026 的决定和“运行在 `main` 上”那一条，改成列出全部、额度够就都重算、不够分批；“定时的全量重算”改成定时任务从头重算（HLD 第 1 节、LLD 7.1、TDD 第 6 节）；spec 补上最后复核和指纹 | 全文搜“全量重算”“重算一遍”，只剩处理记录和 ADR 0026 状态里记的历史 |
| neon-R9-3 | P3 | 次级限流说“三个令牌”“三份令牌”，其实是两个令牌、三份额度 | LLD 7.3 第 8 步、API 第 2 节、G-84、G-124、ADR 0026 改成这次运行用的令牌都不发（两个令牌、三份额度）；看板同步的 B-41 本来就对 | 全文搜“三个令牌”“三份令牌”，只剩处理记录 |

### ChatGPT（-astra），第九轮

第八轮部分解决的 R8-04，由 R9-03、R9-04 覆盖，按下表处理。

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| astra-R9-01 | P1 | 合并前核对读到了风险标签升级，仍可能按普通风险的旧结果放行；标题、草稿状态也没比 | 结果带 `meta`（上面第 1 处）；PR 不是草稿、正好带一个风险标签；单独读、列表、最后复核三处都比；对不上的按 PR 还在变，从 7.7 第 1 步重来，审阅条件跟着变了的先满足它（LLD 7.7 第 5 步）；AC-15、HLD、spec、ADR 0026 同步 | M-1、M-44、G-141、G-142 |
| astra-R9-02 | P2 | 最后复核只重读 R 和写结果的运行，别的运行在核对途中被 Re-run、新建了失败的运行，发现不了 | 上面第 2 处，偏离见上；写明最后一次列以后的空档 | M-15、M-45 |
| astra-R9-03 | P2 | 列现有结果的停止线在满额度下也可能一直停着（G-130 加第 6 个 head；一个 head 4,900 个自己的不过）；超额 head 的诊断不全；G-134 挡不挡别的 PR 合并没写 | 上面第 3 处，偏离见上：G-130 加第 6 个 head，第一次运行写完前 5 个，下一次列得完、照常细算；4,900 个自己的不过的，按容量异常报，不用写，运行不失败；正好 5,000 个的认得出；G-134 分成清得掉和清不掉两种 | G-82、G-132、G-134 到 G-137、G-143 |
| astra-R9-04 | P2 | 列现有结果失败的 head 不知道要写几次，停止线算不准 | 上面第 4 处，偏离见上；重列花的次数算进去，之后重算停止线 | G-83、G-91、G-138 到 G-140 |
| astra-R9-05 | P3 | 合并前核对碰上没有恢复时间头的次级限流，不知道打印什么 | 按 GitHub 的建议：`retry-after` 加上回应的 `Date`；`x-ratelimit-remaining` 是 0 时的 `x-ratelimit-reset`；两个都有取晚的；都没有的至少过 60 秒，再碰上依次过 120、240、480 秒，脚本不存状态，由作者照着做（LLD 7.7 第 3 步，API 第 5 节） | M-14 |
| astra-R9-06 | P3 | 几处入口还像每次都细算完所有 PR；两次读 `main` 的说法、快照的空档只写了最后复核以后 | 同 neon-R9-2，G-46 也改了；LLD 7.7 和 API 第 5 节写明两次直接读到的都是 M 只是没观察到变过，靠规则集一直有效；快照的空档写到读的顺序中间（某一项读完以后才改的，最后一次列运行以后才有的运行） | G-46 |
| astra-R9-07 | P3 | 非完整结果的摘要没逐项写 head、目标分支和读取时间；R-11 没补认副本的反例 | 非完整摘要写明涉及的 PR、目标分支、head、`main`、运行编号、第几次执行和读取时间，没读的写“未读取”；`shared` 的 PR 和目标分支写 `-`，另列出共用的几个 PR 和它们的目标分支；`pending` 分开写这次写的时间和排队用的 `read`（LLD 7.5）；R-11 同 neon-R9-1 | G-49、R-11 |

## 第十轮复查

2026-12-28，`b9f29af` 送两位复查，做法和前九轮一样：只读的临时副本，互不看对方的结果。Gemini 批准，ChatGPT 要求修改（CR）。原文逐字保存，也贴在了 PR #13 的评论里。

| 审阅方 | 第九轮意见的复查 | 新的 P1 | 新的 P2 | 新的 P3 | 原文 |
| --- | --- | --- | --- | --- | --- |
| Gemini（-neon），审阅方一，批准 | R9-1 到 R9-3，3 条全部已解决；第九轮的 5 处偏离都可以接受 | 0 | 0 | 3 | [github-native-workflow-rereview9-neon.md](../04-reviews/github-native-workflow-rereview9-neon.md) |
| ChatGPT（-astra），审阅方二，需修改 | 7 条里 6 条已解决，R9-03 部分解决，并进 R10-01 到 R10-03；偏离里 3.1、3.2、3.5 接受，3.3 部分接受（G-135 的修复成立，“停下就一定写得完”不成立），3.4 原则接受、成败条件还要统一 | 0 | 3 | 4 | [github-native-workflow-rereview9-astra.md](../04-reviews/github-native-workflow-rereview9-astra.md) |

改之前核实的依据：

- [Rate limits for the REST API](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)：GitHub App 的安装令牌用的是“安装的”额度，每小时至少 5,000 次，最多 12,500 次；没写同一个安装换出来的几个令牌是不是各算各的。回应头 `x-ratelimit-resource` 是“这个请求算在哪一份额度上”。所以开头核对读安装能访问的仓库那 1 次，先按占 gate App 的额度算，上线后按 E-22 用这个头实测。
- astra 的几个反例逐个按 LLD 重算过，数都对得上：共用的 head 每次写 1 次、加上 4,897 个自己的不过，按第十版的公式不算容量异常，实际每次差 1 次；1,651 个 head 按每个 3 次预估是 5,003 次，实际要的远少于 5,000；关掉的 PR 7 天内照样要列；5 个 head 各 990 个通过时只写得了 4 个；6,000 个别的 PR 的不过在第十版里同时对上“要改写”和“不让运行失败”两条。

两位的意见没有互相冲突，全部采纳。有几处没照建议的写法做：

- astra-R10-01 要求分开算稳定的容量和这次的额度，把每次都有的写入算进去、偶发的不算。单个 head 这一层没再修公式，换成了固定的上限：一个 head 上本 App 的结果超过 1,000 个就是容量异常，不看额度，也不看别的 head。这样共用的写入、开头核对、偶发的重列都影响不到认不认它，G-137 的边界也不再随这些变。astra 允许更保守的诊断，前提是恢复办法做得到：上限比按额度算的严（比如 1,500 个自己的不过，满额度其实算得了），恢复办法是推一个新提交，新的 head 上没有旧结果。正常一个 head 上只有一两个结果，第 5 步只在没有结果时新建，所以这个上限碰不到正常的 PR。稳定容量和本次额度的区分放在整个仓库这一层（下面第 2 处）。
- astra-R10-02 第 2 项给了两条路：逐步预读，或者定成仓库规模的上限。选了逐步预读：不再按 head 数预估，每列一个 head 以前照停止线看一次，第一个 head 以前只要剩 50 次。仓库规模的问题交给“整个仓库的容量”，它按实际列的页数算，把打开着的、7 天内关闭的、fork 来的、共用的 head 都算进去（每个 SHA 只列一次）。
- astra-R10-03 让选第三类（没有旧通过、只有别的 PR 的不过）放行还是失败。选了放行：容量异常的 head 只要上面不留通过，第 7 步“全部改成这个 PR 的没算到”不适用，别的 PR、别的目标分支的不过留着；运行成败只看还有没有通过，三种情况各一个结论。改通过也允许只改一部分，改好的下一次不用再改，所以通过太多的也会在几次运行里改完，不必等作者；改完以前运行失败、全仓库暂停合并，和第十版一样。
- neon-R10-1 建议整个仓库的容量异常无论列没列完都报一次，并把运行标成失败。报一次照做了（列完的、没列完的都按同一个式子算，没列完的用已经列过的 head）；列完的不因为这一条失败：这时每个打开着的 PR 照样写好了，“运行成功就没有留下的旧通过”还成立，失败只会让别的 PR 也合不了。它的意思是不再保证每个 PR 都轮得到，所以加 `::error::`、写明 Owner 怎么恢复。没列完的照旧失败。
- neon-R10-2 第 1 项给了两条路：第 3 步的 head 也报容量异常，或者删掉括号里的说法。选了前者：关闭的、fork 来的、共用的 head 结果超过 1,000 个，同样只改通过，`::error::` 分开写恢复办法。

改动最大的是四处：

1. **容量异常改成固定上限，只改通过**（LLD 7.3 第 3 到 7 步、7.6、7.7 第 5 步，API 第 2 节，TDD G-134、G-136、G-137、G-144、G-149、G-150）：一个 head 列全了、上面本 App 的结果超过 1,000 个，就是容量异常，第 3、4 步的 head 和第 5 步重新分组换上的 head 都这样认。不细算，不排队，算别的停止线时不计；只把通过改成不过，逐个改，剩 50 次就停，没收到回应的不重新列，下一次接着改；每次运行都加 `::error::`，要作者推新提交，第 3 步的 head 另写恢复办法。运行成败只看上面还有没有通过。
2. **整个仓库的容量**（LLD 7.3 第 6 步、7.6，API 第 2 节，TDD G-143、G-144 到 G-148、E-22）：开头核对的 1 次，加列这些 head 要的页数（按列成功那次实际要的，报错和重列多花的不算），加共用的 head 每次要写的，加其余 head 里结果最多的那个，再加 50，不超过 `limit`，就能证明每个 PR 最后都算得到：一次性的花费做完以后，每次运行列完还剩至少“结果最多的 head 加 50”，排在最前面的 PR 过不了停止线时，每次至少把一个别的 head 改成“没算到”，几次以后它就过得了。超过时加 `::error::`，摘要写各项的数和最贵的 head，由 Owner 处理：结果多的推新提交马上见效，关 PR 要等关了满 7 天才不再列；恢复以后手动运行一次，看各项加起来不超过 `limit`、没有这条 `::error::`、运行成功。
3. **列现有结果不预估，停下以后照实写**（LLD 7.3 第 6 步，TDD G-82、G-119、G-129、G-145、G-146）：按 PR 编号定列的顺序（第 3 步的 head 先列）；去掉“要列的 head 数的三倍加 50”，第一个 head 以前只要剩 50 次。停下以后按列的顺序写，停止线只保证最后一个 head 以前的够写（最后那个 head 列起来不超过 50 次时），最后那个可能写不完；下一次能不能列得更远，用整个仓库的容量判断，够就能证明每次不是多列几个、就是至少写好一个。
4. **合并前核对收口**（LLD 7.2、7.7 第 1、3 步，API 第 2、5 节，TDD M-46、M-47，PR 模板）：标签按名字的集合比；最后复核再列运行时先按第一次列的规矩认字段，缺 R、缺写结果的运行、缺 `run_attempt` 都是读失败，以 1 退出；直接读的没变、再列时 R 或写结果的运行才变了的，照样不合并；能保证的范围收窄到规定要比的字段、出现在回应里的运行；PR 模板的合并前两条改成照做不勾，最后一次手动运行以后不再改正文。

### Gemini（-neon），第十轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| neon-R10-1 | P3 | 整个仓库的容量异常只认“还没列完”；最后一个 head 刚好列完、列的花费到了 `limit` 减 50 时，每个 head 都会被当成单个的容量异常；开头的预估超了也报不出来 | 单个 head 的容量异常改成看结果数，不再拿 `limit` 减列的花费比，所以不会误报；整个仓库的容量列完、没列完都算，偏离见上；开头的预估去掉了（上面第 2、3 处） | G-148、G-143、G-146 |
| neon-R10-2 | P3 | 括号里“PR 已经关了的，先重开”和容量异常只管要细算的 head 对不上；细算以前清容量异常的那一批没写写前看版本 | 第 3 步的 head 也按容量异常认，恢复办法分开写，偏离见上；“写之前先看版本”和共同读取里加上改容量异常的 head 上的通过这一批（各 1 次 REST） | G-150、G-134、G-149 |
| neon-R10-3 | P3 | 重新分组换上结果多的 head 后，gate App 停止线不够的情况没有用例；单独读和列表比标签没说不看顺序；最后复核再列运行时缺字段、缺 R 的退出码 | 加 G-149（换上的 head 上 900 个结果，停止线不够停在这个 PR；1,200 个的按容量异常）；LLD 7.2、7.7 和 API 第 2、5 节写明标签按名字的集合比；再列运行先认字段，缺 R、缺写结果的运行、缺 `run_attempt` 都以 1 退出 | G-149、M-47 |

### ChatGPT（-astra），第十轮

第九轮部分解决的 R9-03，由 R10-01 到 R10-03 覆盖，按下表处理。

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| astra-R10-01 | P2 | 容量异常的公式漏了每次都有的写入（共用的 head），没算开头核对可能占的那 1 次，又把偶发的重列当成每次都有的 | 上面第 1、2 处，偏离见上：单个 head 按结果数认；整个仓库的容量把开头核对、共用每次要写的算进去，列的页数只按列成功那次要的算；开头核对占不占额度由 E-22 实测 | G-144、G-137、E-22 |
| astra-R10-02 | P2 | 开头的预估在满额度下也可能一直失败；G-143 关 PR 不一定马上见效；停下以后的收尾保证写得太满 | 上面第 2、3 处，偏离见上：去掉预估，逐个列；恢复办法写明关了的 PR 7 天内照样要列，推新提交马上见效，给 Owner 判断恢复了没有的几条；收尾分成前面的写得完、最后一个可能写不完，能不能往下列用整个仓库的容量判断 | G-146、G-147、G-145、G-82、G-132、G-135、G-143 |
| astra-R10-03 | P2 | 容量异常的 head 没有旧通过、但有别的 PR 的不过时，“要改写”和“不让运行失败”冲突；G-134 的结果和列的顺序有关 | 上面第 1 处，偏离见上：只改通过，成败只看还有没有通过，三种情况各一个结论；按 PR 编号定列的顺序，G-134 分两种顺序写清第一次、第二次运行各怎样，A 什么时候能合并 | G-134、G-150 |
| astra-R10-04 | P3 | API 说列失败的都等所有 head 列过再列一次，比 LLD 宽 | API 第 2 节按步分开写：第 3 步的不重新列，第 4 步的列过一遍再列一次，第 5 步换上的只列一次，没收到回应时重新列（容量异常的不重新列）；LLD 第 3 步也写明不重新列；G-83 加上共用的 head 列报错 | G-83 |
| astra-R10-05 | P3 | 指纹和运行列表的几处说法比实际能看到的宽 | LLD 7.7 第 3 步改成出现在最后一次列的回应里的运行才认得到；“指纹一样”改成现在读到的和算结果时读到的一样、改了又改回去的看不出（spec、HLD、ADR 0026、AC-15）；“都拦得住”限定在规定要比的字段（LLD 7.7、API 第 5 节）；加 M-46：直接读没变、再列时才变的照样不合并 | M-46 |
| astra-R10-06 | P3 | PR 模板里合并前那一条是勾选框，勾了会改正文、改 `meta` | 合并前、合并时两条改成照做不勾，写明自查在手动运行以前勾好、之后不再改正文；LLD 7.7 第 1 步、流程第 9 步、ADR 0026 同步 | 文档检查脚本（PR 模板的标题齐全） |
| astra-R10-07 | P3 | AC-3 说定稿时建里程碑，流程写的是领取时建 | AC-3、spec、HLD、LLD 4.2、ADR 0025 都改成 Claude 领取时建，定稿了还没领取的留在需求池；加 B-42 | B-42 |

## 第十一轮复查

2026-12-28，`4b5d899` 送两位复查，做法和前十轮一样：只读的临时副本，互不看对方的结果。Gemini 批准，ChatGPT 要求修改（CR）。原文逐字保存，也贴在了 PR #13 的评论里。

| 审阅方 | 第十轮意见的复查 | 新的 P1 | 新的 P2 | 新的 P3 | 原文 |
| --- | --- | --- | --- | --- | --- |
| Gemini（-neon），审阅方一，批准 | R10-1 到 R10-3，3 条全部已解决；第十轮的 5 处偏离都可以接受 | 0 | 0 | 3 | [github-native-workflow-rereview10-neon.md](../04-reviews/github-native-workflow-rereview10-neon.md) |
| ChatGPT（-astra），审阅方二，需修改 | 7 条里 5 条已解决，R10-01、R10-02 部分解决，没闭环的部分并进 R11-01、R11-02；偏离里单个 head 的固定上限接受，整个仓库容量的公式当充分条件暂不接受，其余 4 处接受 | 0 | 2 | 4 | [github-native-workflow-rereview10-astra.md](../04-reviews/github-native-workflow-rereview10-astra.md) |

改之前核实的依据：

- astra 的两个反例按 LLD 重算过，数都对得上：目标分支 150 个字符时，完整判定的 `external_id` 有 315 个字符，“没算到”也有 291 个，都超过 255，`base` 只能写 `-`，下一次认不出，B 上的 900 个每次都要改写，A 的停止线 1,850 一直过不了剩下的 975；五个共用的 head 列完、写完以后剩 51 次，H 要 61 页，按列过的算容量正好 5,000，加上 H 是 5,061，满额度每次都停在 H 上。
- 按第十二版再算：带 `meta` 的 `external_id` 最长 237 个字符（PR 编号 7 位、目标分支 64 个字符、运行编号 13 位、第几次执行 2 位）；目标分支写成标识以后，第二次运行 A 的停止线降到 950，不超过 975（G-151）；H 那个输入按下限算是 5,003，第一次就报不够（G-152）。
- `git check-ref-format --branch` 实测：带 `~` 的分支名不合法，带 `;`、`=` 和中文的合法。所以 `~` 开头的标识不会和照写的分支名撞上，带 `;`、`=` 的分支名要写成标识，才不会打乱 `external_id`。
- 第 2 步本来就按 `sort=updated` 读关闭的 PR、读到更新时间早于 7 天前为止；astra 指出关了以后还有更新时，最后更新的时间会晚于关闭的时间，恢复说明照第 2 步的口径改。

两位的意见没有互相冲突，全部采纳。有两处没照建议的写法做：

- astra-R11-01 给了三条路：固定长度的标识、排除出正常排队另外处理、把每次都要的重写算进整个仓库的容量。选了第一条：第 7 步写一次以后下一次就认得出，容量的公式不用改，长目标分支的 PR 也照常细算，不再判不过。另外把带 `;`、`=`、中文这类字符的分支名也写成标识，照写的只限英文字母、数字和 `.`、`_`、`/`、`-`，不超过 64 个字符。255 个字符的上限留着当断言，按这个写法碰不到，碰到了就不写、运行标成失败。
- astra-R11-02 第 2 项说，能从分页信息确认还有剩余页时，可以再加上已知的最低费用。只加了“每个没列全的 head 至少还有 1 页”，没按回应里的计数去推还要几页：这样下限一定成立，也够证明满额度还停在同一处就是不够；推页数要多依赖回应里的计数，收益不大。

改动最大的是三处：

1. **目标分支写成标识**（LLD 7.3 第 4 步、7.5、7.7 第 3 步，API 第 2 节，AC-15、HLD、ADR 0026，TDD G-65、G-87、G-151）：分支名只有英文字母、数字和 `.`、`_`、`/`、`-`，不超过 64 个字符的照写；别的写 `~` 加 SHA-256 的前 32 个十六进制字符。排队、第 7 步认自己的结果、合并前核对都先把现在的目标分支换成标识再比，所以写好的“没算到”下一次要写 0 次，整个仓库容量的证明对长目标分支也成立。
2. **列现有结果每读一页以前看停止线**（LLD 7.3 第 5、6 步，API 第 2 节，TDD G-82、G-119、G-132、G-140、G-143、G-149、G-153）：停止线和以前一样，从每个 head 以前看一次改成每页以前看一次；停在中间的 head 没列全，记成“不知道”，不写。停下的时候至少还有“最后看停止线时已经列全的 head 要写的”加 49：其中的普通 head 都写得完，容量异常的只改到剩 50 次为止。第 5 步重新分组换上的 head，开始新的一轮以前就列，列它也按页看停止线。
3. **整个仓库的容量分三种**（LLD 7.3 第 6、8 步、7.6，AC-15、HLD、ADR 0026，TDD G-145、G-147、G-148、G-152、G-154、E-22）：都列全了、不超过 `limit` 是够；超过，或者没列全、下限也超过，是不够，加 `::error::`，写明停在哪个 head、读了几页、每次都要花的有多少；没列全、下限不超过的是判断不了，只写在摘要里。写明为什么判断不了不会一直判断不了：输入不变、满额度时，停在中间的运行要么做了一次性的写，要么下限超过 `limit`。gate App 碰上主要限流时，用已经记下的照样算一遍，不再发请求。恢复办法改按关闭的 PR 最后更新的时间。

另外：G-148 排在最前面的 PR 要 980 加第 451 个的 1 再加 50，是 1,031（原来漏了那 1）；按 astra 5.7 和 5.8.3，E-22 加上实测以后的端到端用例，“每个 PR 最后都算得到”的前提加上共同读取以后 REST 还够一个 PR（G-118 第三种）。

### Gemini（-neon），第十一轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| neon-R11-1 | P3 | 共用的容量异常提交，只关掉多余的 PR 恢复不了 | 恢复办法改成共用的几个 PR 都推新提交（要关的先推再关）；只关掉多余的，留下的 PR 照样是容量异常，改按要细算的 PR 报，它推了以后，关掉的那几个到最后更新的时间早于 7 天前为止照样要列（LLD 7.3 第 6 步） | G-150 |
| neon-R11-2 | P3 | 重新分组换上没列过的 head，先列它的时机没写明，可能白读一轮 | 第 5 步写明开始新的一轮以前先列换上的 head，容量异常、停止线不够、没列全的这一轮都不读；列它也每读一页以前看停止线（其余没算的 PR 第 7 步要写的加 50）；API 第 2 节同步 | G-149（调用顺序；第三种没列全） |
| neon-R11-3 | P3 | 合并前核对没写 R 自己缺 `run_attempt` 怎么办；标签只是顺序不同没有正向用例 | R 的详情、第一次列和最后复核再列时，缺 `run_attempt` 或者它不是正整数，都是读失败，以 1 退出（LLD 7.7 第 3 步，API 第 5 节）；G-142、M-44 加标签只是顺序不同、照常通过的用例 | M-43、M-47、G-142、M-44 |

### ChatGPT（-astra），第十一轮

第十轮部分解决的 R10-01、R10-02，没闭环的部分在 R11-01、R11-02 里，按下表处理。

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| astra-R11-01 | P2 | `external_id` 超过 255 个字符时 `base` 写 `-`，下一次认不出，长目标分支的 PR 每次都要改写，整个仓库的容量会误判 | 上面第 1 处，偏离见上：目标分支写成标识，不再判不过，255 留作断言 | G-87、G-65、G-151 |
| astra-R11-02 | P2 | 没列全时按列过的算只是下限；每个 head 以前只看一次停止线，满额度也可能一直停在一个 head 中间；主要限流时不给容量诊断 | 上面第 2、3 处，偏离见上：每页以前看停止线；容量分够、不够、判断不了，下限按每个没列全的 head 至少还有 1 页算；写明判断不了为什么不会一直判断不了；不够时写明停在哪个 head；gate App 主要限流时用已经记下的算 | G-152、G-154、G-143、G-145、G-147 |
| astra-R11-03 | P3 | 停下以后“最后那个 head 不超过 50 次，前面的都写得完”对容量异常的 head 不成立 | 收窄成停下以前最后一次看停止线时已经列全的普通 head 都写得完，容量异常的只改到剩 50 次为止；加普通和容量异常混排的用例 | G-153 |
| astra-R11-04 | P3 | 回看按最后更新的时间，恢复说明写的是关了满 7 天；共用的解除以后要重新判断 | LLD、API 第 2 节、ADR 0026、CHANGELOG 都改成最后更新的时间早于 7 天前（关了以后又有更新的，从那次算起）；共用的容量异常解除以后按留下的 PR 重新认（同 neon-R11-1） | G-147、G-150、G-86 |
| astra-R11-05 | P3 | AC-15 说几个结果都更新成一样、没收到回应先重新列，漏了容量异常的例外 | AC-15 加上“容量异常以外”和“容量异常的提交不重新列”，重新列一次限定在第 4 步，第 5 步换上的只列一次 | 人工（对照 LLD 7.3 第 3 到 6 步和 API 第 2 节） |
| astra-R11-06 | P3 | LLD 7.5 说指纹比得出改没改过，比实际能看到的强 | 改成合并前重新读、按同样的算法算，比的是这次读到的和完整判定读到的一样不一样，改了又改回去的比不出来 | 人工 |

## 第十二轮复查

2026-12-28，`ddec994` 送两位复查，做法和前十一轮一样：只读的临时副本，互不看对方的结果。Gemini 批准，ChatGPT 要求修改（CR）。原文逐字保存，也贴在了 PR #13 的评论里。

| 审阅方 | 第十一轮意见的复查 | 新的 P1 | 新的 P2 | 新的 P3 | 原文 |
| --- | --- | --- | --- | --- | --- |
| Gemini（-neon），审阅方一，批准 | R11-1 到 R11-3，3 条全部已解决；第十一轮的 2 处偏离都可以接受 | 0 | 0 | 1 | [github-native-workflow-rereview11-neon.md](../04-reviews/github-native-workflow-rereview11-neon.md) |
| ChatGPT（-astra），审阅方二，需修改 | R11-01 到 R11-06，6 条全部已解决；第十一轮的 2 处偏离都可以接受 | 0 | 1 | 5 | [github-native-workflow-rereview11-astra.md](../04-reviews/github-native-workflow-rereview11-astra.md) |

改之前核实的依据：

- astra 的 R12-01 反例按 LLD 重算过，数都对得上：第一次实际列 57 页，容量正好 5,000，算成够；B 新建“没算到”以后，第二次起列 58 页，容量 5,001，细算前剩 50 次，过不了 51 的停止线。GitHub 的 Check suites 文档写明默认新建 check run 时顺带建 suite，LLD 第 6 步“列现有结果”本来就按 suite 一页、每个 suite 里的检查一页算，所以没有 suite 的 head 第一次写了以后确实多一页。
- 只有“上面没有 suite、要新建结果”这一种会让页数因为 gate 自己的写变多：已经有 suite 的（包括空的）新建结果进的是原来的 suite；更新已有的结果不改变个数；一个 suite 里同名检查超过 1,000 个时 GitHub 删旧的，不会另建 suite。
- 两位的意见没有互相冲突。Gemini 认为容量证明成立、没提这一页，ChatGPT 指出了，按 ChatGPT 的改。

全部采纳，没有偏离：R12-01 按 astra 要求修改的第 1 到 3、5、6 项改，第 4 项（建了以后先标成“待确认”）不需要：页数已经按建了以后的算，这次算出够就不会因为 gate 自己的写变成不够。

改动最大的是两处：

1. **列的页数按 gate 第一次写了以后的算**（LLD 7.3 第 6 步“整个仓库的容量”和“为什么够了就保证得了”、API 第 2 节，AC-15、HLD、ADR 0026，TDD G-155）：上面还没有 gate App 的 suite、这次或者以后要新建结果的 head（要细算的、共用的）按 2 页算；已经有 suite 的、不用新建结果的照实际的算。反例第一次就报不够；少一次稳定费用的对照输入三次都是够，A、B 都轮得到。
2. **容量的三种结论覆盖 PR 列表没读全**（LLD 7.3 第 6 步，TDD G-68）：够要求第 2 步的两份 PR 列表都读全了；关闭的 PR 列表没读全、gate App 在知道要列哪些 head 以前碰上主要限流的，下限超过 `limit` 是不够，不然是判断不了，不另外发请求。

另外：证明按的额度模型写明前提，回应头和记下的花费对不上时摘要另写一行，不改判容量（R12-02，E-22 录相邻三个请求的四项回应头）；写了没收到回应以后重新列用停止线留的 50 次（R12-04，G-120 加剩 53 次的输入）；G-87 写明超长样本配 64 个字符照写的分支，加 255、256 的边界；G-153 第一个 head 改成两个 suite；目标分支的标识只认 ASCII，合并前核对加 M-48。TDD 从 341 个增加到 343 个（G-155、M-48）。

### Gemini（-neon），第十二轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| neon-R12-1 | P3 | 合并前核对没有换算目标分支标识的单测；直写字符集要严格按 ASCII | LLD 7.5 写明直写只认 ASCII（`re.fullmatch(r"[A-Za-z0-9._/-]{1,64}", 分支名)`，不用 `\w`、`str.isalnum()`），排队、第 7 步和合并前核对用同一个函数；API 第 5 节写明 `base.ref` 按 7.5 换算再比 | M-48 |

### ChatGPT（-astra），第十二轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| astra-R12-01 | P2 | 给没有 suite 的 head 第一次建检查会多出一页，容量先算成够、下一次变成不够，恢复验收也会提前算恢复 | 没有 suite、要新建结果的 head 按建了以后的 2 页算；“为什么够了就保证得了”补上这一条；AC-15、HLD、ADR 0026、API 第 2 节同步 | G-155（反例连跑三次、两组对照） |
| astra-R12-02 | P3 | 证明假定每个请求正好扣 1 次、余额精确，GitHub 不保证 | LLD 写明这几段证明按的额度模型；实际照回应头停，对不上时摘要另写一行，不改判容量；API 第 2 节写明回应头的剩余数会跳动 | E-22 |
| astra-R12-03 | P3 | API 的 237 没写字段位数；G-87 的 40 位运行编号没说配哪种分支 | API 第 2 节补上位数前提；G-87 写明配 64 个字符照写的分支，加 31 位（255，照常写）、32 位（256，不写）、40 位（264）和换算后 233 的对照 | G-87 |
| astra-R12-04 | P3 | 写了没收到回应以后重新列，怎么用留着的 50 次没写 | LLD 第 5 步写明重新列用停止线留的 50 次、不再另留 50，每页以前剩下的要多于还要写的次数，不够按“重新列也报错”处理；API 第 2 节同步 | G-120 |
| astra-R12-05 | P3 | G-153 一个 suite 里 1,001 个同名检查，超出 GitHub 每个 suite 1,000 个的限制 | 改成两个 suite，分别 1,000 个和 1 个，列的次数和后面的数都不变 | G-153 |
| astra-R12-06 | P3 | PR 列表本身没读全时，容量的三种结论没写 | 够要求两份 PR 列表都读全；没读全的只按已经知道的算下限，超过是不够，不然是判断不了；不另外发请求 | G-68 |

## 第十三轮复查

2026-12-28，`515ae6a` 送两位复查，做法和前十二轮一样：只读的临时副本，互不看对方的结果。两位都要求修改（CR），各有 1 条 P2。原文逐字保存，也贴在了 PR #13 的评论里。

| 审阅方 | 第十二轮意见的复查 | 新的 P1 | 新的 P2 | 新的 P3 | 原文 |
| --- | --- | --- | --- | --- | --- |
| Gemini（-neon），审阅方一，需修改 | R12-1 已解决；astra-R12-01 第 4 项不做可以接受 | 0 | 1 | 2 | [github-native-workflow-rereview12-neon.md](../04-reviews/github-native-workflow-rereview12-neon.md) |
| ChatGPT（-astra），审阅方二，需修改 | R12-02 到 R12-06 已解决，R12-01 部分解决（没闭环的部分就是 R13-01、R13-02）；第 4 项不做可以接受 | 0 | 1 | 5 | [github-native-workflow-rereview12-astra.md](../04-reviews/github-native-workflow-rereview12-astra.md) |

改之前核实的依据：

- astra 的 R13-01 按 LLD 7.3 第 6 步的停止线重算过，它说得对：第三种输入第一次写完 A 剩 51 次，B 的停止线是写 B 的 1 次、其余没算的 0 次再加 50，正好 51，相等不停，应该接着细算 B。TDD 原来写的第 7 步给 B 新建“没算到”和同一条用例第二次的算法对不上。Gemini 和作者原来都照 TDD 的叙述算，没发现。
- Gemini 的 R13-1 和 astra 的 R13-02 是同一件事，数也一样：第十三版规定没有 suite、要新建结果的 head 按 2 页算，G-145 第二次、G-148、G-152 还按 1 页。带容量数字的其余用例逐条扫过，没有别的受影响；G-145 第一次的 1,097 和 E-22 的 5,982（第 451 个 head 没列到时的下限）不用改。级别两位不同（P2、P3），按 P2 处理，合并前改完。
- 两位的意见没有互相冲突。

全部采纳，没有偏离。改动最大的是两处：

1. **G-155 第三种输入的三次运行**（R13-01）：写明 A、B 细算后都是不过，REST 和 GraphQL 都够、没有手动的 PR，读取时间严格递增。第一次细算 A（停止线 52，剩 51）再细算 B（停止线 51，剩 50），没有第 7 步；第二次 A 读得更早，先算 A，剩 50，B 够不着；第三次先算 B。三次容量都是 5,000。另加 B 是通过的对照：第二次 A 的停止线 52 大于剩下的 51，谁都不算，第 7 步改 B；第三次算 A。
2. **三个老用例跟上 2 页的算法**（R13-1、R13-02）：G-145 第二次是 57 页（实际读 56 页）、1,098；G-148 是 4,952 页（实际读 4,951 页）、5,983；G-152 只让 H 的作者推新提交是 1 加 54 加 2 加 4,894 加 1 再加 50，是 5,002。三条的够不够都不变。

另外：写了没收到回应以后重新列，每页以前剩下的要多于还没写的次数，没收到回应的那一个也算 1 次（R13-3、R13-03，LLD 第 5 步、API 第 2 节，G-120 加一组）；E-22 加“这次确认不了”，确认不了就照旧按占 1 次算（R13-04）；合并前核对写明 `main` 正好 12 个字符、等于 M 的前 12 位，其余地方用完整的 M（R13-05，M-49）；G-137 的 1,001 个结果拆成两个 suite（R13-06）；ADR 0026 补上第十二轮两份原文的链接（R13-2）。TDD 从 343 个增加到 344 个（M-49）。

### Gemini（-neon），第十三轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| neon-R13-1 | P2 | G-145、G-148、G-152 还按 1 页算没有 suite 的 head，和 LLD 的 2 页对不上 | 三条改成 1,098、5,983、5,002，写明实际读的页数 | G-145、G-148、G-152 |
| neon-R13-2 | P3 | ADR 0026 状态行的原文链接只到第十一轮 | 补上第十二轮两份 | 文档检查 |
| neon-R13-3 | P3 | 重新列时“还没写的”包不包括没收到回应的那一个没写 | LLD 第 5 步、API 第 2 节写明算 1 次 | G-120 |

### ChatGPT（-astra），第十三轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| astra-R13-01 | P2 | G-155 第三种输入第一次剩 51 次时该接着细算 B，TDD 写成第 7 步新建“没算到” | 按停止线重写三次运行，补上前提和 B 通过的对照 | G-155 |
| astra-R13-02 | P3 | 同 neon-R13-1 | 同上 | G-145、G-148、G-152 |
| astra-R13-03 | P3 | 重列成功但还要再写时剩余额度怎么判 | 同 neon-R13-3；没收到回应、也没有新回应头时先按发出的请求花了 1 次记 | G-120 |
| astra-R13-04 | P3 | E-22 没有确认不了扣费归属的情况 | 加“这次确认不了”，照旧按占 1 次算 | E-22 |
| astra-R13-05 | P3 | 合并前核对写“`main` 是 M”，结果里只存前 12 位 | LLD 7.7 写明比 M 的前 12 位，可信副本、运行的 `head_sha`、列运行和最后复核用完整的 M | M-49 |
| astra-R13-06 | P3 | G-137 的 1,001 个结果读起来还是一个 suite | 拆成 1,000 个和 1 个两个 suite，列的次数不变 | G-137 |

## 第十四轮复查

2026-12-28，`fbbc246` 送两位复查，做法和前十三轮一样。两位都批准，没有 P0、P1、P2；Gemini 提了 2 条 P3，ChatGPT 提了 3 条 P3，都不阻塞。PR #13 按 `fbbc246` 合进 `main`（merge `6f67150`）：流程规定 PR 有了新提交就要对新的 head 重审，所以两份原文和这几条 P3 没有再往 PR #13 里加提交，合并后在下一张单里存档、修改。原文逐字保存，也贴在了 PR #13 的评论里。

| 审阅方 | 第十三轮意见的复查 | 新的 P1 | 新的 P2 | 新的 P3 | 原文 |
| --- | --- | --- | --- | --- | --- |
| Gemini（-neon），审阅方一，批准 | R13-1 到 R13-3 都已解决；“全部采纳、没有偏离”成立 | 0 | 0 | 2 | [github-native-workflow-rereview13-neon.md](../04-reviews/github-native-workflow-rereview13-neon.md) |
| ChatGPT（-astra），审阅方二，批准 | R13-01 到 R13-06 都已解决；“全部采纳、没有偏离”成立 | 0 | 0 | 3 | [github-native-workflow-rereview13-astra.md](../04-reviews/github-native-workflow-rereview13-astra.md) |

核实的依据：

- Gemini R14-1 第 1 点（ADR 0026 写“同日”）：ADR 和处理记录前几轮都按提交的 UTC 日期记，第十三版 `515ae6a` 和第十四版 `fbbc246` 都在 UTC 2026-12-28，所以 ADR 的“同日”没错，错的是处理记录第十三轮一节写的 2026-12-29，改成 2026-12-28。第 2 点（链接只到第十二轮）属实。
- Gemini R14-2 第 2 点和 ChatGPT R14-03 是同一件事，页数不变。
- ChatGPT R14-01：LLD 7.3 第 6 步写的是已经有 suite 的（包括空的）照实际算，两个空 suite 要读 3 页，属实。
- ChatGPT R14-02：预读的停止线正好相等还能读（G-148），重新列要严格多于还要写的（G-120），“到了就不再读”确实可能读成相等就停。

全部采纳，没有偏离。

### Gemini（-neon），第十四轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| neon-R14-1 | P3 | ADR 0026 状态行写“同日”，第十三轮原文链接没加 | 补上第十三、十四轮原文链接；“同日”按 UTC 日期是对的，改处理记录第十三轮一节的日期 | 文档检查 |
| neon-R14-2 | P3 | API 第 5 节第一行没写结果里的 `main` 是 M 的前 12 位；G-149、G-150 超过 1,000 个结果没写分在几个 suite | API 补上括注；G-149 写成 1,000 加 200、G-150 写成 1,000 加 500 两个 suite | M-49、G-149、G-150 |

### ChatGPT（-astra），第十四轮

| 编号 | 级别 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- | --- |
| astra-R14-01 | P3 | G-152 的“不管有没有 suite 都按 2 页算”说宽了 | 限定为没有 suite 或只有一个空 suite，加两个空 suite 的对照（第三页以前停下，下限 5,003） | G-152 |
| astra-R14-02 | P3 | “到了停止线就不再读”混了两种等号边界 | API 第 2 节写明两种条件；AC-15、ADR 0026 改成“低于相应的读取条件就不再读”，指向 LLD | G-120、G-148 |
| astra-R14-03 | P3 | 同 neon-R14-2 第 2 点 | 同上 | G-149、G-150 |
