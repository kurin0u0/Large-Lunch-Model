审阅结论：需修改（CR）
审阅的提交：8747d5262f76e7e433c9d5573cbd1b0827a84646

## 复查概述与命令核验

- **复查对象**：`kurin0u0/Large-Lunch-Model` PR #13（分支 `docs/github-native-workflow-opus`，本次复查提交 `8747d5262f76e7e433c9d5573cbd1b0827a84646`，上一轮提交 `2dc253d81f4c4fb3c49608b56984564246021a7c`，基线 `origin/main` `c72450be0b9b67fbfc0ef5c8c81395285f41df61`；相对上一轮 20 个文件变更，+1097 / -213；相对基线 23 个文件变更，+1473 / -29）。风险等级：高风险（权限 / 密钥）。
- **已运行的检查命令与结果**（均在只读 `<review-root>` 中执行）：
  1. 文档检查脚本：
     - 命令：`cd <review-root> && python3 -B tools/docs/check_workflow_docs.py`
     - 退出码：`0`
     - 输出：
       ```text
       links: ok
       flow chart in prose: ok
       flow chart in diagrams: ok
       retired rules: ok
       templates: ok
       chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 117
       ```
  2. 脚本语法检查：
     - 命令：`PYTHONPYCACHEPREFIX=<pycache-dir> python3 -B -m py_compile <review-root>/tools/docs/check_workflow_docs.py`
     - 退出码：`0`，无报错。
  3. 仓库状态与提交核对：
     - `git rev-parse HEAD` 为 `8747d5262f76e7e433c9d5573cbd1b0827a84646`；`git status --short --ignored` 无输出，工作区干净。
- **总体评价**：这一轮改动的架构方向非常扎实——新增 [ADR 0026](docs/adr/0026-credentials-only-in-reviewed-main-opus.md) 将带凭据任务收口到仅限 `main` 部署的专用 Environment，并拆出 `pr-events-relay.yml`、`review-gate.yml`、`board-sync.yml` 与专用的 `large-lunch-gate` App，第一轮 12 条意见中 11 条已彻底解决、1 条部分解决。但在围绕新架构补充的契约细节中，发现了 **4 处 P2 阻塞问题**（`submit_review.py --check` 用单仓作用域令牌导致安装范围审计必然失效；`review-gate.yml` 在 `workflow_run.pull_requests` 为空时无法按 PR 号做 `concurrency` 分组且仅重读 head 拦不住同 head 状态覆盖；`board_sync.py` 缺 `contentId`/B-19 反查接口且 `commits/{sha}/pulls` 查不到关闭未合并 PR；`pr-events-relay.yml` 实际运行 PR 分支版本导致“改工作流合并前不生效”表述不实并存在同 SHA 抑制重算边界）和 **3 条 P3 建议**。按规则，仍有未闭环或新发现的 P2 问题，本轮给出 **需修改（CR）**。

---

## 一、第一轮 12 条意见逐条核对

以下均直接对照 `8747d52` 上的实际文件内容核实（不以处理记录为准）：

