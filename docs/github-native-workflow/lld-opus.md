# LLD：用 GitHub 自带功能落地协作流程（Opus）

## 1. 文件清单

| 单 | 负责 | 改什么 |
| --- | --- | --- |
| 契约单（本单） | Claude | 本目录的节点文档；[ADR 0024](../adr/0024-role-github-apps-and-native-review-opus.md)、[ADR 0025](../adr/0025-rulesets-board-and-milestones-opus.md)、[ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)；流程文档第 3、5 节和 6.2、6.3、6.4、第 10、11 节；`CONTRIBUTING.md` §3、§5；`AGENTS.md`；PR 模板；规则文档的“推送前检查”；ADR 0021、0023 加修订说明；文档检查脚本加上新的旧说法，把 PR 模板纳入旧说法检查，按 GitHub 的规则解析以 `/` 开头的链接，审阅原文里按仓库根目录写的链接只提示、不报错；`README.md`、`docs/README.md`、`CHANGELOG.md`；审阅原文和[处理记录](review-resolution-opus.md) |
| 设置单 | Claude | `.github/review-roles.yml`（App 建好后填 App ID；机器人账号的编号读得到的一起填，读不到的留 null，由登记单填，第 3 节）、`.github/labels.yml`（加 `契约单` 标签）、`.github/board.yml`、`.github/rulesets/main.json`、`tools/github/check_settings.py`；Issue 模板加 `labels`，派活单模板加一个选填的「已拍板的原稿」（7.4）；文档检查脚本加上模板标签检查 |
| Review 脚本单 | Claude | `tools/github/submit_review.py`、和审阅位检查共用的 `tools/github/app_auth.py`，以及测试 |
| 登记单 | Claude | 只在有机器人账号读不到时开：`.github/review-roles.yml` 填上 9.0 录到的 `bot_id`，PR 正文附上录到的回应 |
| 审阅位检查单 | Gemini（顶运维） | `.github/workflows/pr-events-relay.yml`、`.github/workflows/review-gate.yml`、`tools/github/review_gate.py`、合并前核对用的只读脚本 `tools/github/merge_check.py`（7.7），和测试 |
| 看板同步单 | Gemini（顶运维） | `.github/workflows/board-sync.yml`、`tools/github/board_sync.py` 和测试；复用 `pr-events-relay.yml` |
| 启用第二步 | Claude 改配置，Owner 在网页上编辑现有规则集 | `.github/rulesets/main.json` 换成第二步的内容（第 6 节） |

Owner 在网页上做的：建 4 个 App（第 2 节）、建两个环境并存好凭据（2.3、4.2）、建看板（4.1）、第一次导入规则集和第二步时编辑它（第 6 节）、探针时改 App 权限和临时规则集，停用和启用工作流（第 9 节）。

## 2. App 和环境（Owner 在网页上做）

### 2.1 角色 App

每个审阅角色一个 App，名字 `large-lunch-<后缀>`，只用来提交 Review。用预填好的链接打开注册页：

```text
https://github.com/settings/apps/new?name=large-lunch-<后缀>
  &url=https://github.com/kurin0u0/Large-Lunch-Model
  &public=false&webhook_active=false
  &contents=read&pull_requests=write
```

（实际是一行。）

- 权限：Pull requests 读写（提交 Review 要用）、Contents 只读、Metadata 只读，不要 Issues 和别的权限。GitHub 的必需审阅只算对仓库有写权限的审阅者，Contents 只读时 App 的批准算不算数，要第 9.1 节的探针实测；探针结果要求读写时，再按那里的决策表把三个 App 一起改成读写。
- 点 **Create GitHub App** 前核对一遍表单：Webhook 的 **Active** 没勾，选的是 **Only on this account**，权限只有上面三项。名字被占用时在后面加 `-1`，并同步改角色表。

1. 在 App 页面的 **Private keys** 点 **Generate a private key**，浏览器下载一个 `.pem` 文件。
2. 左边点 **Install App** → **Install** → **Only select repositories** → 只选 `Large-Lunch-Model`。
3. App 页面上的 **Client ID** 不是密钥，记进本机配置（见下）。

Owner 本机上的 Claude 收好私钥：

```sh
dir=~/.config/large-lunch-model/github-apps
mkdir -p "$dir" && chmod 700 "$dir"
mv ~/Downloads/large-lunch-<后缀>.*.private-key.pem "$dir/<后缀>.pem"
chmod 600 "$dir/<后缀>.pem"
# Client ID 和 App 名写进同目录的 <后缀>.json：{"client_id": "...", "app": "large-lunch-<后缀>"}
```

收好以后用脚本的 `--check` 跑一次，全部通过才算建好：

- 用私钥签 JWT，读 `GET /app`，核对 App 名、App ID 和申请的权限；
- 读 `GET /app/installations`，只能有一个安装，账号是 `kurin0u0`，`repository_selection` 是 `selected`，权限和上面一致；
- 另换一个**不限定仓库**、只要 Metadata 只读的安装令牌，逐页读 `GET /installation/repositories`：`total_count` 是 1，唯一的仓库是 `kurin0u0/Large-Lunch-Model`。提交 Review 用的令牌限定了本仓库，拿它读这个列表只会看到本仓库，证明不了安装还选了哪些仓库，所以 `--check` 不用它。

Webhook 是否关着，接口里看不到，由 Owner 在 App 设置页核对一次。

### 2.2 审阅位检查用的 App

`large-lunch-gate` 只给审阅位检查报告结果，不提交 Review，也不代表任何角色：

```text
https://github.com/settings/apps/new?name=large-lunch-gate
  &url=https://github.com/kurin0u0/Large-Lunch-Model
  &public=false&webhook_active=false
  &checks=write&statuses=write
```

- 权限：Checks 读写、Commit statuses 读写、Metadata 只读。Checks 用来写 `review-gate`，也用来读它自己写过的结果。Commit statuses 不用来写任何东西：GitHub 文档规定，规则集要把一个 App 选成必过检查的来源，这个 App 的安装必须带 `statuses:write`（[Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)）。运行时换的令牌只要 Checks 写（[API 第 2 节](api-opus.md)）。读 PR、Review 和 Issue 都用 `GITHUB_TOKEN`，所以不要 Pull requests、Contents、Issues 权限。同样只装在本仓库。每次运行开头核对安装的权限正好是这三项（7.3 第 1 步）。
- 记下 App 页面上的 **App ID**（规则集用它认检查的来源，第 6 节；也写进角色表）和 **Client ID**。
- 它的私钥给 CI 用，不放到 Mac 上：生成后直接粘贴进环境 `review-gate` 的 secret `GATE_APP_PRIVATE_KEY`（2.3），然后删掉下载的文件。丢了就在 App 设置里删掉旧的、再生成一把。

### 2.3 只认 `main` 的环境

带凭据的任务只在下面两个环境里拿得到凭据（[ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)）：

| 环境 | 部署分支 | Secret | Variable |
| --- | --- | --- | --- |
| `review-gate` | 只有 `main` | `GATE_APP_PRIVATE_KEY` | `GATE_APP_CLIENT_ID`、`GATE_APP_ID` |
| `board-sync` | 只有 `main` | `PROJECT_TOKEN`（4.2） | — |

建法：**Settings** → **Environments** → **New environment** → 填名字 → **Deployment branches and tags** 选 **Selected branches and tags** → **Add deployment branch or tag rule** → 填 `main`，只加这一条，不加 tag → 再加 secret 和 variable。不设 **Required reviewers**，否则自动任务会停下来等人批。

- 凭据不放成仓库级的 secret：本仓库分支上的任何工作流都读得到仓库级 secret，PR 改一下工作流就能拿走。环境 secret 只有引用了这个环境、而且运行在 `main` 上的任务才拿得到。
- 环境限制不了是哪个工作流文件引用它：`main` 上的任何工作流都能引用这两个环境。所以改 `.github/workflows/` 的 PR 一律算高风险，要两个人批（7.4 第 2 步）。

## 3. 角色表

`.github/review-roles.yml` 是审阅位检查、看板同步和 Review 脚本共用的角色表，不放任何密钥：

```yaml
roles:
  - {suffix: opus, name: Claude, app: large-lunch-opus, app_id: null, bot_id: null}
  - {suffix: neon, name: Gemini, app: large-lunch-neon, app_id: null, bot_id: null}
  - {suffix: astra, name: ChatGPT, app: large-lunch-astra, app_id: null, bot_id: null}
  - {suffix: grok, name: Grok, app: null, app_id: null, bot_id: null}          # 登记后填
  - {suffix: deepseek, name: DeepSeek, app: null, app_id: null, bot_id: null}  # 登记后填
owner: {login: kurin0u0, id: null}
reviewer_one_order: [neon, deepseek, opus, astra]
reviewer_two_fallback: [opus, astra, deepseek, grok]
gate_app: {slug: large-lunch-gate, app_id: null}
contract_label: 契约单  # 契约单的派活单打这个标签；方案原稿的例外只在关联了它的 PR 上适用（7.4）
draft_paths:  # 契约单合入的方案原稿，登记过的不算“在这个 PR 里提交过代码”
  - docs/02-design/**/*-proposal-*.md
  - docs/02-design/**/*-feasibility-*.md
high_risk_paths:  # PR 改到这些路径，必须是 风险:高
  - .github/workflows/**
  - .github/review-roles.yml
  - .github/board.yml
  - .github/rulesets/**
  - tools/github/**
```

- **三种编号**：`app_id` 是 App 页面上的 App ID（`GET /app` 的 `id`）；`bot_id` 是这个 App 的机器人账号的用户编号（`GET /users/large-lunch-neon[bot]` 的 `id`，GraphQL 里 `Bot` 的 `databaseId`）；安装编号不记，运行时查，`--check` 和审阅位检查都核对只有一个安装。`owner.id` 是 `GET /users/kurin0u0` 的 `id`。设置单在 App 建好以后填；机器人账号读不到（`GET /users/<app>[bot]` 回 `403` 或 `404`）的，`bot_id` 先留 null，按 9.0 从一条只用来认身份的 Review 录下来，再由登记单填上。比对脚本核对它们和 GitHub 上的一致（第 8 节）。
- **认 Review 的作者**，不能只看名字：
  - 角色 App：REST 里 `user.type` 是 `Bot`、`user.id` 等于 `bot_id`、`user.login` 是 `<app>[bot]`；GraphQL 里 `author.__typename` 是 `Bot`、`databaseId` 等于 `bot_id`、`login` 是 `<app>`，不带 `[bot]`（以 9.1 录下的真实回应为准）。
  - Owner：REST 里 `user.type` 是 `User`、GraphQL 里 `__typename` 是 `User`，编号等于 `owner.id`。
  - 有一项对不上、作者是空的（账号删了）、或者角色表里的编号还没填，这条 Review 不算任何人的：不计批准，也不挪卡。编号对上而名字不同（App 改过名），同样不算，摘要提示更新角色表。所以 `bot_id` 还是 null 的角色，要等登记单合并以后，才做依赖它的探针（9.0）。
- `app: null` 的角色还没登记、没有审阅身份。流程 6.3 第 3 步选审阅位时跳过它，顺延到下一位；Grok、DeepSeek 登记时先建 App，再填进角色表。
- 审阅位检查和看板同步都读 `main` 上的角色表；PR 里改了角色表，合并以前不生效，而且这个 PR 必须是 `风险:高`。

## 4. 看板

### 4.1 建看板（Owner 在网页上做）

