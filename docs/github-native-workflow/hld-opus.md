# HLD：用 GitHub 自带功能落地协作流程（Opus）

## 1. 组成

| 部件 | 在哪里 | 谁维护 |
| --- | --- | --- |
| Issue 模板和标签 | `.github/ISSUE_TEMPLATE/`；标签在仓库的 Labels 里，期望值在 `.github/labels.yml` | Claude |
| 里程碑 | 仓库的 Milestones，一个需求节点一个 | Claude 领取需求时建（定稿了还没领取的不建），节点完成时关 |
| 看板 | Owner 账号下的 GitHub Projects，链接到本仓库；期望值在 `.github/board.yml` | Owner 建，Claude 维护列和用法 |
| 角色 App | Owner 账号下的 GitHub Apps，只装在本仓库，只用来提交 Review | Owner 建；私钥只放在 Owner 的 Mac 上 |
| gate App | `large-lunch-gate`，只装在本仓库，只用来报告 `review-gate` 的结果 | Owner 建；私钥只放在环境 `review-gate` 里 |
| 两个环境 | 仓库的 Environments：`review-gate`、`board-sync`，部署分支只允许 `main` | Owner 建 |
| 角色表 | `.github/review-roles.yml`：角色、后缀、App 名、App ID 和机器人账号的编号、Owner 的账号编号、审阅顺序、契约单标签、方案原稿的路径、改了就算高风险的路径 | Claude |
| 提交 Review 的脚本 | `tools/github/submit_review.py` | Claude |
| 规则集配置 | `.github/rulesets/main.json` | Claude 写；Owner 第一次在网页上导入，第二步在网页上编辑 |
| 设置比对脚本 | `tools/github/check_settings.py`：只发 GET；用到真实凭据时（正式验收）只从可信副本跑，PR 里改过的配置只当数据读 | Claude |
| PR 事件转发 | `.github/workflows/pr-events-relay.yml`：不带权限、凭据和数据，只为及时叫醒下面两个任务。它跑的是 PR 自己那一版，PR 改得了它，所以另有定时任务从头重算 | 运维。Grok 还没登记，由 Gemini 顶 |
| 审阅位检查 | `.github/workflows/review-gate.yml` 和 `tools/github/review_gate.py`，在 `main` 上运行；每次按当前状态列出所有打开着的 PR，额度够就都细算、不够分批，写前复核，串行运行，每 30 分钟也排一次（GitHub 不保证准时） | 运维，由 Gemini 顶 |
| 合并前核对脚本 | `tools/github/merge_check.py`：只读，作者合并前对 `main` 手动运行一次审阅位检查以后，从可信副本（只用来跑这类脚本的干净 `main` clone）跑，默认不带令牌，确认结果能用 | 运维，由 Gemini 顶 |
| 看板同步 | `.github/workflows/board-sync.yml` 和 `tools/github/board_sync.py`，在 `main` 上运行；每次按当前状态核对所有卡，串行运行，每天也跑一次；令牌是环境 `board-sync` 里的 `PROJECT_TOKEN` | 运维，由 Gemini 顶；令牌由 Owner 建 |

## 2. 一张单在 GitHub 上怎么走

