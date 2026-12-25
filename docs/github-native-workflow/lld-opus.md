# LLD：用 GitHub 自带功能落地协作流程（Opus）

## 1. 文件清单

| 单 | 负责 | 改什么 |
| --- | --- | --- |
| 契约单（本单） | Claude | 本目录的节点文档；[ADR 0024](../adr/0024-role-github-apps-and-native-review-opus.md)、[ADR 0025](../adr/0025-rulesets-board-and-milestones-opus.md)、[ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)；流程文档第 3、5 节和 6.3、6.4、第 10、11 节；`CONTRIBUTING.md` §3、§5；`AGENTS.md`；PR 模板；规则文档的“推送前检查”；ADR 0021、0023 加修订说明；文档检查脚本加上新的旧说法，并把 PR 模板纳入旧说法检查；`README.md`、`docs/README.md`、`CHANGELOG.md`；两份审阅原文和[处理记录](review-resolution-opus.md) |
| 设置单 | Claude | `.github/review-roles.yml`、`.github/labels.yml`、`.github/board.yml`、`.github/rulesets/main.json`、`tools/github/check_settings.py`；Issue 模板加 `labels`；文档检查脚本加上模板标签检查 |
| Review 脚本单 | Claude | `tools/github/submit_review.py`、和审阅位检查共用的 `tools/github/app_auth.py`，以及测试 |
| 审阅位检查单 | Gemini（顶运维） | `.github/workflows/pr-events-relay.yml`、`.github/workflows/review-gate.yml`、`tools/github/review_gate.py` 和测试 |
| 看板同步单 | Gemini（顶运维） | `.github/workflows/board-sync.yml`、`tools/github/board_sync.py` 和测试；复用 `pr-events-relay.yml` |
| 启用第二步 | Claude 改配置，Owner 在网页上编辑现有规则集 | `.github/rulesets/main.json` 换成第二步的内容（第 6 节） |

Owner 在网页上做的：建 4 个 App（第 2 节）、建两个环境并存好凭据（2.3、4.2）、建看板（4.1）、第一次导入规则集和第二步时编辑它（第 6 节）。

## 2. App 和环境（Owner 在网页上做）

### 2.1 角色 App

每个审阅角色一个 App，名字 `large-lunch-<后缀>`，只用来提交 Review。用预填好的链接打开注册页：

```text
https://github.com/settings/apps/new?name=large-lunch-<后缀>
  &url=https://github.com/kurin0u0/Large-Lunch-Model
  &public=false&webhook_active=false
  &contents=write&pull_requests=write
```

（实际是一行。）

- 权限：Pull requests 读写（提交 Review 要用）、Contents 读写、Metadata 只读，不要 Issues 和别的权限。GitHub 的必需审阅只算有写权限的审阅者，所以 Contents 先给读写；第 9 节的探针在只读和读写下各测一次，只读也能算数就把三个 App 都降成只读。
- 点 **Create GitHub App** 前核对一遍表单：Webhook 的 **Active** 没勾，选的是 **Only on this account**，权限只有上面三项。名字被占用时在后面加 `-1`，并同步改角色表。

1. 在 App 页面的 **Private keys** 点 **Generate a private key**，浏览器下载一个 `.pem` 文件。
2. 左边点 **Install App** → **Install** → **Only select repositories** → 选 `Large-Lunch-Model`。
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
- 用安装令牌读 `GET /installation/repositories`，只能有本仓库一个。

Webhook 是否关着，接口里看不到，由 Owner 在 App 设置页核对一次。

### 2.2 审阅位检查用的 App

`large-lunch-gate` 只给审阅位检查报告结果，不提交 Review，也不代表任何角色：

```text
https://github.com/settings/apps/new?name=large-lunch-gate
  &url=https://github.com/kurin0u0/Large-Lunch-Model
  &public=false&webhook_active=false
  &checks=write&pull_requests=read&contents=read&issues=read
```

- 权限：Checks 读写，Pull requests、Contents、Issues 只读，Metadata 只读。同样只装在本仓库。
- 记下 App 页面上的 **App ID**（规则集用它认检查的来源，第 6 节）和 **Client ID**。
- 它的私钥给 CI 用，不放到 Mac 上：生成后直接粘贴进环境 `review-gate` 的 secret `GATE_APP_PRIVATE_KEY`（2.3），然后删掉下载的文件。丢了就在 App 设置里删掉旧的、再生成一把。

### 2.3 只认 `main` 的环境

带凭据的任务只在下面两个环境里拿得到凭据（[ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)）：

