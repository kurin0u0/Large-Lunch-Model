# Changelog

一个需求从拍板到全量发布是一个开发节点（[规则 4](docs/00-workflow/agent-workflow.md#规则-4开发节点按需求算)）。每张单合并时在「未发布」末尾加一行；节点全量发布时，把属于它的行移到新的一节。不上线部署的节点（纯文档、流程或本地工具）合并时直接写在节点的标题下。格式：

```text
## 未发布
- <新增/变更/修复/移除>：<一句话>（#PR，节点 <node>）

## <日期> · <节点名> · <模型名>
- 新增 / 变更 / 修复 / 移除：……
- 节点文档：docs/<node>/
```

## 未发布

（暂无）

## 2026-12-25 · GitHub 原生协作 · opus

- 新增：契约单。节点文档 [docs/github-native-workflow/](docs/github-native-workflow/spec-opus.md)，[ADR 0024](docs/adr/0024-role-github-apps-and-native-review-opus.md)（每个角色一个 GitHub App，审阅改用原生 Review）、[ADR 0025](docs/adr/0025-rulesets-board-and-milestones-opus.md)（`main` 规则集分两步上，只允许 merge commit；看板、标签和里程碑跟踪进度，看板按 PR 状态自动同步）和 [ADR 0026](docs/adr/0026-credentials-only-in-reviewed-main-opus.md)（带凭据的自动任务只跑 `main` 上审过的代码）。流程文档、`CONTRIBUTING.md`、`AGENTS.md`、Agent 规则和 PR 模板改成以 Review 和规则集为准，写明过渡期；流程文档第 11 节加第 11 条，待 Owner 验收时确认；ADR 0021 和 0023 加修订说明；文档检查脚本把“没法点 Approve”“审阅以 PR 评论为准”列为旧说法，PR 模板也纳入旧说法检查。需求 [#11](https://github.com/kurin0u0/Large-Lunch-Model/issues/11)。
- 评审：Antigravity（Gemini，审阅方一）和 Codex（ChatGPT，审阅方二）各审一轮，都要求修改（P1 分别 2 条、4 条），27 条意见逐条记在[审阅意见处理记录](docs/github-native-workflow/review-resolution-opus.md)（原文：[Gemini](docs/04-reviews/github-native-workflow-review-neon.md)、[Codex](docs/04-reviews/github-native-workflow-review-astra.md)）。主要改动：看板令牌和审阅位检查的凭据放进只允许 `main` 的环境，带凭据的任务只跑 `main` 上的代码；审阅位检查的结果由专用的 `large-lunch-gate` App 报告，PR 改不了；派活单和 PR 都打风险标签（新增 `风险:普通`），PR 不低于派活单；Review 绑定审阅时的 SHA；第二步在网页上编辑同一个规则集，按 App 的批准算不算数分两种情况；看板同步只认自己人；App 去掉 Issues 权限；`CONTRIBUTING.md` 不再允许 squash。
- 第二轮复查：两位都还要求修改（Gemini 新提 4 条 P2、3 条 P3；Codex 新提 3 条 P1、7 条 P2、2 条 P3），逐条记在处理记录的第二轮一节（原文：[Gemini](docs/04-reviews/github-native-workflow-rereview-neon.md)、[Codex](docs/04-reviews/github-native-workflow-rereview-astra.md)）。主要改动：审阅位检查和看板同步不再从事件里认 PR，每次按当前状态全量重算、串行运行，另加 `issues` 事件、定时任务和手动运行，补上同一个提交上撤销批准、派活单升级风险这类变化的重算；写明结论只代表读取那一刻，作者合并前核对读取时间；改到工作流、`tools/github/`、角色表、看板或规则集配置的 PR 必须是高风险；一个提交同时是几个 PR 的 head 时判不过；gate App 按 GitHub 文档加 Commit statuses 写，第二步先绑定检查来源，选不到就不上；`--check` 用不限定仓库的令牌核对安装范围；角色 App 的 Contents 从只读开始，探针拆成三次；方案原稿的例外只在带 `契约单` 标签的派活单上。
- 第三轮复查：两位都还要求修改（Gemini 新提 2 条 P2、4 条 P3；Codex 新提 2 条 P1、6 条 P2、1 条 P3），逐条记在处理记录的第三轮一节（原文：[Gemini](docs/04-reviews/github-native-workflow-rereview2-neon.md)、[Codex](docs/04-reviews/github-native-workflow-rereview2-astra.md)）。主要改动：列全判定输入，写前把同样的输入连同 PR 列表再读一遍；结果写明是给哪个 PR、目标分支和 head 算的，关闭的和 fork 来的 PR 留下的通过改成不过；REST 和 GraphQL 的额度分开看、分批算，没算到的不留通过；分开写机器保证的和不保证的（实时、准时、一定跑得起来、按 PR 隔开），新增合并前核对的步骤，拿不准就对 `main` 手动运行、不用 Re-run；Review 的作者按机器人账号的编号认；方案原稿的例外只认契约单上登记过路径和内容的原稿，审阅方对照拍板记录核对；重命名前的路径也算高风险路径；gate App 每次运行核对安装权限；第二次探针起换成从带审阅位检查的 `main` 推出的干净基线，来源绑定单独测，新增第四次探针测旧结果和并发组；文档检查脚本按 GitHub 的规则解析以 `/` 开头的链接，审阅原文的兜底只认仓库顶层目录，并打印提示。
- 第四轮复查：两位都还要求修改（Gemini 新提 2 条 P2、3 条 P3；Codex 新提 1 条 P1、6 条 P2、2 条 P3），逐条记在处理记录的第四轮一节（原文：[Gemini](docs/04-reviews/github-native-workflow-rereview3-neon.md)、[Codex](docs/04-reviews/github-native-workflow-rereview3-astra.md)）。主要改动：合并前不再翻时间线判断结果新不新，每次都对 `main` 手动运行一次 `review-gate`（填上 PR 编号），跑完用只读的 `tools/github/merge_check.py` 核对运行、结果属于哪个 PR、按哪一版 `main` 算的、有没有别的 PR 用同一个提交、有没有运行在排队，输出“可以合并”才合，过期和没跑上的重来次数有上限；结果的 `external_id` 加上 `main` 提交和运行编号，读取时间取 GitHub 回应的 `Date` 头，`main` 有了更新的一版，旧的运行不写结果；GitHub 本身的上限和意外读不全分开处理，摘要分完整判定和其余几种，没读的写“未读取”，写明作废旧结果做不到的情况；gate App 的额度加上开头预读和停止线，每个 PR 按最坏的用量估，手动运行指定的 PR 和没有结果的先算；看板同步给审阅位检查留 200 点 GraphQL，第二个查询带上 Review，标签带上 `endCursor`；提交信息里不能写关闭关键字；原稿登记最多三行、每个文件一行，空提交不算原稿，审阅方在结论里列出核对过的原稿；四个私有 App 读不到时比对脚本报“无法验证”，审阅位检查开头用 JWT 核对 gate App 的编号；来源探针改成推到 head 分支时触发，先确认两个检查挂在同一个提交上；并发探针不开 PR，探针收尾按固定顺序。
- 第五轮复查：Gemini 批准（新提 3 条 P3）；Codex 还要求修改（新提 2 条 P1、7 条 P2、1 条 P3），逐条记在处理记录的第五轮一节（原文：[Gemini](docs/04-reviews/github-native-workflow-rereview4-neon.md)、[Codex](docs/04-reviews/github-native-workflow-rereview4-astra.md)）。主要改动：合并前核对的脚本和提交 Review 的脚本都从可信副本跑（只用来跑这类脚本的干净 clone，启动前用 `git` 核对它等于 GitHub 上的 `main`），核对脚本默认不带令牌；核对认准作者那次手动运行和写结果的运行，这次运行以后有没成功的运行、Re-run 或者没跑完的运行都不能合并，写明运行什么时候算成功，重来一共最多三次；改动的文件超过 3,000 个的不读文件列表、按改到高风险路径算，提交超过 250 条、Review 超过 300 条判不过，候选原稿提交最多三条、每条只读一页，读到的文件数和提交数要和 PR 上的对得上；一个 PR 最多约 120 次 REST，按等了多久排队，没算到的写成“没算到”，每个 PR 都轮得到，看板写明容量前提；限流和读失败按一张表认，审阅位检查和看板同步共用；每一批写之前看一次 `main`，一个提交上的几个结果都更新成一样的，新建没收到回应先重新列；PR 标题也不能写关闭关键字，合并提交由合并的人照规则写、合并以后核对关掉的单，比对脚本核对合并提交的两项设置，分范围比对，有差异时以 1 退出、优先于无法验证；权限探针每次改权限前后都记下，收尾先把角色 App 的权限改回来，还不存在的步骤跳过；并发探针记下各个时间，混进来别的运行就重做；文档检查脚本把“连着几次都过期”等说法列为旧说法。
- 第六轮复查：两位都还要求修改（Gemini 新提 2 条 P2、2 条 P3；Codex 新提 2 条 P1、7 条 P2、2 条 P3），逐条记在处理记录的第六轮一节（原文：[Gemini](docs/04-reviews/github-native-workflow-rereview5-neon.md)、[Codex](docs/04-reviews/github-native-workflow-rereview5-astra.md)）。主要改动：合并前核对按 job 实际开始的时间认运行的先后，只列这次运行建之前 6 小时以来的运行，超过 1,000 个不合并，“成功跑完了重算”要运行、job 和重算那一步都成功；审阅位检查不让排队超过 6 小时的运行写结果；检查结果按 check suite 列，写结果按提交记账，写了没收到回应的先重新列再认；额度不够分批算、“没算到”都写好了的运行算成功，合并前的手动运行先把要合的 PR 算完；几种限流信号按更严的认，次级限流有上限地等过再重发，等不过交给 Owner；看板每个查询带 `rateLimit`、按实际额度停，改卡一次一个、隔 1 秒，不再承诺容量；设置比对用到真实凭据时也从可信副本跑，令牌只经 `--token-env` 给，PR 里改过的配置只当数据读；机器人账号的编号逐个角色核对，接口读不到时以每个角色自己的 Review 作者记录作独立证据；探针的临时规则集不含六项 CI；启动加 `-S`；“重来三次”“只从干净的 `main` 副本运行”登记为旧说法，新增两个合并提交的人工验收场景。
- 第七轮复查：Gemini 批准（新提 4 条 P3）；Codex 还要求修改（新提 1 条 P1、7 条 P2、2 条 P3），逐条记在处理记录的第七轮一节（原文：[Gemini](docs/04-reviews/github-native-workflow-rereview6-neon.md)、[Codex](docs/04-reviews/github-native-workflow-rereview6-astra.md)）。主要改动：合并前核对按工作流编号和三种 `path` 写法认运行，只认这次运行的第 1 次执行，按执行读每个运行的 job，结果带上第几次执行，读完再复核一次这次运行和写结果的运行，窗口放宽到 6 小时 10 分钟，到了 1,000 个运行就不合并；审阅位检查开头先读一次额度，三份额度分开处理，`GITHUB_TOKEN` 的 REST 真用完了什么都不写，停止线按实际的共同读取和每个提交上的结果数算；写结果按这次运行的记录，新建没收到回应时内容全对上才认，“没算到”的提交上不留通过；次级限流按 `retry-after` 和 60、120、240、480 秒的退避里长的那个等，两个工作流的 job 都放宽到 120 分钟，等不过来的请 Owner 停用工作流；可信副本固定放在一个路径，建副本、更新、启动前核对分开写，每条命令都要以 0 退出；读不到的机器人账号先在探针上登记编号；合并提交的人工验收只看合并框、不改仓库设置；流程文档按 LLD 7.7 第 5 步分情况写不能合并时怎么办，`运行没成功就不合并`、`没得到“可以合并”的重新手动运行` 登记为旧说法。
- 第八轮复查：Gemini 批准（新提 3 条 P3）；Codex 还要求修改（新提 1 条 P1、5 条 P2、2 条 P3），逐条记在处理记录的第八轮一节（原文：[Gemini](docs/04-reviews/github-native-workflow-rereview7-neon.md)、[Codex](docs/04-reviews/github-native-workflow-rereview7-astra.md)）。主要改动：合并前核对单独读一次要合的 PR，PR 列表里的它要和单独读的一致，最后复核时再读一次 `main` 和这个 PR，碰上限流只重跑脚本；三份额度用同一种停止线，GraphQL 按实际花的点数，gate App 按第 7 步实际要写的次数，每个提交写之前看够不够写完，结果比每小时额度还多的提交写明原因；次级限流能等多久按 job 剩下的时间算，写明运行之间不协调，加上 Owner 的恢复步骤；可信副本的更新和启动前核对都先跑同样四行认副本，云端不取角色 App 的私钥；看板同步认 relay 的条件和审阅位检查一样，摘要写上第几次执行。
- 第九轮复查：Gemini 批准（新提 3 条 P3）；Codex 还要求修改（新提 1 条 P1、3 条 P2、3 条 P3），逐条记在处理记录的第九轮一节（原文：[Gemini](docs/04-reviews/github-native-workflow-rereview8-neon.md)、[Codex](docs/04-reviews/github-native-workflow-rereview8-astra.md)）。主要改动：完整判定的 `external_id` 带上 PR 的指纹 `meta`（标题、正文、草稿状态和标签），合并前核对要求 PR 不是草稿、正好带一个风险标签，按现在的 PR 算出的指纹和结果里的一样，最后复核再按同样的条件列一次运行，又有运行的输出“等一下”；列现有结果到了停止线就不再列、不细算，已经列过的提交写成“没算到”，下一次运行能往下列；满额度也细算不了的提交按容量异常处理，先清掉旧通过，清不掉的全仓库暂停合并，写明恢复顺序；列不出现有结果的提交重列一次，还不行记成“不知道”，这次不写；合并前核对碰上限流时按回应头打印什么时候再跑；“全量重算”的说法改成列出全部、额度够就都算、不够分批。
- 第十轮复查：Gemini 批准（新提 3 条 P3）；Codex 还要求修改（新提 3 条 P2、4 条 P3），逐条记在处理记录的第十轮一节（原文：[Gemini](docs/04-reviews/github-native-workflow-rereview9-neon.md)、[Codex](docs/04-reviews/github-native-workflow-rereview9-astra.md)）。主要改动：一个提交上本 App 的结果超过 1,000 个算容量异常，不看额度，只把上面的通过改成不过（可以分几次改），运行成败只看还有没有通过；按每次运行都要花的（开头核对、列的页数、共用的提交每次要写的、结果最多的提交，再加 50）算整个仓库的容量，不超过 `limit` 时能证明每个 PR 最后都算得到，超过时运行页报错，写明恢复办法，关掉的 PR 要等一段时间才不再列（第十一轮改成按最后更新的时间算）；列现有结果不再按 head 数预估，停下以后能写多少照实写；关闭的、fork 来的和共用的提交列不出时不重新列；合并前核对再列运行时先认字段，标签不看顺序，能保证的范围收窄到规定要比的字段；PR 模板合并前的两条改成照做不勾，最后一次手动运行以后不再改正文；里程碑在 Claude 领取需求时建。
- 第十一轮复查：Gemini 批准（新提 3 条 P3）；Codex 还要求修改（新提 2 条 P2、4 条 P3），逐条记在处理记录的第十一轮一节（原文：[Gemini](docs/04-reviews/github-native-workflow-rereview10-neon.md)、[Codex](docs/04-reviews/github-native-workflow-rereview10-astra.md)）。主要改动：目标分支名长的或者带别的字符的，`external_id` 里写成固定长度的标识（`~` 加 SHA-256 的前 32 个十六进制字符），不再判不过，下一次运行认得出自己写的“没算到”；列现有结果改成每读一页以前看一次停止线，停在中间的提交记成“不知道”；没列全时整个仓库的容量分够、不够、判断不了三种，下限超过 `limit` 就报不够、写明停在哪个提交，输入不变时满额度的运行不会一直判断不了；gate App 碰上主要限流也用已经记下的算一遍容量；恢复办法改按关闭的 PR 最后更新的时间，共用的容量异常提交要几个 PR 都推新提交；重新分组换上的提交在新的一轮以前先列；合并前核对对 R 也认 `run_attempt`；收窄停下以后能写多少和指纹比得出什么的说法。
- 第十二轮复查：Gemini 批准（新提 1 条 P3）；Codex 还要求修改（新提 1 条 P2、5 条 P3），逐条记在处理记录的第十二轮一节（原文：[Gemini](docs/04-reviews/github-native-workflow-rereview11-neon.md)、[Codex](docs/04-reviews/github-native-workflow-rereview11-astra.md)）。主要改动：整个仓库的容量里，还没有 suite、要新建结果的提交按 gate 第一次写了以后的 2 页算，不会先算成够、写过一次又变成不够；PR 列表没读全时容量不判够；写明容量证明按的额度模型，回应头对不上时摘要另写；写了没收到回应以后重新列用停止线留的 50 次；目标分支的标识只认 ASCII，合并前核对加用例；TDD 343 个用例。
- 第十三轮复查：Gemini 还要求修改（新提 1 条 P2、2 条 P3）；Codex 还要求修改（新提 1 条 P2、5 条 P3），逐条记在处理记录的第十三轮一节（原文：[Gemini](docs/04-reviews/github-native-workflow-rereview12-neon.md)、[Codex](docs/04-reviews/github-native-workflow-rereview12-astra.md)）。主要改动：G-155 第三种输入按停止线重写三次运行（第一次 A、B 都细算）；G-145、G-148、G-152 跟上没有 suite 的提交按 2 页算的规则；写了没收到回应以后重新列，没收到回应的那一次也算进还要写的；E-22 加确认不了的情况；合并前核对写明 `main` 比完整提交的前 12 位；G-137 拆成两个 suite；TDD 344 个用例。
- 第十四轮复查：Gemini、Codex 都批准（分别新提 2 条、3 条 P3），PR #13 按 `fbbc246` 合进 `main`；原文（[Gemini](docs/04-reviews/github-native-workflow-rereview13-neon.md)、[Codex](docs/04-reviews/github-native-workflow-rereview13-astra.md)）和 P3 的修改在合并后的单里补上：停止线的两种等号边界写清，G-152 限定 suite 数，G-149、G-150 写明两个 suite，ADR 0026 补原文链接。
- 说明：标签和里程碑已在 GitHub 上建好；4 个 App、两个环境、规则集、看板和看板同步用的令牌等 Owner 在网页上操作。设置文件、提交 Review 的脚本、审阅位检查、看板同步和规则集第二步各开一张单。

## 2026-12-21 · 多 Agent 协作流程 v2 · opus

- 新增：[多 Agent 协作流程 v2](docs/00-workflow/collaboration-process-opus.md)，把 Owner 画的[泳道图](docs/00-workflow/collaboration-flow.webp)写成可执行的步骤：Owner 加 Claude、Gemini、ChatGPT、Grok、DeepSeek 五个角色；需求、方案、设计与契约、开发、发布、上线后六个阶段；每张单的合并闭环；发布时高危操作要 Owner 手动批准。
- 变更：[Agent 规则](docs/00-workflow/agent-workflow.md) 3 改成一单一个短分支、一两天内合、作者开 PR 作者合并，冲突时作者 rebase 自己的分支（[ADR 0021](docs/adr/0021-role-lanes-and-author-merge-opus.md)）；规则 4 改成开发节点按需求算，本文件改为按需求记，并新增「未发布」一节（[ADR 0022](docs/adr/0022-node-per-requirement-opus.md)）。
- 变更：`CONTRIBUTING.md`、`AGENTS.md`、[文档索引](docs/README.md)同步新流程；CI 表补上 `web` 任务，并对照五类自动检查列出缺口。
- 新增：PR 模板，以及需求、数据需求单、派活单三个 Issue 模板（[ADR 0023](docs/adr/0023-issues-for-requirements-and-tickets-opus.md)）；文档检查脚本 `tools/docs/check_workflow_docs.py`，逐字核对原图的 132 处文字是否写进了正文，两块灰底区域是否画进了 mermaid 图，并按 GitHub 的格式校验 Issue 模板。
- 评审：合入前请 Antigravity（Gemini，审阅方一）审阅。第一轮需修改，15 条意见全部处理，逐条记在[审阅意见处理记录](docs/collaboration-workflow/review-resolution-opus.md)（[第一轮原文](docs/04-reviews/collaboration-workflow-review-neon.md)）；第二轮复查批准（[第二轮原文](docs/04-reviews/collaboration-workflow-rereview-neon.md)），3 条 P3 建议留给以后的单。主要改动：改正对原图的两处误读（“拿不准或是当事方，交给你”“解完冲突再查一次”）；契约单只改设计文档，OpenAPI 快照和迁移跟着后端实现单走；高危操作的 Owner 批准不能跳过；审阅位先排除写过代码的人再按顺序选；需求优先级写在 Issue 标题里。
- 确认：2026-12-25 Owner 确认流程文档第 11 节的 10 条补充规则，本节点完成。同一张小单处理了复查留下的 3 条 P3 建议：PR 模板注明不上线节点的 CHANGELOG 写法；检查脚本把「自查」列为必需小节，读不了的文件记成问题而不崩溃；契约单合入的方案原稿不算“写过代码”，写过原稿的角色仍可审阅。这张小单经 Antigravity 审阅：第一轮需修改 3 条（检查脚本读锚点目标时会崩溃等），改完复查批准（[审阅原文](docs/04-reviews/confirm-workflow-rules-review-neon.md)、[复查原文](docs/04-reviews/confirm-workflow-rules-rereview-neon.md)）。用 GitHub 自带的看板、原生 Review 和规则集落地流程另开需求 [#11](https://github.com/kurin0u0/Large-Lunch-Model/issues/11)。
- 说明：本节点没有业务代码、迁移或 API 变更。安全扫描、评测集回归、前端契约测试、前端预发、高危操作审批、生产环境、功能开关、灰度和监控还没有，列在流程文档 6.4 和 7.1，按新流程另开单。节点文档：[docs/collaboration-workflow/](docs/collaboration-workflow/spec-opus.md)。

## 2026-12-20 · React 前端应用 · opus

- 新增：`apps/web/` 前端应用，实现规范 v0.4 的全部页面：首页、搜索（门店 / 菜品）、门店、菜品、问 AI 娘、登录、注册、找回密码、我的，桌面与手机两种布局，浅色与暗色「夜港」，五位 AI 娘。
- 决定：技术栈改为 React 19 + Rsbuild（Rspack）+ React Router 7 + Ant Design 6 + TanStack Query 5 + Zustand + Axios + i18next，贴近国内大厂实践（[ADR 0015](docs/adr/0015-react-frontend-stack-opus.md)）；首版是 CSR SPA，不做 SSR，附 Nginx 参考配置（[ADR 0016](docs/adr/0016-csr-spa-opus.md)）；先对 MSW mock 开发，后端代码不动（[ADR 0017](docs/adr/0017-msw-mock-first-opus.md)）。
- 评审：合入前请 Codex 和 Antigravity 各做一轮 CR（[Codex](docs/04-reviews/frontend-web-review-astra.md)、[Antigravity](docs/04-reviews/frontend-web-review-neon.md)），52 条意见全部处理，逐条记在[评审处理记录](docs/frontend-web/review-resolution-opus.md)。
- 修复：会话与身份。换账号会清空上一个账号的私人缓存、聊天内容和草稿；续期后发现换了账号时不重放旧请求；多个 tab 用 Web Locks 排队续期，用 `BroadcastChannel` 共享新 token；退出没送达时提示风险，下次登录前补发（[ADR 0018](docs/adr/0018-session-identity-coordination-opus.md)）。
- 修复：收费请求。幂等键绑定“账号 + 会话 + 消息 + 条件 + 版本”，断网重试沿用同一个键；多轮对话每轮取最新版本；断流后只用 GET 查原请求，查不到终态时显示待查卡片；所有发送入口经过同一个闸门（[ADR 0019](docs/adr/0019-paid-request-idempotency-recovery-opus.md)）。
- 修复：目录。没人工核实的“不含”不再显示成已核实；规格之间过敏原不同时分开列；起价不算会员价、促销价和加料；门店按距离排序时带参考点；门店菜单和菜品规格支持分页；只有 404 才显示“已下架”。
- 新增：生产构建防护。缺 Turnstile site key 时构建失败；`check:dist` 检查产物里没有 MSW 和 mock 数据、没有内联脚本，JS gzip 不超过 380 KB；Nginx 配置加上 CSP 和安全头，并屏蔽内部路径（[ADR 0020](docs/adr/0020-production-build-guards-opus.md)）。
- 变更：dev server 端口改为 3000，在 Java local 的 Origin 允许列表里；手机端增加历史会话入口，点击目标统一到 44 px；AI 娘小头像改用 112 px 裁切图；移除未使用的 `dayjs`。
- 新增：Mock 场景面板，可逐一复现聊天、目录和账号的各种状态。mock 按 Java 规则模拟幂等 replay、会话版本、refresh 轮换和空结果不扣额度，数据全部虚构。
- 测试：Vitest 268 项（覆盖率语句 82%、分支 75%），Playwright 端到端 58 项（桌面 + 手机，浅色和暗色 axe，规范 AC 10 键盘全流程）；CI 的 `web` 任务增加构建防护和产物检查。
- 说明：本节点没有后端、迁移或 API 变更。需要后端确认的缺口见 [API 说明](docs/frontend-web/api-opus.md)，要连真实后端才能确认的项列在 [AC](docs/frontend-web/ac-opus.md) 最后一节。节点文档：[docs/frontend-web/](docs/frontend-web/spec-opus.md)。

## 2026-12-19 · 暗色主题与 AI 娘看板娘 · opus

- 新增：暗色主题「夜港」。原型里写死的颜色全部改成语义 token，暗色只覆盖 token 的值，浅色效果不变。默认跟随系统设置，也可以在「我的 → 外观」里手动选，选择存在本机（[ADR 0012](docs/adr/0012-dark-theme-tokens-opus.md)）。
- 变更：看板娘改用公开的 AI 娘形象（[lmy414/ai-chan-sheets](https://github.com/lmy414/ai-chan-sheets)，原作 ZipZipPipe，CC BY-NC-SA 4.0，只能非商业使用）。共有 GPT、Claude、Gemini、Grok、DeepSeek 五位可选，聊天时的表情会跟着状态变化，页脚和「我的」页面显示署名（[ADR 0013](docs/adr/0013-public-ai-chan-personas-opus.md)）。原创「小午」不再使用，[ADR 0008](docs/adr/0008-original-mascot-persona-opus.md) 已被取代。
- 决定：选哪位 AI 娘只影响形象，不切换模型。界面不显示「模型：xxx」。按角色切换模型的事以后再定（[ADR 0014](docs/adr/0014-persona-not-model-switch-opus.md)）。
- 变更：[规范升到 v0.4](docs/03-specs/frontend/frontend-ui-ux-spec-opus.md)，[原型升到 v0.4](docs/02-design/frontend/prototype-opus/index.html)。检查脚本增加了暗色对比度、两种主题下的全部页面、AI 娘立绘与表情、选择记忆等检查，共 257 项，全部通过。
- 说明：本节点没有后端、迁移或 API 变更。节点文档见 [docs/frontend-theme-persona/](docs/frontend-theme-persona/spec-opus.md)。

## 2026-12-19 · 前端 UI/UX 设计 · opus

- 新增：[前端 UI/UX 设计规范 v0.3](docs/03-specs/frontend/frontend-ui-ux-spec-opus.md)，在用户确认的 v0.2 视觉（港湾蓝主色、樱粉点缀、淡悉尼线稿、原创看板娘「小午」）基础上，补齐菜品搜索、登录、找回密码、“我的”4 个界面，以及 18 种聊天状态、8 种目录状态和账号错误的界面。
- 变更：对齐当前后端。忌口分普通 / 严格两种模式，普通模式必须展示未知警告，严格空结果不提供放宽入口（[ADR 0011](docs/adr/0011-dietary-mode-ui-opus.md)）；营业时间超过 90 天显示未知；外卖模式切换主行动与另计费用；目录翻页遇到 `DATA_CHANGED` 从第一页重载；消息按 2,000 字与 4,000 字节限制；补充限流、并发与历史结果失效等状态。
- 变更：主色由 `#3577BD` 微调为 `#3272B6`，在暖白底上的对比度从 4.47 提高到 4.80（[ADR 0009](docs/adr/0009-harbour-blue-palette-opus.md)）。
- 新增：[原型 v0.3](docs/02-design/frontend/prototype-opus/index.html)（10 个界面，可切换状态与手机视图）和自动检查 [tools/prototype/check_prototype.mjs](tools/prototype/check_prototype.mjs)，111 项检查全部通过。
- 新增：ADR [0008 原创看板娘](docs/adr/0008-original-mascot-persona-opus.md)、[0009 配色](docs/adr/0009-harbour-blue-palette-opus.md)、[0010 文档按环节分目录](docs/adr/0010-docs-by-workflow-stage-opus.md)、[0011 忌口模式界面](docs/adr/0011-dietary-mode-ui-opus.md)。
- 说明：本节点没有后端、迁移或 API 变更。节点文档：[docs/frontend-ui-ux/](docs/frontend-ui-ux/spec-opus.md)。

## 2026-12-19 · 后端双评审修复 · astra

- 合入 Opus 开发计划、提交规则和后端 CR，保留 Gemini Neon 针对含 V10 的基线所做的独立评审。[验收表](docs/backend-review/ac-astra.md) 逐项记录处理结果和范围。
- 新增 V11、批量核实 API、发布职责分离、目录条件 GET 和显式营业证据时间。普通模式保留未知项警告，严格模式不放宽。选中规格的核实变化会让过时的结果失效，无关规格的变更不打断推荐。
- 修复并发 refresh、邮箱限流、邮件失败补偿与 SSE 结果重放。Agent 信息增加有界缓存，模型快照由启动配置与 allowlist 控制。
- 新增 V12，隔离并发与待核账预留，允许记录超预估回执。修复 CORS、同一会话轮换、断线取消、严格饮食证据与跨版本复核。队列支持分页。
- 合入 Opus 的前端设计、交互原型和按开发阶段整理的[文档索引](docs/README.md)。
- 构建限定 JDK 21，非 local JDBC 与独立迁移要求 TLS。CI 增加 V9–V12 schema 断言和双实例回归。参见 [节点规格](docs/backend-review/spec-astra.md) 与 [API 变更](docs/backend-review/api-astra.md)。

## 2026-12-14 · 开发计划、协作规则与后端审阅 · opus

- 新增：[开发计划书](docs/01-requirements/development-plan-opus.md)，梳理现状差距与 M0–M5 里程碑。
- 变更：[Agent 分支、提交与文档命名规则](docs/00-workflow/agent-workflow.md) 增加文档文件名 `-模型名` 后缀、先开分支再提交，以及"每次合并 `main` 都是一个开发节点、须带齐节点文档"的规则；同步 `CONTRIBUTING.md`、`README.md`，新增 `AGENTS.md` 与 `CLAUDE.md`。
- 新增：[后端代码审阅](docs/04-reviews/backend-code-review-opus.md)，对照设计列出实现差异，给出 2 个 P1、12 个 P2 问题与修改建议。
- 说明：本条之前的历史变更见 Git 提交记录与 README 中各节点说明。
