审阅结论：需修改（CR）
审阅的提交：d4edc0b758f98cfccc10f49a5e22a2389dedfc8c

# PR #13 第六轮独立复查报告

| 项目 | 内容 |
| --- | --- |
| 仓库 | `kurin0u0/Large-Lunch-Model` |
| 需求 | Issue #11「用 GitHub 自带的看板、原生 Review 和规则集落地协作流程」 |
| PR | #13，契约单 |
| 分支 | `docs/github-native-workflow-opus` |
| 本轮 HEAD | `d4edc0b758f98cfccc10f49a5e22a2389dedfc8c` |
| 上轮 HEAD | `325db4eff06d5e56506289d3f61aaab1c5a3f1ea` |
| 基线 | `origin/main`，`c72450be0b9b67fbfc0ef5c8c81395285f41df61` |
| 风险等级 | 高风险，权限 / 密钥 |
| 作者 | Claude（-opus） |
| 审阅身份 | ChatGPT（-astra），审阅方二 |
| 复查日期 | 2026-12-28 |
| 工作目录 | `<review-root>` |

## 一、总体判断

第六版已经解决了第五轮提出的多项实质问题。可信副本的启动前核对、文件和提交数量的等值边界、PR 标题和合并提交的关闭关键字、临时提高 App 权限后的恢复，以及并发探针的干扰判定，都有了可以执行的规则。

第五轮复查发现的三张 PR 分批调度问题也已修复。本轮用相同条件重新推演，计算顺序从原来的 `[1, 2, 1, 2, …]` 变成了 `[1, 2, 3, 1, 2, 3, …]`。

仍有两项 P1 问题阻塞批准。

1. **合并前核对用 workflow run 的创建时间判断执行先后，仍可能采信后续实际执行失败以前的旧成功结果。** GitHub 的 job 级 concurrency 不保证按照 workflow 的创建顺序执行。
2. **设置比对脚本需要接触具有规则集写权限的 Owner 令牌，却没有纳入可信副本的执行约束。** 第六版对另外两个脚本建立的信任边界，在这里仍有缺口。

此外，运行记录查询存在 GitHub 明确规定的返回上限，分批计算与合并所需的全量成功条件存在冲突，看板容量、限流处理、检查结果写入、机器人账号验收和探针配置仍需修订。

第五轮 10 条意见的复查结果为 **5 条已解决、5 条部分解决、0 条未解决**。

本轮将遗留问题和新发现的问题统一编号，共 **0 项 P0、2 项 P1、7 项 P2、2 项 P3**。第五轮遗留问题通过对应的 R6 编号继续跟踪，不重复计数。

本 PR 是契约单。实现脚本、workflow、App、Environment、Project 和规则集尚未落地，符合当前开发阶段。本轮要求修改的是契约、验收条件、测试设计及相关流程说明。需要真实 GitHub 环境验证的行为，仍由后续实现单实测。

## 二、R5-01 到 R5-10 逐条复查

已先阅读自己的第五轮复查报告 `docs/04-reviews/github-native-workflow-rereview4-astra.md:58-565`，再阅读作者第五轮处理记录 `docs/github-native-workflow/review-resolution-opus.md:234-286`，随后对照 `d4edc0b` 上的实际文件逐项核实。

下文中的 `spec-opus.md`、`ac-opus.md`、`tdd-opus.md`、`hld-opus.md`、`lld-opus.md`、`api-opus.md` 和 `review-resolution-opus.md` 均位于 `docs/github-native-workflow/`。除明确标注历史提交的内容外，文件行号均对应本轮 HEAD。

| 编号 | 原级别 | 复查结果 | 实际修改与依据 |
| --- | --- | --- | --- |
| R5-01 | P1 | 已解决 | `lld-opus.md:185-197,408-411` 已要求独立的可信 clone、启动前由系统 `git` 核对远端 `main` 和工作区、限制 Python 启动环境，并把运行脚本的版本纳入合并条件。`api-opus.md:218-224` 明确默认匿名、不继承 `GITHUB_TOKEN`，显式指定有限权限令牌。`tdd-opus.md:133,141-154,172`、`hld-opus.md:19,38`、`docs/adr/0026-credentials-only-in-reviewed-main-opus.md:38` 和合并流程已同步。第五轮针对 `merge_check.py` 的要求已满足。另一个需要 Owner 令牌的脚本见 R6-02，Python 启动说明见 R6-10。 |
| R5-02 | P1 | 部分解决 | `lld-opus.md:335,411-421`、`api-opus.md:224-232` 和 `tdd-opus.md:119-143` 已覆盖运行身份、实际写入者、后续失败、未完成状态、Re-run、取消及重复结果。原来的直接反例已修复。但以 `created_at` 判定先后不能覆盖先创建、后实际执行的失败运行；按 `head_sha` 查询还有 1,000 条返回上限。见 R6-01、R6-03。 |
| R5-03 | P2 | 已解决 | `lld-opus.md:278-282,311,326,341,345,350,387-393` 明确不超过 3,000 个文件和不超过 250 条提交时必须核对数量，超过时分别采用保守判定和直接拒绝；各类结果写前复核 `main`，版本保证限定至最后一次成功读取。`api-opus.md:32-36`、`tdd-opus.md:27-28,47,50,95,105`、`ac-opus.md:14,21`、`hld-opus.md:28,74` 已同步。接受不读取超限文件列表的做法。 |
| R5-04 | P2 | 部分解决 | `lld-opus.md:170-172,299-325,366-367` 已采用等待时间排序，设置候选提交、文件、提交和 Review 上限；`tdd-opus.md:76,93,110-112,241-243` 增加相应测试。原来的三张 PR starvation 已通过内存推演确认修复。但分批运行始终失败与合并必须全量成功的条件相冲突，看板容量前提也没有覆盖嵌套分页。见 R6-04、R6-05。 |
| R5-05 | P2 | 部分解决 | `api-opus.md:46-52` 建立了统一的错误分类表，`lld-opus.md:171,314,326-328` 和 `tdd-opus.md:44,99,103,113,241` 覆盖 GraphQL HTTP 200 限流、普通权限拒绝、无 `retry-after` 的次级限流等。仍缺少同时出现多个限流信号时的正确处理、跨运行退避及看板次级限流时的统一停止规则。见 R6-06。 |
| R5-06 | P2 | 部分解决 | `lld-opus.md:269,299,312-313,416`、`api-opus.md:41-42,228`、`tdd-opus.md:98,106-108,143` 已规定 `filter=all`、列失败重读、重复结果全部更新、POST 回应丢失重查、合并前拒绝不一致结果。仍需覆盖复核期间 head 改变、重新分组后出现未列过的 SHA、PATCH 结果不确定，以及 GitHub 列检查的上限。见 R6-03、R6-07。 |
| R5-07 | P2 | 已解决 | `lld-opus.md:352,422,443` 明确检查 PR 标题和已有提交，合并人核对最终 merge commit，合并以后核对关闭的 Issue。`tdd-opus.md:61-64,109,187`、`ac-opus.md:14`、`spec-opus.md:18`、`docs/adr/0025-rulesets-board-and-milestones-opus.md:20,32`、`CONTRIBUTING.md:80,84`、`.github/pull_request_template.md:5,58-60` 和流程文档均已同步。人工核对方案可以接受，建议补充两个人工验收场景，见 R6-11。 |
| R5-08 | P2 | 已解决 | `lld-opus.md:459-468,510-518` 已补充提权前后记录、未完成决策时恢复只读、保留写权限的实测和 Owner 确认条件、三个角色逐一复查、恢复失败不通过 AC，以及尚未建立的 workflow 和规则集按阶段跳过。`ac-opus.md:11`、`tdd-opus.md:266` 已同步。 |
| R5-09 | P2 | 部分解决 | `lld-opus.md:439-447`、`api-opus.md:204-214`、`tdd-opus.md:191-201,267`、`ac-opus.md:10,12,16` 已统一 `--scope rules\|ids\|all`，真实差异优先于无法验证，绕过名单和 Owner 身份不适用例外。原有退出码冲突已解决。但 E-1 只采集 neon 的 Review 作者信息，不能替代另外两个角色的机器人编号核对。见 R6-08。 |
| R5-10 | P3 | 已解决 | `lld-opus.md:501-505`、`tdd-opus.md:281-282` 已要求记录发起、创建、开始、取消和结束时间，确认 holder 和目标运行状态，发生其他运行干扰或目标提前结束时判为无法确定并重做，E-17 记录 job 和 workflow run 两层状态。原建议已采纳。 |

