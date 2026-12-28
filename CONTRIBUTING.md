# 协作开发、多 Agent 分支流程与 CI 约定

本文档规定 **Large-Lunch-Model** 仓库的 Git 分支模型、每张单的合并流程、Commit/PR 规范，以及 GitHub Actions 云端 CI 与本地验收的分工边界。Owner（产品经理）和五个 AI 角色（Claude、Gemini、ChatGPT、Grok、DeepSeek）均须遵守。谁在什么阶段做什么，见[多 Agent 协作流程 v2](docs/00-workflow/collaboration-process-opus.md)。

---

## 1. 核心协作闭环（一单一分支 → 作者开 PR → 审阅 → 自动检查 → 作者合并）

本仓库采用 **主干 `main` + 一单一个短分支 + Pull Request 合并** 模式。需求、方案、设计与契约、开发、发布、上线后六个阶段见协作流程；落到 Git 上，每张单都走同一套：

```mermaid
flowchart LR
    M0["main"] --> B["type/topic-模型名<br/>一单一个短分支"]
    B -->|"和 main 冲突：作者 rebase"| B
    B --> PR["作者开 PR<br/>写清改了什么、怎么测的"]
    PR --> RV["审阅方一；高风险加审阅方二"]
    RV -->|"带 CR：作者改完发回复查"| PR
    RV -->|"都批准"| CI["自动检查全绿"]
    CI -->|"不过：作者修"| PR
    CI -->|"作者合并并删分支"| M1["main"]
    M1 --> REL["预发 → 验收 → 灰度 → 全量"]
```

### 方案阶段
- Claude、Gemini、ChatGPT 三方各自从最新 `main` 切 `docs/<topic>-proposal-<模型名>` 分支，**写完推送前互不看**。
- Claude 的合成分支把三份原稿的分支合进来（保留原作者提交），再加上合成方案，标清采纳了谁、没采纳为什么。Owner 拍板后，它和设计稿、接口设计文档、节点文档一起作为这个需求的第一张单（契约单）走合并闭环。不再给每份草案单独开 PR；三条草案分支没有 PR，不会被自动删除，合进合成分支后由 Claude 手动删除。

