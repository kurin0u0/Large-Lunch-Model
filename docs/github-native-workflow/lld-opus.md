# LLD：用 GitHub 自带功能落地协作流程（Opus）

## 1. 文件清单

| 单 | 负责 | 改什么 |
| --- | --- | --- |
| 契约单（本单） | Claude | 本目录的节点文档；[ADR 0024](../adr/0024-role-github-apps-and-native-review-opus.md)、[ADR 0025](../adr/0025-rulesets-board-and-milestones-opus.md)、[ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)；流程文档第 3、5 节和 6.2、6.3、6.4、第 10、11 节；`CONTRIBUTING.md` §3、§5；`AGENTS.md`；PR 模板；规则文档的“推送前检查”；ADR 0021、0023 加修订说明；文档检查脚本加上新的旧说法，把 PR 模板纳入旧说法检查，并认审阅原文里按仓库根目录写的链接；`README.md`、`docs/README.md`、`CHANGELOG.md`；审阅原文和[处理记录](review-resolution-opus.md) |
| 设置单 | Claude | `.github/review-roles.yml`、`.github/labels.yml`（加 `契约单` 标签）、`.github/board.yml`、`.github/rulesets/main.json`、`tools/github/check_settings.py`；Issue 模板加 `labels`；文档检查脚本加上模板标签检查 |
| Review 脚本单 | Claude | `tools/github/submit_review.py`、和审阅位检查共用的 `tools/github/app_auth.py`，以及测试 |
| 审阅位检查单 | Gemini（顶运维） | `.github/workflows/pr-events-relay.yml`、`.github/workflows/review-gate.yml`、`tools/github/review_gate.py` 和测试 |
| 看板同步单 | Gemini（顶运维） | `.github/workflows/board-sync.yml`、`tools/github/board_sync.py` 和测试；复用 `pr-events-relay.yml` |
| 启用第二步 | Claude 改配置，Owner 在网页上编辑现有规则集 | `.github/rulesets/main.json` 换成第二步的内容（第 6 节） |

Owner 在网页上做的：建 4 个 App（第 2 节）、建两个环境并存好凭据（2.3、4.2）、建看板（4.1）、第一次导入规则集和第二步时编辑它（第 6 节）、探针时改 App 权限和临时规则集（第 9 节）。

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

- 用私钥签 JWT，读 `GET /app`，核对 App 名和申请的权限；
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

- 权限：Checks 读写、Commit statuses 读写、Metadata 只读。Checks 用来写 `review-gate`。Commit statuses 不用来写任何东西：GitHub 文档规定，规则集要把一个 App 选成必过检查的来源，这个 App 的安装必须带 `statuses:write`（[Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)）。运行时换的令牌只要 Checks 写（[API 第 2 节](api-opus.md)）。读 PR、Review 和 Issue 都用 `GITHUB_TOKEN`，所以不要 Pull requests、Contents、Issues 权限。同样只装在本仓库。
- 记下 App 页面上的 **App ID**（规则集用它认检查的来源，第 6 节）和 **Client ID**。
- 它的私钥给 CI 用，不放到 Mac 上：生成后直接粘贴进环境 `review-gate` 的 secret `GATE_APP_PRIVATE_KEY`（2.3），然后删掉下载的文件。丢了就在 App 设置里删掉旧的、再生成一把。

### 2.3 只认 `main` 的环境

带凭据的任务只在下面两个环境里拿得到凭据（[ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)）：

| 环境 | 部署分支 | Secret | Variable |
| --- | --- | --- | --- |
| `review-gate` | 只有 `main` | `GATE_APP_PRIVATE_KEY` | `GATE_APP_CLIENT_ID`、`GATE_APP_ID` |
| `board-sync` | 只有 `main` | `PROJECT_TOKEN`（4.2） | — |

建法：**Settings** → **Environments** → **New environment** → 填名字 → **Deployment branches and tags** 选 **Selected branches and tags** → **Add deployment branch or tag rule** → 填 `main`，只加这一条，不加 tag → 再加 secret 和 variable。不设 **Required reviewers**，否则自动任务会停下来等人批。

