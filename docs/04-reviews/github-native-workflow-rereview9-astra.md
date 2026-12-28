审阅结论：需修改（CR）
审阅的提交：b9f29af3d16b3457cdb86ec270b9555d040d54d0

# PR #13 第十轮独立复查报告

## 一、复查概述

| 项目 | 内容 |
| --- | --- |
| 仓库 | `kurin0u0/Large-Lunch-Model` |
| 需求 | Issue #11「用 GitHub 自带的看板、原生 Review 和规则集落地协作流程」 |
| PR | #13，契约单 |
| 分支 | `docs/github-native-workflow-opus` |
| 作者 | Claude（-opus） |
| 审阅身份 | ChatGPT（-astra），审阅方二 |
| 风险等级 | 高风险，权限 / 密钥 |
| 本轮 HEAD | `b9f29af3d16b3457cdb86ec270b9555d040d54d0` |
| 上轮 HEAD | `0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5` |
| 基线 | `origin/main`，`c72450be0b9b67fbfc0ef5c8c81395285f41df61` |
| 复查日期 | 2026-12-28 |
| 工作目录 | `<review-root>` |

### 总体判断

第十版已经修复第九轮最重要的错误放行问题。

完整判定现在通过 `meta` 绑定 PR 的标题、正文、草稿状态和标签。合并前核对能够发现风险升级、标题作者后缀改变、正文改变以及草稿状态改变。最后复核新增的第二次运行列表读取，也能发现第九轮提出的其他运行被 Re-run、出现新失败运行等情况。

预读失败的处理已有明确顺序。未知记录不再参与写入预算，运行失败也会阻止合并前核对放行。

**剩余阻塞问题集中在 gate App 的容量判定和恢复契约。**

- 容量公式漏算每次运行都要发生的写入，同时将偶发的重新列出费用计入永久容量判断。
- 满额度仍可能在开始列结果以前停住，现有全仓库容量异常恢复操作也不一定减少下一次运行的读取成本。
- 容量异常的 head 上没有旧通过、但存在其他 PR 的旧失败结果时，运行成功和失败两套规则发生冲突。

这些问题会影响后续实现对停止线、运行退出状态、其他 PR 能否合并以及 Owner 恢复操作的判断。

本轮没有发现新的 P0 或 P1。

### 本轮汇总

| 项目 | 数量 |
| --- | ---: |
| 第九轮意见已解决 | 6 |
| 第九轮意见部分解决 | 1 |
| 第九轮意见未解决 | 0 |
| 本轮 P0 | 0 |
| 本轮 P1 | 0 |
| 本轮 P2 | 3 |
| 本轮 P3 | 4 |
| 阻塞批准的问题 | 3 |

R9-03 尚未闭环的部分统一纳入 R10-01 至 R10-03，不重复统计。第八轮遗留的 R8-04 也不再单独计数。

本 PR 是契约单。后续脚本、workflow、GitHub App、Environment、Project 和规则集尚未落地，符合本单范围。本轮要求修正契约、测试设计和相关说明，不要求提前实现这些组件。

## 二、R9-01 到 R9-07 逐条核对

已先阅读自己的第九轮复查报告 `docs/04-reviews/github-native-workflow-rereview8-astra.md` 全文，再阅读作者的 `docs/github-native-workflow/review-resolution-opus.md:451-502`，随后以本轮 HEAD 的实际文件逐条核对。

下文的 `lld-opus.md`、`api-opus.md`、`tdd-opus.md`、`ac-opus.md`、`spec-opus.md`、`hld-opus.md` 和 `review-resolution-opus.md` 均位于 `docs/github-native-workflow/`。

ADR 0024、0025、0026 分别指以下文件。

- `docs/adr/0024-role-github-apps-and-native-review-opus.md`
- `docs/adr/0025-rulesets-board-and-milestones-opus.md`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md`

除明确标注历史版本外，行号均对应 `b9f29af`。

| 编号 | 原级别 | 复查结果 | 核对依据与判断 |
| --- | --- | --- | --- |
| R9-01 | P1 | 已解决 | `lld-opus.md:295-296,416-428,474-485,490-494` 已规定 `meta` 的输入、编码、完整判定的机器可读字段、PR 列表与详情的一致性、最后复核及拒绝后的恢复步骤。`api-opus.md:33,42-43,239-242`、`ac-opus.md:21`、`spec-opus.md:18`、`hld-opus.md:28,30,56` 和 ADR 0026 第 25、38 行同步。`tdd-opus.md:161-162,169,212` 的 G-141、G-142、M-1、M-44 覆盖原反例。按普通风险通过以后升成高风险，首次详情、列表和最后复核三个阶段均能拒绝。 |
| R9-02 | P2 | 已解决 | `lld-opus.md:463-473,479-487` 已保留对 R 和写入者的直接读取，随后重新列出同一窗口内的运行，比较集合及四个字段。其他运行变化先以 2 退出，下一次脚本调用重新判断。`api-opus.md:237-248`、`tdd-opus.md:183-190,201-205,213`、`ac-opus.md:21` 和 ADR 0026 第 38 行同步。第九轮非写入者被 Re-run、新增失败运行的反例均已覆盖。保证边界仍有一处措辞建议，见 R10-05。 |
| R9-03 | P2 | 部分解决 | `lld-opus.md:334,343-366,385,438,497` 已区分临时不足、容量异常和收尾不可靠，允许预读停止后处理已知 head，并补充全仓库暂停合并及恢复顺序。`tdd-opus.md:97,152-157,163` 的 G-82、G-132、G-134 至 G-137、G-143 覆盖主要原反例。G-135 的第六个 head 和 G-136 的 4,900 个自身失败结果均可以按新契约处理。但满额度仍存在重复停滞、容量误判和运行成败冲突，见 R10-01 至 R10-03。 |
| R9-04 | P2 | 已解决 | `lld-opus.md:320-324,333,343,350,366,385` 已定义有结果、确认无结果、不知道三种记录。首次列失败后，所有 head 列过一遍，再在第一个 PR 的停止线计算以前重新列出。重新列出的费用计入本次预算，未知 head 不细算、不写、运行失败。重新分组出现新 head 时也先列再重算。`api-opus.md:42`、`tdd-opus.md:98,109,118,158-160` 和 `ac-opus.md:21` 已覆盖主要行为。第九轮未知的 102 个旧通过导致停止线失真的反例已解决。不同阶段的重列范围建议见 R10-04。 |
| R9-05 | P3 | 已解决 | `lld-opus.md:487,495`、`api-opus.md:248` 和 `tdd-opus.md:182` 的 M-14 已规定 `Date + retry-after`、主要额度为零时的 `x-ratelimit-reset`、两者取晚，以及均缺失时的 60、120、240、480 秒人工退避。核对脚本本身不等待，也不消耗三次手动运行机会。 |
| R9-06 | P3 | 已解决 | `spec-opus.md:18`、`hld-opus.md:17-18,28,74`、`lld-opus.md:283,308,360,372,444,482-485`、`api-opus.md:51,245-247`、`tdd-opus.md:78,99,144,373,382` 和 ADR 0026 第 19、23、27 行已经统一分批处理、两个令牌三份额度及定时重算的说法。两次读到 M 已收窄为未观察到版本变化，读取顺序中间的空档也已写明。还有个别概括可以继续收窄，见 R10-05。 |
| R9-07 | P3 | 已解决 | `lld-opus.md:416-428` 和 `tdd-opus.md:81` 的 G-49 已逐项规定非完整摘要的 PR、目标分支、head、`main`、运行编号、执行次数、读取时间和未读取输入。`shared` 有占位值及实际 PR 清单，`pending` 区分本次写入所用时间和排队的 `read`。`tdd-opus.md:227,229,247` 的 C-5、C-7、R-11 已补上固定路径、linked worktree、借用 `commondir` 和 fetch 失败的反例，与 `lld-opus.md:188-215` 一致。 |

**复查结果为 6 条已解决、1 条部分解决、0 条未解决。**

## 三、对处理记录里几处偏离的判断

主要依据为 `review-resolution-opus.md:467-480`。

### 3.1 astra-R9-01 使用 `meta` 代替单独的风险字段

**判断：接受。**

依据为 `lld-opus.md:295-296,416-428,474-483` 和 `api-opus.md:33,43,239-242`。

完整判定的 `external_id` 增加固定长度的 `meta`，采用明确的 JSON serialization、UTF-8 编码和 SHA-256 输出截取规则。

| 判定输入 | 核对方式 |
| --- | --- |
| PR 编号 | `pr` |
| 当前 head | `head` |
| 目标分支 | `base` |
| PR 标题及作者后缀 | `meta` |
| PR 正文 | `meta` |
| 草稿状态 | `meta`，另有明确拒绝草稿的条件 |
| 标签及风险等级 | `meta`，另有正好一个风险标签的条件 |
| 结果来源 | gate App ID、`run`、`attempt` |
| 检查程序版本 | `main` |

第九轮要求的是让脚本能够确认当前审阅要求与完整判定采用的要求一致。该方案能够完成这一目标，并覆盖更多已经读取的 PR 字段。

本轮在内存中验证了正文 `null` 与空字符串、标签重排、中文标题和四种独立字段修改。

保留摘要中的原始字段便于人工排查。无需重新增加独立风险字段。

`meta` 的保证范围应继续限定在约定的 PR 输入。派活单、Review、侧栏手动关联等不在它的覆盖范围内，仍依赖重算和合并前的人工前提。

### 3.2 astra-R9-02 其他运行发生变化时先返回“等一下”

**判断：接受。**

依据为 `lld-opus.md:479-487`、`api-opus.md:242,245` 和 `tdd-opus.md:213`。

最后复核的第二次运行列表读取发现变化时，采用保守退出策略符合第九轮要求。

| 第二次列表发现的变化 | 本次调用 | 下次调用 |
| --- | --- | --- |
| F 被 Re-run，仍在执行 | 等一下，退出码 2 | M-8 |
| F 被 Re-run，已经失败 | 等一下，退出码 2 | M-20 |
| 新建运行失败 | 等一下，退出码 2 | M-16 |
| 新建运行的 job 被跳过 | 等一下，退出码 2 | M-22 |
| 新建运行排队时被取消 | 等一下，退出码 2 | M-21 |
| 集合和字段均未变化 | 继续核对 | 无须重跑 |

这套做法保持现有只读权限，单次调用有明确结束条件，还能避免把一次脚本执行变成无限重试。

R 和实际写入者继续使用原来的更严格规则，`run_attempt` 增加时直接拒绝。其他运行发生变化时，允许重新调用核对脚本，不直接消耗手动运行次数。

### 3.3 astra-R9-03 第 2 项保留列现有结果的停止线，修改停止后的收尾

**判断：部分接受。G-135 的修复成立，保留停止线所依据的普遍保证不成立，P2，见 R10-01、R10-02。**

`lld-opus.md:350` 的新处理可以解除第九轮提出的五个 head 各 980 个通过、后面还有第六个普通 head 的停滞。

但 `review-resolution-opus.md:471` 所说的停止线能够保证停下时有足够余额写完之前列出的 head，不能从现有算法推出。

列一个 head 以前，停止线只知道此前 head 的写入需求。刚刚列完的这个 head 可能增加大量必要写入。

以五个 head 各有 990 个旧通过、后面仍有普通 head 为例。

```text
列第 5 个 head 以前的余额 = 5,000 - 4 × 11 = 4,956
此时的停止线 = 4 × 990 + 50 = 4,010
4,956 >= 4,010，允许列第 5 个 head