1. 打开 Owner 的 [Projects](https://github.com/kurin0u0?tab=projects)，**New project** → 选 **Board** → 名字 `Large-Lunch-Model 看板` → **Create project**。
2. 把 Status 字段的选项改成六列：需求池、方案中、待开发、开发中、审阅中、已完成。模板自带的 Todo、In Progress、Done 直接改名，Done 改成“已完成”，内置工作流会跟着改名后的选项走；再加三列。
3. 链接仓库：本仓库的 **Projects** 标签页 → **Link a project** → 选这个看板。
4. 看板右上角 **…** → **Workflows**：
   - **Auto-add to project**：仓库选 `Large-Lunch-Model`，过滤写 `is:issue is:open`。只加 Issue；PR 不单独上看板，显示在对应派活单的 Linked pull requests 里。免费账号每个看板只能有一条自动加入规则；它不会补加已经存在的 Issue，#11 和 #12 要手动加一次。它也不看是谁开的，仓库公开，陌生人开的 Issue 也会进来：看板同步上线以前，由 Owner 在看板上删掉这类卡。
   - **Item added to project**：Status 设为“需求池”。
   - **Item closed**：Status 设为“已完成”（默认开着）。**Pull request merged** 也默认开着，PR 不上看板，留着无妨。
   - **Item reopened**：Status 设为“开发中”。
   - 看板同步（4.2）上线以后，关掉 **Auto-add to project**、**Item added to project** 和 **Item reopened**：新卡的初始列和重开以后去哪一列，改由同步任务按 Issue 类型算。**Item closed** 留着。关掉 Auto-add 不会清掉已经加进来的卡：关之前，Owner 对照同步任务摘要里列出的“不是自己人开的卡”，把过渡期进来的陌生人 Issue 从看板上删掉（TDD E-10）。
5. 视图：默认的 Board 按 Status 分列；加一个 Table 视图，显示 Labels、Milestone 和 Linked pull requests；再加一个按 Milestone 分组的视图，看每个节点的进度。
6. 看板网址最后的数字是看板编号，告诉 Claude，写进 `.github/board.yml`。

看板本身（列和内置工作流）在 GitHub 上，不在 Git 里，以本节为准；`.github/board.yml` 记的是同步任务要用的期望值：看板编号、Status 字段名和六个列名。改了看板就同时改本节和这个文件。节点要不要上线、发布走到哪一步，看里程碑和发布报告，看板不设“待发布”。

### 4.2 看板同步

Agent 挪不动看板上的卡：个人账号下的看板只认个人访问令牌（classic），CI 自带的 `GITHUB_TOKEN` 和 App 都访问不了，云端会话的代理也不放行。所以由 `board-sync` 任务按 Issue 和 PR 的状态自动挪。

- **令牌**：Owner 建一个 classic 个人访问令牌，只勾 `project`，有效期 90 天，存成环境 `board-sync` 的 secret `PROJECT_TOKEN`（2.3），不进仓库和聊天。本仓库公开，先只勾 `project`；E-4 实测缺权限时，先查清缺的是哪一项，再决定加不加，不直接加 `repo`。这个令牌能改 Owner 名下所有的看板，所以只放在只认 `main` 的环境里。快到期时 GitHub 会发邮件，Owner 重新生成、更新 secret；泄露时在 Owner 的令牌设置里吊销，再重建一个。
- **只跑 `main` 上审过的代码**（[ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)）：`board-sync.yml` 运行在 `main` 上，不 checkout PR 的代码，不下载、不读取 relay 的任何产物。
- **每次都全量核对**：不从事件里认要挪哪张卡。不管被什么触发，每次运行都按 GitHub 上现在的状态，算出每张卡该在哪一列，和看板上的实际列比，只改不一样的。事件晚到、重复或者丢了都不要紧，下一次运行会改对。
  - 触发：relay 的 `workflow_run`（第 7 节）；`issues` 的 opened、edited、labeled、unlabeled、milestoned、demilestoned、closed、reopened（这类事件本来就跑 `main` 上的工作流）；每天一次的 `schedule`；手动的 `workflow_dispatch`。
  - 只有一个 job，最多跑 120 分钟（`timeout-minutes: 120`，等次级限流用，7.3 第 8 步），在 job 上设 `concurrency`，固定一组 `board-sync`，`cancel-in-progress: false`：本工作流同时只跑一次，后来的排队；排队的只留最新一个，它开始时重新读全部状态，被顶掉的那次不会漏掉什么。组名在整个仓库里通用，别的工作流用同样的组名会顶掉排队中的同步（7.6）；同步不挡合并，晚了由下一次补上。
  - job 的 `if` 跳过 `workflow_run.path` 不是 relay 的（和 7.1 用同一个条件：正好是 `.github/workflows/pr-events-relay.yml`，或者以它加 `@` 开头，实际写法以 E-17 录下的为准）、或者 `workflow_run.head_repository` 不是本仓库的运行：fork 来的 PR 改得了 relay，不能让它反复触发同步。`issues` 事件里的单不是自己人开的，也跳过：公开仓库里谁都能开单、改自己的单。relay 不转任何数据，这一步只为省运行次数，不是安全边界。
- **读写分开**：读 PR、Review 和 Issue 用 `GITHUB_TOKEN`，权限只给 `contents: read`、`pull-requests: read`、`issues: read`；只有读写看板才用 `PROJECT_TOKEN`。
- **只认自己人**：
  - Issue：作者是 Owner 或协作者（`author_association` 为 OWNER、MEMBER 或 COLLABORATOR）。
  - PR：本仓库分支开的；fork 来的不管。
  - Review：只认角色表里的机器人账号和 Owner 账号，按第 3 节核对类型和编号；别人提交的“要求修改”不挪卡。
- **每张卡该在哪一列**：

| Issue 现在的状态 | 列 |
| --- | --- |
| 关闭 | 已完成。看板自带的 **Item closed** 也会这样挪；同步任务只在它没挪对时补上。关闭的单不会因为旧的 PR 事件被挪回去 |
| 打开，`类型:需求`，没有里程碑 | 需求池 |
| 打开，`类型:需求`，挂了里程碑（Claude 领取时挂上，流程第 3 节；定稿了还没领取的没有里程碑，在需求池） | 方案中 |
| 打开，`类型:派活单` 或 `类型:数据需求`，关联它的打开着的 PR 里有草稿，或者有“还没处理的要求修改” | 开发中 |
| 打开，派活单或数据需求，有关联它的打开着的 PR，而且都不是上一行那种 | 审阅中 |
| 打开，派活单或数据需求，没有关联它的打开着的 PR | 待开发 |

- “关联它的 PR”是 GitHub 认的、合并时会关掉这张单的 PR：正文里写了 `Closes #n` 这类关闭关键字的，和在侧栏 Development 里手动关联的都算（[API 第 3 节](api-opus.md)）。只看本仓库分支开的 PR。
- “还没处理的要求修改”：角色表里的机器人账号和 Owner 账号，每人取自己最新一条 APPROVED、CHANGES_REQUESTED 或 DISMISSED 的 Review；有人的最新一条是 CHANGES_REQUESTED，而且它的 `commit_id` 还是 PR 当前的 head（之后没有新提交）。一个人要求修改、另一个人随后批准，仍算还没处理。
- 几个打开着的 PR 关联同一张单时，有一个在“开发中”，这张单就在“开发中”；否则有一个在“审阅中”，就在“审阅中”。
- 派活单挂里程碑不影响列；需求去掉里程碑回到“需求池”；改了类型标签按新类型算；重开的单按上表重新算。
- 卡还不在看板上就先加进去，加入是幂等的。没有类型标签的 Issue 不加，在摘要里提示。
- 不是自己人开的 Issue 不加；已经在看板上的（过渡期 Auto-add 加进来的），不挪、不删，在摘要里列出来，由 Owner 删。
- **读全一张单**：第一个查询里某张单关联的 PR 超过 20 个、某个 PR 的 Review 超过 100 条，或者标签超过 50 个，就为这张单单独接着翻页读完（API 第 3 节），不是跳过了事：接着读到的 PR 带着各自最近的 100 条 Review，还有更早的再往前翻；标签从第一个查询给的 `endCursor` 往后读。翻完还读不全（GraphQL 报错、额度不够），这张单不挪，在摘要里列出来，Owner 可以先手动拖到对应的列。
- **额度**：读 Issue 用 `GITHUB_TOKEN` 的 GraphQL 额度（每个仓库每小时 1,000 点，和审阅位检查共用），读写看板用 `PROJECT_TOKEN` 的（个人令牌每小时 5,000 点）。每个查询都带上 `rateLimit { cost remaining resetAt }`（[API 第 3 节](api-opus.md)），按回应里实际剩下的点数、同一种查询上一次实际花的点数定停不停，不靠事先的估算；改卡的 mutation 带不了 `rateLimit`（它是查询根类型上的字段），改卡时按回应头里的 `x-ratelimit-remaining` 和 `x-ratelimit-reset` 看 `PROJECT_TOKEN` 剩下的点数和恢复时间：`GITHUB_TOKEN` 剩下的减去 200 不够下一个查询，就不再读，已经读全的单照改；`PROJECT_TOKEN` 剩下的减去 100 不够下一个查询或者下一次改卡，就不再读看板、不再改卡。停下来的，没读到、没改的在摘要里列出，这次运行标成失败；`GITHUB_TOKEN` 留下的 200 点给审阅位检查。改卡（加卡、改列各是一次 mutation）一次只发一个，前一个回来以后至少隔 1 秒再发下一个，不并发，这是 GitHub 对 mutation 的建议。不保存进度，下一次运行照样从头全量核对。限流和读失败怎么认，和审阅位检查用同一张表（[API 第 2 节](api-opus.md)）；碰上次级限流，照 7.3 第 8 步先停下这次运行的所有请求，还没发的改卡也不发，按同样的退避等过了再接着来；第四次等完，或者等不过来（能等多久按 job 实际剩下的时间算），就结束、标成失败，摘要写明 GitHub 要求等到什么时候，Owner 按 7.3 第 8 步的“限流恢复”处理。
- **规模**：第一个查询一页约 11 点，接着读的查询和读看板每次约 1 点，改卡每次至少 1 点；次级限流另按每次改卡 5 点算，每分钟最多 2,000 点，隔 1 秒发一个，一分钟最多 60 次、300 点，碰不到这一项。这个算法只管这一项：GitHub 另写了每分钟约 80 次、每小时约 500 次的内容创建限制和别的次级限制，一次要加几百张卡（加卡、设列各是一次 mutation，300 张新卡就是 600 次）可能碰上，碰上了按次级限流停下等，没改完的下一次运行接着改（看板上的列就是进度）。读完第一页就知道打开着的 Issue 一共有几张（`totalCount`）：按第一页实际花的点数估一遍整轮要多少，超出剩下能用的，摘要开头先写明“这次核对不完”，照样从头核对，到停下为止。不承诺多大规模都能一次做完：每次都从头读，一次读不完的，排在后面的单可能一直轮不到。每次因为额度停下，摘要都写明：这次改了哪些卡，Issue 读到第几页（一共几页）停下、后面的这次没核对，看板读到哪里，额度什么时候恢复。脚本不保存状态，自己不认“连着几次”：Actions 页上连着几次都是这样失败的，由 Owner 处理，关掉不用的 Issue，或者先手动把卡拖到对应的列。本仓库现在打开着的 Issue 不到 20 张，一次全量核对读一页就够。
- 同步失败只在任务里报错，不挡合并：`board-sync` 不是必过检查。
- 看板编号、Status 字段名和六个列名从 `main` 上的 `.github/board.yml` 读，列名在看板上找不到就报错、不改任何卡。
- 同步上线前，看板只自动处理新开、关闭和重开，中间几列由 Owner 在网页上拖，或者暂时以 Issue 和 PR 的状态为准。

## 5. 提交 Review 的脚本

```text
python3 -B -E -s -S "$copy/tools/github/submit_review.py" --role <后缀> --pr <号> --expected-head <审阅时的完整 SHA> --body-file <文件> [--comments-file <文件>] [--dry-run]
python3 -B -E -s -S "$copy/tools/github/submit_review.py" --role <后缀> --check
```

`$copy` 是下面说的可信副本，每次启动前先照下面的“启动前核对”核对它。

- 只用标准库，加系统的 `openssl` 签名。有 `/opt/homebrew/bin/openssl` 时优先用它，否则用 PATH 里的。
- **只从可信副本运行**（7.7 的 `merge_check.py`、第 8 节用到真实凭据的 `check_settings.py` 也一样）：可信副本是一个只用来跑这三个脚本的单独 clone，固定放在 `~/.cache/large-lunch-model/main-copy`，不在里面切分支、改文件，不和干活的工作区混用。每次启动前，先用系统的 `git` 核对，不靠要启动的脚本自己查：PR 改过的脚本，可能连自查也改了。建副本、更新、启动前核对分开做；每条命令都要以 0 退出，有一条不是 0（比如路径不存在、连不上 GitHub）就停，不只看有没有输出：

  ```sh
  copy="$HOME/.cache/large-lunch-model/main-copy"   # 只用这个路径

  # 建副本：只在第一次、这个路径还不存在时做
  git clone --quiet https://github.com/kurin0u0/Large-Lunch-Model.git "$copy"

  # 认副本：更新和启动前核对都先跑这四行，确认是这个路径上的独立 clone
  test "$copy" = "$HOME/.cache/large-lunch-model/main-copy"
  test "$(git -C "$copy" rev-parse --show-toplevel)" = "$copy"
  test "$(git -C "$copy" rev-parse --absolute-git-dir)" = "$copy/.git"
  test "$(git -C "$copy" rev-parse --path-format=absolute --git-common-dir)" = "$copy/.git"

  # 更新：认完副本，再切到 GitHub 上最新的 main
  git -C "$copy" fetch --quiet origin main
  git -C "$copy" checkout --quiet --detach FETCH_HEAD

  # 启动前核对：只读，每次启动前都跑；认完副本，再跑这三行
  git -C "$copy" status --porcelain --untracked-files=all --ignored   # 必须没有输出
  git -C "$copy" rev-parse HEAD
  git ls-remote https://github.com/kurin0u0/Large-Lunch-Model.git refs/heads/main   # 第一列必须等于上一行
  ```

  “认副本”的四行确认这是固定路径上的独立 clone，更新和启动前核对都先跑它们：`copy` 被改成了别的目录（比如干活的工作区，哪怕它干净、HEAD 正好等于 `main`），第 1 行停；这个路径是别的仓库里的子目录，第 2 行停；它是别的仓库的 worktree（`.git` 是一个指到别处的文件），第 3 行停；`.git` 在这里，却借用别的仓库的目录（里面有 `commondir`），第 4 行停。所以更新不会把别的工作区 fetch、切走；启动前核对不改任何东西，固定路径上的 worktree 哪怕干净、HEAD 正好等于 `main`，也在第 3 行停下，不用先跑一次更新。第 4 行要 Git 2.31 以上（`--path-format`）：老版本不认这个选项，会把它原样打出来，这一行对不上，同样停下，升级 `git` 再来。这几行防的是把副本和干活的仓库混用，不防能改 Owner 家目录的人。

  都满足才启动，用 `python3 -B -E -s -S "$copy/tools/github/<脚本>.py" …`：`-B` 不写 `.pyc`，`-E` 不读 `PYTHONPATH` 这类环境变量，`-s` 不加用户目录里的包，`-S` 不加载 `site`，也就不读 site-packages 和里面的 `.pth`。前提是 `python3` 本身可信：用系统自带的或者 Owner 自己装的，不用 PR 工作区里的虚拟环境，解释器和它的标准库没被改过。这样导入的只有标准库和副本里的模块。脚本只用标准库，`-S` 下照样能跑；HTTPS 在 `-S` 下也要照常验证证书，Owner 的 Mac 和云端会话各实测一次（TDD C-5）。`status` 有输出（改了的、未跟踪的、被忽略的文件，比如 `__pycache__`），删掉副本重新 clone；两个提交对不上，先更新，再从启动前核对重来。不用正在审阅的 PR 分支里的脚本去碰私钥。
- 脚本启动后自己再查一遍，只是兜底：先按上面“认副本”的四行认自己所在的目录（按脚本文件的位置找到副本的根目录，要正好是固定路径），再 `git fetch origin main`，确认 `git rev-parse HEAD` 和 `git rev-parse origin/main` 是同一个提交（落后于 `origin/main` 也不行），`git status --porcelain --untracked-files=all --ignored` 没有任何输出。不满足就拒绝。
- 读 `~/.config/large-lunch-model/github-apps/<后缀>.pem` 和 `<后缀>.json`。目录权限宽于 700 或文件宽于 600 时拒绝运行。
- 事件由正文第一行决定：`审阅结论：批准` 对应 APPROVE，`审阅结论：需修改（CR）` 对应 REQUEST_CHANGES，别的第一行一律拒绝。最后一个非空行要以 `— ` 开头，并带 `（-<后缀>）`。
- 正文超过 GitHub 的 65,536 字符上限时拒绝，提示把原文存进 `docs/04-reviews/`，正文里放链接和结论。
- **`--expected-head` 必填**：审阅方开始审阅时记下的完整 40 位 SHA，随报告一起交给代提交的人。脚本提交前读 PR 当前的 head，和它不一致就拒绝，提示对新的 head 重审；一致才提交，`commit_id` 用这个 SHA。比对之后、提交之前 head 又变了也不要紧：这条 Review 绑定的是审阅过的那个 SHA，审阅位检查只认当前 head 上的批准。
- 步骤：签 JWT（`iat` 往前 60 秒，`exp` 不超过 10 分钟，`iss` 是 Client ID）→ 读本仓库的安装 → 换一个限定本仓库、只带 Pull requests 写权限的安装令牌 → 读 PR 的 head 并比对 → 带上 `commit_id` 提交 Review。提交用的令牌任何时候都不带 Contents 写（第 9.1 节的决策表）。
- `--check` 另换一个不限定仓库、只带 Metadata 只读的令牌，核对安装范围（2.1），不提交任何东西。它也核对 `GET /app` 的 `id` 和角色表里的 `app_id` 一致。
- `--comments-file` 是行内评论的 JSON 列表，每项 `{path, line, side, body}`。
- 只打印 Review 的编号和链接，任何时候都不打印令牌和 JWT，异常信息里也不带。

## 6. 规则集配置

`.github/rulesets/main.json` 用 REST 接口的格式。第一步的内容：

```json
{
  "name": "main 保护",
  "target": "branch",
  "enforcement": "active",
  "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
  "bypass_actors": [],
  "rules": [
    {"type": "deletion"},
    {"type": "non_fast_forward"},
    {"type": "pull_request", "parameters": {
      "required_approving_review_count": 0,
      "dismiss_stale_reviews_on_push": false,
      "require_code_owner_review": false,
      "require_last_push_approval": false,
      "required_review_thread_resolution": false,
      "allowed_merge_methods": ["merge"]
    }},
    {"type": "required_status_checks", "parameters": {
      "strict_required_status_checks_policy": false,
      "do_not_enforce_on_create": false,
      "required_status_checks": [
        {"context": "repo-hygiene", "integration_id": 15368},
        {"context": "enrichment-unit-tests", "integration_id": 15368},
        {"context": "mysql-migrations", "integration_id": 15368},
        {"context": "ai-service", "integration_id": 15368},
        {"context": "business-api-verify", "integration_id": 15368},
        {"context": "web", "integration_id": 15368}
      ]
    }}
  ]
}
```

- `integration_id` 15368 是 GitHub Actions。它只能说明检查是 GitHub Actions 报的，说明不了是哪个工作流报的；所以审阅位检查不用它，改用 gate App 的 App ID（第 7 节）。
- 不要求分支和 `main` 同步（`strict` 为 false），和流程“冲突了才 rebase”一致。
- 只允许 merge commit（`allowed_merge_methods`），和流程 6.3 第 9 步一致：PR 里有别的角色的提交时，squash 会抹掉原作者。
- **第一次导入**：仓库 **Settings** → **Rules** → **Rulesets** → **New ruleset** → **Import a ruleset** → 选文件 → 检查一遍 → **Create**。GitHub 文档没有写明 REST 格式的 JSON 一定能原样导入，导入后跑第 8 节的比对脚本，确认生效的内容和文件一致（TDD E-2）；导入不了就照文件在网页上手动建，再比对。
- **第二步**在网页上编辑同一个“main 保护”，不删、不重新导入，免得出现没有保护的空档。按第 9 节探针的结果二选一：
  - 情况 A，App 的批准算数：Required approvals 改成 1，打开 **Dismiss stale pull request approvals when new commits are pushed** 和 **Require conversation resolution before merging**，必过检查加上 `review-gate`，来源选 `large-lunch-gate`。
  - 情况 B，App 的批准不算数：Required approvals 留 0，照样打开 **Require conversation resolution before merging**，必过检查加上 `review-gate`，来源选 `large-lunch-gate`。批准由审阅位检查核对。
  - **指定来源的前提**（GitHub 文档）：gate App 的安装带 `statuses:write`（2.2）；它最近在本仓库报过 `review-gate` 检查，而且必过检查要在最近七天内成功过；先把 `review-gate` 加进必过检查，再在它的来源里选 `large-lunch-gate`。所以第二步要在第 9.2 节的绑定探针成功以后七天内做。
  - 改完用 `GET /repos/kurin0u0/Large-Lunch-Model/rulesets/{id}` 读回来，`review-gate` 那一项的 `integration_id` 必须是 gate App 的 App ID。
  - **选不到来源就不上第二步**：来源列表里没有 `large-lunch-gate`，或者读回来的 `integration_id` 不对，就把这次加的几项改回第一步，结果记进 TDD，另开单查原因。不能退而选“任何来源”：那样 PR 自己的工作流报一个同名检查就能过。
  - 同一张单里把仓库里的 `main.json` 改成对应情况的内容（`integration_id` 填 gate App 的 App ID），改完跑第 8 节的比对脚本。
- **第二步出问题**：先在网页上把第二步加的几项改回第一步，保留走 PR、CI、只允许 merge commit、禁止强推和删除。第二步生效后的第一张真实 PR 上（TDD E-3），如果 CI 六项和 `review-gate` 不能一起满足（比如合并框认的提交和检查挂的提交对不上），也这样改回，结果记进 TDD。只有紧急情况才把整个规则集改成 Disabled：事后改回 Active，跑比对脚本，在 `CHANGELOG.md` 记一条。
- **对话要解决**：作者处理完一条行内意见，回复怎么改的，再把那条对话标成已解决；审阅方复查时不同意，就在新的 Review 里重提。PR 由云端的 Claude 代开的，也由它代作者标记，或者 Owner 在网页上点 **Resolve conversation**。

## 7. 审阅位检查

### 7.1 只跑 `main` 上审过的代码

依据是 [ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)。

- `pr-events-relay.yml` 在 `pull_request` 的 opened、synchronize、reopened、ready_for_review、converted_to_draft、labeled、unlabeled、edited、closed，以及 `pull_request_review` 的 submitted、edited、dismissed 时运行。它跑的是 **PR 自己那一版**：PR 改了 relay，这个 PR 的事件就按改过的 relay 触发，也可能根本不触发。所以 relay 不带任何权限（`permissions: {}`）、不用凭据、不转任何数据，只负责叫醒 `main` 上的两个任务；它没叫醒的，由定时任务从头重算补上。
- `review-gate.yml` 运行在 `main` 上，引用环境 `review-gate`，用 gate App 的私钥。触发：relay 的 `workflow_run`；`issues` 的 labeled、unlabeled、edited（派活单的风险、类型、`契约单` 标签或者登记的原稿变了，PR 上没有事件）；每 30 分钟一次的 `schedule`（`7,37 * * * *`，避开整点）；手动的 `workflow_dispatch`，可以填一个 PR 编号 `pr`，让这个 PR 先算（7.3 第 4 步，合并前核对用，7.7）。输入只经环境变量交给程序、当成整数解析，不拼进命令行。
- job 的 `if` 跳过三种运行：`workflow_run.path` 不是 `.github/workflows/pr-events-relay.yml` 的（GitHub 的例子里运行的 `path` 后面带着 `@` 和 ref，比如 `@main`，所以写成正好等于它、或者以它加 `@` 开头：`path == '.github/workflows/pr-events-relay.yml' || startsWith(path, '.github/workflows/pr-events-relay.yml@')`；实际是哪种写法，E-17 录下来）；`workflow_run.head_repository` 不是本仓库的（fork 来的 PR 改得了 relay，不能让它反复触发）；`issues` 事件里的单不是自己人开的（`issue.author_association` 不是 OWNER、MEMBER 或 COLLABORATOR）。
- 检查程序和角色表都从 `main` 读。PR 里改了 `review_gate.py`、`review-roles.yml`、`review-gate.yml` 或 `board-sync.yml`，合并以前都不生效；改到这些路径的 PR 必须是 `风险:高`（7.4 第 2 步）。
- 结果由 `large-lunch-gate` 写成 head 上名为 `review-gate` 的检查，规则集只认这个 App 报的。PR 自己的工作流也能用 GitHub Actions 的身份报一个同名的检查，但来源不对，规则集不认（9.2 实测）。每个 head 上只该有一个本 App 的 `review-gate`：已经有了就更新，确认没有才新建；以前写重复了的，都更新成一样的（7.3 第 5 步）。

### 7.2 判定输入

一次判定用到下面这些输入。第一次读和写前复核读的是同样的范围（7.3 第 5 步）。

| 输入 | 从哪里读 |
| --- | --- |
| 打开着的 PR：编号、head SHA、来源仓库、目标分支、草稿状态、标题（末尾是作者角色）、标签 | `GET /repos/{repo}/pulls?state=open`，读到最后一页；同一个 head SHA 上有几个 PR 也由它算出 |
| 这个 PR 自己的标题、正文、草稿状态和标签，用来算结果里的 `meta`（7.5）；其中标题、草稿状态和标签（按名字的集合比，不看顺序）要和 PR 列表里这个 PR 的一样，不一样就当成读的时候还在变（7.3 第 5 步“别的输入变了”） | `GET /repos/{repo}/pulls/{n}`，和下一行的 `changed_files`、`commits` 是同一个回应，每一轮都读 |
| PR 改动的文件，含重命名前的路径（`previous_filename`）；改动文件和提交的总数 | `GET /repos/{repo}/pulls/{n}/files`（`changed_files` 超过 3,000 时不读）；`GET /repos/{repo}/pulls/{n}` 的 `changed_files` 和 `commits` |
| PR 的提交：完整的提交信息（标题认角色，全文查关闭关键字）、父提交数 | `GET /repos/{repo}/pulls/{n}/commits`（`commits` 超过 250 时不读） |
| Review：作者的类型、编号和 login，状态，`commit_id` | `GET /repos/{repo}/pulls/{n}/reviews`（最多读 3 页） |
| 关联的单：编号、仓库、作者关系、类型和风险标签、`契约单` 标签、正文里登记的原稿 | GraphQL 的 `closingIssuesReferences` |
| 候选原稿提交改动的文件：路径、`status`、blob SHA（只在契约单上读，最多三条，每条只读第一页） | `GET /repos/{repo}/commits/{sha}` |
| 角色表和检查程序 | 本次运行的 `main` 提交（`GITHUB_SHA`），一次运行内不变 |
| `main` 现在的提交：本次运行是不是最新的一版 | `GET /repos/{repo}/branches/main` |
| 本次运行建的时间：排了多久的队 | `GET /repos/{repo}/actions/runs/{GITHUB_RUN_ID}` |

### 7.3 每次运行怎么算

不管被什么触发，每次运行都按现在的状态，列出本仓库所有打开着的 PR，额度够就都细算，不够按第 6、7 步分批，不从事件里认是哪个 PR。事件晚到、重复或者丢了，之后的运行都会按当时的状态重算（额度不够时要分几次运行，第 6 步）。

1. **开头核对**：先用 `GITHUB_TOKEN` 读 `GET /rate_limit`（不占主要额度），REST 剩下的不到 10 次（开头的读取和写前看版本都不够），这次运行不再发别的请求，不写任何结果，标成失败，摘要写明恢复时间（`x-ratelimit-reset`）。够的话，先看版本，再看排了多久的队，最后看 gate App：
   - **版本**：读 `main` 现在的提交，要等于本次运行的 `GITHUB_SHA`。不等说明 `main` 已经有了更新的一版（这是一次排队排久了的旧运行）：这次运行不写任何结果，标成失败，摘要写明“`main` 已更新，由新版本的运行重算”。PR 合进 `main` 时，关闭事件会经 relay 触发新的运行。这个请求的回应的 `Date` 头记作本次运行的开始时间（第 7 步用）。
   - **排了多久的队**：读本次运行（`GET /repos/{repo}/actions/runs/{GITHUB_RUN_ID}`，`GITHUB_TOKEN` 要有 `actions: read`）。从它的 `created_at` 到这个回应的 `Date` 超过 6 小时，这次运行不写任何结果，标成失败，摘要写明“排队超过 6 小时，不写结果”；读不到也这样。看 `created_at`，不看 `run_started_at`：Re-run 时 `created_at` 要是不变，很久以前的运行被 Re-run 也什么都不写；要是变了，它就落在合并前核对列的窗口里，按 Re-run 拦下（7.7 第 3 步）。实际是哪一种，E-17 录下来。这一条让合并前核对只用看 R 建之前 6 小时 10 分钟以来建的运行：更早建的运行就算现在才开始跑，也写不出结果；多看的 10 分钟抵消运行建的时间和回应的 `Date` 之间可能的时钟偏差（7.7 第 3 步）。
   - **gate App**：用 JWT 读 `GET /app`，`id` 要等于角色表的 `gate_app.app_id`，也等于环境变量 `GATE_APP_ID`；读它的安装：只有一个、`selected`、权限正好是 Checks 写、Commit statuses 写和 Metadata 只读；再用不限定仓库的 Metadata 只读令牌读安装能访问的仓库，只有本仓库。有一项不对，把所有打开着的 PR 判为不过（`state=error`），摘要写明原因，运行标成失败。安装少了 Checks 写时连不过也写不了，原来的结果都留着（7.6）。
2. **列出 PR**：逐页读打开着的 PR，按 head SHA 分组；再按更新时间倒序读关闭了的 PR，读到更新时间早于 7 天前为止。打开着的 PR 列不全（某一页报错），这次运行**不完整**：不写任何结果，运行标成失败，摘要写明。关闭了的 PR 列不全，照常算打开着的，第 3 步的作废这次做不全，运行标成失败，下一次补上。
3. **先处理不用细算的**：
   - 同一个 SHA 是两个以上打开着的 PR 的 head：这个 SHA 判不过（`state=shared`），摘要列出这几个 PR，要求关掉多余的或者推一个新提交；不替其中任何一个算。
   - fork 来的 PR 不细算。它的 head 上如果有本 App 写的通过（这个提交以前是别的 PR 的 head），改成不过（`state=void`）；没有结果就不写，规则集照样挡住。
   - 第 2 步读到的关闭了的 PR 里，没有合进 `main` 的（包括合进别的分支的），它的 head 不是任何打开着的 PR 的 head，上面却还有本 App 写的通过：改成不过（`state=void`），写明“PR #n 已关闭，这个结果作废”。合进 `main` 的不用管：它的 head 已经在 `main` 里，以它为 head 合到 `main` 的 PR 没有可合的提交。
   - 读这些 head 上已有的结果时报错，不当成“没有结果”，也不重新列（第 4 步的重新列只给要细算的 head）：作废和共用这次做不全，运行标成失败。
   - 这些 head 上本 App 的结果超过 1,000 个的，是容量异常：只改上面的通过，别的结果不动（第 6 步“容量异常”）。
4. **排序**：其余本仓库分支开的 PR 都要细算。先用写结果的令牌列出每个 head 上本 App 现有的 `review-gate`（第 3 步的 head 列完以后，按 PR 编号从小到大，第 6 步“列现有结果时”）：先列这个提交上 gate App 的 check suite，再列每个 suite 里的 `review-gate`（`filter=all`，[API 第 2 节](api-opus.md)），用 gate App 的额度。不用按提交直接列检查结果的接口：一个提交上的 check suite 超过 1,000 个时，它只看最近的 1,000 个，gate App 的 suite 建得早，可能被挤出去。列全了的按 head SHA 记下来，每个结果的检查编号和内容都记；这份记录随这次运行的写一起更新（第 5 步“怎么写”），后面写结果都查它。列某个 head 报错的，等所有 head 都列过一遍，在算第一个 PR 的停止线以前再列它一次（照第 6 步“列现有结果时”看额度，次数照算）。所以每个 head 的记录是三种之一：列全了、上面有结果；列全了、上面没有结果；不知道（两次都报错，或者因为额度停下、没列到或者停在它中间）。不知道的不当成没有结果，也不按 0 次或 1 次估：这次运行不细算这个 PR，第 7 步也不写它的 head，算别的 PR 的停止线时不计它（这次不会写它）；运行标成失败，摘要写明是哪个提交、哪个 PR，上面可能还留着旧的通过。列全了、上面本 App 的结果超过 1,000 个的 head 是容量异常（第 6 步），也不细算、不参加排序。其余的按这个顺序算：
   1. 手动运行时填的 `pr`：要是打开着的、本仓库分支开的 PR 才算数，不是就忽略，摘要里提示。
   2. 其余的按等了多久排，等得久的先算。head 上有给这个 PR 和它现在的目标分支写的结果（`external_id` 里的 `pr` 是这个 PR，`base` 是它现在的目标分支按 7.5 换成的标识，带不带 `state` 都算）的，按结果里的 `read` 从早到晚（这样的结果有几个、`read` 不一样，取最早的那个，让它早点算、早点把几个结果写成一样的）；没有这样的结果的（没有结果、结果是别的 PR 或别的目标分支的），排在它们后面。`read` 一样的、都没有这样的结果的，按 PR 编号从小到大。

   算过的 PR 写结果时 `read` 换成这次的，排到后面；没算到的由第 7 步写成“没算到”，`read` 不变，从没算过的记下这次运行的开始时间。所以排在一个 PR 前面的，只有比它等得更久的，后来开的和刚算过的都排在它后面；只要每次运行至少算一个（第 6 步），每个 PR 等的运行次数都有上限。`read` 只精确到秒，同一秒的按 PR 编号，个别 PR 可能多算一次，但不会一直轮不到。
5. **细算一个 PR，写前复核**：按 7.2 读全部输入，按 7.4 判断。写之前，把同样的输入连同打开着的 PR 列表和 `main` 现在的提交再读一遍（候选原稿提交的文件不重读：同一个 SHA 的提交不会变）：
   - 都和上一次读到的一样：写结果。
   - `main` 的提交不是 `GITHUB_SHA` 了：按第 1 步的“版本”处理，这个 PR 不写，后面的也不再算。
   - PR 列表变了，影响到这个 PR（它的 head 变了，或者别的 PR 推到了同一个 SHA）：重新分组，从这一步重来，也算一轮。换上的 head 记录里没有的，开始新的一轮以前先列它（下面“怎么写”）：是容量异常、停止线不够或者没列全的，这一轮的输入就不用读了（TDD G-149）。
   - 这个 PR 已经关了：不写，下一次运行按第 3 步处理它的 head。
   - 别的输入变了：按新读到的重算，再复核一次。
   - 最多读三轮，还在变就写不过：“读的时候还在变，等下一次运行”。
   - **写之前先看版本**：每写一批结果之前都读一次 `main` 的提交，不是 `GITHUB_SHA` 就按第 1 步的“版本”处理：这一批和后面的都不写。完整判定的写前复核已经读过，不用另读；第 3 步的作废和共用、第 6 步改容量异常的 head 上的通过、第 7 步的“没算到”、第 8 步的读失败，各在写之前读一次。写出来的结论只保证写之前最后一次读到的 `main` 还是这一版；从这次读到写完之间 `main` 变了，检查发现不了，合并前核对会因为 `main` 不是现在的而不认（7.7）。
   - **怎么写**（第 3、5、7、8 步都一样）：按要写的 head SHA 查第 4 步记下的现有结果，只用这个 SHA 自己的记录，不拿别的 head 的检查编号来写。这个 head 上没有本 App 的结果，新建；有一个，更新它；有几个（以前写重复了），都更新成一样的内容，摘要写明有几个。记录跟着写更新：新建成功，把回应里的检查编号和写的内容记进去；更新成功，把这个检查的内容换成新的；重新列成功，用列到的整份换掉这个 SHA 原来的记录。所以同一个 SHA 在这次运行里再写一次（重新分组、作废、共用、没算到），照记录更新已有的，包括这次运行刚新建的，不会再新建一个。记录里没有这个 SHA（比如重新分组以后换成了一个没列过的 head）：先列它（次数照算；每读一页以前看一次 gate App 剩下的，不够“其余还没算的 PR 的 head 在第 7 步要写的次数，再加 50”就不再读），列全了记下来：上面本 App 的结果超过 1,000 个的，按第 6 步的容量异常处理（这个 PR 这次不细算，只改上面的通过）；不然按新的记录重算这一轮的停止线（第 6 步），够了接着算、再写，不够就停在这个 PR（第 7 步，TDD G-149）。列报错，或者因为额度没列全，这个 head 记成“不知道”，不写，运行标成失败；因为额度没列全的，也停在这个 PR。第 4 步记成“不知道”的 head 不写；第 4 步重新列成功了的，这一条不让运行失败。换成的 head 同时是几个打开着的 PR 的 head，按第 3 步的“共用”写。同一时间只有一个运行在跑，没有别人用 gate App 写，所以记录里有的 head 不用每次写前都重新列。
     写一个 head 以前看一次 gate App 剩下的：不够写完它（记录里上面有几个结果就要几次，没有算 1 次），就不动这个 head，接着处理别的，运行标成失败，摘要写明这个 head 这次没写、上面可能还留着旧的通过。容量异常的 head（上面本 App 的结果超过 1,000 个）是例外：只改上面的通过，可以改一部分，见第 6 步。
   - **写了以后没收到回应**（超时、连接断了、`5xx`）：GitHub 那边可能已经写好了，不当成没写，重新列这个 head，和记录比。重新列用的是停止线留的 50 次（第 6 步），不再另留 50：每读一页以前看一次 gate App 剩下的，要多于这次运行还要写的次数（这个 head 和其余已经算进停止线的 head 还没写的，没收到回应的那一个也算 1 次，它可能要再写一次）；不够读完的，按下面“重新列也报错”处理（TDD G-120）。没收到回应、也没有新的回应头时，先按发出的这个请求花了 1 次记。新建的：多出来一个记录里没有的检查，结论、标题和整串 `external_id`（`pr`、`base`、`head`、`main`、`run`、`attempt`、`read`，以及 `meta` 或 `state`）都和这次要写的一样，就当写好了，记进记录；除了记录里原有的什么都没多，再新建一次。不能只看 `run`：这次运行早先可能已经在这个提交上写过别的结果（比如先给 A 写了通过，后来要改成共用），它的 `run` 也是这次运行。更新的：这个检查的内容已经是这次要写的，就当写好了；还是记录里原来的，再更新一次。重新列也报错，多出来的检查或者这个检查的内容两样都不是，或者再写一次又没收到回应：这个 head 的记录不再可信，这次运行不再写它，运行标成失败，摘要写明“这个提交上的结果不知道写没写成”。万一因此写重复了，下一次运行按上一条都更新成一样的。容量异常的 head 不重新列（列一次要很多次）：没收到回应的那一个不知道改没改成，这个 head 这次不再改，运行标成失败，下一次运行重新列了再接着改。
   - **明确被拒**（`4xx`，带着错误信息）：GitHub 没写，这一个结果没变，运行标成失败，下一次运行重试。一个 head 上有几个结果，更新到一半被拒或者不知道写没写成的，这个提交上的几个结果可能已经不一样：这个 head 不再写，运行标成失败；合并前核对不认不一样的结果（7.7 第 3 步），下一次运行再都更新成一样的。
6. **额度**：三份额度分开看：`GITHUB_TOKEN` 的 REST（每个仓库每小时 1,000 次）和 GraphQL（每个仓库每小时 1,000 点，和看板同步共用），以及 gate App 的安装令牌（每小时至少 5,000 次，读写结果用）。运行开始时用 `GITHUB_TOKEN` 和 gate App 的令牌各读一次 `GET /rate_limit`（不占主要额度），之后看每个回应头里的 `x-ratelimit-remaining`。限流和读失败怎么认，见 [API 第 2 节](api-opus.md)的表。下面先写要花多少，再写停止线和能保证什么。
   - **一个 PR 自己最多要多少**（REST）：每一轮读 PR 1 次；文件每 100 个 1 次，`changed_files` 超过 3,000 不读（7.4 第 2 步），所以最多 30 次；提交每 100 条 1 次，最多 3 次（超过 250 条不读）；Review 最多 3 次（超过 300 条判不过，7.4 第 3 步）。契约单上候选原稿提交每条 1 次，最多 3 条（7.4 第 1 步），只在第一轮读。复核的两轮另加 PR 列表（每 100 个 1 次）和 `main` 的提交 1 次。打开着的 PR 不超过 100 个时，三轮合计最多 118 次；GraphQL 每轮一个查询，一般各 1 点。读完 `GET /pulls/{n}` 就能按 `changed_files` 和 `commits` 算出来，Review 和候选提交按最多的算。这只是这个 PR 自己的读，不含下一条的共同读取和写。
   - **每次运行的共同读取和写**：REST：`main` 的提交 1 次、本次运行 1 次、打开着的 PR 列表（每 100 个 1 次）、7 天内更新过的关闭的 PR（每 100 个 1 次，至少 1 次）；写之前看版本（第 5 步），第 3 步的作废和共用、第 6 步改容量异常的 head 上的通过、第 7 步的“没算到”各 1 次，第 8 步每写一个读失败 1 次。gate App：开头核对读安装能访问的仓库 1 次（用的令牌和读写结果的令牌是同一个安装换出来的，按占这份额度算，TDD E-22 实测）；每个 head 列现有结果，suite 每 100 个 1 次，每个 suite 里的检查每 100 个 1 次，按实际的页数算（一般各 1 次）；写一个结果 1 次，一个 head 上有几个结果就要几次（容量异常的 head 只改通过，有几个通过就要几次）；没收到回应时重新列（按页数）、再写。
   - **停止线**：三份额度用同一种算法：剩下的减去留着的，不够这个 PR 剩下几轮最多要的，就停。每个 PR 开始前、每一轮开始前（包括写前复核的第二、三轮），都按这一轮读到的数重算：
     - REST：留 200 次。剩下几轮最多要的，按上面“一个 PR 自己最多要多少”算。留下的 200 次，第 7 步写前看版本用 1 次，其余给看板同步和别的工作流。
     - GraphQL：留 20 点。每一轮读一次关联的单（7.2），一轮按这次运行里这个查询上一次实际花的点数算（回应里的 `rateLimit.cost`，[API 第 2 节](api-opus.md)），还没查过的按 1 点算（按 GitHub 的算法，这个查询是 1 点）。比如三轮各 1 点，一个 PR 开始时至少要剩 23 点；剩 20 到 22 点，它写成“没算到”。
     - gate App：留 50 次，给没收到回应时重新列、再写。要的是写这个 PR 的 head 的次数，加上其余还没算的 PR 的 head 在第 7 步要写的次数。写这个 PR 的 head：第 4 步的记录里上面本 App 的结果有几个就是几次，没有算 1 次。第 7 步要写的，按第 7 步的规则逐个 head 算：上面都是那个 PR 自己的不过，0 次；有通过，或者有别的 PR、别的目标分支的结果，有几个结果就是几次；没有结果，1 次。容量异常的 head（下面）和记成“不知道”的 head（第 4 步）不计。

     有一条不够，就不再细算这个 PR 和后面的 PR，按第 7 步处理；head 变了、文件和提交变多了、GraphQL 一轮实际花得更多，重算出来够不着，也停在这个 PR。
   - **几种不够**，处理不一样：
     - 这次不够：这次运行剩下的额度不够。到了停止线就分批，额度恢复以后的运行接着算（这一步下面几条和第 7 步）。
     - 一个 head 上的结果太多（下面“容量异常”）：超过 1,000 个，不看额度，这个 head 不细算，只改上面的通过，要这个 PR 的作者推一个新提交。
     - 整个仓库的容量不够（下面“整个仓库的容量”）：按每次运行都要花的算，满额度也保证不了每个 PR 最后都算得到，运行页报错，由 Owner 处理。没列全的时候按已经知道的算下限，下限超过 `limit` 也是不够。
     - 收尾不可靠：写的时候被拒、没收到回应，额度真用完了，运行被取消或者超时。这次运行标成失败，写不完的留着原来的结果，下一次运行重来（第 5、8 步）。
   - **列现有结果时**（第 3、4 步）：先列第 3 步的 head（共用的、fork 来的、关闭了的，各按 PR 编号从小到大；同一个 SHA 只列一次，按它的几个 PR 里最小的编号排；第 3 步的写在列下一个以前做完），再按 PR 编号从小到大列第 4 步要细算的。不另外预估一共要多少：每读一页以前看一次 gate App 剩下的（suite 的每一页、每个 suite 里检查的每一页都算，第 4 步重新列的也算），不够“已经列全的、要细算的 PR 的 head 在第 7 步要写的次数，加上已经列全的容量异常的 head 上还没改的通过的个数，再加 50”（第 3 步的 head 已经写过，不算；记成“不知道”的 head 也不算），就不再读。读第一页以前这个数是 50：剩下的不到 50 次，这次运行什么都不列、不写，标成失败。停在一个 head 中间的，这个 head 没列全，记成“不知道”（第 4 步），读成功了几页记下来，下面“整个仓库的容量”要用。

     不再读的时候，这次不细算任何 PR：已经列全的 head 按列的顺序逐个写，要细算的按第 7 步写成“没算到”，容量异常的按下面只改通过，照第 5 步“怎么写”逐个看额度，写不完的不动；没列全的、没列到的不动，第 3 步已经写好的作废和共用照样留着。运行标成失败，摘要写明列全了几个 head、停在哪个 head 中间（读了几页）、还有几个没列到、列全的写了几个，没列全的、没列到的和没写的 head 上可能还留着旧的通过。能写多少看剩下的：最后一次看停止线时，剩下的够那时已经列全的 head 要写的加 50；之后只又读了一页（第 3 步的 head 列在前面，那时要是已经有要写的 head，第 3 步的写都做完了），所以这些 head 里的普通 head 都写得完，写完至少还剩 49 次；容量异常的只改到剩 50 次为止（下面“容量异常”），这 49 次的余量给它用不上，不一定改完（TDD G-153）。停下以前读的那一页刚好列全的 head 不在里面，它自己要写的可能很多（比如上面有 990 个通过），就不一定写得完（TDD G-145）。写好的 head 下一次运行要写 0 次，列到这里时要留的就少了（TDD G-135）。下一次能不能列得更远，看下面“整个仓库的容量”。
   - **容量异常**（一个 head 上的结果太多）：一个 head 列全了，上面本 App 的 `review-gate` 超过 1,000 个，就是容量异常，不看这次的额度，也不看别的 head；第 3、4 步列的 head 和第 5 步重新分组换上的 head 都这样认。正常情况下一个 head 上只有一两个（第 5 步“怎么写”只在没有结果时新建），超过 1,000 个说明以前出过问题（比如一再写重复），每次运行列它都很贵，都写一遍更贵。这样的 head：
     - 不细算，排队和算别的 PR 的停止线时都不计它；
     - 只改上面的通过：不管是哪个 PR 的通过，都改成不过（要细算的 PR 的 head 改成这个 PR 的“没算到”，`read` 照第 7 步取；第 3 步的 head 照第 3 步改成作废或共用），别的结果（这个 PR 的、别的 PR 的、别的目标分支的不过）不动。第 7 步“全部改成这个 PR 的没算到”在这里不适用：它不排队，只要上面不留通过。列完以后、细算别的 PR 以前改（第 3 步的 head 在第 3 步改，列现有结果停下的在收尾时改），写前照第 5 步看一次版本；逐个改，每改一个以前看一次 gate App 剩下的，只剩 50 次就不再改。改了一部分的，改好的下一次不用再改，下一次运行接着改，不用等作者；
     - 运行页加一条 `::error::`，摘要写明是哪个提交、哪个 PR、有几个结果、其中几个是通过、这次改了几个，要这个 PR 的作者推一个新提交（作者不在就由 Owner 推；新的 head 上没有旧结果，旧的 head 不再列）。第 3 步的 head 另写恢复办法：关闭了的 PR，先重开、推一个新提交、再关，或者等它最后更新的时间早于 7 天前、不再列它（第 2 步按更新时间读关闭的 PR，关了以后又有人评论、改标签的，从那次更新算起）；fork 来的 PR，请作者推一个新提交，或者由 Owner 关掉（关了以后照样列，到它最后更新的时间早于 7 天前为止）；共用的，共用这个提交的几个 PR 都推一个新提交（要关的先推再关），旧的 head 才马上不再列。只关掉多余的不够：留下的那个 PR 的 head 还是这个提交，结果还是超过 1,000 个，下一次运行改按要细算的 PR 的容量异常报，要它推新提交；它推了以后，关掉的那几个 PR 的 head 还是旧的提交，到它们最后更新的时间早于 7 天前为止照样要列（TDD G-150）。

     运行成败只看它上面还有没有通过，每种情况只有一个结论（TDD G-134、G-136、G-150）：
     - 没有通过（都是这个 PR 的不过，或者有别的 PR、别的目标分支的不过）：不写；运行不因为它失败，带着 `::error::`，别的 PR 照常能合并；
     - 有通过，这次都改掉了：同上；
     - 有通过，这次没改完（额度不够、被拒或者没收到回应）：改得了的先改，运行标成失败。合并前的手动运行也会这样失败，所以全仓库暂停合并（7.7 第 5 步），直到通过都改掉。

     恢复：通过都改掉了（下一次运行接着改，或者作者推了新提交、旧的 head 不再列）以后，对 `main` 手动运行一次 `review-gate`，成功了才恢复合并，要合并的 PR 从 7.7 第 1 步重新来。
   - **整个仓库的容量**：列现有结果以后（没列全的也算，用已经知道的），按每次运行都要花的算一遍，看 gate App 满额度能不能保证每个 PR 最后都算得到。把下面几项加起来：
     - 开头核对读安装能访问的仓库的次数（第 1 步，一般 1 次；它占不占这份额度由 TDD E-22 实测，实测以前按占算）；
     - 列这些 head 要的页数（第 3、4 步，按列全的那一次实际要的：suite 每 100 个一页，每个 suite 里的检查每 100 个一页）。报错、重新列、没收到回应以后重新列多花的不算。上面还没有 gate App 的 suite、这次或者以后要新建结果的 head（要细算的、共用的），按建了以后的算，是 2 页：GitHub 默认新建检查时顺带建一个 suite，以后每次列它都多一页（TDD G-155）；已经有 suite 的（包括空的）、不用新建结果的（关闭的、fork 来的 head 上没有结果就不写）照实际的算；
     - 共用的 head 每次都要写的次数，就是上面的结果数，没有结果算 1（容量异常的不算，它只在有通过时改）；
     - 其余 head 里结果最多的那个的结果数（第 3、4 步列的，共用的和容量异常的不算；至少算 1）；
     - 留着的 50 次。

     结论分三种，摘要写明是哪一种、每一项的数和 `limit`（运行开头读到的）：
     - **够**：第 2 步的两份 PR 列表都读全了（关闭的 PR 列表没读全，就不知道要列哪些 head），要列的 head 都列全了，加起来不超过 `limit`。
     - **不够**：都列全了，加起来超过 `limit`；或者有 head 没列全（停在中间的、没列到的、报错记成“不知道”的；关闭的 PR 列表没读全的也这样算，只算已经知道的 head），按已经知道的算出的下限也超过 `limit`。下限是：开头核对的次数，加列全了的 head 的页数（按上面的算法），加每个没列全的 head 最后一遍读成功的页数再加 1（它至少还有 1 页没读成），加列全了的共用的 head 每次要写的，加列全了的其余 head 里结果最多的（至少 1），再加 50。
     - **判断不了**：有 head 没列全（包括关闭的 PR 列表没读全，或者 gate App 在知道要列哪些 head 以前就碰上主要限流），下限又不超过 `limit`。还没列全的 head 可能很贵（比如一个提交上有六个 suite，要列 61 页），证明不了够，也证明不了不够；只写在摘要里，没列全本来就让运行失败。

     为什么够了就保证得了：报错、重新列、作废、改容量异常的通过、把别的 head 改成“没算到”，都不是每次都要花的，同样的输入下做完以后，每次运行列完、写完共用的，剩下的至少是结果最多的 head 再加 50。排在最前面的 PR 过得了停止线就细算它；过不了，第 7 步（列现有结果停下的，是收尾）每次至少把一个别的 head 改成“没算到”，它们下一次要写 0 次，几次以后它就过得了；算完排到后面，下一个接着来（第 4 步的排序）。这要靠下一次运行认得出上次写的“没算到”是这个 PR 和它现在的目标分支的：目标分支按 7.5 写成标识，分支名多长都认得出（TDD G-151）。还要靠列的页数不因为写而变多：给还没有 suite 的 head 第一次新建结果，以后每次列它多一页，上面已经按建了以后的算，所以这次算出够，gate 自己按规矩写过以后下一次还是够（TDD G-155）。

     判断不了的不会一直判断不了：输入不变、不出错、每次都是满额度时，停在中间的运行要么做了一次性的写（作废、改容量异常的通过、按第 7 步把 head 写成“没算到”，下一次都不用再写），要么算出下限超过 `limit`，是不够。因为停下的时候剩下的不够停止线：
     - 已经列全的 head 都不用写（停止线就是 50）：剩下的不到 50 次，花掉的（开头核对、读的页数、共用的写）超过 `limit` 减 50；下限比花掉的还多没列全的至少 1 页、结果最多的至少 1 和 50，超过 `limit`；
     - 有要写的 head，收尾却一个都没写成：普通的 head 写不成，是剩下的比它要写的少，它要写的又不超过结果最多的那个，所以花掉的超过 `limit` 减结果最多的；容量异常的改不成，是只剩 50 次或者更少。两种算出来，下限都超过 `limit`。

     一次性的写是有数的，写完了同样的输入下不再要，所以几次以后要么都列全了（再看够还是不够），要么报不够（TDD G-152）。不是满额度的运行停在中间、判断不了的，等额度恢复以后的运行接着来。

     这几段（包括上面的“写完至少还剩 49 次”）按 TDD 的额度模型算：每个请求正好扣 1 次，回应头里的剩余数准确，期间没有别的请求、额度也没恢复。GitHub 说请求可能在不同区域处理，连续几个回应里的剩余数可能不一样，后一个甚至可能比前一个多（[API 第 2 节](api-opus.md)）。实际照回应头停；回应头和记下的花费对不上的（比如花了 3 次，剩余只少了 1 次或者少了 5 次），摘要另写一行两边的数，不因此改判容量，也不当成整个仓库的容量不够（TDD E-22）。

     不够的话，运行页加一条 `::error::`，摘要写明每一项的数（列的页数按打开着的、7 天内更新过的关闭的、fork 来的、共用的分开，各有几个 head）、`limit`，以及列起来最贵、结果最多的几个 head 和它们的 PR；停在一个 head 中间的，再写明是哪个 head、哪几个 PR、读了几页，每次都要花的已经有多少（开头核对、读的页数、共用的写）。这一条本身不让运行失败：能算的照常算，没列全、有 head 没写的照常失败；只是不再保证每个 PR 最后都算得到。由 Owner 处理：
     - 结果多、列起来贵的 head（包括停在中间的那个）：请它的 PR 的作者推一个新提交。新的 head 上没有旧结果，旧的 head 不再列，下一次运行就见效；
     - 共用的 head 每次要写的多：共用的几个 PR 都推新提交，或者关掉多余的。只剩一个 PR 用它以后，按这个 PR 照常排队，上面的结果改写一次，以后不用每次都写；
     - 打开着的 PR 太多：关掉多余的。关了的 PR 照样要列，直到它最后更新的时间早于 7 天前（第 2 步按更新时间读关闭的 PR，第 3 步要看上面有没有通过；关了以后又有人评论、改标签的，从那次更新算起），列的页数到那时才降下来；要马上见效，先推一个新提交再关，它的 head 是一个新提交，列一般 1 到 2 次；
     - 最近更新过的关闭的 PR 太多：等它们最后更新的时间早于 7 天前。

     做完以后对 `main` 手动运行一次 `review-gate`，看摘要：结论是够，没有这一条 `::error::`，运行成功，才算恢复；最后更新的时间还在 7 天内的关闭的 PR 照样算在列的页数里（TDD G-143、G-147、G-148、G-152）。
   - **到了停止线时收尾够不够**：有 PR 过了停止线、开始细算以后才停下的，停止线给收尾留着：REST 留着 200 次，扣掉这期间别的工作流用的和第 8 步写读失败时看版本用的，第 7 步看一次版本只要 1 次；gate App 还有其余没算的 PR 在第 7 步要写的次数加 50 次（减去没收到回应时重试用的）。一个 PR 都没开始就停下的（开头 REST 只剩 10 到 199 次，或者列完以后 gate App 连排在最前面的 PR 都不够），停止线什么都没留，第 7 步用剩下的照常做，不保证写得完：按第 5 步“怎么写”逐个 head 看额度，写不完的不动，有没写的就标成失败。真用完了，是回应本身就是主要限流（API 第 2 节的表），按第 8 步处理，收尾不一定做得了。
   - **每个 PR 最后都算得到**：一个 PR 自己最多 118 次，额度恢复以后 REST 有 800 次可用，扣掉共同读取（一般 6 次）还够算完排在最前面的那个 PR；再按第 4 步的顺序，每个 PR 等的运行次数都有上限。前提是：打开着的 PR 不超过 100 个；共同读取以后 REST 还够一个 PR 的 118 次（7 天内更新过的关闭的 PR 多到要读几百页时就不够）；别的工作流用的 REST 不多（现在只有看板同步，它主要用 GraphQL）；GraphQL 每轮实际花的和停止线按的一样（一般 1 点）；gate App 的“整个仓库的容量”是够（结果重复得很多的，第 7 步先把它们都改成“没算到”，下一次运行这些 head 就不用再写，见 TDD G-130、G-131；容量异常的 head 不在这条保证里，由作者推新提交解决）；手动运行不连着占满额度。手动指定的 PR 排第一，连着几次都指定同一个、每次又只够算一个时，别的 PR 要等手动运行停下来才轮得到；手动运行只在合并前用，一次合并最多三次（7.7 第 5 步）。超出前提时摘要提示 Owner。运行开始时 REST 剩下的连排在最前面的 PR 都不够，就不细算任何 PR，照常做第 3、7 步，摘要写明额度什么时候恢复（`x-ratelimit-reset`）。
   - **合并前有一次能用的运行**：作者合并前的手动运行 R 把要合的 PR 排在第一个。算到它的时候（读完它的 `GET /pulls/{n}`），三份额度都过了上面的停止线，它在算的时候不再变，这期间别的工作流没用掉这几份额度（看板同步和它共用 `GITHUB_TOKEN` 的 REST 和 GraphQL），GraphQL 每一轮实际花的不超过停止线按的点数，也没碰上次级限流和没收到回应的写，它就一定完整算完、写好；后面的 PR 没算到，只是写成“没算到”，运行照样算成功（第 7 步和本节末尾），不挡这个 PR 合并。这一条按算到它那时的实际额度说，不按 R 开始时的：开头的共同读取、第 3 步、列现有结果都在它前面。比如 R 开始时 REST 剩 320 次，共同读取 4 次、读这个 PR 1 次以后剩 315 次，减去 200 是 115 次，不够一个最大的 PR 剩下的 117 次，它就写成“没算到”；GraphQL 剩 22 点、三轮各 1 点，也是这样。这几条前提不满足时：它在某一轮开始前过不了停止线，写成“没算到”，运行照样成功；中途碰上主要限流，按第 8 步处理。两种都过了摘要里写的恢复时间再手动运行（7.7 第 5 步）。R 开始时要多少只能估：REST 约是这个 PR 的上限加 206（留着的 200 次和一般 6 次的共同读取），GraphQL 至少 23 点，gate App 约是列现有结果的次数（一般每个 head 2 次），加上写这个 PR 的 head 和其余 PR 在第 7 步要写的次数，再加 50；打开着的 PR 多、7 天内更新过的关闭的 PR 多、一个提交上结果多（要翻页）时要得更多。这是估算，不是保证：不够时这个 PR 是“没算到”，过了摘要里写的恢复时间再手动运行一次（7.7 第 5 步）。整批要的额度一次运行用不完（比如十几个 PR 各改了 3,000 个文件），只是后台要分几次才算完，不影响这一条。
   - 本仓库同时打开着的 PR 一般不到 10 个，平常一次把它们都细算完约 100 次 REST。
7. **没算到的 PR**：停下来以后，剩下的 PR 不算，写成“没算到”（`state=pending`，摘要写“额度不够，这次没算到”）。写之前照第 5 步看一次版本，用停止线留下的 REST。都写好了，这次运行照样算成功，在运行页上加一条提醒（`::warning::`），摘要列出没算到的 PR：这是额度不够时的分批，不是出错。按 head 上本 App 现有的结果写（第 4 步的记录，有几个都看）：
   - 都是这个 PR 的不过（带不带 `state` 都算）：不动，它们的 `read` 照样能排队；
   - 有一个是通过（不管是哪个 PR 的），或者有别的 PR、别的目标分支的结果：全部改成这个 PR 的“没算到”，几个写成一样的。`read` 取这个 PR 自己的结果里最早的；没有这个 PR 自己的结果，取这次运行的开始时间（第 1 步）；
   - 没有结果：写一个这个 PR 的“没算到”，`read` 是这次运行的开始时间。

   所以都写好了的话，没算到的 PR 的 head 上不留任何通过。容量异常的 head 不按这一步写：它上面的通过按第 6 步改（细算以前，或者列现有结果停下时的收尾里），别的结果不动；记成“不知道”的 head 不写（第 4 步）。这一步用 gate App 停止线留下的额度（够不够，见第 6 步“到了停止线时收尾够不够”），按第 5 步“怎么写”逐个 head 看额度：不够写完一个 head 的，不动它，接着写别的。有 head 没写，gate App 自己的额度用完了，`GITHUB_TOKEN` 的 REST 真用完了（没法看版本，第 8 步），或者运行被取消、超时，写不完的留着原来的结果（7.6），运行标成失败：摘要列出这些 PR，写明它们的 head 上可能还留着旧的通过，不说没算到的都清掉了。
8. **读失败**（[API 第 2 节](api-opus.md)的表里算读失败的回应，或者意外地读不全）：这个 PR 写不过（`state=error`），摘要写明是哪一步、哪些输入没读到；其余 PR 照常算。意外地读不全指：还有下一页却读不到；`changed_files` 不超过 3,000，读到的文件数却不等于它；`commits` 不超过 250，读到的提交数却不等于它。GitHub 本身的上限（改动超过 3,000 个文件、提交超过 250 条）按 7.4 的规则处理，不算读失败。
   - **主要限流**（真用完了，API 第 2 节的表），三份分开：
     - `GITHUB_TOKEN` 的 GraphQL：正在算的 PR 和后面的当成没算到，不算读失败；REST 还能用，第 7 步照常看版本、用 gate App 写。
     - `GITHUB_TOKEN` 的 REST：正在算的 PR 和后面的当成没算到。没法再读 `main` 确认版本，所以不再写任何结果，也不写“没算到”，写不完的留着原来的，运行标成失败，摘要写明额度什么时候恢复（`x-ratelimit-reset`）。不等它恢复：恢复时间可能在一小时以后。第 7 步写前看版本的那次请求本身碰上主要限流，也这样处理。下一次运行开头读 `GET /rate_limit` 就知道还没恢复（第 1 步），不会接着发。
     - gate App 的：不再写任何结果，写不完的留着原来的，运行标成失败。也不再列，碰上时正在列的 head 没列全；摘要照第 6 步“整个仓库的容量”，用已经记下的页数和结果算出是够、不够还是判断不了，不再为它发请求：不够的照样加 `::error::`、写明停在哪个 head，不只写“额度用完了，等恢复”（TDD G-154）。
   - **次级限流**：哪个令牌、哪个请求碰上，都当成整个运行碰上了：先停下所有请求，这次运行用的令牌都不发（审阅位检查是 `GITHUB_TOKEN` 和 gate App 的令牌两个，管着三份额度），等。同一次运行里第几次碰上（中间有请求成功了也接着数），就等 `retry-after` 给的秒数和这一次的退避时间里长的那个：退避第一次 60 秒，第二次 120 秒，第三次 240 秒，第四次 480 秒；没有 `retry-after` 的就等退避时间，`retry-after` 再短也不少于退避时间。等完重发碰上限流的那个请求，接着算；gate App 的令牌一小时就过期，过期了先重新换一个。第四次等完不再发任何请求，运行标成失败，摘要写明这四次 GitHub 各要求等到什么时候。有请求成功了（包括 `GET /rate_limit`，它只看得到主要额度），不说明次级限流已经过去：GitHub 没有查次级限流状态的接口。
   - **等不过来**：每次要等以前，先按 job 实际剩下的时间算能等多久：120 分钟减去 job 已经跑了的时间（前面的读写和之前的等待都算在内），再减去留给收尾的 5 分钟。要等的超出它，就等到只剩 5 分钟，不再发请求，运行标成失败。比如 job 已经跑了 90 分钟，`retry-after` 是 3,600 秒，只能再等 1,500 秒；几次要等的各不到一小时，加起来也可能超出。摘要写明 GitHub 要求等到什么时候（这个回应的 `Date` 加上要等的秒数），运行页加一条 `::error::`，提示 Owner 按下面的“限流恢复”做。等的时候 job 一直占着并发组，本工作流排队的下一次运行要等它结束才开始。
   - **跨运行不协调**：运行之间不传限流的标记，没有能放心存它的地方：Actions 的缓存在 `workflow_run`、`issues` 这类触发的运行里默认只读，`cache-mode: write` 能打开，但 GitHub 写明这样会重新带来缓存投毒的风险；存进仓库变量或者评论，要多给一份写权限；写标记本身也是一次请求。所以能保证的只有这些：一次运行里，第一次碰上以后，后面的每个请求都等过了 GitHub 要求的时间才发；本工作流的运行一个接一个跑；第四次等完才结束的运行，结束时这四次要求的等待都已经过了。保证不了的是：一次运行等不过来结束以后，本工作流的下一次运行，和另一个工作流正在跑或者新开始的运行，都不知道 GitHub 要求的时间还没到，照常从头发请求，哪个请求先碰上都有可能（包括开头的 `GET /rate_limit`），不一定是上次碰上的那个。每次运行第一次碰上以前没等过，第一次以后照自己收到的回应等，最多碰上四次。
   - **两个工作流共用的**：`GITHUB_TOKEN` 的 REST 和 GraphQL 额度是整个仓库的工作流共用的，审阅位检查和看板同步都用；gate App 只有审阅位检查用；`PROJECT_TOKEN` 只有看板同步用（它是 Owner 的个人令牌，Owner 在别处用它也算在里面）。次级限流 GitHub 只写了同时最多 100 个请求这一项是 REST 和 GraphQL 共用的，别的几项按令牌、按 App 还是按仓库算没写，都当成共用。一次运行停下，只停它自己用的令牌：两个工作流各在自己的并发组里，不互相等，一个在等的时候，另一个正在跑的照常发请求，碰上了照自己收到的回应等。
   - **限流恢复**（Owner 做）：一次运行等不过来，或者连着几次运行都因为次级限流失败，Owner 在 Actions 页停用 `review-gate` 和 `board-sync`，把还在排队、在跑的运行取消掉；等过这些运行摘要里写的最晚的那个时间（运行被取消、超时，摘要里没有时间的，至少等一小时）；重新启用两个工作流，对 `main` 各手动运行一次。还碰上次级限流，就再停用，查是什么在大量发请求（比如别的工作流、Owner 自己用 `PROJECT_TOKEN` 的脚本），或者联系 GitHub Support。停用期间结果不更新，规则集照样挡着没有通过的 PR，合并要等恢复以后。
   - 一个回应对得上几种时按更严的算：次级限流先于主要限流，主要限流先于读失败。次级限流的回应里 `x-ratelimit-remaining` 同时是 0 的，先按次级限流等；等完以后，`x-ratelimit-reset` 已经过了的，用 `GET /rate_limit` 确认恢复了就接着算，还没过的，这份额度按上面的主要限流处理。摘要写明两个恢复时间。
   - **写失败**：按第 5 步的“明确被拒”和“写了以后没收到回应”处理，运行标成失败，下一次运行重试。

另外：

- 推了新提交以后，新的 head 如果没当过别的 PR 的 head，上面还没有 `review-gate`，规则集会挡住合并，直到检查对新的 head 跑完；当过的（同一个提交先后给两个 PR 用），上面可能还留着旧的结果，见 7.6。
- 只有一个 job，最多跑 120 分钟（`timeout-minutes: 120`，留给次级限流的等待；能等多久按 job 剩下的时间算，等不过来就结束，第 8 步）；算结果、写结果的那一步叫 `重算并写结果`，合并前核对靠这一步的结论认这个 job 真的重算过（7.7 第 3 步）。在 job 上设 `concurrency`，固定一组 `review-gate`，`cancel-in-progress: false`：本工作流同时只有一次在跑；后来的排队，排队的只留最新一个，它开始时重新读全部状态。被 `if` 跳过的运行会不会顶掉排队中的那次，GitHub 文档没有写明，在 TDD E-17 实测；万一会，被顶掉的那次由下一次触发或定时任务补上。别的工作流用同样的组名会怎样，见 7.6。
- 仓库 60 天没有动静时，GitHub 会停掉公开仓库的定时任务；恢复时在 Actions 页重新启用。
- **运行什么时候算成功**：开头核对都过了，打开着的和关闭了的 PR 都列全了，该作废的都作废了，本仓库分支开的打开着的 PR 都有了这次运行的结果：算完写好的（读失败写成 `state=error` 的也算），或者额度不够、按第 7 步写成“没算到”的（原来就是这个 PR 的不过、第 7 步不动的也算），或者是容量异常、上面已经没有通过的（本来就没有，或者这次都改掉了；上面别的结果不用改）。额度不够分批算的运行也算成功，带着第 7 步的提醒；有容量异常的 head 的、整个仓库的容量不够的，也不因为这两条失败，带着它们的 `::error::`（第 6 步）。别的情况都标成失败：开头 REST 不够、版本不对、排队超过 6 小时、gate App 核对不过、列不全、列现有结果失败而且重新列也失败、gate App 的额度不够列完或者有 head 没写、容量异常的 head 上还有通过没改完、第 7 步写不完、`GITHUB_TOKEN` 的 REST 真用完了、写失败或者不知道写没写成、次级限流碰上四次或者等不过来。所以一次运行成功，就说明每个本仓库分支开的打开着的 PR，head 上都没有这次运行以前留下的通过：要么是这次（或者之后的运行）写的，要么是不过。合并前核对靠这一点认运行，再看要合的 PR 的结果是不是完整算出来的通过（7.7）。

### 7.4 判断步骤

对每个打开着的、本仓库分支开的 PR：

1. **写过代码的角色**：PR 标题末尾的后缀是作者角色，一定算写过代码。再逐个看 PR 的提交，合并提交也算，按标题末尾的 `-<后缀>` 认角色。PR 标题或某条提交认不出后缀，直接判不过，因为它违反了规则 2。提交超过 250 条（`GET /pulls/{n}` 的 `commits`）时 GitHub 列不全，不读提交，直接判不过，要求拆单；不超过 250 条的，读到的条数要等于 `commits`，否则是读失败（7.3 第 8 步）。
   - **方案原稿的例外只在契约单上适用**：PR 关联的单里，正好有一张是本仓库里、自己人开的、带 `契约单` 标签的派活单；有两张以上就不适用。这张派活单的正文里有「已拍板的原稿」一节（派活单模板里的选填项，生成的标题是 `### 已拍板的原稿`，读到下一个标题为止），由 Claude 在 Owner 拍板、开契约单的时候照三份原稿填好，每行一个文件：`- <后缀> <文件路径> <blob SHA>`。blob SHA 是这个文件内容的哈希（`git rev-parse <提交>:<路径>`），rebase 不会改变它。
   - **登记怎么读**：空行和 Issue 表单给没填的选填项写的 `_No response_` 跳过；其余每一行都要是上面的格式，后缀是角色表里有的角色（DeepSeek 顶班就写 `deepseek`），blob SHA 是 40 位；至少一行、最多三行，同一个文件路径只能出现一次（不能登记两次，也不能登记给两个角色）。有一条不满足，整张单的例外都不适用。
   - 一条提交同时满足下面几条，才不算写过代码：不是合并提交，也不是作者角色的；至少改了一个文件；每个文件都是新增的（`status` 是 `added`），落在 `draft_paths` 里，文件名的 `-<模型名>` 后缀就是这条提交的角色；每个文件的路径和 blob SHA 都登记在「已拍板的原稿」里，登记的后缀也是这个角色。
   - **候选提交最多读三条，每条只读一页**：不是作者角色、也不是合并提交的提交都是候选。登记最多三个文件，每条原稿提交至少新增一个，所以真正的原稿提交最多三条，每条最多三个文件。候选超过三条，这张单上的例外都不适用，这些角色都算写过代码，不再逐条读；一条候选第一页的文件超过三个，或者还有下一页，它就不是原稿，不再往下读。读候选提交时报错，是读失败（7.3 第 8 步）。
   - 改的是已有的原稿、登记里没有（比如拍板以后又加的一份）、内容和登记的不一样、文件太多（上一条）、PR 不是契约单，都算写过代码。所以原稿作者在自己的分支上改过几次，推送前要压成一条只新增文件的提交。
   - 检查只能证明“提交和登记的一致”，证明不了登记的就是 Owner 看过的那几份：登记由 Claude 用 Owner 的账号写，GitHub 分不出是谁写的。审阅方批准前，对照 Owner 拍板的记录核对摘要里列出的例外（7.5），在审阅结论里列出核对过的提交、文件路径和 blob SHA；批准以后登记又改了、适用的例外跟着变了，要重新核对（7.7 第 1 步）。这一步靠人。
2. **风险等级**：PR 必须正好带 `风险:普通` 和 `风险:高` 中的一个，否则判不过。下面两种情况，PR 必须是 `风险:高`：
   - **关联的派活单里有 `风险:高` 的**。关联的派活单是 GitHub 认的、PR 合并时会关掉的本仓库 Issue，作者是自己人，带 `类型:派活单` 或 `类型:数据需求`。正文的 `Closes #n` 这类关闭关键字和侧栏手动关联的都算：手动关联的单合并时也会被关掉，不算它，就能绕过派活单的风险。派活单自己也必须正好带一个风险标签，缺了或者两个都有，判不过，要求先补好派活单。
   - **PR 改到了角色表 `high_risk_paths` 里的路径**：工作流、`tools/github/`、角色表、看板配置、规则集配置。重命名的文件，新旧路径（`filename`、`previous_filename`）有一个在里面就算。`changed_files` 超过 3,000 时，GitHub 最多列 3,000 个，后面的读不到：不读文件列表，按改到了算。这只替“改没改到”这一项判断，其余照常：PR 是 `风险:高`、批准够数，照样能过。`changed_files` 不超过 3,000（正好 3,000 也是），读到的文件数就要等于它，不等是读失败（7.3 第 8 步），这个 PR 判不过。
   - 关联的单和它们的标签都要读全：GraphQL 每一层都带 `pageInfo`，还有下一页，或者回应里有 `errors`，判不过。
   - **PR 标题和提交信息里不能有关闭关键字**：合并时会关掉哪张单，只以 PR 正文和侧栏的关联为准。PR 标题，或者某条提交的完整信息（标题和正文）里，GitHub 认的关闭关键字（close、closes、closed、fix、fixes、fixed、resolve、resolves、resolved，不分大小写，后面可以带冒号）紧跟着一个单号（`#12`、`GH-12`、`owner/repo#12` 或 Issue 的网址），直接判不过，摘要列出是 PR 标题还是哪条提交，要求改写、在 PR 正文里关联。这样的提交合进 `main` 时会把那张单关掉，PR 的关联查询却看不到它，也就算不了它的风险；PR 标题是合并框里预填的合并提交正文（仓库设置 `merge_commit_message` 是 `PR_TITLE`，第 8 节），也会这样。同一张单在正文里也关联了，照样判不过。`see #12`、`refs #12` 这类普通引用不算；类型前缀 `fix:` 后面跟的是说明文字，也不算，`fix: #12 …` 这样紧跟单号的算。合并提交是合并时才写的，检查看不到，由合并的人按 7.7 第 4 步核对。
   - 没有派活单的小单，以 PR 的标签为准。PR 的目标分支不是 `main` 时（比如探针），GitHub 不建关闭关联，读不到派活单，也以 PR 的标签为准。
3. **审阅**：只看角色表里有 App、编号已经填好的角色，按第 3 节认 Review 的作者。每个角色取最新一条 APPROVED、CHANGES_REQUESTED 或 DISMISSED 的 Review；COMMENTED 不改变结论。Review 超过 300 条（读完第 3 页还有下一页），不再往下读，判不过，要求开一个新 PR 接着审：这是检查程序自己定的上限，让一个 PR 最多要多少次请求有个数（7.3 第 6 步）。
4. **算数的批准**：最新一条是 APPROVED、`commit_id` 是当前 head、角色不在第 1 步的名单里。
5. **要几个**：`风险:高` 要 2 个不同角色批准，`风险:普通` 要 1 个。
6. **结论**：有任何角色最新一条是 CHANGES_REQUESTED 就不过；算数的批准够数才过。

审阅方一、二是谁仍由人按流程 6.3 第 3 步选；检查只核对“写过代码的不算”“风险等级一致”和“批准够不够数”，不判断人选得对不对。对话是否都解决由规则集管，不在这里查（情况 B 下规则集管不住时，见第 9.3 节）。

### 7.5 结果和摘要

每个结果是 head 上的一个 `review-gate` 检查：

- `conclusion`：通过是 `success`，其余一律 `failure`。
- `external_id`：`pr=<编号>;base=<目标分支的标识>;head=<head SHA>;main=<本次运行的 main 提交，前 12 位>;run=<写这个结果的运行编号>;attempt=<第几次执行>;read=<读取开始时间>`，完整判定的末尾再加 `;meta=<PR 的指纹>`。`attempt` 取 `GITHUB_RUN_ATTEMPT`，没被 Re-run 过就是 1；合并前核对用 `run` 和 `attempt` 一起认是哪一次执行写的（7.7 第 3 步）。读取开始时间取最后一轮第一个回应的 `Date` 头，是 GitHub 的服务器时间，UTC，精确到秒，写成 `YYYY-MM-DDTHH:MM:SSZ`（比如 `2026-12-27T08:30:05Z`）。`meta` 是最后一轮读的 `GET /pulls/{n}` 里这个 PR 的标题、正文、草稿状态和标签的指纹：把 `{"body": <正文，null 写成空字符串>, "draft": <true 或 false>, "labels": [<标签名，按字符串从小到大排好>], "title": <标题>}` 用 Python 的 `json.dumps(…, ensure_ascii=False, sort_keys=True, separators=(",", ":"))` 编成 UTF-8，取 SHA-256 的前 32 个十六进制字符（小写）。合并前核对重新读这几项、按同样的算法算一遍，比的是这次读到的和完整判定读到的一样不一样（7.7 第 3 步）：风险标签、作者后缀、正文里的关联改了、没改回去的，比得出来；改了又改回去的，比不出来。不是完整判定的，末尾再加一个 `state`，不带 `meta`：
  - `state=pending`：额度不够，这次没算到（7.3 第 7 步）。容量异常的 head 上改掉的通过也写成这个，摘要的原因写“这个提交上本 App 的结果太多（容量异常），不细算”（7.3 第 6 步）。`read` 是这个 PR 上次完整判定的读取时间；这个 head 上从没给这个 PR 算过的，是第一次没算到它的那次运行的开始时间（7.3 第 1 步）。
  - `state=void`：关闭的或 fork 来的 PR 留下的通过被作废（7.3 第 3 步），`pr` 是那个 PR。
  - `state=shared`：几个打开着的 PR 的 head 是同一个提交（7.3 第 3 步），`pr` 和 `base` 写 `-`。
  - `state=error`：读失败，或者 gate App 的核对不过（7.3 第 1、8 步）。

  `void`、`shared`、`error` 的 `read` 和完整判定一样，取这次读取的开始时间。
- 目标分支的标识：分支名只由英文字母、数字和 `.`、`_`、`/`、`-` 组成、不超过 64 个字符的，照写；别的写 `~` 加分支名（UTF-8）SHA-256 的前 32 个十六进制字符（小写）。字符只认 ASCII：Python 用 `re.fullmatch(r"[A-Za-z0-9._/-]{1,64}", 分支名)`，不用 `\w` 或 `str.isalnum()`（它们认 Unicode 字母和全角数字）；排队、第 7 步和合并前核对用同一个函数换算（TDD M-48）。Git 的分支名里不能有 `~`，两种写法不会撞上；`;`、`=` 这类会打乱 `external_id` 的字符也就进不来。第 4 步排队、第 7 步认这个 PR 自己的结果、合并前核对（7.7 第 3 步），都先把这个 PR 现在的目标分支按同样的规矩换成标识再比，所以分支名多长、带什么字符，下一次运行都认得出自己写的结果（TDD G-87、G-151）。摘要里照写目标分支的全名。
- GitHub 文档没写 `external_id` 能有多长，检查程序自己限定整串最多 255 个字符，免得碰上没写明的上限。按上面的写法，PR 编号 7 位、运行编号 13 位、第几次执行 2 位时，带 `meta` 的最长 237 个字符，碰不到。万一超过，不写这个结果，运行标成失败，摘要写明是哪个 PR、整串多长。
- `output.title`：“通过”，或“不过：<第一条原因>”。
- `output.summary` 最多 65,535 个字符（GitHub 的上限）。超过时只截掉 Review 和关联的单的明细，写明“明细太长，已截断”，其余照写；结论不变。
- `output.summary`，分两种写：
  - **完整判定**（通过，或者读全了以后判的不过）：PR 编号、目标分支和它当时的 SHA、head SHA；PR 的标题、草稿状态、标签和 `meta`；作者角色；每个角色的最新 Review、算不算、为什么；风险标签从哪里来；关联的单和它们的类型、风险、`契约单` 标签；适用了原稿例外的每一条：提交 SHA、角色、文件路径和 blob SHA；检查程序和角色表的版本（`main` 提交），运行编号和第几次执行（`attempt`）；读取区间，从第一次读开始，到最后一次复核结束。
  - **其余几种**（`pending`、`void`、`shared`、`error`）：写明是哪一种、原因、涉及的 PR、目标分支、head SHA、`main` 提交、运行编号和第几次执行、读取时间，和 `external_id` 对得上：`shared` 的 PR 和目标分支写 `-`，另外列出共用这个提交的几个 PR 和它们各自的目标分支；`pending` 分开写这次写的时间（这次运行的开始时间）和排队用的 `read`（这个 PR 上次完整判定的读取时间，或者第一次没算到它的那次运行的开始时间）。没读的输入逐项写“未读取”，读到一半的写明读到哪一步，不写成“无”：比如 `shared` 的 Review 和关联的单写“未读取”。

检查挂在提交上，规则集分不出它是哪个 PR 的。`external_id` 和摘要只让人、合并前核对脚本（7.7）和下一次运行认得出它是给谁、按哪一版程序、在什么时候算的，做不到按 PR 隔开（7.6）。

### 7.6 能保证什么，不能保证什么

机器保证的：

- 规则集认的 `review-gate` 只能由 `main` 上的程序用 gate App 的私钥写出来。PR 改不了检查程序和角色表，PR 自己报的同名检查不算数。
- 写出来的通过，都按一组完整读到、复核过的输入算，而且写之前最后一次读到的 `main` 还是这一版程序（从那次读到写完之间 `main` 变了，检查发现不了，合并前核对不认）。意外读不全、读失败、读的时候还在变，都不会写出通过。GitHub 本身列不全的只有两种，各有固定的处理：改动超过 3,000 个文件，按改到了高风险路径算；提交超过 250 条，直接判不过。Review 超过 300 条、候选原稿提交超过三条，是检查程序自己定的上限，也有固定的处理（7.4）。
- 额度不够时每个 PR 最后都算得到：按等了多久排队，一个 PR 自己最多 118 次 REST，额度恢复以后的运行扣掉共同读取，至少算得完排在最前面的那个；前提是 gate App 的“整个仓库的容量”是够（7.3 第 6 步；不够时运行页报错，由 Owner 处理；没列全、判断不了的，输入不变时满额度的运行几次以后会列全或者报不够），共同读取以后 REST 还够一个 PR，GraphQL 每轮实际花的和停止线按的一样。结果超过 1,000 个的 head（容量异常）不在这条保证里：运行写明是哪个 PR，由作者推一个新提交解决；它上面还没改掉的通过让运行失败，这期间合并前核对对所有 PR 都不放行，下一次运行接着改（7.3 第 6 步）。合并前的手动运行先算要合的 PR，算到它的时候三份额度都过了停止线、它不再变、别的工作流这期间没用掉这几份额度，就一定算完，别的 PR 没算到不挡它（前提都见 7.3 第 6 步）。
- 下面几条都满足时，关闭的 PR（7 天内更新过的）和 fork 来的 PR 留下的通过会被作废，额度不够没算到的 PR 的 head 上不留任何通过：列关闭的 PR、读现有结果都成功，gate App 的安装带着 Checks 写、额度够列完所有 head、写完每个要写的 head，`GITHUB_TOKEN` 的 REST 没有真用完，运行没被取消，也没有超时。

不保证的：

- **旧的通过一定被作废**：上面几条有一条不满足，旧的通过就可能留着。比如最后更新超过 7 天的关闭的 PR 的 head 又被新的 PR 用上，写结果失败，安装少了 Checks 写，运行中途被取消。这些运行都标成失败，Actions 页看得到；修好原因以后，对 `main` 手动运行一次。留下的旧通过，规则集照样认；合并前核对（7.7）不认：它不是作者那次手动运行或者之后成功跑完重算的运行写的，或者那之后（按 job 开始的时间）有运行没成功。
- **实时一致**：结论只代表读取区间里的状态，最后一次复核以后、合并以前的改动，检查看不到。REST 和 GraphQL 也给不出同一时刻的快照：复核能发现两次读之间的改动，发现不了改了又改回去的，也发现不了最后一次读某一项以后才改的。
- **多快重算**：有事件的改动（推送，PR 的标签、标题、正文、目标分支和草稿状态，提交、修改或撤销 Review，派活单改标签或正文），一般一两分钟内重算完。没有事件的改动（在侧栏手动关联或解除关联派活单、用 `GITHUB_TOKEN` 改的标签、PR 改坏了 relay、relay 没跑起来、fork 来的 PR 推到同一个提交），要等定时任务或手动运行。每 30 分钟是排定的间隔，不是保证：GitHub 说高峰时定时任务会晚到，排队的任务还可能被丢掉。
- **一定跑得起来**：`concurrency` 的组名在整个仓库里通用、不分大小写，`permissions: {}` 和环境也隔离不了调度。PR 自己那一版的工作流（比如改过的 relay）用同样的组名，就能顶掉排队中的检查；再带上 `cancel-in-progress: true`，还能取消正在跑的那次。这只会让结果更新得慢甚至停住，写不出错误的通过；但已经挂着的旧结论也不会更新。所以本仓库别的工作流不能用 `review-gate`、`board-sync` 作组名（不分大小写），改工作流的 PR 本来就是高风险，两位审阅方核对这一点。
- **限流期间不再发请求**：碰上次级限流以后自动停下，只在一次运行里管用（7.3 第 8 步）。一次运行等不过来结束以后，本工作流的下一次运行和另一个工作流的运行，都不知道 GitHub 要求的时间还没到，照常发请求；每次运行第一次碰上以前没等过，以后照自己收到的回应等，最多碰上四次。一次运行等不过来，或者连着几次都因为次级限流失败，由 Owner 按 7.3 第 8 步的“限流恢复”停用两个工作流。
- **按 PR 隔开**：检查挂在提交上。同一个 SHA 先后给两个 PR 用的时候，新的 PR 第一次算完以前，规则集看到的是旧 PR 留下的结果；7.3 第 3 步会把关闭的 PR 留下的作废，新的 PR 按第 4 步排队等着算，都要等一次运行。

靠作者做的：合并前按 7.7 对 `main` 手动运行一次，再用核对脚本确认，补上面这几条机器保证不了的。

**防得住什么**：PR 改检查程序、角色表或 `main` 上的工作流，绕不过当前的审阅条件；PR 改 relay，改不了检查怎么算，拿不到凭据，也冒充不了 gate App，只能让结果更新得慢，而且这样的 PR 要两个人批；PR 自己报的同名检查不算数。防不住的是 Owner：Owner 是仓库管理员，能编辑或停用规则集。规则集是 Active、绕过名单为空时，Owner 的推送和合并也照样受约束；但 Owner 可以先改规则集再改 `main`，这不在审阅位检查的防范范围内。

### 7.7 合并前核对

规则集第二步生效后，作者合并前照下面做（流程 6.3 第 9 步）。每次都先重算一次，不靠翻时间线判断结果新不新。

1. **前提**：CI 全绿，每个审阅位最新的结论都是批准，PR 和派活单不再改：PR 模板里的自查在第 2 步的手动运行以前勾好，之后不再改 PR 正文（勾选也会改正文，结果里的 `meta` 就对不上了）。契约单上合入了方案原稿的，审阅方的结论里要列出核对过的原稿（提交、文件路径和 blob SHA）；`review-gate` 摘要里列的例外和它不一样（比如批准以后改过登记），请审阅方重新核对，核对完之前不合并。
2. **手动运行**：在 Actions 页对 `main` 运行一次 `review-gate`（**Run workflow**，分支选 `main`，`pr` 填这个 PR 的编号）；用接口发 `workflow_dispatch` 也行，`ref` 是 `main`。记下这次运行的编号 R，就是运行页网址最后的数字。不要用 **Re-run**：它沿用原来那次的编号和提交，跑的可能是旧版的程序，核对脚本也不认。
3. **核对**：等 R 结束，按第 5 节核对可信副本，再从副本里跑 `python3 -B -E -s -S "$copy/tools/github/merge_check.py" --pr <PR 编号> --run <R>`。脚本只发 GET；仓库是公开的，默认不带令牌，也不读 `GITHUB_TOKEN` 和别的环境变量。匿名的额度不够时，用 `--token-env <变量名>` 指定一个环境变量，里面放一个只能读公开仓库的 fine-grained 令牌（Repository access 选 **Public repositories**，不加任何权限）。它逐条核对：
   - **脚本自己的版本**：所在目录按第 5 节“认副本”的四行是可信副本，不是就“不能合并：核对脚本不在可信副本里”；副本没有改了的、未跟踪的和被忽略的文件，HEAD 是 `main` 现在的提交（`GET /branches/main`），不是就“不能合并：核对脚本不是 `main` 现在的版本”。这次读到的 `main` 提交记作 M，下面说的“`main` 现在的提交”都是 M。
   - **R**：先读工作流 `review-gate.yml`（`GET /actions/workflows/review-gate.yml`），记下它的 `id`。R 的 `workflow_id` 要等于它，不看名字；`path` 要正好是 `.github/workflows/review-gate.yml`，或者它后面接 `@main`、`@refs/heads/main`（GitHub 的例子里运行的 `path` 带着 `@` 和 ref，实际是哪种以 E-16、E-17 录下的为准；整段比，不做前缀匹配）。`event` 是 `workflow_dispatch`，`head_branch` 是 `main`，`head_sha` 是 `main` 现在的提交，`run_attempt` 是 1（缺这个字段或者它不是正整数，是读失败，以 1 退出），跑完了，结论是成功。再读 R 第 1 次执行的 job（`GET /actions/runs/{R}/attempts/1/jobs`，不读“最近一次”：R 要是被 Re-run 了，最近一次就不是这一次）：正好一个，job 里带着 `run_attempt` 的要是 1，结论是成功，里面 `重算并写结果` 这一步的结论也是成功。这个 job 开始的时间（`started_at`）记作 S，下面认先后都拿它比：GitHub 不保证同一个并发组里先建的运行先跑，所以先后按 job 实际开始的时间认，不按运行建的时间。
   - **同一个 `main` 上的其余运行**：列出 `review-gate.yml` 在 `main` 现在这个提交上、R 建之前 6 小时 10 分钟以来建的运行（按 `created` 过滤，逐页读完）。更早建的不用看：审阅位检查不替排队超过 6 小时的运行写结果（7.3 第 1 步），它们就算现在才跑，也写不出结果；多看 10 分钟，抵消两边时钟可能的偏差。GitHub 按 `head_sha`、`created` 过滤时一次最多给 1,000 个，到了 1,000 个认不出是不是截断了：`total_count` 不小于 1,000，“不能合并：运行太多，核对不了”，交给 Owner 查是什么在不停地触发；读到的不同运行的个数要等于 `total_count`，不等就重读一次，还不等是读失败。列表里要正好有一个 R，`run_attempt` 是 1、跑完了、结论是成功、`created_at` 和前面读的一样：没有或者不止一个，是读失败；列表里的 R 缺 `run_attempt` 或者它不是正整数，也是读失败，以 1 退出，不当成没被 Re-run；`run_attempt` 变大了，“不能合并：有人用了 Re-run”。R 在核对途中被 Re-run，不能因为编号一样就跳过。R 以外的每一个，先看字段齐不齐：缺 `run_attempt`（不是正整数的也算缺），或者 `run_attempt` 大于 1 却缺 `run_started_at`（GitHub 文档里这两个字段都不是必有的），是读失败，不拿它拼 job 的网址，也不当成没被 Re-run；`run_attempt` 是 1 的不用看 `run_started_at`。字段齐的：
     - 没跑完的（`status` 不是 `completed`；`requested`、`queued`、`pending`、`waiting`、`in_progress` 都算）：“等一下”。
     - `run_attempt` 大于 1，而且这一次开始的时间（`run_started_at`）不早于 R 建的时间：“不能合并：有人用了 Re-run”。
     - 最后更新的时间（`updated_at`）早于 S 的：它在 R 的 job 开始以前就结束了，R 是在它之后从头重算的，不用管。
     - 其余的读它在列表里那一次执行的 job（`GET /actions/runs/{编号}/attempts/{列表里的 run_attempt}/jobs`；job 里带着 `run_attempt` 的要等于它，不等是读失败），按 job 认：
       - job 被 `if` 跳过（`skipped`）：不用管，它没重算，也没写结果。
       - job 排队时被取消、一直没开始（怎么认以 TDD E-16 录下的回应为准）：要有一个运行的 job 在它建了以后（晚于它的 `created_at`，同一秒不算）才开始，而且成功跑完了重算，R 也算；有就不用管，没有就“不能合并：这次运行以后有运行没成功”：叫醒它的那次改动可能没有运行重算过。
       - 别的 job 看 `started_at`：早于 S，它在 R 以前就跑完了，不用管；和 S 在同一秒，认不出先后，“不能合并：认不出运行的先后”；晚于 S，要成功跑完了重算，不然“不能合并：这次运行以后有运行没成功”。
       - job 一个也没有、不止一个，或者 `started_at` 是空的、又不是上面那两种：“不能合并：认不出运行的先后”。

     “成功跑完了重算”指：运行的结论是成功，job 的结论也是成功，`重算并写结果` 这一步的结论是成功。只看运行的结论不够：被 `if` 跳过的 job，GitHub 也可能让运行报成功。额度不够分批算的运行也算成功跑完了重算：它没算到的 PR 已经写成“没算到”（7.3 第 7 步），要合的 PR 要是没算到，下面的“结果”那一条就过不了。
   - **这个 PR**：读 `GET /pulls/{n}`，要是打开着的，不是就“不能合并：PR 不是打开着的”；是草稿的，“不能合并：PR 还是草稿”。标签里要正好有 `风险:普通` 和 `风险:高` 中的一个，不然“不能合并：PR 的风险标签不对”。记下它的 head SHA（H）、来源仓库（`head.repo`）、目标分支（`base.ref`）、标题、草稿状态和标签，按 7.5 的算法算出 `meta`。PR 详情里影响结论的就是这些：状态、H、来源仓库和目标分支单独比，标题、正文、草稿状态和标签合成 `meta` 比；别的字段（比如 `updated_at`、评论数）不比。关联的单和派活单变了，脚本不直接读，靠它们触发的运行（7.1）：这些运行出现在最后复核再列一次的回应里的，按上面的规矩认；还没建、或者列表里还没显示出来的，检查不到；侧栏手动关联的没有事件，也检查不到，所以第 1 步要求 PR 和派活单不再改。
   - **结果**：H 上 gate App（角色表的 `gate_app.app_id`）写的 `review-gate` 是通过，`external_id` 不带 `state`，`pr` 是这个 PR，`base` 是上面读到的目标分支按 7.5 换成的标识，`head` 是 H，`main` 正好 12 个字符、等于 M 的前 12 位（7.5；可信副本、运行的 `head_sha`、列运行和最后复核都用完整的 M），`read` 不早于 S，`meta` 等于上面算出的：不等就“不能合并：结果算完以后 PR 的标题、正文、草稿状态或标签改过”（比如风险标签从普通改成了高，结果还是按普通算的）。这个 head 上 gate App 的结果有几个（先列 suite、再列 suite 里的检查，`filter=all`），内容都要一样。
   - **写结果的运行**：`external_id` 里的 `run` 是 R、`attempt` 是 1；或者 `run` 是上面列到的、job 晚于 S 开始而且成功跑完了重算的运行，`attempt` 等于列表里它的 `run_attempt`（它可能比 R 建得早，也可能在 R 建以前被 Re-run 过）。7.3 末尾写了：一次运行成功，本仓库分支开的打开着的 PR，head 上就没有它以前留下的通过。
   - **PR 列表**：列打开着的 PR（含 fork 来的，读到最后一页）。这个 PR 要正好出现一次，head SHA、来源仓库、目标分支、标题、草稿状态和标签（按名字的集合比，不看顺序）都和上面单独读的一样（正文不在这里比，最后复核按 `meta` 比）；没有（关了）、不止一次或者对不上，“不能合并：核对的时候 PR 还在变”。别的 PR 的 head 都不是 H，有就“不能合并”，列出那些 PR。列表里的 `base.sha` 不比：GitHub 文档没写打开着的 PR 的 `base.sha` 什么时候跟着 `main` 更新，它停在旧提交上时，比它会让核对一直过不了；`main` 变没变，由最后复核重读 `main` 认。
   - 摘要里列了原稿例外的，逐条打印出来，供作者和审阅方核对过的比对。
   - **最后复核**：上面都读完以后，按顺序再读一遍：
     - R 和写结果的运行（`GET /actions/runs/{编号}`；写结果的就是 R，只读一次）：`run_attempt`、`status`、`conclusion` 和 `updated_at` 都要和列表里的一样。`run_attempt` 变大了，“不能合并：有人用了 Re-run”；别的不一样，“不能合并：核对的时候运行还在变”。
     - 按同样的条件再列一次运行（逐页读完，`total_count` 的规矩和上面一样），先按第一次列的规矩认字段：要正好有一个 R，写结果的运行不是 R 的也要正好有一个，没有或者不止一个是读失败；有运行缺 `run_attempt`（R 也算；不是正整数的也算缺），或者 `run_attempt` 大于 1 却缺 `run_started_at`，也是读失败；这几种都以 1 退出，不当成又有运行。再和第一次列的比：运行的集合一样，每个运行的 `run_attempt`、`status`、`conclusion` 和 `updated_at` 都一样。R 和写结果的运行按上一条认，上一条直接读的没变、再列时才变了的也一样（TDD M-46）；别的运行多了、少了或者变了（比如核对途中有人 Re-run 了一个早先的运行，或者新建的运行失败了），“等一下：核对的时候又有运行”，以 2 退出：再跑一次脚本，按那时的状态从头核对，用不着重新手动运行。
     - `main`（`GET /branches/main`）：要还是 M，不是就“不能合并：核对的时候 `main` 更新了”。规则集是 Active、没有绕过的时候，`main` 不能强推也不能删（第 6 节的 `non_fast_forward` 和 `deletion`），只会往前走，所以两次直接读到的都是 M，就没观察到 `main` 变过；这靠的是规则集一直有效，GitHub 没有保证几次请求之间是一致的。
     - 这个 PR（`GET /pulls/{n}`）：要还是打开着的、不是草稿，head SHA、来源仓库、目标分支和 `meta` 都没变，不然“不能合并：核对的时候 PR 还在变”。

     这些读不是同一时刻的快照，每一项只代表读它的那一刻。核对途中出现在回应里、又是上面规定要比的字段的变化，都拦得住（PR 列表里的正文不比，正文按 `meta` 比）；两次读之间改了又改回去的、某一项读完以后才改的（最后复核不重读 head 上的结果和 job：它们是运行写的，写它们的运行会让再列一次对不上），以及最后一次列运行以后才建、才被 Re-run、或者列表里还没显示出来的运行，检查不到。最后复核以后、点下合并以前的变化，和第 4 步说的空档一样，也检查不到。

   全部满足，输出“可以合并”，以 0 退出。有运行没跑完，或者最后复核时又有运行，输出“等一下”，以 2 退出：等它们跑完再跑一次脚本，不用重新手动运行；等了 30 分钟还是“等一下”，按第 5 步最后一条交给 Owner。其余输出“不能合并”和原因，以 1 退出。任何一个请求报错、分页读不全，都是“不能合并：读失败”，不当成没有别的运行、没有别的 PR；碰上限流也是读失败，不等，打印什么时候再跑：有 `retry-after` 的，是这个回应的 `Date` 加上它；`x-ratelimit-remaining` 是 0 的，是 `x-ratelimit-reset`；两个都有，取晚的那个；都没有的次级限流（API 第 2 节的表认出来的），打印“至少过 60 秒再跑；再碰上，依次过 120、240、480 秒”（脚本不存状态，第几次由作者数）。
4. **合并**：输出“可以合并”以后马上合并。合并提交的标题照 `CONTRIBUTING.md` 的格式写，正文写一两句说明，或者用合并框里预填的 PR 标题；标题和正文里都不写关闭关键字，检查看不到这一条提交。从脚本读完到点下合并之间的改动检查不到，这一段空档接受。合并以后看一眼关掉了哪些单：只该是 PR 正文和侧栏关联的那几张，多关了的马上重开，在 PR 上写一条说明。
5. **不能合并时**：
   - 原因是审阅条件（批准不够、有人要求修改、风险标签不对、PR 标题或提交信息里有关闭关键字……）：按原因处理，处理完从第 1 步再来。
   - 核对脚本不在可信副本里：按第 5 节建好副本，从副本里再跑第 3 步。
   - 核对脚本不是 `main` 现在的版本：按第 5 节更新可信副本，再跑第 3 步。`main` 变了，结果一般也过期了，那就按下一条回到第 2 步。
   - 原因是结果过期或者认不准（`main` 变了，核对的时候 `main` 更新了，结果不是这个 PR 的，写结果的运行不对，这次运行以后有运行没成功，认不出运行的先后，有人用了 Re-run，核对的时候运行还在变，几个结果不一样）：回到第 2 步；`main` 变了的，先按第 5 节更新可信副本。
   - PR 不是打开着的、还是草稿，核对的时候 PR 还在变（换了 head，改了目标分支、标题、正文、草稿状态或标签，关了），或者结果算完以后 PR 的标题、正文、草稿状态或标签改过：第 1 步的前提不满足，等 PR 不再变（草稿先改成可审阅），从第 1 步再来；审阅条件跟着变了的（比如改成了 `风险:高`，要两个批准），先满足它。
   - 核对脚本自己读失败（包括碰上限流）：不用重新手动运行，过一会儿再跑第 3 步的脚本；碰上限流的，过了脚本打印的恢复时间再跑。这不算进第 2 步的三次；一直读失败，按最后一条交给 Owner。
   - 手动运行成功了，这个 PR 的结果却是“没算到”（R 开始时额度连它都不够）：等 R 的摘要里写的恢复时间过了，回到第 2 步。
   - 手动运行失败：看运行的摘要。原因是 `main` 已更新（7.3 第 1 步），回到第 2 步；原因是额度不够（开头 REST 不够，`GITHUB_TOKEN` 的 REST 真用完了，gate App 的额度不够列完或者用完了，或者第 7 步写不完），等摘要里写的恢复时间过了，回到第 2 步；原因是容量异常的 head 上还有通过没改完（7.3 第 6 步），按那里的恢复处理，恢复以前不合并任何 PR；别的原因（包括次级限流碰上四次或者等不过来），不合并。
   - 手动运行排队时被后来的运行顶掉（结论是 `cancelled`，运行页写着同组有更新的运行在等）：回到第 2 步。
   - 手动运行因为别的原因被取消、超时：不合并。
   - 第 2 步一共做了三次（第一次也算），还没得到“可以合并”：不合并。
   - 运行太多、核对不了：不合并。
   - 不合并的，在 PR 上写一条说明交给 Owner。Owner 在 Actions 页查同一个组里是哪个运行在占着、额度还剩多少、是什么在不停地触发，处理完再手动运行。

这一节由作者执行，GitHub 不强制。

## 8. 设置比对脚本

`tools/github/check_settings.py` 只发 GET 请求。用到真实凭据的时候（正式验收，或者给了令牌），只从可信副本跑，启动前按第 5 节核对、照那样启动：读绕过名单要对规则集有写权限，它碰到的凭据可能比合并前核对用的高。连 GitHub 跑的时候（单元测试不连网，不做这一查），脚本启动后自己再查一遍，和第 5 节的兜底一样（7.7 的不 fetch，是和 `GET /branches/main` 比）：先按第 5 节“认副本”的四行认所在的目录，再 `git fetch origin main`，确认所在副本没有改了的、未跟踪的和被忽略的文件，HEAD 是 `origin/main` 现在的提交；不满足就以 1 退出，不发 GitHub 的请求、不比对。

- **凭据**：令牌只从 `--token-env <变量名>` 指定的环境变量读，不读 `GITHUB_TOKEN`、`GH_TOKEN`，不调用 `gh`；不给就不带 `Authorization`。云端会话里不用给：会话发往 GitHub 的请求，由会话的代理带上 Owner 连接 GitHub 时授权的凭据，代理不放行写规则集。所以在云端会话里，只要连 GitHub 就是用了真实凭据，也只从可信副本跑。Owner 本机上要读绕过名单时，Owner 建一个 fine-grained 令牌：只给本仓库，权限先只给 Administration 只读，E-2 实测读不到 `bypass_actors` 才改成读写，1 天到期，跑完马上在令牌设置里删掉。任何时候都不打印令牌；报错只写接口路径、状态码和 GitHub 的错误信息，不写请求头。连不上 GitHub（代理不通、超时）、`5xx`、碰上限流，相关的项目报“读失败”，算无法验证，过一会儿再跑。
- **配置从哪里读**：默认读可信副本里的 `.github/rulesets/main.json`、`.github/labels.yml` 和 `.github/review-roles.yml`。要在合并以前比对 PR 里改过的配置（比如启用第二步那张单，第 6 节），用 `--config-dir <目录>` 指定一个放着这几个文件的目录，按 PR 的 head 导出来（`git -C <工作区> archive <head 的 SHA> .github | tar -x -C <目录>`，再给 `--config-dir <目录>/.github`），脚本照样从可信副本跑。这几个文件只当数据读：只读普通文件，是符号链接就报错；JSON 用 `json` 解析；YAML 只认映射、列表、字符串、整数、布尔值和 null，碰上锚点、别名、标签（比如 `!!python/object`）或者别的写法，报“配置读不了”。目录里别的文件一概不读，更不导入、不执行。
- **开发时**：设置单第一次引入这个脚本，以后改它或者改它导入的模块的 PR，都只跑单元测试：GitHub 的回应用录好的、去掉了敏感信息的 JSON（TDD 第 3 节），不连 GitHub，不碰真实凭据。PR 分支和干活的工作区里的版本，不用真实凭据跑。设置单合并以后，Owner 从 `main` 的 `.github/rulesets/main.json` 导入规则集（第 6 节），再从可信副本跑正式验收。

- **规则集**：找到名为“main 保护”的规则集，只比仓库文件里写了的字段。去掉 `id`、`node_id`、`source`、`source_type`、`created_at`、`updated_at`、`_links` 和 `current_user_can_bypass`；GitHub 自动补上、文件里没写的参数不比；`rules` 按 `type`、必过检查按 `context` 排好序再比。GitHub 上多出来的规则类型要报。第二步以后，`review-gate` 的 `integration_id` 要等于 gate App 的 App ID。
- **绕过名单**：GitHub 只把 `bypass_actors` 返回给对规则集有写权限的令牌。回应里没有这个字段时，报“无法验证绕过名单”，不当成空的。核对过没有，以这次回应里有没有这个字段为准，不按凭据是谁的认定：云端会话的代理带上的虽然是 Owner 授权的凭据，这份凭据本身的权限也可能不够。
- **角色表里的编号**：填了的 `app_id`、`gate_app.app_id` 要等于 `GET /apps/{slug}` 的 `id`。四个 App 都不公开，这个接口用脚本的令牌能不能读到，在设置单上实测（TDD E-2）；读不到（`403` 或 `404`）就报“无法验证 App ID”，不当成一致，也不当成不一致。不靠这个接口的核对另有两处：角色 App 的 `app_id` 由 `submit_review.py --check` 用各自的 JWT 读 `GET /app` 核对（第 5 节），gate App 的由审阅位检查每次运行开头核对（7.3 第 1 步）。`bot_id` 要等于 `GET /users/{slug}[bot]` 的 `id`，而且 `type` 是 `Bot`；读不到同样报无法验证。`owner.id` 要等于 `GET /users/kurin0u0` 的 `id`，`type` 是 `User`。登记了 App 的角色（`app` 不是 null），`app_id` 或 `bot_id` 还是 null，报差异“<后缀> 缺 `app_id`”或“缺 `bot_id`”；`gate_app.app_id`、`owner.id` 是 null 也报。`app` 是 null 的（还没登记的 Grok、DeepSeek）不报。
- **标签**：`.github/labels.yml` 里的每个标签都要存在，颜色和说明一致。
- **仓库设置**：`delete_branch_on_merge` 为 true，`allow_merge_commit` 为 true；`merge_commit_title` 是 `MERGE_MESSAGE`，`merge_commit_message` 是 `PR_TITLE`：合并框里预填的合并提交正文是 PR 标题，审阅位检查查过它没有关闭关键字（7.4 第 2 步）。
- **里程碑**：打开着的逐个列出，带上下面打开和关闭的单数，只做提示。
- **范围**：`--scope rules` 只比规则集、绕过名单、标签和仓库设置；`--scope ids` 只核对角色表里的编号；默认 `--scope all`，两样都比。里程碑只做提示，哪个范围都不影响退出码。
- **退出码**：有差异，或者配置读不了，以 1 退出；没有差异、但有项目无法验证（包括读失败），以 2 退出；都一致以 0 退出。差异和无法验证的项目都逐条列出来，有差异时照样列出无法验证的。
- **验收怎么用**（AC-4、AC-6，TDD E-2）：都从可信副本跑，配置用副本里的，不给 `--config-dir`。规则集第一步跑 `--scope rules`，要以 0 退出；绕过名单无法验证（回应里没有 `bypass_actors`）也不算通过，按上面“凭据”一条换一个读得到它的再跑。`--scope ids` 以 0 退出，或者只因为私有 App 的 App ID、机器人账号读不到而以 2 退出：这时 App ID 以 `submit_review.py --check`（角色 App，第 5 节）和审阅位检查开头的核对（gate App，7.3 第 1 步）为准；机器人账号的编号逐个角色看它自己提交的 Review 的作者记录，REST 的 `user.type`、`user.id`、`user.login` 和 GraphQL 的 `__typename`、`databaseId`、`login` 都要和角色表对上：neon 的在 9.1 录（TDD E-1），opus 和 astra 的在 9.3 录（E-5）。这些记录要在 `bot_id` 填进 `main` 的角色表以后、从没有 Review 的探针 PR 开始录；要做 9.0 的，9.0 用来登记的那条 Review 不算。哪个登记了的角色还没有自己的记录，AC-4 就还没通过，不拿别的角色的记录顶。设置单上读不到的机器人账号，`bot_id` 留着 null，这时 `--scope ids` 报“缺 `bot_id`”、以 1 退出，AC-4 待验收：不放宽，不拿 `app_id`、安装编号或者名字顶，先按 9.0 登记，登记单合并以后再跑。`owner.id` 没有别的核对，读不到就不算通过。

## 9. 实测 App 的批准算不算数

第二步上线前在探针分支上试，不碰 `main`。分四次做，前一次的结果决定后一次怎么配；有机器人账号读不到的，先按 9.0 登记。哪一次中途停下，都按 9.5 收尾。探针 PR 的目标分支不是 `main`，GitHub 不会给它建关闭关联，所以和派活单有关的用例（TDD E-13、E-18）放到 `main` 上第一张关联了派活单的真实 PR 上测。

每个探针 PR 开始前记下：base 和 head 的 SHA、改动的路径、每条提交的角色、有效的 Review、风险标签，以及临时规则集 T 当时生效的规则（`GET /repos/kurin0u0/Large-Lunch-Model/rules/branches/<base 分支>`）。占位提交都由 Claude 写（`-opus`），只新增 `docs/probe/` 下的一个文件，不碰 `high_risk_paths` 和 `draft_paths`，neon、astra 都能审。

### 9.0 先登记机器人账号的编号（有机器人账号读不到时才做）

设置单只填得上读得到的机器人账号的编号（第 3 节）。`GET /users/<app>[bot]` 读不到的角色，`bot_id` 留着 null，它的 Review 在审阅位检查和看板同步里都不算，依赖它批准的探针做不了，所以在 9.1 以前先登记（App 建好、Review 脚本单合并以后）：

1. Claude 从 `main` 推出 `probe/identity-base-opus`，再从它推出 `probe/identity-head-opus`，加一条占位提交，开一个从 head 合到 base 的 PR（P0），打上 `风险:普通`。不导入临时规则集，P0 不合并。
2. Owner 本机上的 Claude 对每个缺 `bot_id` 的角色，先跑一次 `submit_review.py --role <后缀> --check`，再用这个角色的 App 在 P0 上提交一条 Review：第一行是 `审阅结论：需修改（CR）`，正文写明“只用来登记机器人账号的编号，不是审阅结论”，最后一行照第 5 节署名（以 `— ` 开头，带 `（-<后缀>）`），不然脚本会拒绝。
3. 录下每条 Review 在 REST 里的 `user`（`login`、`id`、`type`）和 GraphQL 里的 `author`（`__typename`、`login`、`databaseId`），记进 TDD E-21：`type` 和 `__typename` 是 `Bot`，REST 的 `id` 等于 GraphQL 的 `databaseId`，`login` 分别是 `<app>[bot]` 和 `<app>`。对不上就停在这里，另开单查。
4. 关掉 P0，删掉这两个分支。
5. Claude 开登记单（`风险:高`，只改 `.github/review-roles.yml`），把录到的编号填进去，PR 正文附上第 3 步录到的回应，审阅方对照着核对。合并以后从可信副本跑 `check_settings.py --scope ids`：不再报“缺 `bot_id`”；还读不到的，只因为“无法验证”以 2 退出。
6. 然后再做 9.1。9.0 的 Review 只用来登记，不算第 8 节说的独立记录：独立记录是登记以后，在 9.1（neon，E-1）和 9.3（opus、astra，E-5）里从没有 Review 的探针 PR 开始重新录的。

三个机器人账号都读得到，跳过 9.0，在 TDD E-21 里写明跳过了。

### 9.1 第一次：批准算不算数（App 建好、Review 脚本单合并以后）

要做 9.0 的，等登记单合并以后再开始。

1. Claude 从 `main` 推出 `probe/approval-base-opus`，再从它推出 `probe/approval-head-opus`，在后者加一条占位提交。然后 Owner 导入临时规则集 T，`ref_name.include` 写 `refs/heads/probe/approval-base-opus`，只要求走 PR、1 个批准。
2. Claude 开一个从 head 合到 base 的 PR（P1），打上 `风险:普通`。
3. 开始前，Owner 本机上的 Claude 跑一次 `submit_review.py --role neon --check`，把 App 申请的权限和安装实际的权限记进 TDD E-1。neon 的 App 保持 Contents 只读，用 `submit_review.py --role neon` 提交一条批准。
4. 不算数时，Owner 把 neon 的 Contents 改成读写，在安装页接受新的权限，再跑一次 `--check` 记下；Owner 在网页上撤销（**Dismiss review**）上一条批准，neon 再提交一条。从这里到第 6 步定下权限以前，中途停下就按 9.5 第 1 步把 neon 改回只读。
5. 每次提交以后轮询 `GET /repos/kurin0u0/Large-Lunch-Model/pulls/{n}`，直到 `mergeable_state` 不是 `unknown`，最多等 2 分钟，超时就重试一次。同时记下：Review 的作者和状态、合并框里的审阅状态（相当于 GraphQL 的 `reviewDecision`）、App 当时的安装权限、`GET /repos/kurin0u0/Large-Lunch-Model/rules/branches/probe/approval-base-opus` 返回的规则，以及 Owner 在网页合并框里看到的阻塞原因。`mergeable_state` 是好几项条件合起来的结果，所以以合并框里是否还提示缺批准为准。另外录下这条 Review 在 REST 里的 `user`（`login`、`id`、`type`）和 GraphQL 里的 `author`（`__typename`、`login`、`databaseId`），核对第 3 节的认法和角色表里的 `bot_id`：这是 neon 的机器人账号编号的独立记录（第 8 节），opus 和 astra 的在 9.3 的 E-5 里录。
6. 按下表定权限和第二步走哪种情况，然后关掉 P1，不合并。要三个 App 都留读写的，TDD E-1 里要有两次的实测记录（只读不算、读写算），而且 Owner 在 PR 或 TDD 里确认过，才改另外两个；改完三个都跑一次 `--check`，读回来的权限和表里一致。

| 结果 | 三个角色 App 的 Contents | 正式提交 Review 的令牌 | 第二步 |
| --- | --- | --- | --- |
| 只读就算数 | 只读 | 限定本仓库，只带 Pull requests 写 | 情况 A |
| 只读不算，读写算 | 三个都改成读写，依据记进 TDD | 同上 | 情况 A |
| 读写也不算 | neon 改回只读 | 同上 | 情况 B |

正式提交的令牌不加 Contents 写：情况 B 下 `review-gate` 照样核对批准，为了让原生的批准计数，给每个审阅令牌写代码的权限不值得。

### 9.2 第二次：绑定检查的来源（审阅位检查单合并以后）

这一次只测来源：T 上除了走 PR 和 `review-gate`，不放别的条件，免得分不清是什么挡住了合并。base 和 head 都从已经带着审阅位检查的 `main` 重新推，不用 9.1 的分支：那时的 `main` 还没有审阅位检查单，拿它当 base，PR 的改动会带上这张单的提交，既碰到 `high_risk_paths`，又让 neon 算写过代码。

1. Claude 从现在的 `main` 推出 `probe/gate-base-opus`，在上面加一个探针工作流 `.github/workflows/probe-same-name-opus.yml`：只在推到 `probe/gate-head-opus` 时运行（`push`），job 名叫 `review-gate`，直接成功，用来在 head 提交上造一个 GitHub Actions 报的同名检查。不用 `pull_request` 触发：那样的运行一般挂在测试合并提交上，和 gate App 写的 head 不是同一个提交，比不出是哪个来源起的作用。这个工作流在 base 上，不在 PR 的改动里。再从 base 推出 `probe/gate-head-opus`，加一条占位提交。
2. Owner 把 T 的 `ref_name.include` 改成 `refs/heads/probe/gate-base-opus`，规则只留走 PR，批准数为 0，不要求对话解决，没有必过检查。
3. Claude 开 P2（head 合到 base），打上 `风险:普通`。**先确认前提**：读 `GET /repos/kurin0u0/Large-Lunch-Model/commits/<head>/check-runs?check_name=review-gate`（探针的 head 是刚推的提交，check suite 远不到 1,000 个，这里可以直接按提交列，两个 App 的一次读到；正式的审阅位检查和核对脚本按 check suite 列，见 API 第 2 节），记下两个检查各自的 `head_sha`、App ID、check run 编号和结论，以及 PR 的 head SHA 和测试合并提交（`merge_commit_sha`）。两个检查的 `head_sha` 都要等于 PR 的 head，GitHub Actions 报的是成功，gate App 报的是不过（还没有批准）。不满足就停在这里，记为“无法判定”，不算通过，第二步不上，按 9.5 收尾，另开单查。满足的话，neon 批准 P2，等 gate App 的变成通过。
4. 七天内，Owner 编辑 T：把 `review-gate` 加进必过检查，在来源里选 `large-lunch-gate`。记下：gate App 的安装权限，那次成功的 check run（编号、结论、完成时间），来源列表里有没有 `large-lunch-gate`，用 `GET /repos/kurin0u0/Large-Lunch-Model/rulesets/{id}` 读回来的 `integration_id`。选不到，或者 `integration_id` 不是 gate App 的 App ID：停在这里，第二步不上，T 改回第 2 步的样子，结果记进 TDD，另开单查。
5. 按 TDD E-12 的表做三组对照。每组开始前再读一遍 check run，确认两个检查（或者只剩的那一个）挂在当前 head 上；每组记下两个检查的 App ID、`head_sha`、check run 编号和结论，合并框里列出的检查各挂在哪个提交上，以及合并框里的提示：
   - gate App 通过、同名检查成功：应当放行（不合并）。
   - Owner 在网页上撤销 neon 的批准，等 gate App 的变成不过，同名检查仍是成功：应当挡住。这里不用“要求修改”，免得多出一个审阅状态。neon 再批准，等 gate App 的变回通过。
   - Owner 在 Actions 页停用 `review-gate` 工作流，Claude 再推一条占位提交。新的 head 上应当只有同名检查（成功），先读一遍 check run，确认没有 gate App 的，再看合并框：应当挡住。然后用 Owner 的令牌给这个 head 报一个叫 `review-gate` 的成功 commit status，单独记下这时的结果：仍应挡住。最后启用工作流、手动运行一次。

   任何一组和预期不符，或者前提确认不了：停在这里，第二步不上，按 9.5 收尾，结果记进 TDD，另开单查。
6. 关掉 P2，不合并。

### 9.3 第三次：审阅位检查和对话（9.2 成功以后）

1. Owner 把 T 改成第二步对应情况里和审阅有关的配置：情况 A 要求 1 个批准、新提交时旧批准作废；情况 B 批准数为 0。两种都要求对话解决、`review-gate` 必过且来源是 `large-lunch-gate`。不加 CI 六项：`ci.yml` 只在目标是 `main` 的 PR 和推到 `main` 时跑，探针 PR 上没有这六项，加了就一直挡着，分不清是什么挡住了合并。正式规则集里 CI 六项和 `review-gate` 能不能一起满足，由 E-3 在第一张真实 PR 上验证。
2. Claude 从 `probe/gate-base-opus` 推出新的 head，加一条占位提交，开 P3，打上 `风险:普通`，没有 Review。从这里开始，按 TDD E-5、E-6、E-7、E-11 的顺序试；每一项开始前记下有效的 Review 和当前的 head。换风险标签用一次请求整个替换（`PUT /repos/kurin0u0/Large-Lunch-Model/issues/{n}/labels`），PR 上始终只有一个风险标签。E-5 里 opus、astra 第一次批准以后，录下这两条 Review 在 REST 里的 `user`（`login`、`id`、`type`）和 GraphQL 里的 `author`（`__typename`、`login`、`databaseId`），和角色表的 `bot_id` 核对：这是这两个角色的独立记录（第 8 节，AC-4）。E-6 以后、E-7 以前，neon 和 astra 对新的 head 重新批准，等 `review-gate` 变成通过：E-7 开始时，除了那条没解决的对话，别的条件都满足。
3. E-9、E-14 各开一个探针 PR（P4、P5），也从 `probe/gate-base-opus` 推出：P4 改 `review_gate.py`，让它不管什么情况都判通过，打 `风险:高`，不提交任何 Review，也不留行内意见；P5 改 `pr-events-relay.yml`。两个都碰 `high_risk_paths`，不和 P3 混在一起。
4. 情况 B 下对话要求不生效（有没解决的对话也能合）：第二步不上，保留第一步，另开单让 `review-gate` 用 GraphQL 的 `reviewThreads` 查没解决的对话，上线后再试一次。

### 9.4 第四次：旧结果和被占用的并发组（9.3 以后）

这时第二步还没上，`main` 的合并不认 `review-gate`，探针干扰到真实 PR 的检查也不要紧。T 保持 9.3 的配置；情况 A 下没有原生批准也会挡住合并，所以这一次看合并框里 `review-gate` 这一项满足没有，不看整体能不能合。

1. **关闭的 PR 留下的通过被作废**（TDD E-15）：E-11 以后把 P3 补到通过，再关掉 P3（工作流照常启用），等这次运行结束：head 上的 `review-gate` 改成不过，写着“PR #… 已关闭，这个结果作废”，`external_id` 带 `state=void`。用同一个 head 分支开 P6，打上 `风险:普通`：合并框里 `review-gate` 一开始就不满足；neon 批准，等它变成通过。
2. **新 PR 第一次算完以前的空档**（E-15）：Owner 停用 `review-gate` 工作流；关掉 P6，马上用同一个 head 分支开 P7，打上 `风险:高`，不提交 Review。记下合并框里 `review-gate` 这一项这时认不认 P6 留下的通过（检查挂在提交上，预计会认）。然后启用工作流、手动运行一次：head 上的结果改成 P7 的不过，`external_id` 里是 P7 的编号，这一项不再满足。
3. **并发组被占用**（E-16）：这一步和下一步都不开 PR，免得 PR 的事件经 relay 叫醒额外的运行。Claude 从 `main` 推出 `probe/holder-opus`，加一个探针工作流 `.github/workflows/probe-holder-opus.yml`：只在推到这个分支时运行（`push`），`concurrency` 的组名写 `Review-Gate`（大小写不同），`cancel-in-progress: false`，跑 5 分钟再结束。避开定时任务前后几分钟（每小时的 7 分和 37 分）。全程记下每个 `review-gate` 运行的编号、触发事件、发起（点下手动运行）、创建、开始、取消和结束的时间、结论（包括 `cancelled`），以及每个运行的 `updated_at` 和它的 job（`status`、`conclusion`、`created_at`、`started_at`、`completed_at`、`runner_id`、`steps`，以及有没有 `run_attempt` 字段）：合并前核对靠这些认“排队时被顶掉”和运行的先后（7.7 第 3 步）。每个运行在运行详情和运行列表里各录一次 `path`、`workflow_id`、`head_branch`、`head_sha`、`event` 和 `run_attempt`：合并前核对按它们认 R（7.7 第 3 步），`path` 带不带 `@` 和 ref，以这里录到的为准。跑完的运行隔 5 分钟再读一次详情，录下 `updated_at` 会不会自己变：最后复核要比它（7.7 第 3 步），会变的话先改最后复核比的字段，再上第二步。每组开始前先确认占组的探针已经在跑、目标运行已经在排队或者在跑。这期间混进来别的 `review-gate` 运行（定时任务、真实 PR 经 relay 叫醒的、`issues` 事件、别人的手动运行），或者要取消的运行在取消请求到之前已经结束，这一组记为“无法判定”，重做。
   - **排队的被替换**：占组的探针跑着的时候，手动运行两次 `review-gate`。预计第一次进来排队，第二次进来时第一次被取消。
   - **正在跑的被取消**：等占组的探针结束，手动运行一次 `review-gate`，趁它在跑，把探针工作流改成 `cancel-in-progress: true` 推上去，记下正在跑的 `review-gate` 有没有被取消。
   - 核对这期间没有写出错误的结果；之后手动运行一次能恢复。
4. **被跳过的运行**（E-17）：先把占组的探针改回 `cancel-in-progress: false` 推上去，等它跑起来。Claude 再从 `main` 推出 `probe/same-name-opus`，加一个和 relay 同名（`name:` 一样）、路径不同的工作流，只在推到这个分支时运行（`push`），直接成功。占组的探针跑着、有一次手动运行的 `review-gate` 在排队时，推一次 `probe/same-name-opus`：同名工作流跑完会叫醒 `main` 上的 `review-gate`，它应当被 `if` 跳过（`workflow_run.path` 不是 relay）。录下叫醒它的那个运行在 REST 里的 `path`（`workflow_run` 事件带的就是这个运行对象），再找一次真实 PR 的 relay 运行，同样录下它的 `path`：7.1 的 `if` 按录到的写法核对。记下排队的那次有没有被顶掉，以及被跳过的那个 job 和它所在运行的 `status`、`conclusion`（合并前核对把跳过当成不影响结论，7.7 第 3 步）。两个探针各在自己的分支上、只接 `push`，正常的 relay 不会混进来；混进来别的运行，同样记为“无法判定”，重做。最后对这期间跑完的一次手动运行点一次 **Re-run**，录下 Re-run 前后的 `created_at`、`run_started_at`、`run_attempt` 和 `path`，两次执行各自的 job（`GET /actions/runs/{编号}/attempts/{n}/jobs`，n 是 1 和 2）和它们的时间，以及 Re-run 以后按 `filter=latest` 读到的是哪一次的 job：`created_at` 不变，排队超过 6 小时那一条（7.3 第 1 步）也管得住很久以前的运行被 Re-run；变了，它就落在合并前核对列的窗口里，按 Re-run 拦下（7.7 第 3 步）。两种都不会让旧运行在合并前核对看不到的地方写出结果。
5. 记下结果，按 9.5 收尾。

### 9.5 收尾

正常做完、中途停下（某一步和预期不符），或者探针出了意外（比如 Owner 那边断了），都按这个顺序收尾，先恢复真实 PR 用得着的东西。做到哪一步就收哪一步：还不存在的东西（比如只做了 9.1 时，审阅位检查单还没合并，没有 `review-gate`；T 还没导入），跳过对应的步骤，在 TDD 里写明跳过了。

1. **角色 App 的权限**：9.1 改过 neon 的 Contents，而且第 6 步还没按决策表定下来（或者定下来是改回只读），Owner 把它改回只读；定下来三个都留读写的，确认三个都改好了。然后 Owner 本机上的 Claude 对三个角色各跑一次 `submit_review.py --check`，读回来的权限要和决策表定的一致（没定下来的就是只读），记进 TDD E-1。改不回去（比如 Owner 那边断了），记下来，AC-5 不算完成，下次先接着改。
2. 确认 `review-gate` 工作流是启用的（9.2 第 5 步和 9.4 第 2 步停用过）。
3. 取消还在跑或者在排队的探针运行，确认 `review-gate` 的组里没有探针占着。
4. 关掉探针 PR，删掉已经推了的探针分支：`probe/identity-*`、`probe/approval-*`、`probe/gate-*`、`probe/holder-opus`、`probe/same-name-opus`；探针工作流跟着分支一起删掉。
5. 用 `GET /repos/kurin0u0/Large-Lunch-Model/rulesets/{id}` 存一份临时规则集 T 最后的配置，再删掉 T。
6. 对 `main` 手动运行一次 `review-gate`，确认它成功跑完，真实 PR 的结果都更新了。
7. 把 E-1、E-5 到 E-7、E-9、E-11、E-12、E-14 到 E-17、E-19、E-21 的结果、9.2 的绑定记录和 T 的配置写进 [TDD](tdd-opus.md)。中途停下的，写明停在哪一步、为什么，没做的记为“未执行”。
8. 从可信副本跑 `check_settings.py --scope rules`，要以 0 退出（只因为读不到绕过名单以 2 退出的，按第 8 节“凭据”一条换一个读得到的再跑）。探针不改仓库设置和“main 保护”（E-19 只看合并框，不改合并提交的设置），这一步确认没被动过；报了差异，先照仓库里的配置改回来再算收尾完成，赶在下一次真实合并以前。

## 10. 切换与回退

| 项目 | 情况 A：App 的批准算数 | 情况 B：不算数 |
| --- | --- | --- |
| 规则集要求的批准数 | 1 | 0 |
| 角色 App 的 Contents | 按 9.1 的决策表，只读或读写 | 只读 |
| 当前 head 上的批准、写过代码的不算、高风险要两人 | `review-gate` | `review-gate` |
| 新提交以后旧批准作废 | 规则集；`review-gate` 也只认当前 head | `review-gate` 只认当前 head |
| 对话都要解决 | 规则集 | 规则集（9.3 实测在批准数为 0 时也生效；不生效就不上第二步） |
| 检查的来源 | 规则集只认 `large-lunch-gate`（9.2） | 同左 |
| 合并前对 `main` 手动重算一次，用核对脚本确认结果 | 作者（7.7） | 作者（7.7） |
| 过渡期什么时候结束 | 规则集按 A 改好，9.2 到 9.4 通过 | 规则集按 B 改好，9.2 到 9.4 通过 |

- 第二步上线前，App 的 Review 和过渡期的评论写法都算（[Spec 第 5 节](spec-opus.md#5-切换办法)）。
- 第二步上线那天：按情况改 `main.json`，Owner 在网页上编辑同一个规则集，读回 `integration_id`，跑比对脚本，`CHANGELOG.md` 记一条。然后删掉写着过渡期的几处：流程文档 6.3 第 5 步、`CONTRIBUTING.md` §3、Agent 规则的“推送前检查”、PR 模板的审阅说明、本节点 Spec 第 5 节。
- 回退见第 6 节“第二步出问题”。
