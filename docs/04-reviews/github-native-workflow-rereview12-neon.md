审阅结论：需修改（CR）
审阅的提交：515ae6a04a94cd1acf58c8c9fcba84ae681318b2

## 一、复查概述

- **复查对象**：`kurin0u0/Large-Lunch-Model` PR #13（分支 `docs/github-native-workflow-opus`，风险等级：高风险（权限 / 密钥），契约单，对应需求 Issue #11）。本轮审阅提交 `515ae6a04a94cd1acf58c8c9fcba84ae681318b2`，上一轮（第十二轮）审阅提交 `ddec9940e91ae84422a27cf2ddaef24f8e18948f`，基线 `origin/main` `c72450be0b9b67fbfc0ef5c8c81395285f41df61`。
- **变更规模**：本轮增量 `ddec994..515ae6a` 共 2 个提交：`5625849` 将第十二轮两份复查原文逐字存入 `docs/04-reviews/` 并在 `docs/README.md:74` 补齐链接（3 个文件，+2,595/−1）；`515ae6a` 按复查意见修订形成第十三版（8 个文件，+67/−21）。TDD 用例从 341 条增加到 **343** 条（新增 `G-155`、`M-48`，修订 `G-68`、`G-87`、`G-120`、`G-153`、`E-22`）。整个 PR 相对基线共 45 个文件，+17,047/−37，25 个提交（全部以 `-opus` 结尾）。
- **总体评价**：
  - 上一轮（第十二轮）我方提出的 **1 条 P3 建议**（`R12-1`）已**完全解决**；处理记录中说明未采纳的 `astra-R12-01` 第 4 项（建了以后先标成“待确认”）逻辑合理、**可接受**。
  - 第十三版的核心改动方向扎实：将“还没有 gate App 的 suite、这次或以后要新建结果的 head（要细算的、共用的）”在全仓容量里按建了以后的 **2 页**算，消除了首次新建 check run 后下一次列出多 1 页导致容量由“够”翻为“不够”的反例（经代数复核及 5,000 组随机场景仿真验证，`suff_became_insuff = 0`、`suff_stalled = 0`、`unknown_zero = 0`）；将“够”的前提补齐为两份 PR 列表均读全（`G-68`）；明确了容量与余量证明所依赖的 TDD 额度模型及回应头跳动时的摘要记录策略（`E-22`）；补齐了写了没收到回应后重新列按页消耗预留 50 次的规则（`G-120`）、`G-87` 的 255/256/264/233 字符边界、`G-153` 拆为两个 suite 的现实约束，以及 `LLD 7.5` / `API 第 5 节` / `M-48` 的 ASCII 严格校验。
  - **阻塞项（1 条 P2）**：新引入的“无 suite 且要新建结果的 head 按 2 页算”规则未同步更新到 3 条既有的 TDD 容量用例（`G-145`、`G-148`、`G-152`），这三条用例仍断言旧口径下的 1 页数值（`56 页 / 1,097`、`4,951 页 / 5,982`、`5,001`），与 `lld-opus.md:368` 及新增用例 `G-155`（`tdd-opus.md:177`）直接矛盾——按 LLD 正确实现的 `review_gate.py` 无法同时通过 `G-155` 与 `G-145`/`G-148`/`G-152`。另发现 **2 条 P3 建议**（`ADR 0026` 状态行漏加第十二轮原文链接；`LLD 7.3 第 5 步` 没收到回应重新列时“还没写的”是否含该次未确认写的边界澄清）。
- **本轮结论**：因存在 1 条未闭环的 P2 问题（`R13-1`），按结论规则，本轮结论为**需修改（CR）**。

---

## 二、上一轮意见的逐条核对表

以下均直接对照 `515ae6a` 上的实际文件内容核实（不以处理记录的说法为准），编号沿用第十二轮复查报告：