## 三、对处理记录中几处偏离的判断

主要依据为 `review-resolution-opus.md:253,257-261,277-286`。

### 3.1 R5-02：不把所有取消运行一律视为失败

**判断：有条件接受这个取舍，当前判定规则还不能接受，P1，见 R6-01。**

没有开始执行的 pending job 被替换，后续确实完成了全量重算，这种情况允许继续合并是合理的。要求每一条被替换的运行都重新触发一次手动检查，会给正常的并发调度增加不必要的失败。

但要成立，需要证明两件事。

- 被取消的 job 没有开始读取、计算和写入。
- 用作替代的运行确实在相关改动以后执行过完整重算。

目前 `lld-opus.md:414` 的第二个条件仍主要依据创建时间和 workflow run 的成功结论。GitHub 不保证创建顺序与实际执行顺序一致，跳过 job 的运行也不能直接当成完成了重算。

E-16 和 E-17 的实测方向可以保留，实测后需要把能够确认上述条件的字段和判定方式写进契约。无法确认时重新手动运行。

### 3.2 R5-04：用输入上限代替单个 PR 连续失败后交给 Owner

**判断：接受单个 PR 的成本控制方法，不接受由此推导出的整体合并可用性保证，P2，见 R6-04。**

`lld-opus.md:315,341,345,350,354` 已经给高成本输入设置明确上限。打开着的 PR 不超过 100 张、候选提交只需读取一次、输入不引起额外重复读取时，按当前文档的算法计算：

```text
3 × (1 + 30 + 3 + 3) + 3 + 2 × (1 + 1) = 118
```

所以“一个 PR 最多约 120 次 REST”在这些条件下有依据。

Review 超过 300 条要求新开 PR、候选原稿提交超过三条取消例外，都是明确的保守处理。其代价是部分实际符合原稿条件的提交也可能不再获得例外，但不会因此放宽审阅条件，可以接受。

需要另外解决的是合并所需的全量运行成功条件。能够完成队首的一个 PR，不能证明整次运行可以成功。

### 3.3 R5-04：看板不保存续算进度，采用容量前提和人工恢复

**判断：接受不保存进度的方案，现有容量证明不充分，P2，见 R6-05。**

对于当前规模较小的仓库，保留全量核对、超出容量时交给 Owner，维护成本较低，可以采用。

但 `lld-opus.md:172` 只按打开 Issue 的数量估算首层查询，没有计入后续 PR、Review 和标签 connection 的读取成本，也没有给需要大量改卡的情况规定完整预算边界。

此外，“连续两次因为额度停下”需要可验证的前次运行信息来源。目前只规定了不保存进度，没有说明如何识别连续失败。

### 3.4 R5-06：不在每次写入前重新列出已有 check run

**判断：有条件接受，当前规则还缺少重新分组和不确定写入的处理，P2，见 R6-07。**

在以下条件同时成立时，可以复用本次运行已经完整列出的结果。

- 写入的仍是列出结果时的同一个 head SHA。
- 该 SHA 在本次运行内没有发生未被记录的写入。
- 当前运行是唯一的 gate App 写入者。
- 对应列表已经完整读取。

因此不要求每次 PATCH 之前都再发一次 GET。

第六版的问题在于，7.3 第 5 步允许重新分组并改算新的 head，现有结果列表却来自更早的第 3、4 步。这些条件在重新分组以后没有重新建立。

### 3.5 R5-07：保留自定义合并提交标题，由合并人核对最终信息

**判断：接受。**

`CONTRIBUTING.md:84` 保留 `merge: … (#n)-<后缀>`，符合仓库的模型后缀规范。`lld-opus.md:352,422,443` 已覆盖 GitHub 预填内容和合并人的最终编辑，PR 模板也增加合并时的自查项。

第五轮要求允许采用明确的人工核对。没有必要为了这一项引入自动合并程序，也没有必要放弃现有的 merge commit 标题格式。

建议将手工编辑和默认信息变化纳入可重复的验收步骤，作为 P3 跟踪。

### 3.6 R5-03：超过 3,000 个文件时不读取文件列表，候选原稿提交只读第一页

**判断：接受。**

`lld-opus.md:345,350` 已经区分两种用途。

- 判断是否触及高风险路径时，超过 3,000 个文件直接按高风险处理，不需要额外读取不能证明完整性的文件列表。
- 判断是否适用原稿例外时，登记最多三个文件，第一页已经超过三个文件或者存在下一页，就足以拒绝例外。

这两种缩减读取量的做法都保留了原有的保守判定。`tdd-opus.md:28,47,50,105` 对相应边界也有覆盖。

## 四、本轮新发现的问题

### R6-01 [P1] workflow run 的创建顺序不能证明实际重算顺序，仍可能接受失败以前的旧成功结果

**位置**

