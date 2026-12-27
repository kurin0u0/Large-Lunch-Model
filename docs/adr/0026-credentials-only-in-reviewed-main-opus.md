# ADR 0026 · 带凭据的自动任务只跑 `main` 上审过的代码

**状态** 已采纳（2026-12-25，Opus；2026-12-27 按第二轮复查修订：改成每次全量重算，写明 relay 的边界和能保证什么）。来自 PR #13 两位审阅方的意见（第一轮：[Gemini](../04-reviews/github-native-workflow-review-neon.md)、[ChatGPT](../04-reviews/github-native-workflow-review-astra.md)；第二轮：[Gemini](../04-reviews/github-native-workflow-rereview-neon.md)、[ChatGPT](../04-reviews/github-native-workflow-rereview-astra.md)），补充 [ADR 0025](0025-rulesets-board-and-milestones-opus.md)。

**背景** 看板同步要用一个能改 Owner 所有看板的个人访问令牌；审阅位检查决定一张单能不能合，结果必须可信。可是：

- 本仓库分支开的 PR 触发 `pull_request`、`pull_request_review` 时，跑的是 PR 自己那一版的工作流，而且读得到仓库级的 secret。PR 改一下工作流，就能拿走令牌。
- 审阅位检查如果跑在 `pull_request` 上，PR 可以连检查程序和角色表一起改，让它总是通过。
- 规则集的必过检查用 `integration_id` 只能限定“是 GitHub Actions 报的”，限定不了“是哪个工作流报的”。PR 自己的工作流用 GitHub Actions 的身份报一个同名检查，也能满足要求。
- 审阅条件在同一个提交上也会变：撤销批准、改成要求修改、派活单升成高风险。这些变化有的在 PR 上没有事件，有的事件要经过 PR 自己那一版的工作流才能传到 `main`。

**选项**

1. 仓库级 secret，加上 `pull_request_target`。仓库级 secret 本仓库分支上的任何工作流都读得到，挡不住。`pull_request_target` 从 2025-12-08 起总是跑默认分支上的工作流，环境也按默认分支判断，PR 改不了它的触发；但 2026-12-02 起 GitHub 在公开仓库默认禁用它，要在 Actions 的事件策略里按工作流文件单独放行；它也不覆盖 `pull_request_review`，Review 事件照样要另想办法。
2. 凭据放进只允许 `main` 部署的环境；PR 和 Review 事件先由一个不带权限的 relay 工作流接住，再经 `workflow_run` 交给 `main` 上的工作流；审阅位检查的结果由一个专用的 GitHub App 报告，规则集只认这个 App。
3. 把自动任务放到一个单独的、受保护的 automation 仓库里，或者用一个接 Webhook 的 App 服务。更彻底，但要多维护一个仓库或一台服务器。
4. 规则集的“要求工作流通过”。仓库级规则集的可用规则里没有这一项，本仓库在个人账号下用不了。

**决定** 采用第 2 种，并且不信任何事件，每次都按当前状态全量重算。

- 环境 `review-gate` 和 `board-sync` 的部署分支都只允许 `main`。gate App 的私钥和 `PROJECT_TOKEN` 只存在这两个环境里，不放成仓库级的 secret。
- `pr-events-relay.yml` 不带权限、不用凭据、不转任何数据，只负责及时叫醒 `main` 上的任务。它跑的是 PR 自己那一版：PR 改了它，这个 PR 的事件就可能不再叫醒检查。
- `review-gate.yml` 和 `board-sync.yml` 运行在 `main` 上，不 checkout PR 的代码，不读 relay 的产物，也不从事件里认是哪个 PR：每次运行都按现在的状态，把所有打开着的 PR（看板同步是所有的卡）重算一遍。触发它们的有 relay 的 `workflow_run`、`issues` 事件、定时任务（审阅位检查每 30 分钟，看板同步每天）和手动运行。同一个任务串行运行，排队的只留最新一个；fork 来的 relay 运行不叫醒它们。
- `large-lunch-gate` 的权限只有 Checks 写和 Commit statuses 写：前者写结果；后者不用来写，只因为 GitHub 规定，规则集要把一个 App 选成检查的来源，它的安装必须带 `statuses:write`。运行时的令牌限定本仓库、只带 Checks 写。结果写成每个 PR 当前 head 上的 `review-gate` 检查，规则集的必过检查 `review-gate` 只认它的 App ID；选不到这个来源就不上规则集的第二步。
- 一个提交同时是几个打开着的 PR 的 head 时，这个提交上的 `review-gate` 判不过：检查挂在提交上，分不出是哪个 PR 的。
- 检查程序、角色表和看板配置都读 `main` 上的版本；改到工作流、`tools/github/`、角色表、看板配置、规则集配置的 PR 必须是 `风险:高`。

没选第 1 种：要为一个被 GitHub 默认禁用的触发方式开例外，换来的只是 PR 事件那一半；Review 事件那一半照样要靠 relay 和定时的全量重算。第 3 种以后要更强的保证时再议。

**后果**

- PR 改检查程序、角色表或 `main` 上的工作流，合并以前都不生效；PR 改 relay，只能让自己的事件晚一点被重算，而且这样的 PR 要两个人批；PR 自己报的同名检查不算数。
- Owner 是仓库管理员，能编辑或停用规则集。规则集是 Active、绕过名单为空时，Owner 的推送和合并也照样受约束；Owner 先改规则集再改 `main`，这一点不在防范范围内。
- 检查的结论只代表最近一次读取时的状态，摘要里写着读取时间。有事件的改动一般一两分钟内重算完；没有事件的改动（侧栏手动关联、PR 改坏了 relay、relay 没跑起来、用 `GITHUB_TOKEN` 做的改动），等定时的全量重算或者手动运行。这段时间里旧结论还在，所以作者合并前要确认读取时间晚于最后一次改动（流程 6.3 第 9 步）。
- 全量重算用 `GITHUB_TOKEN` 读，每个仓库每小时 1,000 次请求。额度不够时所有 PR 判为不过，等下一次运行；读失败的 PR 也判为不过。
- 多一个 App、两个环境要 Owner 建；gate App 的私钥存在 GitHub 的环境 secret 里，不放到 Mac 上。
- 第一次引入这几个工作流的那张单，自己用不上它们：工作流要先在 `main` 上才会生效。
- 环境限制不了是哪个工作流文件引用它，`main` 上的任何工作流都能用；所以改工作流的 PR 算高风险。部署分支限制对 `workflow_run`、`issues`、`schedule`、`workflow_dispatch` 生效，要在实现单上实测（[TDD](../github-native-workflow/tdd-opus.md) E-8）。
