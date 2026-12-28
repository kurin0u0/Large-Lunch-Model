审阅结论：批准
审阅的提交：0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5

## 一、复查概述

- **复查对象**：`kurin0u0/Large-Lunch-Model` PR #13（分支 `docs/github-native-workflow-opus`，风险等级：高风险（权限 / 密钥），契约单）。本轮审阅提交 `0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5`，上一轮（第八轮）审阅提交 `ce1957ba83413732334562ec2ee5f905939fb1cb`，基线 `origin/main` `c72450be0b9b67fbfc0ef5c8c81395285f41df61`。
- **变更规模**：本轮增量 `ce1957b..0f5bd4c` 包含 2 个提交：`8e1faa5` 存档第八轮两份复查原文并在 `docs/README.md` 补链接（3 个文件，+1237/−1）；`0f5bd4c` 按复查意见修改形成第九版（14 个文件，+180/−97）。整个 PR 相对基线共 37 个文件，+9440/−37，16 个提交。
- **总体评价**：上一轮（第八轮）我方提出的全部 3 条 P3 建议（`R8-1` 到 `R8-3`）均已**完全解决**；处理记录「第八轮复查」中未照审阅建议原写法落地的 4 处偏离均论据扎实、权衡合理且**可接受**。第九版围绕四个核心收口做了扎实的闭环：
  1. 合并前核对补齐了目标 PR 单读 + 打开 PR 列表一致性校验 + 最后复核重读 `main`（验证仍为 M）与目标 PR，显式说明非快照语义与 `base.sha` 不比的原因，细化第 5 步分流（含 `main` 更新、PR 仍在变、核对脚本自身读失败/限流仅重跑脚本且不计入三次），并明确非 R 运行缺 `run_attempt` 或 `run_attempt > 1` 缺 `run_started_at` 一律 fail-closed 为读失败；
  2. 次级限流按 job 实际剩余时间（`120 分钟 - 已跑时间 - 5 分钟`）计算等待上限，删去前轮不严谨的“恢复时间在一小时以内”“最多多发一个请求”及“缓存写不了”说法（并在处理记录第七轮就地更正），诚实声明跨运行不协调的边界与双工作流共用范围，给出 Owner 限流恢复操作步骤；
  3. 三份额度统一为同一停止线公式（`剩余 - 预留 < 本 PR 剩余轮次最大消耗`），GraphQL 查关联单补上 `rateLimit { cost remaining resetAt }` 按本次运行实际消耗动态重算，gate App 按第 7 步实际写入次数（自身 PR 的不过算 0）精确算账，明确列前/列中/列后/单 head 写前四层门禁及超过每小时总额度 `limit` 的 head 的隔离与恢复路径，逐项补全容量保证前提；
  4. 可信副本抽取出“认副本”四行（固定路径、`--show-toplevel`、`--absolute-git-dir`、`--path-format=absolute --git-common-dir`）统一用于更新、启动前核对及三个脚本自身兜底，并按 Owner Mac 与云端会话拆分 C-5 验收。全仓 315 条 TDD 用例全部唯一、零缺失引用，文档检查脚本通过。
- **本轮结论**：未发现新的 P0、P1 或 P2 问题；仅提出 **3 条不阻塞批准的 P3 建议**（`R9-1` 到 `R9-3`），供对应实现单落地时顺手收口。按结论规则，本轮结论为**批准**。

---

## 二、上一轮意见的逐条核对表

以下均直接对照 `0f5bd4c` 上的实际文件内容核实（不以处理记录的说法为准），编号沿用第八轮复查报告：