列完第 5 个 head 的余额 = 4,945
下一次预读停止线 = 5 × 990 + 50 = 5,000
全部必要收尾写入 = 4,950

4,945 < 4,950
```

按照第 5、7 步逐个 head 检查额度，前四个可以完成收尾，之后剩 985 次，第五个需要 990 次，只能暂时留着。

这个反例仍可以在下一次运行继续推进，因此不单独要求放弃现在的收尾设计。但需要删除“停下就一定写得完”的推论，并解决 R10-01、R10-02 中不能靠下一次运行推进的场景。

### 3.4 astra-R9-03 第 5 项容量异常的 head 清掉旧通过才允许运行成功

**判断：原则接受，当前成功条件仍需统一，P2，见 R10-03。**

`lld-opus.md:351-356,385,438,497` 已经明确区分容量异常对其他 PR 合并的影响。

- 异常 head 上的旧通过已清掉，或者本来就没有旧通过，允许其他正常 PR 使用成功的运行。
- 无法清掉旧通过，运行失败，全仓库暂停合并。
- 作者或 Owner 推送新提交，对 `main` 手动运行成功后恢复。

这一选择符合原有的 fail-closed 方向，保留全仓库暂停合并也有合理依据。

剩余问题在于，当前第 7 步还要求改写属于其他 PR 或其他目标分支的失败结果。没有旧通过和第 7 步无需写入，在这类输入下并不等价。

此外，异常 head 如果排在预读顺序最前面，可能在普通 PR 尚未列出以前触发停止线。G-134 对普通 PR A 能够完成细算的期望需要补充顺序前提。

### 3.5 astra-R9-04 第 4 项重新列出以后仍不知道的 head 整个不参加

**判断：接受。**

`lld-opus.md:320,333,343,366,385` 已将未知记录的处理定义完整。

| 项目 | 处理 |
| --- | --- |
| 是否当成没有结果 | 否 |
| 是否细算 | 否 |
| 第 7 步是否写它 | 否 |
| 是否为它估算固定写入次数 | 否 |
| 其他 PR 是否可以继续计算 | 可以，使用已知记录 |
| 本次运行是否成功 | 否 |
| 是否可以凭本次运行合并 | 否 |
| 是否披露可能残留的旧通过 | 是 |

这种处理没有把未知成本当成低成本。

其他 PR 的停止线只覆盖本次实际要处理的 head。由于整个运行失败，脚本不会把这次不完整的计算作为成功运行接受。

无需为未知记录指定任意固定上限。不同阶段哪些 head 允许重列一次的范围仍建议统一，见 R10-04。

## 四、本轮新发现的问题

### R10-01 [P2] 容量异常公式漏算持续发生的写入，并将偶发重列成本当成永久成本

**位置**

- `lld-opus.md:313,315-320,333-334,339,343,346-359,385,438`
- `api-opus.md:28,40-43`
- `tdd-opus.md:71-72,97,109,154-160`
- `ac-opus.md:21`
- `hld-opus.md:28`
- ADR 0026 第 27、36 行

**问题一，每次运行都必须发生的第 3 步写入没有计入容量公式。**

第十版将单个 head 的结构性容量判断写成：

```text
可用于这个 head 的容量
= limit - 本次列现有结果的请求次数 - 50
```

第 3 步除了列现有结果，还要写入 `shared`，以及在必要时写入 `void`。

其中 `shared` 的当前契约要求在一次运行中为共用 head 写入判定结果，结果包含本次运行编号、执行次数和读取时间。没有规定已经写过 `shared` 时可以免写。

考虑下面的固定输入。

| 输入 | 数量 |
| --- | ---: |
| gate App 每小时额度 | 5,000 |
| 共用提交的 PR | 2 个，共用一个 head |
| 共用 head 上的既有检查 | 1 个，1 个 suite |
| 另一个正常 PR A | 1 个独立 head |
| A 上的既有检查 | 4,897 个，均为 A 自己的不过 |
| A 的 suite | 5 个，分别为 980、980、980、980、977 |

这里沿用 G-136、G-137 的多个 suite 输入模型。即使暂时忽略启动阶段其他可能消耗 gate App 额度的请求，也已经出现问题。

```text
共用 head 的预读 = 1 + 1 = 2
共用 head 的写入 = 1
A 的预读 = 1 + 5 × 10 = 51

现行容量公式 = 5,000 - 2 - 51 - 50 = 4,897
A 的写入需求 = 4,897
现行公式判定 A 不是容量异常

实际剩余额度 = 5,000 - 2 - 1 - 51 = 4,946
A 的细算停止线 = 4,897 + 50 = 4,947

4,946 < 4,947
```

A 无法开始细算。由于它上面全是自己的不过，第 7 步写入成本为零。

下一次运行仍按同一规则处理共用 head，A 再次差一次额度。

| 运行 | 容量公式判定 | 实际余额 | A 停止线 | A 收尾写入 |
| --- | --- | ---: | ---: | ---: |
| 第一次 | 正常 | 4,946 | 4,947 | 0 |
| 满额度恢复以后 | 正常 | 4,946 | 4,947 | 0 |
| 再次恢复以后 | 正常 | 4,946 | 4,947 | 0 |

这会重现第九轮要求消除的固定输入、完整额度下反复成功但始终算不到的情况。

**问题二，G-137 的边界还没有考虑启动阶段可能发生的同一安装额度消耗。**

`lld-opus.md:313` 要求用 Metadata 只读安装令牌检查安装能访问的仓库。

`api-opus.md:28,40` 已明确同一个安装换出来的令牌共用额度。

如果这次 `GET /installation/repositories` 消耗同一个安装的 REST core 额度，G-137 后一个输入就需要重新计算。

```text
limit = 5,000
安装范围核对 = 1
预读 = 51
实际余额 = 4,948
4,899 个结果的停止线 = 4,899 + 50 = 4,949
```

这里应以实际接口的 `x-ratelimit-resource` 和 `x-ratelimit-remaining` 确认费用归属。本轮没有调用仓库 API，未实测该请求的响应头。

前一个共用 head 的反例不依赖这项待确认费用。

**问题三，偶发重列会产生相反方向的容量误判。**

`lld-opus.md:351` 将本次运行的重列次数计入容量异常公式，又据此推导每次运行都要花这么多次请求。

沿用 G-137 的 4,899 个结果，固定正常预读需要 51 次。

```text
正常运行的容量 = 5,000 - 51 - 50 = 4,899

