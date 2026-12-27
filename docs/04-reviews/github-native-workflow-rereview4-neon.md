审阅结论：批准
审阅的提交：325db4eff06d5e56506289d3f61aaab1c5a3f1ea

## 一、复查概述

- **复查对象**：`kurin0u0/Large-Lunch-Model` PR #13（分支 `docs/github-native-workflow-opus`，风险等级：高风险（权限 / 密钥），契约单）。本轮审阅提交 `325db4eff06d5e56506289d3f61aaab1c5a3f1ea`，上一轮（第四轮）审阅提交 `9c09f73aa716586d1ed008047085986e5db045e0`，基线 `origin/main` `c72450be0b9b67fbfc0ef5c8c81395285f41df61`。
- **变更规模**：本轮增量 `9c09f73..325db4e` 包含 2 个提交：`aafef63` 存档第四轮两份复查原文并在 `docs/README.md` 加链接（3 个文件，+835/−1）；`325db4e` 按复查意见修改（15 个文件，+304/−111）。全量相对基线 29 个文件，+4481/−37，共 8 个提交。
- **总体评价**：上一轮（第四轮）提出的全部 5 条意见（`R4-1` 到 `R4-5`）均**已解决**。本轮新增的合并前每次重算与只读核对脚本 `tools/github/merge_check.py`（LLD 7.7、API 第 5 节、TDD 1.3）、`external_id` 携带 `main` 与 `run` 及取 GitHub `Date` 头、旧版 `main` 运行不写结果、GitHub 平台上限与意外读不全的明确区分、三份额度停止线与看板预留 200 点 GraphQL、禁止提交信息写入关闭关键字、原稿登记上限与审阅结论逐条核对、探针同提交前提确认及 9.5 固定收尾顺序，整体设计严谨且跨文档高度一致（199 条 TDD 用例无重号、无断链，规则文档与 PR 模板的旧说法检查也已同步更新）。
- **本轮结论**：全量与增量复查中**未发现新的 P0、P1 或 P2 问题**，仅整理了 **3 条不阻塞批准的 P3 级实现细节建议**（`R5-1` 到 `R5-3`），可在后续审阅位检查实现单中顺手落实。按结论规则，本轮结论为**批准**。

---

## 二、上一轮意见的逐条核对表

以下均直接对照 `325db4e` 上的实际文件内容核实（不以处理记录的说法为准），编号沿用第四轮复查报告：

| 编号 | 原级别 | 上一轮问题摘要 | 复查状态 | 依据（`325db4e` 文件:行号） |
| --- | --- | --- | --- | --- |
| R4-1 | P2 | `check_settings.py` 对四个私有 App 调用 `GET /apps/{slug}` 误写作“公开信息”，读不到时缺“无法验证（退出码 2）”兜底；`review_gate.py` 开头未用 JWT 调 `GET /app` 核对 `gate_app.app_id` | **已解决** | `docs/github-native-workflow/api-opus.md:204` 已去掉对 `GET /apps/{slug}` 的“公开信息”表述，注明四个 App 都不公开、需在设置单实测（E-2）且 `403`/`404` 报“无法验证”；`docs/github-native-workflow/lld-opus.md:407,411` 与 `docs/github-native-workflow/tdd-opus.md:164-165,230`（S-12、S-13、E-2）明确 `403`/`404` 报“无法验证”并以退出码 `2` 退出，并注明不靠该接口的 JWT 核对路径；`docs/github-native-workflow/lld-opus.md:278`、`docs/github-native-workflow/api-opus.md:38`、`docs/github-native-workflow/tdd-opus.md:77`（G-45）与 `docs/github-native-workflow/ac-opus.md:10`（AC-4）已补上 `review_gate.py` 开头用 JWT 读 `GET /app` 核对 `gate_app.app_id` 和 `GATE_APP_ID`。 |
| R4-2 | P2 | 看板同步第二个 GraphQL 翻页查询漏选 `reviews`，导致超过 20 个关联 PR 时丢失第 21+ 个 PR 的“要求修改”状态 | **已解决** | `docs/github-native-workflow/api-opus.md:115-136,190` 第二个查询的 `nodes` 已补齐 `reviews(last: 100, states: [APPROVED, CHANGES_REQUESTED, DISMISSED])`（含 `pageInfo { hasPreviousPage startCursor }` 与 `author { __typename login ... on Bot { databaseId } ... on User { databaseId } }`），并明确对任意查询返回的 PR 若有更早 Review 均用第三个查询往前读完；`docs/github-native-workflow/lld-opus.md:170` 与 `docs/github-native-workflow/tdd-opus.md:200`（B-30）同步补上“第 21 个 PR 有有效要求修改”的用例。 |
| R4-3 | P3 | 方案原稿例外解析未写明空行与 `_No response_` 处理，也未排除 `--allow-empty` 空提交导致的空真问题 | **已解决** | `docs/github-native-workflow/lld-opus.md:318-319` 明确跳过空行和 `_No response_`，其余行须合格式、至少 1 行最多 3 行、同一路径不重复，且候选原稿提交须“至少改了一个文件”；`docs/github-native-workflow/tdd-opus.md:55,65`（G-57、G-79）覆盖这两类边界。 |
| R4-4 | P3 | 同 PR 修改目标分支未纳入第 2 档优先重算；多 PR 共享同一 head SHA 时未约定 `external_id` 格式 | **已解决** | `docs/github-native-workflow/lld-opus.md:288` 第 4 步第 2 档已改为 `external_id` 里的 `pr` 或 `base` 对不上（`docs/github-native-workflow/tdd-opus.md:85` G-65）；`docs/github-native-workflow/lld-opus.md:282,344` 与 `docs/github-native-workflow/tdd-opus.md:71,81`（G-39、G-49）明确共享 SHA 写 `state=shared` 且 `pr` 和 `base` 写 `-`。 |
| R4-5 | P3 | LLD 9.4 第 4 步（E-17）两个探针工作流共用 PR 事件易互相干扰，且第 3 步改成的 `cancel-in-progress: true` 未在第 4 步前恢复 | **已解决** | `docs/github-native-workflow/lld-opus.md:465-469` 与 `docs/github-native-workflow/tdd-opus.md:244-245`（E-16、E-17）改为第 3、4 步不开 PR，占组探针放 `probe/holder-opus`、同名工作流放 `probe/same-name-opus`，各自只接推到自己分支的 `push`，且第 4 步开始前先将占组探针改回 `cancel-in-progress: false`。 |

