审阅结论：批准
审阅的提交：fbbc246f8b39bd85a8322488513ae59bae4567e7

## 一、复查概述

- **复查对象**：`kurin0u0/Large-Lunch-Model` PR #13（分支 `docs/github-native-workflow-opus`，风险等级：高风险（权限 / 密钥），契约单，对应需求 Issue #11）。本轮审阅提交 `fbbc246f8b39bd85a8322488513ae59bae4567e7`，上一轮（第十三轮）审阅提交 `515ae6a04a94cd1acf58c8c9fcba84ae681318b2`，基线 `origin/main` `c72450be0b9b67fbfc0ef5c8c81395285f41df61`。
- **变更规模**：本轮增量 `515ae6a..fbbc246` 共 2 个提交：`258b32b` 将第十三轮两份复查原文逐字存入 `docs/04-reviews/` 并在 `docs/README.md:74` 补齐链接（3 个文件，+2,056/−1）；`fbbc246` 按复查意见修订形成第十四版（6 个文件，+55/−12）。TDD 用例从 343 条增加到 **344** 条（新增 `M-49`，修订 `G-120`、`G-137`、`G-145`、`G-148`、`G-152`、`G-155`、`E-22`）。整个 PR 相对基线共 47 个文件，+19,145/−37，27 个提交（全部以 `-opus` 结尾）。
- **总体评价**：
  - 上一轮（第十三轮）我方提出的 **3 条意见**（1 条 P2 `R13-1`、2 条 P3 `R13-2`、`R13-3`）均已**完全解决**。
  - 经对照 `fbbc246` 实际文件逐项核对，处理记录 `docs/github-native-workflow/review-resolution-opus.md:646-685` 中「第十三轮复查」一节“全部采纳，没有偏离”的说法**成立**：第十四版完整落实了第十三轮两位审阅方的全部 9 条意见，核心改动（`G-155` 第三种输入连跑三次及 B 通过对照、`G-145`/`G-148`/`G-152` 同步按 2 页算、`LLD 7.3 第 5 步` / `API 第 2 节` / `G-120` 未收到回应重列计入该次未确认写与无新回应头保守减 1、`E-22` 增加“这次确认不了”、`LLD 7.7` 与 `M-49` 明确 `external_id.main` 比完整 `M` 的前 12 位、`G-137` 拆为两个 suite）经独立进程内仿真与算术复核均严密自洽，且与其余规范文档、ADR、流程文档及检查脚本保持一致。
  - 本轮未发现新的 P0、P1 或 P2 问题；仅记录 **2 条不阻塞批准的 P3 建议**（`R14-1`：`ADR 0026` 状态行新加第十三轮修订说明时，日期沿用“同日”且链接列表漏加第十三轮两份原文；`R14-2`：`API 第 5 节` 合并前核对首行可同步括注 `main` 比前 12 位，以及 `G-149`/`G-150` 超 1,000 结果顺手标明两个 suite）。
- **本轮结论**：无未闭环的 P0、P1 或 P2 问题，按结论规则，本轮结论为**批准**。

---

## 二、上一轮意见的逐条核对表

以下均直接对照 `fbbc246` 上的实际文件内容核实（不以处理记录的说法为准），编号沿用第十三轮复查报告：

