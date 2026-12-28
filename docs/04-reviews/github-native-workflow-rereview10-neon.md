审阅结论：批准
审阅的提交：4b5d899db8ce8b473b57707fae7a540eb7a371fc

## 一、复查概述

- **复查对象**：`kurin0u0/Large-Lunch-Model` PR #13（分支 `docs/github-native-workflow-opus`，风险等级：高风险（权限 / 密钥），契约单，对应需求 Issue #11）。本轮审阅提交 `4b5d899db8ce8b473b57707fae7a540eb7a371fc`，上一轮（第十轮）审阅提交 `b9f29af3d16b3457cdb86ec270b9555d040d54d0`，基线 `origin/main` `c72450be0b9b67fbfc0ef5c8c81395285f41df61`。
- **变更规模**：本轮增量 `b9f29af..4b5d899` 包含 3 个提交：`a73681f` 将第十轮两份复查原文逐字存入 `docs/04-reviews/` 并在 `docs/README.md` 补链接（3 个文件，+1,511/−1）；`4ee3f1b` 按第十轮复查意见修订形成第十一版（12 个文件，+159/−66）；`4b5d899` 为 PR 模板自查区末尾补一个空行，使免勾提示不归入最后一个复选框（1 个文件，+1）。TDD 用例从 326 条增加到 **337** 条（新增 `G-144`–`G-150`、`M-46`、`M-47`、`B-42`、`E-22`）。整个 PR 相对基线共 41 个文件，+12,344/−37，21 个提交（全部以 `-opus` 结尾）。
- **总体评价**：上一轮（第十轮）我方提出的全部 3 条 P3 建议（`R10-1` 到 `R10-3`）均已**完全解决**；处理记录「第十轮复查」中未照审阅建议原写法落地的 5 处偏离（`astra-R10-01`、`astra-R10-02` 第 2 项、`astra-R10-03`、`neon-R10-1`、`neon-R10-2` 第 1 项）均权衡得当、逻辑闭环且**可接受**。第十一版围绕五条主线的收敛质量很高：
  1. **单 head 容量异常改为固定上限（> 1,000）且只改通过**：统一适用于第 3 步、第 4 步和第 5 步重新分组换上的 head，彻底脱离动态额度/共用写入/偶发重列耦合；只把旧通过改成不过（可跨多次运行逐个改，剩 50 次停），第 7 步全量改写不适用，运行成败唯一取决于是否还残留通过，消除了无旧通过但含他 PR 不过时的规则冲突；
  2. **引入可证明活性的“整个仓库的容量”**：将稳定反复发生的成本（开头核对 + 列成功实际页数 + 共用 head 每次写入 + 其余非共用非异常 head 中结果最多者 + 50）与本次剩余额度、偶发重列彻底解耦；经多组边界反例推演，不超过 `limit` 时无论处于正常分批还是列中途停下场景均可证明每次满额运行都能取得进展并最终算到每个 PR，超限时无论是否列完均报 `::error::` 并给出明确的 Owner 恢复与验证步骤（同时实事求是说明关 PR 需满 7 天才退出列表、推新提交立即见效）；
  3. **取消开头 `3 × head 数 + 50` 预估，改为按 PR 编号逐步列结果并照实写**：消除大量关闭空 suite head 下满额度在预读前直接失败的假阳性（`G-146`），诚实区分停下后前面已列 head 与最后一个 head 的收尾覆盖能力（`G-145`）；
  4. **合并前核对与 PR 模板收口**：单读与列表比对标签显式改为按名字集合比；最后复核再列运行先按首次列规则验字段（缺 R、缺写结果运行、缺 `run_attempt` 或 `run_attempt > 1` 缺 `run_started_at` 一律读失败以 1 退出），且直接读未变而再列时 R/写结果运行变化仍按 1 拒绝；指纹与运行列表的保证边界收窄到约定字段与已出现在回应中的运行；PR 模板将合并前/合并时两条移出勾选框避免改写正文破坏 `meta`；
  5. **跨文档一致性完好**：`ac-opus.md`、`hld-opus.md`、`spec-opus.md`、`lld-opus.md`、`api-opus.md`、`tdd-opus.md`、ADR 0024–0026、`docs/00-workflow/collaboration-process-opus.md`、`docs/00-workflow/agent-workflow.md`、`CONTRIBUTING.md`、`.github/pull_request_template.md`、`CHANGELOG.md`、`README.md`、`docs/README.md` 与 `tools/docs/check_workflow_docs.py` 彼此同步，里程碑建立时点统一为 Claude 领取需求时（`AC-3`、`B-42`），API 第 2 节按步分清重列范围。
