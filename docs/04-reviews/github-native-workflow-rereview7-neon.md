审阅结论：批准
审阅的提交：ce1957ba83413732334562ec2ee5f905939fb1cb

## 一、复查概述

- **复查对象**：`kurin0u0/Large-Lunch-Model` PR #13（分支 `docs/github-native-workflow-opus`，风险等级：高风险（权限 / 密钥），契约单）。本轮审阅提交 `ce1957ba83413732334562ec2ee5f905939fb1cb`，上一轮（第七轮）审阅提交 `9b3864fd68b128bf70de4e5993c300fb269c676f`，基线 `origin/main` `c72450be0b9b67fbfc0ef5c8c81395285f41df61`。
- **变更规模**：本轮增量 `9b3864f..ce1957b` 包含 2 个提交：`fd73fcc` 存档第七轮两份复查原文并在 `docs/README.md` 加链接（3 个文件，+1201/−1）；`ce1957b` 按复查意见修改形成第八版（14 个文件，+249/−116）。整个 PR 相对基线共 35 个文件，+8121/−37，14 个提交。
- **总体评价**：上一轮（第七轮）我方提出的全部 4 条 P3 建议（`R7-1` 到 `R7-4`）均已**完全解决**；处理记录「第七轮复查」中未照审阅建议原写法落地的 5 处偏离均论据充分且**可接受**。第八版重点补齐了五块深水区闭环：合并前核对按 `workflow_id` 与三种整段 `path` 认运行、按 `attempts/1/jobs` 与 `attempts/{run_attempt}/jobs` 精确绑定执行次数、`external_id` 增补 `attempt`、读完再复核 R 与写结果运行、查询窗口放宽至 6 小时 10 分钟并在 `total_count >= 1,000` 时直接拒合并；三份额度（`GITHUB_TOKEN` REST / GraphQL 与 gate App）彻底分离处理，区分“到达停止线”与“真用完”，单 PR 118 次 REST 上限与共同读取、每个 head 实际检查数精确对账；次级限流改为 `max(retry-after, 60/120/240/480s)` 退避且第四次等完结束、两工作流均放宽至 120 分钟、改卡 mutation 从响应头读 `PROJECT_TOKEN` 剩余点数、显式声明跨运行不保证；写结果内存记录随新建/更新/重列同步刷新、新建超时按完整 `external_id`/结论/标题比对、第 7 步不留任何通过；新增 LLD 9.0 机器人编号首次登记路径、固定可信副本路径 `~/.cache/large-lunch-model/main-copy` 并拆分建副本/更新/启动前只读核对、`check_settings.py` 联网自查副本、E-19 不改线上设置且 9.5 收尾复验。全仓跨文档同步完整（298 条 TDD 用例全部唯一、零缺失引用、零旧说法残留，文档检查脚本通过）。
- **本轮结论**：未发现新的 P0、P1 或 P2 问题；仅提出 **3 条不阻塞批准的 P3 建议**（`R8-1` 到 `R8-3`），供对应实现单顺手收口。按结论规则，本轮结论为**批准**。

---

## 二、上一轮意见的逐条核对表

以下均直接对照 `ce1957b` 上的实际文件内容核实（不以处理记录的说法为准），编号沿用第七轮复查报告：

