审阅结论：需修改（CR）
审阅的提交：325db4eff06d5e56506289d3f61aaab1c5a3f1ea

# PR #13 第五轮独立复查报告

| 项目 | 内容 |
| --- | --- |
| 仓库 | `kurin0u0/Large-Lunch-Model` |
| 需求 | Issue #11「用 GitHub 自带的看板、原生 Review 和规则集落地协作流程」 |
| PR | #13，契约单 |
| 分支 | `docs/github-native-workflow-opus` |
| 本轮 HEAD | `325db4eff06d5e56506289d3f61aaab1c5a3f1ea` |
| 上轮 HEAD | `9c09f73aa716586d1ed008047085986e5db045e0` |
| 基线 | `origin/main`，`c72450be0b9b67fbfc0ef5c8c81395285f41df61` |
| 风险等级 | 高风险，权限 / 密钥 |
| 作者 | Claude（-opus） |
| 审阅身份 | ChatGPT（-astra），审阅方二 |
| 复查日期 | 2026-12-28 |
| 工作目录 | `<review-root>` |

## 一、总体判断

本轮修改解决了第四轮提出的多项关键问题。合并前统一执行手动重算、核对当前 `main` 和同 SHA 的其他 PR，能够消除原来依靠时间线判断新鲜度的大部分歧义。E-12 改用 `push` 生成同名检查，原稿登记增加数量和唯一性限制，看板 GraphQL 查询补齐嵌套分页，这些修改均可保留。

仍有两项 P1 问题阻塞批准。

1. **合并前核对脚本自身的可信来源没有受到约束。** `merge_check.py` 可以从正在审阅的 PR 工作区运行，同时读取环境里的 `GITHUB_TOKEN`。本轮新增的人工合并条件因此可能由待合并的代码自行判定。
2. **合并前核对仍可能接受已经发生后续重算失败的成功结果。** 当前判定只要求结果晚于指定手动运行的创建时间，没有核对随后已经结束的失败运行，也没有完整定义正在等待执行的运行状态。

此外，文件读取边界、额度耗尽、分批公平性、历史检查读取失败、合并提交的关闭关键字、探针异常收尾和设置比对的验收条件仍需修订。其中，分批公平性问题已通过进程内推演复现。

第四轮 9 条意见的复查结果为 **4 条已解决、5 条部分解决、0 条未解决**。

本轮将遗留问题和新发现的问题统一编号，共 **0 项 P0、2 项 P1、7 项 P2、1 项 P3**。第四轮遗留问题通过对应的 R5 编号继续跟踪，不重复计数。

本 PR 是契约单。实现脚本、workflow、App、Environment、Project 和规则集尚未落地，符合当前开发阶段。本次要求修改的是契约、验收条件、测试设计及相关流程说明。需要真实 GitHub 环境才能确认的行为，仍由后续实现单实测。

## 二、R4-01 到 R4-09 逐条复查

已先阅读自己的第四轮复查报告 `docs/04-reviews/github-native-workflow-rereview3-astra.md:58-501`，再阅读作者处理记录 `docs/github-native-workflow/review-resolution-opus.md:181-233`，随后对照本轮 HEAD 的实际文件逐项检查。

下文中的 `spec-opus.md`、`ac-opus.md`、`tdd-opus.md`、`hld-opus.md`、`lld-opus.md`、`api-opus.md` 均位于 `docs/github-native-workflow/`。除明确标注历史提交的内容外，文件行号均对应 `325db4e`。

| 编号 | 原级别 | 复查结果 | 实际修改与依据 |
| --- | --- | --- | --- |
| R4-01 | P1 | 部分解决 | `lld-opus.md:264-271,279,292-298,308,341-346,379-389` 已增加运行版本检查、同 SHA 候选集合、当前 `main` 版本和结果归属核对。`api-opus.md:208-222`、`tdd-opus.md:95,110-124` 补充接口和测试。接受直接比较 `main` 提交的方案。但合并前核对脚本自身的版本未受约束，后续失败运行和等待状态也没有完整纳入判定。见 R5-01、R5-02。 |
| R4-02 | P2 | 已解决 | `lld-opus.md:375-399` 统一改为手动运行、脚本核对、成功后合并，明确等待、重试、停止及交给 Owner 的条件。`tdd-opus.md:110-124,246` 增加 M-1 到 M-15 和 E-18。原来因侧栏关联没有时间线记录而无限重算的问题已消除。运行归属和后续失败的独立问题见 R5-02。 |
| R4-03 | P2 | 部分解决 | `lld-opus.md:303-304,320-326,336-366` 区分 API 上限、意外读取不全、四种特殊结果及历史作废能力。`tdd-opus.md:47,50,81,97-104` 增加对应测试。但 `changed_files == 3000` 时的意外缺失仍无明确规则，AC、HLD 对没算到的 PR 仍有无条件保证，读取历史检查失败后如何保证唯一更新也未定义。见 R5-03、R5-06。 |
| R4-04 | P2 | 部分解决 | `lld-opus.md:170-172,286-304` 已引入三份额度、预读取预算、分页成本、优先级和手动指定 PR。`tdd-opus.md:76,92-104,205` 补充多种预算场景。但现有排序可以使一张尚无结果的 PR 永远得不到计算，看板从头重算也不能保证尾部对象得到处理。限流信号和错误分类仍不完整。见 R5-04、R5-05。 |
| R4-05 | P2 | 已解决 | `lld-opus.md:438-450` 将同名检查改由指定 head 分支的 `push` 产生，先核对两个 check run 的实际 `head_sha`、App ID 和结论，再做三组对照，同名 commit status 分开记录。`tdd-opus.md:240` 和 `ac-opus.md:13` 已同步。无法建立比较前提时不上第二步，符合要求。 |
| R4-06 | P2 | 部分解决 | `lld-opus.md:452-481`、`tdd-opus.md:231,237,241,244-246` 已移除真实 PR 作者自审，固定 E-9、E-18 的初始条件，拆开并发实验并增加正常和异常收尾。不过，9.1 临时提高角色 App 的 Contents 权限以后，异常中断没有对应的权限恢复步骤。E-16、E-17 仍可进一步明确干扰运行的处理。见 R5-08、R5-10。 |
| R4-07 | P2 | 部分解决 | `lld-opus.md:266,327`、`api-opus.md:34`、`tdd-opus.md:61-64` 已覆盖 PR 内各条提交的完整 commit message。`CONTRIBUTING.md:80`、`.github/pull_request_template.md:5,58` 和 `docs/00-workflow/agent-workflow.md:65` 已同步。接受同一张单在正文和提交里同时出现也拒绝的规则。但最后生成的 merge commit 仍可能带入未核对的关闭关键字。见 R5-07。 |
| R4-08 | P3 | 已解决 | `lld-opus.md:317-322,350,379,387` 明确登记至少一行、最多三行、路径唯一、异常时整张单不适用、批准以后例外变化须重新核对。`tdd-opus.md:55,65,94,121`、`docs/00-workflow/collaboration-process-opus.md:82,137` 和 `docs/adr/0025-rulesets-board-and-milestones-opus.md:30` 已同步。 |
| R4-09 | P3 | 已解决 | `api-opus.md:91-105,117-155,157-167,190` 补齐标签 `endCursor`、后续 PR 的 Review 和独立续页查询。`lld-opus.md:170`、`tdd-opus.md:200,206` 增加第 21 个 PR 和第 51 个标签的边界场景。查询结构的内存静态核对通过。 |