- **本轮结论**：未发现新的 P0、P1 或 P2 问题；仅提出 **3 条不阻塞批准的 P3 建议**（`R11-1` 到 `R11-3`），供审阅位检查与合并前核对实现单落地时顺手收口。按结论规则，本轮结论为**批准**。

---

## 二、上一轮意见的逐条核对表

以下均直接对照 `4b5d899` 上的实际文件内容核实（不以处理记录的说法为准），编号沿用第十轮复查报告：

| 编号 | 原级别 | 上一轮问题摘要 | 复查状态 | 依据（`4b5d899` 文件:行号） |
| --- | --- | --- | --- | --- |
| R10-1 | P3 | “整个仓库的容量异常”仅限“还没列完且超过 `limit - 50`”，漏掉最后一个 head 刚好列完时 `list_cost >= limit - 50` 误将普通 head 全判单 head 容量异常的边界，以及开头 `3 × head 数 + 50 > limit` 在未开列前直接失败 | **已解决** | 单个 head 容量异常改为固定阈值“本 App 结果超过 1,000 个”，不再拿 `limit` 减列花费比较（`docs/github-native-workflow/lld-opus.md:320-321,334,357`），不会误伤普通 head；“整个仓库的容量”在列完与没列完时均按同一公式计算并在超限时输出 `::error::`（`docs/github-native-workflow/lld-opus.md:368-382`），恰好列完且剩 49 次的边界已由 `G-148` 覆盖（`docs/github-native-workflow/tdd-opus.md:170`）；开头 `3 × head 数 + 50` 预估已移除（`docs/github-native-workflow/lld-opus.md:352`，`docs/github-native-workflow/tdd-opus.md:99,165,168` G-82、G-143、G-146）。列完场景不因该项标败的偏离见第三节第 4 项判断。 |
| R10-2 | P3 | 第 6 步括号“PR 已经关了的，先重开，推完再关”与“容量异常只管要细算的 PR”作用域错位；细算前清容量异常批次的写前看 `main` 版本未在“写之前先看版本”和“共同读取”中列明 | **已解决** | 第 3 步的关闭、fork、共用 head 结果超过 1,000 个时已统一纳入容量异常并按类别给出恢复办法（`docs/github-native-workflow/lld-opus.md:320,357,360`，`docs/github-native-workflow/tdd-opus.md:172` G-150）；`docs/github-native-workflow/lld-opus.md:333`（“写之前先看版本”）、`docs/github-native-workflow/lld-opus.md:340`（“每次运行的共同读取和写”）与 `docs/github-native-workflow/lld-opus.md:359` 均已补齐“第 6 步改容量异常的 head 上的通过”写前读一次 `main`（+1 次 REST），并与 `G-134`、`G-149`、`G-150` 一致（`docs/github-native-workflow/tdd-opus.md:156,171-172`）。 |
| R10-3 | P3 | （1）重新分组换上高结果 head 触发 gate App 停止线不够缺单测；（2）单读与列表比对 `labels` 未写明忽略顺序；（3）最后复核再列运行时缺字段与缺 R 的退出码需明确为 1 | **已解决** | （1）`docs/github-native-workflow/lld-opus.md:334` 已明确换上未列 head 先列、超 1,000 按容量异常、否则重算停止线，新增 `G-149` 分别覆盖 900 结果触及停止线与 1,200 结果走容量异常（`docs/github-native-workflow/tdd-opus.md:171`）；（2）`docs/github-native-workflow/lld-opus.md:296,503`、`docs/github-native-workflow/api-opus.md:33,241`、`docs/github-native-workflow/ac-opus.md:21` 均已写明标签按名字集合比、不看顺序；（3）`docs/github-native-workflow/lld-opus.md:507`、`docs/github-native-workflow/api-opus.md:242`、`docs/github-native-workflow/ac-opus.md:21` 与新增 `M-47`（`docs/github-native-workflow/tdd-opus.md:224`）已明确最后复核再列运行先认字段，缺/多 R、缺/多写结果运行、缺 `run_attempt` 或 `run_attempt > 1` 缺 `run_started_at` 均报“不能合并：读失败”并以 1 退出。 |