- 凭据不放成仓库级的 secret：本仓库分支上的任何工作流都读得到仓库级 secret，PR 改一下工作流就能拿走。环境 secret 只有引用了这个环境、而且运行在 `main` 上的任务才拿得到。
- 环境限制不了是哪个工作流文件引用它：`main` 上的任何工作流都能引用这两个环境。所以改 `.github/workflows/` 的 PR 一律算高风险，要两个人批（第 7 节第 2 步）。

## 3. 角色表

`.github/review-roles.yml` 是审阅位检查和 Review 脚本共用的角色表，不放任何密钥：

```yaml
roles:
  - {suffix: opus, name: Claude, app: large-lunch-opus}
  - {suffix: neon, name: Gemini, app: large-lunch-neon}
  - {suffix: astra, name: ChatGPT, app: large-lunch-astra}
  - {suffix: grok, name: Grok, app: null}          # 登记后填
  - {suffix: deepseek, name: DeepSeek, app: null}  # 登记后填
reviewer_one_order: [neon, deepseek, opus, astra]
reviewer_two_fallback: [opus, astra, deepseek, grok]
gate_app: large-lunch-gate
contract_label: 契约单  # 契约单的派活单打这个标签；方案原稿的例外只在关联了它的 PR 上适用
draft_paths:  # 契约单合入的方案原稿，不算“在这个 PR 里提交过代码”
  - docs/02-design/**/*-proposal-*.md
  - docs/02-design/**/*-feasibility-*.md
high_risk_paths:  # PR 改到这些路径，必须是 风险:高
  - .github/workflows/**
  - .github/review-roles.yml
  - .github/board.yml
  - .github/rulesets/**
  - tools/github/**
```

- App 的机器人账号在 REST 里是 `<app>[bot]`，例如 `large-lunch-neon[bot]`；GraphQL 里不带 `[bot]`。两种写法都按角色表认。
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
  - 只有一个 job，在 job 上设 `concurrency`，固定一组 `board-sync`，`cancel-in-progress: false`：同时只跑一次，后来的排队；排队的只留最新一个，它开始时重新读全部状态，被顶掉的那次不会漏掉什么。
  - job 的 `if` 跳过 `workflow_run.path` 不是 `.github/workflows/pr-events-relay.yml`、或者 `workflow_run.head_repository` 不是本仓库的运行：fork 来的 PR 改得了 relay，不能让它反复触发同步。跳过的 job 不进 `concurrency` 那一组，顶不掉排队中的那次。relay 不转任何数据，这一步只为省运行次数，不是安全边界。
- **读写分开**：读 PR、Review 和 Issue 用 `GITHUB_TOKEN`，权限只给 `contents: read`、`pull-requests: read`、`issues: read`；只有读写看板才用 `PROJECT_TOKEN`。
- **只认自己人**：
  - Issue：作者是 Owner 或协作者（`author_association` 为 OWNER、MEMBER 或 COLLABORATOR）。
  - PR：本仓库分支开的；fork 来的不管。
  - Review：只认角色表里的机器人账号和 Owner 账号；别人提交的“要求修改”不挪卡。
- **每张卡该在哪一列**：

| Issue 现在的状态 | 列 |
| --- | --- |
| 关闭 | 已完成。看板自带的 **Item closed** 也会这样挪；同步任务只在它没挪对时补上。关闭的单不会因为旧的 PR 事件被挪回去 |
| 打开，`类型:需求`，没有里程碑 | 需求池 |
| 打开，`类型:需求`，挂了里程碑（需求定稿、Claude 领取，流程第 3 节） | 方案中 |
| 打开，`类型:派活单` 或 `类型:数据需求`，关联它的打开着的 PR 里有草稿，或者有“还没处理的要求修改” | 开发中 |
| 打开，派活单或数据需求，有关联它的打开着的 PR，而且都不是上一行那种 | 审阅中 |
| 打开，派活单或数据需求，没有关联它的打开着的 PR | 待开发 |