| 编号 | 原级别 | 上一轮问题摘要 | 复查状态 | 依据（`fbbc246` 文件:行号） |
| --- | --- | --- | --- | --- |
| R13-1 | P2 | 既有 TDD 用例 `G-145`、`G-148`、`G-152` 未随“无 suite 的新建 head 按 2 页算”同步更新，与 `LLD 7.3 第 6 步` 及 `G-155` 矛盾 | **已解决** | `docs/github-native-workflow/tdd-opus.md:167`（`G-145` 第二次运行改为第 6 个 head 按建了以后的 2 页算：列的页数 57、实际读 56 页、容量 **1,098**；第一次下限保留 1,097）；`docs/github-native-workflow/tdd-opus.md:170`（`G-148` 改为第 451 个按 2 页算：列的页数 4,952、实际读 4,951 页、容量 **5,983**；`tdd-opus.md:400` `E-22` 中未列到第 451 个的下限正确保留 5,982）；`docs/github-native-workflow/tdd-opus.md:174`（`G-152` 只让 H 作者推新提交改为“新的 head 不管有没有 suite 都按 2 页算”，容量为 `1 + 54 + 2 + 4,894 + 1 + 50 = 5,002`）。三条均与 `docs/github-native-workflow/lld-opus.md:368` 完全一致。 |
| R13-2 | P3 | `ADR 0026` 状态行审阅原文链接列表只列到第十一轮，漏加第十二轮两份报告 | **已解决** | `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:3` 已补上第十二轮链接：`第十二轮：[Gemini](../04-reviews/github-native-workflow-rereview11-neon.md)、[ChatGPT](../04-reviews/github-native-workflow-rereview11-astra.md)`。（注：本轮追加第十三轮修订说明后新出现的第十三轮链接漏加与日期写“同日”，另记为 `R14-1`。） |
| R13-3 | P3 | `LLD 7.3 第 5 步` 写了没收到回应后重新列的按页额度判定未明确是否计入该次未确认写，`G-120` 未给具体边界数值 | **已解决** | `docs/github-native-workflow/lld-opus.md:336` 已明确“每读一页以前看一次 gate App 剩下的，要多于这次运行还要写的次数（这个 head 和其余已经算进停止线的 head 还没写的，没收到回应的那一个也算 1 次，它可能要再写一次）”，并补写“没收到回应、也没有新的回应头时，先按发出的这个请求花了 1 次记”；`docs/github-native-workflow/api-opus.md:42` 已同步补上“（没收到回应的那一个也算 1 次）”；`docs/github-native-workflow/tdd-opus.md:142`（`G-120`）已新增第四组具体边界：第 1 个更新没收到回应时剩 52 次、其余 2 个未写、重列 50 页，还要写按 3 次算，读第 50 页前剩 3 次即停，不再读。 |

---

## 三、对处理记录“全部采纳、没有偏离”这一说法的核对

- **处理记录说法**：`docs/github-native-workflow/review-resolution-opus.md:661` 写明“全部采纳，没有偏离”，并在第 668–685 行列出第十三轮两位审阅方的全部 9 条意见（`neon-R13-1` 到 `neon-R13-3`、`astra-R13-01` 到 `astra-R13-06`）。
- **逐项对照 `fbbc246` 实际文件的核对结论**：**成立，无实质性未改、改错或偏离**。具体核实如下：
  1. **`neon-R13-1` / `astra-R13-02`（无 suite 新建 head 按 2 页算同步到旧用例）**：`tdd-opus.md:167,170,174` 均已改对（`1,098`、`5,983`、`5,002`），并写明实际读取页数；`G-145` 第一次（`1,097`）与 `E-22`（`5,982`）未误改。
  2. **`astra-R13-01`（`G-155` 第三种输入连跑三次与停止线一致）**：`tdd-opus.md:177` 已补全前提（A、B 细算均不过，REST/GraphQL 均够，无手动指定 PR，每轮读取开始时间严格晚于前一轮且不在同一秒）；按 `lld-opus.md:341-346` 重写三次运行（第一次细算 A 停止线 52 剩 51、继而细算 B 停止线 51 剩 50、不进第 7 步；第二次列 58 页剩 51、A 因 `read` 更早排第一并细算剩 50、B 停止线 51 不算且第 7 步 0 次；第三次 B 排第一并细算；三次容量均为 5,000、够）；另补齐“B 第一次细算是通过”的对照（第二次 A 停止线 52 > 51 不细算、第 7 步把 B 改为“没算到”且按 `lld-opus.md:401` 保留 B 原 `read`、剩 50；第三次 A 仍因 `read` 更早排第一、停止线 51 恰好细算 A）。经 Python 进程内全过程仿真，全部数值、顺序与余额完全吻合。
  3. **`neon-R13-3` / `astra-R13-03`（没收到回应重列时未确认写的 1 次计入尚待写入，及无新回应头时的本地扣减）**：`lld-opus.md:336`、`api-opus.md:42`、`tdd-opus.md:142`（`G-120`）均已落实；作者在 `astra-R13-03` 提供的两条等价设计路线中选择了第一条（逐页重列期间直接把未确认写计入尚待写入的 1 次），并同步写明无新回应头时本地先按花 1 次记，与 `G-120` 新增的第 50 页前剩 3 次停止边界严密匹配。
  4. **`astra-R13-04`（`E-22` 增加“这次确认不了”）**：`tdd-opus.md:400` 已写明 `resource` 不一样、`reset` 跨窗口、期间有别的请求、读数跳动或缺起始剩余数时记成“这次确认不了”，存下原始回应头、继续按占 1 次算、换完整新窗口再测；仅在证据足够（同一窗口、知起始剩余数、重复测过）时才在实现单改成 0。
  5. **`astra-R13-05`（合并前核对 `external_id.main` 比完整 M 的前 12 位）**：`lld-opus.md:514` 已写明“`main` 正好 12 个字符、等于 M 的前 12 位（7.5；可信副本、运行的 `head_sha`、列运行和最后复核都用完整的 M）”；`tdd-opus.md:231` 新增 `M-49` 覆盖 M 前 12 位（正向）、完整 40 位、11 位、12 位不同（三种负向）并明确其余环节仍比完整 M（未塞入 `M-1` 而照上一轮 `M-48` 的体例单列为 `M-49`，覆盖等价、不构成偏离）。
  6. **`astra-R13-06`（`G-137` 的 1,001 个结果拆为两个 suite）**：`tdd-opus.md:159` 已改为“两个 suite，分别 1,000 个和 1 个（1,001 个，列它 12 次；GitHub 一个 suite 里同名的检查最多留 1,000 个）”，页数（`1 + 10 + 1 = 12`）不变。
  7. **`neon-R13-2`（`ADR 0026` 补第十二轮链接）**：`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:3` 已补齐第十二轮两份链接；唯独同行新追加的第十三轮修订说明带来了新的同类小疏漏，单列为下方 `R14-1`。