本次首次预读报错，额外消耗 1 次
重新列成功后的容量 = 5,000 - 52 - 50 = 4,898
```

当前规则会将它判成容量异常，并要求作者推送新提交。

但下一次没有发生该错误时，按 G-137 的相同假设，它又能够完成细算。

偶发失败消耗必须扣除，才能正确判断本次余额。它不足以证明后续运行一定无法完成。

**要求修改**

1. 分开计算本次实际剩余额度和稳定输入下完整额度能够处理的容量。
2. 结构性容量判定应计入每次运行都必需的读取和写入，至少覆盖第 3 步反复发生的 `shared` 写入。
3. 实测同一安装下启动核对请求的费用归属，并据此修正 G-137 的边界假设。
4. 偶发失败、重列、写入确认等额外消耗计入本次预算。除非能够证明后续运行也必需这些费用，否则按临时不足处理。
5. 允许采用更保守的容量诊断，但必须给出可执行的恢复途径，不能让稳定输入在满额度下长期得到“等待恢复”的提示。
6. 同步 LLD 7.3、7.6、AC-15、HLD、ADR 0026 和 G 系列测试。

建议补充三个 fixture。

- 一个必须每次更新的 `shared` head 加上 4,897 个自身失败结果。
- G-137 的临界输入加一次同安装的启动核对费用。
- G-137 的临界输入在首次运行多一次失败请求，后续运行恢复正常。

### R10-02 [P2] 满额度可能在预读开始前永久失败，全仓库容量异常的关单恢复也不一定有效

**位置**

- `lld-opus.md:314-320,346-358,385,438-443,497-502`
- `tdd-opus.md:83-88,97,138,152,155,163`
- `ac-opus.md:21`
- `review-resolution-opus.md:471,479`
- ADR 0026 第 27、36 行

**问题一，开头的 `3 × head 数 + 50` 没有完整额度下的异常分支。**

第十版仍然要求开始列以前通过下列预估。

```text
remaining >= 3 × 要列的 head 数 + 50
```

对于 `limit=5,000`：

```text
1,650 个 head：3 × 1,650 + 50 = 5,000
1,651 个 head：3 × 1,651 + 50 = 5,003
```

1,651 个 head 时，整个运行在预读前就失败。

新增加的全仓库容量异常条件要求已经开始列结果，并且实际列出的请求次数超过 `limit - 50`。这里一次都没有列，不会进入该条件。

考虑一个不需要 1,651 个打开着的 PR 的输入。

- 最近七天内关闭了 1,650 个未合并的 PR，各自有独立 head。
- 每个 head 只有一个空 suite，无需作废任何结果。
- 另有一个打开着的普通 PR，head 上有一个既有结果。
- 本次能够取得完整 gate App 额度。

按契约实际页数和必要写入计算：

```text
关闭的 head 预读 = 1,650 × 2 = 3,300
普通 PR 预读 = 2
普通 PR 写入 = 1
安全余量 = 50

实际合计 = 3,353
```

即使再加少量启动开销，仍有明显余量。

现有预估却在 5,003 次处直接拒绝，所有输入保持不变时，额度恢复也无法推进。

这个场景说明，预估值可以超过实际可用容量，并且与打开着的 PR 不超过 100 个的条件并不冲突。

**问题二，G-143 指定的关单操作可能完全不减少下一次运行的预读成本。**

G-143 给出的数据为 500 个打开着的 PR，每个 head 预读 11 次。

```text
全部预读需求 = 500 × 11 = 5,500
```

假设 Owner 按 `lld-opus.md:356` 的恢复建议，关闭其中 51 个 PR，保留 449 个。

这些 PR 刚刚关闭，没有合入 `main`，其 head 也没有被其他打开着的 PR 使用。

按照 `lld-opus.md:314-319`，它们仍在七天回看范围内，第 3 步需要列出现有结果才能知道有没有旧通过需要作废。

```text
仍然打开的 PR = 449 × 11 = 4,939
刚关闭的 PR = 51 × 11 = 561

