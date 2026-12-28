# Agent 分支、提交与文档命名规则

本仓库执行 [CONTRIBUTING.md](../../CONTRIBUTING.md) 的分支流程。谁在什么时候做什么，见[多 Agent 协作流程 v2](collaboration-process-opus.md)。所有 AI Agent 与人类协作者上传前都必须遵守下面四条规则。

## 后缀用的是模型名

后缀是**写这份文档或做这次提交的模型名**，统一小写，例如 `-opus`、`-neon`、`-astra`。不要用运行它的 harness 或工具名（如 `-claude-code`、`-codex`、`-cursor`），同一个 harness 里换了模型，后缀也要跟着换。禁止所有人共用同一个后缀。各角色现在用的后缀见[协作流程的角色表](collaboration-process-opus.md#1-角色)，Grok 和 DeepSeek 第一次提交前在那张表里登记。

## 规则 1：文档文件名加 `-模型名`

- 只适用于**文档**：设计草案、提案、规范、评审、计划书、审计报告、数据报告、发布报告、复盘等写在 `docs/` 下的 Markdown。按[文档索引](../README.md)选择目录，文件名格式为 `<topic>-<模型名>.md`，例如 `docs/01-requirements/development-plan-opus.md`。
- 代码、测试、配置、Flyway 迁移、脚本、OpenAPI 契约、图片、GitHub 模板等**非文档文件不加后缀**。
- 仓库级固定入口文件保持原名：`README.md`、`CONTRIBUTING.md`、`AGENTS.md`、`CLAUDE.md`，`CHANGELOG.md`、`docs/README.md` 以及各服务目录下的 `README.md`。
- 修改别人已有的文档时不改文件名，也不为补后缀重命名历史文档。没有后缀的旧文档（如 `catalog-api.md`）保持原样。

## 规则 2：每条 commit 末尾加 `-模型名`

格式为 `<type>: <summary>-<模型名>`，例如 `docs: add development plan-opus`。合并、squash、修复、文档、CI 和自动生成的提交都适用。PR 标题同样以 `-<模型名>` 结尾。合并别人的分支时保留原作者和已有提交，合并提交使用执行合并的模型后缀。接手别人的单时，自己的提交用自己的后缀。不要为了补后缀改写历史。

## 规则 3：一单一个短分支，作者开 PR、作者合并

- 除非 Owner 已明确决定“这次直接合入 `main`”，每张派活单都从最新 `main` 切出自己的分支，一两天内合回。一两天做不完的功能先藏在功能开关后面。
- 分支名格式为 `<type>/<topic>-<模型名>`，topic 里可以带单号，例如 `feat/42-dish-filter-opus`、`fix/seafood-plurals-neon`。
- 云端工具自动生成的随机分支名（如 `claude/...`）不符合规则，提交前先切到符合规则的分支。
- 和 `main` 冲突时，作者把分支 rebase 到最新 `main`，解完冲突再查一次：确认不再冲突，并把本单的测试再跑一遍。rebase 后只能对**自己的单分支**用 `git push --force-with-lease`。禁止强推 `main`，不改写别人的分支。
- DeepSeek 接手别人的单时沿用原分支名，不改写已有提交。
- PR 由作者开；审阅方都批准、自动检查全绿以后，由作者自己合并并删除分支。审阅怎么配、结论怎么写，见[合并闭环](collaboration-process-opus.md#63-合并闭环)。高危操作和上线前验收由 Owner 把关，见[协作流程第 7 节](collaboration-process-opus.md#7-合进-main-以后预发验收上线)。

## 规则 4：开发节点按需求算

一个需求从 Owner 拍板到全量发布，算一个开发节点。节点文档在设计与契约阶段建好，随这个需求的第一张单（契约单）合进 `main`；之后每张单只更新受影响的部分；全量发布前补齐结果。九项缺一项，节点不算完成。

| 文档 | 内容 | 什么时候写 | 位置与命名 |
| --- | --- | --- | --- |
| Spec | 本节点的完整规格：目标、范围、不做什么、数据与接口变更。来自定稿的需求和合成方案 | 契约单 | `docs/<node>/spec-<模型名>.md` |
| AC | 需求里的验收标准，逐条可验证，写明验证方式；上线前验收后填结果 | 契约单建，验收后填 | `docs/<node>/ac-<模型名>.md` |
| TDD | 测试设计：测试先行的用例清单、覆盖的风险、对应的测试文件与运行结果 | 契约单建，每张单补 | `docs/<node>/tdd-<模型名>.md` |
| HLD | 概要设计：模块划分、数据流、与现有系统的边界 | 契约单 | `docs/<node>/hld-<模型名>.md` |
| LLD | 详细设计：类与函数、SQL 与迁移、错误码、并发与事务细节 | 契约单建，实现变了就改 | `docs/<node>/lld-<模型名>.md` |
| ADR | 本节点每个关键技术决策一份：背景、选项、决定、后果 | 出现决策的那张单 | `docs/adr/<编号>-<决策>-<模型名>.md`，编号四位递增 |
| API doc | 接口变更说明，同步改 `docs/03-specs/api/*-api.md`。`contracts/openapi/` 快照是后端代码生成的，契约单不改，由实现接口的后端单用 `./mvnw -DupdateOpenApi=true verify` 生成后一起提交 | 契约单；之后改接口的单同步改 | `docs/<node>/api-<模型名>.md` |
| Change log | 每张单在顶部「未发布」下追加一条；全量发布时归到本节点的标题下。不上线部署的节点合并时直接写在节点标题下 | 每张单 | 仓库根目录 `CHANGELOG.md` |
| README | 改了功能或运行方式的单当场改；全量发布时补验收数字与文档链接 | 相关的单和全量发布 | 仓库根目录 `README.md` |

- 节点完成要同时满足：全量发布，Claude 核实线上，发布报告交给 Owner，上面九项齐全。
- 纯文档、流程或本地工具类、不上线部署的节点没有预发和发布这几步：合进 `main`、Owner 确认验收、九项齐全，就算完成。
- 每张单的 PR 描述写明属于哪个节点、更新了哪些节点文档。
- 不属于任何需求的小单（错别字、依赖升级、CI 小修）不建节点目录，只在 `CHANGELOG.md` 的「未发布」下加一条；改了运行方式的同时改 README。
- `<node>` 用小写短横线命名本节点，例如 `docs/frontend-catalog/`。
- 本节点确实不涉及的项（例如纯文档节点没有 API 变更）也要保留文件，写明“本节点无此项”及原因。
- Change log 和 README 是共享文件，不加后缀；其余文档按规则 1 加 `-模型名`。

## 示例

| 角色 | 分支 | Commit subject | 文档 |
| --- | --- | --- | --- |
| Claude | `feat/web-dish-filter-opus` | `feat: add dish filter chips-opus` | `docs/02-design/frontend/<topic>-proposal-opus.md`、`docs/05-delivery/releases/<日期>-<主题>-opus.md` |
| Gemini | `test/allergen-eval-set-neon` | `test: add allergen eval set-neon` | `docs/01-requirements/data-reports/<数据集>-v1-neon.md` |
| ChatGPT | `feat/catalog-release-astra` | `feat: implement catalog release-astra` | `docs/02-design/backend/<topic>-feasibility-astra.md` |
| Grok | `ci/dependency-scan-<后缀>` | `ci: add dependency scan-<后缀>` | —（发布报告由 Claude 写） |
| DeepSeek | 接手时沿用原分支名 | `fix: unblock login retry-<后缀>` | — |

## 推送前检查

推送前检查 `git status --short --branch`、`git log --format='%h %s' origin/main..HEAD` 和 `git diff --cached --stat`：确认当前不在 `main`、分支名和每条 commit subject 都以自己的模型后缀结尾、PR 标题和 commit 信息里没有 Closes、Fixes 这类关闭关键字（关闭派活单只写在 PR 正文里）、新增文档文件名带后缀，并排除本地数据和凭证。开 PR 时按模板填写风险等级，打上同样的风险标签（不低于派活单；改到 `.github/workflows/`、`tools/github/`、角色表、看板或规则集配置的一律高风险），高风险的单写明审阅方二；审阅方按[合并闭环](collaboration-process-opus.md#63-合并闭环)第 3 步选，不能是在本 PR 写过代码的人。准备合并 `main` 时，确认每个审阅位在当前 head 上最新的 Review（过渡期也可以是同样格式的审阅评论）都是“批准”、自动检查全绿，规则集第二步生效后再按[节点 LLD 7.7](../github-native-workflow/lld-opus.md#77-合并前核对)对 `main` 手动运行一次 `review-gate`、从可信副本跑 `tools/github/merge_check.py` 核对，合并提交的标题和正文不写关闭关键字，并按规则 4 更新节点文档。`main` 的规则集会挡住没走 PR、CI 没过的合并。