- `lld-opus.md:333-335,393,411-421`
- `api-opus.md:224-226,231-232`
- `tdd-opus.md:119,126,134-140,281-282`
- `ac-opus.md:21`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:38`

**问题**

第六版已经可以拒绝下面这种顺序：

```text
创建 R → R 成功 → 创建 F → F 失败 → 核对
```

但 LLD 7.7 第 3 步把需要拒绝的失败运行定义为 `created_at` 不早于 R 的运行。

GitHub 官方的 concurrency 文档明确说明，排队依据是开始等待并发组的时间。workflow 的发起时间不能保证实际执行顺序。当前设计又把 concurrency 配置在 job 上。

因此还存在下面的执行顺序。各运行使用同一个 `main` 提交。

| 时间 | 状态 |
| --- | --- |
| 09 | 自动运行 F 已经创建，但其 job 尚未获得执行机会 |
| 10 | 作者新建手动运行 R |
| 11–20 | R 先执行，完整重算并成功，PR A 留下通过结果 |
| 21 | F 的 job 才实际开始，读到新的失败条件，或者发现 gate App 权限已经不符合要求 |
| 22 | F 写入失败，运行失败，A 的结果仍是 R 写的通过 |
| 23 | 作者执行 `merge_check.py` |

按现有规则逐项核对：

| 条件 | 结果 |
| --- | --- |
| R 是当前 `main` 的第一次手动运行，已经成功 | 满足 |
| 没有尚未完成的运行 | 满足 |
| R 以后创建的运行没有失败 | 满足，F 比 R 早创建 |
| 没有 Re-run | 满足 |
| 当前成功结果由 R 写入，`read` 晚于 R 创建时间 | 满足 |
| PR、base、head、`main` 和来源都正确 | 满足 |

脚本仍可能输出“可以合并”。

此时 F 的失败已经发生并结束，作者尚未开始运行核对脚本。它不属于 LLD 7.7 接受的核对完成以后到实际点击合并之间的时间窗口。

**取消和跳过还有一个相关问题。**

`lld-opus.md:414` 要求某条被取消的运行之后存在成功运行，才允许忽略这次取消。

但 `api-opus.md:226` 只明确读取取消运行的 job。GitHub 对条件跳过的 job 可以报告成功状态。工作流整体在所用配置下返回什么结论，需要 E-17 实测。

如果后续运行的 workflow conclusion 为 `success`，实际 gate job 却因 `if` 跳过，就不能用它证明相关状态已经得到重算。

**要求修改**

1. 保留 `created_at` 作为手动运行的时间基准，同时增加实际执行顺序的判断。不能仅按 workflow run 的创建时间排除更早创建的运行。
2. 对可能在 R 以后实际执行的失败、取消、超时或结果不确定的运行，读取必要的 job 或 attempt 信息。无法确认执行先后时，保守地要求重新手动运行。
3. 明确能够证明完成实际重算的运行条件。作为取消运行替代依据的成功运行，其 gate job 必须确实执行并完成。
4. E-17 如果证明 skipped job 所在的 workflow run 可能报告 `success`，API 第 5 节应增加对这些候选成功运行的 job 核对。
5. 对同一秒内无法排序、`started_at` 为空、job 列表缺失等情况规定拒绝采信的条件。
6. 同步 AC-15、ADR 0026 和 M 系列测试。

至少增加以下测试。

| 场景 | 期望 |
| --- | --- |
| F 比 R 早创建，在 R 成功以后实际执行并写失败 | 不合并 |
| F 比 R 早创建，实际执行顺序无法确认，F 已失败 | 不合并，要求重新手动运行 |
| F 明确在 R 实际重算以前已经失败，R 此后成功完整覆盖 | 可以按其他条件继续判断 |
| 被取消的运行以后只有 workflow success、gate job skipped | 不把它作为成功重算 |
| 被取消的运行以后确实有完整的成功重算 | 允许采用该次重算 |
| job 信息缺失，无法证明取消发生在执行以前 | 不合并 |

官方依据见 [Control the concurrency of workflows and jobs](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)、[REST API endpoints for workflow jobs](https://docs.github.com/en/rest/actions/workflow-jobs) 和 [Using conditions to control job execution](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-jobs-with-conditions)。

### R6-02 [P1] `check_settings.py` 接触高权限 Owner 令牌时没有可信来源要求

**位置**

- `lld-opus.md:185-197,248,255-256,437-447,534`
- `api-opus.md:204-214`
- `tdd-opus.md:145-154,179-201,267`
- `ac-opus.md:10,12,16`
- `hld-opus.md:16,19,38-41`
- `CONTRIBUTING.md:116-119`

**问题**

本轮为 `submit_review.py` 和 `merge_check.py` 增加了可信副本。LLD 第 5 节将这个专用 clone 的用途明确限定为运行这两个脚本。

与此同时，LLD 第 8 节要求 `check_settings.py` 使用 Owner 的令牌进行正式验收。若 `bypass_actors` 不可见，还要求更换能够读取它的令牌。

GitHub 官方文档规定，读取规则集时，只有对规则集有写权限的调用者才能取得 `bypass_actors`。

因此，正式验收时该脚本接触的凭据可能比 `merge_check.py` 所需的公开仓库只读令牌拥有更高权限。

现有契约只规定脚本的预期行为是只读，没有规定执行它的程序及导入模块必须来自已经审阅的可信版本。

这会影响两个阶段。

- 设置单本身引入或修改 `check_settings.py` 时，运行该分支上的版本进行正式验收，等于允许待验收代码自行决定如何读取凭据、解释差异和返回退出码。
- 后续修改规则集或设置脚本的 PR，作者可能仍在该 PR 的工作区内按照 `CONTRIBUTING.md` 运行比对脚本。

即使某些云端会话的代理拦截规则集写请求，这个边界也不能覆盖 Owner 本机运行，以及令牌可能具有的其他权限。

本项是对整个 PR 中其他凭据使用路径的独立检查，不重新打开已经解决的 R5-01。

**要求修改**

1. 将使用真实 Owner 令牌的 `check_settings.py` 纳入可信执行要求，复用 LLD 第 5 节的启动前核对，或者定义同等强度的执行方式。
2. 明确区分正式设置验收和设置单开发期间的 fixture 测试。未合并版本的测试优先使用录制并脱敏的回应，不让待审代码接触真实高权限凭据。
3. 规定首次引入设置脚本时的执行顺序。可以在相关实现单合并以后，再从可信 `main` 副本运行正式验收。
4. 区分可信脚本和待比对的配置文件。需要提前核对 PR 中的目标配置时，只把目标配置作为数据输入，明确其来源和允许解析的格式。
5. 明确令牌最小权限、异常输出脱敏和代理不可用时的处理。
6. 在 TDD 增加 PR 改动设置脚本、改动其导入模块、可信版本落后以及正式验收误用开发副本的场景。

官方依据见 [REST API endpoints for rules](https://docs.github.com/en/rest/repos/rules)。

### R6-03 [P2] `head_sha` 查询最多返回 1,000 条 workflow runs，逐页读完不能证明历史完整

**位置**

- `lld-opus.md:266,299,312,412-417,421`
- `api-opus.md:5,41,225-232`
- `tdd-opus.md:119,132-140,143`

**问题**

API 第 5 节规定使用：

```text
GET /repos/{repo}/actions/workflows/review-gate.yml/runs?head_sha=<main 的提交>
```

并要求读到最后一页，取得该提交上的全部运行。

GitHub 官方文档明确规定，使用 `head_sha` 等搜索参数时，每次搜索最多返回 **1,000 条结果**。这一限制适用于按指定 workflow 列出运行的接口。

所以，读到最后一页仍可能没有取得全部运行。

本仓库安排每 30 分钟一次定时运行。按排定频率计算：

```text
21 天 × 48 次/天 = 1,008 次
```

这里还没有计入真实 PR、Issue、手动运行和并发探针。一个 `main` 提交持续约三周就可能超过搜索上限。

不能假设未返回的都是无关记录。较早创建的运行可能被重新执行，或者仍有需要核对的 attempt。尤其是 Re-run 会沿用旧的 `run_id`。

这个问题会产生两种后果。

- 实现把没有下一页视为已经读全，可能漏掉影响采信的记录。
- 实现严格拒绝无法证明完整的列表，但没有恢复方案，那么 `main` 长时间不变时，反复新建手动运行也无法解决查询上限。

**Checks 查询还有一个类似的边界。**

GitHub 的按 Git reference 列出 check runs 接口，即使指定 `filter=all`，当同一 reference 上存在超过 1,000 个 check suites 时，也只覆盖最近的 1,000 个 suites。

`filter=all` 可以保留接口已经覆盖到的历史 check runs，不能单独证明所有 check suites 都在返回范围内。

**要求修改**

1. 在 API 第 5 节明确 `head_sha` 搜索上限及完整性验证条件，不能只检查分页链接。
2. 设计可执行的恢复路径。例如采用有界的创建时间分段查询，同时单独处理旧运行的后续 attempt；或者采用不受这项搜索上限约束的列表方式和本地过滤。
3. 无法证明所需运行范围完整时，合并前按读取失败处理，不能直接采信。
4. 对 Checks 查询写明 1,000 个 check suites 的能力边界。需要完整历史时按官方建议枚举 suites，再读取对应 check runs；无法完整确认时拒绝新建或采信。
5. 将新增读取成本纳入额度预算。

TDD 至少覆盖 999、1,000、1,001 条运行，搜索返回被截断，较早创建的运行在 R 以后 Re-run，以及同一个 reference 的检查历史超出接口覆盖范围。

官方依据见 [List workflow runs for a workflow](https://docs.github.com/en/rest/actions/workflow-runs#list-workflow-runs-for-a-workflow) 和 [List check runs for a Git reference](https://docs.github.com/en/rest/checks/runs#list-check-runs-for-a-git-reference)。

### R6-04 [P2] 分批计算能够轮转，但合并所需的全量成功运行可能永远无法完成

**位置**

- `lld-opus.md:299-325,335,388,408-411,427-431`
- `tdd-opus.md:76,93,96-97,110-112,119,134`
- `ac-opus.md:21`
- `hld-opus.md:28-30,56`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:25-27,36-39`