| 编号 | 原级别 | 上一轮问题摘要 | 复查状态 | 依据（`ce1957b` 文件:行号） |
| --- | --- | --- | --- | --- |
| R7-1 | P3 | `review_gate.py` 写结果成功后未明确同步更新内存里按 head SHA 记下的现有结果记录，重新分组后可能对同一提交重复 `POST` | **已解决** | `docs/github-native-workflow/lld-opus.md:318,331-332` 与 `docs/github-native-workflow/api-opus.md:42` 明确记录随本次运行的写同步更新（新建记下检查编号和内容、更新换新内容、重列整份替换；新建超时重列且 `external_id`/结论/标题全对上时记进记录），同一 SHA 再次写入一律按记录走 `PATCH`；`docs/github-native-workflow/tdd-opus.md:132-135`（G-112 到 G-115）完整覆盖。 |
| R7-2 | P3 | 6 小时窗口两端采用完全相同的 6 小时阈值，缺少针对时钟偏差的重叠余量 | **已解决** | `docs/github-native-workflow/lld-opus.md:310,447`、`docs/github-native-workflow/api-opus.md:30,236` 保持 `review_gate.py` 在 6 小时处截断不变，将 `merge_check.py` 查询窗口放宽至 R 创建前 **6 小时 10 分钟**以抵消时钟偏差；`docs/github-native-workflow/ac-opus.md:21`、`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:3,38`、`docs/github-native-workflow/tdd-opus.md:148,162,167,176`（M-1、M-15、M-20、M-29）全量同步。 |
| R7-3 | P3 | 看板连续改卡 mutation 期间 `PROJECT_TOKEN` 剩余额度的读取来源未显式写明；限流“取最晚恢复时间”与次级/主要限流同时出现用例存在歧义 | **已解决** | `docs/github-native-workflow/lld-opus.md:172`、`docs/github-native-workflow/api-opus.md:207` 与 `docs/github-native-workflow/tdd-opus.md:306`（B-40）显式写明 mutation 选不了 `rateLimit`，改卡期间从 HTTP 响应头 `x-ratelimit-remaining` 和 `x-ratelimit-reset` 读取 `PROJECT_TOKEN` 剩余点数与恢复时间；`docs/github-native-workflow/api-opus.md:47,51`、`docs/github-native-workflow/lld-opus.md:361` 与 `docs/github-native-workflow/tdd-opus.md:123-124`（G-105a、G-105b）明确先按次级限流等待，等完若 `x-ratelimit-reset` 已过则用 `GET /rate_limit` 确认恢复后继续，未过则按主要限流处理并在摘要写明两个恢复时间。 |
| R7-4 | P3 | `check_settings.py` 联网使用真实凭据时缺少与另两脚本一致的本地副本版本自查兜底 | **已解决** | `docs/github-native-workflow/lld-opus.md:482`、`docs/github-native-workflow/api-opus.md:221`、`docs/adr/0025-rulesets-board-and-milestones-opus.md:21` 补充连 GitHub 运行时先 `git fetch origin main` 并确认所在副本干净且 `HEAD` 等于 `origin/main`，不满足直接以 1 退出且不发请求，单元测试不走此查；`docs/github-native-workflow/tdd-opus.md:259`（S-30）同步覆盖。 |

---

## 三、对处理记录里几处偏离的判断

`docs/github-native-workflow/review-resolution-opus.md:361` 记录了第七轮修改中 5 处未照审阅建议原写法做的偏离，逐处判断如下：

1. **偏离 1（对应 `astra-R7-03`，`review-resolution-opus.md:361,388`）**：不持久化跨运行的次级限流标记（Actions 缓存在 `workflow_run`、`issues` 等低信任触发器下对默认分支只读，存仓库变量或评论需新增写权限且写标记本身耗请求）；改为将 `review-gate` 与 `board-sync` 的 job 上限都放宽至 **120 分钟**（覆盖 GitHub 文档所述一小时以内的恢复窗口），按 `retry-after` 与 60/120/240/480 秒退避取大者等待、第四次等完才结束；超出 job 剩余时间时等至剩 5 分钟结束并提示 Owner 停用两工作流，同时将“限流期间一个请求都不多发”显式写入 LLD 7.6 不保证项（`lld-opus.md:147,358-359,367,431`）。
   - **判断**：**可接受**。
   - **理由**：对照 GitHub 官方文档核实，`workflow_run` 确实属于低信任触发器、默认对默认分支缓存仅具只读权限；引入仓库变量或 Issue 评论既会扩大最小权限边界，又会在限流窗口内增加写请求。将 job 上限提至 120 分钟并在第四次退避等满 480 秒后退出，使常规限流均可在单个持锁 job 内消化完；极端长 `retry-after` 或双工作流各最多多发 1 次探测请求的残余行为已在 LLD 7.6 诚实声明，属合理且可控的运维折中。

2. **偏离 2（对应 `astra-R7-02`，`review-resolution-opus.md:361,387`）**：`GITHUB_TOKEN` 的 REST 主额度真用完时，不等待恢复（可能需一小时），也不另辟渠道核对 `main` 版本，直接什么都不写、标成失败并在摘要写明恢复时间；下一次运行开头先调不占主额度的 `GET /rate_limit`，REST 不足 10 次直接退出（`lld-opus.md:308,353-358`）。
   - **判断**：**可接受**。
   - **理由**：另找凭据读 `main` 会破坏 gate App 不含 `contents: read` 的最小权限原则，在 job 内死等一小时主额度恢复则会空占并发组与 runner 时长。直接 fail-closed 不写并标败，合并前核对 M-16 会阻断旧通过，下一次运行靠 `GET /rate_limit`（不耗主额度）快速短路，兼具安全性与简洁性。