| 环境 | 部署分支 | Secret | Variable |
| --- | --- | --- | --- |
| `review-gate` | 只有 `main` | `GATE_APP_PRIVATE_KEY` | `GATE_APP_CLIENT_ID` |
| `board-sync` | 只有 `main` | `PROJECT_TOKEN`（4.2） | — |

建法：**Settings** → **Environments** → **New environment** → 填名字 → **Deployment branches and tags** 选 **Selected branches and tags** → **Add deployment branch or tag rule** → 填 `main`，只加这一条，不加 tag → 再加 secret 和 variable。不设 **Required reviewers**，否则自动任务会停下来等人批。

凭据不放成仓库级的 secret：本仓库分支上的任何工作流都读得到仓库级 secret，PR 改一下工作流就能拿走。环境 secret 只有引用了这个环境、而且运行在 `main` 上的任务才拿得到。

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
draft_paths:  # 契约单合入的方案原稿，不算“在这个 PR 里提交过代码”
  - docs/02-design/**/*-proposal-*.md
  - docs/02-design/**/*-feasibility-*.md
```

- App 的机器人账号是 `<app>[bot]`，例如 `large-lunch-neon[bot]`。
- `app: null` 的角色还没登记、没有审阅身份。流程 6.3 第 3 步选审阅位时跳过它，顺延到下一位；Grok、DeepSeek 登记时先建 App，再填进角色表。
- 审阅位检查和看板同步都读 `main` 上的角色表；PR 里改了角色表，合并以前不生效。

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
   - 看板同步（4.2）上线以后，关掉 **Auto-add to project** 和 **Item added to project**，改由同步任务核对作者、按 Issue 类型定初始列。剩下的 **Item closed**、**Item reopened** 只作用于已经在看板上的卡，陌生人的 Issue 进不来，也就动不了。
5. 视图：默认的 Board 按 Status 分列；加一个 Table 视图，显示 Labels、Milestone 和 Linked pull requests；再加一个按 Milestone 分组的视图，看每个节点的进度。
6. 看板网址最后的数字是看板编号，告诉 Claude，写进 `.github/board.yml`。

看板本身（列和内置工作流）在 GitHub 上，不在 Git 里，以本节为准；`.github/board.yml` 记的是同步任务要用的期望值：看板编号、Status 字段名和六个列名。改了看板就同时改本节和这个文件。节点要不要上线、发布走到哪一步，看里程碑和发布报告，看板不设“待发布”。

### 4.2 看板同步

Agent 挪不动看板上的卡：个人账号下的看板只认个人访问令牌（classic），CI 自带的 `GITHUB_TOKEN` 和 App 都访问不了，云端会话的代理也不放行。所以由 `board-sync` 任务按 Issue 和 PR 的状态自动挪。

- **令牌**：Owner 建一个 classic 个人访问令牌，只勾 `project`，有效期 90 天，存成环境 `board-sync` 的 secret `PROJECT_TOKEN`（2.3），不进仓库和聊天。本仓库公开，先只勾 `project`；E-4 实测缺权限时，先查清缺的是哪一项，再决定加不加，不直接加 `repo`。这个令牌能改 Owner 名下所有的看板，所以只放在只认 `main` 的环境里。快到期时 GitHub 会发邮件，Owner 重新生成、更新 secret；泄露时在 Owner 的令牌设置里吊销，再重建一个。
- **只跑 `main` 上审过的代码**（[ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)）：
  - Issue 事件用 `issues`（opened、labeled、unlabeled、milestoned、demilestoned、closed、reopened），这类事件本来就跑 `main` 上的工作流。
  - PR 和 Review 事件由 `pr-events-relay.yml` 接住（第 7 节）。它不带权限和凭据，什么都不做，只留下一次运行；`board-sync.yml` 用 `workflow_run` 接它，运行在 `main` 上。
  - 不 checkout PR 的代码，不下载、不读取 relay 的任何产物。
- **认出是哪个 PR，不信转来的数据**：
  1. 只接 `workflow_run.path` 是 `.github/workflows/pr-events-relay.yml`、`workflow_run.event` 是 `pull_request` 或 `pull_request_review`、`workflow_run.head_repository` 是本仓库的运行，其余的直接退出。
  2. PR 号取 GitHub 自己填的 `workflow_run.pull_requests`。它为空时用 `GET /repos/kurin0u0/Large-Lunch-Model/commits/{workflow_run.head_sha}/pulls` 查，必须正好查到一个本仓库分支开的 PR，否则退出。
  3. 按这个 PR 现在的状态定列，不看事件里的旧状态。事件晚到也只是按当前状态再算一遍，结果一样。
- **读写分开**：读 PR、Review 和 Issue 用 `GITHUB_TOKEN`，权限只给 `contents: read`、`pull-requests: read`、`issues: read`；只有写看板才用 `PROJECT_TOKEN`。
- **只认自己人**：
  - Issue：作者是 Owner 或协作者（`author_association` 为 OWNER、MEMBER 或 COLLABORATOR）。
  - PR：本仓库分支开的；fork 来的不管。
  - Review：只认角色表里的机器人账号和 Owner 账号；别人提交的“要求修改”不挪卡。
  - PR 关联的单：只认本仓库里、作者是自己人、带 `类型:派活单` 或 `类型:数据需求` 的 Issue；需求 Issue 和别的仓库的 Issue 不挪。
- **规则**：

| 事件或状态 | 挪哪张卡 | 挪到 |
| --- | --- | --- |
| 开 `类型:需求` 的 Issue | 这张 Issue | 需求池 |
| 开 `类型:派活单` 或 `类型:数据需求` 的 Issue | 这张 Issue | 待开发 |
| `类型:需求` 的 Issue 挂上里程碑（需求定稿、Claude 领取，流程第 3 节） | 这张 Issue | 方案中；派活单挂里程碑不挪 |
| PR 是草稿；或者最新一条有效的“要求修改”之后还没有新提交 | PR 用 `Closes` 关联的单 | 开发中 |
| PR 可审阅，而且没有上面那种还没处理的“要求修改” | 同上 | 审阅中 |
| PR 关闭但没合并 | 同上，除非还有别的打开着的 PR 关联它 | 待开发 |
| Issue 关闭（PR 合并时，`Closes` 关联的单自动关闭） | 这张 Issue | 已完成（看板自带的规则） |

- 卡还不在看板上就先加进去再挪；加入是幂等的。
- 草稿 PR 上推新提交，卡留在“开发中”。
- PR 没有用 `Closes` 关联单，就什么都不做，只在任务摘要里提示。
- 同步失败只在任务里报错，不挡合并：`board-sync` 不是必过检查。
- 看板编号、Status 字段名和六个列名从 `main` 上的 `.github/board.yml` 读，列名在看板上找不到就报错、不改任何卡。
- 同步上线前，看板只自动处理新开和关闭，中间几列由 Owner 在网页上拖，或者暂时以 Issue 和 PR 的状态为准。

## 5. 提交 Review 的脚本

```text
python3 tools/github/submit_review.py --role <后缀> --pr <号> --expected-head <审阅时的完整 SHA> --body-file <文件> [--comments-file <文件>] [--dry-run] [--probe-contents-write]
python3 tools/github/submit_review.py --role <后缀> --check
```

- 只用标准库，加系统的 `openssl` 签名。有 `/opt/homebrew/bin/openssl` 时优先用它，否则用 PATH 里的。
- **只从干净的 `main` 副本运行**：脚本先确认自己所在仓库的 HEAD 是 `origin/main` 上的提交、工作区没有改动，不是就拒绝。不用正在审阅的 PR 分支里的脚本去碰私钥。
- 读 `~/.config/large-lunch-model/github-apps/<后缀>.pem` 和 `<后缀>.json`。目录权限宽于 700 或文件宽于 600 时拒绝运行。
- 事件由正文第一行决定：`审阅结论：批准` 对应 APPROVE，`审阅结论：需修改（CR）` 对应 REQUEST_CHANGES，别的第一行一律拒绝。最后一个非空行要以 `— ` 开头，并带 `（-<后缀>）`。
- 正文超过 GitHub 的 65,536 字符上限时拒绝，提示把原文存进 `docs/04-reviews/`，正文里放链接和结论。
- **`--expected-head` 必填**：审阅方开始审阅时记下的完整 40 位 SHA，随报告一起交给代提交的人。脚本提交前读 PR 当前的 head，和它不一致就拒绝，提示对新的 head 重审；一致才提交，`commit_id` 用这个 SHA。比对之后、提交之前 head 又变了也不要紧：这条 Review 绑定的是审阅过的那个 SHA，审阅位检查只认当前 head 上的批准。
- 步骤：签 JWT（`iat` 往前 60 秒，`exp` 不超过 10 分钟，`iss` 是 Client ID）→ 读本仓库的安装 → 换一个只带 Pull requests 写权限的安装令牌 → 读 PR 的 head 并比对 → 带上 `commit_id` 提交 Review。
- `--comments-file` 是行内评论的 JSON 列表，每项 `{path, line, side, body}`。
- `--probe-contents-write` 只在第 9 节的探针上用：换令牌时多要 Contents 写权限，用来排除令牌裁剪对“批准算不算数”的影响。正式审阅不用。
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
  - `review-gate` 要先在 PR 上报过一次结果，网页上才选得到。
  - 同一张单里把仓库里的 `main.json` 改成对应情况的内容（`integration_id` 填 gate App 的 App ID），改完跑第 8 节的比对脚本。
- **第二步出问题**：先在网页上把第二步加的几项改回第一步，保留走 PR、CI、只允许 merge commit、禁止强推和删除。只有紧急情况才把整个规则集改成 Disabled：事后改回 Active，跑比对脚本，在 `CHANGELOG.md` 记一条。
- **对话要解决**：作者处理完一条行内意见，回复怎么改的，再把那条对话标成已解决；审阅方复查时不同意，就在新的 Review 里重提。PR 由云端的 Claude 代开的，也由它代作者标记，或者 Owner 在网页上点 **Resolve conversation**。

## 7. 审阅位检查

**只跑 `main` 上审过的代码**（[ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)）：

- `pr-events-relay.yml` 在 `pull_request` 的 opened、synchronize、reopened、ready_for_review、converted_to_draft、labeled、unlabeled、edited、closed，以及 `pull_request_review` 的 submitted、edited、dismissed 时运行。它是 PR 自己那一版的工作流，所以不带任何权限（`permissions: {}`）、不用凭据、什么都不做，只为了留下一次运行。
- `review-gate.yml` 用 `workflow_run` 接它，在 `main` 上运行，引用环境 `review-gate`，用 gate App 的私钥。PR 号按 4.2 同样的办法认，不信 relay 转来的任何数据。
- 检查程序和角色表都从 `main` 读；PR 里改了 `review_gate.py`、`review-roles.yml` 或这几个工作流，合并以前都不生效。
- 结果由 `large-lunch-gate` 写成 PR 当前 head 上名为 `review-gate` 的检查，规则集只认这个 App 报的。PR 自己的工作流也能用 GitHub Actions 的身份报一个同名的检查，但来源不对，规则集不认。
- 每个 head 只留一个 `review-gate` 检查：已经有了就更新，没有才新建。
- 同一个 PR 的运行排队：`concurrency` 按 PR 号分组，新的取消还在跑的旧的。每次运行都重新读当前的 head、标签、提交和 Review；算完、写结果之前再读一次 head，变了就不写，交给新的那次运行。
- 推了新提交以后，新的 head 上还没有 `review-gate`，规则集会挡住合并，直到检查对新的 head 跑完。

**判断步骤**：

1. **写过代码的角色**：PR 标题末尾的后缀是作者角色，一定算写过代码。再逐个看 PR 的提交，合并提交也算，按标题末尾的 `-<后缀>` 认角色。PR 标题或某条提交认不出后缀，直接判失败，因为它违反了规则 2。不是合并提交、改动的文件全部落在 `draft_paths` 里、而且不是作者角色的提交，不算写过代码（契约单合入的方案原稿）。提交超过 250 条时 GitHub 列不全，直接判失败，要求拆单；某个提交的文件列表被截断，就当它写过代码。
2. **风险等级**：PR 必须正好带 `风险:普通` 和 `风险:高` 中的一个；PR 用 `Closes` 关联的本仓库派活单里有 `风险:高` 的，PR 也必须是 `风险:高`。缺标签、两个都有、或者比派活单低，都判失败。没有派活单的小单以 PR 的标签为准。
3. **审阅**：只看角色表里有 App 的角色。每个机器人账号取最新一条 APPROVED、CHANGES_REQUESTED 或 DISMISSED 的 Review；COMMENTED 不改变结论。
4. **算数的批准**：最新一条是 APPROVED、`commit_id` 是当前 head、角色不在第 1 步的名单里。
5. **要几个**：`风险:高` 要 2 个不同角色批准，`风险:普通` 要 1 个。
6. **结论**：有任何角色最新一条是 CHANGES_REQUESTED 就不过；算数的批准够数才过。
7. 在检查的摘要里列一张表：每个角色的最新 Review、算不算、为什么；风险标签从哪里来。

审阅方一、二是谁仍由人按流程 6.3 第 3 步选；检查只核对“写过代码的不算”“风险等级一致”和“批准够不够数”，不判断人选得对不对。对话是否都解决由规则集管，不在这里查。

**防得住什么**：PR 改检查程序、角色表或工作流，绕不过当前的审阅条件；PR 自己报的同名检查不算数。防不住的是能直接改 `main` 的人，也就是规则集的管理员 Owner。

## 8. 设置比对脚本

`tools/github/check_settings.py` 只读，云端会话和本机都能跑。

- **规则集**：找到名为“main 保护”的规则集，只比仓库文件里写了的字段。去掉 `id`、`node_id`、`source`、`source_type`、`created_at`、`updated_at`、`_links` 和 `current_user_can_bypass`；GitHub 自动补上、文件里没写的参数不比；`rules` 按 `type`、必过检查按 `context` 排好序再比。GitHub 上多出来的规则类型要报。
- **绕过名单**：GitHub 只把 `bypass_actors` 返回给对规则集有写权限的令牌。返回里没有这个字段时，报“无法验证绕过名单”，不当成空的。用 Owner 的令牌跑（云端会话的令牌就是）才能完整核对。
- **标签**：`.github/labels.yml` 里的每个标签都要存在，颜色和说明一致。
- **仓库设置**：`delete_branch_on_merge` 为 true，`allow_merge_commit` 为 true。
- **里程碑**：打开着的逐个列出，带上下面打开和关闭的单数，只做提示。
- **退出码**：0 表示一致，1 表示有差异（逐条列出），2 表示有项目无法验证（逐条列出）。

## 9. 实测 App 的批准算不算数

第二步上线前在一对探针分支上试，不碰 `main`。分两次做：

**第一次，只测批准（App 建好、Review 脚本单合并以后）**：

1. Owner 导入一个临时规则集，`ref_name.include` 写 `refs/heads/probe/approval-base-opus`，只要求 1 个批准。
2. Claude 从 `main` 推出 `probe/approval-base-opus` 和 `probe/approval-head-opus`，在后者改一行占位文件，开一个合到前者的 PR，打上 `风险:普通`。
3. Owner 本机上的 Claude 用 `submit_review.py --role neon` 提交一条批准。先在 neon 的 App 权限 Contents 只读时测一次，再改成读写测一次。读写也不算数时，加 `--probe-contents-write` 再提交一次，排除令牌裁剪的影响。
4. 每次提交以后轮询 `GET /repos/kurin0u0/Large-Lunch-Model/pulls/{n}`，直到 `mergeable_state` 不是 `unknown`，最多等 2 分钟，超时就重试一次。同时记下：Review 的作者和状态、合并框里的审阅状态（相当于 GraphQL 的 `reviewDecision`）、App 当时的安装权限、`GET /repos/kurin0u0/Large-Lunch-Model/rules/branches/probe/approval-base-opus` 返回的规则，以及 Owner 在网页合并框里看到的阻塞原因。`mergeable_state` 是好几项条件合起来的结果，所以以合并框里是否还提示缺批准为准。
5. 只读时就算数，三个 App 都降成只读；读写才算数，保持读写并把依据记进 TDD；只有带 Contents 写的令牌才算数，就改成换令牌时一直多要 Contents 写，并记下依据；都不算数，第二步走情况 B。

**第二次，测审阅位检查（审阅位检查单合并以后）**：在临时规则集里加上必过检查 `review-gate`（来源 `large-lunch-gate`），在同一个探针 PR 上按 TDD 第 6 节 E-5 到 E-9 的顺序试。

做完关掉 PR，删掉两个探针分支和临时规则集，结果记进 [TDD](tdd-opus.md)。

## 10. 切换与回退

| 项目 | 情况 A：App 的批准算数 | 情况 B：不算数 |
| --- | --- | --- |
| 规则集要求的批准数 | 1 | 0 |
| 当前 head 上的批准、写过代码的不算、高风险要两人 | `review-gate` | `review-gate` |
| 新提交以后旧批准作废 | 规则集；`review-gate` 也只认当前 head | `review-gate` 只认当前 head |
| 对话都要解决 | 规则集 | 规则集（实测在批准数为 0 时也生效，TDD E-7） |
| 过渡期什么时候结束 | 规则集按 A 改好、探针第二次通过 | 规则集按 B 改好、探针第二次通过 |

- 第二步上线前，App 的 Review 和过渡期的评论写法都算（[Spec 第 5 节](spec-opus.md#5-切换办法)）。
- 第二步上线那天：按情况改 `main.json`，Owner 在网页上编辑同一个规则集，跑比对脚本，`CHANGELOG.md` 记一条。然后删掉写着过渡期的几处：流程文档 6.3 第 5 步、`CONTRIBUTING.md` §3、Agent 规则的“推送前检查”、PR 模板的审阅说明、本节点 Spec 第 5 节。
- 回退见第 6 节“第二步出问题”。
