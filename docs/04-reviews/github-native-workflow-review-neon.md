审阅结论：需修改（CR）

## 审阅对象与核验结果

- **审阅对象**：`kurin0u0/Large-Lunch-Model` PR #13（分支 `docs/github-native-workflow-opus`，HEAD `2dc253d81f4c4fb3c49608b56984564246021a7c`，基线 `origin/main` `c72450be0b9b67fbfc0ef5c8c81395285f41df61`，共 19 个变更文件，+584 / -24）。风险等级：高风险（权限 / 密钥）。
- **已运行的命令与结果**（均在只读 `<review-root>` 下执行，无写入改动）：
  1. `git -C <review-root> status -sb && git -C <review-root> rev-parse HEAD origin/main && git -C <review-root> diff --stat origin/main...HEAD && git -C <review-root> log --oneline origin/main..HEAD`：退出码 0；HEAD 确为 `2dc253d81f4c4fb3c49608b56984564246021a7c`，基线 `origin/main` 为 `c72450be0b9b67fbfc0ef5c8c81395285f41df61`，共 19 个文件变更。
  2. `cd <review-root> && python3 -B tools/docs/check_workflow_docs.py`：退出码 0；输出 `links: ok`、`flow chart in prose: ok`、`flow chart in diagrams: ok`、`retired rules: ok`、`templates: ok`、`chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 113`。
  3. `PYTHONPYCACHEPREFIX=<pycache-dir> python3 -m py_compile <review-root>/tools/docs/check_workflow_docs.py`：退出码 0，无语法错误。
  4. `git -C <review-root> status --short --ignored`：退出码 0，无输出，确认未污染工作区。
- **总体评价**：PR #13 的九项节点文档齐全（Spec、AC、TDD、HLD、LLD、ADR 0024–0025、API、`CHANGELOG.md`、`README.md`），流程 v2 的泳道图步骤保持未变，对个人账号仓库下 GitHub App、Rulesets 与 Projects v2 的现实限制调研扎实，且合理设计了规则集两步上线与探针实测回退机制。但在**高风险安全边界（`PROJECT_TOKEN` 隔离与公开仓库陌生人攻击面）**以及**文档内部契约一致性（第二步更新方式、合并方式、`submit_review.py` CLI 契约）**上存在阻塞性 P1/P2 问题，需在契约单合入前修清，以免后续实现单按错误契约落地。

---

## 审阅意见

1. **[P1] `PROJECT_TOKEN` 放在仓库级 Actions secret 且 `board-sync` 仅规划单 workflow 文件，无法挡住同仓 PR 改工作流偷令牌**
   - 位置：`docs/github-native-workflow/lld-opus.md:11,87-88`、`docs/github-native-workflow/hld-opus.md:16,37,58`、`docs/github-native-workflow/spec-opus.md:15,51`、`docs/adr/0025-rulesets-board-and-milestones-opus.md:23`
   - 问题：
     1. 按 GitHub Actions 官方安全模型，只有**来自 fork 的 PR** 才会被屏蔽仓库 secrets；**本仓库分支开的 PR**（这正是本仓库所有 Agent 开发单的默认形态）触发 `pull_request` 和 `pull_request_review` 时，运行的是 PR 分支 merge commit 里的 workflow 文件，且**默认可以读取全部仓库级 Actions secret**。因此，只要 `PROJECT_TOKEN` 存为“仓库的 Actions secret”，任意一个尚未经过审阅的同仓 PR 只要修改 `.github/workflows/ci.yml` 或任何 `pull_request` / `pull_request_review` workflow，就能直接读取并外泄 `PROJECT_TOKEN`——`lld-opus.md:88` 宣称的“PR 里改了工作流也拿不到令牌”在当前方案下**不成立**。
     2. `lld-opus.md:11` 与 `hld-opus.md:16,58` 均只规划了单个文件 `.github/workflows/board-sync.yml`。按 GitHub Actions 官方 `workflow_run` 权限隔离模式，监听 `pull_request_review` 的无权限中继 workflow 与监听 `workflow_run`、持有 `PROJECT_TOKEN` 的特权 workflow 必须拆成**两个独立的 workflow 文件**（后者通过 `on.workflow_run.workflows` 指定前者名称并校验 `conclusion == 'success'`），不能合在同一个 YAML 文件里。
   - 建议：
     1. 利用 GitHub Free 公开仓库已支持的 **Environments + Deployment branch policies**（官方文档确认公开仓库可用）：建一个专用 Environment（例如 `board-sync`），Deployment branch policy 仅允许 `main` 分支，将 `PROJECT_TOKEN` 存为该 **Environment secret** 而非仓库级 secret。这样运行在 `refs/pull/<n>/merge` 的 `pull_request` / `pull_request_review` 无法访问该 Environment，只有运行在 `refs/heads/main` 的 `issues`、`pull_request_target`、`workflow_run` 才能拿到令牌（注：`pull_request_target` / `workflow_run` 匹配 `main` 部署分支策略需在看板同步单上实测确认，并留意公开仓库下 GitHub 对 `pull_request_target` 的策略限制）。
     2. 在 HLD/LLD 文件清单中明确拆分为两个 workflow 文件（如 `board-sync-review-relay.yml` 与 `board-sync.yml`）。

