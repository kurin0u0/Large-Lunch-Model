# ADR 0024 · 每个角色一个 GitHub App，审阅改用原生 Review

**状态** 已采纳（2026-12-25，Opus；Owner 在决定卡上选定；2026-12-27 按 PR #13 第三轮复查补上按编号认身份；2026-12-28 按第六轮复查改成从可信副本运行，每个角色的编号都要有自己的 Review 记录；同日按第七轮复查补上：读不到的机器人账号先在探针上登记编号，再录各角色的记录，可信副本固定放在一个路径；同日按第八轮复查补上：可信副本启动前也核对它是独立 clone，云端会话不取角色 App 的私钥）。部分取代 [ADR 0021](0021-role-lanes-and-author-merge-opus.md) 里“审阅结论写成固定格式的 PR 评论”这一条。

**背景** 所有 PR 都由 Owner 的 GitHub 账号开，GitHub 不让作者批准自己的 PR，所以审阅结论只能写成第一行固定格式的评论（ADR 0021）。GitHub 本身不知道谁批准了，`main` 也就没法要求“有人批准才能合”。Owner 希望流程更多用 GitHub 自带的功能承载，像大厂一样在 PR 上写 Review、点 Approve。

**选项**

1. 每个角色一个 GitHub App，用 App 的机器人身份提交 Review。
2. 建一个机器账号给所有审阅方共用。GitHub 条款规定一人最多一个免费个人账号外加一个免费机器账号，所以只能有一个审阅身份，凑不出高风险单要的两个批准。
3. 维持现状，审阅结论继续写成评论。

**决定** 采用第 1 种。

- 先建 `large-lunch-opus`、`large-lunch-neon`、`large-lunch-astra`，Grok、DeepSeek 登记时再建；还没登记的角色没有审阅身份，选审阅位时跳过。App 不公开，只装在本仓库，不开 Webhook。权限：Pull requests 读写、Contents 只读、Metadata 只读，不要 Issues。GitHub 的必需审阅只算有写权限的审阅者，Contents 只读时批准算不算数要实测：探针先测只读，不算再测读写，按决策表定三个 App 的权限（[LLD 第 9 节](../github-native-workflow/lld-opus.md#9-实测-app-的批准算不算数)）。
- 审阅方用自己角色的 App 提交 Review。事件选 Approve 或 Request changes，正文第一行照旧写 `审阅结论：批准` 或 `审阅结论：需修改（CR）`，和事件一致；末尾照旧署名角色、后缀和审阅位。逐行意见写成行内评论。
- 每条 Review 绑定审阅方审过的那个提交：审阅方开始时记下完整的 head SHA，提交时作为 `--expected-head` 传给脚本；PR 的 head 已经变了，脚本就拒绝，要求对新的 head 重审。
- 私钥只放在 Owner 的 Mac 上（`~/.config/large-lunch-model/github-apps/`，目录 700、文件 600），不进仓库、聊天和云端。提交 Review 用 `tools/github/submit_review.py`，只从可信副本运行（只用来跑这类脚本的干净 clone，固定放在 `~/.cache/large-lunch-model/main-copy`，启动前按节点 [LLD 第 5 节](../github-native-workflow/lld-opus.md#5-提交-review-的脚本)用 `git` 核对它是这个路径上的独立 clone（不是子目录、worktree，也不借用别的仓库的目录）、干净、等于 GitHub 上的 `main`），现签现换令牌。提交用的令牌限定本仓库、只带 Pull requests 写权限，任何时候都不带 Contents 写，不落盘；核对安装范围另用一个不限定仓库、只读 Metadata 的令牌。
- 云端的 Claude 会话带不了 App 令牌，也不去取角色 App 的私钥：Claude 的 Review 由 Owner 本机上的 Claude 提交；云端只从可信副本跑不碰私钥的 `merge_check.py` 和 `check_settings.py`，提交 Review 的脚本在云端只跑单元测试。
- 角色、后缀和 App 的对应关系写在 `.github/review-roles.yml`，连同 App ID、机器人账号的编号和 Owner 的账号编号（[LLD 第 3 节](../github-native-workflow/lld-opus.md#3-角色表)）。认 Review 的作者按账号类型和编号：REST 里机器人账号的 `login` 带 `[bot]`，GraphQL 里不带，有人注册一个同名的普通账号，名字就对得上；所以名字对上、编号对不上的不算。设置单上读不到的机器人账号，`bot_id` 先留着 null，它的 Review 不算：先在不合并的探针 PR 上用这个角色的 App 提交一条只用来登记的 Review，录下编号，经一张高风险的登记单填进角色表，再从没有 Review 的探针重新录各角色验收用的记录（[LLD 9.0](../github-native-workflow/lld-opus.md#90-先登记机器人账号的编号有机器人账号读不到时才做)）。
- 作者身份暂时不变，PR 仍由 Owner 账号开；写过代码的角色按提交标题的 `-模型名` 后缀认。
- 审阅位检查的结果不用角色 App 报告，另用一个 `large-lunch-gate`，权限只有 Checks 写，加上规则集选来源要求的 Commit statuses 写（[ADR 0026](0026-credentials-only-in-reviewed-main-opus.md)）。

**后果**

- GitHub 能看到每个审阅位的结论，规则集可以要求批准（[ADR 0025](0025-rulesets-board-and-milestones-opus.md)）。
- 审阅位检查只认当前 head 上的批准；规则集的必需批准生效时（情况 A），有新提交时旧的批准也会作废。审阅方要重新批，这和流程“改完发回复查”一致。批准以后再补存审阅原文这类提交，也会让批准作废；所以 Review 本身留在 PR 上，只有很长或要离线保存的才另存 `docs/04-reviews/`，而且要在批准之前存。
- 多了 3 把私钥要保管。泄露时在 App 设置里删掉那把、再生成一把即可。
- App 改名或者删掉重建以后，它的 Review 不再算数，要先更新角色表；比对脚本会报出编号对不上（TDD S-12）。
- 没有 GitHub 权限的 Agent，比如 Antigravity，仍要靠 Owner 本机上的 Claude 代为提交，但用的是它自己角色的身份，GitHub 上能看出是谁批的。代提交的人只把审阅方交来的原文和 SHA 原样提交，不改结论。
- App 的批准能不能被必需审阅算进去，要先在探针分支上实测；算不进去时（情况 B），由审阅位检查直接读 App 的 Review 来把关（[LLD 第 10 节](../github-native-workflow/lld-opus.md#10-切换与回退)），三个 App 的 Contents 留在只读。为了让原生的批准计数而给审阅令牌加 Contents 写，不采用。
- 过渡期内（规则集第二步生效之前），评论写法仍然算数。