3. **偏离 3（对应 `astra-R7-04`，`review-resolution-opus.md:361,389`）**：不对单个提交上的历史检查数量设硬上限，而是按第 4 步列出的每个提交上实际结果数精确计算 gate App 停止线（外加 50 次重列/重写余量），且列现有结果前若不足 `3 × head 数 + 50` 或列至中途不足 `已列 head 数 + 50` 则什么都不写、标成失败（`lld-opus.md:340,347`、`tdd-opus.md:139-140`）。
   - **判断**：**可接受**。
   - **理由**：历史检查数真实值在第 4 步列完后即已知，按实际条数扣减停止线比拍脑袋设硬上限更准确，不会因历史遗留重复检查把某个 head 永久锁死；极端情况下超出 5,000/h 额度时也会在列阶段或第 7 步安全停下并标败（fail-closed）。

4. **偏离 4（对应 `astra-R7-08`，`review-resolution-opus.md:361,393`）**：E-19 不再临时修改仓库线上设置 `merge_commit_message`，改为在现有 `PR_TITLE` 设置下直接观察合并框预填内容并演练人工误加/删掉关闭关键字；设置漂移检测由单元测试 S-5 覆盖，探针收尾新增 9.5 第 8 步从可信副本跑 `check_settings.py --scope rules` 确认以 0 退出（`lld-opus.md:583`、`tdd-opus.md:350`、`adr/0025:32`）。
   - **判断**：**可接受**。
   - **理由**：为了单项演练临时篡改真实仓库的合并提交设置，若中途中断会带来污染正常 PR 的运营风险；改为无副作用演练 + 单元测试 S-5 + 收尾强制跑 `--scope rules` 复验，安全性和可重复性均优于原写法。

5. **偏离 5（对应 `neon-R7-2`，`review-resolution-opus.md:361,376`）**：`merge_check.py` 的运行列表窗口采用 R 创建前 **6 小时 10 分钟**，未采用 7 小时（`lld-opus.md:447`、`api-opus.md:236`）。
   - **判断**：**可接受**。
   - **理由**：这正是我方 `R7-2` 给出的两个推荐值之一；10 分钟余量已远大于 GitHub 服务端之间的常规时钟偏差，同时保持查询窗口紧凑、远离 1,000 条分页上限。

---

## 四、本轮新发现的问题

本轮未发现 P0、P1 或 P2 级问题；以下 **3 条均为不阻塞批准的 P3 建议**，可在对应实现单落地时顺手收口：

### R8-1 [P3] `board-sync.yml` 的 `workflow_run.path` 过滤未同步 LLD 7.1 的 `@<ref>` 兼容写法

- **位置**：`docs/github-native-workflow/lld-opus.md:148,284`、`docs/github-native-workflow/tdd-opus.md:79,274`（G-47、B-10）
- **问题**：第八版在 LLD 7.1（`lld-opus.md:284`）为 `review-gate.yml` 的 `if` 条件补上了对 `workflow_run.path` 后缀 `@<ref>` 的兼容（`path == '.github/workflows/pr-events-relay.yml' || startsWith(path, '.github/workflows/pr-events-relay.yml@')`，实际格式由 E-17 录下确认）；但复用同一个 `pr-events-relay.yml` 的 `board-sync.yml`（LLD 4.2，`lld-opus.md:148`）仍只写了“跳过 `workflow_run.path` 不是 `.github/workflows/pr-events-relay.yml`”，未同步该写法或引用 7.1。若 E-17 实测 GitHub 返回的 `workflow_run.path` 确实带 `@<ref>`，按 4.2 字面实现会导致 `board-sync.yml` 跳过全部 `workflow_run` 事件（退化为仅靠 `issues` 与每日定时同步）。
- **建议**：在 `lld-opus.md:148` 同步为与 7.1 一致的 `path` 判定（或直接注明“与 7.1 同样认 `path` 等于它或以它加 `@` 开头，按 E-17 录下的写法”），并在 `G-47` / `B-10` 中顺手补测带 `@<ref>` 的合法 relay 路径不被跳过。

### R8-2 [P3] `merge_check.py` 对运行列表中缺失 `run_attempt` 或 `run_started_at` 时的 fail-closed 处理可显式写明