2. **[P1] 公开仓库中陌生人可对本仓 PR 提交 `REQUEST_CHANGES` 乱挪看板卡，且内置 `Auto-add` 会将陌生人开的 Issue 直接拉进看板**
   - 位置：`docs/github-native-workflow/lld-opus.md:74-75,89,97-98,101`、`docs/github-native-workflow/api-opus.md:26`、`docs/github-native-workflow/tdd-opus.md:54-66`
   - 问题：
     1. **陌生人 Review 挪卡**：本仓库是公开仓库，GitHub 允许任何外部账号对本仓分支开的 PR 提交 `REQUEST_CHANGES` Review。`lld-opus.md:89` 只限制了“本仓库分支开的 PR”和“Owner/协作者开的 Issue”，**没有校验 Review 提交者身份**；按 `lld-opus.md:97`，任何陌生人提交一条 `REQUEST_CHANGES` 就能把派活单从「审阅中」挪回「开发中」。
     2. **`board_sync.py` 缺少 Review 与 head 状态的 API 契约**：`lld-opus.md:88` 要求 `workflow_run` 只传纯数字 PR 号、由 `board_sync.py` 自己重读 PR；但 `api-opus.md:26` 给出的 GraphQL 查询只查了 `isDraft`、`headRepository { nameWithOwner }`、`closingIssuesReferences`，完全没查 `reviews` 和 `headRefOid`（或提交/Review 时间顺序），无法在重读时判断“是否有角色表内合法审阅方针对当前状态要求修改”以及“收到要求修改后作者是否又推了新提交”。
     3. **陌生人开 Issue 污染看板**：`lld-opus.md:74` 配置看板内置规则 `Auto-add to project` 过滤条件为 `is:issue is:open`。按 GitHub Projects v2 官方文档，`Auto-add` 仅支持 `is`、`label`、`reason`、`assignee`、`no`，**不支持 `author:` 过滤**。在公开仓库中，任何陌生人开的 Issue 都会被 `Auto-add` 自动拉进 Owner 的看板（即便 `board-sync` 上线后按 B-9 忽略该 Issue，陌生人卡片仍已留在看板上成为无 Status 的脏卡片；`board-sync` 上线前还会被 `Item added to project` 移进「需求池」）。
   - 建议：
     1. 在 `lld-opus.md` §4.2 与 `api-opus.md` 明确：`board_sync.py` 重读 PR 时同时查询 `headRefOid` 与 PR Reviews，**仅认 `.github/review-roles.yml` 中的角色 App（及可选的 Owner/协作者）提交的 Review**，忽略外部陌生人 Review；明确草稿 PR 推送新提交时仍停留在「开发中」。在 TDD §4 补测“陌生人对本仓 PR 提交 `REQUEST_CHANGES` 不挪卡”和“草稿 PR 推提交留在开发中”。
     2. 既然 `lld-opus.md:101` 已由 `board-sync` 负责将校验过作者的 Issue 加入看板（`addProjectV2ItemById`），应在 `lld-opus.md:74-75` 写明：`board-sync` 上线后一并关闭 `Auto-add to project`（不止关闭 `Item added to project`），完全由 `board-sync` 校验身份后再加卡；过渡期在 `Auto-add` 开启期间注明需人工清理陌生人 Issue。

