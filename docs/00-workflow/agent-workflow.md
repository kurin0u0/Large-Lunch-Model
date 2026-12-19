# Agent 分支和提交规则

本仓库执行 [CONTRIBUTING.md](../../CONTRIBUTING.md) 的分支流程。每个 Agent 必须在新分支名、自己创建的每条 commit subject 和 PR 标题末尾追加自己的小写标识。合并、squash、修复、文档、CI 和自动生成的提交也适用。上传前检查最终标题，禁止所有人共用同一个后缀。

| Agent | 分支示例 | Commit subject 示例 |
| --- | --- | --- |
| Astra | `docs/backend-final-astra` | `feat: implement catalog release-astra` |
| Opus | `docs/backend-review-opus` | `docs: review catalog release-opus` |
| Neon | `ci/backend-tests-neon` | `ci: verify catalog release-neon` |

其他 Agent 使用自己的稳定小写名称。格式为 `<type>/<topic>-<agent>` 与 `<type>: <summary>-<agent>`。主分支保留 `main`。合并别人的分支时保留原作者和已有提交，合并提交使用执行合并的 Agent 后缀。不要为了补后缀改写历史。

从最新 main 切出草稿分支，完成对比后合并获选草稿。默认通过实现分支和 PR 交付，只有仓库所有者明确要求时才直接在 main 实现。推送前检查 `git status --short --branch`、`git log --format='%h %s' origin/main..HEAD` 和 `git diff --cached --stat`，核对后缀并排除本地数据和凭证。禁止强推 main。
