审阅结论：需修改（CR）
审阅的提交：9c09f73aa716586d1ed008047085986e5db045e0

## 一、复查概述

- **复查对象**：`kurin0u0/Large-Lunch-Model` PR #13（分支 `docs/github-native-workflow-opus`，风险等级：高风险（权限 / 密钥），契约单）。本轮审阅提交 `9c09f73aa716586d1ed008047085986e5db045e0`，上一轮（第三轮）审阅提交 `33c774c5c6f071e81e485834bf38399a73356540`，基线 `origin/main` `c72450be0b9b67fbfc0ef5c8c81395285f41df61`。
- **变更规模**：本轮增量 `33c774c..9c09f73` 包含 2 个提交：`db44880` 存档第三轮两份复查原文并在 `docs/README.md` 加链接（3 个文件，+699/−1）；`9c09f73` 按复查意见修改（16 个文件，+432/−159）。全量相对基线 27 个文件，+3453/−36，共 6 个提交。
- **总体评价**：这一轮修改非常彻底且自洽。第三轮提出的全部 6 条意见（`R3-1` 到 `R3-6`）均**已解决**；LLD 第 7 节（7.1–7.7）的判定输入表、写前全量复核、关闭/fork PR 旧结果作废、REST/GraphQL/gate App 三份额度分批、机器保证与不保证的边界划分、合并前核对清单（7.7），以及第 3 节按账号类型与编号认身份、第 7.4 节登记 blob SHA 的契约单原稿例外、第 9 节四次独立探针和 `tools/docs/check_workflow_docs.py` 的链接与越界校验整体都已收紧闭合。
- **本轮结论**：在核对本轮新增接口与设置比对规则时，发现了 **2 处 P2 级契约问题**（`R4-1`：`check_settings.py` 对四个私有 GitHub App 调用 `GET /apps/{slug}` 并写作“公开信息”，按 GitHub 官方文档私有 App 无权/未授权访问会返回 404/403，且缺少 `无法验证` 兜底及 `review_gate.py` 启动时的 `GET /app` 核对；`R4-2`：`api-opus.md` 第 3 节新加的看板同步第二个 GraphQL 翻页查询漏选 `reviews`，导致超过 20 个关联 PR 时的第 21+ 个 PR 丢失“要求修改”判断，直接破坏 TDD B-30），另有 **3 条 P3 级改进建议**（`R4-3` 到 `R4-5`）。按结论规则，存在未闭环的 P2 问题，本轮结论为**需修改（CR）**。

---

## 二、上一轮意见的逐条核对表

以下均直接对照 `9c09f73` 上的实际文件内容核实（不以处理记录的说法为准），编号沿用第三轮复查报告：