3. **[P2] 规则集第二步上线操作自相矛盾：“不删不重导直接网页编辑” vs “Owner 重新导入”**
   - 位置：`docs/github-native-workflow/lld-opus.md:12,166,205`
   - 问题：
     - `lld-opus.md:166` 明确写“换成第二步时不删不重导，直接在网页上编辑现有的‘main 保护’，照第二步改那四处，免得中间有一段时间没有保护”。
     - 但 `lld-opus.md:12` 写“启用第二步 | Claude 改配置，Owner 导入”，`lld-opus.md:205` 写“第二步上线那天：改 `.github/rulesets/main.json`，Owner 重新导入”。
     - 按 GitHub Rulesets 网页端行为，`New ruleset → Import a ruleset` 是**新建规则集**而非原地覆盖同名规则集（同名会被拦截或产生重复规则集，且若先删再导会出现保护空窗期）。`lld-opus.md:166` 的“网页直接编辑现有规则集 + 跑 `check_settings.py` 对账”才是正确做法，第 1 节与第 10 节与之直接冲突。
     - 此外，`lld-opus.md:205` 写切换时只“流程文档 6.3 第 5 步删掉过渡期那句话”，遗漏了同样写了过渡期的 `CONTRIBUTING.md:79`、`docs/00-workflow/agent-workflow.md:65`、`.github/pull_request_template.md:43`。
   - 建议：统一 `lld-opus.md:12,205` 为“Owner 在网页上编辑现有‘main 保护’并跑 `check_settings.py` 比对确认”，并在 `lld-opus.md:205` 补齐全部四处需要清理过渡期文案的文件清单。

4. **[P2] 合并方式规则在文档间自相矛盾：`CONTRIBUTING.md` §3 仍允许 Squash and merge**
   - 位置：`CONTRIBUTING.md:82` vs `CONTRIBUTING.md:115`、`docs/github-native-workflow/spec-opus.md:17,35`、`docs/github-native-workflow/hld-opus.md:46`、`docs/github-native-workflow/lld-opus.md:143,163`、`docs/adr/0025-rulesets-board-and-milestones-opus.md:17`、`docs/00-workflow/collaboration-process-opus.md:143`
   - 问题：规则集第一步通过 `"allowed_merge_methods": ["merge"]` 强制全仓 `main` 只允许 merge commit（`CONTRIBUTING.md:115` 等多处一致写明），但 `CONTRIBUTING.md:82` 仍保留旧规则“只有作者自己的提交、而且琐碎提交较多时，可以用 **Squash and merge**，标题同样带后缀”。规则集生效后 GitHub 会直接禁用 Squash 按钮，导致同文件 §3 与 §5 直接打架。同时 `spec-opus.md:32-38` 的差异表也漏写了“合并方式由单人允许 squash 收紧为规则集统一只允许 merge commit”。
   - 建议：更新 `CONTRIBUTING.md:82` 为统一使用 merge commit（取消单人可用 Squash and merge 的例外），并在 `spec-opus.md` §4 差异表补充这一变更。

