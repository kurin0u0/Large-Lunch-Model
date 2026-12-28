# ADR 0026 · 带凭据的自动任务只跑 `main` 上审过的代码

**状态** 已采纳（2026-12-25，Opus；2026-12-27 按第二轮复查修订：改成每次全量重算，写明 relay 的边界和能保证什么；同日按第三轮复查修订：写前复核同样的输入，作废关闭的和 fork 来的 PR 留下的通过，额度分批，分开写机器保证的和靠作者核对的；同日按第四轮复查修订：合并前每次对 `main` 手动重算、用只读脚本核对，旧版本的运行不写结果，写明作废做不到的情况，三份额度各有停止线；同日按第五轮复查修订：核对脚本从可信副本跑、默认不带令牌，认准写结果的运行和它之后的运行，按等了多久排队，限流按一张表认，一个提交上有几个结果时怎么写；2026-12-28 按第六轮复查修订：运行的先后按 job 实际开始的时间认，合并前只核对这次运行建之前 6 小时以来的运行，排队超过 6 小时的运行不写结果，检查结果按 check suite 列，没算到的 PR 都按规则写好了时，分批算的运行也算成功，要合的 PR 仍要完整算出通过，次级限流有上限地等过再重发；同日按第七轮复查修订：合并前核对认准这次运行的第 1 次执行，按工作流编号认运行、按执行读 job，读完再复核一次，窗口放宽到 6 小时 10 分钟；额度按三份分开处理，`GITHUB_TOKEN` 的 REST 真用完了就什么都不写；次级限流按 `retry-after` 和倍增的退避里长的那个等，job 最多跑 120 分钟；写结果按这次运行的记录，没收到回应时内容全对上才认；同日按第八轮复查修订：合并前核对最后再读一次 `main` 和这个 PR，PR 列表里的这个 PR 要和单独读的一致；三份额度用同一种停止线，gate App 按第 7 步实际要写的算，写明各项保证的前提；次级限流能等多久按 job 剩下的时间算，写明运行之间不协调和 Owner 的恢复步骤；同日按第九轮复查修订：合并前核对比对结果里 PR 的指纹（风险标签、标题、正文、草稿状态），最后再列一次运行，满额度也算不了的提交按容量异常处理，列结果停下时收尾已列的提交，列不出结果的提交重列一次再定）。来自 PR #13 两位审阅方的意见（第一轮：[Gemini](../04-reviews/github-native-workflow-review-neon.md)、[ChatGPT](../04-reviews/github-native-workflow-review-astra.md)；第二轮：[Gemini](../04-reviews/github-native-workflow-rereview-neon.md)、[ChatGPT](../04-reviews/github-native-workflow-rereview-astra.md)；第三轮：[Gemini](../04-reviews/github-native-workflow-rereview2-neon.md)、[ChatGPT](../04-reviews/github-native-workflow-rereview2-astra.md)；第四轮：[Gemini](../04-reviews/github-native-workflow-rereview3-neon.md)、[ChatGPT](../04-reviews/github-native-workflow-rereview3-astra.md)；第五轮：[Gemini](../04-reviews/github-native-workflow-rereview4-neon.md)、[ChatGPT](../04-reviews/github-native-workflow-rereview4-astra.md)；第六轮：[Gemini](../04-reviews/github-native-workflow-rereview5-neon.md)、[ChatGPT](../04-reviews/github-native-workflow-rereview5-astra.md)；第七轮：[Gemini](../04-reviews/github-native-workflow-rereview6-neon.md)、[ChatGPT](../04-reviews/github-native-workflow-rereview6-astra.md)；第八轮：[Gemini](../04-reviews/github-native-workflow-rereview7-neon.md)、[ChatGPT](../04-reviews/github-native-workflow-rereview7-astra.md)；第九轮：[Gemini](../04-reviews/github-native-workflow-rereview8-neon.md)、[ChatGPT](../04-reviews/github-native-workflow-rereview8-astra.md)），补充 [ADR 0025](0025-rulesets-board-and-milestones-opus.md)。

**背景** 看板同步要用一个能改 Owner 所有看板的个人访问令牌；审阅位检查决定一张单能不能合，结果必须可信。可是：

