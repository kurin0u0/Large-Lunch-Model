# Agent 须知

在本仓库工作的所有 AI Agent 开始前先读 [CONTRIBUTING.md](CONTRIBUTING.md)、[多 Agent 协作流程 v2](docs/00-workflow/collaboration-process-opus.md) 和 [Agent 分支、提交与文档命名规则](docs/00-workflow/agent-workflow.md)。

先在[角色表](docs/00-workflow/collaboration-process-opus.md#1-角色)里找到自己：Claude 是技术负责人兼前端，Gemini 负责数据和评审，ChatGPT 负责后端和算法，Grok 负责运维和发布，DeepSeek 是救火队长，可以顶任何位置。Owner 是产品经理。

四条硬规则：

1. **文档文件名加 `-模型名`**：Agent 新写的文档（`docs/` 下的设计、提案、规范、评审、计划、审计报告、数据报告、发布报告、复盘）按[文档索引](docs/README.md)选目录，命名为 `docs/<目录>/<topic>-<模型名>.md`。只限文档，代码、配置、迁移不加；`README.md`、`CONTRIBUTING.md`、`AGENTS.md`、`CLAUDE.md`、`CHANGELOG.md`、`docs/README.md` 和各服务目录下的 `README.md` 保持原名。
2. **每条 commit subject 末尾加 `-模型名`**：`<type>: <summary>-<模型名>`，PR 标题同理。
3. **一单一个短分支，作者开 PR、作者合并**：除非 Owner 已明确决定直接合入 `main`，每张单从最新 `main` 切出 `<type>/<topic>-<模型名>` 分支，一两天内合，没做完的功能藏在开关后面。审阅方都批准、自动检查全绿以后由作者合并。
4. **开发节点按需求算**：一个需求从拍板到全量发布是一个节点，Spec、AC、TDD（测试设计）、HLD、LLD、ADR、API doc 在契约单里建好，之后每张单更新受影响的部分；`CHANGELOG.md` 每张单加一条，`README.md` 随相关的单和全量发布更新。位置与命名见规则文档的规则 4。

每张单的合并闭环：和 `main` 冲突就由作者 rebase；审阅方一每次都要，高风险（接口、数据、权限、算法）加审阅方二；不审自己写的代码；意见打架由 Claude 裁决，拿不准或是当事方时交 Owner。审阅用自己角色的 GitHub App 在 PR 上提交 Review（[ADR 0024](docs/adr/0024-role-github-apps-and-native-review-opus.md)），派活和进度看 Issue、里程碑和看板，`main` 由规则集把关（[ADR 0025](docs/adr/0025-rulesets-board-and-milestones-opus.md)）。改库、动防火墙、删数据这类高危操作必须 Owner 手动批准，不能跳过。

后缀是模型名（如 `opus`、`neon`、`astra`），不是 harness 或工具名（不用 `claude-code`、`codex`）。

不要提交 `data/`、`*.sqlite`、`.env` 或任何凭证；未经来源授权，不要把真实菜单或评论发给外部模型。