## 三、本轮新发现的问题

### R5-01 [P1] 合并前核对脚本自身的可信来源没有受到约束

**位置**

- `lld-opus.md:10,183-185,255,373,379-390`
- `api-opus.md:208-215`
- `tdd-opus.md:110-124,142`
- `hld-opus.md:18-19,38-44`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:21-28,34,38`
- `docs/00-workflow/collaboration-process-opus.md:143`
- `CONTRIBUTING.md:84`
- `.github/pull_request_template.md:59`

**问题**

本轮新增的 `tools/github/merge_check.py` 已经成为第二步生效以后每次合并都要执行的核对程序。LLD 7.7 要求它输出“可以合并”才合。

API 第 5 节规定，脚本从远端 `main` 读取角色表，环境里存在 `GITHUB_TOKEN` 时就带上令牌。

这里还缺少一个更早的前提。作者实际启动的 `merge_check.py` 及其导入的模块来自哪个提交？

按照当前流程，作者通常仍然在自己的 PR 分支工作。某张高风险 PR 可以合法地修改 `tools/github/merge_check.py`，也可以修改它依赖的模块。合并前直接执行 LLD 7.7 给出的命令，运行的就可能是 PR 里的版本。

这会产生两类风险。

- 合并决定依赖待合并版本的核对逻辑。即使远端角色表来自 `main`，本地程序仍然决定是否使用它、如何解释检查结果以及返回什么退出码。
- API 第 5 节允许自动读取环境令牌。对脚本只发 GET 请求、不打印令牌的约束，只有在运行了可信版本的程序时才成立。调用方现有的令牌也可能拥有超出本次核对所需的权限。

`submit_review.py` 已有独立的干净 `main` 副本要求和 R-11 测试。新引入的核对脚本没有对应的来源约束。

**要求修改**

1. 明确作者必须从独立、干净、已确认与当前受保护 `main` 一致的副本运行 `merge_check.py`，相关模块使用同一可信版本。
2. 在启动脚本以前确认来源。不能仅依赖待执行脚本自己检查所在分支。
3. 将本地核对程序版本纳入合并前条件，发现 `main` 已更新时使用新版本重新核对。
4. 明确凭据策略。公开仓库优先允许匿名读取，需要认证时使用满足这些 GET 请求所需权限的令牌，避免默认继承高权限凭据。
5. 在 LLD、API、ADR 0026、流程文档和合并前自查中统一这一前提。

TDD 至少增加以下场景。

| 场景 | 期望 |
| --- | --- |
| 当前 PR 修改了 `merge_check.py` | 合并前仍运行可信 `main` 上的版本 |
| PR 修改核对脚本导入的共用模块 | 同样使用可信 `main` 上的模块 |
| 本地核对副本落后于当前 `main` | 停止，更新可信副本以后重新核对 |
| 核对副本存在影响运行的本地改动 | 拒绝使用这个副本 |
| 无令牌和有限权限令牌两种模式 | 核对逻辑相同，所有输出均不泄露凭据 |

本项涉及本轮新增的合并决定和令牌使用，属于权限类 P1。

### R5-02 [P1] 后续重算失败以后，旧成功结果仍可能满足合并前核对

**位置**

- `lld-opus.md:278-280,303-304,341-345,360-369,379-397`
- `api-opus.md:210-222`
- `tdd-opus.md:75,97-101,110-124`
- `ac-opus.md:21`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:36-38`

**问题**

本轮定义的成功条件包含以下几项。

- 指定的手动运行成功。
- 当前没有排队中或正在跑的 `review-gate`。
- 当前结果属于这张 PR，版本和 head 正确。
- `read` 晚于指定运行的 `created_at`。
- 没有其他打开的 PR 使用同一 SHA。

这些条件仍然无法识别后续已经发生、已经结束、又没有更新检查结果的失败运行。

#### 场景一：指定手动运行成功以后，后续运行失败

| 顺序 | 状态 |
| --- | --- |
| 1 | 作者在 `main` 上新建手动运行 R |
| 2 | R 成功，PR A 的检查为 `success`，`read > R.created_at` |
| 3 | 后续运行 F 开始，作者第一次执行核对时得到“等一下” |
| 4 | F 发现 gate App 安装权限不符合要求，缺少 Checks 写权限，无法更新 A 的旧结果，按 G-85 失败退出 |
| 5 | 作者按 7.7 第 3 步等待 F 结束，再次使用 R 的编号执行核对 |

此时 R 仍然成功，A 的旧成功结果仍属于 A，`main` 和 head 都没有变化，`read` 仍晚于 R 的创建时间，F 也已经不在队列中。

按 M-1 和现有接口清单，脚本可以输出“可以合并”。

但 G-85 要求保留下来的旧结果不能用于合并。M-6 只覆盖读取时间早于指定手动运行的情况，无法覆盖这条执行顺序。

同类问题也可能发生在后续运行读到了新的失败判定、更新 check run 时失败的情况下。

这里的失败在作者第二次执行核对以前已经结束。LLD 7.7 接受的最后一次核对与实际合并之间的时间窗口，不能解释这个场景。

#### 场景二：排队状态只查了两种

`api-opus.md:216` 仅列出：

```text
status=queued
status=in_progress
```

GitHub 的 workflow runs API 还支持 `requested`、`waiting`、`pending` 等状态。GitHub 对 concurrency 的说明明确使用 `pending` 描述同组等待执行的任务。