| 编号 | 原级别 | 上一轮问题摘要 | 复查状态 | 依据（`9c09f73` 文件:行号） |
| --- | --- | --- | --- | --- |
| R3-1 | P2 | LLD 第 9 节 9.2 复用 9.1 从旧 `main` 切出的 `probe/approval-base-opus` 且缺占位提交，导致 P2 混入审阅位检查单的 `-neon` 提交和 `high_risk_paths`；9.2 未剥离 9.1 的原生批准数；9.3 中 E-9 改 `review_gate.py` 后未还原即测 E-11 | **已解决** | 9.2 改为从已带审阅位检查的当前 `main` 重新推出 `probe/gate-base-opus`（在 base 上加 `.github/workflows/probe-same-name-opus.yml`，不在 PR 改动内），再切 `probe/gate-head-opus` 加仅新增 `docs/probe/` 文件的 `-opus` 占位提交；T 改指 `refs/heads/probe/gate-base-opus` 且只留走 PR、批准数为 `0`、不要求对话解决，再单独绑定 `review-gate` 来源做三组对照（`docs/github-native-workflow/lld-opus.md:379,398-410`）。9.3 用新的 P3 测 E-5、E-6、E-7、E-11，E-9 与 E-14 拆到独立探针 PR P4、P5（`docs/github-native-workflow/lld-opus.md:415-416`、`docs/github-native-workflow/tdd-opus.md:196,200,203,205`）。 |
| R3-2 | P2 | 方案原稿例外的单提交截断条件写“超过 3,000 个”，但 `GET /repos/{repo}/commits/{sha}` 无总文件数字段且最多返回 3,000 项，真实 API 上永假 | **已解决** | 统一改为“最多 3,000 个，回应里没有文件总数，读到 3,000 个就算读不全（哪怕没有下一页），按写过代码处理”（`docs/github-native-workflow/lld-opus.md:306`、`docs/github-native-workflow/api-opus.md:34`、`docs/github-native-workflow/tdd-opus.md:28` G-18），并与 `pulls/{n}` 的 `changed_files` 超过 3,000（`docs/github-native-workflow/lld-opus.md:311`、`docs/github-native-workflow/tdd-opus.md:47` G-37）清晰区分。 |
| R3-3 | P3 | `high_risk_paths` 核对未显式提及重命名文件的 `previous_filename` | **已解决** | 明确同时检查重命名文件的新旧路径 `filename` 与 `previous_filename`，读到的文件少于 `changed_files` 也按改到高风险路径算（`docs/github-native-workflow/lld-opus.md:311`、`docs/github-native-workflow/api-opus.md:32`、`docs/github-native-workflow/tdd-opus.md:49-50` G-51/G-52）。 |
| R3-4 | P3 | `review_gate.py` 启动核对漏检 gate App 安装权限（与 AC-4 不齐），且额度预检未涵盖 GraphQL 配额 | **已解决** | 启动核对补上 `permissions` 正好为 `checks: write`、`statuses: write`、`metadata: read`（`docs/github-native-workflow/lld-opus.md:276`、`docs/github-native-workflow/api-opus.md:37`、`docs/github-native-workflow/tdd-opus.md:72` G-45、`docs/github-native-workflow/ac-opus.md:10` AC-4）；额度预检同时检查 `resources.core` 与 `resources.graphql`，低于 200 次 / 20 点分别停算下一个 PR（`docs/github-native-workflow/lld-opus.md:289`、`docs/github-native-workflow/api-opus.md:28`、`docs/github-native-workflow/tdd-opus.md:87` G-72）。 |
| R3-5 | P3 | `tools/docs/check_workflow_docs.py` 放宽 `docs/04-reviews/` 链接检查边界可再收紧、缺少网页端 404 提示，且未拦路径逃出仓库 | **已解决** | `resolve_link()` 按 GitHub 规则从仓根解析以 `/` 开头的链接，将审阅目录兜底收窄为不以 `./`、`../`、`/` 开头且首段属于仓库顶层目录，命中时输出非致命 `warning` 提示 GitHub 网页端打不开；`check_links()` 对所有链接统一检查 `dest.is_relative_to(ROOT)`，越界报 `outside repository`（`tools/docs/check_workflow_docs.py:259-276,307-316`、`docs/github-native-workflow/tdd-opus.md:179-184` D-5 到 D-10）。 |
| R3-6 | P3 | 合并前自查的改动列举漏了侧栏关联派活单 / 派活单改标签 | **已解决** | 新增 LLD 7.7 明确读取开始时间须晚于 PR 和每张关联派活单最后一次会影响判定的改动（含侧栏关联/解除关联，并由 TDD E-18 实测时间线可见性），流程 6.3 第 9 步、`CONTRIBUTING.md`、PR 模板与 Agent 规则统一改为引用 LLD 7.7（`docs/github-native-workflow/lld-opus.md:351-361`、`docs/00-workflow/collaboration-process-opus.md:143`、`CONTRIBUTING.md:83`、`.github/pull_request_template.md:58`、`docs/00-workflow/agent-workflow.md:65`、`docs/github-native-workflow/tdd-opus.md:209` E-18）。 |

---

## 三、本轮新发现的问题

### R4-1 [P2] `check_settings.py` 对四个私有 GitHub App 调用 `GET /apps/{slug}` 并写作“公开信息”，与 GitHub 文档对私有 App 的可见性约束冲突

