审阅结论：需修改（CR）
审阅的提交：33c774c5c6f071e81e485834bf38399a73356540

## 一、复查概述与检查命令结果

- **复查对象**：`kurin0u0/Large-Lunch-Model` PR #13（分支 `docs/github-native-workflow-opus`，风险等级：高风险（权限 / 密钥））。本轮审阅提交 `33c774c5c6f071e81e485834bf38399a73356540`，上一轮提交 `8747d5262f76e7e433c9d5573cbd1b0827a84646`，基线 `origin/main` `c72450be0b9b67fbfc0ef5c8c81395285f41df61`。本轮增量 `8747d52..33c774c` 共 2 个提交、20 个文件变更（+1176 / -174，其中两份存档的第二轮复查原文占 743 行）；全量相对基线 25 个文件变更（+2477 / -31）。
- **检查命令与结果**（均在只读 `<review-root>` 中执行）：
  1. 文档检查脚本：
     - 命令：`cd <review-root> && python3 -B tools/docs/check_workflow_docs.py`
     - 退出码：`0`
     - 完整输出：
       ```text
       links: ok
       flow chart in prose: ok
       flow chart in diagrams: ok
       retired rules: ok
       templates: ok
       chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 119
       ```
  2. 脚本语法检查：
     - 命令：`cd <review-root> && PYTHONPYCACHEPREFIX=<pycache-dir> python3 -B -m py_compile tools/docs/check_workflow_docs.py`
     - 退出码：`0`，无报错。
  3. 仓库状态核对：
     - `git rev-parse HEAD` 为 `33c774c5c6f071e81e485834bf38399a73356540`；`git status --short --ignored` 无输出，工作区干净。
- **总体评价**：这一轮的整体演进非常扎实——把 `review-gate` 和 `board-sync` 彻底重构为“不信事件载荷、每次按当前状态全量重算、单 job 固定组串行运行 + 定时/手动兜底”，同时修正了 `--check` 安装范围审计令牌、补齐了 `gate App` 满足规则集选来源所需的 `statuses:write`、清晰界定了“能保证什么”与方案原稿例外范围。上一轮遗留的 `neon-7` 及新意见 1–7 **全部已解决**。但在新拆分的 **LLD 第 9 节三次探针**和 **方案原稿例外的单提交截断边界** 中发现了 **2 处 P2 阻塞问题**（`R3-1`：9.2 复用 9.1 时从旧 `main` 切出的 `probe/approval-base-opus` 且未补占位提交，导致 9.2 的 P2 与 9.3 的 E-5/E-14 必然混入审阅位检查单的 `-neon` 提交和 `high_risk_paths` 改动而无法跑通，且 9.2 未剥离 9.1 的原生批准要求、9.3 中 E-9 后未还原即跑 E-11；`R3-2`：`GET /repos/{repo}/commits/{sha}` 无总文件数字段且最多返回 3,000 个文件，“超过 3,000 个”条件在真实 API 上永假），另有 **4 条 P3 建议**。按结论规则，仍有未闭环的 P2 问题，本轮结论为 **需修改（CR）**。

---

## 二、上一轮意见逐条核对表

以下均直接对照 `33c774c` 上的实际文件内容核实（不以处理记录说法为准），编号沿用第二轮复查报告（括号内对应处理记录中的编号）：

