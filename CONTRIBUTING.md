# 协作开发、多 Agent 分支流程与 CI 约定

本文档规定 **Large-Lunch-Model** 仓库的 Git 分支模型、多 Agent 方案评审与合并流程、Commit/PR 规范，以及 GitHub Actions 云端 CI 与本地验收的分工边界。所有人类开发者与 AI Agent（如 Neon、Opus、Astra 等）均须遵守。

---

## 1. 核心协作闭环（草案分支 → 拍板合并 → 实现落地）

本仓库采用 **轻量主干分支（`main`）+ 短生命周期功能/草案分支 + Pull Request 合并** 模式：

```mermaid
flowchart LR
    M0["main (稳定基线)"] --> D1["docs/topic-neon"]
    M0 --> D2["docs/topic-opus"]
    D1 --> PR1["PR 评审与对比"]
    D2 --> PR1
    PR1 -->|"拍板采纳 → Merge 并删分支"| M1["main (已定稿设计)"]
    PR1 -.->|"未采纳 → Close PR 留档并删分支"| X["关闭（PR 历史保留）"]
    M1 --> F1["feat/topic-impl-astra"]
    F1 --> CI["GitHub Actions CI 全绿"]
    CI -->|"PR Merge 并删分支"| M2["main (已落地发布)"]
```

### 阶段 1：方案草案（每个 Agent 独立分支）
- 当多个 Agent 需要针对同一议题分别产出设计草案或评审意见时，**每个 Agent 必须基于最新 `main` 各自切出独立分支**，严禁直接在 `main` 上落盘或提交。
- 草案文件放在 `docs/` 下，**文件名必须以作者模型名结尾**，例如 `docs/<topic>-neon.md`、`docs/<topic>-opus.md`，避免不同草案之间产生无谓的合并冲突。此规则只适用于文档，代码与配置文件不加后缀（详见 [Agent 分支、提交与文档命名规则](docs/00-workflow/agent-workflow.md)）。
- 草案推送到远端后开启 **Pull Request（目标分支 `main`）**，便于在 GitHub 上统一对比、评论与留痕。

### 阶段 2：拍板并回 `main`
- 由仓库 Owner 拍板决定采纳哪几份草案（单份采纳，或两份先后并入作为设计演进存档）。
- 被采纳的草案通过 **Merge Pull Request** 并回 `main`，并**立即删除已合并的源分支**（本地与远端）。
- 未被采纳的草案直接 **Close PR 并删除分支**——GitHub 会永久保留关闭的 PR 与讨论记录，无需保留活分支污染分支列表。