---

## 四、本轮新发现的问题

本轮无 P0、P1、P2 问题。以下 **2 条 P3** 为不阻塞批准的文档细节建议：

### R14-1 [P3] `ADR 0026` 状态行新加的第十三轮修订说明日期写为“同日”且漏加第十三轮原文链接

- **位置**：`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:3`（对照 `docs/github-native-workflow/review-resolution-opus.md:648`、`CHANGELOG.md:33`、`docs/README.md:74`）
- **问题**：本轮在 `ADR 0026` 状态行补上了第十二轮原文链接，同时追加了“同日按第十三轮复查修订：补齐老用例的页数和重新列的额度”。此处存在两处顺手可修的小疏漏：
  1. 前文最近的日期是 `2026-12-28`（第十一轮、第十二轮），写“同日”会把第十三轮复查修订记在 `2026-12-28`，而 `review-resolution-opus.md:648` 记录第十三轮复查日期为 `2026-12-29`；
  2. 后半句的审阅原文链接列表只列到第十二轮，未同步加上第十三轮的两份链接（`[Gemini](../04-reviews/github-native-workflow-rereview12-neon.md)、[ChatGPT](../04-reviews/github-native-workflow-rereview12-astra.md)`），与 `CHANGELOG.md:33` 和 `docs/README.md:74` 不一致。
- **建议**：若后续有小修或合入前整理，将 `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:3` 中的“同日按第十三轮复查修订”改为“2026-12-29 按第十三轮复查修订”，并在链接列表末尾补上第十三轮两份报告链接。不阻塞本 PR 批准。

### R14-2 [P3] `API 第 5 节` 合并前核对表首行可同步括注 `main` 比前 12 位；`G-149`/`G-150` 超千条结果可顺手标明两个 suite