| 编号 | 原级别 | 上一轮问题摘要 | 复查状态 | 依据（`0f5bd4c` 文件:行号） |
| --- | --- | --- | --- | --- |
| R8-1 | P3 | `board-sync.yml` 的 `workflow_run.path` 过滤未同步 LLD 7.1 的 `@<ref>` 兼容写法 | **已解决** | `docs/github-native-workflow/lld-opus.md:148` 已明确 `board-sync.yml` 与 7.1 用同一个 `path` 条件（正好为 `.github/workflows/pr-events-relay.yml` 或以它加 `@` 开头，实际写法以 E-17 为准）；`docs/github-native-workflow/tdd-opus.md:79,291`（G-47、B-10）均已补测 `path` 为 `.github/workflows/pr-events-relay.yml@main` 且 `head_repository` 为本仓库的正向用例。 |
| R8-2 | P3 | `merge_check.py` 对运行列表中缺失 `run_attempt` 或 `run_started_at` 时的 fail-closed 处理可显式写明 | **已解决** | `docs/github-native-workflow/lld-opus.md:452` 与 `docs/github-native-workflow/api-opus.md:237` 明确列表中 R 以外的运行缺 `run_attempt`，或 `run_attempt > 1` 却缺 `run_started_at` 时一律算读失败（不拼 job 网址、不当成没被 Re-run），`run_attempt == 1` 不看 `run_started_at`；`docs/github-native-workflow/tdd-opus.md:202`（M-43）完整覆盖三种情况。 |
| R8-3 | P3 | 可信副本“启动前核对”补齐 `--absolute-git-dir` 对称校验；LLD 第 8 节兜底表述与 9.0 登记 Review 署名顺手精确 | **已解决** | （1）`docs/github-native-workflow/lld-opus.md:196-207` 抽出共用的“认副本”四行（含 `--absolute-git-dir` 与 `--path-format=absolute --git-common-dir`），更新与启动前核对均先执行，`tdd-opus.md:212,218`（C-1c、C-7）同步覆盖；（2）`lld-opus.md:491` 已改为“和第 5 节的兜底一样（7.7 的不 fetch，是和 `GET /branches/main` 比）”，且同步加上“认副本”四行（`api-opus.md:222`、`tdd-opus.md:276` S-30）；（3）`lld-opus.md:518` 已在 9.0 第 2 步补齐“最后一行照第 5 节署名（以 `— ` 开头，带 `（-<后缀>）`），不然脚本会拒绝”。 |

---

## 三、对处理记录里几处偏离的判断

`docs/github-native-workflow/review-resolution-opus.md:416-418` 记录了第八轮修改中 4 处未照审阅建议原写法做的偏离（另 `419` 行说明两条判断中的建议均已照做），逐处判断如下：

1. **偏离 1（对应 `astra-R8-01`，`review-resolution-opus.md:416,442`）**：不拿 PR 列表里的 `base.sha` 与 `M` 比对，改为在最后复核时重读一次 `GET /branches/main` 确认仍等于 `M`（依托规则集 `non_fast_forward` 禁止强推，`main` 只会往前走，首尾两次均读到 `M` 说明中途未变），并保留对 PR 列表与最后复核中目标 PR 的 `head.sha`、`head.repo`、`base.ref` 及 `open` 状态的校验（`lld-opus.md:463,466,468`，`api-opus.md:239,241,242,247`，`tdd-opus.md:198-201` M-39 到 M-42）。
   - **判断**：**可接受**。
   - **理由**：GitHub REST API 文档并未保证打开着的 PR 的 `base.sha` 会实时同步到目标分支最新提交，实际中打开 PR 的 `base.sha` 往往滞后于 `main` HEAD；拿它与 `M` 比会导致正常 PR 在 `main` 前进后被误拦。最后复核直接重读 `GET /branches/main` 在开启 `non_fast_forward` 的前提下精确覆盖 `main` 中途更新（M-40），同时避免 `base.sha` 滞后引起的误拒（M-41），技术上更可靠。

2. **偏离 2（对应 `astra-R8-02`，`review-resolution-opus.md:417,443`）**：不增加跨运行的次级限流状态标记，选择接受运行之间不协调，删除此前无法推出的“恢复时间在一小时以内”“最多多发一个请求”等说法（并在处理记录第七轮 `359,361` 行就地更正），诚实写明单次运行按 job 实际剩余时间计算等待上限、下一次运行及另一工作流可能提前发出的请求，并补充 Owner 的“限流恢复”操作步骤（`lld-opus.md:172,361-365,436`，`tdd-opus.md:125-126,142-146,318,324` G-106a/b、G-122 到 G-126、B-35c、B-41）。
   - **判断**：**可接受**。
   - **理由**：对照 GitHub 官方文档核实，`workflow_run` 等低信任触发器默认 `cache-mode` 为只读，显式开启 `cache-mode: write` 会触发安全告警并重新引入缓存投毒风险；改存仓库变量或评论又会扩大最小权限且写标记本身耗费请求。在诚实去除过度承诺、把单次运行等待严格收敛到 job 剩余时长并给出明确 Owner 人工停用/恢复手册后，安全边界与可运维性取得了合理平衡。