- **位置**：`docs/github-native-workflow/lld-opus.md:447,449,451`、`docs/github-native-workflow/api-opus.md:236-237`
- **问题**：处理记录（`review-resolution-opus.md:357`）注明 GitHub REST 文档里 workflow run 的 `run_attempt` 和 `run_started_at` 属可选字段。LLD 7.7 第 3 步对 R 已要求 `run_attempt` 为 1（缺失自然拦下），但对列表中的其余运行仅写了“`run_attempt` 大于 1，而且这一次开始的时间（`run_started_at`）不早于 R 建的时间”以及按 `attempts/{列表里的 run_attempt}/jobs` 读 job，未显式写出当其余运行的 `run_attempt` 缺失/为 null，或 `run_attempt > 1` 且 `run_started_at` 缺失/为 null 时如何判定。若实现时把 `None` 当成“不满足 `>= R.created_at`”，可能漏拦或拼接 URL 异常。
- **建议**：在审阅位检查单实现 `merge_check.py` 时（可同步在 `lld-opus.md:449,451` 补注一句），明确列表中任何非 R 运行缺失 `run_attempt`，或 `run_attempt > 1` 且缺失 `run_started_at` 时，一律 fail-closed 按“不能合并：读失败”退出，不拼接无效 URL，也不放行 Re-run。

### R8-3 [P3] 可信副本“启动前核对”可补齐 `--absolute-git-dir` 对称校验；LLD 第 8 节兜底表述与 9.0 登记 Review 署名可顺手精确

- **位置**：`docs/github-native-workflow/lld-opus.md:196-205,214,216,445,482,509`
- **问题**：
  1. LLD 第 5 节“更新”段（`lld-opus.md:196-199`）用 `test "$(git -C "$copy" rev-parse --absolute-git-dir)" = "$copy/.git"` 拦住了建在固定路径上的 worktree（C-1c），而紧随其后的“启动前核对”只读段（`lld-opus.md:203-205`）只核对了路径和 `--show-toplevel`，未带 `--absolute-git-dir` 这一行（两者均只读，补上即可两端完全对称）。
  2. LLD 第 8 节（`lld-opus.md:482`）写 `check_settings.py` 的脚本内自查“和第 5 节、7.7 的兜底一样：先 `git fetch origin main`……”，而实际上第 5 节（`lld-opus.md:214`）走 `git fetch origin main`，7.7（`lld-opus.md:445`、`api-opus.md:231`）是不改本地 `.git`、直接与 `GET /branches/main` 比对（`check_settings.py` 为避免自查前发带高权令牌的 REST 请求而沿用第 5 节的 `git fetch origin main` 是合理的，只需表述精准）。
  3. LLD 9.0 第 2 步（`lld-opus.md:509`）给出了登记用 Review 的第一行和正文说明，未顺手提醒按第 5 节（`lld-opus.md:216`）附末尾署名行 `— <角色>（-<后缀>）`，照抄提交会被 `submit_review.py` 的 R-4 校验拒绝。
- **建议**：在对应实现单里顺手在启动前核对加上 `--absolute-git-dir` 一行，将 LLD 第 8 节改为“和第 5 节的兜底一样（7.7 则是和 `GET /branches/main` 比对）”，并在 9.0 第 2 步补一句“末尾照第 5 节署名”。

---