- “关联它的 PR”是 GitHub 认的、合并时会关掉这张单的 PR：正文里写了 `Closes #n` 这类关闭关键字的，和在侧栏 Development 里手动关联的都算（[API 第 3 节](api-opus.md)）。只看本仓库分支开的 PR。
- “还没处理的要求修改”：角色表里的机器人账号和 Owner 账号，每人取自己最新一条 APPROVED、CHANGES_REQUESTED 或 DISMISSED 的 Review；有人的最新一条是 CHANGES_REQUESTED，而且它的 `commit_id` 还是 PR 当前的 head（之后没有新提交）。一个人要求修改、另一个人随后批准，仍算还没处理。
- 几个打开着的 PR 关联同一张单时，有一个在“开发中”，这张单就在“开发中”；否则有一个在“审阅中”，就在“审阅中”。
- 派活单挂里程碑不影响列；需求去掉里程碑回到“需求池”；改了类型标签按新类型算；重开的单按上表重新算。
- 卡还不在看板上就先加进去，加入是幂等的。没有类型标签的 Issue 不加，在摘要里提示。
- 不是自己人开的 Issue 不加；已经在看板上的（过渡期 Auto-add 加进来的），不挪、不删，在摘要里列出来，由 Owner 删。
- 某张单的数据读不全（GraphQL 报错，或者还有下一页），这张单不挪，在摘要里列出来，下一次运行再算。
- 同步失败只在任务里报错，不挡合并：`board-sync` 不是必过检查。
- 看板编号、Status 字段名和六个列名从 `main` 上的 `.github/board.yml` 读，列名在看板上找不到就报错、不改任何卡。
- 同步上线前，看板只自动处理新开、关闭和重开，中间几列由 Owner 在网页上拖，或者暂时以 Issue 和 PR 的状态为准。

## 5. 提交 Review 的脚本

```text
python3 tools/github/submit_review.py --role <后缀> --pr <号> --expected-head <审阅时的完整 SHA> --body-file <文件> [--comments-file <文件>] [--dry-run]
python3 tools/github/submit_review.py --role <后缀> --check
```

- 只用标准库，加系统的 `openssl` 签名。有 `/opt/homebrew/bin/openssl` 时优先用它，否则用 PATH 里的。
- **只从干净的 `main` 副本运行**：脚本先 `git fetch origin main`，再确认 `git rev-parse HEAD` 和 `git rev-parse origin/main` 是同一个提交（落后于 `origin/main` 也不行），`git status --porcelain --untracked-files=all` 没有任何输出（未跟踪的文件也不行，免得同目录里多出来的模块被导入）。不满足就拒绝。不用正在审阅的 PR 分支里的脚本去碰私钥。
- 读 `~/.config/large-lunch-model/github-apps/<后缀>.pem` 和 `<后缀>.json`。目录权限宽于 700 或文件宽于 600 时拒绝运行。
- 事件由正文第一行决定：`审阅结论：批准` 对应 APPROVE，`审阅结论：需修改（CR）` 对应 REQUEST_CHANGES，别的第一行一律拒绝。最后一个非空行要以 `— ` 开头，并带 `（-<后缀>）`。
- 正文超过 GitHub 的 65,536 字符上限时拒绝，提示把原文存进 `docs/04-reviews/`，正文里放链接和结论。
- **`--expected-head` 必填**：审阅方开始审阅时记下的完整 40 位 SHA，随报告一起交给代提交的人。脚本提交前读 PR 当前的 head，和它不一致就拒绝，提示对新的 head 重审；一致才提交，`commit_id` 用这个 SHA。比对之后、提交之前 head 又变了也不要紧：这条 Review 绑定的是审阅过的那个 SHA，审阅位检查只认当前 head 上的批准。
- 步骤：签 JWT（`iat` 往前 60 秒，`exp` 不超过 10 分钟，`iss` 是 Client ID）→ 读本仓库的安装 → 换一个限定本仓库、只带 Pull requests 写权限的安装令牌 → 读 PR 的 head 并比对 → 带上 `commit_id` 提交 Review。提交用的令牌任何时候都不带 Contents 写（第 9.1 节的决策表）。
- `--check` 另换一个不限定仓库、只带 Metadata 只读的令牌，核对安装范围（2.1），不提交任何东西。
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
- **第二步出问题**：先在网页上把第二步加的几项改回第一步，保留走 PR、CI、只允许 merge commit、禁止强推和删除。只有紧急情况才把整个规则集改成 Disabled：事后改回 Active，跑比对脚本，在 `CHANGELOG.md` 记一条。
- **对话要解决**：作者处理完一条行内意见，回复怎么改的，再把那条对话标成已解决；审阅方复查时不同意，就在新的 Review 里重提。PR 由云端的 Claude 代开的，也由它代作者标记，或者 Owner 在网页上点 **Resolve conversation**。