---

## 三、本轮新发现的问题

本轮未发现 P0、P1、P2 问题。以下 3 条为**不阻塞批准的 P3 建议**，可在后续审阅位检查实现单中一并处理：

### R5-1 [P3] `merge_check.py` 检查进行中/排队中的运行可覆盖全部非完成状态，并显式限定按 `path` 识别工作流

- **位置**：`docs/github-native-workflow/api-opus.md:215-216`、`docs/github-native-workflow/lld-opus.md:382-383`、`docs/github-native-workflow/tdd-opus.md:116-117`（M-7、M-8）
- **问题**：
  1. `docs/github-native-workflow/api-opus.md:216` 核对 `review-gate` 是否有未完成运行时，仅列了 `status=queued` 和 `status=in_progress` 两次查询。按 GitHub REST API 文档（*List workflow runs for a workflow*），GitHub Actions 还会设置 `waiting`、`pending`、`requested` 三种非完成状态（尤其 `review-gate.yml` 绑定了 Environment，调度和环境评估期间可能短暂处于 `waiting` / `pending` / `requested`）。
  2. `docs/github-native-workflow/api-opus.md:215` 写“工作流是 `review-gate.yml`”，未显式写明比对响应里的 `path == ".github/workflows/review-gate.yml"`（而非工作流显示名 `name`）。
- **建议**：在实现 `merge_check.py` 时，对 `GET /repos/{repo}/actions/runs/{run_id}` 显式校验 `path == ".github/workflows/review-gate.yml"`；检查是否存在未完成运行时，一并纳入 `waiting`、`pending`、`requested`（或直接查最近一页不带 `status` 过滤的运行并检查 `status != "completed"`，还可省去多次请求）。

### R5-2 [P3] `api-opus.md` 第 2 节 `GET /rate_limit` 表项可补注 gate App 安装令牌的开头额度读取来源

- **位置**：`docs/github-native-workflow/api-opus.md:28,39`、`docs/github-native-workflow/lld-opus.md:299,301`、`docs/github-native-workflow/tdd-opus.md:97`（G-82）
- **问题**：`docs/github-native-workflow/lld-opus.md:301` 要求“开头读现有结果以前，gate App 剩下的不够‘要读的 head 数加 100’，这次运行不写任何结果，标成失败”，而 `docs/github-native-workflow/api-opus.md:28` 的 `GET /rate_limit` 凭据列仅写了 `GITHUB_TOKEN`，未说明 gate App 开头这份额度如何取得（实际上同一安装下的令牌共用额度池，既可用第 1 步 `GET /installation/repositories` 回应头的 `x-ratelimit-remaining`，也可直接用 gate App 安装令牌调不占额度的 `GET /rate_limit`）。
- **建议**：在审阅位检查实现单中，用 gate App 安装令牌同样调一次 `GET /rate_limit`（不占额度且无需额外权限）或沿用第 1 步 `GET /installation/repositories` 的 `x-ratelimit-remaining`，并在同步更新 `api-opus.md:28` 时补注一句即可。

### R5-3 [P3] LLD 7.3 第 1 步可将 `main` 版本核对放在 gate App 核对之前，并约定 `external_id` 中 `read` 的序列化格式