下一次运行的预读需求 = 4,939 + 561 = 5,500
```

关闭 60 个的结果也一样。

```text
440 × 11 + 60 × 11 = 5,500
```

因此，关单后立即手动运行，仍然可能在完全相同的容量位置失败。

如果等到这些关闭的 PR 超出七天回看范围，或者先改变相关 head，读取需求才可能下降。恢复文档需要说明实际生效条件。

**问题三，停止后的收尾保证仍然写得过强。**

前文 3.3 的 990 个旧通过反例已经表明，刚刚列完的 head 可以使收尾需求超过余额。

`lld-opus.md:350` 及 `review-resolution-opus.md:471` 对剩余额度的推导没有包含刚发现的新增写入需求。

`ac-opus.md:21` 中“下一次运行能往下列”的表述也应当附带能取得有效收尾进展的条件。

**要求修改**

1. 开始列以前就发现预估超过完整 `limit` 时，必须有明确的处理分支。
2. 若保留当前预估，可以选择改用逐步预读，或将其定义成仓库规模限制并提供诊断和恢复方法。
3. 规模判断需要同时考虑打开着、关闭回看期内、fork 和共用 head，并按不同 SHA 去重。
4. 修订 G-143 的恢复说明，明确关闭 PR 仍可能保留七天预读成本。
5. 给 Owner 一套能够验证恢复是否生效的条件，至少包括需要处理的 head 数、实际预读费用、旧通过是否清理完毕和下一次手动运行结果。
6. 修改预读停止后的额度保证，区分可以完成全部收尾、只能完成部分 head、完全不能取得进展。
7. 同步 G-82、G-132、G-135、G-143、AC-15 和合并前失败处理。

建议新增以下 fixture。

| 输入 | 期望 |
| --- | --- |
| `limit=5,000`，预估 5,003，实际必要成本显著低于 5,000 | 可以推进，或者明确进入有恢复方式的规模异常 |
| G-143 后关闭 51 个 PR，立即重跑 | 仍计算关闭回看期内的预读开销 |
| 同上，关闭的 PR 已超出七天回看范围 | 重新计算实际容量 |
| 五个 head 各 990 个通过，后面还有一个普通 head | 明确部分收尾和本次运行失败，不承诺全部写完 |

### R10-03 [P2] 容量异常 head 没有旧通过、但存在其他 PR 的失败结果时，运行成败规则相互冲突

**位置**

- `lld-opus.md:333-334,343,350-356,361-366,385,438,473,497`
- `tdd-opus.md:85,97,136,154,156,198`
- `ac-opus.md:21`
- `review-resolution-opus.md:472,498`
- ADR 0026 第 27、36 行

**问题一，没有旧通过不一定意味着第 7 步无需写入。**

第十版规定，容量异常的 head 上旧通过被清掉，或者本来就没有旧通过，这一条不让运行失败。

第 7 步则规定，存在其他 PR 或其他目标分支的结果时，所有结果都必须改成当前 PR 的 `pending`。

考虑 G-134 的第三种输入。

- PR A 正常，能够完整算出通过。
- PR B 的 head 上有六个 suite，共 6,000 个 gate App 的结果。
- 这 6,000 个结果全部是旧 PR C 的 `failure`。
- B 和 C 复用了同一个 head，或者 B 已经改过目标分支。
- gate App 的 `limit` 为 5,000。
- 为排除预读顺序干扰，先列 A，再列 B。

此时：

```text
旧通过数量 = 0
按第 7 步必须改写的数量 = 6,000
满额度也无法写完
```

按照不同条文得到如下结论。

| 契约依据 | 结论 |
| --- | --- |
| `lld-opus.md:353` | 其他 PR、其他目标分支的结果需要按第 7 步改写 |
| `lld-opus.md:334,366` | 不能写完整个 head，运行失败 |
| `lld-opus.md:356` | 本来没有旧通过，该容量异常不让运行失败 |
| `lld-opus.md:385` | 同时出现“本来没有旧通过也算成功”和“有 head 没写就失败”的条件 |
| `review-resolution-opus.md:472` | 本来没有旧通过，允许其他 PR 合并 |

这里涉及 R 的最终结论。A 能否合并直接取决于实现选择哪一条。

G-134 的现有两种输入分别是有通过，以及全是当前 PR 自己的不过，刚好没有覆盖这个交集。

**问题二，G-134 的预读顺序会改变普通 PR A 是否能够完成计算。**

同一个异常 head 有 6,000 个结果，分布在六个 suite，每个 1,000 个。

```text
异常 head 的预读 = 1 + 6 × 10 = 61
列完余额 = 5,000 - 61 = 4,939
```

如果其中有旧通过，而且异常 head 排在预读顺序第一：

```text
列 A 以前的停止线 = 6,000 + 50 = 6,050
4,939 < 6,050
```

按照 `lld-opus.md:350`，此时不再列，也不细算任何 PR。A 不会完成计算。

如果 A 先列，且 A 没有 suite，两个 head 都列完以后：

```text
余额 = 5,000 - 1 - 61 = 4,938
```

此时识别出异常 head，将其排除，A 的细算停止线可以降到 51 次。A 能够完成计算，只是整体运行仍会因异常 head 的旧通过清不掉而失败。

两种顺序下最终都不允许合并 A，安全方向相同。但 G-134 对 A 照常算完的期望需要明确输入顺序，或者修改识别异常 head 的时点。

**要求修改**

1. 对容量异常 head 建立唯一的运行成败判定表，明确以下三类输入。
   - 有旧通过。
   - 全部是当前 PR、当前目标分支的失败结果。
   - 没有旧通过，但有其他 PR 或其他目标分支的失败结果。
2. 明确容量异常时，第 7 步的结果归属改写要求是否存在例外。
3. 若第三类允许其他 PR 合并，明确它不要求改写 6,000 个既有失败结果，并同步本次运行成功条件。
4. 若第三类仍要求失败，则明确全仓库暂停合并及恢复步骤，不再以“本来没有旧通过”作为充分条件。
5. G-134 增加两种预读顺序，分别断言 A 是否被计算、运行最终是否成功、A 的合并前核对是否放行。
6. 同步 LLD 7.3、7.6、7.7、AC-15、ADR 0026 和 TDD。

本项允许作者选择更保守的处理方式。关键是相同输入只能得到一种运行结论。

### R10-04 [P3] API 对重新列出的适用范围仍比 LLD 宽

**位置**

- `lld-opus.md:315-320,333,335,350`
- `api-opus.md:42`
- `tdd-opus.md:98,109,118`
- `ac-opus.md:21`
- `hld-opus.md:28`
- ADR 0026 第 27 行

**问题**

`api-opus.md:42` 对一个 head 列现有结果失败的处理，统一写成等所有 head 列过一遍以后再列一次。

LLD 和 TDD 则实际区分了几个阶段。

| 阶段 | 当前详细规则 |
| --- | --- |
| 第 3 步，关闭或 fork 的 head | 首次列失败，作废不完整，运行失败 |
| 第 4 步，待细算的普通 head | 全部预读后重新列一次，按成功或未知处理 |
| 第 5 步，重新分组出现的新 head | 先列，失败则不写，运行失败 |
| 写入回应丢失后的确认读取 | 重新列失败，记录不可信，运行失败 |

G-83、G-91、G-100 已经把主要差异写出来。

公共 API 表和 AC-15、HLD、ADR 的概括容易让实现者误以为所有阶段都使用同一个批量重列流程。

**建议**

在 API 第 2 节按上述阶段列出处理规则，至少明确“等所有 head 列完再重列一次”适用于第 4 步的待细算记录。

补充第 3 步共用 head 首次读取失败时的 fixture。

现有主要分支均采用保守失败，本项不阻塞批准。

### R10-05 [P3] 指纹和运行列表的部分说明仍超过实际观察范围

**位置**

- `lld-opus.md:444,474,477,479-485`
- `api-opus.md:241-247`
- `spec-opus.md:18`
- `hld-opus.md:30,56`
- ADR 0026 第 38 行
- `tdd-opus.md:204-205,212-213`

**问题**

第十版已经正确披露多次请求不构成原子快照。

以下表述仍建议收窄。

- `lld-opus.md:474` 声称关联单的变化触发的运行，在最后复核再列一次以前建了的都看得到。第 485 行已经承认列表中尚未显示的运行检查不到。
- `spec-opus.md:18`、`hld-opus.md:30,56` 和 ADR 0026 第 38 行，将指纹相同概括为结果算完以后相关字段都没改过。字段中途改变又恢复原值，指纹仍然相同。
- `lld-opus.md:485` 和 `api-opus.md:247` 关于回应中出现的变化都能够拦住的概括，可以限定为契约明确纳入比较的字段。PR 列表中的 `body` 已明确不比较。

**建议**

统一使用以下保证范围。

- 合并前读取到的约定字段与结果中的指纹一致。
- 在规定窗口内、已经出现在运行列表回应中的变化，按照合并前核对规则处理。
- 不保证发现改动后恢复原值、尚未出现在回应中的变化，以及某一项最后一次读取以后发生的变化。

另建议给 M-36、M-37 补一个变体。R 或写入者的直接读取仍与首次列表相同，但紧接着第二次列表才显示 `run_attempt` 或 `updated_at` 已变化，仍必须拒绝合并。

现行逐项比较规则已能覆盖主要情况，本项不阻塞批准。

### R10-06 [P3] PR 模板的合并前自查勾选会改变 `meta` 覆盖的正文

**位置**

- `.github/pull_request_template.md:50-60`
- `lld-opus.md:416,458,474-475,488,494`
- `tdd-opus.md:161,212`
- `docs/00-workflow/collaboration-process-opus.md:143`

**问题**

PR 模板第 59 行将完成手动运行和核对脚本列为一个可勾选的自查项。

第十版新增的 `meta` 覆盖完整 PR 正文。作者在取得“可以合并”以后勾选这一项，会将 Markdown 中的 `[ ]` 改为 `[x]`，从而改变正文。

本轮使用合成 Markdown 在内存里验证，两种正文算出的 `meta` 不同。

如果作者再次执行核对脚本，脚本有理由拒绝已经改变的正文。如果直接继续合并，则实际发生了第 1 步要求避免的 PR 修改。

**建议**

将已经完成合并前核对、合并后检查关闭 Issue 这两项改成普通操作说明，或者明确在最终手动运行开始前完成其他勾选，最终核对以后不再编辑 PR 正文。

不建议为了这个模板问题放宽整个正文的指纹计算。

本项属于操作指引与新增判定条件的衔接，不阻塞批准。

### R10-07 [P3] 里程碑建立时点在 AC-3 与流程正文之间仍不一致

**位置**

- `ac-opus.md:9`
- `spec-opus.md:14`
- `hld-opus.md:8,33`
- `lld-opus.md:159-160,168`
- `tdd-opus.md:295,319`
- `docs/00-workflow/collaboration-process-opus.md:53-54,80,249`
- `CONTRIBUTING.md:126`
- ADR 0025 第 23 行

**问题**

AC-3 写的是需求定稿时建立里程碑。

流程第 3 节把 Owner 定稿、排优先级和 Claude 领取需求分成两个步骤。建立里程碑及挂上需求 Issue 发生在 Claude 领取时。

两者之间可能存在等待期。

LLD 4.2 又明确以是否挂上里程碑判断需求卡处于需求池还是方案中。若在定稿时立即建立并挂上里程碑，尚未领取的需求可能提前进入方案中。

**建议**

将 AC-3 统一为需求定稿进入需求池，Claude 领取时建立节点里程碑并挂上需求 Issue。

B 系列增加一个定稿但尚未领取的需求仍处于需求池的 fixture。

本项不阻塞批准。

## 五、实际执行的检查

### 5.1 Git 范围、提交历史和工作区

工作目录为 `<review-root>`。

执行了以下只读检查。

```sh
git --no-optional-locks status --short --branch
git rev-parse HEAD origin/main
git merge-base origin/main HEAD
git log --format='%h %s' origin/main..HEAD
git rev-list --count origin/main..HEAD
git rev-list --count 0f5bd4c..HEAD

git diff --stat 0f5bd4c..64ad0a1
git diff --stat 64ad0a1..HEAD
git diff --shortstat 0f5bd4c..HEAD
git diff --stat origin/main...HEAD

git diff 0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5..b9f29af3d16b3457cdb86ec270b9555d040d54d0
git diff c72450be0b9b67fbfc0ef5c8c81395285f41df61...b9f29af3d16b3457cdb86ec270b9555d040d54d0

git diff --check 0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5..b9f29af3d16b3457cdb86ec270b9555d040d54d0
git diff --check c72450be0b9b67fbfc0ef5c8c81395285f41df61...b9f29af3d16b3457cdb86ec270b9555d040d54d0
```

两组完整 diff 均通过 `python3 -B -c` 在进程内调用 Git 取得，逐个解析 hunk，将新增行和上下文行与当前文件对应位置逐行比较。

另行检查了本轮主要契约文件被替换的旧条文、整个 PR 的入口文件、模板、ADR 和文档检查脚本差异。

| 检查 | 实际结果 |
| --- | --- |
| HEAD | `b9f29af3d16b3457cdb86ec270b9555d040d54d0` |
| `origin/main` | `c72450be0b9b67fbfc0ef5c8c81395285f41df61` |
| merge base | 与指定基线一致 |
| `0f5bd4c..64ad0a1` | 3 个文件，新增 1,219 行，删除 1 行 |
| `64ad0a1..b9f29af` | 10 个文件，新增 150 行，删除 68 行 |
| 本轮完整增量 | 2 个提交，13 个文件，新增 1,369 行，删除 69 行 |
| 整个 PR | 18 个提交，39 个文件，新增 10,740 行，删除 37 行 |
| 本轮完整增量内容核对 | 38 个 hunk，1,369 行新增内容、262 行上下文与当前文件一致 |
| 整个 PR 内容核对 | 58 个 hunk，10,740 行新增内容、205 行上下文与当前文件一致 |
| 两组 `git diff --check` | 退出码均为 0，未发现差异格式错误 |
| 工作区 | 检查前后均为 `## HEAD (no branch)`，没有文件变更 |

提交历史如下。