---

## 三、对处理记录里几处偏离的判断

`docs/github-native-workflow/review-resolution-opus.md:520-524` 记录了第十轮修改中 5 处未照审阅建议原写法落地的偏离，逐处核对实际文件并判断如下：

1. **偏离 1（对应 `astra-R10-01`，`docs/github-native-workflow/review-resolution-opus.md:520,547`）**：单 head 层面不再修补“按额度倒扣”的动态容量公式，改为固定上限（本 App 结果超过 1,000 个即容量异常，不看额度也不看别的 head），把“稳定容量 vs 本次额度”的区分放到“整个仓库的容量”层面，并新增 `E-22` 实测开头核对是否占 gate App 额度（`docs/github-native-workflow/lld-opus.md:320-321,334,357-382`，`docs/github-native-workflow/api-opus.md:40,42-43`，`docs/github-native-workflow/tdd-opus.md:156,158-159,165-166,393` G-134、G-136、G-137、G-143、G-144、E-22）。
   - **判断**：**可接受**。
   - **理由**：彻底消除了第十版动态公式对共用 head 写入、开头核对费用和偶发重列开销的敏感性；正常 head 上仅有 1–2 个本 App 检查，1,000 的固定阈值远高于正常态，不会误伤正常 PR，同时直接覆盖了 `astra-R10-01` 的 4,897 个自身不过加共用 head 反例（`G-144`）和重列多花 1 次反例（`G-137`）。对于介于 1,001 到满额度之间的极端历史重复 head，虽诊断更保守，但作者推新提交即可立即恢复，完全符合可恢复前提；稳定容量与本次偶发开销的分离则在全仓容量层以严格可证的不等式完成。

2. **偏离 2（对应 `astra-R10-02` 第 2 项，`docs/github-native-workflow/review-resolution-opus.md:521,548`）**：在“逐步预读”和“定义仓库规模上限”两条路中选了逐步预读——去掉开头的 `3 × head 数 + 50` 预估，首 head 前只要求剩 50 次，每列一个 head 前按已列 head 的停止线检查；仓库规模问题统一交给按实际列页数计算的“整个仓库的容量”（去重纳入打开、7 天内关闭、fork、共用 head）（`docs/github-native-workflow/lld-opus.md:352-356,368-382`，`docs/github-native-workflow/tdd-opus.md:99,141,151,165,167-169` G-82、G-119、G-129、G-143、G-145–G-147）。
   - **判断**：**可接受**。
   - **理由**：直接根治了 1,651 个低页数 head 实际仅需 3,354 次却在 5,003 次预估处永久失败的问题（`G-146`）；同时因为逐步列受实时停止线保护且全仓容量在列完与没列完时均会用实际成功页数评估，真正超限的仓库仍能报出清晰的分项页数、最贵 head 和生效条件（明确关 PR 需满 7 天、推新提交马上见效，`G-147`），比硬套“每 head 3 次”更准确。

3. **偏离 3（对应 `astra-R10-03`，`docs/github-native-workflow/review-resolution-opus.md:522,549`）**：对容量异常 head 上“没有旧通过、但有别的 PR 或别的目标分支的不过”这一第三类情况选择放行：容量异常 head 仅改通过、不适用第 7 步的“全部改成这个 PR 的没算到”，其余不过保留，运行成败只看上面是否还有未改完的通过；且改通过允许跨多次运行分批完成，不必等作者推新提交就能逐步解除全仓暂停合并（`docs/github-native-workflow/lld-opus.md:357-367,392,411,523`，`docs/github-native-workflow/tdd-opus.md:156,172` G-134、G-150）。
   - **判断**：**可接受**。
   - **理由**：使三种情况（无通过、有通过且改完、有通过未改完）各对应唯一结论，彻底消除第十版的条文冲突。容量异常 head 本身不排队也不细算，保留他 PR 的 `failure` 既不会触发误通过，也不影响“运行成功则所有打开着的本仓库 PR head 上均无本次运行前遗留旧通过”的核心安全不变量（`docs/github-native-workflow/lld-opus.md:411`）；允许分批清通过也降低了作者暂时不在线时对其他 PR 的阻塞时长。

