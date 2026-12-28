审阅结论：批准
审阅的提交：ddec9940e91ae84422a27cf2ddaef24f8e18948f

## 一、复查概述

- **复查对象**：`kurin0u0/Large-Lunch-Model` PR #13（分支 `docs/github-native-workflow-opus`，风险等级：高风险（权限 / 密钥），契约单，对应需求 Issue #11）。本轮审阅提交 `ddec9940e91ae84422a27cf2ddaef24f8e18948f`，上一轮（第十一轮）审阅提交 `4b5d899db8ce8b473b57707fae7a540eb7a371fc`，基线 `origin/main` `c72450be0b9b67fbfc0ef5c8c81395285f41df61`。
- **变更规模**：本轮增量 `4b5d899..ddec994` 包含 2 个提交：`c73ccef` 将第十一轮两份复查原文逐字存入 `docs/04-reviews/` 并在 `docs/README.md:74` 补链接（3 个文件，+1,998/−1）；`ddec994` 按复查意见修订形成第十二版（8 个文件，+132/−66）。TDD 用例从 337 条增加到 **341** 条（新增 `G-151`–`G-154`）。整个 PR 相对基线共 43 个文件，+14,407/−37，23 个提交（全部以 `-opus` 结尾）。
- **总体评价**：上一轮（第十一轮）我方提出的全部 3 条 P3 建议（`R11-1` 到 `R11-3`）均已**完全解决**；处理记录「第十一轮复查」中未照审阅建议原写法落地的 2 处偏离（`astra-R11-01`、`astra-R11-02` 第 2 项）均权衡得当、逻辑闭环且**可接受**。第十二版围绕四条主线的收敛扎实严密：
  1. **目标分支编码为固定长度标识**：`external_id` 的 `base` 字段仅对 `[A-Za-z0-9._/-]` 且不超过 64 字符的分支名直写，其余统一写 `~` 加 UTF-8 SHA-256 前 32 位小写十六进制字符（实测 `git check-ref-format --branch` 禁止 `~` 且禁止单独的 `-`，与直写名及 `state=shared` 的 `-` 均不会碰撞，同时杜绝 `;`/`=` 注入破坏分隔结构）；第 4 步排队、第 7 步归属识别与合并前核对统一先换算再比，彻底消除长目标分支 `base=-` 导致第 7 步反复重写进而破坏全仓容量活性证明的问题（`G-65`、`G-87`、`G-151`）；255 字符上限留作断言（带 `meta` 最长精确为 237 字符），超限时拒绝写入并标败。
  2. **列现有结果改为按页检查停止线并收窄收尾保证**：第 3、4 步与第 5 步重新分组换上未列 head 时，改为每读一页（suite 每页与每个 suite 的 check-runs 每页）前检查停止线，停在中间的 head 记为“不知道”、不写并记录最后一遍读成功页数；停下后的收尾保证诚实收窄为“最后一次看停止线时已列全的普通 head 均写得完（写完至少剩 49 次），容量异常 head 只改到剩 50 次为止、不一定改完”（`G-82`、`G-119`、`G-129`、`G-132`、`G-140`、`G-143`、`G-145`、`G-149`、`G-153`）。
  3. **整个仓库的容量三分法与终止性证明**：区分为**够**（全列全且 `<= limit`）、**不够**（全列全超限，或未列全时按已列全页数 + 每个未列全 head 最后一遍成功页数加 1 + 已列全共用写入 + 已列全其余 head 最大结果数（至少 1）+ 50 的下限超过 `limit`，报 `::error::` 并列明停在哪个 head 及已读页数）和**判断不了**（未列全且下限 `<= limit`，仅写摘要）；经代数核对及 5,000 组随机场景（含第 3 步共用/作废/容量异常与第 4 步普通/容量异常混排）进程内仿真，确认固定输入、无出错、满额度下不会出现“做 0 次一次性写入却仍停在判断不了”的死循环（`G-152`）；gate App 遭遇主要限流时不再发请求，直接按已记页数与结果输出容量诊断（`G-154`）。
  4. **第十一轮其余 P3 收口与跨文档一致性**：关闭 PR 恢复口径统一按 `updated_at`（最后更新时间早于 7 天前，`G-86`、`G-147`、`G-150`）；共用容量异常 head 恢复指引改为相关 PR 均推新提交；合并前核对将 `run_attempt` 正整数校验覆盖到 R 本身（详情、首次列、最后复核，`M-43`、`M-47`），`G-142`/`M-44` 补齐标签乱序正向断言；`AC-15` 补齐容量异常例外、`LLD 7.5` 收窄指纹表述、`G-148` 修正为 1,031、“每个 PR 最后都算得到”补上共同读取后 REST 仍够 118 次的前提（`G-118`）、`E-22` 补齐实测后端到端用例。全套规范、ADR 0024–0026、流程文档、`CONTRIBUTING.md`、PR 模板、`CHANGELOG.md`、`README.md`、`docs/README.md` 与文档检查脚本彼此一致。