- **位置**：`docs/github-native-workflow/api-opus.md:176`、`docs/github-native-workflow/lld-opus.md:20-26,58-65,276,369,373`、`docs/github-native-workflow/tdd-opus.md:72,129`（G-45、S-12）、`docs/github-native-workflow/ac-opus.md:10,12`（AC-4、AC-6）
- **问题**：
  1. 按 `docs/github-native-workflow/lld-opus.md:20-26,58-65`，三个角色 App 和 `large-lunch-gate` 全部为**私有 App**（`public=false`，**Only on this account**）。
  2. 但 `docs/github-native-workflow/api-opus.md:176` 将 `GET /apps/{slug}` 与 `GET /users/{slug}[bot]`、`GET /users/kurin0u0` 一并标注为**“这几个都是公开信息”**，而 `docs/github-native-workflow/lld-opus.md:369` 与 `docs/github-native-workflow/tdd-opus.md:129`（S-12）要求 `check_settings.py` 无条件通过 `GET /apps/{slug}` 核对四个私有 App 的 `app_id` 和 `gate_app.app_id`。
  3. 核对 GitHub REST API 官方文档（*Get an app*，`GET /apps/{app_slug}`）：该接口仅在目标 App 为 **public** 时属于公开信息、支持未认证读取；当目标 App 为 **private** 时，未授权或无对应归属可见性的令牌调用会返回 **`404 Resource not found` 或 `403 Forbidden`**（文档中跨 App 可见性例外也只涵盖同组织或同企业，不含个人账号）。使用“能读仓库的令牌”（例如仓库只读 fine-grained PAT 或云端会话代理令牌）能否读到个人账号下的私有 App，文档并未承诺，需实测。
  4. 一旦 `app_id` 和 `gate_app.app_id` 填进 `.github/review-roles.yml`，若 `GET /apps/{slug}` 对私有 App 返回 404/403，当前契约既未像 `bypass_actors`（S-9）那样把它归为“无法验证（退出码 2）”，也未在 `review_gate.py` 运行开头通过 JWT 调 `GET /app` 核对 `gate_app.app_id`（对比 `submit_review.py --check` 已在 `lld-opus.md:50,190` 和 `tdd-opus.md:112` R-15 用 JWT 调 `GET /app` 核对角色 App 的 `app_id`），会导致 `check_settings.py` 报错失败或 `gate_app.app_id` 缺乏可靠校验路径。
- **建议**：
  1. 修正 `docs/github-native-workflow/api-opus.md:176`：去掉对 `GET /apps/{slug}` 的“公开信息”表述，注明四个 App 均为私有，能否由当前令牌通过 `GET /apps/{slug}` 读到需在设置单 / E-2 实测。
  2. 在 `docs/github-native-workflow/lld-opus.md:369,373` 和 `docs/github-native-workflow/tdd-opus.md:129`（S-12）补充：`GET /apps/{slug}` 返回 403/404 时按“无法验证 `app_id`”处理、以退出码 `2` 退出（与 S-9 保持一致，不把无权读取私有 App 误判为编号不一致或直接崩溃）。
  3. 在 `docs/github-native-workflow/lld-opus.md:276`、`docs/github-native-workflow/api-opus.md:37` 和 `docs/github-native-workflow/tdd-opus.md:72`（G-45）补上 `review_gate.py` 开头用 JWT 读 `GET /app`，核对 `id` 等于角色表的 `gate_app.app_id`（并与环境变量 `GATE_APP_ID` 一致），与 `submit_review.py --check`（R-15）对称，确保四个私有 App 的 `app_id` 均有不依赖 `GET /apps/{slug}` 的 JWT 核对闭环。

### R4-2 [P2] 看板同步第二个 GraphQL 翻页查询漏选 `reviews`，导致超过 20 个关联 PR 时丢失第 21+ 个 PR 的“要求修改”状态

- **位置**：`docs/github-native-workflow/api-opus.md:108-121,162`、`docs/github-native-workflow/lld-opus.md:170`、`docs/github-native-workflow/tdd-opus.md:164`（B-30）
- **问题**：
  - 本轮为修复单张 Issue 关联 PR 超过 20 个时截断的问题，在 `docs/github-native-workflow/api-opus.md:108-121` 新增了第二个 GraphQL 查询（“接着读一张单关联的 PR”）：
    ```graphql
    closedByPullRequestsReferences(first: 20, after: $cursor, includeClosedPrs: false) {
      pageInfo { hasNextPage endCursor }
      nodes { number isDraft headRefOid headRepository { nameWithOwner } }
    }
    ```
  - 对比第一个查询（`docs/github-native-workflow/api-opus.md:91-99`），第二个查询的 `nodes` **缺少 `reviews(last: 100, states: [APPROVED, CHANGES_REQUESTED, DISMISSED]) { pageInfo { hasPreviousPage startCursor } nodes { author { ... } state commit { oid } submittedAt } }` 字段**。
  - 同时 `docs/github-native-workflow/api-opus.md:162` 仅写明“某张单关联的 PR、某个 PR 的 Review 还有下一页（`hasNextPage`、`hasPreviousPage`），用第二、三个查询接着读完”，并未要求对第二个查询返回的每个 PR 再以 `$cursor: null` 额外调用第三个查询。
  - 若实现单照 `api-opus.md` 编写，第 21 个及之后的关联 PR 将完全拿不到 Review 数据，其上受信任审阅者提交的 `CHANGES_REQUESTED` 会被静默漏判，使看板错误落入“审阅中”而非“开发中”，直接破坏本轮新增的翻页闭环（TDD B-30）。
