# LLD：用 GitHub 自带功能落地协作流程（Opus）

## 1. 文件清单

| 单 | 负责 | 改什么 |
| --- | --- | --- |
| 契约单（本单） | Claude | 本目录的节点文档；[ADR 0024](../adr/0024-role-github-apps-and-native-review-opus.md)、[ADR 0025](../adr/0025-rulesets-board-and-milestones-opus.md)；流程文档第 3、5 节和 6.3、6.4、第 10、11 节；`CONTRIBUTING.md` §3、§5；`AGENTS.md`；PR 模板的审阅说明；规则文档的“推送前检查”；ADR 0021、0023 加修订说明；文档检查脚本加上新的旧说法；`README.md`、`docs/README.md`、`CHANGELOG.md` |
| 设置单 | Claude | `.github/review-roles.yml`、`.github/labels.yml`、`.github/rulesets/main.json`、`tools/github/check_settings.py`；Issue 模板加 `labels`；文档检查脚本加上模板标签检查 |
| Review 脚本单 | Claude | `tools/github/submit_review.py` 和测试 |
| 审阅位检查单 | Gemini（顶运维） | `.github/workflows/review-gate.yml`、`tools/github/review_gate.py` 和测试 |
| 看板同步单 | Gemini（顶运维） | `.github/workflows/board-sync.yml`、`.github/board.yml`、`tools/github/board_sync.py` 和测试 |
| 启用第二步 | Claude 改配置，Owner 导入 | `.github/rulesets/main.json` 换成第二步的内容 |

Owner 在网页上做的：建 App（第 2 节）、建看板和看板同步用的令牌（第 4 节）、导入规则集（第 6 节）。

## 2. 建 App（Owner 在网页上做）

每个角色一个 App，名字 `large-lunch-<后缀>`。用预填好的链接打开注册页：

```text
https://github.com/settings/apps/new?name=large-lunch-<后缀>
  &url=https://github.com/kurin0u0/Large-Lunch-Model
  &public=false&webhook_active=false
  &contents=write&pull_requests=write&issues=write
```

（实际是一行，`description` 参数另填角色说明。）

1. 页面最下面点 **Create GitHub App**。名字被占用时在后面加 `-1`，并同步改角色表。
2. 在 App 页面的 **Private keys** 点 **Generate a private key**，浏览器下载一个 `.pem` 文件。
3. 左边点 **Install App** → **Install** → **Only select repositories** → 选 `Large-Lunch-Model`。
4. App 页面上的 **Client ID** 不是密钥，记进本机配置（见下）。

Owner 本机上的 Claude 收好私钥：

```sh
dir=~/.config/large-lunch-model/github-apps
mkdir -p "$dir" && chmod 700 "$dir"
mv ~/Downloads/large-lunch-<后缀>.*.private-key.pem "$dir/<后缀>.pem"
chmod 600 "$dir/<后缀>.pem"
# Client ID 和 App 名写进同目录的 <后缀>.json：{"client_id": "...", "app": "large-lunch-<后缀>"}
```

收好以后用脚本的 `--check` 跑一次：签 JWT、读 `GET /app` 核对 App 名、读本仓库的安装，三项都过才算建好。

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
draft_paths:  # 契约单合入的方案原稿，不算“在这个 PR 里提交过代码”
  - docs/02-design/**/*-proposal-*.md
  - docs/02-design/**/*-feasibility-*.md