| 编号 | 原级别 | 第一轮问题摘要 | 复查状态 | 依据（`8747d52` 文件:行号） |
| --- | --- | --- | --- | --- |
| neon-1 | P1 | `PROJECT_TOKEN` 放仓库级 secret，且 `board-sync` 仅单 workflow 文件，同仓 PR 改工作流即可偷令牌 | **已解决** | `PROJECT_TOKEN` 移入仅允许 `main` 部署的环境 `board-sync`，`GATE_APP_PRIVATE_KEY` 移入环境 `review-gate`（`docs/github-native-workflow/lld-opus.md:71-82,129`、`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:20`、`docs/github-native-workflow/hld-opus.md:12,41-42`、`docs/github-native-workflow/spec-opus.md:53`）；拆出无权限的 `pr-events-relay.yml` 与 `main` 上经 `workflow_run` 运行的 `board-sync.yml` / `review-gate.yml`（`lld-opus.md:10-11,130-137`、`hld-opus.md:17-19`、`docs/adr/0025-rulesets-board-and-milestones-opus.md:25`）；不检出 PR 代码、不读 relay 产物，并校验 `workflow_run.path`/`event`/`head_repository`（`lld-opus.md:133-135`、`docs/github-native-workflow/tdd-opus.md:87,91,99,123`）。作者不校验 relay 的 `conclusion` 而改由 `main` 上重算实时状态的取舍对令牌隔离成立（`pr-events-relay.yml` 自身带来的新边界见下文新意见 4）。 |
| neon-2 | P1 | 陌生人 `REQUEST_CHANGES` 挪卡；读 PR 缺 Review/head 契约；`Auto-add` 把陌生人 Issue 拉进看板 | **已解决** | `lld-opus.md:138-143` 明确读写分离（`GITHUB_TOKEN` 只读 PR/Review/Issue），Review 只认角色表机器人账号和 Owner，Issue 只认 OWNER/MEMBER/COLLABORATOR，PR 只认本仓分支；`docs/github-native-workflow/api-opus.md:27,29,37` 补齐 PR head 与 Review（含 `commit_id`）读取；`lld-opus.md:157` 写明草稿 PR 推新提交留在“开发中”；`lld-opus.md:115,119` 明确 `board-sync` 上线后一并关闭 `Auto-add to project` 和 `Item added to project`，上线前陌生人卡由 Owner 清理；对应测试 `tdd-opus.md:83,86,93-94,125`（B-6、B-9、B-16、B-17、E-10）。（新引入的 B-18/B-19 API 缺口见下文新意见 3。） |
| neon-3 | P2 | 第二步操作“网页编辑”与“重新导入”矛盾；清理过渡期文案文件清单不全 | **已解决** | 全部统一为“第一次导入，第二步在网页上编辑同一个规则集并跑比对脚本”（`lld-opus.md:12,14,223,227,295`、`hld-opus.md:15`、`docs/adr/0025-rulesets-board-and-milestones-opus.md:18`、`CONTRIBUTING.md:117`）；`lld-opus.md:295` 已列全五处需清理过渡期文字的位置（流程文档 6.3 第 5 步、`CONTRIBUTING.md` §3、Agent 规则的“推送前检查”、PR 模板的审阅说明、Spec 第 5 节）。 |
| neon-4 | P2 | `CONTRIBUTING.md` §3 仍允许 Squash and merge；Spec 差异表漏写 | **已解决** | `CONTRIBUTING.md:83` 已改为一律使用 **Create a merge commit**、不再 squash；`spec-opus.md:36` 已在 §4 差异表补齐该项。 |
| neon-5 | P2 | `submit_review.py` 缺校验 head 的 CLI 参数；令牌裁剪 `contents: write` 可能影响必需审阅 | **已解决** | `lld-opus.md:166,175,178` 与 `api-opus.md:14,17` 新增必填 `--expected-head <审阅时的完整 SHA>`（提交时作 `commit_id`）和探针专用 `--probe-contents-write`；`lld-opus.md:276,278` 明确探针依次测 Contents 只读、读写、以及必要时带 `contents: write` 的令牌；对应 `tdd-opus.md:49-51,116`（R-7a/b/c、E-1）。 |
| neon-6 | P2 | 流程文档未写何时建/挂里程碑；`milestoned` 误挪派活单；PR 关闭未合并去向未写 | **已解决** | `docs/00-workflow/collaboration-process-opus.md:54`（第 3 节“领一个需求”）已补写 Claude 建里程碑并挂需求 Issue（挪到“方案中”），与第 5 节 `collaboration-process-opus.md:80` 对齐；`lld-opus.md:150` 明确只有 `类型:需求` 挂里程碑才挪“方案中”、派活单不挪；`lld-opus.md:153` 补写 PR 关闭未合并时派活单回“待开发”（除非另有打开 PR 关联）；对应 `tdd-opus.md:80,95-96,98`（B-3、B-18、B-19、B-21）。 |
| neon-7 | P2 | `review-gate` 事件类型不全；PR 自改检查的信任边界；并发乱序风险 | **部分解决** | 事件类型已补全（`lld-opus.md:235` 显式列出 `pull_request` 9 种含 `labeled`/`unlabeled` 与 `pull_request_review` 3 种含 `dismissed`）；检查脚本、角色表和 `review-gate.yml` 已迁到 `main` 上运行并改由 `large-lunch-gate` 上报（`lld-opus.md:236-239`、`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:20-23`）。但**仍有两处未闭环**：(1) `lld-opus.md:240` 的 `concurrency` 按 PR 号分组在 `workflow_run.pull_requests` 为空时无法在 YAML 静态求值，且“写前只重读 head”拦不住同 head 状态覆盖（与 `tdd-opus.md:126` E-11 口径冲突）；(2) `pr-events-relay.yml` 仍执行 PR 分支版本，与 `lld-opus.md:237,255`、`adr/0026:27` 宣称“改工作流合并前不生效”不符。详见新意见 2 和 4。 |
| neon-8 | P2 | AC-6 漏 merge commit；AC-7 未兼顾备选方案及旧批准作废/对话解决测试；过渡期结束口径不闭合 | **已解决** | `docs/github-native-workflow/ac-opus.md:12`（AC-6）补上“只能用 merge commit”；`ac-opus.md:13`（AC-7）兼容情况 A、B 并关联 E-3、E-5 到 E-7、E-11、E-12；`tdd-opus.md:121-122` 补齐 E-6（新提交后旧批准作废）和 E-7（含情况 B 0 批准下对话解决）；过渡期结束条件在 `spec-opus.md:44`、`collaboration-process-opus.md:139`、`CONTRIBUTING.md:80`、`docs/adr/0024-role-github-apps-and-native-review-opus.md:31`、`lld-opus.md:292-295`、`docs/00-workflow/agent-workflow.md:65`、`.github/pull_request_template.md:45` 全部统一为规则集第二步（情况 A 或 B）生效之前。 |
| neon-9 | P3 | `check_settings.py` 漏列 `source_type` 及默认参数处理 | **已解决** | `lld-opus.md:261` 补上 `source_type` 并明确忽略 GitHub 自动补上的默认参数；对应 `tdd-opus.md:63,69`（S-1、S-7）。 |
| neon-10 | P3 | `spec-opus.md` §6 写“读写规则集”且漏提 GraphQL | **已解决** | `spec-opus.md:48` 已改为 REST 和 GraphQL、规则集只读不写。 |
| neon-11 | P3 | 角色 App 去 `issues: write`；探针完整 ref；`mergeable_state` 轮询；建 App 前核对表单 | **已解决** | `lld-opus.md:22-27,31-32`、`hld-opus.md:36`、`adr/0024:15`、`CONTRIBUTING.md:128` 均已去掉角色 App 的 Issues 权限并补上 Create 前表单核对；`lld-opus.md:274,277` 已补全 `refs/heads/probe/approval-base-opus` 和最多 2 分钟的 `mergeable_state` 轮询（以合并框提示为准）。 |
| neon-12 | P3 | `check_workflow_docs.py` 旧说法检查未覆盖 PR 模板 | **已解决** | `tools/docs/check_workflow_docs.py:329` 已改为 `for name in [*RULE_FILES, PR_TEMPLATE]:`，`tdd-opus.md:107,137`（D-3）已补用例与实测记录。 |