- **位置**：`docs/github-native-workflow/api-opus.md:232`（对照同表 `api-opus.md:239` 与 `lld-opus.md:514`）；`docs/github-native-workflow/tdd-opus.md:171,172`（对照 `tdd-opus.md:159,175`）
- **问题**：
  1. `api-opus.md:232` 仍写“读 `main` 现在的提交，记作 M，和副本的 HEAD、结果里的 `main` 比对”。同表第 239 行已对 `base.ref` 显式写出按 `LLD 7.5` 换算后比对，首行顺手补一句“结果里的 `main`（M 的前 12 位，LLD 7.7）”会更对称，减少只看 API 表时的理解成本；
  2. `tdd-opus.md:171`（`G-149` 第二种“H2 上有 1,200 个结果……列它 13 次”）与 `tdd-opus.md:172`（`G-150`“head 上有 1,500 个本 App 的结果……列它 16 次”）虽未限定单 suite、且按两个 suite（`1,000 + 200`、`1,000 + 500`）算总页数同样恰好是 `1 + 10 + 2 = 13` 页与 `1 + 10 + 5 = 16` 页，但若和 `G-137`、`G-153` 一样标出两个 suite，可避免读者误以为单 suite 可存超千条同名检查。
- **建议**：后续顺手补充两处措辞即可，不阻塞本 PR 批准。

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
     chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 141
     ```
2. **脚本编译检查**：
   - 命令：`cd <review-root> && PYTHONPYCACHEPREFIX=<pycache-dir> python3 -B -m py_compile tools/docs/check_workflow_docs.py`
   - 退出码：`0`，无报错。
3. **TDD 用例计数、唯一性、跨文档引用与全面算术/仿真复核**：
   - 使用 `python3 -B` 扫描 `docs/github-native-workflow/tdd-opus.md` 全部 **344** 条用例（`B`: 44、`C`: 9、`D`: 12、`E`: 22、`G`: 160、`M`: 49、`R`: 18、`S`: 30），较第十三轮（343 条）净增 1 条（`M-49`），全部唯一、无重复、无删减；所有规范文件（AC/HLD/Spec/LLD/API/ADR）中无缺失 TDD 引用。
   - 使用 `python3 -B` 独立仿真 `G-155` 全部 4 组场景（连续三次满额度运行）：
     - 第一组（第 5 共用 head 891，B 无 suite）：Run 1 实际 57 页、容量 58 页/5,001（不够）、细算前剩 51、A 停止线 52 不算、第 7 步写 B 剩 50；Run 2/3 实际 58 页、容量 5,001（不够）、细算前剩 50 不算；
     - 第二组（第 5 共用 head 891，B 空 suite）：三次均实际 58 页、容量 5,001（不够）；
     - 第三组（第 5 共用 head 890，B 无 suite，A/B 均不过）：Run 1 实际 57 页、容量 5,000（够）、细算前剩 52、A 停止线 52 细算剩 51、B 停止线 51 细算剩 50、不进第 7 步；Run 2 实际 58 页、剩 51、A 先排、停止线 51 细算 A 剩 50、B 停止线 51 不算且第 7 步 0 次；Run 3 实际 58 页、剩 51、B 先排、细算 B 剩 50；
     - 第三组对照（B 第一次细算通过）：Run 1 细算 A、B 剩 50；Run 2 实际 58 页剩 51、A 停止线 52（写 A 1 + 改 B 1 + 50）> 51 不算、第 7 步改 B 且保留 B 原 `read`、剩 50；Run 3 A 仍排第一、停止线 51 细算 A 剩 50；三次容量均为 5,000（够）。全部精确无误。
   - 使用 `python3 -B` 复核 `G-145`（第一次下限 `1,097`，第二次实际 56 页 / 容量 57 页 / `1,098`）、`G-148`（实际 4,951 页 / 容量 4,952 页 / `5,983`）、`E-22`（从满额度扣 1 次开头核对后剩 4,999，450 个后剩 49 < 50，第 451 个未列到，下限 `5,982`）、`G-152`（推新提交按 2 页算 `5,002`；其余 `5,003`、`4,951`、`1,108`、`1,166`）、`G-137`（`[1000, 1]` 共 `1 + 10 + 1 = 12` 页）及 `G-120`（第二组 `53→52→50→49→47→46`；第四组第 1 个未收到回应剩 52、尚待写 3 次、重列 50 页，读第 50 页前剩 3 次 `<= 3` 停止），全部精确无误。
   - 普查其余所有带容量数字与“没有结果/没有 suite”的 `G-*` 用例（`G-68`、`G-134`–`G-154`），未再发现未同步的旧口径数字。
4. **跨文档一致性检查**：
   - 核对了 `ac-opus.md`、`hld-opus.md`、`spec-opus.md`、`lld-opus.md`、`api-opus.md`、`tdd-opus.md`、`review-resolution-opus.md`、ADR `0024`–`0026`、`docs/00-workflow/collaboration-process-opus.md`、`docs/00-workflow/agent-workflow.md`、`AGENTS.md`、`CONTRIBUTING.md`、`.github/pull_request_template.md`、`CHANGELOG.md`、`README.md`、`docs/README.md` 与 `tools/docs/check_workflow_docs.py`；除 `R14-1`、`R14-2` 两处 P3 细节外，其余全部一致。
5. **Git 范围、提交历史、差异格式与只读核对**：
   - `git rev-parse HEAD` 为 `fbbc246f8b39bd85a8322488513ae59bae4567e7`；
   - `git rev-list --count c72450be0b9b67fbfc0ef5c8c81395285f41df61..fbbc246f8b39bd85a8322488513ae59bae4567e7` 为 `27`，全部 27 条 commit subject 均以 `-opus` 结尾；
   - `git diff --shortstat 515ae6a..258b32b` 为 3 个文件（+2,056/−1），`git diff --shortstat 258b32b..fbbc246` 为 6 个文件（+55/−12），整个 PR `git diff --shortstat c72450be0b9b67fbfc0ef5c8c81395285f41df61...fbbc246f8b39bd85a8322488513ae59bae4567e7` 为 47 个文件（+19,145/−37）；
   - `git diff --check c72450be0b9b67fbfc0ef5c8c81395285f41df61...fbbc246f8b39bd85a8322488513ae59bae4567e7` 退出码 `0`；
   - `git status --short` 无输出，工作区干净。

---

## 六、GitHub 可行性核对

本轮修订涉及的平台行为，对照 GitHub 官方公开文档（`docs.github.com`）核对如下：

| 项目 | 核对结果 | 依据 | 是否需 GitHub 实测 |
| --- | --- | --- | --- |
| **单个 check suite 内同名 check run 上限 1,000 个** | **成立** | `docs.github.com`（*REST API endpoints for check runs*）确认：单个 check suite 最多保留 1,000 个同名 check run，超出后 GitHub 自动删除最旧的记录。支持 `G-137` 将 1,001 个结果拆为两个 suite（1,000 个与 1 个，共 12 页）。 | 否 |
| **REST 速率限制回应头（`x-ratelimit-resource`、`x-ratelimit-limit`、`x-ratelimit-remaining`、`x-ratelimit-reset`）与 `GET /rate_limit` 行为** | **成立（跨安装令牌额度归属需实测）** | `docs.github.com`（*Rate limits for the REST API*）确认：上述四项回应头为当前窗口限流状态的权威来源，`GET /rate_limit` 不扣主额度；但同一安装换出的两个令牌是否共用 `core` 计数器、以及跨区域处理导致的读数非单调跳动，需要按 `E-22` 实测确认。本轮在 `E-22` 新增“这次确认不了”分支并在证据不足时保守按占 1 次算，符合平台实际行为。 | 是（已纳入 E-22） |
| **写请求超时/断开/`5xx` 无新回应头时的状态不确定性** | **成立** | HTTP/REST 调用在超时或连接中断时可能已在服务端落盘，且客户端无新 `x-ratelimit-remaining` 回应头；`LLD 7.3 第 5 步` 规定先按该请求已花 1 次保守记账，并在重新列举每页前为未确认写保留 1 次重试写入余量（`G-120`），工程上稳健可行。 | 否（单元测试覆盖，上线自然验证） |
| **`main` 完整 40 位 SHA 与 `external_id.main` 截断前 12 位** | **成立** | `GET /repos/{owner}/{repo}/branches/main` 的 `commit.sha` 与 Actions 运行的 `head_sha` 均为完整 40 位 Git SHA；`LLD 7.7` 与 `M-49` 明确 `external_id.main` 校验恰好 12 位且等于完整 `M` 的前 12 位，同时可信副本、运行 `head_sha`、列运行与最后复核均保持完整 40 位比对，无歧义。 | 否 |

— Gemini（-neon），审阅方一