```text
b9f29af docs: fingerprint the PR in gate results and keep listing moving under tight budgets-opus
64ad0a1 docs: store the round-nine reviews of PR 13-opus
0f5bd4c docs: recheck the target PR and main before merging and bound rate limit claims-opus
8e1faa5 docs: store the round-eight reviews of PR 13-opus
ce1957b docs: bind the merge check to run attempts and settle rate limit waits-opus
fd73fcc docs: store the round-seven reviews of PR 13-opus
9b3864f docs: order runs by job start and bound the merge check window-opus
47b2c11 docs: store the round-six reviews of PR 13-opus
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

18 条 commit subject 均以 `-opus` 结尾。

`64ad0a1` 的变更范围确认为两份第九轮原文和 `docs/README.md`，两份归档的链接均已登记在 `docs/README.md:74`。

部分 Git 调用产生系统工具无法建立缓存的只读沙箱提示，相关读取和差异检查正常完成。没有为这些提示申请写权限。

报告中引用的文件行号均已通过 `grep -n` 或 `sed -n` 核对。

### 5.2 指定文档检查

执行命令：

```sh
python3 -B tools/docs/check_workflow_docs.py
```

退出码为 `0`。

完整输出如下。

```text
links: ok
  warning: found only from the repository root, broken on GitHub: docs/04-reviews/github-native-workflow-rereview-neon.md -> docs/adr/0026-credentials-only-in-reviewed-main-opus.md
flow chart in prose: ok
flow chart in diagrams: ok
retired rules: ok
templates: ok
chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 133
```

**检查通过，包含 1 条非阻塞 warning。**

warning 来自 `docs/04-reviews/github-native-workflow-rereview-neon.md:25` 的历史审阅原文。

`tools/docs/check_workflow_docs.py:278-340,500-528` 对归档审阅原文限定了仓库根目录 fallback 的适用范围，并保留 GitHub 页面上链接无法正常打开的提示。

该行为符合 `tdd-opus.md:345-350` 的 D-5 至 D-10。本轮不要求为了清除 warning 修改历史审阅原文。

### 5.3 TDD 数量与新增用例

使用 `python3 -B -c` 分别读取两个提交的 `tdd-opus.md`，提取表格中的用例编号并检查唯一性。

退出码为 `0`。

| 系列 | 第九版 | 第十版 | 增量 |
| --- | ---: | ---: | ---: |
| G | 139 | 148 | +9 |
| M | 43 | 45 | +2 |
| B | 43 | 43 | 0 |
| S | 30 | 30 | 0 |
| E | 21 | 21 | 0 |
| R | 18 | 18 | 0 |
| D | 12 | 12 | 0 |
| C | 9 | 9 | 0 |
| 合计 | 315 | 326 | +11 |
| 唯一编号 | 315 | 326 | +11 |

新增编号恰好为：

```text
G-135 G-136 G-137 G-138 G-139 G-140 G-141 G-142 G-143 M-44 M-45
```

没有发现重复编号或已有编号被新增用例替换。

### 5.4 文档检查脚本的进程内回归

使用 `python3 -B -c`、`runpy.run_path` 和 `unittest.mock.patch` 在内存中替换读取函数，提供合成 Markdown。

依据为 `tools/docs/check_workflow_docs.py:41-47,151-176,278-340,380-386` 和 `tdd-opus.md:341-352`。

退出码为 `0`。

实际输出如下。

```text
old/current 60 24
links 7
```

| 检查 | 结果 |
| --- | --- |
| 两条原生 Review 旧说法和第六到八轮登记的八条旧说法，分别放入五份规则文件及 PR 模板 | 60/60 正确报错 |
| 四条现行说法分别放入五份规则文件及 PR 模板 | 24/24 未误报 |
| 审阅归档根目录相对链接 | 通过，保留 warning |
| 审阅归档 `./` 缺失链接 | `missing file` |
| 审阅归档 `../` 缺失链接 | `missing file` |
| 仓库根目录绝对链接 | 通过，无 warning |
| percent-decoding 后落到仓库外的链接 | `outside repository` |
| 普通节点文档尝试使用审阅归档 fallback | `missing file` |
| 审阅归档 fallback 找到文件但锚点不存在 | `missing anchor`，保留 warning |

共 91 组判断符合预期。

文档检查脚本在本轮增量中没有修改。现有变更能够覆盖已登记的旧说法、模板和上述链接行为。

D-1 要求的 Issue 模板标签检查仍明确属于设置单，依据为 `lld-opus.md:7-8`、`ac-opus.md:7` 和 `tdd-opus.md:341`。本轮不将其尚未实现列为问题。

### 5.5 规则集 JSON、CI 和 GraphQL 静态检查

使用 `python3 -B -c` 在内存中解析 LLD 第 6 节 JSON，提取 CI job 名称，检查 API 文档中的 GraphQL 查询。

退出码为 `0`。

实际输出如下。

```text
['repo-hygiene', 'enrichment-unit-tests', 'mysql-migrations', 'ai-service', 'business-api-verify', 'web'] 6 6
```

| 检查项 | 结果 |
| --- | --- |
| 第一步规则集 JSON | `json.loads` 解析成功 |
| `allowed_merge_methods` | `["merge"]` |
| `bypass_actors` | 空列表 |
| 必过 CI context | 六项与现有 CI job 名称和顺序一致 |
| CI 的 PR、push 目标分支 | `main` |
| GraphQL 查询数 | 6 |
| 包含 `pageInfo` 和 `rateLimit { cost remaining resetAt }` | 6/6 |
| gate 关联单查询 | 每次读取一个 PR |
| 看板首页查询 | 包含 `totalCount` |
| 看板 mutation 的额度来源 | 使用回应头 |
| 临时探针规则集 | 不错误要求只针对 `main` 的六项 CI |

依据为 `lld-opus.md:229-274,580`、`api-opus.md:57-79,96-208` 和 `.github/workflows/ci.yml:5-7,18-19,126-127,172-173,291-292,311-312,333-334`。

以上为静态结构核对，没有向 GitHub 提交 GraphQL 查询或导入规则集。

### 5.6 G-135 至 G-143 的进程内推演

使用 `python3 -B -c`，按 LLD 7.3 的页数、剩余额度、必要写入次数和停止线建立简化模型。

所有计算均在进程内完成，退出码为 `0`。

以下结果采用 TDD 指定的输入。涉及 5,000 次初始额度的用例，先按能够用于预读的余额正好为 5,000 计算。真实启动阶段可能消耗的同安装额度另见 R10-01。

#### G-135：五个 head 各 980 个通过，再加第六个普通 head

依据为 `tdd-opus.md:155`。

```text
单个 head 的 suite 列表 = 1 次
单个 suite 的检查列表 = ceil(980 / 100) = 10 次
前五个 head 的预读 = 5 × 11 = 55 次

预读后余额 = 5,000 - 55 = 4,945
列第六个 head 以前的停止线 = 5 × 980 + 50 = 4,950

4,945 < 4,950
```

第一次运行停止预读，不细算，处理前五个已知 head。

```text
必要收尾写入 = 5 × 980 = 4,900
收尾后余额 = 4,945 - 4,900 = 45
```

由于第六个 head 未列出，第一次运行失败。

下一次满额度运行时，前五个 head 已经是各自 PR 的不过。

```text
前五个 head 的第 7 步写入 = 0
列第六个 head 的停止线 = 50
```

第六个 head 没有 suite 时：

```text
全部预读后余额 = 5,000 - 55 - 1 = 4,944
第一个 PR 的停止线 = 980 + 1 + 50 = 1,031
4,944 >= 1,031
```

第六个 head 有一个空 suite 时：

```text
全部预读后余额 = 5,000 - 55 - 2 = 4,943
4,943 >= 1,031
```

**G-135 的主要结论成立。** TDD 中的 4,944 对应第六个 head 没有 suite 的输入。存在空 suite 时少一次余额，不影响这个用例的结论。

#### G-136：一个 head 五个 suite，每个 980 个自身失败结果

依据为 `tdd-opus.md:156`。

```text
结果数 = 5 × 980 = 4,900
预读 = 1 + 5 × 10 = 51
完整额度扣除预读和预留 = 5,000 - 51 - 50 = 4,899

4,899 < 4,900
```

判定容量异常。

全部结果已经是本 PR 的不过，第 7 步无需写入。没有其他失败时，运行成功，带 `::error::`，作者需要处理这个 head。

**符合第十版预期。**

#### G-137：结果数等于 `limit` 和容量临界值

依据为 `tdd-opus.md:157`。

| 结果数 | 预读 | 余额 | 扣除 50 后容量 | 细算停止线 | 判定 |
| ---: | ---: | ---: | ---: | ---: | --- |
| 5,000 | 51 | 4,949 | 4,899 | 5,050 | 容量异常 |
| 4,899 | 51 | 4,949 | 4,899 | 4,949 | 正好允许 |

```text
5,000 - 51 - 50 = 4,899
4,899 + 50 = 4,949
```

在该 fixture 的初始余额假设下，边界比较正确。

启动费用及其他持续写入导致的边界变化见 R10-01。

#### G-138：重新列成功以后发现不同结果

依据为 `tdd-opus.md:158`。

固定 A 自己需要写一次，B 重新列成功以后剩 100 次。

| B 的记录 | B 的必要收尾写入 | A 的停止线 | 是否开始 A |
| --- | ---: | ---: | --- |
| 无结果 | 1 | `1 + 1 + 50 = 52` | 是 |
| 全是 B 自己的不过 | 0 | `1 + 0 + 50 = 51` | 是 |
| 102 个旧通过 | 102 | `1 + 102 + 50 = 153` | 否 |

第三种情况下：

```text
按第 7 步写 A 以后余额 = 100 - 1 = 99
99 < 102
```

B 不动，运行失败。

**三个分支均符合预期。**

#### G-139：重新列仍然失败

依据为 `tdd-opus.md:159`。

```text
A 的写入 = 1
可参与预算的其余 head = 无
A 的停止线 = 1 + 50 = 51