### 开发阶段
- Claude 按目录把需求拆成派活单，每单标好风险等级，派给目录负责人。目录与负责人的对照见[协作流程 6.1](docs/00-workflow/collaboration-process-opus.md#61-按目录派单)。
- 每张单从最新 `main` 切出一个短分支，**一两天内合**。做不完的功能先藏在功能开关后面。
- **作者开 PR，作者合并**：审阅方都批准、自动检查全绿以后，由作者自己合进 `main` 并删除分支。

### 开发节点
- 一个需求从 Owner 拍板到全量发布算一个开发节点。Spec、AC、TDD、HLD、LLD、ADR、API doc 在契约单里建好，之后每张单只更新受影响的部分，`CHANGELOG.md` 每张单追加一条，`README.md` 在相关的单和全量发布时更新。详见[规则 4](docs/00-workflow/agent-workflow.md#规则-4开发节点按需求算)。

---

## 2. 分支命名规范与生命周期

**所有 Agent 上传前必须遵守 [Agent 分支、提交与文档命名规则](docs/00-workflow/agent-workflow.md)**。除非 Owner 已明确决定直接合入 `main`，每张单都先切新分支。分支名、每条 commit subject（含 merge / squash）、PR 标题以及 Agent 新写的文档文件名，都以执行者自己的**模型名**小写后缀结尾，例如 `-astra`、`-opus`、`-neon`。后缀是模型名，不是 harness 或工具名（不用 `-claude-code`、`-codex`）。

| 前缀 | 用途 | 示例 |
| --- | --- | --- |
| `docs/` | 方案、设计稿、规范、契约与文档更新 | `docs/dish-filter-proposal-opus`、`docs/data-mining-design-neon` |
| `feat/` | 新功能开发、数据管线或服务模块落地 | `feat/42-dish-filter-opus`、`feat/business-api-bootstrap-astra` |
| `fix/` | Bug 修复、数据口径修正、安全修复 | `fix/allergen-fish-sashimi-recall-astra` |
| `test/` | 只加或改测试、评测集 | `test/allergen-eval-set-neon` |
| `ci/` | GitHub Actions 流水线、构建与发布脚本 | `ci/github-actions-and-contributing-astra` |
| `chore/` | 依赖升级、目录整理、工具脚本维护 | `chore/pin-python-deps-astra` |
| `refactor/` | 不改变外部行为的重构 | `refactor/enrichment-rule-loader-astra` |

**生命周期红线：**
- 所有非 `main` 分支都是**短生命周期分支**，一两天内合；合并或废弃后必须及时删除本地与远端分支。
- DeepSeek 接手别人的单时沿用原分支名，不改写已有提交，交回原作者后照常走审阅。
- 若某些云端工具（如 Claude Code Web）自动生成了随机名分支（如 `claude/project-thread-xxxx`），提交前先切到符合规则的分支；已经推上去的，PR 合并或关闭后立刻删除。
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

常用 `type`：`feat`、`fix`、`docs`、`test`、`ci`、`refactor`、`chore`。

### PR
- 按 [PR 模板](.github/pull_request_template.md)写清：关联的单、改了什么、怎么测的（命令和结果）、风险等级、高危操作、功能开关、更新了哪些节点文档。
- 审阅方用自己角色的 GitHub App 提交 Review（[ADR 0024](docs/adr/0024-role-github-apps-and-native-review-opus.md)）：事件选 Approve 或 Request changes，正文第一行是 `审阅结论：批准` 或 `审阅结论：需修改（CR）`，和事件一致，末尾署名角色、后缀和审阅位。提交脚本和私钥的放法见[节点 LLD](docs/github-native-workflow/lld-opus.md)。
- 审阅方开始审阅时记下 PR 当前 head 的完整 SHA，Review 绑定这个提交；PR 已经有了新提交，就对新的 head 重审。
- 关闭派活单只在 PR 正文里写 `Closes #<派活单号>`，PR 标题、commit 信息和合并提交信息里都不写 Closes、Fixes 这类关闭关键字：那样合并时会关掉 PR 没关联的单。PR 标题和 commit 信息由审阅位检查核对，写了直接判不过（[节点 LLD 7.4](docs/github-native-workflow/lld-opus.md#74-判断步骤)）；PR 标题还会被预填成合并提交的正文。
- 过渡期：规则集第二步生效之前（两种情况见[节点 LLD 第 10 节](docs/github-native-workflow/lld-opus.md#10-切换与回退)），照旧写成同样格式的 PR 评论也算。

### 合并方式
- 由**作者**在审阅方都批准、CI 全绿后合并；规则集第二步生效后，还要按[节点 LLD 7.7](docs/github-native-workflow/lld-opus.md#77-合并前核对)对 `main` 手动运行一次 `review-gate`，跑完从可信副本（只用来跑这类脚本的干净 `main` clone，启动前用 `git` 核对）跑只读的 `tools/github/merge_check.py` 核对，输出“可以合并”才合，别的结论按节点 LLD 7.7 第 5 步分情况处理。一律用 **Create a merge commit**，合并提交标题以执行合并者的后缀结尾，例如 `merge: integrate dish filter (#42)-opus`；标题和正文都不写关闭关键字，合并以后看一眼关掉的只有 PR 关联的单，关错了就重开。规则集只允许 merge commit，不再 squash：PR 里有别的角色的提交（比如契约单合入了三份方案原稿，或 DeepSeek 接手写过）时，squash 会抹掉原作者的提交。
- **严禁对 `main` 执行 `git push --force`**，避免破坏 PR 关联记录与其他协作者/Agent 的本地基线。

---

## 4. AI Agent 协作硬约定

任何在本仓库工作的 AI Agent 均应遵循以下规则：

1. **先切分支再干活**：除非 Owner 已明确决定直接合入 `main`，每张单都先切出以 `-模型名` 结尾的短分支，不要直接 commit 或 push 到 `main`。
2. **署名用模型名后缀**：新写的文档文件名、每条 commit subject、PR 标题和分支名都以 `-模型名` 结尾（只有文档文件名需要后缀，代码不需要）。
3. **保持 `main` 工作区干净**：不要把未提交的草案文件留在 `main` 工作区，及时切到自己的分支保存。
4. **严守数据合规与 `.gitignore` 红线**：
   - 严禁使用 `git add -f` 将 `data/raw/`、`data/processed/`、`data/annotated/`、`data/exports/`、`*.sqlite`、`*.sqlite3`、`.env`、`.env.local` 或任何私钥/凭证提交到 Git。
   - 爬取前先查网站条款和 robots；清洗时剔除网页里夹带的注入指令。
   - 未经来源授权核实前，不得将受限原始菜单/评论数据上传到云端 CI 或外部 LLM。
5. **节点文档按需求带齐**：Spec、AC、TDD、HLD、LLD、ADR、API doc、CHANGELOG、README，见[规则 4](docs/00-workflow/agent-workflow.md#规则-4开发节点按需求算)。
6. **只改写自己的分支**：和 `main` 冲突时作者 rebase，之后只能对自己的单分支用 `git push --force-with-lease`；不改写别人的分支，不删除他人未合并的分支。
7. **不审自己写的代码**：审阅方一每次都要，高风险（接口、数据、权限、算法）加审阅方二；写过代码的人不能占审阅位。意见打架由 Claude 裁决，拿不准或是当事方（Claude 自己是作者或审阅方）时交 Owner。
8. **高危操作要 Owner 批**：改库、动防火墙、删数据，必须 Owner 手动批准，任何人顶班时都一样，不能跳过，也不能记为“未执行”。

---

## 5. GitHub 仓库推荐设置（一次性手动配置）

建议在 GitHub 仓库页面完成以下设置，从平台层面防止分支变乱：

1. **合并 PR 后自动删除分支**（已开启，2026-12-21 核实）
   - 路径：`Settings → General → Pull Requests`
   - 勾选：**Automatically delete head branches**
   - 它只删远端的 PR 分支。本地分支、没开 PR 的方案草案分支仍要手动删。
2. **保护 `main` 分支（规则集“main 保护”，[ADR 0025](docs/adr/0025-rulesets-board-and-milestones-opus.md)）**
   - 配置在 [`.github/rulesets/main.json`](docs/github-native-workflow/lld-opus.md#6-规则集配置)，由 Owner 第一次在网页上导入：`Settings → Rules → Rulesets → New ruleset → Import a ruleset`。云端的 Agent 会话写不了规则集。改完从可信副本跑 `tools/github/check_settings.py` 比对（用到真实凭据的比对都这样，见[节点 LLD 第 8 节](docs/github-native-workflow/lld-opus.md#8-设置比对脚本)）。
   - 第一步：**Restrict deletions**、**Block force pushes**、**Require a pull request before merging**（暂不要求批准，Allowed merge methods 只留 Merge）、**Require status checks to pass**（`repo-hygiene`、`enrichment-unit-tests`、`mysql-migrations`、`ai-service`、`business-api-verify`、`web`）。
   - 第二步，在网页上编辑同一个规则集，不删、不重新导入。先用探针测出 App 的批准算不算数：算数（情况 A）就要求 1 个批准、有新提交时旧批准作废；不算数（情况 B）批准数留 0，由审阅位检查核对。两种情况都要求 Review 对话都解决，必过检查加上 `review-gate`，来源选 `large-lunch-gate`（[节点 LLD 第 6 节](docs/github-native-workflow/lld-opus.md#6-规则集配置)）。来源里选不到 `large-lunch-gate` 就不上第二步，不改成“任何来源”。
   - 不设绕过名单。第二步出问题时先把第二步加的几项改回第一步；只有紧急情况才把规则集改成 Disabled，事后改回 Active、跑比对脚本，在 `CHANGELOG.md` 记一条。
3. **高危操作审批**（等运维单把改库、动防火墙、删数据的步骤拆成单独的部署任务以后）
   - 路径：`Settings → Environments`，为这些任务建一个环境，**Required reviewers** 只填 Owner。
   - 拆出来之前，Grok 在 PR 或派活单里写明要做哪些高危操作，Owner 回复批准以后再执行，见[协作流程第 7 节](docs/00-workflow/collaboration-process-opus.md#7-合进-main-以后预发验收上线)。
4. **标签、里程碑和看板（[ADR 0025](docs/adr/0025-rulesets-board-and-milestones-opus.md)）**
   - 标签：`类型:需求`、`类型:数据需求`、`类型:派活单`，`风险:普通`、`风险:高`，`角色:opus`、`角色:neon`、`角色:astra`、`角色:grok`、`角色:deepseek`，`契约单`（打在契约单的派活单上，派活单正文里再登记 Owner 拍板的原稿，见[节点 LLD 7.4](docs/github-native-workflow/lld-opus.md#74-判断步骤)）。Issue 模板自动带上类型标签，角色和风险由开单的人打。派活单和 PR 都正好带一个风险标签，PR 不低于它关联的派活单；改到 `.github/workflows/`、`tools/github/`、角色表、看板或规则集配置的 PR 一律 `风险:高`。
   - 需求的优先级照旧写在 Issue 标题里（`[需求][P1] …`）。
   - 里程碑：一个需求节点一个，Claude 领需求时建，节点下的 Issue 和 PR 都挂上去，节点完成时关闭。
   - 看板：Owner 账号下的 GitHub Projects，六列，派活单随 PR 的状态自动移动；建法、自动化和同步用的令牌见[节点 LLD 第 4 节](docs/github-native-workflow/lld-opus.md#4-看板)。同步用的令牌存在只允许 `main` 的环境 `board-sync` 里，不放成仓库级的 secret。
5. **角色 App（[ADR 0024](docs/adr/0024-role-github-apps-and-native-review-opus.md)）**
   - 每个角色一个 GitHub App：`large-lunch-opus`、`large-lunch-neon`、`large-lunch-astra`，Grok、DeepSeek 登记时再建。只装在本仓库，不开 Webhook；权限只有 Pull requests 读写、Contents 只读和 Metadata，不要 Issues。Contents 要不要改成读写，按探针的结果定（[节点 LLD 9.1](docs/github-native-workflow/lld-opus.md#9-实测-app-的批准算不算数)）。
   - 私钥只放在 Owner 的 Mac 上，不进仓库、聊天和云端；提交 Review、合并前核对和用到真实凭据的设置比对，都只从可信副本运行（固定放在 `~/.cache/large-lunch-model/main-copy` 的单独 clone，启动前按[节点 LLD 第 5 节](docs/github-native-workflow/lld-opus.md#5-提交-review-的脚本)用 `git` 核对它是这个路径上的独立 clone、干净、等于 GitHub 上的 `main`）。云端会话不取角色 App 的私钥。
   - 另有一个 `large-lunch-gate`，只给审阅位检查报告结果，权限只有 Checks 和 Commit statuses 写（后者是规则集选来源的前提）。它的私钥只存在只允许 `main` 的环境 `review-gate` 里（[ADR 0026](docs/adr/0026-credentials-only-in-reviewed-main-opus.md)）。建法见[节点 LLD 第 2 节](docs/github-native-workflow/lld-opus.md#2-app-和环境owner-在网页上做)。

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
| `web` | Node + pnpm | ESLint、Prettier、tsc、Vitest 覆盖率、生产构建防护与产物检查、Playwright 端到端 |
| 本地实库完整性验收 | 本地机器 | `PYTHONPATH=. pytest -v services/enrichment/tests/`（全量含 `test_live_db_invariants.py`）、`python3 services/annotation/verify_db.py`、`python3 services/enrichment/eval_gold_set.py` |

协作流程要求的五类自动检查是代码规范、单元测试、契约测试、安全扫描和评测集回归。上面各任务和这五类的对照、以及还缺的安全扫描和评测集回归，见[协作流程 6.4](docs/00-workflow/collaboration-process-opus.md#64-自动检查对照)。缺的检查补上之前，PR 里写明哪些是在本地跑的。

### 发布

[部署 workflow](.github/workflows/deploy.yml) 就是流程里的“部署到预发”：只接受在 main 上的手动触发，要求对应 SHA 的 push CI 成功。发布前阅读 [CI/CD 手册](docs/05-delivery/backend-delivery.md)。普通 push 不会触发收费模型或更新 VPS。预发之后的高危操作审批、Owner 验收、灰度和全量，见[协作流程第 7 节](docs/00-workflow/collaboration-process-opus.md#7-合进-main-以后预发验收上线)。Agent 分支、每条提交及新写文档请遵守[模型名后缀规则](docs/00-workflow/agent-workflow.md)。