## 7. 审阅位检查

**只跑 `main` 上审过的代码**（[ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)）：

- `pr-events-relay.yml` 在 `pull_request` 的 opened、synchronize、reopened、ready_for_review、converted_to_draft、labeled、unlabeled、edited、closed，以及 `pull_request_review` 的 submitted、edited、dismissed 时运行。它跑的是 **PR 自己那一版**：PR 改了 relay，这个 PR 的事件就按改过的 relay 触发，也可能根本不触发。所以 relay 不带任何权限（`permissions: {}`）、不用凭据、不转任何数据，只负责叫醒 `main` 上的两个任务；它没叫醒的，由定时的全量重算补上。
- `review-gate.yml` 运行在 `main` 上，引用环境 `review-gate`，用 gate App 的私钥。触发：relay 的 `workflow_run`；`issues` 的 labeled、unlabeled（派活单的风险或类型标签变了，PR 上没有事件）；每 30 分钟一次的 `schedule`（`7,37 * * * *`，避开整点）；手动的 `workflow_dispatch`。
- 检查程序和角色表都从 `main` 读。PR 里改了 `review_gate.py`、`review-roles.yml`、`review-gate.yml` 或 `board-sync.yml`，合并以前都不生效。PR 改 relay，只能让自己的事件不及时触发检查，改不了检查怎么算；改到这些路径的 PR 必须是 `风险:高`（判断步骤第 2 步）。
- 结果由 `large-lunch-gate` 写成 head 上名为 `review-gate` 的检查，规则集只认这个 App 报的。PR 自己的工作流也能用 GitHub Actions 的身份报一个同名的检查，但来源不对，规则集不认。
- 每个 head 只留一个 `review-gate` 检查：已经有了就更新，没有才新建。

**每次都全量重算，串行运行**：

- 不管被什么触发，每次运行都把本仓库所有打开着的 PR 按现在的状态重算一遍，不从事件里认是哪个 PR。事件晚到、重复或者丢了，下一次运行都会算对。
- 只有一个 job，在 job 上设 `concurrency`，固定一组 `review-gate`，`cancel-in-progress: false`：同时只有一次在跑，写结果的只有它；后来的排队，排队的只留最新一个，它开始时重新读全部状态。
- job 的 `if` 跳过 `workflow_run.path` 不是 relay、或者 `workflow_run.head_repository` 不是本仓库的运行（和 4.2 一样，防 fork 来的 PR 反复触发）；跳过的 job 不进 `concurrency` 那一组，顶不掉排队中的那次。
- 运行开始先核对 gate App 的安装：只有一个、`selected`、用不限定仓库的 Metadata 只读令牌读到的仓库只有本仓库。不对就把所有打开着的 PR 判为不过，摘要写明原因。
- **一个提交只对应一个 PR**：先把打开着的 PR（含 fork 来的）按 head SHA 分组。同一个 SHA 是两个以上打开着的 PR 的 head 时，这个 SHA 上的 `review-gate` 判不过，摘要列出这几个 PR，要求关掉多余的或者推一个新提交；不替其中任何一个算。fork 来的 PR 自己不写结果：它的 head 上没有 `review-gate`，规则集照样挡住。
- 每个 PR 算完、写结果之前，再读一次它的 head、标签、Review 和关联单的风险标签。和算的时候不一样，就按新读到的重算，最多三次；还在变就判不过，等下一次运行。
- 读失败（接口报错、GraphQL 回应里有 `errors`、读不全）就把这个 PR 判为不过，摘要写明是哪一步。写失败时旧结果留在原处，这次运行标成失败，下一次运行重试。运行被取消或者超时，已经写了的不受影响，没写到的等下一次。
- `GITHUB_TOKEN` 每个仓库每小时 1,000 次请求。运行开始先查 `GET /rate_limit`（不占这个额度），剩下的按每个打开着的 PR 10 次估算不够用，就把所有打开着的 PR 判为不过，摘要写“额度不够，稍后重算”；写结果用 gate App 的令牌，不占这个额度。
- 推了新提交以后，新的 head 上还没有 `review-gate`，规则集会挡住合并，直到检查对新的 head 跑完。
- 仓库 60 天没有动静时，GitHub 会停掉定时任务；恢复时在 Actions 页重新启用。

