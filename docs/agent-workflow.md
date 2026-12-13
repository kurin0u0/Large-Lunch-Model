# Agent 分支、提交与文档命名规则

本仓库执行 [CONTRIBUTING.md](../CONTRIBUTING.md) 的分支流程。所有 AI Agent 与人类协作者上传前都必须遵守下面三条规则。

## 后缀用的是模型名

后缀是**写这份文档或做这次提交的模型名**，统一小写，例如 `-opus`、`-neon`、`-astra`。不要用运行它的 harness 或工具名（如 `-claude-code`、`-codex`、`-cursor`），同一个 harness 里换了模型，后缀也要跟着换。禁止所有人共用同一个后缀。

## 规则 1：文档文件名加 `-模型名`

- 只适用于**文档**：设计草案、提案、规范、评审、计划书、审计报告等写在 `docs/` 下的 Markdown。格式为 `docs/<topic>-<模型名>.md`，例如 `docs/development-plan-opus.md`。
- 代码、测试、配置、Flyway 迁移、脚本、OpenAPI 契约等**非文档文件不加后缀**。
- 仓库级固定入口文件保持原名：`README.md`、`CONTRIBUTING.md`、`AGENTS.md`、`CLAUDE.md`，以及各服务目录下的 `README.md`。
- 修改别人已有的文档时不改文件名，也不为补后缀重命名历史文档。没有后缀的旧文档（如 `catalog-api.md`）保持原样。

## 规则 2：每条 commit 末尾加 `-模型名`

格式为 `<type>: <summary>-<模型名>`，例如 `docs: add development plan-opus`。合并、squash、修复、文档、CI 和自动生成的提交都适用。PR 标题同样以 `-<模型名>` 结尾。合并别人的分支时保留原作者和已有提交，合并提交使用执行合并的模型后缀。不要为了补后缀改写历史。

## 规则 3：先开分支再提交，分支名以 `-模型名` 结尾

- 除非仓库 Owner 已明确决定"这次直接合入 `main`"，否则每次提交前先从最新 `main` 切出新分支，在分支上提交并推送。
- 分支名格式为 `<type>/<topic>-<模型名>`，例如 `docs/development-plan-and-naming-rules-opus`、`fix/seafood-plurals-neon`。
- 云端工具自动生成的随机分支名（如 `claude/...`）不符合规则，提交前先切到符合规则的分支。
- 是否开 PR、何时合并由 Owner 决定。禁止强推 `main`。

## 示例

| 模型 | 分支 | Commit subject | 文档 |
| --- | --- | --- | --- |
| Opus | `docs/backend-review-opus` | `docs: review catalog release-opus` | `docs/backend-development-proposal-opus.md` |
| Neon | `ci/backend-tests-neon` | `ci: verify catalog release-neon` | `docs/data-mining-v5-spec-neon.md` |
| Astra | `feat/catalog-release-astra` | `feat: implement catalog release-astra` | `docs/backend-final-astra.md` |

## 推送前检查

推送前检查 `git status --short --branch`、`git log --format='%h %s' origin/main..HEAD` 和 `git diff --cached --stat`：确认当前不在 `main`、分支名和每条 commit subject 都以自己的模型后缀结尾、新增文档文件名带后缀，并排除本地数据和凭证。
