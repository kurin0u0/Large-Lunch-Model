审阅结论：需修改（CR）
审阅的提交：0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5

# PR #13 第九轮独立复查报告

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
| 本轮 HEAD | `0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5` |
| 上轮 HEAD | `ce1957ba83413732334562ec2ee5f905939fb1cb` |
| 基线 | `origin/main`，`c72450be0b9b67fbfc0ef5c8c81395285f41df61` |
| 复查日期 | 2026-12-28 |
| 工作目录 | `<review-root>` |

### 总体判断

第九版已经修复第八轮提出的主要合并前核对问题。目标 PR 在详情、打开的 PR 列表和最后复核之间必须保持身份一致，`main` 也有了独立的第二次读取。上一轮涉及 linked worktree、云端角色私钥、GraphQL 停止线和次级限流等待时间的反例均已得到处理。

本轮接受作者对 `base.sha` 的替代方案，也接受明确披露跨运行无法协调、由 Owner 负责恢复的限流方案。

仍需修改的内容集中在以下几处。

- 合并前核对可以忽略已经出现在 PR 回应里的风险标签变化，继续采信按旧风险等级计算的通过。
- 运行列表读取结束以后，非 R、非写入者的运行发生 Re-run 或新增失败运行，最后复核仍可能漏掉。
- gate App 的新停止线修复了第八轮五个 head 的反例，但增加一个普通 head 就可能在预读阶段永久停住。
- 预读失败的 head 没有可用于新停止线的准确写入次数，现有契约没有定义这种情况下如何计算预算。

### 本轮汇总

| 项目 | 数量 |
| --- | ---: |
| 第八轮意见已解决 | 7 |
| 第八轮意见部分解决 | 1 |
| 第八轮意见未解决 | 0 |
| 本轮 P0 | 0 |
| 本轮 P1 | 1 |
| 本轮 P2 | 3 |
| 本轮 P3 | 3 |
| 阻塞批准的问题 | 4 |

第八轮尚未完全闭环的 R8-04，统一纳入 R9-03、R9-04，不重复统计。

本 PR 是契约单。后续实现脚本、workflow、GitHub App、Environment、Project 和规则集尚未落地，符合当前阶段。本轮要求修改判定条件、失败处理、容量保证和测试设计，不要求在契约单提前实现这些组件。

## 二、R8-01 到 R8-08 逐条核对

已先阅读自己的第八轮复查报告 `docs/04-reviews/github-native-workflow-rereview7-astra.md` 全文，再阅读作者的 `docs/github-native-workflow/review-resolution-opus.md:397-449`，随后以本轮 HEAD 的实际文件逐项核对。

下文的 `lld-opus.md`、`api-opus.md`、`tdd-opus.md`、`ac-opus.md`、`hld-opus.md`、`spec-opus.md` 和 `review-resolution-opus.md` 均位于 `docs/github-native-workflow/`。

ADR 0024、0025、0026 分别指以下文件。

- `docs/adr/0024-role-github-apps-and-native-review-opus.md`
- `docs/adr/0025-rulesets-board-and-milestones-opus.md`
- `docs/adr/0026-credentials-only-in-reviewed-main-opus.md`

除明确标注历史版本外，行号均对应 `0f5bd4c`。

| 编号 | 原级别 | 复查结果 | 核对依据与判断 |
| --- | --- | --- | --- |
| R8-01 | P1 | 已解决 | `lld-opus.md:450-470,474-485`、`api-opus.md:232-248` 已记下 M，要求目标 PR 在列表中唯一，head、来源仓库、目标分支一致，最后重新读取 R、写入者、`main` 和目标 PR。`tdd-opus.md:160,173-174,198-202` 的 M-39 至 M-43 覆盖列表缺失、重复、身份变化、`main` 更新以及其他运行缺字段。`ac-opus.md:21`、`hld-opus.md:30,56` 和 ADR 0026 第 38 行已同步。接受不比较 `base.sha` 的方案。目标 PR 其他判定字段和非写入者运行的变化另见 R9-01、R9-02。 |
| R8-02 | P2 | 已解决 | `lld-opus.md:147,172,361-366,372,436` 已按 job 剩余时间减去 5 分钟计算等待能力，连续计数不因成功请求清零，明确两组 workflow 的共享额度和独立停止范围，给出 Owner 停用、取消、等待、恢复的步骤。`api-opus.md:28,47-53,208`、`tdd-opus.md:99,123-128,142-146,318,324`、`ac-opus.md:21` 和 ADR 0026 第 27、37 行已同步。处理记录第 359、361、408、417 行已更正 Cache 权限和跨运行请求上界。 |
| R8-03 | P2 | 已解决 | `lld-opus.md:337-348` 明确 GraphQL 留 20 点，每轮开始前按剩余轮数和本次运行上一次实际成本重算。`api-opus.md:57-79` 的查询增加 `rateLimit { cost remaining resetAt }`，不再允许把几个 PR 合并成一个查询。`tdd-opus.md:92,147-148` 的 G-72、G-127、G-128 覆盖 19–23 点、成本上升以及第三轮复核。`ac-opus.md:21` 和 ADR 0026 第 27 行已同步。上一轮恰好剩 20 点却开始细算的反例已消除。 |
| R8-04 | P2 | 部分解决 | `lld-opus.md:332-355,374,427-432` 已区分预估、预读中、预读完成后的停止线和实际耗尽。按第 7 步必要写入次数计费，每个 head 写前检查余额，保留第 3 步成功操作，超额 head 会诊断并排除。`tdd-opus.md:97,139-140,149-154` 覆盖 G-119 和 G-129 至 G-134。第八轮的 102 个结果、五个 head 各 980 个结果和第 3 步已写入的原反例均有处理。但完整额度仍可能在预读阶段永久停住，预读失败的 head 也缺少预算算法，见 R9-03、R9-04。 |
| R8-05 | P2 | 已解决 | `lld-opus.md:188-215,449-450,491` 已要求更新和启动前共用固定路径、顶层目录、Git 目录、Git common directory 四项检查，三个脚本的兜底也先认副本。`api-opus.md:222`、`hld-opus.md:38`、`CONTRIBUTING.md:130`、ADR 0024 第 18 行、ADR 0025 第 21 行、ADR 0026 第 38 行同步。`tdd-opus.md:182,210-218,276` 覆盖直接启动 linked worktree、借用 `commondir`、错误路径和旧 Git。原反例已修复。 |
| R8-06 | P2 | 已解决 | `tdd-opus.md:216-217` 的 C-5、C-6 已分开 Owner 的 Mac 和云端。云端只让 `merge_check.py` 和 `check_settings.py` 连接 GitHub，Review 脚本仅运行 `--help` 和单元测试，不取真实角色凭据。`hld-opus.md:38-41`、ADR 0024 第 18–19 行和 `CONTRIBUTING.md:130` 与此一致。 |
| R8-07 | P3 | 已解决 | `lld-opus.md:405-417` 已要求完整和非完整结果摘要记录运行编号、执行次数。`tdd-opus.md:81` 的 G-49 分别核对摘要和 `external_id`，ADR 0026 第 25 行同步。剩余的摘要字段一致性建议见 R9-07。 |
| R8-08 | P3 | 已解决 | `lld-opus.md:148,285,307,470-485`、`api-opus.md:248`、`tdd-opus.md:79,173,291` 已统一 relay 条件、分批处理和核对脚本读失败分支。`docs/00-workflow/collaboration-process-opus.md:143,157,249` 已同步。`spec-opus.md:54,58` 补上 9.0 身份登记和流程第 11 节第 4 条的补充。S-5 的 `PR_BODY` 也已加入 `tdd-opus.md:251`。其他入口仍残留少量旧表述，见 R9-06。 |

**复查结果为 7 条已解决、1 条部分解决、0 条未解决。**

## 三、对处理记录里几处偏离的判断

主要依据为 `review-resolution-opus.md:406-426,442-449`。

### 3.1 astra-R8-01 不比较 PR 列表里的 `base.sha`，最后重新读取 `main`