**问题**

第六版同时规定了三条规则。

1. 额度不足时停止细算，剩余 PR 写成 `pending` 或保留已有的失败结果。
2. 只要本次运行因为额度不足而没有完成全部 PR，就把 workflow run 标记为失败。即使 `pending` 已经全部写好，也算失败。
3. 作者合并前新建的手动运行 R 必须成功，否则不能合并。

这使分批调度的进展无法转化为可合并的成功结果。

#### 可复现的容量反例

设置以下输入。

- 同时打开 13 张本仓库 PR，head 各不相同。
- 每张 PR 的 `changed_files` 都是 3,000。
- 提交列表、Review 列表各只需一页。
- 没有原稿候选提交。
- 所有输入稳定，只需要首次读取和一次写前复核。
- PR 列表只有一页，没有其他工作流消耗额度。
- 每次运行都从完整的 1,000 次 REST 额度开始。

每张 PR 最少需要的 `GITHUB_TOKEN` REST 请求为：

| 读取对象 | 首次读取 | 写前复核 |
| --- | ---: | ---: |
| PR 自身 | 1 | 1 |
| 文件列表 | 30 | 30 |
| 提交列表 | 1 | 1 |
| Review 列表 | 1 | 1 |
| 打开的 PR 列表 | — | 1 |
| `main` 提交 | — | 1 |
| 合计 | 33 | 35 |

每张至少 68 次，13 张至少需要：

```text
13 × 68 = 884
```

而第 6 步要求预留 200 次 REST，每次最多使用约 800 次。还没有计算运行开头的共同请求，这组输入就已经无法完成全量重算。

按文档的三轮成本停止线实施内存推演，每轮实际完成 11 张，然后停止。连续三次从满额度开始，得到相同结果。

```text
[(11, 68, 109, 249, 'failure'),
 (11, 68, 109, 249, 'failure'),
 (11, 68, 109, 249, 'failure')]
```

第三列是这个例子中按三轮读取计算的保守成本，第四列是停止前剩余的 REST 次数。即使进一步优化停止线，只按两轮所需的实际最小成本计算，884 次仍然超过可用额度。

手动指定 `pr` 可以确保目标 PR 排在最前面，无法使整次运行成功。

等待额度恢复、重复三次、再交给 Owner，仍会遇到同样的容量条件。这个例子满足 LLD 声明的同时打开 PR 不超过 100 张、其他工作流消耗很少的前提。

#### 还有两处边界需要说明

- 持续每次手动优先指定同一个 PR，而每轮只能完成一张时，其他 PR 仍可能一直得不到计算。等待时间排序的公平性保证需要限定手动优先任务的占用条件。
- 第 6 步按首次读到的文件和提交数量计算上限。第 5 步允许 head 改变并重新分组，后续读取成本可能发生变化。重新开始计算时应重新检查预算。

**要求修改**

采用一种能使合并条件取得进展的明确方案。

可以选择：

- 将合并前指定 PR 的可信完成条件与全量后台扫描的完成条件分开。保留全局必要输入和目标 PR 的完整复核，其他未计算对象不能被误认为成功。
- 或者保留 R 必须全量成功的要求，增加按实际请求成本计算的总容量前提，明确超出后如何恢复，包括需要拆单、减少同时打开的 PR、调整读取方式等。不能只给出等待额度恢复的重试方式。

无论选择哪一种，都要明确：

1. 目标 PR 已成功写入、其他 PR 因预算未完成时是否允许合并，以及依据。
2. 手动优先是否可能长期占用全部可用容量。
3. 输入变化后如何重新计算停止线。
4. 哪些条件只能保证每张 PR 最终得到计算，哪些条件还能保证存在可供合并采信的成功运行。

TDD 增加整批最低成本超过单轮预算、连续三个完整额度周期、目标 PR 已优先完成但整次运行失败，以及持续手动优先的场景。

### R6-05 [P2] 看板容量前提没有覆盖嵌套分页，连续限额失败的识别方式也未定义

**位置**

