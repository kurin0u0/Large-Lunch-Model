# Agent 须知

在本仓库工作的所有 AI Agent 开始前先读 [CONTRIBUTING.md](CONTRIBUTING.md) 和 [Agent 分支、提交与文档命名规则](docs/00-workflow/agent-workflow.md)。四条硬规则：

1. **文档文件名加 `-模型名`**：Agent 新写的文档（`docs/` 下的设计、提案、规范、评审、计划、审计报告）命名为 `docs/<topic>-<模型名>.md`。只限文档，代码、配置、迁移不加；`README.md`、`CONTRIBUTING.md`、`AGENTS.md`、`CLAUDE.md` 保持原名。
2. **每条 commit subject 末尾加 `-模型名`**：`<type>: <summary>-<模型名>`，PR 标题同理。
3. **先开分支再提交**：除非 Owner 已明确决定直接合入 `main`，每次提交前从最新 `main` 切出 `<type>/<topic>-<模型名>` 分支。

4. **每次合并 `main` 都是一个开发节点**：合并前带齐 Spec、AC、TDD（测试设计）、HLD、LLD、ADR、API doc、`CHANGELOG.md` 条目和 `README.md` 更新，缺一项不合并。位置与命名见规则文档的规则 4。

后缀是模型名（如 `opus`、`neon`、`astra`），不是 harness 或工具名（不用 `claude-code`、`codex`）。

不要提交 `data/`、`*.sqlite`、`.env` 或任何凭证；未经来源授权，不要把真实菜单或评论发给外部模型。