3. **偏离 3（对应 `astra-R8-04` 第 2 项，`review-resolution-opus.md:418,445`）**：列现有结果期间 gate App 额度不足时，选择“停止后续列与写，保留第 3 步已经写好的作废和共用”，运行标成失败并在摘要写明未列完、未列到的 head 上可能还留着旧通过（`lld-opus.md:345,374`，`tdd-opus.md:97,152` G-82、G-132）。
   - **判断**：**可接受**。
   - **理由**：GitHub check runs 本身不支持删除回滚；第 3 步针对关闭 PR、fork PR 和共享 SHA 写入的 `void`/`shared` 属于单调提升安全性的失效操作，保留它们不会引入任何假通过；同时立停后续写入并标败（fail-closed），表述与行为完全诚实一致。

4. **偏离 4（对应 `astra-R8-04` 第 5 项，`review-resolution-opus.md:418,445`）**：不对单个提交上的历史结果数另设较小的硬上限，而是以运行开头读到的 gate App 每小时总额度（`GET /rate_limit` 的 `limit`，通常为 5,000）作为自然边界：结果数超过 `limit` 的 head 永远无法在单次运行写完，直接不细算、第 7 步也不写、算别的 PR 停止线时不计它，标败并输出 `::error::` 要求作者推新提交（已关 PR 先重开推新提交再关）（`lld-opus.md:333,339,374`，`api-opus.md:28`，`tdd-opus.md:154` G-134）。
   - **判断**：**可接受**。
   - **理由**：结果数在 `limit` 以内的重复历史检查可通过跨运行自愈消化（第 7 步改写为本 PR 的 `pending` 后，下次运行该 head 第 7 步写成本降为 0，见 G-130、G-131）；仅当结果数真超过单小时总额度时触发硬隔离并给出明确的作者脱困路径，既避免误伤正常 PR，又彻底杜绝单个异常 head 永久饿死整仓 PR。

---

## 四、本轮新发现的问题

本轮未发现 P0、P1 或 P2 级问题；以下 **3 条均为不阻塞批准的 P3 建议**，可在对应实现单落地时顺手收口：

### R9-1 [P3] `submit_review.py` 的单元测试用例 `R-11` 未同步 LLD 第 5 节新增的“认副本”四行兜底校验

- **位置**：`docs/github-native-workflow/lld-opus.md:215`、`docs/github-native-workflow/tdd-opus.md:182,236,276`（M-23、R-11、S-30）
- **问题**：第九版在三个本地脚本的自身兜底中均补齐了按 LLD 第 5 节“认副本”四行校验所在目录（固定路径、顶层目录、Git 目录、共用 Git 目录），且 `merge_check.py` 的 `M-23`（`tdd-opus.md:182`）与 `check_settings.py` 的 `S-30`（`tdd-opus.md:276`）均已同步补测“不是固定路径、建在固定路径上的 worktree、借用别的仓库的 `commondir`”；但 `submit_review.py` 对应的 `R-11`（`tdd-opus.md:236`）仍只测了 `HEAD != origin/main` 和工作区不干净，漏了上述三种“认副本”反面场景（以及 `git fetch origin main` 失败、引用范围 `C-1a 到 C-6` 也漏了 `C-7`）。
- **建议**：在 Review 脚本单落地时同步补齐 `R-11`：补充不在固定路径、固定路径上的 worktree、借用 `commondir` 以及 `git fetch origin main` 失败的拒绝用例，并将 `C-1a 到 C-6` 更新为 `C-1a 到 C-7`。

### R9-2 [P3] `spec-opus.md`、`hld-opus.md` 与 `ADR 0026` 仍有三处沿用旧口径“把所有打开着的 PR 重算一遍 / 全量重算”

