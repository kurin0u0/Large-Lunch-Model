# Spec：用 GitHub 自带功能落地协作流程（Opus）

需求：[#11](https://github.com/kurin0u0/Large-Lunch-Model/issues/11)。里程碑：「GitHub 原生协作」。上一个节点：[多 Agent 协作流程 v2](../collaboration-workflow/spec-opus.md)。

Owner 2026-12-25 提出：流程不要只写在文档里，尽量用 GitHub 自带的功能搭起来，更工程化，像大厂一样。每件事一张 Issue，有 Issue 看板；写完代码找人 CR，在 PR 上写 Review；合并由 GitHub 的规则把关。文档照样写，作为说明和备份。同一天 Owner 在决定卡上选定：每个角色一个 GitHub App，当审阅身份。

## 1. 目标

流程 v2 的步骤不变，换成 GitHub 来承载：派活和进度看 Issue、里程碑和看板，审阅用 PR 上的原生 Review，能不能合进 `main` 由规则集判断。文档写清每项设置和原因；GitHub 上的设置出问题时，照文档恢复。

## 2. 范围

1. **Issue 和标签**：需求、数据需求单、派活单照旧用 Issue 模板开（[ADR 0023](../adr/0023-issues-for-requirements-and-tickets-opus.md)），模板自动打上类型标签。负责的角色和风险等级也用标签标出：每张派活单和每个 PR 都正好带 `风险:普通` 或 `风险:高` 中的一个，PR 不低于它关联的派活单。已建：`类型:需求`、`类型:数据需求`、`类型:派活单`、`风险:普通`、`风险:高`、`角色:opus`、`角色:neon`、`角色:astra`、`角色:grok`、`角色:deepseek`。
2. **里程碑就是节点**：需求定稿、Claude 领取时建这个需求的里程碑，节点下的 Issue 和 PR 都挂上去，节点完成时关闭。2026-12-25 已建「协作流程 v2」（已完成并关闭）、「预发部署」、「GitHub 原生协作」。
3. **看板**：Owner 账号下的一个 GitHub Projects 看板，链接到本仓库，六列：需求池、方案中、待开发、开发中、审阅中、已完成。只放 Issue，PR 挂在派活单下面。派活单随着 PR 的状态自动在“待开发”“开发中”“审阅中”之间移动，关闭后到“已完成”。Agent 挪不动个人账号下的看板，所以由一个看板同步任务来挪，它用 Owner 建的一个只有看板权限的令牌，只处理自己人开的 Issue 和本仓库分支的 PR。
4. **角色身份**：每个角色一个 GitHub App，先建 `large-lunch-opus`、`large-lunch-neon`、`large-lunch-astra`，Grok、DeepSeek 登记时再建。审阅方用自己角色的 App 在 PR 上提交 Review：逐行评论，最后选 Approve 或 Request changes，并绑定审阅时的那个提交。
5. **规则集**：`main` 的规则集分两步上。第一步是 `CONTRIBUTING.md` §5 原来建议的：必须走 PR、CI 六项必过、禁止强推和删除，再加上只能用 merge commit 合并。第二步先用探针测出 App 的批准算不算进规则集的必需批准，再按结果二选一（情况 A、B），都要求对话解决和审阅位检查必过。
6. **审阅位检查**：按流程 6.3 第 3 步核对审阅位：写过代码的角色批准不算，只认当前 head 上的批准，`风险:高` 的单要两个不同角色批准。它只跑 `main` 上审过的代码，结果由专用的 `large-lunch-gate` App 报告，PR 改不了它（[ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)）。
7. **配置写成代码**：规则集、标签、角色和 App 的对应关系、看板配置存在仓库里，有脚本把规则集、标签和仓库设置和 GitHub 上的实际设置比对。

## 3. 不做什么

- 不给每个 Agent 开 GitHub 账号。GitHub 条款规定一人最多一个免费个人账号，外加一个免费机器账号。
- 作者身份暂时不变：PR 仍由 Owner 账号开，写过代码的角色从提交标题的 `-模型名` 后缀认出来。以后要让各角色用自己的 App 推分支、开 PR，另开单。
- 不用 CODEOWNERS。App 不能当 code owner，个人账号的仓库也没有团队。
- 不接入各家托管的审阅机器人，比如 Gemini Code Assist、Codex 审阅。它们点不了 Approve，用的模型和规则也不是我们配的；以后可以当附加意见再议。
- 不改流程图上的任何一步。
- 优先级照旧写在需求标题里，看板不另设优先级字段。

## 4. 和现行规则的差异

| 现行（流程 v2） | 本节点之后 |
| --- | --- |
| 审阅结论写成 PR 评论，第一行是 `审阅结论：…`（[ADR 0021](../adr/0021-role-lanes-and-author-merge-opus.md)） | 审阅方用自己角色的 App 提交 Review。正文第一行照旧写 `审阅结论：…`，末尾照旧署名；选的事件（Approve 或 Request changes）要和第一行一致 |
| `main` 没有任何保护，`CONTRIBUTING.md` §5 只是建议 | 规则集生效：必须走 PR、CI 必过、只能用 merge commit、禁止强推和删除；第二步再要求对话解决和审阅位检查，情况 A 另加 1 个原生批准 |
| 一般用 merge commit，只有作者自己的琐碎提交可以 squash（`CONTRIBUTING.md` §3） | 规则集只允许 merge commit，不再 squash |
| 风险等级写在派活单和 PR 模板的勾选框里 | 派活单和 PR 都打风险标签，审阅位检查以 PR 的标签为准 |
| 进度看聊天记录和 PR | 看看板和里程碑；看板随 Issue 和 PR 的状态自动更新 |
| Issue 不依赖标签（ADR 0023） | 类型、角色、风险用标签；标题前缀和优先级写法不变 |
| 审阅原文都存进 `docs/04-reviews/` | Review 本身留在 PR 上；很长或需要离线保存的才另存 |

## 5. 切换办法

规则集第二步生效之前，两种写法都算：用 App 提交的 Review，或者照旧写成固定格式的 PR 评论。第二步按情况 A 还是 B 生效，由 App 的批准算不算数的探针结果决定（[LLD 第 10 节](lld-opus.md#10-切换与回退)）；不管哪种，生效并且探针通过的那天在 `CHANGELOG.md` 记一条，此后只认 App 提交的 Review。第二步出了问题，先把第二步加的几项改回第一步；只有紧急情况才把整个规则集停用，事后补一条记录。

## 6. 数据与接口变更

没有业务接口、数据库或数据口径的变更。会用到 GitHub 的 REST 和 GraphQL 接口：App 换令牌、提交 Review、报告审阅位检查的结果、只读比对规则集和仓库设置、同步个人账号下的看板，见 [API 说明](api-opus.md)。规则集只读不写，由 Owner 在网页上改。App 私钥和看板同步用的令牌属于密钥，按流程 6.2 算权限类的高风险改动，本节点的契约单和实现单都要审阅方二。

## 7. 要 Owner 做的

- 在 GitHub 网页上建 3 个角色 App 和 1 个 gate App、生成私钥、装到本仓库（[LLD 第 2 节](lld-opus.md#2-app-和环境owner-在网页上做)）。
- 建两个只允许 `main` 的环境 `review-gate`、`board-sync`，把 gate App 的私钥和看板同步用的令牌存进去（LLD 2.3、[4.2](lld-opus.md#42-看板同步)）。看板同步用的令牌是一个只勾 `project` 的 classic 个人访问令牌。
- 规则集和看板都挂在 Owner 账号或仓库设置下。云端的 Agent 会话写不了，Owner 本机也没有装 `gh`，所以由 Owner 在网页上操作：规则集第一次从仓库里的 JSON 导入，第二步在网页上编辑同一个规则集；看板照 [LLD 第 4 节](lld-opus.md#4-看板)点。
- 定稿需求：在 #11 的标题里写上优先级。
- 节点完成时验收，并确认流程文档第 11 节第 11 条。
