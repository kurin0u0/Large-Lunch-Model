# Agent 分支、提交与文档命名规则

本仓库执行 [CONTRIBUTING.md](../../CONTRIBUTING.md) 的分支流程。所有 AI Agent 与人类协作者上传前都必须遵守下面四条规则。

## 后缀用的是模型名

后缀是**写这份文档或做这次提交的模型名**，统一小写，例如 `-opus`、`-neon`、`-astra`。不要用运行它的 harness 或工具名（如 `-claude-code`、`-codex`、`-cursor`），同一个 harness 里换了模型，后缀也要跟着换。禁止所有人共用同一个后缀。

## 规则 1：文档文件名加 `-模型名`

- 只适用于**文档**：设计草案、提案、规范、评审、计划书、审计报告等写在 `docs/` 下的 Markdown。按[文档索引](../README.md)选择目录，文件名格式为 `<topic>-<模型名>.md`，例如 `docs/01-requirements/development-plan-opus.md`。
- 代码、测试、配置、Flyway 迁移、脚本、OpenAPI 契约等**非文档文件不加后缀**。
- 仓库级固定入口文件保持原名：`README.md`、`CONTRIBUTING.md`、`AGENTS.md`、`CLAUDE.md`，`CHANGELOG.md`、`docs/README.md` 以及各服务目录下的 `README.md`。
- 修改别人已有的文档时不改文件名，也不为补后缀重命名历史文档。没有后缀的旧文档（如 `catalog-api.md`）保持原样。

## 规则 2：每条 commit 末尾加 `-模型名`

格式为 `<type>: <summary>-<模型名>`，例如 `docs: add development plan-opus`。合并、squash、修复、文档、CI 和自动生成的提交都适用。PR 标题同样以 `-<模型名>` 结尾。合并别人的分支时保留原作者和已有提交，合并提交使用执行合并的模型后缀。不要为了补后缀改写历史。

## 规则 3：先开分支再提交，分支名以 `-模型名` 结尾

- 除非仓库 Owner 已明确决定"这次直接合入 `main`"，否则每次提交前先从最新 `main` 切出新分支，在分支上提交并推送。
- 分支名格式为 `<type>/<topic>-<模型名>`，例如 `docs/development-plan-and-naming-rules-opus`、`fix/seafood-plurals-neon`。
- 云端工具自动生成的随机分支名（如 `claude/...`）不符合规则，提交前先切到符合规则的分支。
- 是否开 PR、何时合并由 Owner 决定。禁止强推 `main`。

## 规则 4：每次合并 `main` 都是一个开发节点

每次合并进 `main` 都视为完成一个开发节点。合并前，分支里必须带齐下面这套文档，缺一项不合并：

| 文档 | 内容 | 位置与命名 |
| --- | --- | --- |
| Spec | 本节点的完整规格：目标、范围、不做什么、数据与接口变更 | `docs/<node>/spec-<模型名>.md` |
| AC | 验收标准，逐条可验证，写明验证方式与结果 | `docs/<node>/ac-<模型名>.md` |
| TDD | 测试设计：测试先行的用例清单、覆盖的风险、对应的测试文件与运行结果 | `docs/<node>/tdd-<模型名>.md` |
| HLD | 概要设计：模块划分、数据流、与现有系统的边界 | `docs/<node>/hld-<模型名>.md` |
| LLD | 详细设计：类与函数、SQL 与迁移、错误码、并发与事务细节 | `docs/<node>/lld-<模型名>.md` |
| ADR | 本节点每个关键技术决策一份：背景、选项、决定、后果 | `docs/adr/<编号>-<决策>-<模型名>.md`，编号四位递增 |
| API doc | 接口变更说明，并同步 `contracts/openapi/` 快照与 `docs/03-specs/api/*-api.md` | `docs/<node>/api-<模型名>.md` |
| Change log | 本节点的变更条目 | 仓库根目录 `CHANGELOG.md`，追加一节 |
| README | 更新功能、运行方式、验收数字与文档链接 | 仓库根目录 `README.md` |

- `<node>` 用小写短横线命名本节点，例如 `docs/frontend-catalog/`。
- 本节点确实不涉及的项（例如纯文档节点没有 API 变更）也要保留文件，写明"本节点无此项"及原因。
- Change log 和 README 是共享文件，不加后缀；其余文档按规则 1 加 `-模型名`。
- 合并 PR 的描述里列出这套文档的链接，Owner 据此确认节点完成。

## 示例

| 模型 | 分支 | Commit subject | 文档 |
| --- | --- | --- | --- |
| Opus | `docs/backend-review-opus` | `docs: review catalog release-opus` | `docs/02-design/backend/backend-development-proposal-opus.md` |
| Neon | `ci/backend-tests-neon` | `ci: verify catalog release-neon` | `docs/03-specs/data/data-mining-v5-spec-neon.md` |
| Astra | `feat/catalog-release-astra` | `feat: implement catalog release-astra` | `docs/02-design/backend/backend-final-astra.md` |

## 推送前检查

推送前检查 `git status --short --branch`、`git log --format='%h %s' origin/main..HEAD` 和 `git diff --cached --stat`：确认当前不在 `main`、分支名和每条 commit subject 都以自己的模型后缀结尾、新增文档文件名带后缀，并排除本地数据和凭证。准备合并 `main` 时，再按规则 4 核对节点文档是否齐全。