| 编号 | 原级别 | 上一轮问题摘要 | 复查状态 | 依据（`515ae6a` 文件:行号） |
| --- | --- | --- | --- | --- |
| R12-1 | P3 | 合并前核对的 `M-*` 单元测试与 `API 第 5 节` 补齐编码后目标分支标识的显式用例与说明；`LLD 7.5` 直写字符集明确严格按 ASCII 判定 | **已解决** | `docs/github-native-workflow/lld-opus.md:461` 已明确“字符只认 ASCII：Python 用 `re.fullmatch(r"[A-Za-z0-9._/-]{1,64}", 分支名)`，不用 `\w` 或 `str.isalnum()`（它们认 Unicode 字母和全角数字）；排队、第 7 步和合并前核对用同一个函数换算（TDD M-48）”；`docs/github-native-workflow/api-opus.md:239` 已补齐“`base.ref` 也按 LLD 7.5 换成目标分支的标识，和结果里的 `base` 比”；`docs/github-native-workflow/tdd-opus.md:230` 已新增 `M-48`，覆盖 65 字符、含中文、含 `;` 的目标分支匹配、更换目标分支拒绝，以及带全角数字（如 `release１`）的分支未换算时拒绝（以 1 退出）。 |

---

## 三、对处理记录里没做的那一项（`astra-R12-01` 第 4 项）的判断

- **处理记录说法**：`docs/github-native-workflow/review-resolution-opus.md:620` 写明本轮全部采纳、无偏离，`astra-R12-01` 按其要求修改的第 1 到 3、5、6 项修订，未做第 4 项（建了以后先标成“待确认”），理由是“页数已经按建了以后的算，这次算出够就不会因为 gate 自己的写变成不够”。
- **原要求内容**：`docs/04-reviews/github-native-workflow-rereview11-astra.md:418` 原文为“如果不愿预估建完以后会有多少个 suite，可以在会改变分页结构的创建发生后，将原来的容量结论标明为尚待确认，在下一次完整读取确认稳定费用以前，不宣称已经恢复，也不对后续细算给出充分保证”。
- **判断**：**可接受**。
- **理由**：
  1. `astra-R12-01` 第 4 项本身是以“如果不愿预估建完以后会有多少个 suite”为条件的替代路径；作者已正面采纳第 1 到 3 项，将无 suite 且要新建结果的普通/共用 head 预先按建了以后的 2 页计入容量（`docs/github-native-workflow/lld-opus.md:368,378`、`docs/github-native-workflow/api-opus.md:42`、`docs/github-native-workflow/ac-opus.md:21`、`docs/github-native-workflow/hld-opus.md:28`、`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:3,27`、`docs/github-native-workflow/tdd-opus.md:177` `G-155`）。
  2. 对照 GitHub 官方公开文档（*REST API endpoints for check suites* / *Create a check run*）：默认情况下，GitHub App 对尚无本 App suite 的提交调用 `POST /repos/{owner}/{repo}/check-runs` 时会自动创建 **1 个** check suite 并将该 check run 挂入其中，后续同 App 在该提交上的更新或新建均复用该 suite，不会再增加 suite 数；因此建完后的稳态列出页数确定为 2 页（suite 1 页 + check-runs 1 页）。
  3. 经代数推演及 5,000 组随机场景（含无 suite 普通/共用/关闭/fork head、空 suite、正常与容量异常 head 混排）进程内仿真验证，按此口径算出“够”后，gate 自身正常写入不会导致后续运行由“够”翻为“不够”（`suff_became_insuff = 0`、`suff_stalled = 0`），也未破坏未列全时“判断不了不会一直判断不了”的终止性（`unknown_zero = 0`）。因此无需引入第四种容量状态“待确认”，也无需让恢复验收多跑一轮手动运行。

---

## 四、本轮新发现的问题

### R13-1 [P2] 既有 TDD 用例 `G-145`、`G-148`、`G-152` 未随第十三版“无 suite 的新建 head 按 2 页算”同步更新，与 `LLD 7.3 第 6 步` 及 `G-155` 直接矛盾