```

App 的机器人账号是 `<app>[bot]`，例如 `large-lunch-neon[bot]`。`app: null` 的角色还没有身份，只能用过渡期的评论写法。

## 4. 看板

### 4.1 建看板（Owner 在网页上做）

1. 打开 Owner 的 [Projects](https://github.com/kurin0u0?tab=projects)，**New project** → 选 **Board** → 名字 `Large-Lunch-Model 看板` → **Create project**。
2. 把 Status 字段的选项改成六列：需求池、方案中、待开发、开发中、审阅中、已完成。模板自带的 Todo、In Progress、Done 直接改名，Done 改成“已完成”，内置工作流会跟着改名后的选项走；再加三列。
3. 链接仓库：本仓库的 **Projects** 标签页 → **Link a project** → 选这个看板。
4. 看板右上角 **…** → **Workflows**：
   - **Auto-add to project**：仓库选 `Large-Lunch-Model`，过滤写 `is:issue is:open`。只加 Issue；PR 不单独上看板，显示在对应派活单的 Linked pull requests 里。免费账号每个看板只能有一条自动加入规则；它不会补加已经存在的 Issue，#11 要手动加一次。
   - **Item added to project**：Status 设为“需求池”。看板同步（4.2）上线后关掉这一条，由同步任务按 Issue 类型定初始列，免得两边抢着改。
   - **Item closed**：Status 设为“已完成”（默认开着）。**Pull request merged** 也默认开着，PR 不上看板，留着无妨。
   - **Item reopened**：Status 设为“开发中”。
5. 视图：默认的 Board 按 Status 分列；加一个 Table 视图，显示 Labels、Milestone 和 Linked pull requests；再加一个按 Milestone 分组的视图，看每个节点的进度。
6. 看板网址最后的数字是看板编号，告诉 Claude，写进 `.github/board.yml`。

看板的列和内置工作流不在 Git 里，以本节为准；改了看板就改这一节。节点要不要上线、发布走到哪一步，看里程碑和发布报告，看板不设“待发布”。

### 4.2 看板同步

Agent 挪不动看板上的卡：个人账号下的看板只认个人访问令牌（classic），CI 自带的 `GITHUB_TOKEN` 和 App 都访问不了，云端会话的代理也不放行。所以由 `board-sync` 任务按 Issue 和 PR 的状态自动挪。

- **令牌**：Owner 建一个 classic 个人访问令牌，只勾 `project`，有效期 90 天，存成本仓库的 Actions secret `PROJECT_TOKEN`；不进仓库和聊天。本仓库公开，不需要 `repo` 权限。快到期时 GitHub 会发邮件，Owner 重新生成、更新 secret。
- **只跑审过的代码**：带令牌的任务只用 `main` 上的工作流。Issue 事件用 `issues`，PR 事件用 `pull_request_target`；Review 事件先由一个不带令牌的任务接住，只把 PR 号经 `workflow_run` 转给带令牌的任务，后者只接受纯数字，再自己去读 PR。整个过程不 checkout PR 的代码，PR 里改了工作流也拿不到令牌。
- **只认自己人**：只处理本仓库分支开的 PR，以及 Owner 账号或协作者开的 Issue。仓库是公开的，别人从 fork 开的 PR 写了 `Closes #<号>` 也不会挪卡。
- **规则**：

| 事件 | 挪哪张卡 | 挪到 |
| --- | --- | --- |
| 开 `类型:需求` 或 `类型:数据需求` 的 Issue | 这张 Issue | 需求池 |
| 开 `类型:派活单` 的 Issue | 这张 Issue | 待开发 |
| 需求 Issue 挂上里程碑（需求定稿，开始出方案） | 这张 Issue | 方案中 |
| 开草稿 PR、PR 转回草稿、PR 收到“要求修改”的 Review | PR 正文用 `Closes` 关联的派活单 | 开发中 |
| PR 开出或标记为可审阅；收到“要求修改”以后作者又推了提交 | 同上 | 审阅中 |
| Issue 关闭（PR 合并时，`Closes` 关联的派活单自动关闭） | 这张 Issue | 已完成（看板自带的规则） |

- 卡还不在看板上就先加进去再挪；加入是幂等的，和自动加入规则不冲突。
- PR 没有用 `Closes` 关联派活单就什么都不做，只在任务摘要里提示。
- 同步失败只在任务里报错，不挡合并：`board-sync` 不是必过检查。
- 看板编号、Status 字段名和六个列名写在 `.github/board.yml`，列名改了要同步改这个文件。
- 同步上线前，看板只自动处理新开和关闭，中间几列由 Owner 在网页上拖，或者暂时以 Issue 和 PR 的状态为准。

## 5. 提交 Review 的脚本

```text
python3 tools/github/submit_review.py --role <后缀> --pr <号> --body-file <文件> [--comments-file <文件>] [--dry-run]
python3 tools/github/submit_review.py --role <后缀> --check
```

- 只用标准库，加系统的 `openssl` 签名。有 `/opt/homebrew/bin/openssl` 时优先用它，否则用 PATH 里的。
- 读 `~/.config/large-lunch-model/github-apps/<后缀>.pem` 和 `<后缀>.json`。目录权限宽于 700 或文件宽于 600 时拒绝运行。
- 事件由正文第一行决定：`审阅结论：批准` 对应 APPROVE，`审阅结论：需修改（CR）` 对应 REQUEST_CHANGES，别的第一行一律拒绝。最后一个非空行要以 `— ` 开头，并带 `（-<后缀>）`。
- 正文超过 GitHub 的 65,536 字符上限时拒绝，提示把原文存进 `docs/04-reviews/`，正文里放链接和结论。
- 步骤：签 JWT（`iat` 往前 60 秒，`exp` 不超过 10 分钟，`iss` 是 Client ID）→ 读本仓库的安装 → 换一个只带 Pull requests 写权限的安装令牌 → 读 PR 的 head → 带上 `commit_id` 提交 Review。
- 审阅开始时记下 head，提交前 head 变了就拒绝，要求重审新的 head。
- `--comments-file` 是行内评论的 JSON 列表，每项 `{path, line, side, body}`。
- 只打印 Review 的编号和链接，任何时候都不打印令牌和 JWT。

## 6. 规则集配置

`.github/rulesets/main.json` 用 REST 接口的格式，网页上可以直接导入。第一步的内容：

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