---

## 二、新发现与遗留问题（`2dc253d..8747d52` 及全量 PR）

1. **[P2] `submit_review.py --check` 用单仓作用域安装令牌调 `GET /installation/repositories`，必然只返回本仓库，无法验证安装范围（AC-4 / R-12 失效）**
   - 位置：`docs/github-native-workflow/api-opus.md:14-15`、`docs/github-native-workflow/lld-opus.md:52,176`、`docs/github-native-workflow/tdd-opus.md:56`、`docs/github-native-workflow/ac-opus.md:10`
   - 问题：
     - `api-opus.md:14` 定义的换安装令牌请求体固定带 `"repositories": ["Large-Lunch-Model"]`，紧接着 `api-opus.md:15` 与 `lld-opus.md:52` 用该安装令牌调用 `GET /installation/repositories` 来验证“能访问的仓库只有本仓库”（对应 AC-4 和 TDD R-12）。
     - 按 GitHub REST API 行为，调用 `POST /app/installations/{installation_id}/access_tokens` 时若指定了 `repositories`（或 `repository_ids`），签发的是**限定到这些仓库的作用域令牌**；用该令牌请求 `GET /installation/repositories` 时，GitHub **只会返回令牌作用域内的仓库子集**，而不是 App 安装实际被授予权限的全部仓库。
     - 按当前 API 契约实现，哪怕 Owner 安装 App 时误勾选了 10 个其他仓库，`--check` 读到的也永远只有 `Large-Lunch-Model` 一个仓库，造成安全审计假绿。
   - 建议：
     - 在 `api-opus.md:14-15` 与 `lld-opus.md:52` 区分两种换令牌请求：`--check` 审计安装范围时，调用 `POST /app/installations/{installation_id}/access_tokens` **不得传 `repositories`/`repository_ids`**（且权限仅需最小只读，例如 `{"permissions": {"metadata": "read"}}` 或仅读权限），再用该非限定仓库的安装令牌调 `GET /installation/repositories`（核对 `total_count == 1` 且唯一仓库为 `kurin0u0/Large-Lunch-Model`）；正式提交 Review 时继续保留 `"repositories": ["Large-Lunch-Model"]`。