### 阶段 3：落地修改再上 `main`
- 设计拍板合并后，从最新 `main` 切出实现分支（如 `feat/...`、`fix/...`、`ci/...`）进行编码、数据库迁移与正式规范修订。
- 推送并提 PR，待 **GitHub Actions CI 全部通过**、且必要的本地验收（见 §6）完成后，通过 PR 合并回 `main` 并删除实现分支。
- **每次合并 `main` 即完成一个开发节点**：合并前分支里必须带齐 Spec、AC、TDD（测试设计）、HLD、LLD、ADR、API doc、`CHANGELOG.md` 条目与 `README.md` 更新，缺一项不合并。清单、存放位置与命名见 [Agent 分支、提交与文档命名规则 · 规则 4](docs/00-workflow/agent-workflow.md#规则-4每次合并-main-都是一个开发节点)。

---

## 2. 分支命名规范与生命周期

**所有 Agent 上传前必须遵守 [Agent 分支、提交与文档命名规则](docs/00-workflow/agent-workflow.md)**。除非 Owner 已明确决定直接合入 `main`，每次提交前都先切新分支。分支名、每条 commit subject（含 merge / squash）、PR 标题以及 Agent 新写的文档文件名，都以执行者自己的**模型名**小写后缀结尾，例如 `-astra`、`-opus`、`-neon`。后缀是模型名，不是 harness 或工具名（不用 `-claude-code`、`-codex`）。

| 前缀 | 用途 | 示例 |
| --- | --- | --- |
| `docs/` | 设计草案、评审提案、规范与文档更新 | `docs/backend-proposal-opus`、`docs/data-mining-design-neon` |
| `feat/` | 新功能开发、数据管线或服务模块落地 | `feat/v4-enrichment-fixes-astra`、`feat/business-api-bootstrap-astra` |
| `fix/` | Bug 修复、数据口径修正、安全修复 | `fix/allergen-fish-sashimi-recall-astra` |
| `ci/` | GitHub Actions 流水线、构建与发布脚本 | `ci/github-actions-and-contributing-astra` |
| `chore/` | 依赖升级、目录整理、工具脚本维护 | `chore/pin-python-deps-astra` |
| `refactor/` | 不改变外部行为的重构 | `refactor/enrichment-rule-loader-astra` |

**生命周期红线：**
- 所有非 `main` 分支都是**短生命周期分支**；合并或废弃后必须及时删除本地与远端分支。
- 若某些云端工具（如 Claude Code Web）自动生成了随机名分支（如 `claude/project-thread-xxxx`），**PR 合并或关闭后必须立刻删除该远端分支**，不要长期挂在仓库中。
- 本地定期清理已失效的远端跟踪引用：`git fetch --prune origin`。

---

## 3. Commit 与 Pull Request 规范

### Commit 信息格式
延续本仓库既有约定：

```text
<type>: <concise summary>-<模型名>
```

示例：
- `docs: add backend development proposal-opus`
- `fix: add sashimi and seafood fallback rules for fish allergen-neon`
- `ci: add GitHub Actions enrichment pytest and MySQL 8.4 migration checks-neon`

常用 `type`：`feat`、`fix`、`docs`、`ci`、`refactor`、`test`、`chore`。

### PR 合并方式建议
- **设计草案分支并入 `main`**：推荐使用 **Create a merge commit**，保留多 Agent 草案分支汇入 `main` 的清晰拓扑记录。
- **实现/修复分支并入 `main`**：提交颗粒度清晰时用 **Create a merge commit**，琐碎修改较多时可用 **Squash and merge**。
- **严禁对 `main` 执行 `git push --force`**，避免破坏 PR 关联记录与其他协作者/Agent 的本地基线。

---

## 4. AI Agent 协作硬约定

任何在本仓库工作的 AI Agent 均应遵循以下规则：

1. **先切分支再干活**：在 `main` 上产出任何新草案、代码修改或配置变更前，先确认当前分支；除非 Owner 已明确决定直接合入 `main`，每次提交都先切出以 `-模型名` 结尾的分支，不要直接 commit 或 push 到 `main`。
2. **署名用模型名后缀**：新写的文档文件名、每条 commit subject 和分支名都以 `-模型名` 结尾（只有文档文件名需要后缀，代码不需要）。
3. **保持 `main` 工作区干净**：不要把未提交的草案文件直接留在 `main` 工作区；若处于方案对比阶段，应及时切到 `docs/<topic>-<agent>` 分支保存。
4. **严守数据合规与 `.gitignore` 红线**：
   - 严禁使用 `git add -f` 将 `data/raw/`、`data/processed/`、`data/annotated/`、`data/exports/`、`*.sqlite`、`*.sqlite3`、`.env`、`.env.local` 或任何私钥/凭证提交到 Git。
   - 未经来源授权核实前，不得将受限原始菜单/评论数据上传到云端 CI 或外部 LLM。
5. **合并 `main` 前带齐节点文档**：Spec、AC、TDD、HLD、LLD、ADR、API doc、CHANGELOG、README，见 [规则 4](docs/00-workflow/agent-workflow.md)。
6. **不在未确认时重写远端历史**：不主动对已推送分支执行 `rebase + force-push` 或删除他人未合并分支。

---

## 5. GitHub 仓库推荐设置（一次性手动配置）

建议在 GitHub 仓库页面完成以下 2 项设置，从平台层面防止分支变乱：

1. **合并 PR 后自动删除分支**
   - 路径：`Settings → General → Pull Requests`
   - 勾选：**Automatically delete head branches**
2. **保护 `main` 分支（Branch Ruleset）**
   - 路径：`Settings → Rules → Rulesets → New branch ruleset`
   - 目标分支：Default branch（`main`）
   - 开启：
     - **Restrict deletions**（禁止删除 `main`）
     - **Block force pushes**（禁止强推 `main`）
     - **Require a pull request before merging**（要求通过 PR 合并，单人开发时无需勾选强制他人审批）
     - **Require status checks to pass**：勾选 CI 的五个检查项 `repo-hygiene`、`enrichment-unit-tests`、`mysql-migrations`、`ai-service`、`business-api-verify`（在首个 PR 跑通 CI 后即可在列表里搜到）

---

## 6. 云端 CI 与本地验收分工

当前云端 CI 位于 [.github/workflows/ci.yml](.github/workflows/ci.yml)，会在每次向 `main` 发起 PR、合并到 `main` 以及手动触发（`workflow_dispatch`）时自动运行：

| 检查项 | 运行环境 | 覆盖内容 |
| --- | --- | --- |
| `repo-hygiene` | GitHub Actions（云端） | 拦截误追踪的本地数据库/敏感文件、校验 Flyway `V<n>__*.sql` 命名与版本号唯一性、检查全仓库 Python 语法 |
| `enrichment-unit-tests` | GitHub Actions（云端） | 校验 `services/enrichment/rules/*.yaml` 合法性与正则编译；运行 `pytest` 单元与 8 类语义陷阱测试（`test_live_db_invariants.py` 在无本地库时自动跳过） |
| `mysql-migrations` | GitHub Actions（云端 MySQL 8.4） | 在真实 `mysql:8.4` 容器中按版本顺序执行 V1–V12，校验表结构、外键、`utf8mb4`、V4 新增列、V9 精确键、V10 复核队列、V11 双 revision、V12 核账约束与清理门闩 |
| `ai-service` | Python 3.12 + uv | 锁定依赖，执行 Ruff、mypy、pytest |
| `business-api-verify` | Java 21 + Docker | Maven verify、Spotless、ArchUnit、OpenAPI、Testcontainers 与 Compose 双实例并发验收 |
| 本地实库完整性验收 | 本地机器 | `PYTHONPATH=. pytest -v services/enrichment/tests/`（全量含 `test_live_db_invariants.py`）、`python3 services/annotation/verify_db.py`、`python3 services/enrichment/eval_gold_set.py` |

### 发布

[部署 workflow](.github/workflows/deploy.yml) 只接受在 main 上的手动触发，要求对应 SHA 的 push CI 成功。发布前阅读 [CI/CD 手册](docs/05-delivery/backend-delivery.md)。普通 push 不会触发收费模型或更新 VPS。Agent 分支、每条提交及新写文档请遵守[模型名后缀规则](docs/00-workflow/agent-workflow.md)。
