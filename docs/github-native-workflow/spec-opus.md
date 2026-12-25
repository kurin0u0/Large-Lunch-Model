# Spec：用 GitHub 自带功能落地协作流程（Opus）

需求：[#11](https://github.com/kurin0u0/Large-Lunch-Model/issues/11)。里程碑：「GitHub 原生协作」。上一个节点：[多 Agent 协作流程 v2](../collaboration-workflow/spec-opus.md)。

Owner 2026-12-25 提出：流程不要只写在文档里，尽量用 GitHub 自带的功能搭起来，更工程化，像大厂一样。每件事一张 Issue，有 Issue 看板；写完代码找人 CR，在 PR 上写 Review；合并由 GitHub 的规则把关。文档照样写，作为说明和备份。同一天 Owner 在决定卡上选定：每个角色一个 GitHub App，当审阅身份。

## 1. 目标

流程 v2 的步骤不变，换成 GitHub 来承载：派活和进度看 Issue、里程碑和看板，审阅用 PR 上的原生 Review，能不能合进 `main` 由规则集判断。文档写清每项设置和原因；GitHub 上的设置出问题时，照文档恢复。

## 2. 范围

1. **Issue 和标签**：需求、数据需求单、派活单照旧用 Issue 模板开（[ADR 0023](../adr/0023-issues-for-requirements-and-tickets-opus.md)），模板自动打上类型标签。负责的角色和风险等级也用标签标出。2026-12-25 已建：`类型:需求`、`类型:数据需求`、`类型:派活单`、`风险:高`、`角色:opus`、`角色:neon`、`角色:astra`、`角色:grok`、`角色:deepseek`。
2. **里程碑就是节点**：每个需求节点一个里程碑，节点下的 Issue 和 PR 都挂上去，节点完成时关闭。2026-12-25 已建「协作流程 v2」（已完成并关闭）、「预发部署」、「GitHub 原生协作」。
3. **看板**：Owner 账号下的一个 GitHub Projects 看板，链接到本仓库，六列：需求池、方案中、待开发、开发中、审阅中、已完成。新开的 Issue 自动进看板；PR 不单独上看板，挂在派活单下面。派活单随着 PR 的状态自动在“待开发”“开发中”“审阅中”之间移动，关闭后到“已完成”。Agent 挪不动个人账号下的看板，所以由一个看板同步任务来挪，它用 Owner 建的一个只有看板权限的令牌。
4. **角色身份**：每个角色一个 GitHub App，先建 `large-lunch-opus`、`large-lunch-neon`、`large-lunch-astra`，Grok、DeepSeek 登记时再建。审阅方用自己角色的 App 在 PR 上提交 Review：逐行评论，最后选 Approve 或 Request changes。
5. **规则集**：`main` 的规则集分两步上。第一步是 `CONTRIBUTING.md` §5 原来建议的：必须走 PR、CI 六项必过、禁止强推和删除，再加上只能用 merge commit 合并。第二步要等 App 的 Approve 实测能被规则算进去以后再上：至少 1 个批准，有新提交时旧的批准作废，Review 里的对话都要解决，再加上审阅位检查。
6. **审阅位检查**：一个 CI 任务按流程 6.3 第 3 步核对审阅位：写过代码的角色批准不算，带 `风险:高` 的单要两个不同角色批准。
7. **配置写成代码**：规则集、角色和 App 的对应关系、看板的列存在仓库里，有脚本把规则集、标签和仓库设置和 GitHub 上的实际设置比对。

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
| `main` 没有任何保护，`CONTRIBUTING.md` §5 只是建议 | 规则集生效：必须走 PR、CI 必过、只能用 merge commit、禁止强推和删除；第二步再要求批准、对话解决和审阅位检查 |
| 进度看聊天记录和 PR | 看看板和里程碑；看板随 Issue 和 PR 的状态自动更新 |
| Issue 不依赖标签（ADR 0023） | 类型、角色、风险用标签；标题前缀和优先级写法不变 |
| 审阅原文都存进 `docs/04-reviews/` | Review 本身留在 PR 上；很长或需要离线保存的才另存 |

## 5. 切换办法

App 实测通过、规则集第二步生效之前，两种写法都算：用 App 提交的 Review，或者照旧写成固定格式的 PR 评论。第二步生效那天在 `CHANGELOG.md` 记一条，此后只认 App 提交的 Review。第二步生效后如果发现问题，Owner 可以把规则集暂时停用，退回评论的写法，事后补一条记录。

## 6. 数据与接口变更

没有业务接口、数据库或数据口径的变更。会用到 GitHub 的 REST 接口：App 换令牌、提交 Review、读写规则集，见 [API 说明](api-opus.md)。App 私钥和看板同步用的令牌属于密钥，按流程 6.2 算权限类的高风险改动，本节点的契约单和实现单都要审阅方二。

## 7. 要 Owner 做的

- 在 GitHub 网页上建 3 个 App、生成私钥、装到本仓库（[LLD 第 2 节](lld-opus.md#2-建-appowner-在网页上做)）。
- 给看板同步建一个只勾 `project` 的 classic 个人访问令牌，存成仓库的 Actions secret（[LLD 4.2](lld-opus.md#42-看板同步)）。
- 规则集和看板都挂在 Owner 账号或仓库设置下。云端的 Agent 会话写不了，Owner 本机也没有装 `gh`，所以由 Owner 在网页上操作：规则集从仓库里的 JSON 导入，看板照 [LLD 第 4 节](lld-opus.md#4-看板)点。
- 定稿需求：在 #11 的标题里写上优先级。
- 节点完成时验收。
