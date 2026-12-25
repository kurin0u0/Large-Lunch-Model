# HLD：用 GitHub 自带功能落地协作流程（Opus）

## 1. 组成

| 部件 | 在哪里 | 谁维护 |
| --- | --- | --- |
| Issue 模板和标签 | `.github/ISSUE_TEMPLATE/`；标签在仓库的 Labels 里 | Claude |
| 里程碑 | 仓库的 Milestones，一个需求节点一个 | Claude 在需求定稿时建，节点完成时关 |
| 看板 | Owner 账号下的 GitHub Projects，链接到本仓库 | Owner 建，Claude 维护列和用法 |
| 角色 App | Owner 账号下的 GitHub Apps，只装在本仓库 | Owner 建；私钥只放在 Owner 的 Mac 上 |
| 角色表 | `.github/review-roles.yml`：角色、后缀、App 名、审阅顺序 | Claude |
| 提交 Review 的脚本 | `tools/github/submit_review.py` | Claude |
| 规则集配置 | `.github/rulesets/main.json` | Claude 写，Owner 在网页上导入 |
| 设置比对脚本 | `tools/github/check_settings.py` | Claude |
| 审阅位检查 | `.github/workflows/review-gate.yml` 和 `tools/github/review_gate.py` | 运维。Grok 还没登记，由 Gemini 顶 |
| 看板同步 | `.github/workflows/board-sync.yml`、`.github/board.yml` 和 `tools/github/board_sync.py`；令牌存在 Actions secret `PROJECT_TOKEN` | 运维，由 Gemini 顶；令牌由 Owner 建 |

## 2. 一张单在 GitHub 上怎么走

1. Claude 用「派活单」模板开 Issue：自动带 `类型:派活单`，进看板的「待开发」；Claude 挂上节点的里程碑，打上负责角色的 `角色:*` 标签，高风险的打 `风险:高`。
2. 作者开草稿 PR，正文写 `Closes #<派活单号>`，挂同一个里程碑；派活单自动挪到「开发中」。
3. 作者把 PR 标记为可审阅，派活单自动挪到「审阅中」；收到“要求修改”时挪回「开发中」，作者推了修改以后再回到「审阅中」。
4. 审阅方用自己角色的 App 提交 Review：Approve 或 Request changes，逐行意见写成行内评论。
5. 规则集判断能不能合：CI 六项，第二步生效后还有批准数、对话是否解决和审阅位检查。
6. 作者合并。PR 合并时派活单随之关闭，自动移到「已完成」。
7. 节点里的单都完成、Owner 验收以后，Claude 关闭里程碑。

需求 Issue 和数据需求单新开时落在「需求池」；需求定稿、挂上里程碑以后自动挪到「方案中」，拆成派活单以后留在「方案中」，直到节点完成时关闭。看板上的移动都由看板同步任务和看板自带的规则完成，Agent 不用手动挪（[LLD 4.2](lld-opus.md#42-看板同步)）。

## 3. 身份与密钥

- 每个 App 不公开，只装在本仓库。权限：Contents、Pull requests、Issues 读写，Metadata 只读；不开 Webhook。GitHub 的必需审阅一般只算有写权限的人，所以 Contents 给了写权限，是否真的算进去要按 [LLD 第 9 节](lld-opus.md#9-实测-app-的批准算不算数)实测。
- 私钥只放在 Owner 的 Mac 上：`~/.config/large-lunch-model/github-apps/<后缀>.pem`，目录权限 700、文件 600。不进仓库、不进聊天，也不放到云端。
- 令牌：脚本用私钥签一个 10 分钟内有效的 JWT，换一个 1 小时有效的安装令牌，只在内存里用，不落盘。
- 云端的 Claude 会话只能用会话自带的 Owner 令牌：读得到规则集，写不了，也带不了 App 令牌。所以 Claude 的 Review 由 Owner 本机上的 Claude 用 `large-lunch-opus` 提交。
- 私钥泄露时，在 App 设置里删掉那把私钥、再生成一把，App 和安装都不用动。
- 看板同步用 Owner 建的 classic 个人访问令牌，只勾 `project`，90 天到期，只存在 Actions secret 里。带令牌的任务只跑 `main` 上的工作流，不 checkout PR 的代码，只处理本仓库分支的 PR。泄露时在 Owner 的令牌设置里吊销，重新生成一个、更新 secret。

## 4. 合并闸门

| 闸 | 由谁判断 | 第一步 | 第二步 |
| --- | --- | --- | --- |
| 必须走 PR | 规则集 | 有 | 有 |
| CI 六项必过 | 规则集的必过检查 | 有 | 有 |
| 禁止强推、删除 `main` | 规则集 | 有 | 有 |
| 只能用 merge commit 合并 | 规则集 | 有 | 有 |
| 至少 1 个批准 | 规则集 | 没有 | 有。作者不能批自己的 PR，Owner 账号开的 PR 由 App 批 |
| 有新提交时旧的批准作废 | 规则集 | 没有 | 有 |
| Review 里的对话都解决 | 规则集 | 没有 | 有 |
| 审阅位：写过代码的角色不算，高风险要两人 | `review-gate` 检查 | 没有 | 有 |
| 高危操作：改库、动防火墙、删数据 | Owner 手动批（流程第 7 节） | 不变 | 不变 |

规则集不设绕过名单。紧急时 Owner 在仓库设置里把规则集临时改成 Disabled，事后在 `CHANGELOG.md` 记一条。

## 5. 与现有系统的边界

- 不改业务代码、迁移、OpenAPI 快照和部署脚本。
- 新增 `.github/workflows/review-gate.yml`、`.github/workflows/board-sync.yml`（运维目录）和 `.github/` 下的配置；新增 `tools/github/`。
- 流程图和流程 6.3 的步骤不变，只换“审阅结论”写在哪里、“能不能合”由谁把关。

## 6. 关键决策

- [ADR 0024](../adr/0024-role-github-apps-and-native-review-opus.md)：每个角色一个 GitHub App，用原生 Review 取代审阅评论。
- [ADR 0025](../adr/0025-rulesets-board-and-milestones-opus.md)：`main` 的规则集分两步上、写成配置；用看板、标签和里程碑跟踪进度。