2. **[P2] `review-gate.yml` 的 `concurrency` 分组在 `workflow_run.pull_requests` 为空时无法按 PR 号分组，且“写前只重读 head”覆盖不了同 head 状态竞争**
   - 位置：`docs/github-native-workflow/lld-opus.md:136,240`、`docs/github-native-workflow/tdd-opus.md:33,91,126`
   - 问题：
     1. **YAML `concurrency` 拿不到回退解析出的 PR 号**：GitHub Actions 官方语法规定，顶层 `concurrency.group` 在任何 job/step 运行之前静态求值，只能引用 `github`、`inputs`、`vars` 上下文，不能先调 REST API。但 `lld-opus.md:136`、`api-opus.md:26` 和 `tdd-opus.md:91`（B-14）都明确 `workflow_run.pull_requests` 可能为空（例如 fork PR、或部分非 `pull_request` 触发的 `workflow_run`）。若 `review-gate.yml` 按 `lld-opus.md:240` 直接以 `workflow_run.pull_requests[0].number` 分组并开 `cancel-in-progress: true`，一旦数组为空，多个不相关的 PR（甚至公开仓的 fork PR）会落进同一个空后缀分组并互相取消，导致合法 PR 的 `review-gate` 被误取消。
     2. **LLD 与 TDD E-11 在同 head 竞态上口径不一致**：`lld-opus.md:240` 写“算完、写结果之前再读一次 head，变了就不写”，`tdd-opus.md:33`（G-25）也只测了“运行中途 head 变了”；但 `tdd-opus.md:126`（E-11）期望“旧的那次发现 head **或状态**变了，不覆盖新的结果”。若在同一个 head SHA 上连续触发“批准 → 要求修改”或“批准 → 加 `风险:高`”，head SHA 根本没变，仅重读 head 无法阻止晚结束的旧运行用过时的 `success` 覆盖新的 `failure`。
   - 建议：
     1. 在 `lld-opus.md:240` 明确可落地的 `concurrency` 方案：先用无副作用条件过滤 `head_repository` 为本仓，再将 `concurrency.group` 设为 `${{ github.event.workflow_run.pull_requests[0].number || format('{0}:{1}', github.event.workflow_run.head_repository.full_name, github.event.workflow_run.head_branch) }}`（或拆两阶段 job：先解析 PR 号再在执行 job 上设 job 级 `concurrency`）；且对于 `review-gate` 建议优先评估 `cancel-in-progress: false`（串行排队，GitHub 会自动合并中间多余排队项为最多 1 个 pending），或配合写前状态复核避免取消窗口竞态。
     2. 同步 `lld-opus.md:240` 与 `tdd-opus.md:33,126`：明确写前校验除 `head_sha` 外是否一并复核标签与最新 Review 快照（或在串行 `concurrency` 下明确 E-11 的验证方式）。