- 本仓库分支开的 PR 触发 `pull_request`、`pull_request_review` 时，跑的是 PR 自己那一版的工作流，而且读得到仓库级的 secret。PR 改一下工作流，就能拿走令牌。
- 审阅位检查如果跑在 `pull_request` 上，PR 可以连检查程序和角色表一起改，让它总是通过。
- 规则集的必过检查用 `integration_id` 只能限定“是 GitHub Actions 报的”，限定不了“是哪个工作流报的”。PR 自己的工作流用 GitHub Actions 的身份报一个同名检查，也能满足要求。
- 审阅条件在同一个提交上也会变：撤销批准、改成要求修改、派活单升成高风险。这些变化有的在 PR 上没有事件，有的事件要经过 PR 自己那一版的工作流才能传到 `main`。

**选项**

1. 仓库级 secret，加上 `pull_request_target`。仓库级 secret 本仓库分支上的任何工作流都读得到，挡不住。`pull_request_target` 从 2025-12-08 起总是跑默认分支上的工作流，环境也按默认分支判断，PR 改不了它的触发；但 2026-12-02 起 GitHub 在公开仓库默认禁用它，要在 Actions 的事件策略里按工作流文件单独放行；它也不覆盖 `pull_request_review`，Review 事件照样要另想办法。
2. 凭据放进只允许 `main` 部署的环境；PR 和 Review 事件先由一个不带权限的 relay 工作流接住，再经 `workflow_run` 交给 `main` 上的工作流；审阅位检查的结果由一个专用的 GitHub App 报告，规则集只认这个 App。
3. 把自动任务放到一个单独的、受保护的 automation 仓库里，或者用一个接 Webhook 的 App 服务。更彻底，但要多维护一个仓库或一台服务器。
4. 规则集的“要求工作流通过”。仓库级规则集的可用规则里没有这一项，本仓库在个人账号下用不了。

**决定** 采用第 2 种，并且不信任何事件，每次都按当前状态从头算：列出所有打开着的 PR（看板同步是所有的卡），额度够就都重算，不够的分批。

- 环境 `review-gate` 和 `board-sync` 的部署分支都只允许 `main`。gate App 的私钥和 `PROJECT_TOKEN` 只存在这两个环境里，不放成仓库级的 secret。
- `pr-events-relay.yml` 不带权限、不用凭据、不转任何数据，只负责及时叫醒 `main` 上的任务。它跑的是 PR 自己那一版：PR 改了它，这个 PR 的事件就可能不再叫醒检查。
- `review-gate.yml` 和 `board-sync.yml` 运行在 `main` 上，不 checkout PR 的代码，不读 relay 的产物，也不从事件里认是哪个 PR：每次运行都按现在的状态，列出所有打开着的 PR（看板同步是所有的卡），额度够就都重算，不够的分批，下一次接着算。触发它们的有 relay 的 `workflow_run`、`issues` 事件、定时任务（审阅位检查每 30 分钟，看板同步每天）和手动运行。同一个任务串行运行，排队的只留最新一个；fork 来的 relay 运行不叫醒它们。
- `large-lunch-gate` 的权限只有 Checks 写和 Commit statuses 写：前者写结果；后者不用来写，只因为 GitHub 规定，规则集要把一个 App 选成检查的来源，它的安装必须带 `statuses:write`。运行时的令牌限定本仓库、只带 Checks 写。结果写成每个 PR 当前 head 上的 `review-gate` 检查，规则集的必过检查 `review-gate` 只认它的 App ID；选不到这个来源就不上规则集的第二步。
- 检查挂在提交上，分不出是哪个 PR 的。所以一个提交同时是几个打开着的 PR 的 head 时判不过；关闭了、没合进 `main` 的 PR 和 fork 来的 PR，head 上本 App 留下的通过改成不过；每个结果的 `external_id` 和摘要写明是给哪个 PR、哪个目标分支和 head、按哪一版 `main`、由哪一次运行的第几次执行在什么时候算的，完整判定还带 PR 的指纹（标题、正文、草稿状态和标签），属于别的 PR 或别的目标分支的结果当成没有，这个 PR 按没有结果的排队。
- 写之前把同样的输入（PR 列表、PR、文件、提交、Review、关联的单）和 `main` 现在的提交再读一遍，没变才写，最多三轮；`main` 有了更新的一版，旧的运行不再写。意外读不全、读失败、写不了，都不写出通过；打开着的 PR 列不全，这次运行什么都不写。每一批写之前都看一次 `main` 的版本；一个提交上本 App 的结果有几个，就都更新成一样的，列不出现有结果的提交不写。
- `GITHUB_TOKEN` 的 REST、GraphQL 和 gate App 的额度分开看，用同一种停止线：剩下的减去留着的，不够这个 PR 剩下几轮最多要的就停，GraphQL 按这次运行里实际花的点数，gate App 按第 7 步实际要写的次数；不够时分批算，手动运行指定的 PR 先算，其余按等了多久排：有自己结果的按上次读取的时间，没有的排在后面；没算到的 PR 写成“没算到”，读取时间不变，这样的运行照样算成功、带提醒；列现有结果到了停止线就不再列、不细算，已经列过的提交写成“没算到”；列不出现有结果的提交重列一次，还列不出就这次不细算也不写，运行标成失败。一个 PR 自己最多 118 次 REST，额度恢复以后至少算得完排在最前面的那个，所以每个 PR 最后都算得到（前提是手动运行不连着占满额度、gate App 每小时的额度够、GraphQL 每轮花的和停止线按的一样；满额度也细算不了的提交，比如结果比 gate App 每小时的总额度还多，是容量异常：不细算，先清掉上面的旧通过，写明原因，由作者推新提交解决，清不掉的运行标成失败、全仓库暂停合并）；合并前的手动运行先算要合的 PR，别的 PR 没算到不挡它。限流和读失败按一张表认，次级限流先于主要限流，主要限流先于读失败；`GITHUB_TOKEN` 的 REST 真用完了，没法再确认 `main` 的版本，就什么都不写，运行标成失败。碰上次级限流，这次运行用的令牌都停下（两个令牌、三份额度），按 `retry-after` 和倍增的退避里长的那个等，能等多久按 job 剩下的时间算，第四次等完或者等不过来的运行标成失败。运行之间不传限流标记，下一次运行碰上以后才会等；等不过来的，由 Owner 停用两个工作流，等过 GitHub 要求的时间再启用。排队超过 6 小时的运行不写结果。
- 检查程序、角色表和看板配置都读 `main` 上的版本；改到工作流、`tools/github/`、角色表、看板配置、规则集配置的 PR 必须是 `风险:高`。