4. **偏离 4（对应 `neon-R10-1`，`docs/github-native-workflow/review-resolution-opus.md:523,537`）**：采纳了“无论是否列完都按同一式子算全仓容量并报一次 `::error::`”，但对**已经列完且全部该写的 head 都写完**的运行，不单因全仓容量超限而将运行标成失败，仅保留 `::error::`（与 `::warning::`）；没列完或有 head 写不完的照旧标成失败（`docs/github-native-workflow/lld-opus.md:377,411`，`docs/github-native-workflow/tdd-opus.md:170` G-148）。
   - **判断**：**可接受**。
   - **理由**：在 `G-148` 这类已列完且全部收尾写入成功的运行中，每个打开着的本仓库 PR 的 head 上都没有遗留旧通过，安全不变量完全成立；若某个低写入成本的 PR 在手动运行中完整算完通过，允许该次运行成功而不连坐阻断健康 PR 的合并是合理的，同时 `::error::` 和摘要里的各项明细已充分告知 Owner“不再保证每个 PR 最后都算得到”并给出恢复与核验标准。未列完或未写完时依然 fail-closed 标败，没有削弱安全边界。

5. **偏离 5（对应 `neon-R10-2` 第 1 项，`docs/github-native-workflow/review-resolution-opus.md:524,538`）**：在“第 3 步 head 也纳入容量异常”与“删掉关闭 PR 的括号说明”之间选了前者——关闭、fork、共用的 head 结果超过 1,000 个时同样只改通过，并分开写出恢复办法（`docs/github-native-workflow/lld-opus.md:320,357,360`，`docs/github-native-workflow/tdd-opus.md:172` G-150）。
   - **判断**：**可接受**。
   - **理由**：将第 3、4、5 步对超 1,000 结果 head 的处理统一为同一套规则，避免了第 3 步异常共用 head 每次运行反复消耗上千次写入（清完通过后后续运行写成本归 0，也不计入全仓容量中的共用写入项），同时保留了按类型给出的恢复指引（其中共用异常 head 的恢复表述可顺手收紧，见 `R11-1`）。

---

## 四、本轮新发现的问题

本轮未发现 P0、P1 或 P2 级问题；以下 **3 条均为不阻塞批准的 P3 建议**，可在审阅位检查与合并前核对的实现单落地时顺手收口：

### R11-1 [P3] 共用 head 触发容量异常时的恢复指引“关掉多余的 PR，或者推一个新提交”略偏乐观

- **位置**：`docs/github-native-workflow/lld-opus.md:360`、`docs/github-native-workflow/tdd-opus.md:172`（G-150）
- **问题**：
  - `docs/github-native-workflow/lld-opus.md:360` 对第 3 步容量异常 head 的恢复办法写的是：“共用的，关掉多余的 PR，或者推一个新提交。”（`G-150` 同）。
  - 对于结果数不超过 1,000 的普通共用 head，“关掉多余的 PR”确实即可恢复；但对**容量异常（> 1,000 个结果）的共用 head**，仅关掉多余的 PR 后，留下的那个打开着的 PR 的 head 仍是这个超过 1,000 个结果的旧 SHA，下一次运行依旧会因容量异常无法细算；而且刚关掉的 PR 在 7 天内仍会使该旧 SHA 留在第 3 步列表里。同理，若只给其中一个 PR 推新提交而另一个仍停在旧 SHA 上，旧 SHA 仍不会被移除。
  - 这不会导致错误放行或逻辑冲突（下一轮仍会正确按单 PR 容量异常报 `::error::` 要求推新提交），但会让照指引操作的作者/Owner 多绕一轮。
- **建议**：在实现单输出该条恢复提示及 `G-150` 断言时写得更准确：共用且容量异常的 head，除关掉多余 PR 外，留下的打开 PR 仍需推一个新提交才能恢复细算；且要让旧 head 立即不再消耗列页数，所有共用它的 PR 均需先推新提交离开该 SHA（仅关闭而不推新提交的，关满 7 天才不再列）。

### R11-2 [P3] 第 5 步重新分组换上未列 head 时，列新 head 的执行时机宜明确在“开始新一轮细算前”