1. Claude 用「派活单」模板开 Issue：自动带 `类型:派活单`，进看板的「待开发」；Claude 挂上节点的里程碑，打上负责角色的 `角色:*` 标签和 `风险:普通` 或 `风险:高`。
2. 作者开草稿 PR，正文写 `Closes #<派活单号>`，挂同一个里程碑，打上自己的 `角色:*` 和不低于派活单的风险标签；派活单自动挪到「开发中」。
3. 作者把 PR 标记为可审阅，派活单自动挪到「审阅中」；收到角色 App 的“要求修改”时挪回「开发中」，作者推了修改以后再回到「审阅中」。
4. 审阅方用自己角色的 App 提交 Review：Approve 或 Request changes，逐行意见写成行内评论，绑定审阅时的那个提交。
5. 每次推送、改 PR 的标签或正文、有人提交或撤销 Review、派活单改标签或正文，`review-gate` 都在 `main` 上按当前状态列出所有打开着的 PR，额度够就都重算（不够分批），每 30 分钟也排一次；写之前把同样的输入再读一遍，没变才由 gate App 把结果写到每个 PR 当前的 head 上，摘要写明是哪个 PR、目标分支（分支名长的，`external_id` 里写成固定长度的标识，下一次运行认得出）、head、PR 的指纹（标题、正文、草稿状态和标签）和读取区间。一个提交同时是几个 PR 的 head 时判不过；PR 标题和提交信息里写了关闭关键字的判不过；关闭的、fork 来的 PR 留下的通过会被作废；额度不够时分批算，按等了多久排队，没算到的写成“没算到”，运行照样算成功，合并前核对不认“没算到”的结果；写不完的留着原来的结果，运行标成失败，摘要不说旧的通过都清掉了。一个提交上的结果超过 1,000 个是容量异常：不细算，只把上面的通过改掉（可以分几次改），由作者推新提交解决，还有通过没改完的运行标成失败、全仓库暂停合并；按每次运行都要花的算整个仓库的容量（列结果每读一页以前看一次停止线，没列全的按已经知道的算下限；还没有 suite 的提交按 gate 第一次写了以后的页数算），满额度也保证不了每个 PR 都算得到时，运行页报错、写明停在哪个提交，由 Owner 处理；要细算的提交列不出现有结果的重列一次，还列不出这次就不写，运行标成失败。排队超过 6 小时的运行不写结果；`GITHUB_TOKEN` 的 REST 真用完了，没法再确认 `main` 的版本，就什么都不写，运行标成失败；碰上次级限流，停下这次运行的所有请求，按 `retry-after` 和倍增的退避里长的那个等过再重发，能等多久按 job 剩下的时间算，第四次等完或者等不过来就标成失败；运行之间不传限流标记，等不过来的由 Owner 停用两个工作流，等过 GitHub 要求的时间再启用。
6. 规则集判断能不能合：CI 六项；第二步生效后还有 `review-gate`、对话是否解决，情况 A 再加 1 个原生批准。
7. 作者按 [LLD 7.7](lld-opus.md#77-合并前核对) 对 `main` 手动运行一次审阅位检查，跑完以后从可信副本跑只读的 `merge_check.py` 确认：结果是这个 PR 的、完整算出来的通过，是这次运行的第 1 次执行或之后成功的运行按现在的 `main` 写的；运行的先后按 job 实际开始的时间认，这次运行以后没有运行失败、没有 Re-run；这个 PR 打开着、不是草稿、正好带一个风险标签，单独读和在 PR 列表里都对得上，结果里的指纹和现在的 PR 一样（现在的标题、正文、草稿状态和标签和算结果时读到的一样；改了又改回去的看不出），没有别的 PR 用同一个提交；读完再复核一次这些运行、`main` 和这个 PR 都没变，再列一次运行也和第一次列的一样。输出“可以合并”才合，别的结论按 LLD 7.7 第 5 步分情况处理。合并提交的标题和正文不写关闭关键字，合并以后看一眼关掉的只有关联的单。PR 合并时派活单随之关闭，自动移到「已完成」。
8. 节点里的单都完成、Owner 验收以后，Claude 关闭里程碑。

需求 Issue 新开时落在「需求池」；Claude 领取、挂上里程碑以后自动挪到「方案中」（定稿了还没领取的留在「需求池」），拆成派活单以后留在「方案中」，直到节点完成时关闭。数据需求单和派活单一样，新开时落在「待开发」。看板上的移动都由看板同步任务和看板自带的规则完成，Agent 不用手动挪（[LLD 4.2](lld-opus.md#42-看板同步)）。

## 3. 身份与密钥

- **角色 App**：不公开，只装在本仓库，不开 Webhook。权限：Pull requests 读写、Contents 只读、Metadata 只读，不要 Issues。GitHub 的必需审阅只算有写权限的审阅者，Contents 只读时 App 的批准算不算数要实测：[LLD 第 9 节](lld-opus.md#9-实测-app-的批准算不算数)的探针先测只读，不算再测读写，按决策表定三个 App 的权限；读写也不算就走情况 B，权限留在只读。
- 角色 App 的私钥只放在 Owner 的 Mac 上：`~/.config/large-lunch-model/github-apps/<后缀>.pem`，目录权限 700、文件 600。不进仓库、不进聊天，也不放到云端。提交 Review 的脚本只从可信副本运行（固定放在 `~/.cache/large-lunch-model/main-copy` 的单独 clone，启动前用 `git` 核对它是这个路径上的独立 clone，不是别的仓库的子目录或 worktree，干净、等于 GitHub 上的 `main`），不用正在审阅的 PR 里的版本碰私钥。设置比对脚本用到真实凭据时也一样：读绕过名单要对规则集有写权限，所以只从可信副本跑，令牌只从指定的环境变量读，开发时只用录好的回应测。
- 令牌：脚本用私钥签一个 10 分钟内有效的 JWT，换一个 1 小时有效、限定本仓库、只带 Pull requests 写权限的安装令牌，只在内存里用，不落盘，任何时候都不带 Contents 写。核对安装范围的 `--check` 另换一个不限定仓库、只读 Metadata 的令牌：限定了仓库的令牌看不出安装还选了哪些仓库。
- 认 Review 的作者按账号类型和编号，不按名字：角色 App 的机器人账号编号和 Owner 的账号编号记在角色表里，名字对上、编号对不上的不算（[LLD 第 3 节](lld-opus.md#3-角色表)）。设置单上读不到的机器人账号，先在不合并的探针 PR 上用这个角色的 App 提交一条只用来登记的 Review，录下编号，经一张高风险的登记单填进角色表（[LLD 9.0](lld-opus.md#90-先登记机器人账号的编号有机器人账号读不到时才做)）。
- 云端的 Claude 会话只能用会话自带的 Owner 令牌：读得到规则集，写不了，也带不了 App 令牌。所以 Claude 的 Review 由 Owner 本机上的 Claude 用 `large-lunch-opus` 提交；用不了 GitHub 的 Gemini、ChatGPT，也由 Owner 本机上的 Claude 用它们各自的 App 提交它们写的审阅原文。云端会话不取角色 App 的私钥和安装令牌，只从可信副本跑不碰私钥的 `merge_check.py` 和 `check_settings.py`（TDD C-5）。
- **gate App**：权限只有 Checks 读写、Commit statuses 读写和 Metadata 只读。Checks 用来写结果；Commit statuses 不用来写，只因为 GitHub 规定规则集要把一个 App 选成检查的来源，它的安装必须带 `statuses:write`。运行时的令牌限定本仓库、只带 Checks 写；读 PR 和 Review 用 `GITHUB_TOKEN`。私钥给 CI 用，只存在环境 `review-gate` 的 secret 里，不放到 Mac 上。
- **看板令牌**：Owner 建的 classic 个人访问令牌，只勾 `project`，90 天到期，只存在环境 `board-sync` 的 secret 里。
- 两个环境的部署分支都只允许 `main`，凭据都不放成仓库级的 secret：本仓库分支上的工作流都读得到仓库级 secret（[ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)）。环境限制不了是哪个工作流文件引用它，所以改工作流的 PR 算高风险。
- 泄露时：App 的私钥在 App 设置里删掉、再生成一把，App 和安装都不用动；看板令牌在 Owner 的令牌设置里吊销，重新生成、更新 secret。

## 4. 合并闸门

| 闸 | 由谁判断 | 第一步 | 第二步 |
| --- | --- | --- | --- |
| 必须走 PR | 规则集 | 有 | 有 |
| CI 六项必过 | 规则集的必过检查 | 有 | 有 |
| 禁止强推、删除 `main` | 规则集 | 有 | 有 |
| 只能用 merge commit 合并 | 规则集 | 有 | 有 |
| 审阅位：当前 head 上的批准、写过代码的角色不算、风险等级一致、高风险要两人 | `review-gate`，只认 gate App 报的结果；选不到这个来源就不上第二步 | 没有 | 有 |
| 合并前重算一次：结果属于这个 PR，由这次（第 1 次执行）或之后成功的运行按现在的 `main` 写的，之后没有运行失败、没有 Re-run，没有别的 PR 用同一个提交，现在的 PR 标题、正文、草稿状态和标签和算结果时读到的一样（比指纹，改了又改回去的看不出），核对途中 `main` 和这个 PR 都没变 | 作者手动运行，再从可信副本跑核对脚本（LLD 7.7），GitHub 不强制 | 没有 | 有 |
| Review 里的对话都解决 | 规则集 | 没有 | 有 |
| 至少 1 个原生批准，有新提交时旧的批准作废 | 规则集 | 没有 | 只有情况 A |
| 高危操作：改库、动防火墙、删数据 | Owner 手动批（流程第 7 节） | 不变 | 不变 |

情况 A、B 由 App 的批准算不算数决定，见 [LLD 第 10 节](lld-opus.md#10-切换与回退)。规则集不设绕过名单。第二步出问题时先改回第一步；只有紧急情况才把规则集改成 Disabled，事后在 `CHANGELOG.md` 记一条。

## 5. 与现有系统的边界

- 不改业务代码、迁移、OpenAPI 快照和部署脚本。
- 新增 `.github/workflows/` 下的 `pr-events-relay.yml`、`review-gate.yml`、`board-sync.yml`（运维目录）和 `.github/` 下的配置；新增 `tools/github/`。
- 流程图和流程 6.3 的步骤不变，只换“审阅结论”写在哪里、“能不能合”由谁把关。
- Owner 是仓库管理员，能编辑或停用规则集。规则集是 Active、绕过名单为空时，Owner 的推送和合并也照样受约束；Owner 先改规则集再改 `main`，这一点不在审阅位检查的防范范围内。

## 6. 关键决策

- [ADR 0024](../adr/0024-role-github-apps-and-native-review-opus.md)：每个角色一个 GitHub App，用原生 Review 取代审阅评论。
- [ADR 0025](../adr/0025-rulesets-board-and-milestones-opus.md)：`main` 的规则集分两步上、写成配置；用看板、标签和里程碑跟踪进度。
- [ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)：带凭据的自动任务只跑 `main` 上审过的代码，每次按当前状态列出所有打开着的 PR，额度够就都重算，不够分批；审阅位检查的结果由专用 App 报告。机器保证结果的来源和每个结论都按完整读到的输入算，不保证实时、一定跑得起来和旧结果一定作废，这几条靠作者合并前手动重算、用脚本核对补上。