**能保证什么**：

- 检查的摘要写明这次读到的状态（每个角色的最新 Review、风险标签和它的来源、关联的单）和读取的时间。结论只代表那个时间点的状态。
- 有事件的改动（推送，PR 的标签、正文和草稿状态，提交、修改或撤销 Review，派活单改标签），一般一两分钟内重算完。没有事件的改动（在侧栏手动关联派活单、用 `GITHUB_TOKEN` 改的标签、PR 改坏了 relay、relay 没跑起来），要等下一次 30 分钟的全量重算（GitHub 的定时任务可能晚到），或者有人手动运行一次。
- 这段时间里，旧的结论还挂在 head 上。所以作者合并前要确认 `review-gate` 的读取时间晚于最后一次推送、Review 和标签改动；拿不准就在 Actions 页手动运行一次 `review-gate`，等它跑完再合（流程 6.3 第 9 步）。
- 本仓库的工作流不用 `GITHUB_TOKEN` 改标签、Review 或 PR：GitHub 一般不会为 `GITHUB_TOKEN` 产生的事件再触发工作流，例外只有 `workflow_dispatch`、`repository_dispatch`，以及 `pull_request` 的 opened、synchronize、reopened（要人批准才跑）；改标签、提交 Review 都不在例外里，这样的改动只能等全量重算。

**判断步骤**（对每个打开着的、本仓库分支开的 PR）：

1. **写过代码的角色**：PR 标题末尾的后缀是作者角色，一定算写过代码。再逐个看 PR 的提交，合并提交也算，按标题末尾的 `-<后缀>` 认角色。PR 标题或某条提交认不出后缀，直接判不过，因为它违反了规则 2。提交超过 250 条时 GitHub 列不全，直接判不过，要求拆单。
   - **方案原稿的例外只在契约单上适用**：PR 关联了本仓库里、自己人开的、带 `契约单` 标签的派活单。这时一条提交同时满足下面几条，才不算写过代码：不是合并提交；不是作者角色的；改动的文件逐页读全了（GitHub 一个提交最多列 3,000 个文件，超过就算读不全）；每个文件都落在 `draft_paths` 里，而且都是新增的（`status` 是 `added`）。改的是已有的原稿、读不全、或者 PR 不是契约单，都算写过代码。
2. **风险等级**：PR 必须正好带 `风险:普通` 和 `风险:高` 中的一个，否则判不过。下面两种情况，PR 必须是 `风险:高`：
   - **关联的派活单里有 `风险:高` 的**。关联的派活单是 GitHub 认的、PR 合并时会关掉的本仓库 Issue，作者是自己人，带 `类型:派活单` 或 `类型:数据需求`。正文的 `Closes #n` 这类关闭关键字和侧栏手动关联的都算：手动关联的单合并时也会被关掉，不算它，就能绕过派活单的风险。派活单自己也必须正好带一个风险标签，缺了或者两个都有，判不过，要求先补好派活单。
   - **PR 改到了角色表 `high_risk_paths` 里的路径**：工作流、`tools/github/`、角色表、看板配置、规则集配置。改动的文件读不全（超过 3,000 个），也按改到了算。
   - 关联的单和它们的标签都要读全：GraphQL 每一层都带 `pageInfo`，还有下一页，或者回应里有 `errors`，判不过。
   - 没有派活单的小单，以 PR 的标签为准。PR 的目标分支不是 `main` 时（比如探针），GitHub 不建关闭关联，读不到派活单，也以 PR 的标签为准。
3. **审阅**：只看角色表里有 App 的角色。每个机器人账号取最新一条 APPROVED、CHANGES_REQUESTED 或 DISMISSED 的 Review；COMMENTED 不改变结论。
4. **算数的批准**：最新一条是 APPROVED、`commit_id` 是当前 head、角色不在第 1 步的名单里。
5. **要几个**：`风险:高` 要 2 个不同角色批准，`风险:普通` 要 1 个。
6. **结论**：有任何角色最新一条是 CHANGES_REQUESTED 就不过；算数的批准够数才过。
7. 在检查的摘要里列一张表：每个角色的最新 Review、算不算、为什么；风险标签从哪里来；读取的时间。