3. **[P2] `board_sync.py` 缺少实现 `addProjectV2ItemById` 和 B-19 所需的 API 契约，且 `commits/{sha}/pulls` 无法可靠查出已关闭未合并的 PR**
   - 位置：`docs/github-native-workflow/api-opus.md:26,30,37-43`、`docs/github-native-workflow/lld-opus.md:136,151-153`、`docs/github-native-workflow/tdd-opus.md:95-96`
   - 问题：
     1. **缺少 Issue 节点 `id`（`contentId`）**：`api-opus.md:42` 调用 `addProjectV2ItemById(input: {projectId, contentId})` 需要 Issue 的 GraphQL 节点 ID，但 `api-opus.md:30` 的 `closingIssuesReferences` 查询仅取了 `number`、`repository { nameWithOwner }`、`labels`、`authorAssociation`，漏查 `id` 字段；§3 只写“接口和上一节一样”，实现者拿不到 `contentId`。
     2. **缺少 B-19 反查其他打开 PR 的接口**：`lld-opus.md:153` 与 `tdd-opus.md:96`（B-19）要求在 PR 关闭未合并时检查“是否还有别的打开着的 PR 关联同一派活单，若有则按那个 PR 的状态定列”。但 `api-opus.md` §2 和 §3 只有从 PR 查 Issue 的 `closingIssuesReferences`，没有任何从 Issue 反查其他打开 PR 的 REST 或 GraphQL 契约。
     3. **`GET /repos/{repo}/commits/{sha}/pulls` 不返回已关闭未合并 PR**：按 GitHub REST API 官方文档，提交不在默认分支时该接口返回的是 **merged 和 open** 的 PR，一般不返回已关闭且未合并（closed unmerged）的 PR。当 `pull_request: closed`（未合并）触发 `workflow_run` 且 `workflow_run.pull_requests` 为空时，按 `lld-opus.md:136` 回退调用 `commits/{sha}/pulls` 会查不到该 PR，导致 B-18 / B-19 失效。
     4. **多审阅方下“要求修改”的判定粒度未写明**：`lld-opus.md:151` 写“最新一条有效的‘要求修改’之后还没有新提交”，未写清是按**每个受信任审阅者各自最新一条非 COMMENTED Review** 判定（若 neon 要求修改后 astra 批准，派活单仍应留“开发中”），还是全局最新一条。
   - 建议：
     1. 在 `api-opus.md:30` 的 `closingIssuesReferences` 节点补上 `id` 字段；在 `api-opus.md` §3 补齐 B-19 所需的反查接口（例如通过 `GITHUB_TOKEN` 调 GraphQL 查仓库 open PR 的 `closingIssuesReferences` 或查该 Issue 的 `timelineItems` / 关联 PR）；
     2. 在 `lld-opus.md:136` 与 `api-opus.md:26` 为已关闭未合并 PR 补上回退查询方式（如 `GET /repos/{repo}/pulls?state=all&head=kurin0u0:{workflow_run.head_branch}` 并校验 `head.sha == workflow_run.head_sha`），并在实测中核对 `pull_request: closed` 时 `workflow_run.pull_requests` 是否非空；
     3. 在 `lld-opus.md:151` 明确与 §7 一致的按审阅者聚合口径：任一受信任审阅者（角色表机器人或 Owner）最新一条非 COMMENTED Review 为 `CHANGES_REQUESTED` 且对应当前 head（即之后无新提交）时，卡片位于“开发中”。