- **本轮结论**：未发现新的 P0、P1 或 P2 问题；仅提出 **1 条不阻塞批准的 P3 建议**（`R12-1`），供审阅位检查与合并前核对实现单落地时顺手收口。按结论规则，本轮结论为**批准**。

---

## 二、上一轮意见的逐条核对表

以下均直接对照 `ddec994` 上的实际文件内容核实（不以处理记录的说法为准），编号沿用第十一轮复查报告：

| 编号 | 原级别 | 上一轮问题摘要 | 复查状态 | 依据（`ddec994` 文件:行号） |
| --- | --- | --- | --- | --- |
| R11-1 | P3 | 共用 head 触发容量异常时的恢复指引“关掉多余的 PR，或者推一个新提交”略偏乐观 | **已解决** | `docs/github-native-workflow/lld-opus.md:358` 已修订为“共用的，共用这个提交的几个 PR 都推一个新提交（要关的先推再关），旧的 head 才马上不再列”，并明确只关掉多余 PR 后留下的 PR 仍超过 1,000 个结果、下一次改按要细算 PR 的容量异常报，且已关闭 PR 仍需待最后更新时间早于 7 天前才退出列表；`docs/github-native-workflow/tdd-opus.md:172`（`G-150`）已同步补齐“两个打开着的 PR 共用 1,500 结果 head 后只关掉一个”的完整断言。 |
| R11-2 | P3 | 第 5 步重新分组换上未列 head 时，列新 head 的执行时机宜明确在“开始新一轮细算前” | **已解决** | `docs/github-native-workflow/lld-opus.md:329,334`、`docs/github-native-workflow/api-opus.md:42`、`docs/github-native-workflow/ac-opus.md:21` 均已明确换上记录里没有的 head 时，在**开始新的一轮以前**先按页看停止线列它，若属容量异常、停止线不够或没列全则这一轮输入不再读取；`docs/github-native-workflow/tdd-opus.md:171`（`G-149`）已明确按调用顺序断言“列完 H2、算出停止线以前这一轮 REST 和 GraphQL 一个都不发”，并补充第三种按页停止线未列全分支。 |
| R11-3 | P3 | 合并前核对可在实现与单测中补齐 R 缺 `run_attempt` 的前置校验与标签乱序正向用例 | **已解决** | `docs/github-native-workflow/lld-opus.md:499,500,518` 与 `docs/github-native-workflow/api-opus.md:237,242` 已在 R 详情、首次列运行与最后复核再列运行三处均明确：包括 R 在内任何运行缺 `run_attempt` 或不是正整数均为读失败、以 1 退出；`docs/github-native-workflow/tdd-opus.md:224,228`（`M-43`、`M-47`）已补齐单独读 R 及列表中 R 缺 `run_attempt` 或为 `0` 的用例；`docs/github-native-workflow/tdd-opus.md:164,225`（`G-142`、`M-44`）已补齐单读与 PR 列表标签集合相同但顺序不同时照常通过的正向用例。 |

---

## 三、对处理记录里几处偏离的判断

`docs/github-native-workflow/review-resolution-opus.md:571-574` 记录了第十一轮修改中 2 处未照审阅建议原写法落地的偏离，逐处核对实际文件并判断如下：