**判断：接受。**

`lld-opus.md:450,463-468` 和 `api-opus.md:232,239-247` 已将原来的问题拆分为两个独立核对目标。

| 核对目标 | 第九版的依据 |
| --- | --- |
| 当前准备合并的 PR 是否仍然是同一个对象 | PR 编号、打开状态、head SHA、来源仓库、目标分支 |
| 用于核对的 `main` 是否已经更新 | 开头及最后各读取一次 `GET /branches/main` |
| 写出结果的程序是否属于本次核对的版本 | R 的 `head_sha`、结果的 `main`、可信副本 HEAD |
| 是否有其他 PR 复用当前提交 | 完整读取打开着的 PR 列表 |

GitHub 官方的 [Pull requests API](https://docs.github.com/en/rest/pulls/pulls) 提供 `head`、`base` 及对应 SHA，但本轮没有找到公开文档承诺打开着的 PR 的 `base.sha` 在目标分支更新后具有何种刷新时限。

直接读取目标分支能够避免将一个可能滞后的 PR 字段作为唯一依据。

M-40 和 M-41 的区分合理。

- M-40 中，`main` 从 M1 前进到 M2，最后一次直接读取能发现变化，拒绝合并。
- M-41 中，PR 列表保留较早的 M0，两次直接读取 `main` 均为 M1，不因该字段单独拒绝。

`lld-opus.md:233-238` 的规则集配置同时禁止删除和非 fast-forward 更新。在规则集处于 Active、没有绕过且未被管理员修改的通常前提下，可以采用两次 `main` 读取作为版本核对依据。

仍需注意，禁止强推约束的是 Git 引用的更新方式。GitHub 公开文档没有给出多次 REST 请求之间严格的线性一致性保证。建议把“两次都读到 M，中间就没变过”收窄为“两次直接读取均未观察到版本变化”。

这一点属于表述建议，见 R9-06，不要求恢复对 `base.sha` 的强制比较。

### 3.2 astra-R8-02 接受运行之间不协调，采用第八轮提出的第 4 种做法

**判断：接受，保留明确披露的运行间剩余风险。**

第八轮提供的第 4 种处理方式允许不新增持久化协调机制，前提是明确剩余风险、实际保证范围、自动停止条件和人工恢复流程。

第九版已经满足这一选择的主要条件。

| 判断项 | 第九版实际规定 |
| --- | --- |
| 一次运行内部的停止范围 | 任一请求碰上次级限流，该次运行使用的全部凭据停止请求 |
| 退避计数 | 中间有成功请求也继续累计 |
| 每次等待 | `retry-after` 与 60、120、240、480 秒递增退避取较大值 |
| job 时间不足 | 按实际已经消耗的时间扣除收尾预留 |
| 自动停止 | 第四次等待结束，或本次等待无法完成 |
| 同一个 workflow 的下一次运行 | 不知道上一次尚未结束的等待时间 |
| 另一个 workflow | 可能已经运行到中途，按照自己收到的回应处理 |
| 跨运行提前请求数量 | 没有承诺固定上界 |
| Owner 恢复 | 停用两个 workflow，取消未结束运行，等待恢复时间，重新启用并分别手动运行 |

具体依据为 `lld-opus.md:361-366,436`。

`review-resolution-opus.md:359,361,408` 已更正上一轮对 Actions Cache 写权限的判断。

GitHub 官方的 [Dependency caching reference](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching) 和 [Workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#cache-mode) 明确存在显式写权限，并警告低信任触发器开放缓存写入可能重新引入缓存投毒风险。

保持默认权限有合理依据。本轮不要求为了存储限流标记开放缓存写权限、增加仓库变量写权限或增加评论写权限。

需要保留的风险是，Owner 尚未介入时，其他运行仍可能在服务器要求的等待时间结束以前继续发请求。GitHub 的 [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 明确警告持续在限流期间请求可能导致集成被禁止访问。

该方案只能按已经披露的工程边界验收，不能据此宣称整个仓库在次级限流期间自动停止请求。

### 3.3 astra-R8-04 停止后续写入，保留此前已经写好的结果

**判断：接受。**

`lld-opus.md:314-319,331-335,345,355,374` 和 G-82、G-132 已明确区分不同阶段的失败范围。

| 失败发生位置 | 结果处理 |
| --- | --- |
| 第 3 步开始列以前 | 不写任何结果 |
| 第 3 步已经写了一部分，随后预读额度不足 | 保留已成功写入的结果，停止后续写入 |
| 所有 head 预读完成，细算停止线不满足 | 进入第 7 步，逐个 head 判断能否写完 |
| 某个 head 写前已经知道额度不足 | 不动该 head，运行失败 |
| 写到中途发生拒绝或回应丢失且无法确认 | 允许存在部分成功，停止继续写这个 head，运行失败 |

GitHub Checks API 没有为多个 head 或多个 check runs 提供本契约所需的原子批量回滚机制。保留此前成功的作废和共用结果，同时将整个运行标记为失败，是可执行的处理方式。

不要求为了满足“此次运行什么都没写”而恢复此前的旧通过。

### 3.4 astra-R8-04 不设历史结果数量硬上限，超过 gate App 每小时额度的 head 单独处理

**判断：部分接受。超额 head 的处理可以保留，结构性容量不足的处理仍未完成，P2，见 R9-03、R9-04。**

`lld-opus.md:333,342,347,427` 和 `tdd-opus.md:154` 的 G-134 已定义超过安装每小时总额度的异常。

- 识别具体提交、PR 和结果数量。
- 写入摘要及 `::error::`。
- 不继续细算该 head。
- 其他 PR 计算停止线时不计入它的写入需求。
- 由作者推送新提交，迁移到新的 head。

这些措施能够解决第八轮提出的一部分容量问题。

但 `结果数 > 每小时总额度` 只是结构性容量不足的一种情况。完整预读本身会消耗额度，细算还要预留 50 次，多个 head 的必要收尾写入也可能在预读阶段耗尽可用空间。

此外，G-134 明确规定整个运行失败。按照 `lld-opus.md:451,459,462,465`，其他 PR 虽然仍有机会算完、得到正确结果，却不能凭这次失败运行通过合并前核对。

因此“别的 PR 照常算”可以成立，“不会影响其他 PR 合并”不能由当前设计推出。

本轮仍接受不设统一硬上限的方向，要求补齐可执行的容量异常诊断、恢复方式及全局失败范围。

### 3.5 `GET /rate_limit` 只作概况，实际回应头优先

**判断：接受。**

`api-opus.md:28` 已明确该接口属于周期性概况，不消耗主要额度，但可能计入次级限流，后续请求以实际回应头为准。

这与 GitHub 官方的 [REST API endpoints for rate limits](https://docs.github.com/en/rest/rate-limit/rate-limit) 一致。

G-124 也已经覆盖开头额度查询和后续读取成功、随后 gate App 写请求再次碰上次级限流的情况，不再把预检成功当成次级限流恢复证明。

### 3.6 S-5 增加 `merge_commit_message=PR_BODY`

**判断：接受。**

`tdd-opus.md:251` 已将 `PR_BODY`、`BLANK` 和错误标题配置列入 S-5。

`lld-opus.md:501,592` 和 `tdd-opus.md:367` 保留仓库设置只读核对、合并框人工演练和探针结束后的配置比对。

无需为这个场景修改真实仓库的默认合并设置。

## 四、本轮新发现的问题

### R9-01 [P1] 合并前已经读到风险标签升级，仍可能按普通风险的旧结果放行

**位置**

- `lld-opus.md:295,387-396,447,463-470`
- `api-opus.md:31-33,239-247`
- `tdd-opus.md:31-32,73,90,160,198-202`
- `ac-opus.md:14,21`
- `hld-opus.md:30,55-56`
- ADR 0025 第 20 行
- ADR 0026 第 25–27、38 行

**问题**

第九版要求目标 PR 在三次读取之间保持以下字段一致。

- head SHA。
- 来源仓库。
- 目标分支。
- 打开状态。

这些字段能够证明目标 PR 的身份和代码版本，但不能证明它的审阅要求仍然相同。

PR 的风险标签直接决定批准数量。`lld-opus.md:387-396` 明确普通风险只需要一个有效批准，高风险必须有两个。

同时，`lld-opus.md:295` 和 `api-opus.md:31-33` 已经将标签列为判定输入。GitHub 的 PR 详情和列表回应也都提供这些数据。

下面的时序不需要 head、目标分支、来源仓库或 `main` 发生变化。

| 时间 | 状态 |
| --- | --- |
| T1 | PR A 带 `风险:普通`，只有一个有效批准，head 为 H，目标为 `main` |
| T2 | 作者手动运行 R，R 按普通风险写出通过并成功结束 |
| T3 | `merge_check.py` 读取 R 和运行列表，符合要求 |
| T4 | 脚本第一次单独读取 A，标签仍为 `风险:普通` |
| T5 | A 的风险标签被改成 `风险:高`，head 仍为 H |
| T6 | 脚本列出打开着的 PR，A 唯一，身份字段一致，回应已经带有 `风险:高` |
| T7 | 最后复核 R、写入者、`main` 均未变化，再读 A，回应还是 `风险:高` |
| T8 | 新的自动检查尚未完成，H 上仍是 R 写出的通过 |

根据现有逐项判定，T6 和 T7 均可以通过。脚本仍可能输出“可以合并”。

此时人工流程要求的第二个批准不存在。

情况 A 下，规则集本身只要求一个原生批准。情况 B 下，原生批准数为零。两种配置都依赖 `review-gate` 对第二个批准的核对。

`lld-opus.md:447` 确实要求 PR 和派活单不再改。这是必要的人工前提，但在脚本已经成功取得显示风险变化的回应时，继续忽略这个变化，与 `lld-opus.md:468` 和 `api-opus.md:247` 声明的观察范围不一致。

这也不同于最后复核结束以后、点击合并以前的人工空档。变化发生在脚本执行过程中，而且已经出现在它取得的回应里。

**要求修改**

1. 合并前核对目标 PR 时，至少核对直接影响批准数量的风险标签。
2. 在单独读取、打开着的 PR 列表、最后复核之间，风险标签缺失、重复或者发生变化，都拒绝合并。
3. 让脚本能够确认读取到的风险等级和完整判定实际采用的风险等级一致。可以在结果中提供稳定的机器可读字段，或者定义从完整摘要中读取的明确格式。
4. 对同样影响结论且已经由 PR 详情返回的字段，特别是标题、草稿状态，明确核对范围。标题会影响作者角色识别和关闭关键字判定。
5. 发现变化时按 PR 仍在变化处理，回到第 1 步，重新满足审阅前提。
6. 同步 LLD 7.7、API 第 5 节、AC-15、ADR 0026 和 M 系列测试。

建议至少增加以下 fixture。

| 场景 | 期望 |
| --- | --- |
| R 按普通风险通过，单独读取为普通，列表变为高风险 | 不合并 |
| R 按普通风险通过，首次单独读取已经是高风险 | 不合并 |
| 列表仍是普通风险，最后复核变成高风险 | 不合并 |
| 风险标签被删除，或同时出现两个风险标签 | 不合并 |
| 标题作者后缀改变，head 未改变 | 不合并，重新核对作者角色 |
| 风险及其余约定字段保持一致 | 照常判断 |

本项不要求 `merge_check.py` 完整复制 `review_gate.py`，也不要求增加写权限。现有读取已经能够覆盖主要反例。

### R9-02 [P2] 最后只重新读取 R 和写入者，不能保证核对期间其他运行没有 Re-run 或失败

**位置**

- `lld-opus.md:451-462,465,468-470,476`
- `api-opus.md:235-247`
- `tdd-opus.md:175-180,192-202`
- `ac-opus.md:21`
- `hld-opus.md:30,56`
- ADR 0026 第 38 行

**问题**

第九版正确处理了列表中其他运行缺失 `run_attempt` 或必要的 `run_started_at`。

但 `api-opus.md:245` 仍声明，核对途中有运行被 Re-run，列表或者最后复核会读到 `run_attempt` 变大。

当前最后复核只重新读取以下运行。

1. R。
2. 实际写出待合并结果的运行。

运行列表中的其他对象不会再次读取。

可以构造以下时序。

| 时间 | 状态 |
| --- | --- |
| T1 | 运行 F 第 1 次执行已经在 R 以前结束 |
| T2 | R 第 1 次执行成功，并写出目标 PR 的通过 |
| T3 | 核对脚本取得运行列表，F 仍为第 1 次执行，`updated_at < S`，按规则跳过 |
| T4 | 有人对 F 点 Re-run，第 2 次执行开始，时间晚于 R |
| T5 | F 在第 2 次执行中失败，尚未成功更新目标 head |
| T6 | 核对脚本最后重新读取 R。写入者也是 R，R 的字段没有变化 |
| T7 | `main`、目标 PR 三项身份字段保持一致 |

按照现有算法，F 的第 2 次执行不会再被读取。

这与 M-20 对较晚 Re-run 的拒绝条件、M-16 对后续失败运行的拒绝条件不一致。

同类问题还包括首次列完运行以后，新建了一次运行，其 job 晚于 S 开始，并在最后复核以前失败。

当前方案已经承认 REST 多次读取不构成原子快照。这里仍有必要明确运行列表的有效观察截止点，避免将只重新读取两个对象的保证扩展到全部运行。

**要求修改**

1. 最后复核阶段重新列一次同一窗口内的相关运行，或者提供能覆盖相同变化的等效读取方案。
2. 对新增运行、原运行的 attempt 变化、运行状态变化、必要字段缺失，按现有规则重新判断。
3. 可以采用保守策略。运行集合或者重要字段发生变化时先返回“等一下”或“不能合并”，由作者重新核对，无需在一次调用里无限循环。
4. 明确最后一次读取运行列表以后仍有观察空档，不能声明任何时刻发生的 Re-run 都会被发现。
5. 同步 API 第 5 节、AC-15、ADR 0026 和 M 系列测试。

建议补充以下场景。

| 场景 | 期望 |
| --- | --- |
| 非 R、非写入者的 F 在首次列表以后被 Re-run，仍在执行 | 不合并 |
| 同上，F 第 2 次执行已经失败 | 不合并 |
| 首次列表以后新增一次失败运行 | 不合并 |
| 最后列表新增被 `if` 跳过的 job | 按现有 skipped 规则判断 |
| 最后列表新增排队时被取消的运行 | 按 M-21 判断 |
| 两次列表一致，R 和写入者一致 | 照常判断 |

上述修改仍可使用现有只读接口，不要求持久化状态或增加 App 权限。

### R9-03 [P2] 预读阶段的停止线仍可能造成完整额度下的永久停滞，超额 head 的诊断覆盖不全

**位置**

- `lld-opus.md:319-323,333,338-355,374,427-432,479-485`
- `api-opus.md:28,42-43`
- `tdd-opus.md:93,97,113-115,138-154`
- `ac-opus.md:21`
- ADR 0026 第 27、36、39 行

**问题一，G-130 增加第六个 head 后无法进入第 7 步。**

G-130 的原场景已经可以按新规则恢复。

- 五个 head。
- 每个 head 一个 suite，980 个原有通过。
- gate App 初始额度为 5,000 次。
- 预读共 55 次。
- 预读结束剩余 4,945 次。
- 细算停止线为 4,950 次。
- 不开始细算，进入第 7 步。
- 4,900 次写入能够把旧通过全部改成 `pending`。
- 下一次运行只需为第一个 PR 计算 980 次写入预算，其余四个 head 的第 7 步预算为零。

这一修复可以保留。

现在仅在上述输入后面增加一个普通 PR。第六个 head 没有任何 gate App 结果，排在前五个 head 后面预读。

`lld-opus.md:345` 要求每列一个 head 以前，先检查剩余额度是否够已经列过的 head 在第 7 步需要的写入次数加 50。

读取前五个 head 后，计算如下。

```text
预读消耗 = 5 × (1 + 10) = 55
剩余额度 = 5,000 - 55 = 4,945
已经列过的 head 需要收尾写入 = 5 × 980 = 4,900
列第六个 head 以前的阈值 = 4,900 + 50 = 4,950

4,945 < 4,950
```

因此，第六个 head 尚未开始读取，运行就必须停止。

G-82 和 G-132 又要求这一阶段停止以后不再写入。于是前五个 head 上的旧通过也没有机会被改成 `pending`。

| 运行 | 初始额度 | 前五个 head 预读后 | 第六个 head 预读阈值 | 已改写结果数 |
| --- | ---: | ---: | ---: | ---: |
| 第一次 | 5,000 | 4,945 | 4,950 | 0 |
| 额度恢复以后 | 5,000 | 4,945 | 4,950 | 0 |
| 再次恢复以后 | 5,000 | 4,945 | 4,950 | 0 |

在输入和预读顺序稳定时，这个状态会重复出现。

这里没有任何一个 head 超过每小时总额度，所以 G-134 的超额诊断不会触发。

即使第六个 head 的预读只花一次，全部列完以后仍剩 4,944 次，足够完成既有 4,900 次改写和一个新建 `pending`。当前提前停止规则使系统无法进入这一可恢复状态。

本反例只依赖预算判断，不依赖实际发出数千次 PATCH 能否避开次级限流。

**问题二，不超过每小时总额度的单个 head 也可能永远无法细算。**

沿用 G-134 允许的多个 suite 输入，考虑一个 head。

- gate App 每小时额度为 5,000。
- 五个 suite，每个 980 个结果，共 4,900 个。
- 所有结果已经是这个 PR 自己的不过，因此第 7 步无需改写。
- 预读需要 51 次。

计算如下。

```text
预读后余额 = 5,000 - 51 = 4,949
细算停止线 = 4,900 + 50 = 4,950
```

每次运行均无法通过细算停止线。

由于全部结果已经是本 PR 的不过，第 7 步写入为零，下一次运行仍然得到完全相同的状态。

结果总数为 4,900，没有超过 5,000，当前的异常诊断条件同样无法识别。

即使把 50 次预留改成其他固定数字，也仍然需要根据完整额度、必要预读和实际写入成本判断结构性容量不足。

**问题三，G-134 的隔离范围仅限细算，尚未覆盖合并可用性。**

G-134 将超额 head 排除出其他 PR 的停止线，同时要求整个运行失败。

假设同一仓库还有一个完全普通的 PR A，作者手动指定 A，A 已经完整算完并写出通过。只要另一个超额 head 仍然存在，R 仍会失败。

`lld-opus.md:451,462,465` 要求 R 和写入者成功完成重算。于是 A 也不能得到“可以合并”。

这种保守失败可以接受，但必须明确它属于全仓库合并受阻的容量异常，并给出恢复顺序，不能只说明其他 PR 仍能计算。

**要求修改**

1. 区分临时余额不足、完整额度也无法取得进展，以及本次运行无法可靠收尾三种情况。
2. 修订预读阶段的提前停止条件，确保 G-130 增加一个后续 head 时仍有取得进展的路径。
3. 如果决定保留预读阶段不再写入的限制，必须在完整额度仍会失败时提供明确诊断和恢复操作，不能只建议等待额度恢复。
4. 结构性容量不足的判断至少考虑必要预读次数、实际待更新结果数、预留额度和全局收尾成本。
5. 明确 G-134 是否允许其他 PR 合并。若继续要求全局失败，写明 Owner 如何处理造成全局阻塞的异常 head，以及恢复以前不合并。
6. 同步 LLD 7.3、7.6、7.7、AC-15、ADR 0026 和 G 系列测试。

建议新增以下 fixture。

| 场景 | 需要验证 |
| --- | --- |
| G-130 后面增加一个没有既有结果的普通 head | 完整额度下能够取得进展，或明确进入容量异常恢复 |
| 一个 head 五个 suite，每个 980 个本 PR 的不过 | 不会无限重复“成功但永远没算到” |
| 结果数正好等于每小时 `limit`，预读仍需消耗额度 | 识别实际可处理容量 |
| 单个 head 超额，另一个普通 PR 已完整写出通过 | 明确 R 的最终状态和普通 PR 合并前核对结果 |
| 完整额度仍会触发相同的预读停止条件 | 提示具体原因及恢复操作 |

### R9-04 [P2] 已有结果预读失败时，无法按照第九版规则确定准确的 gate App 停止线

**位置**

- `lld-opus.md:319-321,332-346,350-356,374`
- `api-opus.md:42-43,51-53`
- `tdd-opus.md:97-98,109-110,118,139,149-154`
- `ac-opus.md:21`
- ADR 0026 第 26–27 行

**问题**

第九版要求 gate App 预算根据每个 head 的已有结果数量和内容计算。这比上一版按固定数量预留准确。

与此同时，G-83 和 G-91 仍允许以下处理。

- 第 4 步列某个打开着的 PR 的已有结果失败。
- 将它排在没有结果的 PR 后面。
- 其他 PR 继续计算。
- 到这个 PR 写入以前，再重新列出已有结果。

`lld-opus.md:332` 正确规定，列失败不能当成没有结果。

但第 6 步的停止线要求在开始其他 PR 时，就计算所有未处理 head 在第 7 步实际需要的写入次数。

对于没有完整记录的 head，当前契约没有给出这个数。

考虑两个 PR。

| 项目 | PR A | PR B |
| --- | --- | --- |
| 排序 | 第一 | 第二 |
| 已有结果预读 | 成功 | 失败 |
| head 真实状态 | 一个普通结果 | 102 个旧通过 |
| 写入需要 | 1 次 | 102 次 |

现在 gate App 剩余 100 次。

如果预读失败的 B 暂按没有结果计算，A 的停止线为：

```text
1 + 1 + 50 = 52
```

可以开始。

但 B 的真实结果使停止线变为：

```text
1 + 102 + 50 = 153
```

实际不应该开始。

如果把 B 暂按已经全部是自己 PR 的不过计算，误差还会更大。

若直接因为 B 尚未读到而停止全部 PR，又需要修改 G-83、G-91 中允许继续计算和稍后重新列出的行为。

此处关系到三项契约是否能够同时成立。

- 列出现有结果失败，不当成没有结果。
- 细算开始以前，为其余 head 预留实际必要收尾成本。
- 预读失败仍允许稍后重试，恢复后不必让整个运行失败。

**要求修改**

1. 在记录中明确区分已完整读取、确认没有结果、读取不完整或未知三种状态。
2. 未知状态不能直接套用零次或一次写入预算。
3. 定义准确停止线所需记录缺失时的处理顺序。可以在首次需要它参与预算以前进行一次重新列出。
4. 如果仍允许在记录未知时继续处理其他 PR，必须明确此时不具有完整的收尾预算保证，以及最终如何判断运行成败。
5. 重新列出的实际请求消耗也应计入额度，成功以后重新计算相关停止线。
6. 同步 G-82、G-83、G-91 和新的多结果组合测试。

建议新增以下输入。

| 场景 | 期望 |
| --- | --- |
| B 首次预读失败，重读确认没有结果 | 按一次必要新建计算 |
| B 首次预读失败，重读发现全部是自己 PR 的不过 | 第 7 步预算为零 |
| B 首次预读失败，重读发现 102 个旧通过 | 按 102 次重新计算停止线 |
| B 重读仍失败 | 不把结果当空，不写该 head，明确运行失败 |
| 重新列出的请求消耗使原先足够的预算变得不足 | 执行新的停止判定 |

本项不要求为读取失败的结果设定任意固定上限。需要保证未知成本不会被误当成已经确认的低成本。

### R9-05 [P3] 合并前核对脚本碰到没有恢复时间头的次级限流时，缺少等待时间 fallback

**位置**

- `lld-opus.md:361-366,470,478`
- `api-opus.md:47-53,248`
- `tdd-opus.md:99,128,173`

**问题**

`merge_check.py` 已正确采用读失败处理，发生限流时不合并，也不消耗三次手动运行机会。

现行契约要求打印 `retry-after` 或 `x-ratelimit-reset` 给出的恢复时间。

但 G-84、G-108 已经承认可能出现以下回应。

- `429` 没有 `retry-after`，错误信息表明发生次级限流。
- 只有 `429`，没有可识别正文和限流头。

GitHub 官方的 [REST API best practices](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api) 对缺少明确等待时间的次级限流给出了至少等待一分钟的建议。

当前脚本遇到这类回应时，没有可以直接打印的服务器恢复时间。

**建议**

- 有 `retry-after` 时打印相应的最早重试时间。
- 明确主要额度已为零时，同时考虑 `x-ratelimit-reset`。
- 无有效恢复时间的次级限流，提示至少等待 60 秒，连续失败时延长等待。
- M-14 增加无恢复时间头和两种时间同时存在的 fixture。

现有处理仍会拒绝合并，本项不阻塞批准。

### R9-06 [P3] Spec、HLD 和 ADR 0026 仍有少量全量重算及快照保证的旧表述

**位置**

- `spec-opus.md:18,54,58`
- `hld-opus.md:18,28,56,74`
- `lld-opus.md:307,347-348,427,433,468`
- `api-opus.md:245,247`
- `tdd-opus.md:78`
- ADR 0026 第 19、23、27、36、38–39 行
- `docs/00-workflow/collaboration-process-opus.md:157,249`
- `README.md:14`

**问题及建议**

流程文档和 LLD 7.3 开头已经改成全量列出、额度允许时全部细算、额度不足时分批。

以下入口仍容易让读者理解成每次运行都会完成全部 PR 的细算。

- `spec-opus.md:18`。
- `hld-opus.md:74`。
- ADR 0026 第 19、23 行。
- G-46 的预期。

建议统一引用 LLD 7.3 的分批条件。

另外，`lld-opus.md:468` 和 `api-opus.md:247` 关于两次 `main` 读取的措辞，可以明确依赖规则集有效、直接读取没有观察到版本变化这一前提。

多次请求的非原子性还应覆盖读取顺序内部的空档，不能只写成最后一次复核完成以后才开始存在空档。

这一项针对文档概括和保证边界，不阻塞批准。具体可能导致错误放行的行为按 R9-01、R9-02 处理。

### R9-07 [P3] 非完整摘要的 head、目标分支和读取时间仍未逐项对应 AC-15，Review 脚本兜底测试也可补齐

**位置**

- `lld-opus.md:215,405-417`
- `ac-opus.md:21`
- `tdd-opus.md:81,182,212,236,276`
- ADR 0024 第 18–19 行
- ADR 0026 第 25 行

**问题及建议**

第八轮要求的运行编号和执行次数已经补齐，R8-07 可以关闭。

但 AC-15 和 ADR 0026 对摘要使用了更完整的字段清单。LLD 第 417 行对 `pending`、`void`、`shared`、`error` 的摘要只明确列出类型、原因、涉及的 PR、`main`、运行编号和执行次数。

建议补充这些非完整摘要中 head、目标分支、读取时间的具体写法。

- 已知字段照实际值写。
- `shared` 无法对应唯一 PR 和目标分支时，照 `external_id` 的约定使用占位值，同时列出涉及的 PR。
- `pending` 区分本次写入时间和用于排队的历史 `read`。
- 没有读取的字段明确标记“未读取”。

另一个小缺口是，M-23 和 S-30 已覆盖脚本启动后的可信副本身份兜底，提交 Review 脚本的 R-11 仍主要检查干净状态和版本。

建议 R-11 也增加错误路径、linked worktree、借用 `commondir` 三种输入，并让它引用 C-7。

启动前的人工核对已经覆盖这些情况，现行 LLD 也已经要求提交脚本执行同样的身份核对，因此本项不阻塞批准。

## 五、实际执行的检查

### 5.1 Git 范围、提交历史和工作区

工作目录为 `<review-root>`。

实际执行的只读 Git 检查包括：

```sh
git --no-optional-locks status --short --branch
git rev-parse HEAD origin/main
git merge-base origin/main HEAD
git log --format='%h %s' origin/main..HEAD

git diff --stat ce1957b..8e1faa5
git diff --stat 8e1faa5..0f5bd4c
git diff --shortstat ce1957ba83413732334562ec2ee5f905939fb1cb..0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5
git diff --stat c72450be0b9b67fbfc0ef5c8c81395285f41df61...0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5

git diff ce1957ba83413732334562ec2ee5f905939fb1cb..0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5
git diff c72450be0b9b67fbfc0ef5c8c81395285f41df61...0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5

git diff --check ce1957ba83413732334562ec2ee5f905939fb1cb..0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5
git diff --check c72450be0b9b67fbfc0ef5c8c81395285f41df61...0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5
```

两组完整 diff 均通过 `python3 -B -c` 在内存中调用 Git 读取，逐个解析 hunk，核对新增行、上下文行与当前文件相应位置。另行查看本轮主要文件被替换的旧条文、整个 PR 的入口文件、模板、ADR 和检查脚本差异。

| 检查 | 实际结果 |
| --- | --- |
| HEAD | `0f5bd4cf207a59d9b78275385e7dd98fbe11a9d5` |
| `origin/main` | `c72450be0b9b67fbfc0ef5c8c81395285f41df61` |
| merge base | 与指定基线一致 |
| `ce1957b..8e1faa5` | 3 个文件，新增 1,237 行，删除 1 行 |
| `8e1faa5..0f5bd4c` | 14 个文件，新增 180 行，删除 97 行 |
| 本轮完整增量 | 2 个提交，17 个文件，新增 1,417 行，删除 98 行 |
| 整个 PR | 16 个提交，37 个文件，新增 9,440 行，删除 37 行 |
| 增量 diff 内容核对 | 1,417 行新增内容、371 行上下文与当前文件一致 |
| 整个 PR diff 内容核对 | 9,440 行新增内容、205 行上下文与当前文件一致 |
| 两次 `git diff --check` | 退出码均为 0 |
| 工作区 | 检查前后均为 `## HEAD (no branch)`，没有文件变更 |

提交历史如下。

```text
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

16 条 commit subject 均以 `-opus` 结尾。

`8e1faa5` 的变更范围确认为两份第八轮审阅原文及 `docs/README.md`。两份链接均已登记在 `docs/README.md:74`。

完整 diff 的首次计数把新增文件的 `--- /dev/null` 头也计入删除行。修正为只统计 hunk 内的删除行以后重新执行，计数与 Git 统计完全一致。

部分 Git 调用产生系统工具无法建立缓存的只读沙箱提示。相关 Git 命令均正常完成，没有为这些提示申请写权限。

所有引用的文件行号均通过 `grep -n` 或 `sed -n` 核对。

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
chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 131
```

**文档检查通过，包含 1 条非阻塞 warning。**

warning 来自 `docs/04-reviews/github-native-workflow-rereview-neon.md:25` 的历史审阅原文。

`tools/docs/check_workflow_docs.py:278-340,500-528` 对归档审阅原文提供了限定范围的仓库根目录 fallback，并明确提示该写法在 GitHub 页面上无法正常跳转。

行为符合 `tdd-opus.md:334-339` 的 D-5 至 D-10。本轮不要求修改历史审阅原文。

### 5.3 文档检查脚本的进程内回归

使用 `python3 -B -c`、`runpy.run_path` 和 `unittest.mock.patch`，在内存中替换读取函数，提供合成 Markdown。

退出码为 `0`。

覆盖 `tools/docs/check_workflow_docs.py:41-47,151-176,278-340,380-386` 中定义的五份规则文件和 PR 模板。

实际结果如下。

```text
retired 60 current 24
links 7
```

| 检查 | 结果 |
| --- | --- |
| 两条原生 Review 相关旧说法及第六至八轮新增的八条旧说法，分别放入五份规则文件和 PR 模板 | 60/60 正确报错 |
| 四条现行说法分别放入五份规则文件和 PR 模板 | 24/24 未误报 |
| 审阅归档根目录相对链接 | 通过，保留 warning |
| 审阅归档 `./` 开头的缺失链接 | `missing file` |
| 审阅归档 `../` 开头的缺失链接 | `missing file` |
| 仓库根目录绝对链接 | 通过，无 warning |
| percent-decoding 后落到仓库外的链接 | `outside repository` |
| 普通节点文档尝试使用审阅归档 fallback | `missing file` |
| 审阅归档 fallback 找到文件但锚点不存在 | `missing anchor`，保留 warning |

共 91 组判断符合预期。

文档检查脚本在本轮增量中没有修改。现有实现能够覆盖已登记的旧说法、模板结构和上述链接行为。

D-1 要求的 Issue 模板标签检查仍属于设置单，依据为 `lld-opus.md:7-8`、`ac-opus.md:7` 和 `tdd-opus.md:330`。本轮不将其尚未实现列为问题。

### 5.4 规则集 JSON、现有 CI 和 GraphQL 静态检查

使用 `python3 -B -c` 在内存中解析 LLD 第 6 节 JSON、读取现有 CI job 名称，并检查 API 文档中的全部 GraphQL 查询。

退出码为 `0`。

实际输出中的配置检查部分如下。

```text
['repo-hygiene', 'enrichment-unit-tests', 'mysql-migrations', 'ai-service', 'business-api-verify', 'web'] 6
```

| 检查项 | 结果 |
| --- | --- |
| LLD 第一步规则集 JSON | `json.loads` 解析成功 |
| `allowed_merge_methods` | `["merge"]` |
| `bypass_actors` | 空列表 |
| 必过 CI context | 六项与现有 CI job 名称及顺序一致 |
| CI 的 PR 和 push 目标分支 | `main` |
| GraphQL 查询总数 | 6 |
| 包含 `pageInfo` 的查询 | 6/6 |
| 包含 `rateLimit { cost remaining resetAt }` 的查询 | 6/6 |
| gate 关联单查询 | 每次读取一个 PR |
| 看板首页查询 | 包含 `totalCount` |
| 看板 mutation 的额度来源 | LLD 和 API 均规定读取响应头 |
| 临时探针规则集 | 不将六项只针对 `main` 的 CI 加入临时探针要求 |

依据为 `lld-opus.md:229-265,563`、`api-opus.md:57-79,96-208` 和 `.github/workflows/ci.yml:4-8,18-19,126-127,172-173,291-292,311-312,333-334`。

上述检查只验证配置结构、名称和查询文本。没有连接 GitHub，也没有对真实 GraphQL schema 发起请求。

### 5.5 合并前核对目标 PR 的进程内推演

根据 `lld-opus.md:450-470` 和 `tdd-opus.md:160,198-202`，使用 `python3 -B -c` 建立简化判定模型。

退出码为 `0`。

固定第一次单独读取的目标 PR 为编号 7、head H1、来源仓库为本仓库、目标分支为 `main`、状态为打开。

| 后续输入 | 第九版身份核对结果 |
| --- | --- |
| 列表中只有一个相同的目标 PR | 允许继续 |
| 列表没有目标 PR | 拒绝 |
| 列表出现两个目标 PR | 拒绝 |
| 列表中 head 变化 | 拒绝 |
| 列表中目标分支变化 | 拒绝 |
| 列表中来源仓库变化 | 拒绝 |
| 另一张打开着的 PR 共用 H1 | 拒绝 |
| 最后单独读取时 head 变化 | 拒绝 |
| 最后单独读取时目标分支变化 | 拒绝 |
| 最后单独读取时来源仓库变化 | 拒绝 |
| 最后单独读取时 PR 已关闭 | 拒绝 |
| 最后复核时 `main` 从 M1 变成 M2 | 拒绝 |

R 以外运行的字段检查结果如下。

| `run_attempt` | `run_started_at` | 判定 |
| --- | --- | --- |
| 缺失 | 缺失 | 读失败 |
| 2 | 缺失 | 读失败 |
| 1 | 缺失 | 允许继续 |
| 2 | 存在 | 继续检查 Re-run 时间和 job |

以上结果支持 R8-01 已解决。

另外对风险变化和非写入者运行变化进行独立推演，输出如下。

```text
same identity True one eligible review True
same identity True one eligible review False
R = writer unchanged True list unchanged False
```

第一行代表普通风险、一个有效批准。第二行代表身份不变但风险已经升为高。

第三行代表 R 同时是写入者，R 的字段没有变化，其他运行发生 Re-run，导致整个运行集合已经改变。

分别支持 R9-01 和 R9-02。

### 5.6 REST、GraphQL、gate App 与等待时间的进程内推演

所有计算均通过 `python3 -B -c` 在内存中完成，没有使用真实 GitHub 额度。

退出码为 `0`。

#### REST 上限

打开着的 PR 不超过 100 个时：

```text
3 × (1 + 30 + 3 + 3) + 3 + 2 × (1 + 1) = 118
```

打开着的 PR 有 120 个时：

```text
3 × (1 + 30 + 3 + 3) + 3 + 2 × (2 + 1) = 120
```

`lld-opus.md:337-338`、G-117 和 G-118 的主要数字正确。

| 初始 REST | 共同读取 | 已读取目标 PR | 扣除预留 200 后可用 | 剩余最坏成本 | 结果 |
| --- | ---: | ---: | ---: | ---: | --- |
| 320 | 4 | 1 | 115 | 117 | 停止细算 |
| 330 | 4 | 1 | 125 | 117 | 允许细算 |

G-133 对开头只剩 10、50、199 次 REST 的说明正确。这些情况允许通过最初的 10 次门槛，却没有承诺仍能保留 200 次收尾额度。

#### GraphQL 停止线

固定三轮查询，每轮初始估算 1 点，保留 20 点。

| 读完目标 PR 后的余额 | 可用点数 | 三轮需求 | 判定 |
| --- | ---: | ---: | --- |
| 19 | −1 | 3 | 不开始 |
| 20 | 0 | 3 | 不开始 |
| 21 | 1 | 3 | 不开始 |
| 22 | 2 | 3 | 不开始 |
| 23 | 3 | 3 | 开始 |

G-127 的成本变化反例为：

```text
初始剩余 = 25
第一轮实际花费 = 2
第二轮以前剩余 = 23
扣除安全余量 = 3
剩下两轮估算 = 2 × 2 = 4
```

第二轮停止，结果符合预期。

G-128 三轮开始前分别剩余 23、22、21 点，按每轮 1 点计算均能开始，第三轮结束剩余 20 点。

R8-03 的原反例已闭环。

#### gate App 已知结果数量的预算

| 初始额度 | 预读后余额 | 细算阈值 | 实际必要收尾写入 | 结果 |
| --- | ---: | ---: | ---: | --- |
| 202 | 198 | 152 | 102 | 可以细算 |
| 150 | 146 | 152 | 102 | 不细算，可以写完 `pending` |
| 100 | 96 | 152 | 102 | 不动无法写完的 head，运行失败 |

G-119、G-129 的计算正确。

五个 head 各 980 个结果时，推演结果如下。

```text
5 ('listed', 4945, 'start', 4950, 'pending', 4900)
6 ('stop before', 6, 4945, 4950)
skip four ('listed', 4945, 'start', 1030, 'pending', 980)
single ('listed', 4949, 'start', 4950, 'pending', 0)
```

| 场景 | 结果 |
| --- | --- |
| G-130，五个 head 全部是旧通过 | 能进入第 7 步，余额够完成 4,900 次必要写入 |
| G-131，其余四个 head 全是自己 PR 的不过 | 第一个 PR 阈值降为 1,030，能够细算 |
| 前五个 head 同 G-130，再增加第六个普通 head | 第六个 head 预读前停止，无法进入第 7 步 |
| 单个 head 有 4,900 个自己 PR 的不过，预读 51 次 | 第 7 步无需写入，但每次恢复后仍差一次额度才能细算 |

后两行支持 R9-03。

#### 预读失败时的预算

实际输出如下。

```text
unknown historical count True False
```

固定 gate App 剩余 100 次，当前 PR 需要一次写入，保留 50 次。

| 另一个 head 的预算 | 总停止线 | 当前 PR 是否能开始 |
| --- | ---: | --- |
| 暂按没有结果计算，1 次 | 52 | 能 |
| 实际存在 102 个旧通过 | 153 | 不能 |

这说明列失败的记录状态会直接改变停止线结果，支持 R9-04。

#### 次级限流等待

按以下公式推演：

```text
available_wait = max(0, 120 × 60 - elapsed_seconds - 5 × 60)
actual_wait = min(required_wait, available_wait)
```

| job 已执行 | 要求等待 | 实际最多等待 | 结果 |
| --- | ---: | ---: | --- |
| 10 分钟 | 3,600 秒 | 3,600 秒 | 等待后继续 |
| 90 分钟 | 3,600 秒 | 1,500 秒 | 等待后失败 |
| 100 分钟 | 1,800 秒 | 900 秒 | 等待后失败 |
| 0 分钟 | 7,200 秒 | 6,900 秒 | 等待后失败 |
| 105 分钟 | 3,000 秒 | 600 秒 | 等待后失败 |
| 118 分钟 | 60 秒 | 0 秒 | 不再等待或继续请求 |

连续四次收到 `retry-after=30` 的结果如下。

```text
backoff [60, 120, 240, 480]
```

G-106a、G-106b、G-122 至 G-126 和 B-35c 的主要等待数字正确。

G-126 对第四次次级限流同时达到主要额度零、主要恢复时间更晚的情况已经明确不再发送请求。B-41 也已经展示另一个 workflow 在本运行等待期间仍能先成功发出请求。

以上检查属于依据契约建立的最小状态模型及预算推演，不能代替后续实现单中的脚本单元测试和真实探针。

### 5.7 整个 PR 的跨文件一致性核对

| 文件或范围 | 核对结果 |
| --- | --- |
| `ac-opus.md:7-23` | AC-4、AC-5、AC-6、AC-7、AC-8、AC-9 和 AC-15 已覆盖主要权限、身份、规则集和审阅要求。AC-15 的剩余问题见 R9-01 至 R9-04。 |
| `hld-opus.md:16-20,28-45,51-61` | 可信副本、云端私钥隔离、R 与写入者、分批计算和 Owner 恢复已同步。第 74 行建议见 R9-06。 |
| `spec-opus.md:13-19,44-58` | 范围、过渡期、9.0 登记和 Owner 确认事项已同步，仍建议修订第 18 行的全量重算概括。 |
| ADR 0024 第 15–32 行 | 角色 App、预期权限、机器人编号、可信副本、云端限制及过渡期一致。 |
| ADR 0025 第 17–25、29–36 行 | 两步规则集、专用检查来源、原稿例外、设置比对和看板同步与 LLD 基本一致。 |
| ADR 0026 第 19–42 行 | 凭据边界、运行身份、限流和分批方案已经更新，容量与合并前核对保证仍需同步本轮修订。 |
| `docs/00-workflow/collaboration-process-opus.md:135-143,157,237,249` | 第九版已同步核对脚本读失败、手动运行三次上限、分批处理和 Owner 待确认事项。 |
| `docs/00-workflow/agent-workflow.md:65` | 已指向可信副本和 LLD 7.7。虽然本轮未改，入口仍与现行流程兼容。 |
| `CONTRIBUTING.md:81-84,116-119,130` | 过渡期、merge commit、双阶段规则集、不可接受任意来源及固定路径可信副本一致。 |
| `.github/pull_request_template.md:45,52-60` | App Review、原稿例外、风险标签、关闭关键字和合并前核对入口已具备，本轮无须为新增内部步骤修改模板。 |
| `CHANGELOG.md:18-29` | 已记录第八轮两份复查和第九版主要修订。历史条目保留当时的规则描述合理。 |
| `README.md:7-15` | 当前状态标为进行中，未将尚未建立的 App、Environment 和规则集描述为已经验收。分批说明已补充。 |
| `docs/README.md:74,92` | 已登记前八轮原文、处理记录及本节点文档。 |
| `tools/docs/check_workflow_docs.py:151-176,278-340,380-386,458-528` | 旧规则检查、PR 模板检查、归档链接特殊处理和 warning 输出符合现阶段契约。 |

本轮未发现需要在业务代码、数据库迁移、OpenAPI 快照或部署脚本中追加修改的理由。

### 5.8 本轮未执行的操作

- 未修改、新建或删除文件。
- 未切换提交，未执行 commit、stash、reset、clean 或 push。
- 未使用 GitHub 账号、私钥或访问令牌。
- 未调用 GitHub 仓库 REST API、GraphQL API 或任何写入接口。
- 未提交 Review、评论或修改 PR。
- 未建立、修改、启停或删除 App、Environment、Project、规则集及 workflow。
- 未创建真实 clone 或 linked worktree，未执行 fetch 和 checkout。
- 未执行真实 GitHub 探针或消耗真实 GitHub API 额度。
- 未将仓库文件、代码、凭据或业务数据发送给外部服务。
- 未获取或参考另一位审阅方的第九轮报告。
- 所有实际执行的 Python 命令均带 `-B`，脚本行为回归和预算推演均在进程内完成。

## 六、GitHub 可行性核对

本轮外部核对只使用 `docs.github.com` 的公开官方文档。

以下判断区分官方文档明确支持的能力、当前契约自己的工程约定，以及仍然需要在实现单和探针上取得的实际证据。

### 6.1 合并前核对、运行身份和检查结果

| 核对项 | 本轮判断 | 官方依据与后续条件 |
| --- | --- | --- |
| PR 详情及列表返回 head、base、标签和状态 | 可行 | [Pull requests API](https://docs.github.com/en/rest/pulls/pulls) 的回应提供相关字段，可用于现有身份核对和 R9-01。 |
| `base.sha` 是否实时跟随目标分支 | 未找到严格时限保证 | 同一官方接口说明没有给出本轮可确认的刷新时限。接受最后重新读取 `main`，需要保留非原子读取边界。 |
| 按 workflow 文件名取得 ID | 可行 | [Workflows API](https://docs.github.com/en/rest/actions/workflows) 支持使用工作流文件名作为查询参数。 |
| Re-run 的运行编号和 attempt | 已确认 | [Variables reference](https://docs.github.com/en/actions/reference/workflows-and-actions/variables) 明确 `GITHUB_RUN_ID` 保持不变，`GITHUB_RUN_ATTEMPT` 从 1 开始递增。 |
| 指定 attempt 读取 job | 可行 | [Workflow jobs API](https://docs.github.com/en/rest/actions/workflow-jobs#list-jobs-for-a-workflow-run-attempt) 提供对应接口，公开资源存在无需认证的读取路径。 |
| `head_sha` 和 `created` 过滤 | 可行 | [Workflow runs API](https://docs.github.com/en/rest/actions/workflow-runs) 支持过滤，并规定相关搜索最多返回 1,000 条。达到 1,000 条直接拒绝可以保留。 |
| 并发组执行顺序 | 需要按实际 job 判断 | [Control the concurrency of workflows and jobs](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency) 支持并发控制，不能直接从运行创建顺序推出实际执行顺序。 |
| `run_started_at`、`updated_at`、job 取消和跳过的实际形状 | 需要实测 | 保留 E-16、E-17。M-43 对缺少必要字段的保守处理正确。 |
| 核对途中新的运行和其他运行 Re-run | 接口有能力重新读取，契约需补齐 | [Workflow runs API](https://docs.github.com/en/rest/actions/workflow-runs) 可重新取得窗口内运行。现有最后复核没有覆盖所有相关运行，见 R9-02。 |
| 按 gate App 筛选 check suites | 可行 | [Check suites API](https://docs.github.com/en/rest/checks/suites) 支持 `app_id` 过滤。 |
| 枚举 suite 中全部同名检查 | 可行 | [Check runs API](https://docs.github.com/en/rest/checks/runs) 支持 `filter=all`，并建议在单个 Git reference 的 suite 数量过多时分层枚举。 |
| 同一 suite 中的同名检查上限 | 每个 suite 1,000 个 | [Check runs API](https://docs.github.com/en/rest/checks/runs) 说明超过后开始清理较早记录。G-130 中的 980 个结果未超过这一限制。 |
| 一个 App 在同一提交上的多个 suite 及其历史分布 | 需要实测 | 当前契约和 G-119、G-134 已允许这种输入。本轮预算推演遵循该输入模型，实际平台行为仍需记录。 |

### 6.2 额度与限流

| 核对项 | 本轮判断 | 官方依据与后续条件 |
| --- | --- | --- |
| `GITHUB_TOKEN` 的 REST 额度 | 普通仓库每小时 1,000 次正确 | [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)。 |
| `GITHUB_TOKEN` 的 GraphQL 额度 | 普通仓库每小时 1,000 点正确 | [GraphQL rate limits](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api)。 |
| GitHub App 安装令牌的主要额度 | 每小时至少 5,000 次的基础值正确 | [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 说明具体额度可随安装范围变化，运行时读取 `limit` 合理。 |
| `GET /rate_limit` | 第九版处理正确 | [Rate limit API](https://docs.github.com/en/rest/rate-limit/rate-limit) 将其定位为周期概况，实际请求的响应头具有更高优先级。 |
| GraphQL `rateLimit.cost` | 可行 | [GraphQL rate limits](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api) 支持获取实际查询成本，计算公式和限制可能调整。采用上次实际值重新估算可以接受。 |
| GraphQL 20 点预留 | 仓库自己的工程约定 | 官方没有要求固定留 20 点。当前按剩余轮数计算的方案与该约定一致。 |
| gate App 50 次预留 | 仓库自己的工程约定 | 允许保留，但需要补足结构性容量不足和未知成本的规则，见 R9-03、R9-04。 |
| 主要限流恢复 | 处理方向正确 | [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 要求主要额度耗尽后等待恢复时间。 |
| 次级限流状态查询 | 没有可用的状态查询接口 | [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 明确无法直接检查次级限流状态。 |
| 次级限流退避和停止 | 单次运行内处理合理 | [REST API best practices](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api) 建议遵守服务器等待要求、递增退避并限制重试次数。 |
| 次级限流共享范围 | 不能作过强保证 | [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 明确 REST 和 GraphQL 共用并发请求限制，其他限制仍应保守处理。 |
| 跨运行提前重试 | 仍有风险，已披露 | 官方警告持续限流期间请求可能导致集成被禁止。接受本 PR 的人工恢复方案，实际启用后必须保留该风险说明。 |
| 低信任触发器缓存写入 | 第九版依据正确 | [Dependency caching reference](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching) 和 [Workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#cache-mode) 区分默认权限和显式写权限，并警告缓存投毒风险。 |
| 安装令牌过期 | 一小时正确 | [Generating an installation access token](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app) 明确有效期为一小时。退避结束以后按需重新换令牌合理。 |
| 看板 mutation 的发送间隔 | 可作为降低次级限流概率的措施 | [GraphQL rate limits](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api) 和 [REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 支持保守限速。B-39 已正确区分点数限制与内容创建限制。 |

### 6.3 身份、权限、规则集和看板

| 核对项 | 本轮判断 | 官方依据与后续条件 |
| --- | --- | --- |
| App 提交原生 Review | API 支持 | [Pull request reviews API](https://docs.github.com/en/rest/pulls/reviews) 支持指定 `commit_id`、`APPROVE` 和 `REQUEST_CHANGES`。 |
| App 的批准是否计入原生必需批准 | 必须实测 | 保留 E-1 以及不同 Contents 权限对应的决策表。不能仅凭 Review 创建成功判定原生批准数已满足。 |
| 机器人账号编号及 GraphQL login | 必须实测 | 保留 E-21、E-1、E-5，登记证据和正式验收证据分开。 |
| gate App 作为必过检查来源 | 配置前提正确 | [Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) 对安装权限、近期 check run 及既有必过检查提出条件。实际来源绑定仍以 E-12 为准。 |
| `bypass_actors` 读取 | 第九版处理正确 | [Rules API](https://docs.github.com/en/rest/repos/rules) 明确只有具备规则集写权限的调用者才能取得该字段，不能将缺失字段当成空名单。 |
| Environment 只允许 `main` | 有官方依据，必须负向实测 | [Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) 说明部署分支和 tag 条件按运行的 `GITHUB_REF` 匹配。保留 E-8 占位值测试。 |
| PR 和 Issue 的手动关联 | 查询方向正确 | [GraphQL Pull requests](https://docs.github.com/en/graphql/reference/pulls) 和 [GraphQL Issues](https://docs.github.com/en/graphql/reference/issues) 的关联字段默认包含手动关联，`includeClosedPrs` 默认排除关闭的 PR。保留 E-13、E-18。 |
| `workflow_run` 及其他事件的实际触发行为 | 需要实测 | [Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows) 提供事件基础行为。实际 relay 路径、跳过、取消和事件顺序仍应由 E-16、E-17 记录。 |
| 六项 CI 与 gate App 是否共同满足规则集 | 必须实测 | 保留 E-3。不能同时满足时回退第一步，不放宽检查来源。 |
| 情况 B 的对话解决要求 | 必须实测 | 保留 E-7。批准数为零时仍须实际验证未解决对话能够阻止合并。 |
| 个人 Project 权限和云端代理行为 | 必须实测 | 保留 E-4、E-10，先使用最小 `project` scope，记录实际权限缺口。 |
| REST API 版本 | 当前契约版本仍在支持期内 | [API Versions](https://docs.github.com/en/rest/about-the-rest-api/api-versions) 列明 `2022-11-28` 的支持期截至 2028-03-10。 |

本轮没有通过 GitHub 账号、仓库 API 或真实探针验证本仓库当前的权限、安装、规则集、工作流和 Project 配置。上述需要实测的事项继续由实现单负责，不单独构成本契约单的阻塞问题。

### 合并前需要关闭的问题

| 编号 | 级别 | 要求 |
| --- | --- | --- |
| R9-01 | P1 | 合并前不能忽略已经读取到的风险等级变化，确认结果采用的风险要求仍然有效 |
| R9-02 | P2 | 补齐运行列表首次读取以后其他运行的 Re-run、失败和新增运行核对，明确观察截止点 |
| R9-03 | P2 | 修正完整额度下仍可能永久停滞的预读与细算条件，明确容量异常恢复及对其他 PR 合并的影响 |
| R9-04 | P2 | 定义预读失败、已有结果数量未知时的预算和重读顺序 |
| R9-05 | P3 | 给核对脚本缺少恢复时间头的次级限流补充等待 fallback，不阻塞批准 |
| R9-06 | P3 | 统一分批计算及多次读取的保证边界，不阻塞批准 |
| R9-07 | P3 | 补齐非完整摘要字段和 Review 脚本可信副本兜底测试，不阻塞批准 |

指定文档检查、两组 Git 差异格式检查、91 组文档检查脚本回归和静态配置核对均通过。

第九版对目标 PR 身份、`main` 版本复核、次级限流等待、GraphQL 停止线、独立 clone 检查和云端私钥限制的修改可以保留。

当前仍有 **1 项 P1 和 3 项 P2** 未闭环，维持需修改（CR）。完成上述四项阻塞修订，并同步受影响的 LLD、API、TDD、AC、HLD 和 ADR 后，再送下一轮复查。

— ChatGPT（-astra），审阅方二