- **位置**：`docs/github-native-workflow/spec-opus.md:18`、`docs/github-native-workflow/hld-opus.md:74`、`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:19,23`
- **问题**：第九版针对上一轮意见把 `README.md:14`、`docs/00-workflow/collaboration-process-opus.md:157,249`、`docs/adr/0025-rulesets-board-and-milestones-opus.md:20`、`docs/github-native-workflow/ac-opus.md:21`、`docs/github-native-workflow/hld-opus.md:18,28` 与 `docs/github-native-workflow/lld-opus.md:307` 统一改成了“每次按当前状态列出所有打开着的 PR，额度够就都细算，不够按规则分批”；但 `spec-opus.md:18`、`adr/0026:19,23` 与 `hld-opus.md:74` 仍写着“每次都按当前状态把所有打开着的 PR 重算一遍”/“每次都按当前状态全量重算”（另 `spec-opus.md:18` 对合并前核对的摘要也未顺手补上最后复核重读 `main` 与目标 PR）。
- **建议**：在审阅位检查单更新文档时，将上述三处措辞顺手同步为“全量列出、额度够就都细算、不够按规则分批”，保持总览文档与 LLD/AC 口径完全一致。

### R9-3 [P3] 次级限流说明里混用了“三个令牌 / 三份令牌”与实际“两个令牌（三份额度）”