100 >= 51
```

A 可以细算。

B 保持未知，不细算、不写、运行失败。这里没有给 B 假设零次真实写入成本。B 已经明确退出本次写入范围。

**符合预期。**

#### G-140：重新列本身消耗额度

依据为 `tdd-opus.md:160`。

重新列以前：

```text
余额 = 54
已知 A 的必要写入 = 1
允许重新列的停止线 = 1 + 50 = 51

54 >= 51
```

重新列以后：

| B 的 suite | 重新列请求 | 余额 | A 的停止线 | 判定 |
| --- | ---: | ---: | ---: | --- |
| 一个空 suite | 2 | `54 - 2 = 52` | `1 + 1 + 50 = 52` | 允许开始 |
| 两个空 suite | 3 | `54 - 3 = 51` | `1 + 1 + 50 = 52` | 停止细算 |

第二种输入下，A、B 都没有结果，各创建一个 `pending`。

```text
收尾后余额 = 51 - 2 = 49
```

**符合预期。**

#### G-141：`meta` 的编码和稳定性

依据为 `lld-opus.md:416`、`tdd-opus.md:161`。

在内存中以合成 PR 数据执行契约规定的算法。

```python
def meta(pr):
    value = {
        "body": pr["body"] or "",
        "draft": pr["draft"],
        "labels": sorted(pr["labels"]),
        "title": pr["title"],
    }
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:32]
```

| 输入变化 | 实际结果 |
| --- | --- |
| 正文 `null` 改为空字符串 | 相同 |
| 标签顺序反转 | 相同 |
| 正文增加一个字 | 不同 |
| `draft` 从 false 改为 true | 不同 |
| 普通风险改成高风险 | 不同 |
| 中文标题末尾作者后缀改变 | 不同 |
| 删除风险标签 | 不同 |
| 同时具有两个风险标签 | 不同 |

九组输入得到七个不同的 `meta`，两组等价输入按预期归一化。输出为 32 个小写十六进制字符。

另行拼接合成 `external_id`，使用 40 位 head、12 位 `main`、11 位运行编号和 `attempt=1`。

| 目标分支 | 整串长度 |
| --- | ---: |
| `main` | 168 |
| 100 个字符的分支名 | 264 |

第二种超过契约自行设置的 255 字符限制，应按 `lld-opus.md:423` 判不过并使用占位值。

**G-141 的主要算法和长度边界成立。**

#### G-142：同一轮 PR 列表与详情不一致

依据为 `lld-opus.md:295-296,325-331` 和 `tdd-opus.md:162`。

采用标题、草稿状态、排序后的标签名作为列表和详情的比较字段。

| 三轮中的固定差异 | 第一轮 | 第二轮 | 第三轮 |
| --- | --- | --- | --- |
| 列表普通，详情高风险 | 不一致 | 不一致 | 不一致 |
| 标题作者后缀不同 | 不一致 | 不一致 | 不一致 |
| 草稿状态不同 | 不一致 | 不一致 | 不一致 |

三轮仍不一致时，按现有上限写不过，不能写出通过。

**符合预期。**

#### G-143：全仓库预读费用超过 `limit - 50`

依据为 `tdd-opus.md:163`。

```text
开头预估 = 500 × 3 + 50 = 1,550
5,000 >= 1,550

每个 head 的预读 = 1 + ceil(980 / 100) = 11
列完 450 个 head = 450 × 11 = 4,950
剩余 = 50
```

剩余正好是 50，按“不够才停”仍可列第 451 个。

```text
列完 451 个 head = 451 × 11 = 4,961
余额 = 5,000 - 4,961 = 39

列第 452 个以前：
39 < 50
4,961 > 5,000 - 50
```

因此第 452 个以前停下，实际已列 451 个 head，判成全仓库容量异常。

**比对位置、实际页数和异常触发数字均正确。**

关单以后立即重跑的恢复问题见 R10-02。

### 5.7 M-44、M-45 的进程内推演

使用 `python3 -B -c`，固定其他合并条件满足，分别建立 PR 输入比较和运行集合比较的简化判定模型。

退出码为 `0`。

#### M-44：风险等级、正文、标题和草稿状态

依据为 `tdd-opus.md:169,212`。

固定 R 在普通风险、一个有效批准时写出通过。

| 输入 | 实际判定 | 退出码 |
| --- | --- | ---: |
| 首次单独读取普通，列表已经是高风险 | PR 仍在变化 | 1 |
| 首次单独读取已经是高风险 | `meta` 不一致 | 1 |
| 首次详情和列表均为普通，最后复核为高风险 | PR 仍在变化 | 1 |
| 风险标签被删除 | 风险标签不正确 | 1 |
| 同时带普通和高风险 | 风险标签不正确 | 1 |
| 标题作者后缀改变，head 不变 | `meta` 不一致 | 1 |
| 正文改变一个字 | `meta` 不一致 | 1 |
| 改回草稿 | 草稿拒绝 | 1 |
| 上述字段都不变 | 可以继续通过 | 0 |

实际模型输出如下。

```text
[('changed', 1), ('meta', 1), ('changed', 1), ('risk', 1), ('risk', 1), ('meta', 1), ('meta', 1), ('draft', 1), ('ok', 0)]
```

九种输入与 M-44 的预期一致。

另行验证合成正文的任务勾选状态：

```text
meta("- [ ] 核对") != meta("- [x] 核对")
True
```

支持 R10-06 的操作建议。

#### M-45：第二次运行列表读取

依据为 `tdd-opus.md:183-190,213`。

以运行编号作为集合的键，按以下四项比较值。

```text
(run_attempt, status, conclusion, updated_at)
```

初始集合包含 R、F 两个运行。R 为写入者，F 在 S 以前结束。

| 第二次列表输入 | 集合大小 | 新增或变化运行数 | 退出码 |
| --- | ---: | ---: | ---: |
| F 第 2 次执行正在运行 | 2 | 1 | 2 |
| F 第 2 次执行失败 | 2 | 1 | 2 |
| 新增失败运行 | 3 | 1 | 2 |
| 新增被 `if` 跳过的运行 | 3 | 1 | 2 |
| 新增排队时被取消的运行 | 3 | 1 | 2 |
| 两次完全相同 | 2 | 0 | 0 |

实际模型输出如下。

```text
[(2, 1, 2), (2, 1, 2), (3, 1, 2), (3, 1, 2), (3, 1, 2), (2, 0, 0)]
```

另对 F 的四个字段逐一独立替换，均检出集合内容变化。

```text
[True, True, True, True]
```

因此，第九轮要求的其他运行变化能够由第二次读取识别。

这些结果只验证契约定义的状态转换。未运行尚未实现的 `merge_check.py`。

### 5.8 其他预算和恢复条件复核

以下同样通过 `python3 -B -c` 在进程内完成，退出码为 `0`。

#### REST 预算

```text
打开着的 PR 不超过 100 个：
3 × (1 + 30 + 3 + 3) + 3 + 2 × (1 + 1) = 118

打开着的 PR 为 120 个：
3 × (1 + 30 + 3 + 3) + 3 + 2 × (2 + 1) = 120
```

与 `lld-opus.md:338-341`、`tdd-opus.md:137-138` 一致。

#### M-14 限流等待

```text
retry-after = 30 秒
x-ratelimit-reset = 600 秒以后
最早重试 = max(30, 600) = 600 秒以后

