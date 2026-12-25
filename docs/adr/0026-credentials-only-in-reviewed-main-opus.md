# ADR 0026 · 带凭据的自动任务只跑 `main` 上审过的代码

**状态** 已采纳（2026-12-25，Opus）。来自 PR #13 两位审阅方的意见（[Gemini](../04-reviews/github-native-workflow-review-neon.md)、[ChatGPT](../04-reviews/github-native-workflow-review-astra.md)），补充 [ADR 0025](0025-rulesets-board-and-milestones-opus.md)。

**背景** 看板同步要用一个能改 Owner 所有看板的个人访问令牌；审阅位检查决定一张单能不能合，结果必须可信。可是：

- 本仓库分支开的 PR 触发 `pull_request`、`pull_request_review` 时，跑的是 PR 自己那一版的工作流，而且读得到仓库级的 secret。PR 改一下工作流，就能拿走令牌。
- 审阅位检查如果跑在 `pull_request` 上，PR 可以连检查程序和角色表一起改，让它总是通过。
- 规则集的必过检查用 `integration_id` 只能限定“是 GitHub Actions 报的”，限定不了“是哪个工作流报的”。PR 自己的工作流用 GitHub Actions 的身份报一个同名检查，也能满足要求。

**选项**

1. 仓库级 secret，加上 `pull_request_target`。仓库级 secret 本仓库分支上的任何工作流都读得到，挡不住；`pull_request_target` 本身也容易用错。
2. 凭据放进只允许 `main` 部署的环境；PR 和 Review 事件先由一个不带权限的 relay 工作流接住，再经 `workflow_run` 交给 `main` 上的工作流；审阅位检查的结果由一个专用的 GitHub App 报告，规则集只认这个 App。
3. 把自动任务放到一个单独的、受保护的 automation 仓库里。更彻底，但要多维护一个仓库。
4. 规则集的“要求工作流通过”。仓库级规则集的可用规则里没有这一项，本仓库在个人账号下用不了。

**决定** 采用第 2 种。

- 环境 `review-gate` 和 `board-sync` 的部署分支都只允许 `main`。gate App 的私钥和 `PROJECT_TOKEN` 只存在这两个环境里，不放成仓库级的 secret。
- `pr-events-relay.yml` 不带权限、不用凭据、什么都不做。`review-gate.yml` 和 `board-sync.yml` 用 `workflow_run` 接它，`board-sync.yml` 另外直接接 `issues` 事件；它们都运行在 `main` 上，不 checkout PR 的代码，不读 relay 的产物。PR 号取 GitHub 填的 `workflow_run.pull_requests`，或者按 `workflow_run.head_sha` 查，再按 PR 现在的状态计算。
- `large-lunch-gate` 只有 Checks 写权限和几项只读权限，把结果写成 PR 当前 head 上的 `review-gate` 检查。规则集的必过检查 `review-gate` 只认它的 App ID。
- 检查程序、角色表和看板配置都读 `main` 上的版本。

**后果**

- PR 改检查程序、角色表或工作流，合并以前都不生效；PR 自己报的同名检查不算数。管理员 Owner 能直接改 `main` 和规则集，这一点不在防范范围内。
- 多一个 App、两个环境要 Owner 建；gate App 的私钥存在 GitHub 的环境 secret 里，不放到 Mac 上。
- 经过 relay 和 `workflow_run`，检查和挪卡会晚几十秒。`workflow_run` 没触发时，新的 head 上没有 `review-gate`，合并会被挡住，这是安全的一边；重跑一次 relay 即可。
- 第一次引入这几个工作流的那张单，自己用不上它们：工作流要先在 `main` 上才会生效。
- 环境的部署分支限制对 `workflow_run` 和 `issues` 事件生效，要在实现单上实测（[TDD](../github-native-workflow/tdd-opus.md) E-8）。
