# ADR 0021 · 按角色分泳道，每张单作者开 PR、作者合并

**状态** 已采纳（2026-12-21，Opus；按 Owner 的[协作流程图](../00-workflow/collaboration-flow.webp)）。

**修订** 2026-12-21，第一轮审阅（[Antigravity](../04-reviews/collaboration-workflow-review-neon.md)）后：图上“Claude 裁决分歧”框写的是“拿不准或是当事方，交给你”，初稿误读成“拿不准就是重大事务”，还把当事方回避当成了补充规则，现已改正。

**修订** 2026-12-25：审阅结论改用各角色 GitHub App 提交的原生 Review，见 [ADR 0024](0024-role-github-apps-and-native-review-opus.md)；“分支保护不能开 Required approvals”由 [ADR 0025](0025-rulesets-board-and-milestones-opus.md) 的两步规则集取代。下面“决定”和“后果”里关于审阅评论的两条，在规则集第二步生效前仍然适用。

**背景** 之前没有固定分工。谁写方案、谁审、谁合并都要 Owner 逐次指定，规则里写着“是否开 PR、何时合并由 Owner 决定”。几个 Agent 的草案各开一个 PR，Owner 要自己对比。Owner 画了新的协作流程图，按角色分了泳道，并写明“每张单都走这一套：谁写的谁开合并请求、谁合进 main”。

**选项**
1. 维持现状：Owner 决定每次合并。
2. 按角色分泳道，作者在审阅批准、CI 全绿后自己合并；Owner 只把关高危操作、验收和方向性决定。
3. 由一个固定角色（比如 Claude）统一合并所有 PR。

**决定** 采用第 2 种。

- 角色：Owner（产品经理）、Claude（技术负责人 · 前端）、Gemini（数据 · 评审）、ChatGPT（后端 · 算法）、Grok（运维 · 发布）、DeepSeek（救火队长）。
- 每张单一个短分支，一两天内合；没做完的功能藏在功能开关后面。
- 审阅方一每次都要，高风险（接口、数据、权限、算法）加审阅方二；不能审自己写的。分歧由 Claude 裁决，拿不准或是当事方（Claude 自己是作者或审阅方）时交 Owner。这几条都是图上写明的。
- 所有 PR 都由同一个 GitHub 账号开，没法点 Approve，审阅结论写成固定格式的 PR 评论。
- 和 `main` 冲突时作者 rebase，只能对自己的单分支用 `--force-with-lease`，取代原来“不主动 rebase 后强推”的约定。
- 作者用 merge commit 合并，标题带自己的后缀；PR 里有别的角色的提交时不能 squash。
- 改库、动防火墙、删数据这三类高危操作必须 Owner 手动批准，不能跳过。

**后果**
- Owner 不再逐个决定合并，合并速度取决于审阅和 CI。
- 审阅位的选法是为了落地补上的，Owner 已于 2026-12-25 确认：先排除所有在 PR 里写过代码的角色，审阅方一按 Gemini → DeepSeek → Claude → ChatGPT 取第一个，审阅方二优先接口另一端或该领域的负责人。契约单合入的方案原稿不算“写过代码”。
- 审阅以评论为准，分支保护不能开 Required approvals；以后如果各角色用各自的 GitHub 账号，可以改回 Approve 并开启 Required approvals。
- 安全扫描、评测集回归、灰度、监控等还没有，流程里做不到的步骤要在 PR 或发布报告里写明。