1. **偏离 1（对应 `astra-R11-01`，`docs/github-native-workflow/review-resolution-opus.md:573,598`）**：在审阅建议的三条路径中选用“目标分支写成固定长度标识”，并进一步将直写范围收窄到仅含英文字母、数字及 `.`、`_`、`/`、`-` 且不超过 64 字符的分支名，其余（超长或含 `;`、`=`、中文等字符）统一编码为 `~` 加 UTF-8 SHA-256 前 32 位小写十六进制字符；长目标分支 PR 不再判不过，255 字符上限保留为断言（按此规则带 `meta` 最长 237 字符），超限时拒绝写入并标败（`docs/github-native-workflow/lld-opus.md:323,452,459-460,512`，`docs/github-native-workflow/api-opus.md:43`，`docs/github-native-workflow/ac-opus.md:21`，`docs/github-native-workflow/hld-opus.md:28`，`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:3,25`，`docs/github-native-workflow/tdd-opus.md:87,104,173` G-65、G-87、G-151）。
   - **判断**：**可接受**。
   - **理由**：
     - 彻底消除长目标分支因 `base=-` 在第 7 步反复重写导致正常 PR 永久无法细算的反例（`G-151`），无需改动全仓容量公式即可让所有正常排队 PR 在一次 `pending` 写入后将后续第 7 步成本降至 0；
     - 实测 `git check-ref-format --branch` 确认 Git 分支名禁止包含 `~`（退出码 128）且禁止单独的 `-`（退出码 128），而允许 `;`、`=` 与中文（退出码 0），因此 `~<32hex>` 与直写分支名、`state=shared` 的 `-` 严格不碰撞，且顺带封堵了分支名携带 `;` 或 `=` 破坏 `external_id` 键值解析的风险；
     - 128 bit 截断 SHA-256 对仓库分支名碰撞概率可忽略，237 字符的最大长度核算精确（7 位 PR 号 + 64 位 `base` + 40 位 `head` + 12 位 `main` + 13 位 `run` + 2 位 `attempt` + 20 位 `read` + 32 位 `meta` 及固定分隔前缀共 237 字符），在 255 字符内留足 18 字符余量，同时保留超限不写且标败的防御性断言。

2. **偏离 2（对应 `astra-R11-02` 第 2 项，`docs/github-native-workflow/review-resolution-opus.md:574,599`）**：未列全 head 的容量下限仅按“每个没列全的 head 最后一遍读成功的页数再加 1”计入，未利用接口回应中的计数字段（如 `total_count`）进一步反推剩余页数（`docs/github-native-workflow/lld-opus.md:375-384`，`docs/github-native-workflow/tdd-opus.md:165,174-176` G-143、G-152、G-153、G-154）。
   - **判断**：**可接受**。
   - **理由**：
     - 每个未列全或未开列的 head 必然至少还需 1 次请求才能列全，因此“最后一遍成功页数 + 1”是无条件成立的保守下界，不依赖 GitHub 分页回应中 `total_count` 在并发或过滤场景下的精确度；
     - 数学上该下界已严格足够证明核心终止性（“输入不变、不出错、满额度时，判断不了不会一直判断不了”）：当运行停在列出中途且未完成任何一次性写入时，无论停下是因为停止线为 50（已花 `> limit - 50`）、普通 head 写不下（已花 `> limit - M`）还是容量异常 head 改不下（剩余 `<= 50`），下限均必然严格大于 `limit` 并立即诊断为**不够**（`G-152`、`G-154` 及 5,000 组随机模拟均无反例），不必为有限的提前收紧收益引入额外字段依赖。

---

## 四、本轮新发现的问题

本轮未发现 P0、P1 或 P2 级问题；以下 **1 条为不阻塞批准的 P3 建议**，可在审阅位检查与合并前核对的实现单落地时顺手收口：

### R12-1 [P3] 合并前核对的 `M-*` 单元测试与 `API 第 5 节` 可顺手补齐编码后目标分支标识的显式用例与 ASCII 严格校验