- **位置**：`docs/github-native-workflow/tdd-opus.md:167,170,174`（`G-145`、`G-148`、`G-152`）；对照 `docs/github-native-workflow/lld-opus.md:368,375` 与 `docs/github-native-workflow/tdd-opus.md:177`（`G-155`）
- **问题**：第十三版修改了“整个仓库的容量”中“列的页数”的定义（`docs/github-native-workflow/lld-opus.md:368`）：上面还没有 gate App 的 suite、这次或者以后要新建结果的 head（要细算的、共用的），按建了以后的 **2 页**算，并新增 `G-155` 验收该规则。但以下 3 条既有 TDD 用例仍保留第十二版按实际 1 页计算的旧预期，导致契约单测试规格内部自相矛盾——同一份按 LLD 实现的 `review_gate.py` 无法同时满足 `G-155` 与这三条用例：
  1. **`G-145`（`docs/github-native-workflow/tdd-opus.md:167`）**：场景写明“第 6 个普通 PR 的 head 上没有结果（列它 1 次）”，即无 gate App suite。第一次运行未列到第 6 个 head，按下限公式（未列全 head 最后一遍成功页数加 1）得 `1 + 55 + 1 + 990 + 50 = 1,097`，依然成立；但第二次运行 6 个 head 全部列全，第 6 个 head 仍无 suite 且属于要细算的普通 PR，实际读 `55 + 1 = 56` 页（列完剩 `4,944` 次不变），而按 `lld-opus.md:368` 算整个仓库的容量时第 6 个 head 必须按 **2 页**计，列的页数应为 `55 + 2 = 57` 页、容量应为 `1 + 57 + 990 + 50 = 1,098`，不能继续断言“加列的 **56 页**加 990 再加 50，是 **1,097**”。
  2. **`G-148`（`docs/github-native-workflow/tdd-opus.md:170`）**：场景写明“第 451 个 PR 编号最大，head 上没有结果（列它 1 次）”，且 451 个 head 全部列全（实际读 `4,951` 页、列完剩 `49` 次不变）。按 `lld-opus.md:368`，第 451 个普通 PR 的无 suite head 在整个仓库的容量中应按 **2 页**计，列的页数应为 `4,950 + 2 = 4,952` 页、容量应为 `1 + 4,952 + 980 + 50 = 5,983`，不能继续断言“加列的 **4,951 页**加 980 再加 50，是 **5,982**”。（注：`docs/github-native-workflow/tdd-opus.md:399` 的 `E-22` 复用 `G-148` 输入时因开头核对先花 1 次，读第 451 个第一页前只剩 49 次、第 451 个未列到，按下限 `0 + 1 = 1` 计仍为 `5,982`，`E-22` 本身无误。）
  3. **`G-152`（`docs/github-native-workflow/tdd-opus.md:174`）**：期望写明“只让 H 的作者推新提交不够（容量是 `1 加 54 加 1 加 4,894 加 1 再加 50，是 5,001`）”。H 是打开着的普通 PR，推新提交后新的 head 无论尚无 suite 还是已有空 suite，按 `lld-opus.md:368` 在整个仓库的容量中均按 **2 页**算，不再可能是 1 页，因此容量应为 `1 + 54 + 2 + 4,894 + 1 + 50 = 5,002`，而非 `5,001`。
- **建议**：同步修订 `docs/github-native-workflow/tdd-opus.md:167,170,174`：
  - `G-145` 第二次运行改为实际列 56 页（剩 4,944 次），容量按第 6 个 head 建了以后的 2 页算：列的页数 57、容量 **1,098**；
  - `G-148` 改为实际列 4,951 页（剩 49 次），容量按第 451 个 head 建了以后的 2 页算：列的页数 4,952、容量 **5,983**；
  - `G-152` 推新提交后的容量改为 `1 加 54 加 2 加 4,894 加 1 再加 50，是 5,002`。

### R13-2 [P3] `ADR 0026` 状态行已追加第十二轮修订说明，但审阅原文链接列表漏加第十二轮两份报告

- **位置**：`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:3`
- **问题**：状态行前半段已追加“同日按第十二轮复查修订：列的页数按 gate 第一次新建结果以后的算，PR 列表没读全时不判够”，但紧随其后的审阅原文链接列表（`来自 PR #13 两位审阅方的意见（第一轮：……；第十一轮：……）`）只列到第十一轮（`rereview10-neon.md`、`rereview10-astra.md`），漏掉了第十二轮的 `[Gemini](../04-reviews/github-native-workflow-rereview11-neon.md)、[ChatGPT](../04-reviews/github-native-workflow-rereview11-astra.md)`，与前十一轮惯例及 `CHANGELOG.md:32`、`docs/README.md:74` 不一致。
- **建议**：在 `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:3` 的链接列表末尾补上第十二轮两份复查原文链接。