- `lld-opus.md:144-148,170-174`
- `api-opus.md:84-90,94-172,196-200`
- `tdd-opus.md:236,241-243`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:39`

**问题**

LLD 4.2 把一次完整看板核对能够完成的前提写为：

- 打开着的 Issue 不超过 2,000 张。
- 看板上的卡不超过 5,000 张。

按 API 对第一页查询的估算，40 页约 440 点，这个计算本身正确。

但 API 第 3 节已经明确，另有三个需要续页的 connection。

- 一张 Issue 关联的 PR 超过 20 个。
- 某个 PR 的 Review 超过 100 条。
- 一张 Issue 的标签超过 50 个。

这些查询的额外成本没有包含在 440 点里。

例如，一次扫描有 2,000 张打开的 Issue，其中 400 张需要各补一页标签。按每次额外查询仅 1 点计算：

```text
40 × 11 + 400 × 1 = 840
```

这已经超过预留 200 点以后的 800 点预算，同时仍满足当前两项容量前提。

Review 和关联 PR 的续页还可能进一步增加成本。每次从头扫描时，尾部对象仍然可能重复遗漏。

`PROJECT_TOKEN` 也有类似问题。读取 5,000 张已有卡约需 50 页，但新增卡和修改列是另外的 mutation。卡数量本身不能证明剩余写入成本或次级限流条件一定满足。

此外，B-37 要求连续两次运行因额度停止后提示 Owner。LLD 明确不保存扫描进度，但 API 清单没有写明从哪里取得上一次因额度停止的记录，如何区分权限报错、手动取消和额度失败。

**要求修改**

1. 将 2,000 张 Issue 和 5,000 张卡写成初步规模条件，同时给出嵌套分页及 mutation 成本的预算条件，或者直接取消这两个数字能够保证一次完成的表述。
2. 建立根据实际剩余额度和已发生查询成本判断无法完成整轮扫描的规则。
3. 明确连续两次额度失败的识别方式。允许读取前次运行摘要、保存不含敏感信息的失败标记，或者直接在每次容量不足时提示 Owner。
4. 对超出可完成容量的场景，明确前面已经移动的卡、未处理的卡、无法取得完整列表时的摘要以及人工恢复内容。
5. 同步 ADR 0026 的容量说明，避免只保留 Issue 总数这一项。

B-37 建议增加总 Issue 数在 2,000 以内、首层查询能完成但嵌套分页超出预算，以及大量新卡同时需要创建和设置 Status 的场景。

### R6-06 [P2] 限流分类有了统一入口，但多信号冲突和跨运行退避仍可能违反停止条件

**位置**

- `api-opus.md:5,46-52,200`
- `lld-opus.md:171,314,317,326-328`
- `tdd-opus.md:99,103,113,241`

**问题一：主要限流规则可能覆盖明确的次级限流信号。**

API 第 2 节规定同一回应命中多行时按靠前的处理。当前主要限流排在次级限流之前。

例如：

```text
HTTP 403
x-ratelimit-remaining: 0
retry-after: 120
```

假设正文同时说明触发了 secondary rate limit。

按当前表格，第一行已经命中，程序进入主要额度耗尽分支，可能继续执行第 7 步的 `pending` 写入或其他请求。

但第二行又明确规定次级限流后整次运行不再发送请求。两者的停止范围不同。

**问题二：固定最多等待 15 分钟，不能保证满足 GitHub 的退避要求。**

如果 `retry-after` 大于 900 秒，当前程序在 15 分钟后结束，排队中的下一次运行就可能立即发出请求。

即使 `retry-after` 小于 900 秒，两个 workflow 使用的共用额度也没有跨运行的恢复约束。连续获得次级限流回应时，当前契约仍只要求每次等待相同的时间。

GitHub 的 REST 和 GraphQL 官方文档均要求遵守 `retry-after`，剩余额度为 0 时还要遵守 `x-ratelimit-reset`。持续发生次级限流时应增加退避时间，并限制重试次数。

**问题三：看板测试与次级限流停止规则存在歧义。**

`tdd-opus.md:241` 的 B-35 将 GraphQL HTTP 200 限流统一写为“已经算出来的照改”。

但是 API 第 2 节同时规定 GraphQL HTTP 200 可能是次级限流，遇到次级限流以后本次运行不再发任何请求。

已经算出待移动的卡、尚未发送 mutation 时，这两条规则会给出不同结果。

还有一个需要明确的执行边界。若正在耗尽的是 gate App 自己的写入额度，程序不能继续假设第 7 步仍有可用的 gate App 写入预算。

**要求修改**

1. 对同时有 `retry-after`、secondary rate limit 正文和剩余额度 0 的回应，保留所有适用的停止条件。明确采用更严格的停止范围和恢复时间。
2. 明确次级限流时，尚未发送的看板 mutation 也必须停止。
3. 15 分钟可以用作一次 job 的最大等待时间，但不能用作提前解除 GitHub 规定的禁止重试时间。需要定义较长退避时间如何传递给下一次运行，或者明确停止自动重试并交给 Owner。
4. 连续次级限流增加有界的退避处理。
5. 分清三份额度中哪一份已经耗尽。gate App 额度耗尽时只能保留未能更新的结果、标记运行失败，不能再要求它写 `pending`。
6. 补充只返回 `429`、没有可解析正文和限流 header 的保守处理。

TDD 将 B-35 拆成预算不足、主要限流、次级限流三个场景，再增加同时命中两类限流信号、较长 `retry-after` 和连续次级限流的 fixture。

官方依据见 [Rate limits for the REST API](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 和 [Rate limits and query limits for the GraphQL API](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api)。

### R6-07 [P2] 重新分组后的写入目标可能未经确认，PATCH 超时也不能保证旧结果不变

**位置**

- `lld-opus.md:293-313,326-328,335`
- `api-opus.md:41-42,52`
- `tdd-opus.md:35-36,75,89-91,98,106-108`
- `ac-opus.md:21`

**问题一：重新分组以后，原来的检查列表可能不再覆盖新的 head。**

第 4 步为当前所有 head 列出已有检查。第 5 步写前复核时，允许发现 head 改变并重新分组。

例如：

1. 运行开始时，PR A 的 head 是 H1。
2. 第 4 步列出了 H1 上已有的 check run X。
3. 复核期间，A 推送了新提交 H2。
4. H2 以前是另一张 PR 的 head，上面已有 gate App 的 check run Y。
5. H2 不在本次第 3、4 步原来列出的 head 集合中。

`lld-opus.md:307` 要求重新分组，从第 5 步重来。第 312 行又要求使用第 3、4 步列出的现有结果，只在列出时报错时重新列。

对于从来没有列过的 H2，“没有对应记录”和“成功确认不存在任何检查”是两种不同的状态。

现有契约没有明确要求在这个分支重新建立 H2 的检查列表，可能导致重复 POST，或者误用 H1 的更新目标。

**问题二：PATCH 返回超时不能证明原来的结果没有改变。**

G-43 仍然要求写入接口报错时原结果不变。

但是 PATCH 有可能已经在 GitHub 端完成，客户端只是在接收回应以前超时。

如果一个 head 上存在多个同来源结果，更新也不是一次原子操作。前一个 PATCH 可能成功，后一个 PATCH 失败，最终结果可能不一致。

这类情况已经由 M-25 在合并前保守拒绝，但 7.3 第 8 步和 G-43 对服务端最终状态的描述仍然过强。

**问题三：多个结果的排队时间及重读成功后的运行结论需要统一。**

第 4 步按 `external_id.read` 排队，第 5 步又允许存在多个内容不同的检查。当前没有写明修复这些结果以前使用哪一个 `read`。

此外，G-91 允许首次列失败、第二次成功后正常写入；第 335 行把“列现有结果失败”列为运行失败条件。应明确已经成功恢复的读取是否仍导致整次失败。

**要求修改**

1. 以 head SHA 为键维护本次运行已确认的检查列表。重新分组后出现未列过的 SHA 时必须先完整读取，不能把缺少缓存记录当成不存在。
2. head 改变后禁止继续使用旧 head 的 check run ID。重新分组导致同 SHA 被多张 PR 使用时，按 `shared` 分支重新确认写入对象。
3. 区分明确的写入拒绝、回应丢失和只有部分 PATCH 成功。回应丢失时重新读取并核对预期结果；无法确认时标记运行失败，不承诺原结果不变。
4. 重复检查内容不一致时，对排序使用明确的保守规则，并在成功修复前禁止合并。
5. 明确首次列出失败、重读成功时的运行结论。
6. 将新增的重新列出、写入和恢复请求计入 gate App 的实际预算。

增加 G-25 与 G-91 的组合测试、H2 已有历史检查、PATCH 成功但回应丢失、多个 PATCH 只成功一部分，以及重复结果的 `read` 不同等场景。

### R6-08 [P2] 私有机器人账号读不到时，E-1 的证据只覆盖 neon，无法完成三个角色的身份验收

**位置**

- `lld-opus.md:91-116,441,445-447,459-462,512`
- `api-opus.md:208-212`
- `tdd-opus.md:194-201,266-267,270`
- `ac-opus.md:10`
- `docs/adr/0024-role-github-apps-and-native-review-opus.md:15-20`

**问题**

第六版已经明确 `--scope ids` 在私有 App 或机器人账号读不到时可以退出 2，并要求用独立证据完成验收。

其中 App ID 的替代核对有相应来源。

- 各角色 App 的 JWT 读取 `GET /app`。
- gate App 在运行开头核对自己的 App ID。

机器人账号的编号却使用 E-1 录下的 Review 作者作为替代证据。

目前 E-1 和 LLD 9.1 只要求 neon 提交 Review。三个 App 都运行 `--check`，也只能通过已定义的接口核对各自的 App ID、安装、权限和仓库范围。

`app_id` 与 `bot_id` 是两种不同的编号，不能互相替代。

考虑以下回应。

| 项目 | 结果 |
| --- | --- |
| opus、neon、astra 的 App ID | 各自通过 JWT 核对 |
| gate App ID | 运行开头核对通过 |
| 三个机器人的用户查询 | 都返回 `404` |
| E-1 的 Review 作者记录 | 只有 neon |
| `--scope ids` | 退出 2 |

此时 neon 的 `bot_id` 有独立证据，opus 和 astra 仍然没有。

E-5 的后续探针实际会使用另外两个角色，但目前没有要求将它们各自的 REST、GraphQL 作者记录作为 AC-4 的逐项验收凭据。只凭 E-1 的 neon 记录无法覆盖这两项。

**要求修改**

1. 私有 App、机器人账号读取失败的例外按每个字段分别处理。
2. 为每一个已经登记的角色采集自己的 Review 作者记录，核对 REST `user.type`、`user.id`、`user.login` 和 GraphQL `__typename`、`databaseId`、`login`。
3. 可以复用 E-5 的探针，不必为了取得编号再建三组独立的权限决策实验。复用时明确 E-1、E-5 分别覆盖哪些角色。
4. 尚未获得对应角色的独立证据时，AC-4 维持待验收，不能仅凭退出 2 和另一角色的记录判定通过。
5. `--scope ids` 对必须登记的角色缺少 `app_id` 或 `bot_id` 时，明确报告缺失。未启用的 Grok、DeepSeek 仍按角色表的空值规则处理。

TDD 增加只有 neon 的独立记录、缺少 astra 的记录、三个角色分别取得记录、其中一个 `bot_id` 与实际作者不符的组合。

### R6-09 [P2] 9.3 所称的完整规则集配置与探针分支的 CI 触发范围需要对齐

**位置**

- `lld-opus.md:229-240,249-255,474-478,488-497`
- `tdd-opus.md:262,268,270-272,276-277`
- `.github/workflows/ci.yml:3-8,18-19,126-127,172-173,291-292,311-312,333-334`
- `ac-opus.md:12-13`

**问题**

9.2 为了单独验证来源，明确要求临时规则集 T 只保留走 PR 和 `review-gate`。这一设计正确。

9.3 第 1 步随后要求将 T 改成“第二步对应情况的完整配置”。

本仓库第二步的完整规则集包含原有六个必过 CI context。但现有 `ci.yml` 只在以下情况下触发：

```yaml
on:
  pull_request:
    branches: [main]
  push:
    branches: [main]
  workflow_dispatch:
```

P3、P4 和 P5 的目标分支是探针 base，常规 `pull_request` 触发条件不满足。

如果 Owner 按“完整配置”把六个 CI context 一并设为必过，P3 不会因为普通的探针 PR 事件自动取得这六个结果。E-5、E-7 里要求合并框放行的步骤，就可能一直被无关的 CI 条件挡住。

GitHub 对因 branch filtering 跳过的 required workflow 也明确提示过等待状态可能持续阻塞合并。

若作者原意是让 T 只包含审阅有关的完整配置，那么目前需要把这一点写得更加明确，不能让执行探针的人自行猜测是否包含六个 CI context。

**要求修改**

优先采用以下做法。

- 9.3 和 9.4 的 T 只包含要验证的 PR、批准、旧批准作废、对话解决和指定来源的 `review-gate` 条件，明确排除六个现有 CI context。
- 正式规则集的六项 CI 与 `review-gate` 能否同时满足，继续由 E-3 在第一张真实 PR 上验证。

如果选择保留完整六项 CI，则需补充在探针 head 上逐项产生、确认和更新这些检查的方式。每次推送新的占位提交以后都要重新确认。

同时补齐 E-6 到 E-7 之间恢复有效批准的步骤，保证 E-7 开始时除未解决对话外的条件全部满足。

官方依据见 [Workflow syntax for GitHub Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax) 和 [Troubleshooting required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks)。

### R6-10 [P3] 可信副本的启动示例和 Python 导入范围说明可以更准确

**位置**

- `lld-opus.md:179-197,409`
- `tdd-opus.md:145-154,172`
- `hld-opus.md:38`

**问题**

LLD 第 5 节开头仍然给出直接执行 `python3 tools/github/submit_review.py` 的示例，后面才说明必须从可信副本使用 `python3 -B -E -s` 启动。

建议把开头的示例也改成经过可信副本核对后的实际调用形式，减少使用者复制第一段命令直接运行的可能。

另外，`-E` 忽略 Python 相关环境变量，`-s` 禁止加入用户 site-packages，`-B` 禁止写出字节码。这三个参数组合不会禁止系统或虚拟环境的 site-packages。

本轮实际检查了当前 Python 的启动状态，`site` 模块仍然加载，搜索路径里仍有 site-packages。

因此，`lld-opus.md:196` 中“所以导入的只有标准库和副本里的模块”不能完全由这三个参数推出。

这不影响 R5-01 中已经修复的 PR 工作区脚本来源问题。现有设计以可信机器、可信 Python 解释器和独立 clone 为前提，可以继续采用。

**建议**

- 将可信 Python 解释器及其系统级启动环境明确写成前提。
- 如果需要严格排除 site 初始化，可评估增加 `-S`，同时验证共享模块的导入方式。
- C-1 明确分成“在错误副本上检查，应拒绝”和“从 PR 工作区调用独立可信副本，应成功”两个场景。
- 统一第 5 节开头示例和第 7.7 节的启动方式。

本项不单独阻塞批准。

### R6-11 [P3] 少数流程文字仍保留旧排序或重试语义，合并提交的人工验收可再补两项

**位置**

- `lld-opus.md:299-303,397,422-431`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md:25,27,38`
- `docs/00-workflow/collaboration-process-opus.md:143`
- `docs/00-workflow/agent-workflow.md:65`
- `CONTRIBUTING.md:80,84`
- `.github/pull_request_template.md:58-60`
- `tdd-opus.md:109,187,245-258`
- `tools/docs/check_workflow_docs.py:155-165,372-378`
- `CHANGELOG.md:25`

**问题及建议**

1. **旧结果的排序文字没有全部更新。** ADR 0026 第 25 行仍称属于别的 PR 或目标分支的结果当成没有并“先算”；第 27 行及 LLD 7.3 已改为没有自身结果的排在已有结果的后面。LLD 7.6 第 397 行也还保留“作废或者先算”的表述。建议统一为按当前等待时间规则处理。
2. **手动运行次数有两种表述。** LLD 第 430 行写“第 2 步一共做了三次”，ADR 和流程文档仍使用“重来三次”。后者容易被理解为首次加三次重试。建议统一成“首次计入，总共最多三次”。
3. **人工合并提交检查可以增加两个验收场景。** G-94 已覆盖 PR 标题，S-5 已覆盖仓库设置变化。建议另加默认合并信息意外带入 PR 描述、合并人在最终正文手动增加关闭关键字两个场景，分别验证合并前移除、合并后核对和误关恢复。
4. **文档检查脚本可以针对实际遗留文字补充测试。** 本轮新增的四条旧说法均可被检测，但 D 系列仍只列出前期示例。建议在测试设计中登记这四条新增规则，并将可信副本的正确说法加入正向样例。

本项属于一致性和可维护性建议，不单独阻塞批准。

## 五、实际执行的检查

### 5.1 Git 范围和工作区核对

工作目录为 `<review-root>`。

执行并核对了以下只读命令。完整 diff 另外通过 `python3 -B -c` 在进程内读取，解析每个 diff hunk，逐行核对旧版本和当前文件内容。

```sh
git rev-parse HEAD origin/main
git merge-base origin/main HEAD
git --no-optional-locks status --short --branch
git log --format='%h %s' origin/main..HEAD

git diff --stat 325db4e..5538f02
git diff --stat 5538f02..d4edc0b
git diff --stat origin/main...HEAD

git diff 325db4eff06d5e56506289d3f61aaab1c5a3f1ea..d4edc0b758f98cfccc10f49a5e22a2389dedfc8c
git diff c72450be0b9b67fbfc0ef5c8c81395285f41df61...d4edc0b758f98cfccc10f49a5e22a2389dedfc8c

git diff --check 325db4eff06d5e56506289d3f61aaab1c5a3f1ea..d4edc0b758f98cfccc10f49a5e22a2389dedfc8c
git diff --check c72450be0b9b67fbfc0ef5c8c81395285f41df61...d4edc0b758f98cfccc10f49a5e22a2389dedfc8c
```

| 检查 | 实际结果 |
| --- | --- |
| HEAD | `d4edc0b758f98cfccc10f49a5e22a2389dedfc8c`，与指定值一致 |
| `origin/main` | `c72450be0b9b67fbfc0ef5c8c81395285f41df61`，与指定值一致 |
| merge base | 与指定基线一致 |
| `325db4e..5538f02` | 3 个文件，新增 886 行，删除 1 行 |
| `5538f02..d4edc0b` | 15 个文件，新增 280 行，删除 133 行 |
| 本轮完整增量 | 2 个提交，18 个文件，新增 1,166 行，删除 134 行 |
| 整个 PR | 10 个提交，31 个文件，新增 5,513 行，删除 37 行 |
| 两组完整 diff 的进程内逐行核对 | 通过，文件数、增加和删除行数均与 Git 输出一致 |
| 两次 `git diff --check` | 退出码均为 0，无差异格式错误 |
| 工作区 | 检查前后均为 `## HEAD (no branch)`，无文件变更 |