| 编号 | 原级别 | 上一轮问题摘要 | 复查状态 | 依据（`33c774c` 文件:行号） |
| --- | --- | --- | --- | --- |
| neon-7（上一轮剩余） | P2 | `review-gate.yml` 按 PR 号分组在 `workflow_run.pull_requests` 为空时无法静态求值，写前只重读 head 拦不住同 head 状态覆盖；`pr-events-relay.yml` 实际跑 PR 分支版本，与“改工作流合并前不生效”冲突 | **已解决** | 两处剩余问题均已随下方第 2 条、第 4 条一并闭环：改为每次全量重算 + 单 job 固定组串行 + 写前完整状态复核（`docs/github-native-workflow/lld-opus.md:252-257`）；修正 relay 执行版本表述并增加定时/手动重算与 `high_risk_paths` 约束（`docs/github-native-workflow/lld-opus.md:244-246,276`、`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:22,32`）。 |
| 1（`neon-R2-1`） | P2 | `submit_review.py --check` 用限定本仓库的令牌调 `GET /installation/repositories`，必然只返回本仓库导致安装范围审计假绿 | **已解决** | `docs/github-native-workflow/api-opus.md:14-16,22` 区分了提交 Review 令牌（限定 `repositories: ["Large-Lunch-Model"]`、`pull_requests: write`）与 `--check` 令牌（不带 `repositories`、仅 `metadata: read`），逐页读 `GET /installation/repositories` 核对 `total_count == 1`；同步更新 `docs/github-native-workflow/lld-opus.md:52,184`、`docs/github-native-workflow/hld-opus.md:38`、`docs/adr/0024-role-github-apps-and-native-review-opus.md:18`、`docs/github-native-workflow/ac-opus.md:10`、`docs/github-native-workflow/tdd-opus.md:84-85,87`（R-12、R-12b、R-14）；`gate App` 运行开头亦采用相同方式核对安装范围（`api-opus.md:36`、`lld-opus.md:255`、`tdd-opus.md:60` G-45）。 |
| 2（`neon-R2-2`） | P2 | `review-gate.yml` 的 `concurrency` 在 `workflow_run.pull_requests` 为空时拿不到 PR 号；写前只重读 head 覆盖不了同 head 状态竞争且与 E-11 口径冲突 | **已解决** | 放弃按 PR 号分组，改为单 job 固定组 `review-gate`、`cancel-in-progress: false` 串行全量重算，job 的 `if` 过滤非 relay/非本仓 `workflow_run`；写前复核 head、标签、Review 和关联单风险标签，变化则重算最多三次，仍在变判不过（`docs/github-native-workflow/lld-opus.md:252-257`）；TDD 同步对齐 `docs/github-native-workflow/tdd-opus.md:35,56,61-62,169`（G-25、G-41、G-46、G-47、E-11）。 |
| 3（`neon-R2-3`） | P2 | `board_sync.py` 缺 Issue 节点 `id`（`contentId`）和 B-19 反查接口；`commits/{sha}/pulls` 查不到关闭未合并 PR；多审阅方下“要求修改”判定粒度未写明 | **已解决** | `docs/github-native-workflow/api-opus.md:73,76-97,123-124` 改用 GraphQL 全量拉取打开着的 Issue（含 `id` 供 `addProjectV2ItemById` 使用）及 `closedByPullRequestsReferences(first: 20, includeClosedPrs: false)` 与 `reviews(last: 100, ...)`，不再依赖 `commits/{sha}/pulls`；`docs/github-native-workflow/lld-opus.md:139,160-161` 明确按每个受信任审阅者（角色表机器人和 Owner）各自最新一条非 COMMENTED Review 判定（且 `commit_id` 为当前 head），多 PR 关联同一单时“开发中”优先；对应 `docs/github-native-workflow/tdd-opus.md:127,131,133,139`（B-19、B-23、B-25、B-31）。 |
| 4（`neon-R2-4`） | P2 | `pr-events-relay.yml` 实际运行 PR 分支版本，“改工作流合并前不生效”不准确，存在同 SHA 抑制后续复算边界 | **已解决** | `docs/github-native-workflow/lld-opus.md:244-246,266-267,276` 和 `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:22,32,34` 明确区分 `main` 上合并前不生效的文件与跑 PR 自己版本的 `pr-events-relay.yml`，新增每 30 分钟 `schedule` 与 `workflow_dispatch` 兜底，并将 `.github/workflows/**`、`tools/github/**`、角色表、看板配置、规则集配置纳入 `high_risk_paths` 强制 `风险:高`（`lld-opus.md:103-108`、`docs/00-workflow/collaboration-process-opus.md:110,143,157`、`.github/pull_request_template.md:16,58`、`docs/github-native-workflow/tdd-opus.md:46-47,172` G-36/G-37/E-14）。 |
| 5（`neon-R2-5`） | P3 | `large-lunch-gate` 申请未使用的只读权限且换令牌未限定 `repositories`；PR 关闭时行为未写明 | **已解决** | `docs/github-native-workflow/lld-opus.md:64,67`、`hld-opus.md:40`、`adr/0024:22`、`adr/0026:24` 去掉 Pull requests、Contents、Issues 权限，仅保留 Checks 写、Metadata 只读及规则集选来源要求的 Commit statuses 写；`docs/github-native-workflow/api-opus.md:37` 写结果令牌限定 `repositories: ["Large-Lunch-Model"]` 且只要 `checks: write`；全量重算仅处理打开着的 PR，关闭的不算、不写（`lld-opus.md:252`、`tdd-opus.md:63,65` G-48/G-50）。 |
| 6（`neon-R2-6`） | P3 | `board-sync.yml` 监听 `issues` 的 `demilestoned`、`unlabeled`、`reopened` 未写规则，且 `reopened` 与看板内置 `Item reopened` 重叠 | **已解决** | `docs/github-native-workflow/lld-opus.md:127,162` 明确需求摘里程碑回“需求池”、改类型标签按新类型算、重开按表重算，且 `board-sync` 上线后连同内置 `Item reopened` 一起关闭；对应 `docs/github-native-workflow/tdd-opus.md:135-137,168`（B-27、B-28、B-29、E-10）。 |
| 7（`neon-R2-7`） | P3 | `submit_review.py` “干净的 `main` 副本”校验在 LLD 与 TDD 表述有偏差 | **已解决** | `docs/github-native-workflow/lld-opus.md:178` 与 `docs/github-native-workflow/tdd-opus.md:83`（R-11）已完全统一为：先 `git fetch origin main`，确认 `HEAD == origin/main`（落后也不行），且 `git status --porcelain --untracked-files=all` 无任何输出。 |