本设计把 `concurrency` 放在 job 上。等待中的 job 对应的 workflow run 实际返回哪一种状态，需要实测。当前接口清单没有充分依据支持“已经排除所有等待运行”的结论。

#### 场景三：接受其他运行的结果，却没有验证写入者的运行状态

`external_id` 已经记录 `run`，但是 7.7 没有要求核对这个运行的身份、版本和最终结论。

作者在处理记录中说明，允许后续同组运行写出的新结果。这个取舍可以成立，前提是能够确认实际采用的是哪一次运行，以及它满足什么条件。

另外，GitHub Re-run 保留原来的 `run_id`。只核对 `event=workflow_dispatch`、`head_branch=main` 和运行成功，不能区分新建手动运行和原运行的后续 attempt。

**要求修改**

1. 定义指定手动运行、实际写入结果的运行、期间及其后发生的其他运行之间的采信顺序。
2. 使用 `external_id.run` 验证实际写入结果的运行。若允许采用后续运行的结果，明确需要满足的 workflow、提交、完成状态和成功条件。
3. 已有更新的相关失败运行、取消运行或无法确认是否完成写回的运行时，不得仅凭更早的成功结果直接合并。允许采取保守方案，重新发起一次手动运行。
4. 明确新建运行与 Re-run 的区分，核对 `run_attempt` 或等效信息。
5. 补齐等待状态查询，或者列出相关运行后按完成状态统一过滤。记录 job 级 concurrency 下运行状态的实测结果。
6. 明确要求公开同一时间段内可能影响采信的运行记录读取不完整时拒绝合并。
7. 同步 API 第 5 节、AC-15、ADR 0026 和 M 系列测试。

建议增加以下测试。

| 场景 | 期望 |
| --- | --- |
| R 成功，F 随后写失败，R 的结果仍留在 head 上 | 不合并 |
| R 成功，F 因缺少 Checks 写权限失败 | 不合并 |
| R 成功，F 更新了当前 PR 的成功结果，但运行最终失败 | 按明确的运行采信规则处理，不能只比较时间 |
| R 成功，F 成功并写入更新、更完整的结果 | 允许按已定义的条件采用 F |
| 存在 `pending`、`waiting` 或 `requested` 的相关运行 | 不得直接报告“可以合并” |
| 提供旧 `workflow_dispatch` 的 Re-run | 识别并拒绝将它当成本次新建的手动运行 |
| 检查期间出现后续运行，等待结束后发现它失败 | 重新进入恢复流程，不能继续采用等待前的旧结果 |

**官方依据**