审阅方一、二是谁仍由人按流程 6.3 第 3 步选；检查只核对“写过代码的不算”“风险等级一致”和“批准够不够数”，不判断人选得对不对。对话是否都解决由规则集管，不在这里查（情况 B 下规则集管不住时，见第 9.3 节）。

**防得住什么**：PR 改检查程序、角色表或 `main` 上的工作流，绕不过当前的审阅条件；PR 改 relay 只能让自己的事件晚一点被重算，而且这样的 PR 要两个人批；PR 自己报的同名检查不算数。防不住的是 Owner：Owner 是仓库管理员，能编辑或停用规则集。规则集是 Active、绕过名单为空时，Owner 的推送和合并也照样受约束；但 Owner 可以先改规则集再改 `main`，这不在审阅位检查的防范范围内。

## 8. 设置比对脚本

`tools/github/check_settings.py` 只读，云端会话和本机都能跑。

- **规则集**：找到名为“main 保护”的规则集，只比仓库文件里写了的字段。去掉 `id`、`node_id`、`source`、`source_type`、`created_at`、`updated_at`、`_links` 和 `current_user_can_bypass`；GitHub 自动补上、文件里没写的参数不比；`rules` 按 `type`、必过检查按 `context` 排好序再比。GitHub 上多出来的规则类型要报。第二步以后，`review-gate` 的 `integration_id` 要等于 gate App 的 App ID。
- **绕过名单**：GitHub 只把 `bypass_actors` 返回给对规则集有写权限的令牌。回应里没有这个字段时，报“无法验证绕过名单”，不当成空的。核对过没有，以这次回应里有没有这个字段为准，不按令牌是谁的认定：云端会话用的虽然是 Owner 的令牌，代理挡住的只是写请求，令牌本身的授权也可能不够。
- **标签**：`.github/labels.yml` 里的每个标签都要存在，颜色和说明一致。
- **仓库设置**：`delete_branch_on_merge` 为 true，`allow_merge_commit` 为 true。
- **里程碑**：打开着的逐个列出，带上下面打开和关闭的单数，只做提示。
- **退出码**：0 表示一致，1 表示有差异（逐条列出），2 表示有项目无法验证（逐条列出）。

## 9. 实测 App 的批准算不算数

第二步上线前在探针分支上试，不碰 `main`。分三次做，前一次的结果决定后一次怎么配。探针 PR 的目标分支不是 `main`，GitHub 不会给它建关闭关联，所以和派活单有关的用例（TDD E-13）放到 `main` 上第一张关联了派活单的真实 PR 上测。

### 9.1 第一次：批准算不算数（App 建好、Review 脚本单合并以后）

1. Owner 导入临时规则集 T，`ref_name.include` 写 `refs/heads/probe/approval-base-opus`，只要求走 PR、1 个批准。
2. Claude 从 `main` 推出 `probe/approval-base-opus` 和 `probe/approval-head-opus`，在后者改一行占位文件，开一个合到前者的 PR（P1），打上 `风险:普通`。
3. neon 的 App 保持 Contents 只读，Owner 本机上的 Claude 用 `submit_review.py --role neon` 提交一条批准。
4. 不算数时，Owner 把 neon 的 Contents 改成读写，在安装页接受新的权限；撤销上一条批准，再提交一条。
5. 每次提交以后轮询 `GET /repos/kurin0u0/Large-Lunch-Model/pulls/{n}`，直到 `mergeable_state` 不是 `unknown`，最多等 2 分钟，超时就重试一次。同时记下：Review 的作者和状态、合并框里的审阅状态（相当于 GraphQL 的 `reviewDecision`）、App 当时的安装权限、`GET /repos/kurin0u0/Large-Lunch-Model/rules/branches/probe/approval-base-opus` 返回的规则，以及 Owner 在网页合并框里看到的阻塞原因。`mergeable_state` 是好几项条件合起来的结果，所以以合并框里是否还提示缺批准为准。
6. 按下表定权限和第二步走哪种情况，然后关掉 P1，不合并。

| 结果 | 三个角色 App 的 Contents | 正式提交 Review 的令牌 | 第二步 |
| --- | --- | --- | --- |
| 只读就算数 | 只读 | 限定本仓库，只带 Pull requests 写 | 情况 A |
| 只读不算，读写算 | 三个都改成读写，依据记进 TDD | 同上 | 情况 A |
| 读写也不算 | neon 改回只读 | 同上 | 情况 B |