---

## 三、本轮增量核查结论与新发现的问题

### 重点核查方向小结（`8747d52..33c774c`）

1. **`review-gate` 与 `board-sync`“每次按当前状态全量重算、串行运行”**：整体闭合。放弃从事件载荷解析 PR 号/卡号后，彻底消除了 `workflow_run.pull_requests` 为空、关闭未合并 PR 查不到、同 head 并发覆写和事件乱序等结构性隐患；写前复核（`lld-opus.md:257`）、多 PR 共享同 head SHA 判不过（`lld-opus.md:256`）和读/写失败 fail-closed 处理（`lld-opus.md:258`）均自洽。仅存在两处可收紧的 P3 细节（见 `R3-3`、`R3-4`）。
2. **LLD 第 7 节“能保证什么”**：表述诚实且基本成立。明确了结论只代表读取时间点、区分了有事件改动（1–2 分钟）与无事件改动（30 分钟定时或手动运行）、准确描述了 `GITHUB_TOKEN` 不递归触发工作流的例外规则，并将“合并前确认读取时间”写入流程 6.3 第 9 步和 PR 模板自查清单。存在一处轻微口径收敛建议（见 `R3-6`）。
3. **gate App 权限与规则集来源绑定**：已核对 GitHub 官方文档（`Available rules for rulesets`），给 `large-lunch-gate` 安装增加 `statuses:write` 确为规则集选来源的前提，运行时令牌只拿限定本仓的 `checks: write` 符合最小权限原则，“选不到来源就不上第二步、不退而选任何来源”防线严谨。存在一处与 AC-4 对齐的 P3 小缺口（见 `R3-4`）。
4. **LLD 第 9 节三次探针的独立性**：**尚未闭合，存在阻塞级 P2 问题（见 `R3-1`）**。
5. **方案原稿例外的范围**：限定为关联本仓、自己人开的带 `契约单` 标签派活单的非合并、非作者提交且全部文件落在 `draft_paths` 并为 `status: added`，边界收紧得很稳健；但在单提交文件列表截断判断上存在与 GitHub REST API 实际响应不符的 P2 问题（见 `R3-2`）。
6. **`tools/docs/check_workflow_docs.py` 放宽 `docs/04-reviews/` 链接检查**：整体方向恰当、不构成阻塞（严格限定在逐字归档目录内，且仍校验目标文件与 `#anchor` 存在），有两处边界可进一步收紧（见 `R3-5`）。