提交历史如下。

```text
d4edc0b docs: run merge checks from a trusted copy and queue the gate fairly-opus
5538f02 docs: store the round-five reviews of PR 13-opus
325db4e docs: recompute before every merge and bound the gate's budgets-opus
aafef63 docs: store the round-four reviews of PR 13-opus
9c09f73 docs: tie gate results to their PR and add a merge-time check-opus
db44880 docs: store the round-three reviews of PR 13-opus
33c774c docs: recompute the review gate from live state on every run-opus
b8f0d14 docs: store the round-two reviews of PR 13-opus
8747d52 docs: address both PR 13 reviews and keep credentials on main-opus
2dc253d docs: carry the workflow on GitHub issues, reviews and rulesets-opus
```

十条 commit subject 均以 `-opus` 结尾。

`5538f02` 的内容与审阅原文归档和索引更新相符。归档的历史报告作为审阅记录保留，当前规则以第六版的节点文档、ADR 和流程文件为准。

本轮核对了节点契约、ADR 0021、0023、0024、0025、0026、流程说明、根目录说明文件、PR 模板、文档检查脚本和现有 CI 的触发条件。报告中的文件行号均已使用 `grep -n` 或 `sed -n` 核对。

直接运行 Git 时，系统工具出现只读沙箱禁止创建缓存的提示。相关 Git 命令正常完成，未影响提交、diff 和工作区状态的核对。

### 5.2 指定文档检查

工作目录为 `<review-root>`。

执行命令：

```sh
python3 -B tools/docs/check_workflow_docs.py
```

退出码为 `0`。

完整输出如下，保留原始 warning。

```text
links: ok
  warning: found only from the repository root, broken on GitHub: docs/04-reviews/github-native-workflow-rereview-neon.md -> docs/adr/0026-credentials-only-in-reviewed-main-opus.md
flow chart in prose: ok
flow chart in diagrams: ok
retired rules: ok
templates: ok
chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 125
```

**文档检查通过，包含 1 条非阻塞 warning。**

该 warning 来自历史审阅原文中的仓库根目录相对链接。检查脚本在审阅归档目录限定的 fallback 中找到了目标，同时保留 GitHub 页面无法正确解析该链接的提示。

行为符合 `tools/docs/check_workflow_docs.py:270-331,492-520` 和 `tdd-opus.md:253-258` 的约定。本轮不要求改写历史审阅原文。

### 5.3 文档检查脚本的进程内回归

使用 `python3 -B -c`、`runpy.run_path` 和 `unittest.mock.patch`，只在进程内为脚本提供合成文本。没有创建临时 Markdown 文件，没有改动被检查的文件。

进程退出码为 `0`。

本轮 `tools/docs/check_workflow_docs.py:160-165` 实际增加四条旧说法：

```text
连着几次都过期
跑完用只读的 `tools/github/merge_check.py`
用 `tools/github/merge_check.py` 核对
- [ ] commit 信息里没有 Closes
```

检查范围为 `tools/docs/check_workflow_docs.py:41-47,372-378` 中的五份规则文件和 PR 模板。

| 检查 | 结果 |
| --- | --- |
| 四条新增旧说法分别出现在五份规则文件中 | 20 组均正确报错 |
| 四条新增旧说法分别出现在 PR 模板中 | 4 组均正确报错 |
| 审阅存档有效的仓库根目录相对链接 | 通过，保留 warning |
| 审阅存档使用 `./CONTRIBUTING.md` | `missing file` |
| 审阅存档使用 `../CONTRIBUTING.md` | `missing file` |
| 以 `/` 开头的有效仓库根目录链接 | 通过，无 warning |
| 编码后解析到仓库外的链接 | `outside repository` |
| 普通节点文档使用仅仓库根目录 fallback 才能找到的链接 | `missing file` |
| 审阅归档 fallback 找到文件但锚点不存在 | `missing anchor`，同时保留 warning |

24 组旧说法检查和 7 组链接检查均符合预期。未发现本轮脚本修改引入的阻塞问题。

### 5.4 规则集、CI 和 GraphQL 静态核对

使用 `python3 -B -c` 在内存中解析 LLD 第 6 节的 JSON、当前 CI 文件和 API 文件中的 GraphQL 查询。

进程退出码为 `0`。

| 检查 | 结果 |
| --- | --- |
| LLD 的规则集 JSON | `json.loads` 解析成功 |
| `allowed_merge_methods` | `["merge"]` |
| 必过 CI context 名称 | 六项与当前 CI job 名称完全一致，顺序一致 |
| CI 的 `pull_request` 目标分支 | `[main]` |
| CI 的 `push` 分支 | `[main]` |
| API 文档的 GraphQL 查询 | 共 6 段，均有 `pageInfo` |
| E-1 明确采集 Review 作者的角色 | 只有 `neon` |

六个 CI context 为：

```text
repo-hygiene
enrichment-unit-tests
mysql-migrations
ai-service
business-api-verify
web
```

对应配置见 `lld-opus.md:211-243` 和 `.github/workflows/ci.yml:3-8,18-19,126-127,172-173,291-292,311-312,333-334`。

上述结果验证了规则集 JSON 的语法、CI 名称、触发范围和 GraphQL 查询的基本结构。没有向 GitHub 提交查询，也没有使用实际的 GraphQL schema 执行验证。

### 5.5 调度、额度和运行先后的内存推演

依据 `lld-opus.md:299-325,335,411-417` 建立最小状态模型，使用 `python3 -B -c` 执行。

进程退出码为 `0`。

#### 等待时间排序

| 场景 | 八次运行选择的 PR |
| --- | --- |
| G-73，三张 PR，运行开始时间早于计算读取时间 | `[1, 2, 3, 1, 2, 3, 1, 2]` |
| G-73，运行开始和计算读取时间同秒 | `[1, 1, 2, 3, 1, 2, 3, 1]` |
| G-96，每轮增加一张 PR | `[1, 2, 3, 1, 4, 2, 5, 3]` |
| 每轮都手动优先指定 PR 1，每轮只够算一张 | `[1, 1, 1, 1, 1, 1, 1, 1]` |

前三项说明新的 `pending.read` 保留规则已经消除上轮固定循环。第四项说明公平性承诺需要明确手动优先的适用条件。

#### 单轮扫描容量

| 场景 | 进程内推演结果 |
| --- | --- |
| 最大输入、三轮读取，最多三个候选提交 | 118 次 REST |
| 13 张 PR，每张 3,000 个文件，各两轮稳定读取 | 最少 884 次 REST |
| 上述 13 张 PR，按三轮预算停止线 | 每次完成 11 张，整次运行失败 |
| 同样条件连续三个完整额度周期 | 三次均失败 |
| 100 张小 PR，每张文件、提交、Review 各一页 | 按当前停止线完成 78 张，整次运行失败 |
| 看板 2,000 张 Issue，400 张需要额外一页标签 | 按文档估算至少 840 点 GraphQL |
| 每 30 分钟一次，持续 21 天 | 排定 1,008 次运行 |

这些结果是对文档给定算法、额度和成本估算的推演，不代表实际 GitHub 请求测量值。

#### 运行创建顺序与执行顺序

固定 R 的创建时间为 10，完成时间为 20。F 均在 21 开始实际执行、22 失败。

```text
manual run created/finished (10, 20) failed run (12, 21, 22) blocked by created_at? True
manual run created/finished (10, 20) failed run (9, 21, 22) blocked by created_at? False
```

两种情况的 F 都在 R 完成以后失败，只有第一种命中当前 `created_at` 条件。第二种对应 R6-01。