- **位置**：`docs/github-native-workflow/lld-opus.md:329,334`、`docs/github-native-workflow/tdd-opus.md:171`（G-149）
- **问题**：
  - `docs/github-native-workflow/lld-opus.md:334` 把“记录里没有这个 SHA（比如重新分组以后换成了一个没列过的 head）：先列它……超过 1,000 个的，按第 6 步的容量异常处理（这个 PR 这次不细算，只改上面的通过）；不然按新的记录重算这一轮的停止线（第 6 步），够了再写，不够就停在这个 PR（第 7 步，TDD G-149）”放在“怎么写”小节中。
  - 若实现者按字面在“新一轮细算和写前复核全跑完、准备写结果时”才去列新 head H2，就会在发现 H2 属于容量异常或过不了 gate App 停止线之前白白消耗一整轮 `GITHUB_TOKEN` REST/GraphQL 请求，也与“这个 PR 这次不细算”“重算这一轮的停止线”的本意略有错位。
- **建议**：在 `review_gate.py` 实现时，一旦第 5 步写前复核发现 PR 换到了未列过的新 head H2（`docs/github-native-workflow/lld-opus.md:329` 重新分组），即刻在进入新一轮细算之前先列 H2、判定是否容量异常或重算本轮停止线，再决定是否细算与写入，并同步在 `G-149` 的调用顺序断言中验证不浪费额外 REST/GraphQL 细算请求。

### R11-3 [P3] 合并前核对可在实现与单测中补齐 R 缺 `run_attempt` 的前置校验与标签乱序正向用例

- **位置**：`docs/github-native-workflow/lld-opus.md:489,507`、`docs/github-native-workflow/api-opus.md:237,242`、`docs/github-native-workflow/tdd-opus.md:164,221,224`（G-142、M-44、M-47）
- **问题**：
  1. `docs/github-native-workflow/lld-opus.md:489,507` 与 `docs/github-native-workflow/api-opus.md:237,242` 在运行列表字段校验中写的是“**R 以外的**缺 `run_attempt`，或者 `run_attempt` 大于 1 却缺 `run_started_at`，是读失败”。由于 GitHub 文档中 `run_attempt` 对运行对象并非必选字段，若列表回应里恰好在 R 本身上缺了 `run_attempt`（为 `None`），直接拿 R 去比较 `run_attempt > 1` 或归类为“运行还在变”不如统一按读失败（退出 1）干净。
  2. `docs/github-native-workflow/lld-opus.md:296,503` 与 `docs/github-native-workflow/api-opus.md:33,241` 已明确单读与 PR 列表比对标签时按名字集合比、不看顺序，但 `G-142`（`docs/github-native-workflow/tdd-opus.md:164`）与 `M-44`（`docs/github-native-workflow/tdd-opus.md:221`）目前只测了标签集合不同和 `G-141` 里算 `meta` 时的乱序，尚未在 `G-142` / `M-44` 中顺手补一条“单读与 PR 列表标签集合相同但数组顺序不同仍通过”的正向断言。