5. **[P2] `submit_review.py` 缺少校验 head 变化的 CLI 参数，且降权安装令牌可能影响 App 批准计入必需审阅**
   - 位置：`docs/github-native-workflow/lld-opus.md:110-111,118-119,196-200`、`docs/github-native-workflow/api-opus.md:11`、`docs/github-native-workflow/hld-opus.md:32`、`docs/github-native-workflow/tdd-opus.md:35,80`
   - 问题：
     1. **CLI 契约缺参数**：`lld-opus.md:119` 要求“审阅开始时记下 head，提交前 head 变了就拒绝，要求重审新的 head”（对应 TDD R-7），但 `lld-opus.md:110` 给出的命令行参数只有 `--role`、`--pr`、`--body-file`、`[--comments-file]`、`[--dry-run]`，**没有传入期望 head SHA 的参数**（如 `--head-sha <sha>` / `--commit <sha>`）。脚本若不接收审阅者开始审阅时记下的 SHA，根本无法检测审阅期间是否有新 push。
     2. **安装令牌降权与必需审阅的耦合**：`hld-opus.md:32` 正确指出 GitHub 必需审阅通常要求写权限，因此 App 申请了 `contents: write`。但 `lld-opus.md:118` 与 `api-opus.md:11` 在换安装令牌时将权限裁剪为仅 `{"pull_requests": "write"}`（去掉了 `contents: write`）。GitHub 判定 App 批准是否算“具备写权限”通常看 App 安装权限，但是否受单次安装令牌降权影响**官方文档未明确说明，须在 GitHub 上实测**。如果 E-1 出现 `blocked`，需要排查是“GitHub Ruleset 不认 App 批准”还是“安装令牌裁剪掉 `contents: write` 所致”。
   - 建议：在 `lld-opus.md:110` 补上必填（或显式）参数 `--head-sha <sha>` 以闭环 R-7；在 `lld-opus.md` §9（及 TDD E-1）注明：若裁剪后令牌的批准未被计入，应对比测试携带 `contents: write` 的安装令牌后再判定是否退回第 10 节备选方案。

6. **[P2] 流程文档与看板同步在“何时建/挂里程碑”及边界事件上存在缺口**
   - 位置：`docs/00-workflow/collaboration-process-opus.md:51-55,80`、`docs/github-native-workflow/hld-opus.md:8,20,28`、`docs/github-native-workflow/lld-opus.md:92-99`、`docs/github-native-workflow/tdd-opus.md:54-66`
   - 问题：
     1. **里程碑创建时间不一致**：`hld-opus.md:8,28` 与 `lld-opus.md:96` 约定“Claude 在需求定稿时建里程碑，需求 Issue 挂上里程碑后自动从「需求池」挪到「方案中」”；但 `collaboration-process-opus.md:51-55`（第 3 节需求）完全未提建/挂里程碑，直到第 5 节（`collaboration-process-opus.md:80`）拆派活单时才提挂里程碑。照流程文档执行，需求 Issue 在整个第 4 节方案阶段都会卡在「需求池」不会进「方案中」。
     2. **事件过滤与边界缺失**：
        - `hld-opus.md:20` 规定派活单也会挂里程碑，因此 `board_sync.py` 在 `issues: milestoned` 时必须确认带有 `类型:需求` 标签才移到「方案中」，避免把派活单误移进「方案中」（建议在 TDD §4 补用例）。
        - 派活单关联的 PR 若被**关闭但未合并**（`closed` 且 `merged == false`），表格未写明派活单是否退回「待开发」或保持原列。
   - 建议：在 `collaboration-process-opus.md` 第 3 节“定稿、排优先级 / 领一个需求”明确何时创建并挂载节点里程碑，使之与 HLD/LLD 对齐；在 `lld-opus.md` §4.2 补全 `milestoned` 仅作用于需求 Issue 及未合并关闭 PR 的处理规则。

7. **[P2] `review-gate` 的事件类型、并发乱序风险与备选模式下的自绕过边界未在契约中写明**
   - 位置：`docs/github-native-workflow/lld-opus.md:171-178,206`、`docs/github-native-workflow/tdd-opus.md:82,84`
   - 问题：
     1. GitHub Actions 的 `pull_request` 默认活动类型仅含 `opened`、`synchronize`、`reopened`，**不含 `labeled` / `unlabeled`**。`lld-opus.md:171` 写了“改标签时运行”，需明确包含 `labeled` 和 `unlabeled`（否则误加或移除 `风险:高` 后不会重新校验），`pull_request_review` 需显式指定 `submitted` 和 `dismissed`。
     2. `pull_request` 与 `pull_request_review` 均从 **PR 的 merge commit** 加载 workflow 与脚本。若 E-1 未通过而采用 `lld-opus.md:206` 的备选方案（`required_approving_review_count: 0`，仅靠 `review-gate` 把关），或者在高风险单需双审场景下，一个在 PR 内顺手改动 `.github/workflows/review-gate.yml`、`tools/github/review_gate.py` 或 `.github/review-roles.yml` 的分支在技术上可直接改写 `review-gate` 让其恒返回 0（哪怕零批准）。虽然人工 CR 和原生 1 批准能部分缓解，但契约中应明确记录此信任边界（以及是否配合 `CODEOWNERS`/禁止同仓 PR 自改 gate 或在备选模式下特别强调人工审阅 workflow 变更）。
     3. 同名 check run 在 `pull_request` 和 `pull_request_review` 快速连续触发时，若不设 `concurrency` 队列或错误配置 `cancel-in-progress: true`，可能出现后发先至覆盖最新结论或误取消检查；建议在 LLD §7 写明并发策略并在 E-5 实测。