[REST API endpoints for workflow runs](https://docs.github.com/en/rest/actions/workflow-runs) 列出运行状态和查询条件。[Control the concurrency of workflows and jobs](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency) 说明同组任务的 pending 和替换行为。[Variables reference](https://docs.github.com/en/actions/reference/workflows-and-actions/variables) 明确 `GITHUB_RUN_ID` 在 Re-run 时保持不变，`GITHUB_RUN_ATTEMPT` 会递增。

### R5-03 [P2] 文件数量等于 3,000 时的读取缺失仍未定义，部分机器保证仍然过强

**位置**

- `lld-opus.md:279,292-304,320-326,359-366`
- `api-opus.md:29,32-35`
- `tdd-opus.md:28,47,50,95,97,100`
- `ac-opus.md:14,21`
- `hld-opus.md:28,74`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:26-27,36-37`

**问题**

本轮已经很好地区分了已知平台上限和意外读取不完整，但 PR 文件列表还有一个未覆盖的等值边界。

| `changed_files` | 实际读到 | 当前契约 |
| --- | --- | --- |
| 120 | 100 | 意外读不全，失败 |
| 2,999 | 2,998 | 意外读不全，失败 |
| 3,000 | 2,999 | 未明确覆盖 |
| 3,000 | 3,000 | 应按实际文件判断 |
| 3,001 | 3,000 | 按触及高风险路径处理 |

7.3 第 8 步和 7.4 第 2 步使用“不到 3,000”，已知上限分支使用“超过 3,000”。如果 `changed_files` 正好是 3,000，实际只读到 2,999，并且最后一次回应没有给出下一页，按现有文字无法确定结果。

同样，7.2 已读取 PR 提交总数，7.4 规定超过 250 条直接失败，但没有明确说明提交总数不超过 250、实际列表却少于声明数量时如何判定。漏掉的提交可能影响角色排除或关闭关键字检查。

还有两处保证需要收窄。

- `ac-opus.md:21` 和 `hld-opus.md:28` 仍写着没算到的 PR 不留通过。`lld-opus.md:303,365` 明确承认预算不足、取消和超时会留下旧通过。
- `lld-opus.md:360` 和 ADR 0026 第 36 行承诺写入的时候 `main` 仍是这一版程序。当前流程使用单独的读取请求和 Checks 写入请求，无法保证两者之间 `main` 没有发生变化。7.3 对非完整判定结果的写前版本复核也缺少统一要求。

**要求修改**

1. 对 `changed_files <= 3000` 的情况要求实际读取数量与声明数量一致。数量不足或矛盾时直接判读失败。
2. 对 `changed_files > 3000` 明确允许忽略哪一种由平台上限造成的缺失，其他接口错误继续按失败处理。
3. 对提交总数不超过 250 的情况增加声明数量和实际读取数量的一致性检查。
4. AC-15 和 HLD 将作废能力限定在 LLD 7.6 已列出的执行条件内，并明确无法写回时以运行失败及合并前拒绝采信作为恢复措施。
5. 将版本保证限定为写前最后一次成功复核时版本一致。明确 `shared`、`void`、`pending` 和 `error` 等提前写入路径的版本检查要求。

增加 G-37、G-52 的等值边界，以及提交总数 250、实际只读到 249 的 fixture。

**官方依据**

[List pull requests files](https://docs.github.com/en/rest/pulls/pulls#list-pull-requests-files) 规定 PR 文件列表最多返回 3,000 个文件。[List commits on a pull request](https://docs.github.com/en/rest/pulls/pulls#list-commits-on-a-pull-request) 规定最多返回 250 条提交。

### R5-04 [P2] 分批调度存在可复现的 starvation，看板恢复承诺也无法由现有算法保证

**位置**

- `lld-opus.md:144-146,170-172,286-291,299-304`
- `api-opus.md:190-194`
- `tdd-opus.md:76,92-93,96-98,205`
- `ac-opus.md:8,21`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:27,39`

**问题**

#### 1. `state=pending` 与无结果 PR 同档、按编号排序，会形成固定循环

7.3 第 4 步把没有结果和 `state=pending` 的 PR 放在同一档，按 PR 编号从小到大排列。

第 7 步把这一轮没算到而原来通过的 PR 改为 `pending`。

构造三张 PR，编号依次为 1、2、3，初始都没有结果。它们只要得到计算就能通过，每次运行只够细算其中一张，gate App 的写入额度足够，不指定优先 PR。

按当前规则执行如下。

| 运行 | 优先计算 | PR 1 | PR 2 | PR 3 |
| --- | --- | --- | --- | --- |
| 初始 | — | 无结果 | 无结果 | 无结果 |
| 第 1 次 | 1 | success | 无结果 | 无结果 |
| 第 2 次 | 2 | pending | success | 无结果 |
| 第 3 次 | 1 | success | pending | 无结果 |
| 第 4 次 | 2 | pending | success | 无结果 |
| 第 5 次 | 1 | success | pending | 无结果 |
| 第 6 次 | 2 | pending | success | 无结果 |

本轮已在进程内按该规则连续推演八次。实际选择顺序如下。

```text
[1, 2, 1, 2, 1, 2, 1, 2]
```

第三张 PR 从未得到计算。即使没有新 PR，也会发生这种情况。

G-73 采用三张 PR、额度够算两张的组合，恰好没有暴露这个问题。

#### 2. 预算估算没有覆盖单个对象无法完成的情况

7.3 第 6 步先按一页 Review 估算，候选原稿提交的文件也可能继续分页。三轮预算因此仍是估算值。

当一个 PR 有大量候选提交、文件或 Review，且每次运行都在这个对象上耗尽额度时，当前停止规则又禁止跳过它继续处理后面的对象。没有明确规定连续多次发生这种情况以后如何恢复。

#### 3. 看板从头重算不能保证下一次就处理完

`lld-opus.md:171` 明确不保存进度，并承诺未移动的卡最晚在额度恢复后的第一次运行补上。

按照 API 文档自己的成本估算，首个查询每页 50 张 Issue，约 11 点。每小时 1,000 点，要给 gate 留下约 200 点。

即使忽略子连接续页、额外请求和其他工作流的消耗，80 页也约需 880 点，已经超过预留后的 800 点预算。

当一轮完整读取本身就超过可用预算时，每次都从第一页开始，尾部对象仍会重复遗漏。嵌套分页会让这个问题更早出现。

**要求修改**

1. 将从未完成计算的 PR 与已有成功结果转成的 `pending` 区分开，或者使用可证明取得进展的轮转、最早成功计算时间等排序方案。
2. 明确 `pending` 保留的旧读取时间在排序中的用途，避免固定的小编号反复压过长期没有结果的对象。
3. 为单个 PR 连续耗尽预算定义处置方式，允许明确要求拆单、记录持续失败并交给 Owner，或者采用其他有界恢复方案。
4. 看板增加可验证的续算机制，或者给出完整扫描的容量前提，超出前提时明确告警和人工恢复方式。删除无条件的最晚恢复承诺。
5. 区分初始估算和实际最坏用量，明确额外分页时怎样继续执行停止条件。

TDD 增加三张 PR 每轮只够算一张、持续进入新 PR、同一 PR 连续两次耗尽额度、看板全量扫描超过单轮预算的测试。

本项延续 R4-04。手动指定 PR 可以临时恢复个别对象，仍需要修正自动调度的进展保证。

### R5-05 [P2] REST 和 GraphQL 限流的错误分类不完整

**位置**

- `lld-opus.md:171,299-304,326`
- `api-opus.md:5,28,46,67-71,194`
- `tdd-opus.md:44,92,97-104,205`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:39`

**问题**

本轮增加了三个独立额度及停止条件，但限流判定仍主要依赖 `403`、`429` 和 `retry-after`。

GitHub 官方文档支持的行为比当前分支更多。

| 情况 | 当前契约的不足 |
| --- | --- |
| REST primary rate limit | 应结合剩余额度和重置时间判断 |
| REST secondary rate limit，没有 `retry-after` | G-84 只覆盖携带该 header 的情况 |
| REST 权限不足 | 单独依据 `403` 可能误判为额度不足 |
| GraphQL primary rate limit | 可以返回 HTTP 200、错误信息及剩余额度 0 |
| GraphQL secondary rate limit | 可以返回 HTTP 200 或 403，未必带 `retry-after` |
| GraphQL 普通字段错误 | 需要与限流错误区分，继续按输入读取不完整处理 |

尤其是 GraphQL 限流返回 HTTP 200 时，按 API 第 2 节及 G-34 会被当成普通读取失败，写入 `state=error`。按 G-88 的意图，额度不足应该停止细算并走未计算分支。这两种结果尚未统一。

对于没有 `retry-after` 的 secondary rate limit，如果继续为后面的 PR 发送相同类型请求，也可能加重限流。

**要求修改**

1. 分别定义 REST 和 GraphQL 的 primary、secondary rate limit、权限错误和普通接口错误的识别条件。
2. 结合响应正文、`x-ratelimit-remaining`、`x-ratelimit-reset` 和存在时的 `retry-after` 判断。
3. 明确 secondary rate limit 没有 `retry-after` 时也停止相关请求，恢复时遵守 GitHub 的退避要求。
4. 明确看板和 gate 共用额度时的处理，避免把所有 GraphQL `errors` 都解释成单张 PR 数据异常。
5. 为同一错误同时满足普通读取失败和限流条件的情况规定优先级。

增加无 `retry-after` 的限流、GraphQL HTTP 200 限流、普通权限拒绝、GraphQL 部分数据加错误的 fixture。

**官方依据**

- [Rate limits for the REST API](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 说明 primary 和 secondary rate limit 的返回条件及退避要求。
- [Rate limits and query limits for the GraphQL API](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api) 明确 GraphQL 限流可能返回 HTTP 200。
- [Troubleshooting the REST API](https://docs.github.com/en/rest/using-the-rest-api/troubleshooting-the-rest-api) 区分权限不足和限流错误。

### R5-06 [P2] 读取已有 check run 失败以后，无法按现有契约保证唯一更新

**位置**

- `lld-opus.md:256,285-291,303-304,338-353`
- `api-opus.md:41-42,219`
- `tdd-opus.md:36,75,85,98,110-119`

**问题**

7.1 要求每个 head 上只保留一个 gate App 的 `review-gate`。已有检查时更新，确认没有时才创建。

本轮 G-83 规定，读取本仓库打开 PR 的现有检查失败时，把它排在第二档优先计算。

这里还缺少从“计算完成”到“写入结果”的操作规则。

例如：

1. head H 上已经有 gate App 的 `review-gate`，编号为 X。
2. 读取 H 上已有检查的请求失败。
3. 本轮仍然优先细算这张 PR，得到失败结论。
4. 现有接口需要 check run ID 才能执行 PATCH，但本次没有取得 X。

直接 POST 会产生重复检查。直接跳过则旧成功可能继续保留。如果再次读取，需要定义重试条件、预算以及再次失败后的运行状态。

另一个相关场景是一次 POST 已经在服务端成功，但客户端没有收到成功回应。恢复时同样需要重新确认已有结果，避免重复创建。

`merge_check.py` 还没有明确规定查到多个同名、同来源 check run 时如何选择。这个问题不能由 `external_id` 的格式单独解决。

**要求修改**

- 读取已有结果失败时，允许继续计算，但在写入前必须重新确认已有检查的身份。
- 只有成功、完整地确认不存在时才能新建。
- 无法可靠确定更新目标时停止该 SHA 的写入，把运行标成失败，保留可审计的原因。
- 明确多个同名、同来源检查的处理，不能任取一个成功结果用于合并。
- 为不确定写入结果建立重新读取和恢复规则。
- 统一 gate 程序和合并前核对脚本的检查选择逻辑。

TDD 补充 G-83 后续写入、重复 check run、POST 回应丢失、多个同名结果结论不同等情况。

GitHub 的 [REST API endpoints for check runs](https://docs.github.com/en/rest/checks/runs) 提供创建、按 ID 更新和按 ref 列表查询。现有 API 足以设计上述处理，具体的 required check 采信行为仍需实测。

### R5-07 [P2] 最后生成的 merge commit 仍可能关闭未经核对的 Issue

**位置**

- `lld-opus.md:234,266,316,327,390`
- `api-opus.md:34`
- `tdd-opus.md:61-64`
- `spec-opus.md:18`
- `ac-opus.md:14`
- `docs/adr/0025-rulesets-board-and-milestones-opus.md:17,20`
- `CONTRIBUTING.md:80,84`
- `.github/pull_request_template.md:5,58-59`
- `docs/00-workflow/collaboration-process-opus.md:136,143`

**问题**

R4-07 的主要问题已经解决。gate 现在读取 PR 中的完整 commit message，并拒绝关闭关键字。

但本仓库强制使用 Create a merge commit。这个最终的 merge commit 在 gate 检查 PR 提交列表时尚未生成。

GitHub 支持配置 merge commit 的默认信息，包括使用 PR 标题，或者使用 PR 标题和描述。执行合并的人还可以编辑最终 commit message。

因此存在以下场景。

| 顺序 | 状态 |
| --- | --- |
| 1 | 普通风险 PR 的各条提交都没有关闭关键字 |
| 2 | PR 正文只关联普通风险派活单，或者没有派活单 |
| 3 | PR 标题带有另一个 Issue 的关闭关键字，标题仍符合模型后缀规则 |
| 4 | gate 只从标题识别角色，原有提交信息检查通过 |
| 5 | 最终 merge commit 的默认信息带入该标题，或者合并时手工增加了关闭关键字 |
| 6 | 合并提交进入 `main`，产生额外的 Issue 关闭关系 |

即使遵守 `CONTRIBUTING.md:84` 对合并标题后缀的要求，也没有检查合并提交正文。

这会使 AC-8 和 ADR 0025 中“合并时会关掉哪张单，只以 PR 正文和侧栏的关联为准”的承诺超出 gate 能够验证的范围。

**要求修改**

1. 将 PR 标题包含关闭指令的情况纳入检测或明确的人工检查。
2. 在合并前步骤增加最终 merge commit 标题和正文的核对，明确禁止额外的关闭指令。
3. 明确 GitHub 自动生成的 merge commit message 如何处理。如果允许带入 PR 描述中的关闭关键字，应保证对应单据已经纳入本次风险核对。
4. 更新 PR 模板、CONTRIBUTING、LLD、AC-8 和 ADR 0025，区分 gate 能检查的已有提交与执行合并时才生成的提交。
5. 增加 PR 标题带关闭关键字、默认 merge message 带入标题和描述、合并前手工编辑正文的测试设计。

本项可以采用明确的人工核对作为解决方案，无须为此在契约单增加实际合并程序。

**官方依据**

[Configuring commit merging for pull requests](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/configuring-commit-merging-for-pull-requests) 说明默认 merge commit message 的可选格式。[Merging a pull request](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/merging-a-pull-request) 允许合并时填写或接受默认提交信息。[Linking a pull request to an issue](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue) 说明 commit message 中的关闭关键字可以在提交合入默认分支时关闭 Issue。

### R5-08 [P2] 探针异常收尾没有恢复临时提高的 App 权限

**位置**

- `lld-opus.md:31-32,415,419-434,472-481`
- `tdd-opus.md:229,236`
- `ac-opus.md:10-11`
- `hld-opus.md:37-39`
- `docs/adr/0024-role-github-apps-and-native-review-opus.md:15-18,31`

**问题**

9.1 在 Contents 只读的批准不计入原生批准数时，要求 Owner 临时把 neon App 的 Contents 改成读写，并在安装页接受权限变化。

正常完成以后，9.1 的决策表规定读写也不算数时改回只读。这个路径明确。

但假如权限提高以后，发生以下任意情况：

- 撤销探针批准失败。
- 第二次提交 Review 失败。
- 查询合并状态连续超时。
- Owner 操作中断，尚未取得批准计数结果。

按第 9 节开头的要求，这些情况应进入 9.5 收尾。

目前 9.5 要求恢复 gate、取消探针运行、关闭 PR、删除分支和临时规则集、重算真实 PR、保存结果。没有要求核对和恢复临时变更的角色 App 权限。

此外，第一次探针安排在 Review 脚本单合并以后，审阅位检查单可能尚未合并。此时 9.5 第 1、5 步要求启用并运行 `review-gate`，可能根本没有对应 workflow。

权限变化涉及长期存在的 App installation。提交 Review 的短期令牌不申请 Contents 写，可以降低正常调用的权限，却不能代替恢复安装本身的权限。

**要求修改**

1. 开始探针前记录角色 App 的申请权限和 installation 实际权限。
2. 临时提高 Contents 权限后，尚未取得完整、可确认的决策结果就中断时，恢复到探针前的权限。
3. 若决定保留提高后的权限，明确要求具备 9.1 决策表对应的实测依据，并记录 Owner 的确认。
4. 收尾时通过 App 设置和 `--check` 等方式再次验证实际安装权限。
5. 9.5 依据探针所处阶段执行清理。尚未创建的 workflow 和尚未导入的临时规则集应允许明确跳过。
6. 增加临时提权后异常中断、权限恢复失败、第一次探针时 gate 尚不存在的 TDD 场景。

这项修订不改变原来的 A/B 决策表，只补充异常恢复和最小权限要求。

### R5-09 [P2] 设置比对的退出码与 AC-6、E-2 的验收条件冲突

**位置**

- `lld-opus.md:405-411`
- `api-opus.md:198-206`
- `tdd-opus.md:153-165,230`
- `ac-opus.md:10,12,16`

**问题**

本轮对私有 App 的读取限制进行了合理修正。`GET /apps/{slug}` 或 Bot 用户接口读不到时，设置比对脚本报告“无法验证”，并以 2 退出。

但设置验收仍同时给出以下要求。

| 条款 | 要求 |
| --- | --- |
| LLD 第 8 节 | 有项目无法验证时退出码为 2 |
| S-13 | 私有 App 读不到时退出码为 2 |
| E-2 | 比对脚本以 0 退出，同时允许私有 App 读不到并按 S-13 处理 |
| AC-6 | 用 Owner 令牌跑 `check_settings.py` 以 0 退出 |
| AC-4 | App ID 在设置脚本读不到时可以由角色 App 的 JWT 核对和 gate App 的运行检查覆盖 |

假设规则集、标签、仓库设置和绕过名单都符合预期，只有四个私有 App 的信息无法由设置脚本取得。按脚本契约应该退出 2，按 AC-6 和 E-2 又要求退出 0。

现有文字没有说明如何将这次检查判定为验收通过。

另一个需要统一的情况是同一次运行中既有实际差异，又有无法验证的项目。退出码 1 和 2 没有规定优先级。

**要求修改**

选择一种明确的验收方式即可。

- 为规则集和仓库设置提供独立检查范围，使 AC-6 要求该范围退出 0。完整检查仍可以因为私有 App 项目无法验证而退出 2。
- 或者保留完整检查，明确允许哪些指定项目退出 2，并要求具备替代核对证据。规则集生效范围、来源绑定、绕过名单等关键项目不能因这条例外直接被视为通过。

同时定义存在真实差异和无法验证项目时的退出码优先级，建议保留全部诊断并优先报告真实差异。

TDD 增加以下组合。

1. 所有项目一致。
2. 只有私有 App 无法验证，替代核对通过。
3. 私有 App 无法验证，规则集另有真实差异。
4. 绕过名单无法验证。
5. App 编号实际不一致。
6. 私有 App 信息可读，但 Bot 身份信息不可读。

AC-4、AC-6、AC-10 和 E-2 应当能对同一组回应给出一致的验收结论。

### R5-10 [P3] 建议补充并发探针受到其他真实运行干扰时的判定规则

**位置**

- `lld-opus.md:309,365-368,465-469`
- `tdd-opus.md:244-245`

**问题**

E-16、E-17 本轮已改为独立的 `push` 探针分支，不再依赖探针 PR 事件，配置和操作顺序明显改善。

目前要求避开定时任务，并规定 `schedule` 触发的运行不计入结果。但定时运行、真实 PR 的 relay、派活单的 `issues` 事件或其他人的手动运行，仍可能实际参与同一 concurrency group 的调度。

事后不统计某个运行，并不能撤销它对 pending 替换造成的影响。

**建议**

- 在实验记录中区分发起请求、进入队列、开始运行、被取消和结束的时间。
- 每组测试先确认预期 holder 已经实际占组，目标运行已经进入预期的等待或执行状态。
- 如果出现无法排除的其他相关运行，或者目标运行在取消请求到达前已经结束，本组记为“无法判定”，重新执行。
- E-17 记录被跳过的 job 状态及其对应的 workflow run 状态，作为 R5-02 等待状态查询的实测依据。
- 分别记录正常完成和提前中断的清理结果。

本项属于提升实验可判定性的建议，不单独阻塞批准。

## 四、实际执行的检查

### 4.1 Git 范围和工作区核对

工作目录为 `<review-root>`。

执行了以下只读命令，并在 Python 进程内读取两组完整的 `git diff`，逐个解析 diff hunk，核对新增行和上下文与当前工作区文件一致。

```sh
git rev-parse HEAD origin/main
git merge-base origin/main HEAD
git --no-optional-locks status --short --branch
git log --format='%h %s' origin/main..HEAD

git diff --stat 9c09f73..aafef63
git diff --stat aafef63..325db4e

git diff --stat 9c09f73aa716586d1ed008047085986e5db045e0..325db4eff06d5e56506289d3f61aaab1c5a3f1ea
git diff --stat c72450be0b9b67fbfc0ef5c8c81395285f41df61...325db4eff06d5e56506289d3f61aaab1c5a3f1ea

git diff 9c09f73aa716586d1ed008047085986e5db045e0..325db4eff06d5e56506289d3f61aaab1c5a3f1ea
git diff c72450be0b9b67fbfc0ef5c8c81395285f41df61...325db4eff06d5e56506289d3f61aaab1c5a3f1ea

git diff --check 9c09f73aa716586d1ed008047085986e5db045e0..325db4eff06d5e56506289d3f61aaab1c5a3f1ea
git diff --check c72450be0b9b67fbfc0ef5c8c81395285f41df61...325db4eff06d5e56506289d3f61aaab1c5a3f1ea
```

| 检查 | 实际结果 |
| --- | --- |
| HEAD | `325db4eff06d5e56506289d3f61aaab1c5a3f1ea`，与指定值一致 |
| `origin/main` | `c72450be0b9b67fbfc0ef5c8c81395285f41df61`，与指定值一致 |
| merge base | 与指定基线一致 |
| `9c09f73..aafef63` | 3 个文件，新增 835 行，删除 1 行 |
| `aafef63..325db4e` | 15 个文件，新增 304 行，删除 111 行 |
| 本轮完整增量 | 2 个提交，18 个文件，新增 1,139 行，删除 112 行 |
| 整个 PR | 8 个提交，29 个文件，新增 4,481 行，删除 37 行 |
| 两组完整 diff 的进程内逐行核对 | 通过，统计值与 Git 输出一致 |
| 两次 `git diff --check` | 退出码均为 0，无差异格式错误 |
| 工作区 | 检查前后均为 `## HEAD (no branch)`，无文件变更 |

提交历史如下。

```text
325db4e docs: recompute before every merge and bound the gate's budgets-opus
aafef63 docs: store the round-four reviews of PR 13-opus
9c09f73 docs: tie gate results to their PR and add a merge-time check-opus
db44880 docs: store the round-three reviews of PR 13-opus
33c774c docs: recompute the review gate from live state on every run-opus
b8f0d14 docs: store the round-two reviews of PR 13-opus
8747d52 docs: address both PR 13 reviews and keep credentials on main-opus
2dc253d docs: carry the workflow on GitHub issues, reviews and rulesets-opus
```

八条 commit subject 均符合 `-opus` 后缀要求。

复查时分别阅读了节点契约、ADR、流程文件、PR 模板、变更记录和文档检查脚本，并对照本轮差异检查被替换的旧规则。报告中的文件行号均使用 `grep -n` 或 `sed -n` 核对。

Git 启动时出现只读沙箱阻止创建系统缓存的警告。相关 Git 命令正常完成，未影响提交、差异及工作区状态的核对。

### 4.2 指定文档检查

工作目录为 `<review-root>`。

执行命令：

```sh
python3 -B tools/docs/check_workflow_docs.py
```

退出码为 `0`。

完整输出如下，包含原始 warning。

```text
links: ok
  warning: found only from the repository root, broken on GitHub: docs/04-reviews/github-native-workflow-rereview-neon.md -> docs/adr/0026-credentials-only-in-reviewed-main-opus.md
flow chart in prose: ok
flow chart in diagrams: ok
retired rules: ok
templates: ok
chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 123
```

**文档检查通过，包含 1 条非阻塞 warning。**

这条 warning 来自历史审阅存档中的仓库根目录相对链接。检查脚本按已经约定的审阅存档 fallback 找到目标，并提示 GitHub 页面上的原始链接无法正常解析。

该行为与 `tools/docs/check_workflow_docs.py:264-326,500-514` 和 `tdd-opus.md:216-221` 一致。本轮不要求修改历史审阅原文。

### 4.3 文档检查脚本的内存回归

使用 `python3 -B -c` 和 `runpy.run_path` 加载 `tools/docs/check_workflow_docs.py`，通过 `unittest.mock.patch` 在进程内临时提供合成文本。没有创建测试文件，没有修改被检查的文档。

进程退出码为 `0`。

本轮脚本实际新增的是 `tools/docs/check_workflow_docs.py:155-159` 的四条旧说法：

```text
读取时间晚于 PR 和派活单的最后一次改动
读取时间晚于本 PR 和派活单的最后一次改动
拿不准就对 `main` 手动运行
拿不准就在 Actions 页对 `main` 手动运行
```

在 `tools/docs/check_workflow_docs.py:41-47,366-372` 所覆盖的五份规则文件和 PR 模板上，分别注入这四条旧说法，共 24 组测试。

| 检查 | 结果 |
| --- | --- |
| 四条旧说法分别出现在五份规则文件中 | 20 组均正确报错 |
| 四条旧说法分别出现在 PR 模板中 | 4 组均正确报错 |
| 审阅存档中的有效仓库根目录相对链接 | 通过，输出 warning |
| 审阅存档中的 `./CONTRIBUTING.md` | `missing file` |
| 审阅存档中的 `../CONTRIBUTING.md` | `missing file` |
| 仓库根目录绝对形式的 `/README.md` | 通过，无 warning |
| 编码后逃出仓库的链接 | `outside repository` |
| 普通节点文档使用仅根目录 fallback 才能找到的链接 | `missing file` |
| 审阅存档 fallback 找到文件但锚点不存在 | `missing anchor`，同时保留 warning |

四条新增旧说法的检测范围和现有链接处理均符合预期。未发现本轮脚本修改引入的阻塞问题。

### 4.4 规则集及 GraphQL 查询静态核对

同样使用 `python3 -B -c`，在进程内解析文档中的 JSON 和 GraphQL 文本。

| 核对项 | 结果 |
| --- | --- |
| LLD 第 6 节 JSON | `json.loads` 解析成功 |
| 合并方式 | `allowed_merge_methods` 为 `["merge"]` |
| CI contexts | 六项与 `.github/workflows/ci.yml` 实际 job name 完全一致，顺序一致 |
| API 文档 GraphQL 查询 | 共 6 段，包含 gate 查询和看板的 5 个查询 |
| 看板第一页 Issue 标签 | 已包含 `hasNextPage` 和 `endCursor` |
| 看板首次关联 PR 查询 | 已包含 Review 和 `startCursor` |
| 看板后续关联 PR 查询 | 已包含 Review 和 `startCursor` |
| 更早的 Review 查询 | 已包含 `before` 和 `startCursor` |
| 标签续页查询 | 已包含 `after`、`hasNextPage` 和 `endCursor` |

CI 的六个实际 context 为：

```text
repo-hygiene
enrichment-unit-tests
mysql-migrations
ai-service
business-api-verify
web
```

对应配置见 `lld-opus.md:198-230` 及 `.github/workflows/ci.yml:18-19,126-127,172-173,291-292,311-312,333-334`。

上述检查验证了文档里的 JSON 可解析性、CI 名称及 GraphQL 查询的必要字段结构。没有连接 GitHub GraphQL schema 执行查询，也没有验证实际返回值。

### 4.5 分批调度和看板预算的内存推演

根据 `lld-opus.md:286-291,299-304` 实施最小状态推演。设定每轮只能细算一张 PR，三张 PR 都满足批准要求，历史结果读取和 gate App 写入均正常。

进程实际输出中的相关部分如下。

```text
one per run [1, 2, 1, 2, 1, 2, 1, 2] {1: 'pending', 2: 'success', 3: 'none'}
board 80 pages, approx. cost 880 budget before reserve 800
```

第一项复现了 R5-04 的固定循环。第二项采用 API 第 3 节给出的约 11 点每页进行预算比较。

这两项属于对契约所述算法的静态推演。没有运行尚未实现的 `review_gate.py` 或 `board_sync.py`，也没有测量 GitHub 的真实查询成本。

### 4.6 未执行的操作

- 未修改、新建或删除工作区文件。
- 未切换提交，未执行 commit、stash、reset、clean 或 push。
- 未使用凭据，未登录 GitHub。
- 未调用 GitHub 仓库 API、GraphQL API 或任何写入接口。
- 未提交 Review 或评论，未修改 PR。
- 未创建、编辑、启用或停用 App、Environment、Project、规则集及 workflow。
- 未执行真实探针。
- 未获取或参考另一位审阅方的第五轮报告。
- 所有实际执行的 Python 命令均使用 `-B`。

## 五、GitHub 可行性核对

外部核对仅使用 `docs.github.com` 的公开官方文档。以下结论区分公开接口能够确认的行为和本仓库仍需实测的行为。

| 核对项 | 本轮判断 | 官方依据或后续验证条件 |
| --- | --- | --- |
| 按 App ID 和名称读取 check run | 支持 | [REST API endpoints for check runs](https://docs.github.com/en/rest/checks/runs) 支持 `app_id`、`check_name`、分页和 `filter` |
| 更新已有 check run | 支持 | [Update a check run](https://docs.github.com/en/rest/checks/runs#update-a-check-run) 支持更新 conclusion、`external_id` 和 output |
| `external_id` 长度 | 本轮表述正确 | 官方文档没有在该字段说明中给出 255 字符限制，LLD 将其定义为程序自己的上限，合理 |
| `output.summary` | 支持 | [Checks API](https://docs.github.com/en/rest/checks/runs) 给出的上限为 65,535 个字符 |
| 指定 required check 来源 | 配置方向正确 | [Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) 明确 App 的安装权限、近期检查及已有 required check 等条件 |
| 同名检查的实际 SHA | 本轮探针设计可以保留 | [Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request) 说明 `pull_request` 的 merge ref 语义，改用 `push` 并核对实际 `head_sha` 合理 |
| head 与 test merge commit 的采信 | 必须实测 | [Troubleshooting required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks) 说明存在 test merge commit 检查时的采信条件，保留 E-3、E-12 和回退措施 |
| Workflow run 的等待状态 | 需要修订查询契约并实测 | [Workflow runs API](https://docs.github.com/en/rest/actions/workflow-runs) 支持 `queued`、`in_progress` 之外的等待状态，见 R5-02 |
| Re-run 的运行编号 | 不能单独用于识别新建运行 | [Variables reference](https://docs.github.com/en/actions/reference/workflows-and-actions/variables) 说明 `run_id` 保留、`run_attempt` 递增 |
| 跨 workflow concurrency | 风险判断正确 | [Control workflow concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency) 说明 pending 替换及并发组行为，保留 E-16、E-17 |
| REST 额度和次级限流 | 三份预算的方向正确，错误处理需修订 | [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)，见 R5-05 |
| GraphQL 额度和次级限流 | 数值方向正确，HTTP 200 限流未覆盖 | [GraphQL rate limits](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api)，见 R5-04、R5-05 |
| PR 文件和提交数量上限 | 上限正确，等值边界仍需补齐 | [REST API endpoints for pull requests](https://docs.github.com/en/rest/pulls/pulls)，见 R5-03 |
| PR 正文和侧栏关联 Issue | 查询方向正确 | [GraphQL Pull requests](https://docs.github.com/en/graphql/reference/pulls)、[GraphQL Issues](https://docs.github.com/en/graphql/reference/issues)，仍保留 E-13、E-18 实测 |
| commit message 自动关闭 Issue | 既有提交检查可以保留 | [Linking a pull request to an issue](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue)，最终 merge commit 还需补充 R5-07 |
| App 批准是否满足原生批准数 | 必须实测 | 保留 9.1 的权限决策表，增加异常恢复 |
| 情况 B 的 conversation resolution | 必须实测 | 保留要求不生效时不上第二步的处理 |
| 私有 App 信息读取 | 必须实测 | 允许无法读取时使用独立 JWT 核对，修订 R5-09 的退出码和验收条件 |
| 同 SHA 跨 PR 的历史结果采信 | 必须实测 | 保留 E-15，同时补齐后续失败和重复结果测试 |
| Environment 对各触发方式的限制 | 必须实测 | 保留 E-8 使用占位值的负向验证，真实密钥放入前确认限制生效 |

### 合并前的关闭条件

| 编号 | 级别 | 需要完成的契约修订 |
| --- | --- | --- |
| R5-01 | P1 | 明确从可信、干净、当前 `main` 运行合并前核对脚本及依赖，限定凭据使用 |
| R5-02 | P1 | 补齐结果写入者、后续失败运行、等待状态和 Re-run 的采信规则 |
| R5-03 | P2 | 补齐 3,000 文件等值边界和提交数量核对，统一机器保证及实际能力 |
| R5-04 | P2 | 修正可复现的分批 starvation，明确看板和超大 PR 的恢复策略 |
| R5-05 | P2 | 统一 REST、GraphQL 限流、权限错误、普通读取失败的分类及退避处理 |
| R5-06 | P2 | 明确历史检查读取失败、写入结果不确定和重复 check run 的恢复规则 |
| R5-07 | P2 | 补齐最终 merge commit 的关闭关键字核对和能力边界 |
| R5-08 | P2 | 补齐临时提高 App 权限后异常中断的恢复，以及分阶段探针清理 |
| R5-09 | P2 | 统一设置检查退出码、无法验证项目和 AC-6、E-2 的验收条件 |
| R5-10 | P3 | 建议补充并发实验受到其他运行干扰时的判定和重试条件，不阻塞批准 |

本轮文档检查通过。统一手动重算、同 SHA 核对、来源绑定探针、原稿登记限制、看板嵌套分页和文档脚本的修改均可保留。

当前仍有 2 项 P1 和 7 项 P2 契约问题未闭环，维持需修改（CR）。完成上述九项阻塞修订并同步受影响的节点文档、ADR、合并前检查说明及测试设计后，可以再次送审。真实 GitHub 行为按后续实现单的高风险双审阅流程验证。

— ChatGPT（-astra），审阅方二