---

### 新发现的问题列表

#### R3-1 [P2] LLD 第 9 节三次探针复用旧基线分支且未隔离规则集与 PR 状态，按文档步骤 9.2 和 9.3 必然跑不通

- **位置**：`docs/github-native-workflow/lld-opus.md:10,304-307,321-328,330-333`、`docs/github-native-workflow/tdd-opus.md:163,167,169-170,172`
- **问题**：
  1. **9.1 → 9.2 复用旧基线分支 `probe/approval-base-opus` 导致 P2 与 E-14 混入真实提交，9.2 第 2 步和 9.3 无法通过**：
     - 9.1 在“App 建好、Review 脚本单合并以后”执行（`lld-opus.md:304,306-307`），由 Claude 从当时的 `main` 推出 `probe/approval-base-opus`，并用临时规则集 T 保护 `refs/heads/probe/approval-base-opus`（要求走 PR、1 个批准）。此时审阅位检查单尚未合并。
     - 随后，**审阅位检查单**合入 `main`——按 `lld-opus.md:10`，该单由 **Gemini（`-neon`）** 负责，改动 `.github/workflows/pr-events-relay.yml`、`.github/workflows/review-gate.yml`、`tools/github/review_gate.py`。
     - 9.2 在“审阅位检查单合并以后”执行（`lld-opus.md:321,323-324`）：Claude 直接从新的 `main` 推出 `probe/gate-head-opus`（且未写独立的占位提交），开一个合到旧 `probe/approval-base-opus` 的 PR（P2），打 `风险:普通`，然后要求“neon 批准 P2，等 `review-gate` 变成通过”。
     - 由于 `probe/approval-base-opus` 从未更新到新 `main`（且被活跃的临时规则集 T 挡住，无法直接推送快进），P2（`probe/approval-base-opus..probe/gate-head-opus`）的 diff 会包含 9.1 到 9.2 之间合入 `main` 的全部提交和改动：一方面混入 Gemini（`-neon`）的提交，使 `review-gate` 将 `neon` 判定为写过代码的角色而排除其批准；另一方面改动命中 `high_risk_paths`（`.github/workflows/**`、`tools/github/**`），使 `风险:普通` 必判不过。因此 **9.2 第 2 步根本无法变成通过**，后续 9.3 的 **E-5**（`风险:普通` 下由 neon 批准放行）和 **E-14**（另开合到同一基线分支的探针 PR 改 `pr-events-relay.yml`，而旧基线上甚至尚未存在该文件）也都无法按步骤执行。
  2. **9.2 未剥离 9.1 遗留的原生批准数，在情况 B 下不能独立判定来源绑定**：
     - 9.1 在 T 上设置了 1 个原生批准（`lld-opus.md:306`）；9.2 第 3 步（`lld-opus.md:325`）仅在 T 上追加 `review-gate`，未把原生批准数改为 0。若 9.1 测出情况 B（App 批准不算数），9.2 第 5 步测 E-12 时合并框会同时受“缺 1 个原生批准”阻塞，无法将 `review-gate` 来源绑定作为单一变量独立判定。
  3. **9.3 中 E-9 紧接 E-11 共用 P2 却未还原高风险路径改动**：
     - `lld-opus.md:333` 要求在 P2 上依次测 `E-5、E-6、E-7、E-9、E-11`。`tdd-opus.md:167`（E-9）在 P2 中修改了 `tools/github/review_gate.py`（命中 `high_risk_paths`），但未写明在 E-11 前还原该改动（相比之下 9.2 第 5 步明确写了“之后删掉这个工作流”），会导致紧接其后的 E-11（`tdd-opus.md:169`）在连续切换风险标签时持续命中高风险路径，干扰预期结果判定。