- **位置**：`docs/github-native-workflow/lld-opus.md:277-279,341`
- **问题**：
  1. `docs/github-native-workflow/lld-opus.md:277-279` 将 gate App 核对写在 `main` 版本核对之前。若后续 `main` 更新了 `.github/review-roles.yml` 的 `gate_app.app_id`（例如轮换 gate App）而有一条旧版 `main` 的排队运行启动，先查 gate App 会因旧角色表与新环境变量不一致而把所有打开的 PR 临时标成 `state=error`，而非像“版本”分支要求的那样直接不写任何结果退出（虽然 fail-closed 不会产生错误通过，也会很快被新运行覆盖）。
  2. `docs/github-native-workflow/lld-opus.md:341` 写明 `read` 取最后一轮第一个回应的 `Date` 头（UTC，精确到秒），未显式写出序列化成紧凑的 ISO 8601 UTC（如 `2026-12-27T12:34:56Z`）而非原样拼接带空格和逗号的 HTTP `Date` 字符串。
- **建议**：在实现 `review_gate.py` 时先核对 `GET /repos/{repo}/branches/main` 等于 `GITHUB_SHA` 再做 gate App 核对与任何写入，并将 `external_id` 的 `read` 统一序列化为 `YYYY-MM-DDTHH:MM:SSZ` 格式，与 `merge_check.py` 解析保持一致。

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
     chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 123
     ```
2. **脚本语法检查**：
   - 命令：`cd <review-root> && PYTHONPYCACHEPREFIX=<pycache-dir> python3 -B -m py_compile tools/docs/check_workflow_docs.py`
   - 退出码：`0`，无报错。
3. **TDD 用例编号唯一性、交叉引用与旧说法全量核对**：
   - 在 `<review-root>` 下通过 `python3 -B` 脚本扫描 `docs/github-native-workflow/tdd-opus.md` 全部 **199** 条用例编号，全部唯一、无重复；核对全部 15 份本节点文档、ADR 与流程文档中引用的 `G/M/R/S/B/D/E-*` 用例编号，全部在 `tdd-opus.md` 中存在；核对本轮退役的四条合并前旧说法与“公开信息”等措辞，除历史处理记录外零残留。
4. **仓库状态核对**：
   - `git rev-parse HEAD` 为 `325db4eff06d5e56506289d3f61aaab1c5a3f1ea`；`git status --short --ignored` 无输出，工作区干净。

---

## 五、GitHub 平台可行性核对

本轮新增接口与机制对照 GitHub 官方公开文档（`docs.github.com`）核对如下：

| 项目 | 核对结果 | 依据 | 是否需 GitHub 实测 |
| --- | --- | --- | --- |
| **`merge_check.py` 无令牌调用公开仓库 Actions runs / check-runs / contents 接口** | **成立** | `docs.github.com`（*Get a workflow run*、*List workflow runs for a workflow*、*List check runs for a Git reference*）确认公开仓库的上述 GET 接口均支持未认证读取（每小时 60 次限额）。 | 随审阅位检查单验证即可 |
| **`GET /repos/{owner}/{repo}/commits/{ref}/check-runs` 支持 `app_id` 查询参数** | **成立** | `docs.github.com`（*List check runs for a Git reference*）确认查询参数包含 `check_name`、`status`、`filter`（默认 `latest`）和整型 `app_id`。 | 否 |
| **`GET /repos/{owner}/{repo}/actions/workflows/{workflow_id}/runs` 的 `status` 枚举** | **成立，另含 `waiting`/`pending`/`requested`（见 `R5-1`）** | `docs.github.com`（*List workflow runs for a workflow*）确认除 `queued`、`in_progress` 外，GitHub Actions 还可设置 `waiting`、`pending`、`requested` 三种非完成状态。 | 否 |
| **`GET /rate_limit` 对 GitHub App 安装令牌的支持与额度池共享** | **成立（见 `R5-2`）** | `docs.github.com`（*Rate limits for the REST API*）确认安装令牌调用 `GET /rate_limit` 无需额外权限且不占额度，同一安装换出的多个安装令牌共享该安装的额度池（基础 5,000 次/小时）。 | 否 |
| **提交信息里的关闭关键字触发默认分支自动关单** | **成立** | `docs.github.com`（*Linking a pull request to an issue*）确认 `close/closes/closed`、`fix/fixes/fixed`、`resolve/resolves/resolved`（不区分大小写）写在提交信息中时，合入默认分支会自动关闭对应 Issue。 | 否 |
| **非默认分支 `push` 工作流触发 `main` 的 `workflow_run`（LLD 9.4 第 4 步）** | **成立** | `docs.github.com`（*Events that trigger workflows — `workflow_run`*）确认下游工作流位于默认分支且未限定 `branches` 时，任意分支上同名上游工作流完成均可触发它；被 `if` 跳过时是否顶掉排队运行仍无文档承诺。 | **必须实测（E-17，LLD 9.4）** |

— Gemini（-neon），审阅方一