- **位置**：`docs/github-native-workflow/lld-opus.md:361`、`docs/github-native-workflow/api-opus.md:28,51`、`docs/github-native-workflow/tdd-opus.md:99,144,324`（G-84、G-124、B-41）、`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:27`
- **问题**：审阅位检查在运行时实际只有**两个令牌**（`GITHUB_TOKEN` 覆盖 REST 和 GraphQL 两份额度，外加 `gate App` 安装令牌共构成“三份额度”，如 `api-opus.md:28` 写“两个令牌各在开头读一次”），看板同步也只有两个令牌（`GITHUB_TOKEN` 与 `PROJECT_TOKEN`，`B-41` 写“它自己的两个令牌都不发”）。但在 `api-opus.md:51`（两工作流共用的限流识别表）、`lld-opus.md:361`、`adr/0026:27` 及 `G-84`、`G-124` 中写成了“三个令牌都不发”/“三份令牌都停下”，把“三份额度”写成了“三个令牌”，对共用该表的看板同步也不贴切。
- **建议**：在实现单里顺手将上述几处统一表述为“本次运行用到的所有令牌（各份额度）都不发”，避免实现者困惑。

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
     chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 131
     ```
2. **脚本编译检查**：
   - 命令：`cd <review-root> && PYTHONPYCACHEPREFIX=<pycache-dir> python3 -B -m py_compile tools/docs/check_workflow_docs.py`
   - 退出码：`0`，无报错。
3. **TDD 用例唯一性、跨文档引用、旧说法扫描与第九版算术核对**：
   - 使用 `python3 -B` 扫描 `docs/github-native-workflow/tdd-opus.md` 全部 **315** 条用例（`B`: 43、`C`: 9、`D`: 12、`E`: 21、`G`: 139、`M`: 43、`R`: 18、`S`: 30），全部唯一、无重复。
   - 核对全部 16 份规范、ADR 与规则文档中的 TDD 用例引用，缺失引用数为 **0**。
   - 全仓规范与规则文件扫描第八轮已废止或更正的旧说法（`一小时以内`、`最多多发一个`、`最多先发一个`、`最多先多发一个`、`缓存.*写不了`、`只能读、不能写`、`不到 20 点`、`运行没成功就不合并`、`没得到“可以合并”的重新手动运行`、`只从干净的`、`重来三次`），正文中均为 **0 残留**（历史条目与 D-11 用例原文除外）。
   - 独立复核第九版全部新增数值与不变量：
     - 次级限流剩余等待上限算术：`G-106a`（`120 - 10 - 5 = 105 min = 6,300 s >= 3,600 s`）、`G-106b`（`115 min = 6,900 s < 7,200 s`）、`G-123`（`25 min = 1,500 s < 3,600 s`）、`G-125`（5 min 时剩 6,600 s 等 3,000 s -> 55 min 时剩 3,600 s 等 3,000 s -> 105 min 时剩 600 s < 3,000 s）、`B-35c`（`15 min = 900 s < 1,800 s`），全部精确无误。
     - GraphQL 与 gate App 停止线算术：`G-72`（3 轮 × 1 点 + 20 = 23 点）、`G-127`（25 -> 23 点、单轮 2 点、剩 2 轮需 4 + 20 = 24 > 23 停）、`G-128`（23/22/21 -> 20）、`G-130`（5 head × (1 suite + 10 页) = 55 次，5,000 - 55 = 4,945；列第 5 个 head 前已列 4 × 980 + 50 = 3,970 <= 4,956 通过；首个 PR 需 980 + 3,920 + 50 = 4,950 > 4,945 停；第 7 步写 4,900 <= 4,945 成功；下次运行第 7 步为 0，首个 PR 需 980 + 50 = 1,030 <= 4,945 正常算）；以及列中停止线不变量（因对任一 head 有 `w(h) >= p(h)`，故首 PR 停止线 `w(h_1) + sum_{h != h_1} p(h) + 50 >= sum_{h in 已列} p(h) + 50` 恒成立），全部精确自洽。
4. **Git 范围、格式、`rev-parse` 行为与只读核对**：
   - `git rev-parse HEAD` 为 `0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5`；
   - `git diff --check c72450be0b9b67fbfc0ef5c8c81395285f41df61...0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5` 退出码 `0`；
   - 本机 `git 2.39.5` 在 `<review-root>` 上只读运行 `git rev-parse --show-toplevel`、`--absolute-git-dir`、`--path-format=absolute --git-common-dir` 均返回预期绝对路径；
   - `git status --short` 无输出，工作区干净。

---

## 六、GitHub 平台可行性核对

本轮新增与修订的关键平台依据对照 GitHub 官方公开文档（`docs.github.com`）核对如下：

| 项目 | 核对结果 | 依据 | 是否需 GitHub 实测 |
| --- | --- | --- | --- |
| **GitHub Actions `cache-mode` 与低信任触发器缓存投毒警告** | **成立** | `docs.github.com`（*Workflow syntax — `cache-mode`*、*Dependency caching reference*）确认 `workflow_run` 等低信任触发器默认 `cache-mode` 为 `read`（只读），虽可显式设为 `write`/`write-only`，但官方明确警告此举会重新引入缓存投毒风险并发出警告注释；支持不将跨运行限流标记写入缓存的结论。 | 否 |
| **GraphQL `rateLimit { cost remaining resetAt }` 与 100 节点点数算法** | **成立** | `docs.github.com`（*Rate limits and query limits for the GraphQL API*）确认查询根节点可请求 `rateLimit { cost remaining resetAt }`，且点数按每层 connection 最大 `first`/`last` 累加后除以 100 四舍五入（最少 1 点）；`review_gate.py` 单 PR 查询 `1 + 50 = 51` 节点对应 1 点，并以实际返回的 `rateLimit.cost` 为准。 | 否（实现单录真实回应校验） |
| **REST `GET /rate_limit` 概况语义、次级限流不可查询、100 并发限额跨 REST/GraphQL 共用** | **成立** | `docs.github.com`（*Rate limits for the REST API*）确认 `GET /rate_limit` 不反映次级限流且无查询次级限流状态的接口，应以响应头为准；100 并发请求上限由 REST 与 GraphQL 共用，次级限流等待时长无公开上限；支持按 job 剩余时间算等待上限及不承诺跨运行静默。 | 否 |
| **打开着的 PR 的 `base.sha` 何时随目标分支更新** | **未能核对官方文档，需实测（设计已规避依赖）** | `docs.github.com`（*REST API endpoints for pull requests*）未承诺打开着的 PR 的 `base.sha` 会实时同步至 `main` 最新提交；第九版已改为不比对 `base.sha`，而在最后复核重读 `GET /branches/main` 确认 `main` 仍为 M，规避了该未文档化行为。 | 否（已规避） |
| **`git rev-parse --path-format=absolute --git-common-dir`** | **成立（需 Git >= 2.31）** | Git 官方文档及本机实测确认 `--path-format=absolute` 可输出规范化的共用 `.git` 绝对路径，老版本 Git 将未知选项原样打印导致等值比较失败（fail-closed），与 LLD 第 5 节和 TDD C-7 一致。 | 否（C-1c、C-7 在 Mac 与云端复测） |

— Gemini（-neon），审阅方一