8. **[P2] AC-6、AC-7 及过渡期结束条件存在遗漏或口径不闭合**
   - 位置：`docs/github-native-workflow/ac-opus.md:12-13,16`、`docs/github-native-workflow/spec-opus.md:42`、`docs/00-workflow/collaboration-process-opus.md:139`、`CONTRIBUTING.md:79`、`docs/adr/0024-role-github-apps-and-native-review-opus.md:29`
   - 问题：
     1. `ac-opus.md:12`（AC-6）描述规则集第一步时漏掉了“只能用 merge commit 合并”，与 `spec-opus.md:17` 和 `tdd-opus.md:81`（E-2）不一致。
     2. `ac-opus.md:13`（AC-7）未兼容 AC-5 失败走 LLD 第 10 节备选方案的情况，且其验证方式（“一张只有作者角色批准的探针 PR 被挡住”）只测了 `review-gate`，没有覆盖 AC-7 自身要求的“新提交后旧批准作废”和“对话要解决”（TDD §6 E-1–E-5 也未覆盖这两项）。
     3. 多处文档（`spec-opus.md:42`、`collaboration-process-opus.md:139`、`CONTRIBUTING.md:79`、`ADR 0024:29`）将过渡期结束条件写成“App 的批准实测能被规则集算进去、规则集第二步生效之前”。如果探针实测结果是“算不进去”而走 LLD 第 10 节备选方案（`required_approving_review_count` 保持 0、仅启用 `review-gate`），上述前半句永远不会满足，易造成“过渡期是否结束”的歧义。
   - 建议：补齐 AC-6 的 merge commit 验收项；让 AC-7 写明兼容备选方案并在 TDD §6 补测旧批准作废与未解决对话拦截；将过渡期结束条件统一表述为“规则集第二步（或按 LLD 第 10 节启用的备选方案）生效之前”。

9. **[P3] `check_settings.py` 比对规则集时漏列 `source_type` 等 GitHub API 响应字段**
   - 位置：`docs/github-native-workflow/lld-opus.md:186`
   - 问题：GitHub REST API `GET /repos/{owner}/{repo}/rulesets/{id}` 的响应除 `id`、`source`、`node_id`、`created_at`、`updated_at`、`_links`、`current_user_can_bypass` 外，还会返回顶层字段 `source_type`（值为 `"Repository"`），且 `pull_request.parameters` 中可能包含 GitHub 平台自动补全的默认可选字段（如 Copilot code review 相关布尔项）。`lld-opus.md:186` 漏掉了 `source_type`，按此实现首跑必报误差异。
   - 建议：在 `lld-opus.md:186` 补上 `source_type`，并建议在设置单里针对实际 `GET /rulesets/{id}` 返回值核对是否还有新增默认字段。

10. **[P3] `spec-opus.md` §6 对规则集接口的描述与 `api-opus.md` 矛盾，且漏提 GraphQL**
    - 位置：`docs/github-native-workflow/spec-opus.md:46` vs `docs/github-native-workflow/api-opus.md:18,21-28`
    - 问题：`spec-opus.md:46` 写“会用到 GitHub 的 REST 接口：App 换令牌、提交 Review、**读写规则集**”，但 `api-opus.md:18` 明确写“规则集**只读不写**”，且看板同步用到的是 **GraphQL** 接口而非 REST。
    - 建议：改为“会用到 GitHub 的 REST 和 GraphQL 接口：App 换令牌、提交 Review、只读比对规则集和仓库设置、同步个人看板，见 API 说明”。