### 5.6 Python 启动环境核对

使用 `python3 -B -E -s -c` 读取解释器启动 flags，检查 `site` 是否加载及搜索路径中是否仍包含 site-packages。只读取布尔值，没有打印本机路径或环境变量内容。

退出码为 `0`。

```text
1 1 0 True True
```

依次表示：

| 检查项 | 结果 |
| --- | --- |
| `sys.flags.ignore_environment` | 1 |
| `sys.flags.no_user_site` | 1 |
| `sys.flags.no_site` | 0 |
| `site` 已加载 | 是 |
| 搜索路径包含 site-packages | 是 |

这项结果支持 R6-10 对启动说明的修订建议。

### 5.7 未执行的操作

- 未修改、新建或删除工作区文件。
- 未切换提交，未执行 commit、stash、reset、clean 或 push。
- 未使用任何 GitHub 凭据，未登录 GitHub。
- 未调用 GitHub 仓库 API、GraphQL API 或任何写入接口。
- 未提交 Review 或评论，未修改 PR。
- 未创建、修改或停用 App、Environment、Project、规则集及 workflow。
- 未执行真实 GitHub 探针。
- 未获取或参考另一位审阅方的第六轮复查报告。
- 所有实际执行的 Python 命令均使用 `-B`。

## 六、GitHub 可行性核对

本轮外部核对只使用 `docs.github.com` 的公开官方文档。仓库实际设置、私有 App 的真实回应和探针结果没有通过账号或仓库 API 验证。

| 核对项 | 本轮判断 | 官方依据或后续条件 |
| --- | --- | --- |
| workflow run 的未完成状态 | 第六版改法正确 | [Workflow runs API](https://docs.github.com/en/rest/actions/workflow-runs) 支持 `requested`、`waiting`、`pending` 等状态，按 `status != completed` 判断合理 |
| workflow run 列表的完整性 | 需要修订 | [List workflow runs for a workflow](https://docs.github.com/en/rest/actions/workflow-runs#list-workflow-runs-for-a-workflow) 明确使用 `head_sha` 等参数时每次搜索最多返回 1,000 条，见 R6-03 |
| Re-run 的身份 | 第六版改法正确 | [Variables reference](https://docs.github.com/en/actions/reference/workflows-and-actions/variables) 明确 `run_id` 保留、`run_attempt` 递增 |
| 同组运行先后顺序 | 需要修订 | [Control workflow concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency) 的排序依据是进入并发组等待的时间，不能用创建时间证明执行顺序，见 R6-01 |
| job 的实际执行信息 | 有可用接口，需实测字段组合 | [Workflow jobs API](https://docs.github.com/en/rest/actions/workflow-jobs) 提供 job 列表、时间和状态字段，E-16 和 E-17 应保留 |
| skipped job 的成功语义 | 需要区分 job 与 workflow run | [Using conditions to control job execution](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-jobs-with-conditions) 说明跳过的 job 可以报告成功，不能仅凭成功字样证明执行了重算 |
| `filter=all` 和 `app_id` | 接口支持 | [Checks API](https://docs.github.com/en/rest/checks/runs) 支持按来源和名称读取历史检查，同时存在最近 1,000 个 check suites 的覆盖边界 |
| PR 文件与提交上限 | 第六版改法正确 | [Pull requests API](https://docs.github.com/en/rest/pulls/pulls) 明确文件列表上限 3,000、PR 提交列表上限 250 |
| REST 主额度 | 数值正确 | [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 说明普通仓库 `GITHUB_TOKEN` 每仓库每小时 1,000 次，同时另有次级限流 |
| GraphQL 主额度 | 数值正确 | [GraphQL rate limits](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api) 说明 `GITHUB_TOKEN` 每仓库每小时 1,000 点，查询成本还受 connection 数量影响 |
| 次级限流退避 | 需要修订 | [REST 限流说明](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 和 [GraphQL 限流说明](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api) 均要求遵守恢复时间，持续限流时增加退避 |
| `bypass_actors` 可见性 | 第六版退出码方向正确，执行来源需补齐 | [Rules API](https://docs.github.com/en/rest/repos/rules) 明确只有对规则集有写权限的调用者才能取得该字段 |
| 指定 required check 来源 | 设计方向正确 | [Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) 说明安装权限、近期检查记录及已有 required check 等前提，保留 E-12 实测 |
| 合并提交默认信息 | 人工核对方案可行 | [Configuring commit merging for pull requests](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/configuring-commit-merging-for-pull-requests) 说明默认信息可以配置；本仓库实际设置仍需由后续 `--scope rules` 核实 |
| commit message 自动关闭 Issue | 第六版处理可接受 | [Linking a pull request to an issue](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue) 说明默认分支上的提交可以关闭 Issue，包含该提交的 PR 未必显示为关联 PR |
| 正文和侧栏关联 | 查询方向正确 | [GraphQL Pull requests](https://docs.github.com/en/graphql/reference/pulls) 与 [GraphQL Issues](https://docs.github.com/en/graphql/reference/issues) 支持保留手动关联，继续由 E-13、E-18 验证 |
| 探针分支上的 required CI | 当前配置需要澄清 | [Troubleshooting required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks) 明确 branch filtering 导致 required workflow 被跳过时可能阻塞合并，见 R6-09 |
| 私有 App、机器人账号的读取权限 | 必须实测 | 保留 E-1、E-2、E-5，并按 R6-08 增加逐角色的身份验收证据 |
| App 批准是否满足原生批准数 | 必须实测 | 保留 9.1 的权限决策表和 9.5 的恢复步骤 |
| 情况 B 的 conversation resolution | 必须实测 | 保留 E-7，不生效时不上第二步 |
| Environment 的分支限制 | 必须实测 | 保留 E-8，先用占位值验证，确认限制生效以后再放入真实凭据 |
| 同 SHA 的历史检查采信 | 必须实测 | 保留 E-15，补充重复结果、分组变化和不确定写入的恢复测试 |

### 合并前的关闭条件

| 编号 | 级别 | 需要完成的契约修订 |
| --- | --- | --- |
| R6-01 | P1 | 修正创建顺序与实际执行顺序混用的问题，确认替代运行确实执行了完整重算 |
| R6-02 | P1 | 将使用真实 Owner 令牌的设置比对脚本纳入可信执行边界 |
| R6-03 | P2 | 补齐 workflow runs 搜索及 Checks 历史查询上限的处理与恢复方式 |
| R6-04 | P2 | 解决分批计算与合并必须全量成功之间的容量冲突 |
| R6-05 | P2 | 补齐看板嵌套分页、写入预算和连续额度失败的处理 |
| R6-06 | P2 | 统一多种限流信号、跨运行退避和停止请求的规则 |
| R6-07 | P2 | 重新分组后确认新的写入对象，完善 PATCH 不确定结果及重复检查恢复 |
| R6-08 | P2 | 为每个登记角色提供独立的机器人账号验收证据 |
| R6-09 | P2 | 明确探针规则集是否包含六项 CI，保证审阅和对话探针可以独立判定 |
| R6-10 | P3 | 统一可信副本启动示例，准确说明 Python 导入范围，不阻塞批准 |
| R6-11 | P3 | 清理旧排序和重试文字，补充人工合并验收场景，不阻塞批准 |

本轮文档检查通过，Git 差异格式检查通过。可信副本的主要修订、输入数量边界、等待时间排序、PR 标题与合并提交规则、探针权限恢复，以及设置比对退出码的主体设计均可保留。

当前仍有 **2 项 P1 和 7 项 P2** 契约问题未闭环，维持需修改（CR）。完成上述九项阻塞修订并同步受影响的节点文档、ADR、流程说明和测试设计后，可以再次送审。

— ChatGPT（-astra），审阅方二