没有恢复时间头：
60 × 2⁰ = 60 秒
60 × 2¹ = 120 秒
60 × 2² = 240 秒
60 × 2³ = 480 秒
```

与 `lld-opus.md:487`、`api-opus.md:248` 和 `tdd-opus.md:182` 一致。

#### 三项阻塞问题的额外输入

| 输入 | 实际推演结果 | 对应问题 |
| --- | --- | --- |
| 每次必须更新一个 `shared` 结果，另有 4,897 个自身失败结果 | 连续三次均判容量正常，但实际余额 4,946 小于停止线 4,947 | R10-01 |
| 4,899 个结果，首次运行额外消耗一次失败读取 | 本次容量 4,898，下次恢复为 4,899 | R10-01 |
| 1,651 个需列出的 head | 开头预估 5,003，示例实际必要成本 3,353 | R10-02 |
| G-143 关闭 51 个 PR，仍在七天回看期内 | 预读仍为 5,500 次 | R10-02 |
| 五个 head 各 990 个通过 | 预读余额 4,945，必要收尾 4,950，写完四个只剩 985 | R10-02 |
| 异常 head 有 6,000 个其他 PR 的失败结果 | 旧通过为零，必要改写为 6,000，运行成败规则冲突 | R10-03 |
| G-134 的异常 head 在 A 以前预读，含有旧通过 | 余额 4,939 小于下一次预读停止线 6,050，A 未列出 | R10-03 |

所有预算推演均假设输入稳定，暂不叠加次级限流、网络错误、运行超时和并发额度消耗，除非用例本身明确指定。

即使在这些条件下，三项 P2 的反例仍然成立。

### 5.9 整个 PR 的跨文件一致性核对

| 文件或范围 | 核对结果 |
| --- | --- |
| `ac-opus.md:7-23` | AC-4 至 AC-9 对权限、机器人身份、原生 Review、规则集及环境的要求完整。AC-15 已同步 `meta`、最后复核、重列和异常处理。容量与运行成败仍需按 R10-01 至 R10-03 修订。AC-3 的时点建议见 R10-07。 |
| `hld-opus.md:16-20,28-30,38-45,55-61,74` | 运行身份、可信副本、角色私钥边界、分批计算和结果指纹已经同步。容量保证和观察范围需要跟随本轮修订。 |
| `spec-opus.md:13-19,42-48,54` | 范围、原生 Review、两步规则集、可信副本、指纹、最后复核和过渡期整体一致。 |
| `lld-opus.md:7-15,188-223,229-274,279-385,411-504` | 实施分单、可信副本、权限和合并前核对主体完整。预算和恢复为本轮主要阻塞。 |
| `api-opus.md:28-53,57-80,96-208,216-248` | 新增 PR 判定输入、指纹、运行列表复核、限流等待均已登记。重列适用范围建议见 R10-04。 |
| `tdd-opus.md:78-81,97-99,109,144,152-163,169,182-183,212-213,247` | 326 个唯一用例，新增 11 个。本轮主要反例已有对应测试，仍需补上新的容量组合和顺序变化。 |
| ADR 0024 第 15–32 行 | 角色 App、机器人编号、可信副本、云端限制、代理提交、Contents 探针和过渡期与 LLD 一致。无需为 `meta` 修改角色 App 权限。 |
| ADR 0025 第 17–25、29–36 行 | 两步规则集、专用检查来源、原稿例外、设置比对和看板同步与 LLD 基本一致。里程碑时点见 R10-07。 |
| ADR 0026 第 19–28、34–42 行 | 已同步分批处理、运行身份、容量异常、重列及结果指纹。需继续同步 R10-01 至 R10-05 的处理。 |
| `docs/00-workflow/collaboration-process-opus.md:136-143,157,249` | 已同步手动运行、核对脚本、等待与重跑、PR 变化、容量异常暂停合并。 |
| `docs/00-workflow/agent-workflow.md:65` | 推送前检查保留可信副本和 LLD 7.7 的入口，适合引用内部判断规则。 |
| `CONTRIBUTING.md:78-84,116-119,126,130` | 角色 Review、过渡期、手动运行、可信副本、规则集两步启用及来源限制一致。 |
| `.github/pull_request_template.md:45,52-60` | 已包含 App Review、原稿例外、风险标签和合并核对要求，勾选状态与正文指纹的衔接见 R10-06。 |
| `CHANGELOG.md:20-29` | 已记录第九轮两份原文、第十版主要修改和容量恢复方向。历史逐轮记录可以保留。 |
| `README.md:7-15` | 节点仍标为进行中，已经说明两个环境、专用 gate App、分批处理及节点入口。 |
| `docs/README.md:74,92` | 已登记前九轮归档、处理记录和节点文档。 |
| `tools/docs/check_workflow_docs.py:151-176,278-340,380-386,458-528` | 旧规则检查、PR 模板检查、归档链接 fallback 和 warning 输出符合本阶段契约。 |

另外检索了本轮重点涉及的“全量重算”“重算一遍”“三个令牌”“三份令牌”等旧说法。在现行 Spec、AC、LLD、HLD、API、TDD、流程正文和根目录入口中，没有发现仍需按第九轮要求替换的相关表述。

ADR 的历史状态说明和 CHANGELOG 的逐轮历史保留当时的描述，可以接受。

本轮没有发现需要在业务代码、OpenAPI 快照、数据库迁移或部署脚本中追加修改的理由。

### 5.10 本轮未执行的操作

- 未修改、新建或删除文件。
- 未切换提交，未执行 commit、stash、reset、clean 或 push。
- 未使用 GitHub 账号、私钥、安装令牌或个人访问令牌。
- 未调用 GitHub 仓库 REST API、GraphQL API 或任何写入接口。
- 未提交 Review、评论或修改 PR。
- 未建立、修改、启停或删除 App、Environment、Project、规则集及 workflow。
- 未执行真实 GitHub 探针或消耗真实 GitHub API 额度。
- 未向外部服务发送仓库文件、代码、业务数据或审阅原文。
- 未获取或参考另一位审阅方的第十轮报告。
- 所有实际执行的 Python 命令均带 `-B`，行为回归、差异解析和预算推演均在进程内完成。

## 六、GitHub 可行性核对

本轮外部核对只使用 `docs.github.com` 的官方公开文档。

以下区分官方文档明确支持的能力、仓库自行约定的工程规则，以及仍需在实现单上实测的行为。

### 6.1 PR 指纹和合并前核对

| 核对项 | 判断 | 官方依据及后续条件 |
| --- | --- | --- |
| PR 详情及列表提供标题、正文、标签和草稿状态 | 可行 | [REST API endpoints for pull requests](https://docs.github.com/en/rest/pulls/pulls) 的列表及详情示例包含相应字段。当前 `meta` 不需要新增写权限。 |
| PR 字段的多次读取构成统一快照 | 无此保证 | 官方接口分别返回资源状态，未找到跨多个 REST 请求的一致性保证。保留最后复核和观察空档说明。 |
| `body=null` 与空字符串统一处理 | 可接受 | 属于本仓库的输入归一化约定。实现时还需用真实空正文 fixture 验证。 |
| `meta` 放入 `external_id` | API 支持 | [REST API endpoints for check runs](https://docs.github.com/en/rest/checks/runs) 的创建和更新接口支持 `external_id`。32 个十六进制字符和整串 255 字符限制是本仓库自己的约定。 |
| 可勾选的 Markdown 任务会改变正文表示 | 已确认 | [Basic writing and formatting syntax](https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax#task-lists) 将未完成和已完成任务分别表示为 `[ ]`、`[x]`，支持 R10-06 的建议。 |
| 手动关联的 Issue | 查询方向正确 | [GraphQL Pull requests](https://docs.github.com/en/graphql/reference/pulls) 中 `closingIssuesReferences` 的 `excludeUserLinked` 默认是 false。侧栏手动关联仍需要 E-18 实测。 |
| 关联 PR 的反向查询 | 查询方向正确 | [GraphQL Issues](https://docs.github.com/en/graphql/reference/issues) 中 `closedByPullRequestsReferences` 默认不排除手动关联，`includeClosedPrs` 默认是 false。 |
| 当前 REST API 版本 | 支持期内 | [API Versions](https://docs.github.com/en/rest/about-the-rest-api/api-versions) 列明 `2022-11-28` 的支持期截至 2028-03-10。 |

`meta` 可以作为同一组 PR 字段的稳定比较值。本轮没有发现需要为这一方案增加角色 App 权限或额外仓库写权限的理由。

### 6.2 运行身份、Re-run 和第二次列表读取

| 核对项 | 判断 | 官方依据及后续条件 |
| --- | --- | --- |
| `run_id` 与 `run_attempt` | 已确认 | [Variables reference](https://docs.github.com/en/actions/reference/workflows-and-actions/variables) 明确 Re-run 保持运行编号，执行次数从 1 开始递增。 |
| 按 `workflow_id`、`head_sha`、`created` 列出相关运行 | 可行 | [Workflow runs API](https://docs.github.com/en/rest/actions/workflow-runs) 支持这些过滤条件。 |
| 最多 1,000 条过滤结果 | 已确认 | [Workflow runs API](https://docs.github.com/en/rest/actions/workflow-runs#list-workflow-runs-for-a-workflow) 对相关搜索规定每次最多返回 1,000 条。达到 1,000 条保守拒绝可以保留。 |
| 按执行次数读取 job | 可行 | [Workflow jobs API](https://docs.github.com/en/rest/actions/workflow-jobs#list-jobs-for-a-workflow-run-attempt) 提供指定 attempt 的读取接口。 |
| 比较 `run_attempt`、`status`、`conclusion`、`updated_at` | 可行 | [Workflow runs API](https://docs.github.com/en/rest/actions/workflow-runs) 的返回示例提供相关字段。仍需对缺失字段执行保守处理。 |
| 运行创建时间与真实执行顺序 | 应按 job 时间判断 | [Control the concurrency of workflows and jobs](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency) 明确不能直接用 dispatch 时间推导实际执行顺序。 |
| 第二次重新列出运行 | 可行 | 可以使用同一个只读列表接口。两次列表条件一致、字段变化后保守退出，符合本轮设计。 |
| 列表刷新时限 | 需要实测，不能作强保证 | 公开文档未提供本契约需要的跨接口同步可见性时限。第二次列表能够覆盖已经出现的变化，不能保证立刻看到所有刚创建的运行。 |
| 被取消、被跳过、Re-run 后的实际字段形状 | 需要实测 | 保留 `tdd-opus.md:375-376` 的 E-16、E-17，尤其是 `run_started_at`、`updated_at`、job 的 `started_at` 和 `run_attempt`。 |

M-45 的处理方向成立。无需为发现其他运行变化增加持久化状态或额外权限。

### 6.3 Checks API 和容量模型

| 核对项 | 判断 | 官方依据及后续条件 |
| --- | --- | --- |
| 按 App ID 列 check suites | 可行 | [Check suites API](https://docs.github.com/en/rest/checks/suites#list-check-suites-for-a-git-reference) 支持 `app_id`，每页最多 100 个。 |
| 空 suite | 需要纳入成本 | [Check suites API](https://docs.github.com/en/rest/checks/suites) 说明默认推送时自动创建 check suite，可以配置关闭。没有检查结果不能直接推导没有 suite。 |
| 按 suite 列出全部检查 | 可行 | [Check runs API](https://docs.github.com/en/rest/checks/runs#list-check-runs-in-a-check-suite) 支持 `check_name`、`filter=all` 和每页最多 100 个。 |
| 同一 suite 中同名检查上限 | 1,000 个 | [Check runs API](https://docs.github.com/en/rest/checks/runs) 说明超过后会开始自动删除较早的检查。G-135 的 980 和额外推演的 990 都没有超过这个单 suite 上限。 |
| 同一 head、同一 App 实际产生多个 suite 的条件 | 需要实测 | 当前契约和 G-119、G-134、G-136、G-137 已使用这种输入。本轮按契约模型验证预算，未确认真实仓库的 suite 分布。 |
| `PATCH` 更新结论和 `external_id` | API 支持 | [Check runs API](https://docs.github.com/en/rest/checks/runs#update-a-check-run) 支持更新。多个检查逐个更新可能发生部分成功，原来的失败处理仍有必要。 |
| 结果摘要长度和 `external_id` 边界 | 部分需实测 | 本轮公开文档未确认 `external_id` 的完整平台长度限制，也未将仓库采用的全部摘要边界作为已验证的平台承诺。实现单应保留边界 fixture。 |

本轮三个 P2 都可以在仓库自己已定义的输入模型中推演出来，不要求真实仓库已经存在数千个重复检查。

如果后续探针能够证明某些输入在 GitHub 上不可能出现，可以据此缩小契约的支持范围，同时修订相关 TDD、容量保证和恢复说明。在此之前，仍应按照现有契约允许的输入保持一致。

### 6.4 Rate limit 与退避

| 核对项 | 判断 | 官方依据及后续条件 |
| --- | --- | --- |
| 匿名 REST 请求额度 | 每小时 60 次 | [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)。合并前第二次运行列表会增加消耗，继续允许只读令牌 fallback 合理。 |
| `GITHUB_TOKEN` REST 额度 | 普通仓库每小时 1,000 次 | [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)。 |
| `GITHUB_TOKEN` GraphQL 额度 | 普通仓库每小时 1,000 点 | [GraphQL rate limits](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api)。 |
| gate App 安装令牌 | 每小时至少 5,000 次 | [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 说明安装额度及扩展条件。运行时读取 `limit` 合理。 |
| 同一安装的不同令牌 | 需要计入共享额度 | 官方按照 GitHub App installation 说明主要额度。安装仓库范围核对使用的 [Installation API](https://docs.github.com/en/rest/apps/installations) 具体响应头，应在实现时记录，见 R10-01。 |
| 安装令牌有效期 | 一小时 | [Generating an installation access token](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app)。等待结束后按需重新换令牌合理。 |
| 主要额度耗尽 | 等待 reset | [REST API best practices](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api) 要求余额为零时等待 `x-ratelimit-reset`。 |
| `retry-after` | 按秒等待 | 同一份 [REST API best practices](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api) 支持该处理。 |
| 恢复时间头缺失 | 至少一分钟 | 同一份官方说明建议在没有其他等待依据时至少等待一分钟，持续遭遇次级限流则递增退避并限制重试。M-14 已覆盖。 |
| REST 次级限流 | 仍需考虑 | [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 还规定每分钟点数等限制。数千次 PATCH 的预算可行性不能直接推出实际运行时间和限流可行性。 |
| 跨运行限流协调 | 剩余风险已披露 | `lld-opus.md:372-377,447` 已明确单次运行的停止范围以及 Owner 恢复办法。保留第九轮接受的工程边界。 |

`retry-after` 与主要额度恢复时间同时存在时取较晚者，符合保守处理方向。

gate App 预留 50 次、REST 预留 200 次、GraphQL 预留 20 点，均属于仓库的工程约定。官方文档不能替代这些约定自身的预算一致性验证。

### 6.5 角色身份、环境和规则集

| 核对项 | 判断 | 官方依据及后续条件 |
| --- | --- | --- |
| GitHub App 提交原生 Review | API 支持 | [Pull request reviews API](https://docs.github.com/en/rest/pulls/reviews#create-a-review-for-a-pull-request) 支持 `commit_id`、`APPROVE` 和 `REQUEST_CHANGES`。 |
| App 的批准能否计入原生必需批准 | 必须实测 | 保留 E-1 和 LLD 9.1 的权限决策表。Review 创建成功不能直接证明满足原生批准人数。 |
| bot ID 和 GraphQL login | 必须实测 | 保留 E-21、E-1、E-5，登记记录与正式验收记录分开。 |
| 专用 gate App 作为必过检查来源 | 配置前提正确 | [Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) 明确要求安装具备 `statuses:write`、近期提交过检查，以及已有对应必过检查。实际来源绑定以 E-12 为准。 |
| 读取 `bypass_actors` | 处理正确 | [Rules API](https://docs.github.com/en/rest/repos/rules) 明确只有具备规则集写权限的调用者才能取得该字段。字段缺失不能视为空名单。 |
| Environment 限定 `main` | 有官方依据，必须负向实测 | [Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) 说明部署分支与 tag 规则按运行的 `GITHUB_REF` 匹配。保留 E-8 的分支、PR、同名 tag 和可信触发器测试。 |
| `workflow_run` 接收低信任事件 | 需要保持隔离 | [Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_run) 提醒在该触发器下执行不可信代码会产生权限和凭据风险。现有不 checkout PR、不读取 relay 产物的方向正确。 |
| CI 六项与 gate App 是否可以同时满足规则集 | 必须实测 | 保留 E-3。若规则集实际关联的提交与检查挂载提交不兼容，按 LLD 6 回退第一步。 |
| 情况 B 的对话解决要求 | 必须实测 | 保留 E-7。批准人数为零时仍需要确认未解决对话可以阻止合并。 |
| 个人 Project 的更新权限 | 最小权限方向合理，仍需实测 | [Using the API to manage Projects](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-api-to-manage-projects) 支持使用 `project` scope 执行查询和 mutation。特定个人 Project、安装令牌及云端代理的实际可用性继续由 E-4、E-10 验证。 |

本轮没有通过 GitHub 账号、仓库 API 或真实探针验证仓库当前的权限、安装、工作流、Project 和规则集配置。需要实测的事项继续由实现单负责，不单独构成本契约单的阻塞问题。

### 合并前需要关闭的问题

| 编号 | 级别 | 要求 |
| --- | --- | --- |
| R10-01 | P2 | 区分稳定容量与本次实际预算，计入持续发生的写入，排除偶发重列导致的永久容量误判 |
| R10-02 | P2 | 补齐完整额度下开头预估失败的处理，修正七天关闭回看与全仓库容量恢复的关系 |
| R10-03 | P2 | 统一没有旧通过但存在其他 PR 失败结果时的运行成败规则，明确 G-134 的预读顺序 |
| R10-04 | P3 | 统一 API 与 LLD 对不同阶段重列范围的说明，不阻塞批准 |
| R10-05 | P3 | 收窄指纹、运行可见性和多次读取的保证措辞，不阻塞批准 |
| R10-06 | P3 | 避免最终核对以后勾选 PR 模板导致正文指纹变化，不阻塞批准 |
| R10-07 | P3 | 统一 AC-3 与流程正文的里程碑建立时点，不阻塞批准 |

指定文档检查、两组 Git 差异格式检查、91 组文档检查脚本回归、规则集和 CI 静态核对均通过。

第十版的 PR 指纹、合并前第二次运行列表读取、未知记录排除、限流 fallback、非完整摘要以及可信副本兜底测试可以保留。

当前仍有 **3 项 P2** 未闭环，维持需修改（CR）。修正上述容量判定、恢复和运行成败规则，并同步受影响的 LLD、API、TDD、AC、HLD 和 ADR 后，再送下一轮独立复查。

— ChatGPT（-astra），审阅方二