11. **[P3] 角色 App 权限中的 `issues: write` 在本节点未使用；建 App 预填链接与探针规则集 ref 格式建议补提示**
    - 位置：`docs/github-native-workflow/lld-opus.md:21-25,196-199`、`docs/github-native-workflow/hld-opus.md:32`、`docs/adr/0024-role-github-apps-and-native-review-opus.md:15`
    - 问题：
      1. 三个 App 都申请了 `issues: write`，但 `api-opus.md` 中 App 实际不调任何 Issues 写接口（仅调 `GET /app`、安装接口、`GET /pulls/{n}`、`POST /pulls/{n}/reviews`）。建议遵循最小权限去掉 `issues: write`，或写明保留原因（如未来在 Issue 上用 App 身份评论）。
      2. `lld-opus.md:196` 探针临时规则集的分支目标需写完整引用 `refs/heads/probe/approval-base-opus`（Rulesets `ref_name.include` 要求带 `refs/heads/` 前缀）；且 `mergeable_state` 是异步计算的，开 PR 或提交 Review 后可能短暂返回 `unknown`，建议注明需重试轮询或配合网页合并按钮 / GraphQL `mergeStateStatus` 确认。
      3. `lld-opus.md:21-25` 预填链接虽符合 GitHub `/settings/apps/new` 文档参数，但建议提醒 Owner 点击 Create 前人工核对表单勾选状态（尤其是 Webhook Active 未勾选、仅本账号可安装）。

12. **[P3] `tools/docs/check_workflow_docs.py` 的旧说法检查未覆盖 PR 模板**
    - 位置：`tools/docs/check_workflow_docs.py:33-39,143-146`、`docs/github-native-workflow/ac-opus.md:16`
    - 问题：`ac-opus.md:16` 将 `.github/pull_request_template.md` 列入禁止再出现旧说法的文件之一，但 `check_workflow_docs.py` 的 `RULE_FILES` 只检查了 5 个规则/流程 Markdown 文件，未包含 `PR_TEMPLATE`。
    - 建议：在 `check_retired()` 中一并检查 `PR_TEMPLATE`，使 AC-10 的自动检查完整覆盖。

---

## GitHub 平台可行性与实测清单

下表汇总对本 PR 涉及的 GitHub 平台能力的逐项核对结果（依据 GitHub 官方文档 `docs.github.com` 及已知平台行为；拿不准的项均明确标出须在 GitHub 上实测）：