### R13-3 [P3] `LLD 7.3 第 5 步` 写了没收到回应后重新列的按页额度判定宜明确是否计入该次未确认写

- **位置**：`docs/github-native-workflow/lld-opus.md:336`、`docs/github-native-workflow/api-opus.md:42`、`docs/github-native-workflow/tdd-opus.md:142`（`G-120`）
- **问题**：`lld-opus.md:336` 与 `api-opus.md:42` 规定写了没收到回应后重新列时，“每读一页以前看一次 gate App 剩下的，要多于这次运行还要写的次数（这个 head 和其余已经算进停止线的 head 还没写的）”。此处未显式说明“还没写的”是否包含刚才没收到回应、若重新列发现未落盘仍需再写的那 1 次：若未计入，当其余已计入停止线的 head 还要写 `K` 次且当前剩余 `K + 1` 时，允许读完该页后仅剩 `K` 次，若确认未落盘再重试 1 次会挤占其余 head 的 `K` 次预算；`G-120` 新增的第三组边界样本（`tdd-opus.md:142`）亦未给具体剩余次数数值以锁定口径。
- **建议**：在 `lld-opus.md:336`（及 `api-opus.md:42`）括注中明确“还没写的”包含本次没收到回应、可能需要再写的那 1 次，并在 `G-120` 第三组输入补上具体数字边界（例如含本次未确认写在内还要写 `W` 次，读页前剩 `W` 次即停），消除实现歧义。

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
     chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 139
     ```
2. **脚本编译检查**：
   - 命令：`cd <review-root> && PYTHONPYCACHEPREFIX=<pycache-dir> python3 -B -m py_compile tools/docs/check_workflow_docs.py`
   - 退出码：`0`，无报错。
3. **TDD 用例计数与唯一性、跨文档引用、正则与 `external_id` 长度、算术复核及 5,000 组仿真**：
   - 扫描 `docs/github-native-workflow/tdd-opus.md` 全部 **343** 条用例（`B`: 44、`C`: 9、`D`: 12、`E`: 22、`G`: 160、`M`: 48、`R`: 18、`S`: 30），较第十二轮（341 条）净增 2 条（`G-155`、`M-48`），全部唯一、无重复、无删减；规范与 ADR 文档中无缺失 TDD 引用。
   - 使用 `python3 -B` 验证 `re.fullmatch(r"[A-Za-z0-9._/-]{1,64}", base)`：对 `main`、64 字符 ASCII 分支返回 `True`，对 65 字符、`release１`（全角数字，而 `str.isalnum()` 与 `re.fullmatch(r"[\w._/-]{1,64}", ...)` 均误判为 `True`）、中文、`;`、`=`、`~` 及空串均返回 `False`，验证 `LLD 7.5` 与 `M-48` 精准无误。
   - 使用 `python3 -B` 核算 `G-87` 与 `API 第 2 节` 的 `external_id` 长度：7 位 PR 编号 + 64 字符直写 `base` + 40 位 `head` + 12 位 `main` + 2 位 `attempt` + 20 位 `read` + 32 位 `meta`，配 13 位 `run` 精确为 **237**，配 31 位 `run` 为 **255**，配 32 位 `run` 为 **256**，配 40 位 `run` 为 **264**；换用 33 字符编码 `base`（`~` + 32 位十六进制）配 40 位 `run` 为 **233**，全部精确无误。
   - 使用 `python3 -B` 逐条复核第十三版新增/修订与既有容量用例：`G-155` 三组输入连跑三次（`57`/`58`/`5,001`/`51`/`52`/`50`/`5,000`）、`G-120` 剩 53 次轨迹（`53→52→50→49→47→46`）、`G-153`（`12`/`52`/`51`/`67`）、`E-22`（`5,982`）均精确无误；同步检出 `G-145`（第二次运行 `57 页 / 1,098` vs 文档 `56 页 / 1,097`）、`G-148`（`4,952 页 / 5,983` vs 文档 `4,951 页 / 5,982`）、`G-152`（推新提交 `5,002` vs 文档 `5,001`）三处口径未同步（记为 `R13-1`）。
   - 使用 `python3 -B` 构造 **5,000 组**随机场景（含无 suite 的普通/共用/关闭/fork head、空 suite、正常与容量异常 head 混排）验证第十三版容量与终止性规则，结果 `unknown_zero = 0`、`suff_became_insuff = 0`、`suff_stalled = 0`。
4. **跨文档一致性检查**：
   - 核对了 `ac-opus.md`、`hld-opus.md`、`spec-opus.md`、`lld-opus.md`、`api-opus.md`、`tdd-opus.md`、`review-resolution-opus.md`、ADR `0024`–`0026`、`docs/00-workflow/collaboration-process-opus.md`、`docs/00-workflow/agent-workflow.md`、`AGENTS.md`、`CONTRIBUTING.md`、`.github/pull_request_template.md`、`CHANGELOG.md`、`README.md`、`docs/README.md` 与 `tools/docs/check_workflow_docs.py`；除 `R13-1`、`R13-2` 外其余彼此一致。
5. **Git 范围、提交历史、差异格式与只读核对**：
   - `git rev-parse HEAD` 为 `515ae6a04a94cd1acf58c8c9fcba84ae681318b2`；
   - `git rev-list --count c72450be0b9b67fbfc0ef5c8c81395285f41df61..515ae6a04a94cd1acf58c8c9fcba84ae681318b2` 为 `25`，25 条 commit subject 均以 `-opus` 结尾；
   - `git diff --stat ddec994..5625849` 为 3 个文件（+2,595/−1），`git diff --stat 5625849..515ae6a` 为 8 个文件（+67/−21），整个 PR `git diff --stat c72450be0b9b67fbfc0ef5c8c81395285f41df61...515ae6a04a94cd1acf58c8c9fcba84ae681318b2` 为 45 个文件（+17,047/−37）；
   - `git diff --check c72450be0b9b67fbfc0ef5c8c81395285f41df61...515ae6a04a94cd1acf58c8c9fcba84ae681318b2` 退出码 `0`；
   - `git status --short` 无输出，工作区干净。

---

## 六、GitHub 可行性核对

本轮新增与修订内容涉及的平台行为，均对照 GitHub 官方公开文档（`docs.github.com`）核对如下：

| 项目 | 核对结果 | 依据 | 是否需 GitHub 实测 |
| --- | --- | --- | --- |
| **首次创建 check run 自动创建 1 个 check suite，后续复用** | **成立** | `docs.github.com`（*REST API endpoints for check suites* / *Create a check run*）确认：默认情况下，GitHub App 在尚无本 App suite 的提交上调用 `POST /repos/{owner}/{repo}/check-runs` 会自动创建 1 个 check suite 并将该 check run 挂入其中；此后同 App 在该提交上的更新或新建均复用已有 suite，不会再另建 suite。支持 `LLD 7.3 第 6 步` 对无 suite 且要新建结果的 head 按建了以后的 2 页计入容量。 | 否（实现单上线首跑自然验证） |
| **单个 check suite 内同名 check run 上限 1,000 个** | **成立** | `docs.github.com`（*REST API endpoints for check runs*）确认：单个 check suite 最多保留 1,000 个同名 check run，超出时 GitHub 自动删除旧的。支持 `G-153` 将 1,001 个结果改为两个 suite（1,000 个与 1 个）以及处理记录关于“不会因更新或超过 1,000 个而另建 suite”的说明。 | 否 |
| **REST 回应头 `x-ratelimit-remaining` 跨区域跳动与 `GET /rate_limit` 关系** | **成立（跨安装令牌额度共享需 E-22 实测）** | `docs.github.com`（*Rate limits for the REST API*）确认：请求在不同区域处理时，连续回应头里的 `x-ratelimit-remaining` 可能出现非单调波动，实际应以回应头为准。契约已据此将证明前提限定为 TDD 额度模型、实际按回应头停止，并对不一致时摘要另行记录不改判容量；同一安装不同令牌是否共享 `core` 计数器保留在 `E-22` 实测（本轮已补齐相邻三请求四项回应头记录要求）。 | 是（已纳入 E-22） |

— Gemini（-neon），审阅方一
