# API：用 GitHub 自带功能落地协作流程（Opus）

本节点没有业务接口变更：`docs/03-specs/api/` 和 `contracts/openapi/` 都不动。

本节点的脚本会调用下面这些 GitHub 接口。REST 请求头统一带 `Accept: application/vnd.github+json` 和 `X-GitHub-Api-Version: 2022-11-28`。下文 `{repo}` 指 `kurin0u0/Large-Lunch-Model`。

## 1. 提交 Review（`submit_review.py`，Owner 本机）

| 用途 | 接口 | 凭据 |
| --- | --- | --- |
| 核对 App 名和申请的权限 | `GET /app` | 角色 App 的 JWT |
| 核对安装：只有一个、账号是 `kurin0u0`、`repository_selection` 是 `selected`、权限一致 | `GET /app/installations` | 同上 |
| 找本仓库的安装 | `GET /repos/{repo}/installation` | 同上 |
| 换安装令牌 | `POST /app/installations/{installation_id}/access_tokens`，正文 `{"repositories": ["Large-Lunch-Model"], "permissions": {"pull_requests": "write"}}`；只有探针加 `--probe-contents-write` 时多要 `"contents": "write"` | 同上 |
| 核对能访问的仓库只有本仓库（`--check`） | `GET /installation/repositories` | 安装令牌 |
| 读 PR 当前的 head，和 `--expected-head` 比对 | `GET /repos/{repo}/pulls/{n}` | 安装令牌 |
| 提交 Review | `POST /repos/{repo}/pulls/{n}/reviews`，正文 `{commit_id, body, event, comments}`，`commit_id` 是 `--expected-head`，`event` 是 `APPROVE` 或 `REQUEST_CHANGES` | 安装令牌 |

- JWT 用 RS256 签名，`iat` 往前拨 60 秒防止时钟偏差，`exp` 不超过 10 分钟；`iss` 填 App 的 Client ID。
- 安装令牌 1 小时内有效，只在内存里用，用完即丢。

## 2. 审阅位检查（`review_gate.py`，GitHub Actions 里、`main` 上）

| 用途 | 接口 | 凭据 |
| --- | --- | --- |
| 认出 PR：GitHub 没填 `workflow_run.pull_requests` 时，按 `workflow_run.head_sha` 查 | `GET /repos/{repo}/commits/{sha}/pulls` | `GITHUB_TOKEN`，只读 |
| 读 PR 的 head、草稿状态、来源仓库、标签和提交总数 | `GET /repos/{repo}/pulls/{n}` | 同上 |
| 读提交（最多 250 条）和每个提交改动的文件 | `GET /repos/{repo}/pulls/{n}/commits?per_page=100&page=N`、`GET /repos/{repo}/commits/{sha}` | 同上 |
| 读 Review，含每条的 `commit_id` | `GET /repos/{repo}/pulls/{n}/reviews?per_page=100&page=N` | 同上 |
| 读 PR 用 `Closes` 关联的单：所在仓库、标签、作者 | GraphQL `repository(owner: "kurin0u0", name: "Large-Lunch-Model") { pullRequest(number: N) { closingIssuesReferences(first: 20) { nodes { number repository { nameWithOwner } labels(first: 20) { nodes { name } } authorAssociation } } } }` | 同上 |
| 换 gate App 的安装令牌 | `GET /repos/{repo}/installation`、`POST /app/installations/{id}/access_tokens`，正文只要 `{"permissions": {"checks": "write"}}` | gate App 的 JWT，私钥来自环境 `review-gate` |
| 找这个 head 上已有的 `review-gate` | `GET /repos/{repo}/commits/{head_sha}/check-runs?check_name=review-gate&app_id={gate App ID}` | gate App 的安装令牌 |
| 新建或更新结果 | `POST /repos/{repo}/check-runs`（`name: review-gate`、`head_sha`、`conclusion`、`output`），已有就 `PATCH /repos/{repo}/check-runs/{id}` | 同上 |

## 3. 看板同步（`board_sync.py`，GitHub Actions 里、`main` 上）

读 Issue、PR 和 Review 用 `GITHUB_TOKEN`（只读），接口和上一节一样；Review 只认角色表里的机器人账号和 Owner 账号。只有改看板用环境 `board-sync` 里的 `PROJECT_TOKEN`，走 GraphQL（`POST https://api.github.com/graphql`）：

| 用途 | GraphQL | 凭据 |
| --- | --- | --- |
| 找看板、Status 字段和六个列的编号 | `user(login: "kurin0u0") { projectV2(number: N) { id field(name: "Status") { ... on ProjectV2SingleSelectField { id options { id name } } } } }` | `PROJECT_TOKEN` |
| 把 Issue 加进看板（已在就返回原来那张卡） | `addProjectV2ItemById(input: {projectId, contentId})` | 同上 |
| 改列 | `updateProjectV2ItemFieldValue(input: {projectId, itemId, fieldId, value: {singleSelectOptionId}})` | 同上 |

个人账号下的看板只有这条路：REST 的 Projects 接口和 GraphQL 都被云端会话的代理挡住，`GITHUB_TOKEN` 和 App 的安装令牌都访问不了个人账号的看板。

## 4. 设置比对（`check_settings.py`，云端会话或本机）

| 用途 | 接口 | 凭据 |
| --- | --- | --- |
| 读规则集 | `GET /repos/{repo}/rulesets`、`GET /repos/{repo}/rulesets/{id}`、`GET /repos/{repo}/rules/branches/main` | 能读仓库的令牌；`bypass_actors` 只返回给对规则集有写权限的令牌，要完整核对就用 Owner 令牌 |
| 读标签、里程碑、仓库设置 | `GET /repos/{repo}/labels`、`GET /repos/{repo}/milestones?state=all`、`GET /repos/{repo}` | 同上 |

规则集只读不写。写规则集由 Owner 在网页上操作：云端会话的代理不放行规则集的写接口，Owner 本机也没有装 `gh`。