- **建议**：
  1. 在 9.2 开始前使用基于最新 `main` 切出的干净基线分支（例如 9.1 结束后删掉 `probe/approval-base-opus` 并由最新 `main` 重建，或 9.2 改用新的 `probe/gate-base-opus` 并更新 T 的 `ref_name.include` 为 `refs/heads/probe/gate-base-opus`），并在 `probe/gate-head-opus` 上显式提交一条仅改非高风险占位文件的 `-opus` 提交再开 P2（E-14 同样从最新 `main` 切分支、合到新基线分支）。
  2. 在 9.2 第 3 步编辑 T 时，明确将原生批准数设为 `0`、仅保留 `review-gate`（来源 `large-lunch-gate`），使 9.2 的来源绑定和 E-12 独立于 9.1 的结果；9.3 第 1 步再按情况 A/B 切换成完整配置。
  3. 在 9.3 第 2 步将 E-9 放到 E-11 之后（或明确在 E-9 后还原 `review_gate.py` 改动 / 另开探针 PR），避免污染 E-11 的风险标签测试。

#### R3-2 [P2] 方案原稿例外的单提交截断判断条件（“超过 3,000 个”）在 `GET /repos/{repo}/commits/{sha}` 上不可观测

- **位置**：`docs/github-native-workflow/lld-opus.md:273`、`docs/github-native-workflow/api-opus.md:33`、`docs/github-native-workflow/tdd-opus.md:28`（G-18）
- **问题**：
  - `lld-opus.md:273` 写明契约单原稿例外的截断条件为“GitHub 一个提交最多列 3,000 个文件，**超过就算读不全**”，`tdd-opus.md:28`（G-18）对应写作“契约单上，某个提交改动的文件**超过 3,000 个**，读不全”。
  - 核对 GitHub REST API 官方文档：`GET /repos/{owner}/{repo}/commits/{ref}` 的响应只包含 `stats`（增删**行数**）和分页的 `files` 数组（每页最多 300 项，总上限 **3,000 项**），**不提供总文件数字段**（不同于 `GET /repos/{repo}/pulls/{n}` 有 `changed_files` 整数可供 G-37 判 `> 3000`）。
  - 因此在真实 API 响应中，逐页收集到的 `files` 长度最多为 3,000，**永远不可能出现 `len(files) > 3000`**。若实现单按字面写 `len(files) > 3000` 并用超过 3,000 项的假 fixture 测 G-18，面对真实 3,001+ 文件的提交时截断兜底会静默失效。
- **建议**：
  - 将 `lld-opus.md:273`、`api-opus.md:33` 和 `tdd-opus.md:28`（G-18）的判定口径统一改为 **达到 3,000 个文件（`len(files) >= 3000`）或分页达到上限后仍有下一页即按读不全处理（fail-closed，视为写过代码）**，并注明该接口无总文件数字段，与 `pulls/{n}` 的 `changed_files > 3000`（G-37）区分开。

#### R3-3 [P3] `high_risk_paths` 核对未显式提及重命名文件的 `previous_filename`