- `integration_id` 15368 是 GitHub Actions，保证这几项检查来自本仓库的 CI。
- 不要求分支和 `main` 同步（`strict` 为 false），和流程“冲突了才 rebase”一致。
- 只允许 merge commit（`allowed_merge_methods`），和流程 6.3 第 9 步一致：PR 里有别的角色的提交时，squash 会抹掉原作者。
- 第二步：`required_approving_review_count` 改成 1，`dismiss_stale_reviews_on_push` 和 `required_review_thread_resolution` 改成 true，必过检查加上 `review-gate`。
- 导入：仓库 **Settings** → **Rules** → **Rulesets** → **New ruleset** → **Import a ruleset** → 选文件 → 检查一遍 → **Create**。
- 换成第二步时不删不重导，直接在网页上编辑现有的“main 保护”，照第二步改那四处，免得中间有一段时间没有保护；改完跑第 8 节的比对脚本，确认和仓库里的文件一致。
- 第二步要求对话都解决：作者处理完一条行内意见，回复怎么改的，再把那条对话标成已解决；审阅方复查时不同意，就在新的 Review 里重提。PR 由云端的 Claude 代开的，也由它代作者标记，或者 Owner 在网页上点 **Resolve conversation**。

## 7. 审阅位检查

`review-gate` 在 PR 打开、有新提交、改标签和有人提交或撤销 Review 时运行（`pull_request` 和 `pull_request_review` 两种事件），权限只有 `contents: read` 和 `pull-requests: read`。两种事件跑的是同一个任务，名字都叫 `review-gate`，规则集按 head 上最新的一次结果判断；App 提交的 Review 会触发新的运行，这一点实现单要实测（[TDD](tdd-opus.md) E-5）。

1. **写过代码的角色**：逐个看 PR 的提交，跳过合并提交；改动的文件全部落在 `draft_paths` 里的，也跳过。其余提交按标题末尾的 `-<后缀>` 认角色；认不出后缀的提交直接判失败，因为它违反了规则 2。
2. **审阅**：只看角色表里的机器人账号。每个账号取最新一条 APPROVED、CHANGES_REQUESTED 或 DISMISSED 的 Review；COMMENTED 不改变结论。
3. **算数的批准**：最新是 APPROVED、对应的是当前 head、角色不在第 1 步的名单里。
4. **要几个**：带 `风险:高` 标签的要 2 个，其余要 1 个。
5. **结论**：有任何角色最新是 CHANGES_REQUESTED 就不过；算数的批准够数才过。
6. 在任务摘要里列一张表：每个角色的最新 Review、算不算、为什么。

审阅方一、二是谁仍按流程 6.3 第 3 步人来选，检查只核对“写过代码的不算”和“够不够数”。

## 8. 设置比对脚本

`tools/github/check_settings.py` 只读，云端会话和本机都能跑。

- 规则集：找到名为“main 保护”的规则集，去掉 `id`、`source`、`node_id`、时间戳、`_links` 和 `current_user_can_bypass` 以后，和 `.github/rulesets/main.json` 逐项比对。
- 标签：`.github/labels.yml` 里的每个标签都要存在，颜色和说明一致。
- 仓库设置：`delete_branch_on_merge` 为 true，`allow_merge_commit` 为 true。
- 打开着的里程碑逐个列出，带上下面打开和关闭的单数，只做提示。
- 有不一致就逐条列出并以 1 退出。

## 9. 实测 App 的批准算不算数

第二步上线前先在一对探针分支上试，不碰 `main`：

1. Owner 导入一个只对 `probe/approval-base-opus` 生效的临时规则集，要求 1 个批准。
2. Claude 从 `main` 推出 `probe/approval-base-opus` 和 `probe/approval-head-opus`，在后者改一行占位文件，开一个合到前者的 PR。此时 PR 的 `mergeable_state` 应为 `blocked`。
3. Owner 本机上的 Claude 用 `submit_review.py --role neon` 提交一条批准。
4. `mergeable_state` 变成 `clean`，说明 App 的批准算数；还是 `blocked`，就走第 10 节的备选。
5. 关掉 PR，删掉两个探针分支和临时规则集，结果记进 [TDD](tdd-opus.md)。

## 10. 切换与回退

- 第二步上线前，App 的 Review 和过渡期的评论写法都算（[Spec 第 5 节](spec-opus.md#5-切换办法)）。
- 第二步上线那天：改 `.github/rulesets/main.json`，Owner 重新导入，`CHANGELOG.md` 记一条，流程文档 6.3 第 5 步删掉过渡期那句话。
- App 的批准如果不算数：规则集的批准数留 0，只把 `review-gate` 设为必过检查。它直接读 App 的 Review，把关的效果一样，只是 PR 页面上的批准计数不显示。
- 出问题需要回退：Owner 把规则集改成 Disabled，审阅退回评论写法，事后在 `CHANGELOG.md` 记一条。