没选第 1 种：要为一个被 GitHub 默认禁用的触发方式开例外，换来的只是 PR 事件那一半；Review 事件那一半照样要靠 relay 和定时的从头重算。第 3 种以后要更强的保证时再议。

**后果**

- PR 改检查程序、角色表或 `main` 上的工作流，合并以前都不生效；PR 改 relay，改不了检查怎么算，拿不到凭据，冒充不了 gate App，只能让结果更新得慢，而且这样的 PR 要两个人批；PR 自己报的同名检查不算数。
- Owner 是仓库管理员，能编辑或停用规则集。规则集是 Active、绕过名单为空时，Owner 的推送和合并也照样受约束；Owner 先改规则集再改 `main`，这一点不在防范范围内。
- **机器保证的**：规则集认的结果只能由 `main` 上的程序用 gate App 的私钥写；写出来的通过都按完整读到、复核过的输入算，写之前最后一次读到的 `main` 还是这一版程序；读写失败不会写出通过；额度不够时每个 PR 最后都算得到（打开着的 PR 不超过 100 个、手动运行不连着占满额度、gate App 每小时的额度够时；容量异常的提交除外，要作者推新提交），合并前的手动运行先把要合的 PR 算完；关闭的（7 天内更新过的）、fork 来的、额度不够没算到的 PR 留下的通过，在列得全、读得到、写得进、运行没被取消的时候会被作废（[LLD 7.6](../github-native-workflow/lld-opus.md#76-能保证什么不能保证什么)）。
- **不保证的**：旧的通过一定被作废，关闭超过 7 天的、写失败的、安装少了 Checks 写的、运行被取消的，旧的通过会留着，规则集照样认；实时一致，结论只代表读取区间里的状态，REST 和 GraphQL 也给不出同一时刻的快照；多快重算，有事件的改动一般一两分钟内，没有事件的（侧栏手动关联、PR 改坏了 relay、relay 没跑起来、用 `GITHUB_TOKEN` 做的改动）等定时任务或手动运行，而 GitHub 说定时任务高峰时会晚到，排队的还可能被丢掉；一定跑得起来，并发组名在整个仓库里通用、不分大小写，PR 自己那一版的工作流用同样的组名，能顶掉排队中的检查，带上 `cancel-in-progress` 还能取消正在跑的，这只会让结果停在旧的上，写不出错误的通过；按 PR 隔开，同一个提交先后给两个 PR 用时，新的 PR 第一次算完以前，规则集看到的是旧的结果；限流期间不再发请求，碰上次级限流以后自动停下只在一次运行里管用，下一次运行和另一个工作流的运行不知道还在限流期内。
- 这几条由作者合并前按 [LLD 7.7](../github-native-workflow/lld-opus.md#77-合并前核对) 补上（流程 6.3 第 9 步）：每次都在 Actions 页对 `main` 手动运行一次（不用 Re-run，它沿用原来那次的编号和提交，跑的可能是旧版的程序），跑完从可信副本跑只读的 `tools/github/merge_check.py`，默认不带令牌。可信副本是固定放在 `~/.cache/large-lunch-model/main-copy`、只用来跑这类脚本的干净 clone，启动前用 `git` 核对它是这个路径上的独立 clone、干净、等于 GitHub 上的 `main`，不靠脚本自己查。脚本核对：结果是 gate App 写的通过，属于这个 PR 现在的目标分支和 head，由这次运行的第 1 次执行或之后成功跑完重算的运行按现在的 `main` 写的（按工作流编号认运行，按执行读 job）；运行的先后按 job 实际开始的时间认，并发组不保证先建的先跑；这次运行以后没有没成功的运行（job 被 `if` 跳过的不算；排队时被顶掉的，要有一个 job 在它建了以后才开始、成功跑完重算的运行，这次运行也算），没有 Re-run；这次运行建之前 6 小时 10 分钟以来没有没跑完的运行，更早建的写不出结果（多看的 10 分钟抵消时钟偏差）；这个 PR 打开着、不是草稿、正好带一个风险标签，单独读和在 PR 列表里都对得上，结果里的指纹和现在的 PR 一样（结果算完以后标题、正文、草稿状态和标签都没改过），没有别的 PR 用同一个提交；读完再复核一次这次运行、写结果的运行、`main` 和这个 PR 都没变，再列一次运行也和第一次列的一样（又有运行的，等它们结束再跑一次脚本）；脚本自己也是 `main` 现在的版本。输出“可以合并”才合；别的结论按 LLD 7.7 第 5 步分情况处理，第 2 步一共最多做三次（第一次也算），还不行就不合并，交给 Owner。从核对到点下合并之间的空档接受；合并提交由合并的人写，标题和正文不写关闭关键字，合并以后看关掉的单。本仓库别的工作流不能用 `review-gate`、`board-sync` 作组名，改工作流的 PR 由两位审阅方核对。
- 读 PR、Review 和关联的单用 `GITHUB_TOKEN`，REST 每个仓库每小时 1,000 次，GraphQL 另有 1,000 点，仓库里的工作流共用（GraphQL 主要和看板同步共用）；gate App 的安装令牌另算，用来列现有结果和写结果。三份各有停止线，看板同步按每个查询回应里的实际剩余，在 `GITHUB_TOKEN` 的 GraphQL 剩下不到 200 点时就停，给审阅位检查留着；看板的全量核对不承诺一次读得完，读不完的在摘要里列出，连着几次都这样由 Owner 处理。打开着的 PR 多、事件密的时候额度会不够，没算到的 PR 要等下一次，额度每小时恢复；仓库 60 天没有动静时，GitHub 会停掉定时任务，要在 Actions 页重新启用。
- 多一个 App、两个环境要 Owner 建；gate App 的私钥存在 GitHub 的环境 secret 里，不放到 Mac 上。
- 第一次引入这几个工作流的那张单，自己用不上它们：工作流要先在 `main` 上才会生效。
- 环境限制不了是哪个工作流文件引用它，`main` 上的任何工作流都能用；所以改工作流的 PR 算高风险。部署分支限制对 `workflow_run`、`issues`、`schedule`、`workflow_dispatch` 生效，要在实现单上实测（[TDD](../github-native-workflow/tdd-opus.md) E-8）。