- **建议**：在 `docs/github-native-workflow/api-opus.md:116` 的第二个查询 `nodes` 中补齐与第一个查询一致的 `reviews(last: 100, states: [APPROVED, CHANGES_REQUESTED, DISMISSED])` 子字段（仅针对单张 Issue 翻页，单次成本约 1 点 GraphQL 额度）；若有意拆开查询，则必须在 `api-opus.md:162` 明确写清对第二个查询返回的每个本仓 PR 须以 `$cursor: null` 调用第三个查询补读 Review。

### R4-3 [P3] 方案原稿例外解析的两处实现边界可再写明（空行与空提交）

- **位置**：`docs/github-native-workflow/lld-opus.md:304-305`、`docs/github-native-workflow/tdd-opus.md:55`（G-57）
- **问题**：
  1. `docs/github-native-workflow/lld-opus.md:304` 写“这一节里有一行格式不对，整张单的例外都不适用”。GitHub Issue Form 生成正文时，在 `### 已拍板的原稿` 之后与下一个 `###` 标题之前必然插入空行；未写明“忽略空行、逐条检查非空行”，容易被实现成把空行当格式错误，或对未填写时 GitHub 自动填入的 `_No response_` 处理口径不统一。
  2. `docs/github-native-workflow/lld-opus.md:305` 写“每个文件都是新增的（`status` 是 `added`）……”。若某条非作者提交是空提交（`git commit --allow-empty`，改动文件数为 0），实现时若直接写 `all(...)` 会出现空列表空真（vacuous truth）而误按原稿例外放行。
- **建议**：在 `docs/github-native-workflow/lld-opus.md:304-305` 顺手补两处精确限定：（1）忽略空行，非空行须至少一条且全部符合 `- <后缀> <文件路径> <blob SHA>`（否则该节视为未有效登记）；（2）候选原稿提交须“至少改动 1 个文件”。

### R4-4 [P3] 同 PR 修改目标分支时的排序优先级与共享 SHA 时的 `external_id` 约定可补全

- **位置**：`docs/github-native-workflow/lld-opus.md:282,326`、`docs/github-native-workflow/tdd-opus.md:80`（G-65）
- **问题**：
  1. `docs/github-native-workflow/lld-opus.md:282`（7.3 第 4 步）将“没有结果的、结果属于别的 PR 的（`external_id` 里的编号不是这个 PR）”排在队列最前；而 `external_id` 同时记录了 `base=<目标分支>`（`lld-opus.md:326`）。当同一个 PR 在不推新提交的情况下修改目标分支（例如从探针分支改到 `main`，从而首次触发关联派活单的风险检查）时，若队列优先级只比对 `pr=` 而未同时比对 `base=`，在额度紧张时它不会像跨 PR 复用 SHA 一样优先重算（尽管第 7 步仍会作废旧的通过结果，不会放行错误通过）。
  2. `docs/github-native-workflow/lld-opus.md:326`（7.5）列出了正常、`;state=pending`、`;state=void` 的 `external_id` 格式，未顺手说明两个以上打开着的 PR 共享同一 head SHA（7.3 第 3 步）时 `external_id` 怎么填（例如无单一 PR 号时写 `;state=conflict`）。
- **建议**：在 `docs/github-native-workflow/lld-opus.md:282` 将优先重算条件扩为“`external_id` 里的 `pr` 或 `base` 与当前 PR 不一致”；在 `lld-opus.md:326` 顺手注明共享 head SHA 判不过时的 `external_id` 写法。

### R4-5 [P3] LLD 9.4 第 4 步（E-17）沿用 P8 时建议显式区分两个探针工作流的触发事件

- **位置**：`docs/github-native-workflow/lld-opus.md:425-426`、`docs/github-native-workflow/tdd-opus.md:208`（E-17）
- **问题**：9.4 第 3 步结尾将 P8 的占组探针工作流改成了 `cancel-in-progress: true`，紧接着第 4 步要求在 P8 里再加一个与 relay 同名、路径不同的工作流，并在“探针工作流占着组、`review-gate` 有一次在排队”的状态下让该同名工作流跑完。若两个探针工作流共用同一触发事件（如 `pull_request` 的 `synchronize`），推新提交会同时拉起两者（同名工作流在手动排队之前就跑完，或带 `cancel-in-progress: true` 的占组工作流把自身和排队任务一起取消），实测时需要临时调整触发方式。
- **建议**：在 `docs/github-native-workflow/lld-opus.md:426` 补一句操作提示：第 4 步开始前把占组探针工作流改回 `cancel-in-progress: false`，并让占组工作流与同名工作流使用不同触发事件（例如占组工作流只接 `synchronize`，同名工作流只接 `labeled`），便于在占组且 `review-gate` 排队后单独触发同名工作流。

---

## 四、实际执行的检查