正式提交的令牌不加 Contents 写：情况 B 下 `review-gate` 照样核对批准，为了让原生的批准计数，给每个审阅令牌写代码的权限不值得。

### 9.2 第二次：绑定检查的来源（审阅位检查单合并以后）

1. Claude 从 `main` 推出 `probe/gate-head-opus`，开一个合到 `probe/approval-base-opus` 的新 PR（P2），打上 `风险:普通`，不提交任何 Review。
2. 确认 gate App 在 P2 的 head 上写了 `review-gate`，这时是不过。再让它成功一次：neon 批准 P2，等 `review-gate` 变成通过。
3. 七天内，Owner 编辑 T：把 `review-gate` 加进必过检查，在来源里选 `large-lunch-gate`。
4. 记下：gate App 的安装权限，那次成功的 check run（编号、结论、完成时间），来源列表里有没有 `large-lunch-gate`，用 `GET /repos/kurin0u0/Large-Lunch-Model/rulesets/{id}` 读回来的 `integration_id`。
5. 在 P2 里加一个工作流，用 GitHub Actions 的身份报一个也叫 `review-gate` 的成功检查，确认规则集不认它（E-12）；之后删掉这个工作流。
6. 选不到 `large-lunch-gate`，或者读回来的 `integration_id` 不是它的 App ID：停在这里，第二步不上，T 改回 9.1 的样子，结果记进 TDD，另开单查。

### 9.3 第三次：审阅位检查和对话（9.2 成功以后）

1. Owner 把 T 改成第二步对应情况的完整配置：情况 A 要求 1 个批准、新提交时旧批准作废；情况 B 批准数为 0。两种都要求对话解决、`review-gate` 必过且来源是 `large-lunch-gate`。
2. 撤销 9.2 留在 P2 上的批准，从“没有有效批准”开始，按 TDD E-5、E-6、E-7、E-9、E-11 的顺序试；E-14 另开一个探针 PR。换风险标签用一次请求整个替换（`PUT /repos/kurin0u0/Large-Lunch-Model/issues/{n}/labels`），PR 上始终只有一个风险标签。
3. 情况 B 下对话要求不生效（有没解决的对话也能合）：第二步不上，保留第一步，另开单让 `review-gate` 用 GraphQL 的 `reviewThreads` 查没解决的对话，上线后再试一次。

### 9.4 收尾

删掉临时规则集之前，先把 E-1、E-5 到 E-7、E-9、E-11、E-12、E-14 的结果和 9.2 的绑定记录写进 [TDD](tdd-opus.md)。然后关掉探针 PR，删掉探针分支和临时规则集。

## 10. 切换与回退

| 项目 | 情况 A：App 的批准算数 | 情况 B：不算数 |
| --- | --- | --- |
| 规则集要求的批准数 | 1 | 0 |
| 角色 App 的 Contents | 按 9.1 的决策表，只读或读写 | 只读 |
| 当前 head 上的批准、写过代码的不算、高风险要两人 | `review-gate` | `review-gate` |
| 新提交以后旧批准作废 | 规则集；`review-gate` 也只认当前 head | `review-gate` 只认当前 head |
| 对话都要解决 | 规则集 | 规则集（9.3 实测在批准数为 0 时也生效；不生效就不上第二步） |
| 检查的来源 | 规则集只认 `large-lunch-gate`（9.2） | 同左 |
| 过渡期什么时候结束 | 规则集按 A 改好，9.2、9.3 通过 | 规则集按 B 改好，9.2、9.3 通过 |

- 第二步上线前，App 的 Review 和过渡期的评论写法都算（[Spec 第 5 节](spec-opus.md#5-切换办法)）。
- 第二步上线那天：按情况改 `main.json`，Owner 在网页上编辑同一个规则集，读回 `integration_id`，跑比对脚本，`CHANGELOG.md` 记一条。然后删掉写着过渡期的几处：流程文档 6.3 第 5 步、`CONTRIBUTING.md` §3、Agent 规则的“推送前检查”、PR 模板的审阅说明、本节点 Spec 第 5 节。
- 回退见第 6 节“第二步出问题”。