- **位置**：`docs/github-native-workflow/lld-opus.md:276`、`docs/github-native-workflow/api-opus.md:31`、`docs/github-native-workflow/tdd-opus.md:46`（G-36）
- **问题**：当 PR 用 `git mv` 将高风险文件移出受保护目录（例如将 `.github/workflows/pr-events-relay.yml` 或 `tools/github/review_gate.py` 重命名为普通路径文件）时，`GET /repos/{repo}/pulls/{n}/files` 返回项的 `status` 为 `renamed`，`filename` 是新路径（不在 `high_risk_paths` 内），原路径在 `previous_filename` 中。若实现时只匹配 `filename`，即可借重命名变相删除关键文件而绕过 `风险:高` 要求。
- **建议**：在 `lld-opus.md:276` 和 `api-opus.md:31` 补一句：匹配 `high_risk_paths` 时同时检查 `filename` 和（重命名时的）`previous_filename`；在 TDD G-36 顺手补上重命名出高风险目录的子场景。

#### R3-4 [P3] `review_gate.py` 启动核对漏检 gate App 安装权限（与 AC-4 不齐），且额度预检未涵盖 GraphQL 配额

- **位置**：`docs/github-native-workflow/lld-opus.md:255,259`、`docs/github-native-workflow/api-opus.md:28,36`、`docs/github-native-workflow/tdd-opus.md:59-60`（G-44、G-45）、`docs/github-native-workflow/ac-opus.md:10`（AC-4）
- **问题**：
  1. `ac-opus.md:10`（AC-4）写明 gate App 的“权限和 LLD 第 2 节一致”由审阅位检查每次运行开头的核对（G-45）覆盖，但 `lld-opus.md:255`、`api-opus.md:36` 和 `tdd-opus.md:60`（G-45）只写了核对安装数量、账号/`selected` 和仓库范围，未要求比对 `GET /app/installations` 返回的 `permissions`（应为 `checks: write`、`statuses: write`、`metadata: read`）。
  2. `lld-opus.md:259` 的 `GET /rate_limit` 预检只估算了 REST 请求额度（`resources.core`，1,000 次/小时），但 `review_gate.py` 同时使用 `GITHUB_TOKEN` 调用 GraphQL 查关联单（`api-opus.md:35,41-55`），GitHub 对 `GITHUB_TOKEN` 的 GraphQL 另有独立的每小时 1,000 points 配额（`resources.graphql`）。
- **建议**：在 `lld-opus.md:255` 与 `tdd-opus.md:60`（G-45）补上核对 gate App 安装权限与 2.2 一致；在 `lld-opus.md:259` 顺手注明 `GET /rate_limit` 一并检查 `resources.core.remaining` 与 `resources.graphql.remaining`。

#### R3-5 [P3] `tools/docs/check_workflow_docs.py` 放宽 `docs/04-reviews/` 链接检查的边界可再收紧并提示网页端 404

- **位置**：`tools/docs/check_workflow_docs.py:34,280-282`、`docs/github-native-workflow/tdd-opus.md:151`（D-5）
- **问题**：
  - 本轮为保留逐字存档的审阅原文，在 `check_workflow_docs.py:281-282` 仅对 `REVIEWS_DIR in md.parents` 增加“相对所在目录找不到时再按仓库根目录 `ROOT` 查找”的兜底，不放宽任何正文规范文档且仍校验文件和锚点存在，这个取舍本身是合理的。
  - 但有两点隐患：(1) 在 GitHub 网页端浏览 `docs/04-reviews/` 下的文档时，不带前导 `/` 的仓库根路径链接（如 `docs/adr/0026-...`）实际仍会解析成 `docs/04-reviews/docs/adr/...` 而报 404，脚本静默通过会让人误以为链接在 GitHub 上可点；(2) `dest = (ROOT / path_part).resolve()` 未拦截前导 `/` 或 `..` 越出仓库根目录（Python 中 `ROOT / "/etc/hosts"` 会脱离 `ROOT`）。
- **建议**：在兜底分支限制 `not path_part.startswith("/")` 并检查 `dest.is_relative_to(ROOT)`，避免任何路径逃逸；可选在命中该兜底时输出一行非致命提示，提醒作者/审阅方该链接仅按仓根解析、GitHub 网页端不可直点。