4. **[P2] `pr-events-relay.yml` 实际运行 PR 分支版本，文档宣称“PR 改这几个工作流合并前都不生效”不准确，存在同 SHA 抑制后续复算的边界**
   - 位置：`docs/github-native-workflow/lld-opus.md:235,237,255`、`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:21,27`、`docs/github-native-workflow/ac-opus.md:15`
   - 问题：
     - `lld-opus.md:237` 写“PR 里改了 `review_gate.py`、`review-roles.yml` 或**这几个工作流**，合并以前都不生效”，`adr/0026:27` 写“PR 改检查程序、角色表或**工作流**，合并以前都不生效”。
     - 这对 `review-gate.yml` 和 `board-sync.yml` 成立（`workflow_run` 只跑默认分支 `main` 上的版本），但对 `pr-events-relay.yml` **不成立**：`pr-events-relay.yml` 由 `pull_request`（及 `pull_request_review`）触发，按 GitHub Actions 模型运行的是 **PR 合并提交里的版本**（`lld-opus.md:235` 本身也写明“它是 PR 自己那一版的工作流”）。
     - 虽然修改 `pr-events-relay.yml` 既拿不到环境 secret，也伪造不出 gate App 的 `review-gate` 绿灯，但存在明确的**同 SHA 抑制重算边界**：若一个 PR 提前修改 `pr-events-relay.yml` 去掉 `labeled`/`unlabeled`/`dismissed` 或通过 `if:` 跳过 `changes_requested`，一旦该 head SHA 先拿到一次绿色 `review-gate`（例如最初误标 `风险:普通` 并获 1 批准），后续有人补加 `风险:高`、撤销批准或提交 `REQUEST_CHANGES` 时 relay 不会触发、`review-gate` 不会重算，该 SHA 上原来的绿灯会持续有效。
   - 建议：
     1. 修正 `lld-opus.md:237,255` 和 `adr/0026:27` 的表述：明确合并前不生效的是 `main` 上的 `review-gate.yml`、`board-sync.yml`、`review_gate.py`、`review-roles.yml`；`pr-events-relay.yml` 仍执行 PR 分支版本。
     2. 补强防线或明确边界：建议在 `review-gate.yml` 增加 `workflow_dispatch`（输入 PR 号）作为人工强制重算入口，并在 `lld-opus.md` §7 / `adr/0026` 写明修改 `.github/workflows/pr-events-relay.yml` 的 PR 按权限/安全高风险双审（必要时也可在 `review_gate.py` 中对触及 `pr-events-relay.yml` 的 PR 自动按高风险 2 批准要求或输出显眼告警）。

5. **[P3] `large-lunch-gate` App 申请了未使用的只读权限且换令牌未限定 `repositories`；`review-gate` 收到 `closed` 事件的行为未写明**
   - 位置：`docs/github-native-workflow/lld-opus.md:64,67,235-241`、`docs/github-native-workflow/hld-opus.md:40`、`docs/github-native-workflow/api-opus.md:31`
   - 问题：
     1. `lld-opus.md:64,67` 和 `hld-opus.md:40` 给 `large-lunch-gate` 申请了 `pull_requests: read`、`contents: read`、`issues: read`，但 `api-opus.md:26-31` 中全部读操作都用 `GITHUB_TOKEN`，向 gate App 换令牌时也只要了 `{"permissions": {"checks": "write"}}`。按最小权限原则，gate App 只需 `checks: write`（及隐含 `metadata: read`），可去掉其余三项只读权限；同时 `api-opus.md:31` 换令牌建议与 §1 对齐，带上 `"repositories": ["Large-Lunch-Model"]`。
     2. `pr-events-relay.yml` 因 `board-sync` 需要监听 `pull_request: closed`，共享它的 `review-gate.yml` 在 PR 关闭/合并时也会被触发。建议在 `lld-opus.md` §7 补一句：检测到 PR 已关闭（`state == "closed"`）时直接退出，不再创建或更新 `review-gate` check run。

6. **[P3] `board-sync.yml` 监听的 `issues` 活动类型与规则表存在未覆盖项及与内置工作流的重叠**
   - 位置：`docs/github-native-workflow/lld-opus.md:118-119,131,146-154`
   - 问题：`lld-opus.md:131` 让 `board-sync.yml` 监听 `issues` 的 `demilestoned`、`unlabeled`、`reopened`，但规则表（`lld-opus.md:146-154`）未写 `demilestoned`（需求摘除里程碑是否退回“需求池”）和 `unlabeled` 的行为；且 `reopened` 同时被看板内置工作流 `Item reopened` 统一设为“开发中”（`lld-opus.md:118`，重开需求 Issue 也会进“开发中”）又被 `board-sync.yml` 监听，存在竞态与口径重叠。
   - 建议：在看板同步单开工前明确 `demilestoned`/`unlabeled` 规则，以及 `reopened` 由 `board-sync` 按类型重算并关闭内置 `Item reopened`，或明确交由内置规则处理而不再在 `board-sync.yml` 中订阅 `reopened`。

7. **[P3] `submit_review.py` 的“干净 `main` 副本”校验在 LLD 与 TDD 间表述略有偏差**
   - 位置：`docs/github-native-workflow/lld-opus.md:171`、`docs/github-native-workflow/tdd-opus.md:55`
   - 问题：`lld-opus.md:171` 写“HEAD 是 `origin/main` 上的提交”（可被实现为 `is-ancestor`，允许停留在旧 commit），`tdd-opus.md:55`（R-11）写“HEAD 不在 `origin/main` 上”（指向 `HEAD == origin/main`），且未明确“工作区没有改动”是否拒绝未跟踪文件。
   - 建议：在 `lld-opus.md:171` 统一为 `HEAD == origin/main`（或明确说明是否先 `fetch` 及是否按 `git status --porcelain` 判空）。