- **位置**：`docs/github-native-workflow/tdd-opus.md:104,182,192`（`G-87`、`M-1`、`M-11`）、`docs/github-native-workflow/api-opus.md:239-240`、`docs/github-native-workflow/lld-opus.md:459,512`
- **问题**：
  1. `docs/github-native-workflow/lld-opus.md:459,512` 已明确 `merge_check.py` 核对 `external_id` 的 `base` 时须先把 PR 当前目标分支按 7.5 规则换成标识再比，`G-87`（`docs/github-native-workflow/tdd-opus.md:104`）也在 1.2 节提到合并前核对按同样规矩换算；但 1.3 节 `merge_check.py` 的专属测试清单（`M-1`–`M-47`，含 `M-11`）和 `docs/github-native-workflow/api-opus.md:239`（该行写明了按 LLD 7.5 算 `meta`，未顺手提一句按 7.5 换算 `base`）尚未为超 64 字符或含中文、`;` 的目标分支单列正向通过与不匹配拒绝断言。
  2. `docs/github-native-workflow/lld-opus.md:459` 规定直写字符集为“英文字母、数字和 `.`、`_`、`/`、`-`”。Python 中若误用 `\w` 或 `str.isalnum()` 会匹配 Unicode 字母/全角数字，需要明确使用 ASCII 字符集（如 `re.fullmatch(r"[A-Za-z0-9._/-]{1,64}", base)`）。