#### R3-6 [P3] LLD 第 7 节合并前自查的改动列举略窄于前文提及的无事件改动

- **位置**：`docs/github-native-workflow/lld-opus.md:266-267`、`docs/00-workflow/collaboration-process-opus.md:143`、`.github/pull_request_template.md:58`
- **问题**：`lld-opus.md:266` 已明确“在侧栏手动关联派活单”属于没有事件的改动（依赖 30 分钟定时或手动重算），但紧接着 `lld-opus.md:267`（以及 `collaboration-process-opus.md:143`、`.github/pull_request_template.md:58`）在作者合并前核对项中只写了“晚于最后一次推送、Review 和标签改动”，漏列了“侧栏关联派活单 / 派活单改标签”（而 `hld-opus.md:29`、`adr/0026:34`、`ac-opus.md:21` 统一写作“最后一次改动”，覆盖更全）。
- **建议**：可将上述三处略微扩写为“最后一次推送、Review、标签或关联派活单的改动”，与 `lld-opus.md:266` 对齐。

---

## 四、GitHub 平台可行性核对

本轮增量涉及的新平台假设对照 GitHub 官方公开文档（`docs.github.com`）核对如下：

| 项目 | 核对结果 | 依据 | 是否需 GitHub 实测 |
| --- | --- | --- | --- |
| **规则集必过检查绑定自定义 App 来源需 `statuses:write`** | **成立** | `docs.github.com`（*Available rules for rulesets*）明确要求：App 已安装在仓库且具 `statuses:write` 权限、最近提交过 check run、规则集里已有对应必过检查。 | **必须实测（E-12，LLD 9.2）** |
| **GraphQL `Issue.closedByPullRequestsReferences` 的 `includeClosedPrs` 与 `excludeUserLinked`** | **成立** | `docs.github.com` GraphQL 文档确认两参数存在且默认均为 `false`；`PullRequest.closingIssuesReferences` 亦具默认 `false` 的 `excludeUserLinked`。 | 建议在看板同步单实测录真实响应（含 `author.login` 格式） |
| **`GET /repos/{repo}/commits/{sha}/check-runs` 支持 `check_name` + `app_id`，且 `PATCH` 可更新已完成 check run** | **成立** | `docs.github.com` REST API 文档确认两者均为支持参数，且 `PATCH /repos/{owner}/{repo}/check-runs/{check_run_id}` 支持更新 `status: completed`、`conclusion` 和 `output`。 | **必须实测（E-5、E-11）**：验证同 head 上 `PATCH` 切换 `success`/`failure` 后规则集合并框即时生效 |
| **`GITHUB_TOKEN` 不递归触发工作流的例外列表与双配额** | **成立（需注意 GraphQL 独立配额）** | `docs.github.com`（*Triggering a workflow*、*Rate limits*）确认例外为 `workflow_dispatch`、`repository_dispatch` 及需批准的 `pull_request`（`opened`/`synchronize`/`reopened`）；`GITHUB_TOKEN` 在标准仓为 REST 1,000 次/小时、GraphQL 1,000 点/小时。 | 否（已写入 `R3-4` 建议同步检查 `graphql` 额度） |
| **`GET /repos/{repo}/commits/{sha}` 的文件分页与上限** | **无总文件数字段，最多 3,000 项** | `docs.github.com`（*Get a commit*）确认超 300 文件分页、硬上限 3,000 文件，且响应无总文件数字段（见 `R3-2`）。 | 否（按 `>= 3000` 判读不全即可） |
| **job 级 `if: false` 跳过时不顶掉同 job 级 `concurrency` 组中排队中的运行** | **文档未逐字保证，需实测** | `docs.github.com` 仅说明 `if: false` 标记为 `skipped` 以及 `concurrency` 默认单排队项替换规则，未逐字承诺跳过 job 与同组 pending job 的交互细节。 | **建议实测**：在审阅位检查/看板同步实现单上与 E-11 一并验证 |

— Gemini（-neon），审阅方一