---

## 三、GitHub 平台可行性与实测补充核对

除第一轮已列出的实测项（E-1 App 批准计入必需审阅、E-2 规则集 JSON 导入、E-4 classic PAT `project` 权限、E-5–E-7 审阅位检查与对话解决）外，针对本轮新引入的 `ADR 0026` 方案补充核对如下：

| 项目 | 可行性判断 | 依据 | 是否需 GitHub 实测 |
| --- | --- | --- | --- |
| **用 `workflow_run` 接 `pr-events-relay.yml` 并访问仅允许 `main` 的 Environment secret** | **可行** | GitHub Actions 官方文档确认：`workflow_run` 永远运行在默认分支 `main` 上，且使用 `main` 上的工作流定义；GitHub Free 公开仓库支持 Environments 与 Deployment branch policy（仅 `main`）。 | **必须实测（E-8）**：验证 `workflow_run` 与 `issues` 能访问仅限 `main` 的 `review-gate`/`board-sync` 环境，且非 `main` 分支工作流被拒绝。 |
| **gate App 仅靠 `checks: write` 读写 `review-gate` Check Run，且规则集按 `app_id` 识别** | **可行** | GitHub REST API 文档确认：`GET /repos/{owner}/{repo}/commits/{ref}/check-runs` 支持 `check_name` 和 `app_id` 查询参数（需 `checks: read`），`POST/PATCH /repos/{owner}/{repo}/check-runs` 需 `checks: write`；Rulesets 的 `required_status_checks[].integration_id` 可指定为自定义 GitHub App 的 App ID。 | **必须实测（E-12）**：确认 `review-gate` 上报一次后在规则集 UI 中可选中来源 `large-lunch-gate` 且 `integration_id` 为其 App ID（而非 15368）。 |
| **`workflow_run` 触发自 `pull_request_review` 时的 `pull_requests` 与 `head_sha` 字段** | **存在平台细节风险，须实测** | GitHub Actions 社区与文档已知：不同上游事件（尤其是 `pull_request_review` 或 fork PR）下 `workflow_run.pull_requests` 可能为空数组；且 `pull_request_review` 触发的 `workflow_run` 其 `head_sha` 指向 PR head commit 还是 merge commit、以及 `pull_request: closed`（未合并）时 `workflow_run.pull_requests` 是否填充，文档未做强保证。 | **必须实测（E-5 / E-4）**：在实现单实测 `pull_request`（含 `closed` 未合并、`labeled`）与 `pull_request_review`（`submitted`/`dismissed`）触发 `workflow_run` 时的实际 `pull_requests` 和 `head_sha` 载荷。 |
| **用限定 `repositories` 的安装令牌调 `GET /installation/repositories` 审计安装范围** | **不可行（会假绿）** | GitHub REST API 已知行为：生成安装令牌时传入 `repositories` 会将令牌作用域裁剪到该列表，再用它调 `GET /installation/repositories` 只返回令牌可见子集，看不到安装实际勾选的其他仓库（见新意见 1）。 | 否（改为不传 `repositories` 的只读安装令牌即可）。 |
| **用 `GET /repos/{repo}/commits/{sha}/pulls` 反查已关闭未合并 PR** | **不可靠** | GitHub REST API 官方文档：`List pull requests associated with a commit` 在提交不在默认分支时返回 **merged 和 open** PR，不保证返回已关闭未合并 PR（见新意见 3）。 | **建议实测**：若实测确认 `pull_request: closed` 时 `workflow_run.pull_requests` 为空，改用 `GET /repos/{repo}/pulls?state=all&head=...` 反查。 |
| **`required_review_thread_resolution: true` 配合 `required_approving_review_count: 0`（情况 B）** | **文档支持，建议实测** | GitHub Rulesets REST 文档中两者为独立参数，可分别配置。 | **必须实测（E-7）**：已在 TDD E-7 覆盖。 |

— Gemini（-neon），审阅方一