| 项目 | 可行性判断 | 依据 | 是否需 GitHub 实测 |
| --- | --- | --- | --- |
| **App 的 Approve 计入 Rulesets 必需审阅** | **有条件可行，存在关键变量** | GitHub 官方文档：必需审阅仅计入对仓库有写权限的身份；GitHub App 仅 `pull_requests: write` + `contents: read` 会被标为 read-only approval 不计入，通常需要 `contents: write`。但本方案换取安装令牌时又裁剪掉了 `contents: write`（见意见 5）。 | **必须实测（E-1）**：同时验证安装带 `contents: write` 但 token 仅带 `pull_requests: write` 时 `mergeable_state` 是否变 `clean`。 |
| **规则集 JSON 导入（含 `allowed_merge_methods`）** | **可行** | GitHub REST API 与 Rulesets 导入/导出文档确认：`pull_request` 规则支持 `allowed_merge_methods: ["merge"]`、`required_approving_review_count` 等参数；`required_status_checks` 支持 `do_not_enforce_on_create: false` 及 `integration_id: 15368`（GitHub Actions 官方 App ID）。 | **建议实测（E-2）**：确认网页 `Import a ruleset` 对不含 `source_type` 的极简 JSON 直接导入无报错，并核对 `GET /rulesets/{id}` 实际返回的默认字段（见意见 9）。 |
| **第二步“在网页上编辑现有规则集”** | **可行且优于重导** | GitHub Rulesets UI 的 `Import a ruleset` 是新建规则集、不支持原地覆盖同名规则集；直接编辑现有“main 保护”可避免保护空窗期（但 LLD §1/§10 需改与此一致，见意见 3）。 | 否（标准 UI 能力）。 |
| **Projects v2 内置工作流** | **部分需调整** | 官方文档确认：GitHub Free 每个看板最多 1 条 `Auto-add to project`；内置工作流确有 `Auto-add`、`Item added to project`、`Item closed`、`Item reopened`、`Pull request merged`。**但 `Auto-add` 不支持 `author:` 过滤**，公开仓库会拉入陌生人 Issue（见意见 2）。 | 否（文档明确）。 |
| **`board-sync` 用 classic PAT `project` scope 操作个人看板** | **方向正确，但有权限边界需测** | 官方文档确认：`GITHUB_TOKEN` 和 GitHub App 无法操作个人账号下的 Projects v2，Fine-grained PAT 对个人 Projects v2 存在限制，须使用带 `project` scope 的 classic PAT。**但** `api-opus.md:26` 用同一 PAT 调 GraphQL 查 `repository.pullRequest.closingIssuesReferences` 是否在公开仓库下完全不需要 `public_repo`，文档存在口径差异。 | **必须实测（E-4）**：验证仅勾 `project` 的 classic PAT 能否完成全部 GraphQL 读写；更稳妥的做法是用只读 `GITHUB_TOKEN` 查仓库 PR/Reviews、仅用 `PROJECT_TOKEN` 写看板。 |
| **`review-gate` 用 `pull_request` + `pull_request_review` 双事件触发，规则集按最新结果判断** | **可行，但有触发类型与并发注意事项** | 官方文档确认：`pull_request` 与 `pull_request_review` 均属 required status checks 支持的触发事件，均关联 PR merge/head 上下文；同名 check run 多次运行时规则集以**最新一次**结论为准；GitHub App 安装令牌提交的 Review 会触发 workflow（不同于 `GITHUB_TOKEN`）。须注意显式配置 `labeled`/`unlabeled` 活动类型与并发顺序（见意见 7）。 | **必须实测（E-5）**：验证 App 依次提交 `REQUEST_CHANGES` 与 `APPROVE` 时每次均触发 `review-gate` 且规则集按最新成功结果放行。 |
| **`PROJECT_TOKEN` 放专用 Environment（限制 `main` 分支）配合 `pull_request_target` / `workflow_run`** | **可行（公开仓 Free 支持）** | 官方文档确认：GitHub Free 的**公开仓库**支持 Environments 与 Deployment branch policies；`issues`/`pull_request_target`/`workflow_run` 运行在默认分支 `main`，可与同仓 PR 的 `pull_request`/`pull_request_review` 实现密钥隔离（见意见 1）。 | **必须实测**：验证公开仓库下 `pull_request_target` 与 `workflow_run` 访问仅限 `main` 的 Environment secret 正常，且同仓 PR 的 `pull_request` 无法访问。 |

---

## 其他核对通过项

- **流程 v2 一致性**：`check_workflow_docs.py` 验证泳道图 132 处正文与 54 处图表文字全部保留，6 个阶段与合并闭环步骤未改动，仅将承载方式迁移至 GitHub 原生功能；第 11 节新增第 11 条并标注待 Owner 验收确认。
- **App 私钥与令牌安全**：私钥仅放本机 `~/.config/large-lunch-model/github-apps/<后缀>.pem`（目录 700、文件 600，权限过宽拒绝运行）、不入仓不入聊不落云端；JWT 采用 RS256、`iss` 用 Client ID（符合 GitHub 官方最新推荐）、`iat` 回拨 60 秒、`exp` ≤ 10 分钟；安装令牌 1 小时内存态不落盘、不打印令牌和 JWT；且现有 `.github/workflows/ci.yml` 的 `repo-hygiene` 已拦截误追踪 `*.pem`/`*.key`。这部分设计合理且完备。
- **九项节点文档完整性**：Spec、AC、TDD、HLD、LLD、ADR（0024、0025）、API、`CHANGELOG.md`、`README.md` 九项齐全，且 `docs/README.md`、ADR 0021/0023 修订记录同步到位。

— Gemini（-neon），审阅方一