- **建议**：在实现 `merge_check.py` 与 `review_gate.py` 时，对列表里所有运行（含 R）统一先校验 `run_attempt` 为正整数、缺失即报读失败以 1 退出，并在 `G-142`、`M-44`、`M-47` 单测中顺手加上这两项断言。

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
     chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 135
     ```
2. **脚本编译检查**：
   - 命令：`cd <review-root> && PYTHONPYCACHEPREFIX=<pycache-dir> python3 -B -m py_compile tools/docs/check_workflow_docs.py`
   - 退出码：`0`，无报错。
3. **TDD 用例计数与唯一性、跨文档引用、旧说法残留扫描与第十一版算术/活性证明核对**：
   - 使用 `python3 -B` 扫描 `docs/github-native-workflow/tdd-opus.md` 全部 **337** 条用例（`B`: 44、`C`: 9、`D`: 12、`E`: 22、`G`: 155、`M`: 47、`R`: 18、`S`: 30），较第十轮（326 条）净增 11 条（`G-144`–`G-150`、`M-46`、`M-47`、`B-42`、`E-22`），全部唯一、无重复、无删减。
   - 扫描全部 15 份核心规范、ADR、流程文档与模板中的 TDD 用例引用，缺失引用数为 **0**。
   - 扫描全部 15 份核心文档中的第十轮已淘汰表述（`三倍`、`3 ×`、`要列的 head 数`、`limit 减`、`每小时额度`、`还没列完、列现有结果`、`旧通过清得掉`、`清不掉`、`停下就一定写得完`、`都没改过`、`都看得到` 为 0 残留；`定稿时建` 与 `全量重算` 仅留存在 `ADR 0025`、`ADR 0026` 状态栏的历史修订说明中）。
   - 使用 `python3 -B` 独立复核第十一版全部新增与修订算术用例：`G-134`（`61`、`4,938`、`4,888`/`1,112`、`4,939`、`4,889`/`1,111`）、`G-135`（`4,945`、`4,944`、`1,031`）、`G-136`（`51`）、`G-137`（`11`/`12`、`1,062`）、`G-143`（`4,961`、`39`、`5,992`）、`G-144`（`2`、`51`、`106`）、`G-145`（`4,956`/`4,010`、`4,945`/`5,000`、`3,960`/`985`、`4,944`/`2,031`、`1,097`）、`G-146`（`3,300`、`3,354`）、`G-147`（`561`+`4,939`=`5,500`、`5,970`、`1,000`、`1,052`）、`G-148`（`4,950`/`50`/`49`、`5,982`）、`G-149`（`10`/`590`、`13`）、`G-150`（`16`），全部精确无误。
   - 独立对“整个仓库的容量”活性证明构造多组边界场景推演（包括多轮通过后移至队尾产生新旧通过、高 suite 数 PR、多共用 head、第 3 步满 1,000 通过关闭 head 位于队尾、第 4 步列中途停止、同一秒 `read` 并列等），验证 `startup + list_pages + shared_writes + max_other_results + 50 <= limit` 均成立且无满额度死循环。
4. **Git 范围、提交历史、差异格式与只读核对**：
   - `git rev-parse HEAD` 为 `4b5d899db8ce8b473b57707fae7a540eb7a371fc`；
   - `git rev-list --count c72450be0b9b67fbfc0ef5c8c81395285f41df61..4b5d899db8ce8b473b57707fae7a540eb7a371fc` 为 `21`，21 条 commit subject 均以 `-opus` 结尾；
   - `git diff --stat b9f29af..a73681f` 确认为 3 个文件（+1,511/−1），仅存档第十轮两份原文与 `docs/README.md:74` 链接；`git diff --stat a73681f..4b5d899` 为 12 个文件（+160/−66）；`git show 4b5d899` 确认为 `.github/pull_request_template.md` 补 1 个空行；
   - `git diff --check c72450be0b9b67fbfc0ef5c8c81395285f41df61...4b5d899db8ce8b473b57707fae7a540eb7a371fc` 退出码 `0`；
   - `git status --short` 无输出，工作区干净。

---

## 六、GitHub 可行性核对

本轮涉及的关键平台依据对照 GitHub 官方公开文档（`docs.github.com`）核对如下：

| 项目 | 核对结果 | 依据 | 是否需 GitHub 实测 |
| --- | --- | --- | --- |
| **GitHub App 安装令牌每小时基础额度、动态上限与 `x-ratelimit-resource`** | **成立（跨令牌共享需 E-22 实测）** | `docs.github.com`（*Rate limits for the REST API*）确认：非 Enterprise Cloud 组织的 GitHub App 安装令牌基础额度至少 5,000 次/小时，按仓库与用户数递增上限 12,500 次/小时，标准 REST 请求归属 `x-ratelimit-resource: core`。文档未明确同一安装分别换出的不同权限安装令牌（如只读 Metadata 读 `GET /installation/repositories` 与 Checks 写令牌）是否逐次扣除同一 `core` 计数器；契约保守按占 1 次计入全仓容量并已设 `E-22` 上线首跑实测。 | 是（已纳入 E-22） |
| **按 `app_id` 列 check suites 与按 suite 列 check runs（`per_page=100`、`filter=all`）** | **成立** | `docs.github.com`（*REST API endpoints for check suites*、*REST API endpoints for check runs*）确认：`GET /repos/{owner}/{repo}/commits/{ref}/check-suites` 支持 `app_id` 与 `per_page`（最大 100），配合 suite 下 `check-runs` 分页可准确统计该 App 在某提交上的全部结果数并计算实际页数。 | 否 |
| **Workflow runs 列表的 1,000 条截断上限与 `run_attempt` / `run_started_at` 字段** | **成立** | `docs.github.com`（*REST API endpoints for workflow runs*）确认：按过滤参数列 workflow runs 最多返回 1,000 条（契约在 `total_count >= 1000` 时保守拒合），运行对象包含 `run_attempt` 与 `run_started_at`；契约对缺字段按读失败以 1 退出并在 `E-16`/`E-17` 录真实回应校验。 | 是（已纳入 E-16、E-17） |

— Gemini（-neon），审阅方一