- **建议**：在实现 `review_gate.py` 与 `merge_check.py` 时，将目标分支标识编码抽为共用辅助函数并严格按 ASCII `[A-Za-z0-9._/-]{1,64}` 判定；在 `M-11`（或新增 `M-*`）单测中顺手加入“65 字符 / 含中文或 `;` 目标分支经 `~<32hex>` 换算匹配通过、换目标分支后拒绝”的双端一致性测试。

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
     chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 137
     ```
2. **脚本编译检查**：
   - 命令：`cd <review-root> && PYTHONPYCACHEPREFIX=<pycache-dir> python3 -B -m py_compile tools/docs/check_workflow_docs.py`
   - 退出码：`0`，无报错。
3. **Git 分支名规则、`external_id` 长度、TDD 用例计数与唯一性、跨文档引用、旧说法扫描与第十二版算术/终止性仿真核对**：
   - 使用 `git check-ref-format --branch` 实测确认：`main`、`feat/123-foo_bar.baz`、`a;b`、`a=b`、`中文分支` 及 64/65 字符分支均合法（退出码 `0`）；`~abc`、`a~b`、`-`、`-foo` 均非法（退出码 `128`），验证了 `~<32hex>` 与直写分支名及 `state=shared` 的 `-` 严格互斥。
   - 使用 `python3 -B` 核算 `external_id` 最长长度：7 位 PR 号 + 64 字符直写 `base` + 40 位 `head` + 12 位 `main` + 13 位 `run` + 2 位 `attempt` + 20 位 `read` + 32 位 `meta` 精确为 **237** 字符；哈希编码 `base`（33 字符）带 `meta` 为 **206** 字符；直写 `base` 带 `state=pending` 为 **213** 字符，均低于 255 字符断言上限。
   - 使用 `python3 -B` 扫描 `docs/github-native-workflow/tdd-opus.md` 全部 **341** 条用例（`B`: 44、`C`: 9、`D`: 12、`E`: 22、`G`: 159、`M`: 47、`R`: 18、`S`: 30），较第十一轮（337 条）净增 4 条（`G-151`–`G-154`），全部唯一、无重复、无删减。
   - 扫描全部核心规范、ADR、流程文档与模板中的 TDD 用例引用，规范文档中缺失引用数为 **0**。
   - 扫描全部核心规范与流程文档中的第十一轮已淘汰表述（`关了满 7 天`、`关满 7 天`、`每列一个 head 以前`、`目标分支名太长），这个 PR 判不过`、`R 以外的缺 run_attempt`、`最后那个 head 花的不超过 50 次`、`关闭超过 7 天的`、`7 天内关闭的 PR`），仅 `G-150` 保留明确反向断言“恢复办法不写‘关了满 7 天’”，其余 **0** 残留。
   - 使用 `python3 -B` 独立复核第十二版全部新增与修订算术用例：`G-118`（`117`）、`G-143`（`6,032`）、`G-145`（`1,097`）、`G-147`（`561`/`4,939`/`5,500`/`5,970`/`5,981`/`1,052`）、`G-148`（`4,951`/`5,982`/`1,031`）、`E-22`（`4,999`/`49`/`5,982`）、`G-149`（`590`/`950`/`549`/`49`）、`G-151`（`64`/`3,960`/`975`/`1,850`/`75`/`950`/`4,975`）、`G-152`（`54`/`4,894`/`51`/`5,003`/`4,951`/`5,001`/`1,108`/`1,166`）、`G-153`（`12`/`52`/`51`/`67`）、`G-154`（`5,002`），全部精确无误。
   - 使用 `python3 -B` 构造 **5,000 组**随机多类型场景（覆盖不同 `limit`、第 3 步共用/作废/容量异常与第 4 步普通/容量异常 head 混排）对“判断不了的不会一直判断不了”命题进行蒙特卡洛压力测试，结果 `unknown_with_zero_progress = 0`（0 例反例）。
4. **Git 范围、提交历史、差异格式与只读核对**：
   - `git rev-parse HEAD` 为 `ddec9940e91ae84422a27cf2ddaef24f8e18948f`；
   - `git rev-list --count c72450be0b9b67fbfc0ef5c8c81395285f41df61..ddec9940e91ae84422a27cf2ddaef24f8e18948f` 为 `23`，23 条 commit subject 均以 `-opus` 结尾；
   - `git diff --stat 4b5d899..c73ccef` 确认为 3 个文件（+1,998/−1），仅存档第十一轮两份原文与 `docs/README.md:74` 链接；`git diff --stat c73ccef..ddec994` 为 8 个文件（+132/−66）；整个 PR `git diff --stat c72450be0b9b67fbfc0ef5c8c81395285f41df61...ddec9940e91ae84422a27cf2ddaef24f8e18948f` 为 43 个文件（+14,407/−37）；
   - `git diff --check c72450be0b9b67fbfc0ef5c8c81395285f41df61...ddec9940e91ae84422a27cf2ddaef24f8e18948f` 退出码 `0`；
   - `git status --short` 无输出，工作区干净。

---

## 六、GitHub 可行性核对

本轮涉及的关键平台依据对照 GitHub 官方公开文档（`docs.github.com`）与本地 Git 规则核对如下：

| 项目 | 核对结果 | 依据 | 是否需 GitHub 实测 |
| --- | --- | --- | --- |
| **Check run `external_id` 字段定义与长度上限** | **成立** | `docs.github.com`（*REST API endpoints for check runs*）确认：`POST/PATCH /repos/{owner}/{repo}/check-runs` 支持可选字符串字段 `external_id`，文档未声明长度上限。契约采用目标分支标识编码使带 `meta` 的 `external_id` 最长控制在 237 字符，并将 255 字符作为程序自身断言上限，避免触及未文档化的平台限制。 | 否（实现单上线首跑自然验证） |
| **Git 分支名允许与禁止字符集（`~`、`-`、`;`、`=`、UTF-8）** | **成立** | 本地 `git check-ref-format --branch` 实测确认：分支名禁止 `~` 及单独的 `-`，允许 `;`、`=` 和中文字符。因此 `~<32hex>` 与 `[A-Za-z0-9._/-]{1,64}` 及 `state=shared` 的 `-` 严格互斥，且能防止分支名中的 `;`、`=` 破坏 `external_id` 解析。 | 否 |
| **关闭 PR 按最后更新时间倒序拉取（`state=closed&sort=updated&direction=desc`）** | **成立** | `docs.github.com`（*REST API endpoints for pulls — List pull requests*）确认：`GET /repos/{owner}/{repo}/pulls` 支持 `state=closed`、`sort=updated`、`direction=desc`，按 PR 最后更新时间倒序返回；关闭后有新评论或改标签会刷新 `updated_at`，契约恢复指引与回看窗口口径现已完全对齐。 | 否 |
| **Workflow runs `run_attempt` 与跨安装令牌额度共享** | **成立（跨令牌共享需 E-22 实测）** | `docs.github.com`（*REST API endpoints for workflow runs*、*Rate limits for the REST API*）确认：`run_attempt` 在运行对象中为可选整数，契约对含 R 在内所有运行缺失或非正整数一律按读失败以 1 退出；同一安装分别换出的只读 Metadata 与 Checks 写令牌是否共用同一 `core` 计数器仍保留在 `E-22` 实测，并已补齐实测后端到端校验用例。 | 是（已纳入 E-16、E-17、E-22） |

— Gemini（-neon），审阅方一
