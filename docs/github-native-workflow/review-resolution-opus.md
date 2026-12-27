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

改完送两位第三轮复查，结论另存在 `docs/04-reviews/` 下，记在本节。