## 五、实际执行的检查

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
     chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 129
     ```
2. **脚本语法与第八轮新增旧说法内存回归**：
   - 命令：`cd <review-root> && PYTHONPYCACHEPREFIX=<pycache-dir> python3 -B -m py_compile tools/docs/check_workflow_docs.py`
   - 退出码：`0`，无报错。
   - 使用 `python3 -B` 在进程内加载 `tools/docs/check_workflow_docs.py`，将第八轮新增的 2 条 `RETIRED_PHRASES`（`运行没成功就不合并`、`没得到“可以合并”的重新手动运行`，见 `tools/docs/check_workflow_docs.py:172-173`）逐一注入 5 份规则文件和 PR 模板测试，**12/12 全部命中拦截**；对 D-12（`tdd-opus.md:324`）的 4 条现行说法检验，**0 误报**。
3. **TDD 用例编号唯一性、跨文档引用与第八版算术/一致性核对**：
   - 使用 `python3 -B` 扫描 `docs/github-native-workflow/tdd-opus.md` 全部 **298** 条用例（`B`: 43、`C`: 9、`D`: 12、`E`: 21、`G`: 127、`M`: 38、`R`: 18、`S`: 30），全部唯一、无重复。
   - 核对全部 15 份规范与规则文档（Spec、AC、HLD、LLD、API、TDD、ADR 0024–0026、流程文档、Agent 规则、`CONTRIBUTING.md`、`AGENTS.md`、PR 模板、`CHANGELOG.md`）中的用例引用，缺失数为 **0**。
   - 复核单 PR REST 最多 118 次的算术（3 轮 × `(1 PR + 30 files + 3 commits + 3 reviews)` = 111，加第 1 轮最多 3 条候选原稿提交 = 114，加第 2、3 轮各 1 次打开 PR 列表与 1 次 `main` = 118；打开 PR 120 个时为 120 次；G-117、G-118、G-119 数值均精确自洽）。
   - 全仓规范与规则文件检索旧说法（`60 分钟`、`两倍加 200`、`PR_BODY`、`运行没成功就不合并`、`没得到“可以合并”的重新手动运行`），正文中均为 **0 残留**（`filter=latest` 仅在明确说明“不用 `filter=latest`”及 E-17 对照记录处出现；历史修订说明与 `CHANGELOG.md` 历史轮次条目保留原样）。
4. **Git 范围、格式与工作区只读核对**：
   - `git rev-parse HEAD` 为 `ce1957ba83413732334562ec2ee5f905939fb1cb`；
   - `git diff --check c72450be0b9b67fbfc0ef5c8c81395285f41df61...ce1957ba83413732334562ec2ee5f905939fb1cb` 退出码 `0`，无空白或差异格式问题；
   - `git status --short` 无输出，工作区干净。

---

## 六、GitHub 平台可行性核对

本轮新增与调整的关键接口与平台行为对照 GitHub 官方公开文档（`docs.github.com`）核对如下：

| 项目 | 核对结果 | 依据 | 是否需 GitHub 实测 |
| --- | --- | --- | --- |
| **`GET /repos/{owner}/{repo}/actions/runs/{run_id}/attempts/{attempt_number}/jobs`** | **成立** | `docs.github.com`（*REST API endpoints for workflow jobs — List jobs for a workflow run attempt*）确认支持按 `run_id` 与 `attempt_number` 分页列某次执行的 job，公开仓库读权限即可调用。 | 是（E-17 录下 Re-run 前后 `attempts/1/jobs`、`attempts/2/jobs` 与 `filter=latest` 对比，以及 job 对象是否带 `run_attempt`） |
| **`GET /repos/{owner}/{repo}/actions/workflows/{workflow_id}` 与运行对象 `workflow_id` / `path` / `run_attempt` / `run_started_at`** | **成立（`path` 实际形态待实测）** | `docs.github.com`（*REST API endpoints for workflows*、*REST API endpoints for workflow runs*）确认 `{workflow_id}` 可传文件名（如 `review-gate.yml`）获取数字 `id`，运行对象含 `workflow_id`、`path`、`run_attempt`、`run_started_at`，文档示例里 `path` 曾出现 `.github/workflows/build.yml@main`。 | **是（E-16、E-17 录下运行详情、列表与 `workflow_run` 事件中 `path` 的真实形态，以及 `updated_at` 结束后 5 分钟是否自变）** |
| **低信任触发器（`workflow_run` 等）对默认分支 Actions 缓存只读** | **成立** | `docs.github.com`（*Dependency caching reference — Cache access for low-trust workflow triggers*）确认 `workflow_run` 等低信任触发器对默认分支作用域缓存仅发只读缓存令牌，保存操作会被跳过；支持不引入跨运行缓存标记的偏离结论。 | 否 |
| **REST/GraphQL 次级限流阈值（并发 100、REST 900 点/分、GraphQL 2,000 点/分、内容创建约 80 次/分与 500 次/时）与 `retry-after` / 倍增退避** | **成立** | `docs.github.com`（*Rate limits for the REST API*、*Rate limits and query limits for the GraphQL API*）确认上述次级限流规则及遵守 `retry-after`、无头至少等 1 分钟并指数退避的官方要求。 | 否 |
| **`GET /repos/{owner}/{repo}/actions/runs/{run_id}` 跑完后 `updated_at` 是否会自发变化** | **未能核对官方文档，需实测** | 官方文档未承诺已完成运行的 `updated_at` 永不再刷新（例如日志归档/后台清理等可能触发更新）；契约已在 LLD 9.4 第 3 步与 TDD E-16 安排跑完隔 5 分钟复读验证，若会变化则先调整最后复核比对字段再上第二步。 | **是（已纳入 TDD E-16）** |

— Gemini（-neon），审阅方一