以下均在只读的 `<review-root>` 目录中执行，未改动、创建或删除仓库内任何文件：

1. **文档检查脚本**：
   - 命令：`cd <review-root> && python3 -B tools/docs/check_workflow_docs.py`
   - 退出码：`0`
   - 完整输出：
     ```text
     links: ok
       warning: found only from the repository root, broken on GitHub: docs/04-reviews/github-native-workflow-rereview-neon.md -> docs/adr/0026-credentials-only-in-reviewed-main-opus.md
     flow chart in prose: ok
     flow chart in diagrams: ok
     retired rules: ok
     templates: ok
     chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 121
     ```
2. **脚本语法检查**：
   - 命令：`cd <review-root> && PYTHONPYCACHEPREFIX=<pycache-dir> python3 -B -m py_compile tools/docs/check_workflow_docs.py`
   - 退出码：`0`，无报错。
3. **链接解析边界只读核验（D-5 到 D-9）**：
   - 在 `<review-root>` 下通过 `python3 -B -c` 导入 `tools/docs/check_workflow_docs.py` 的 `resolve_link()`，针对审阅目录仓根链接、`./`、`../`、非顶层目录名、以 `/` 开头的仓根链接、`/...` 与 `../../../../etc/hosts` 越界路径、非审阅目录仓根链接共 9 组用例验证，结果均与 TDD D-5 到 D-9 一致。
4. **TDD 用例编号唯一性与仓库状态核对**：
   - 通过 `python3 -B -c` 检查 `docs/github-native-workflow/tdd-opus.md` 全部 167 条用例编号，无重复。
   - `git rev-parse HEAD` 为 `9c09f73aa716586d1ed008047085986e5db045e0`；`git status --short --ignored` 无输出，工作区干净。

---

## 五、GitHub 平台可行性核对

本轮增量涉及的新平台假设对照 GitHub 官方公开文档（`docs.github.com`）核对如下：

| 项目 | 核对结果 | 依据 | 是否需 GitHub 实测 |
| --- | --- | --- | --- |
| **`GET /apps/{app_slug}` 对私有 App 的可见性** | **非公开信息，无权访问会 404/403（见 `R4-1`）** | `docs.github.com`（*Get an app*）说明该接口仅对 public App 支持未认证公开读取；私有 App 受归属与令牌权限限制，无可见性时返回 `404`/`403`。 | **需实测（设置单 / E-2）**，验证 Owner 令牌能否读到个人账号下的私有 App，并同步补 JWT `GET /app` 兜底 |
| **`GET /repos/{owner}/{repo}/commits/{ref}` 的 `files[].sha` 为 blob SHA** | **成立** | `docs.github.com`（*Get a commit*）确认 `files[].sha` 为该提交中对应文件版本的 Git blob SHA-1（与 `git rev-parse <commit>:<path>` 一致，rebase 不变）。 | 否 |
| **GraphQL `Bot.databaseId` 与 REST `GET /users/{slug}[bot]` 的 `id` 对应关系** | **成立（`login` 是否带 `[bot]` 需实测确认）** | `docs.github.com`（*GraphQL Objects: Bot*）确认 `Bot.databaseId` 与 REST 用户整型 `id` 一一对应；`Bot.login` 在 GraphQL 中的实际格式由 LLD 9.1 / E-1 录真实响应确认。 | **必须实测（E-1，LLD 9.1）** |
| **`PATCH /repos/{repo}/check-runs/{id}` 支持更新 `external_id` 且上限 255 字符** | **成立** | `docs.github.com`（*Update a check run*）确认 `PATCH` 支持更新 `external_id`、`status`、`conclusion`、`output`；本设计 `external_id` 常见长度约 100–120 字符，在 255 字符上限内。 | 随 E-15 验证即可 |
| **GraphQL `x-ratelimit-remaining` 响应头** | **成立** | `docs.github.com`（*Rate limits and query limits for the GraphQL API*）确认响应头返回剩余点数；主限流超限时 HTTP 仍可能返回 `200 OK` 并在 body 中带 `errors`（已被 `api-opus.md:5`“有 `errors` 算读失败”覆盖）。 | 否 |
| **PR 分支上与 relay 同名、不同路径的工作流触发 `main` 的 `workflow_run`** | **成立** | `docs.github.com`（*Events that trigger workflows — `workflow_run`*）确认 `workflows` 按工作流 `name:` 匹配而非文件路径，且默认分支上的下游工作流会在上游工作流完成后触发；被 `if` 跳过时是否顶掉排队运行仍无文档承诺。 | **必须实测（E-17，LLD 9.4）** |

— Gemini（-neon），审阅方一
