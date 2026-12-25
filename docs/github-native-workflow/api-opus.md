# API：用 GitHub 自带功能落地协作流程（Opus）

本节点没有业务接口变更：`docs/03-specs/api/` 和 `contracts/openapi/` 都不动。

本节点的脚本会调用下面这些 GitHub REST 接口。请求头统一带 `Accept: application/vnd.github+json` 和 `X-GitHub-Api-Version: 2022-11-28`。

| 用途 | 接口 | 凭据 | 谁调用 |
| --- | --- | --- | --- |
| 核对 App 身份 | `GET /app` | App 的 JWT | `submit_review.py --check` |
| 找本仓库的安装 | `GET /repos/kurin0u0/Large-Lunch-Model/installation` | App 的 JWT | `submit_review.py` |
| 换安装令牌 | `POST /app/installations/{installation_id}/access_tokens`，正文 `{"repositories": ["Large-Lunch-Model"], "permissions": {"pull_requests": "write"}}` | App 的 JWT | `submit_review.py` |
| 读 PR 的 head | `GET /repos/kurin0u0/Large-Lunch-Model/pulls/{n}` | 安装令牌 | `submit_review.py` |
| 提交 Review | `POST /repos/kurin0u0/Large-Lunch-Model/pulls/{n}/reviews`，正文 `{commit_id, body, event, comments}`，`event` 是 `APPROVE` 或 `REQUEST_CHANGES` | 安装令牌 | `submit_review.py` |
| 读提交、改动的文件、Review、标签 | `GET .../pulls/{n}`、`GET .../pulls/{n}/commits`、`GET .../commits/{sha}`、`GET .../pulls/{n}/reviews`（每页 100 条，逐页读） | CI 自带的 `GITHUB_TOKEN`，只读 | `review_gate.py` |
| 读规则集 | `GET /repos/kurin0u0/Large-Lunch-Model/rulesets`、`GET .../rulesets/{id}`、`GET .../rules/branches/main` | Owner 令牌或任何能读仓库的令牌 | `check_settings.py` |
| 读标签、里程碑、仓库设置 | `GET .../labels`、`GET .../milestones?state=all`、`GET /repos/kurin0u0/Large-Lunch-Model` | 同上 | `check_settings.py` |

- 规则集只读不写。写规则集由 Owner 在网页上导入 `.github/rulesets/main.json`：云端会话的代理不放行规则集的写接口，Owner 本机也没有装 `gh`。
- JWT 用 RS256 签名，`iat` 往前拨 60 秒防止时钟偏差，`exp` 不超过 10 分钟；`iss` 填 App 的 Client ID。
- 安装令牌 1 小时内有效，只在内存里用，用完即丢。
- 看板同步在 GitHub Actions 里运行，用 Actions secret `PROJECT_TOKEN` 调 GraphQL（`POST https://api.github.com/graphql`）。个人账号下的看板只有这条路：REST 的 Projects 接口和 GraphQL 都被云端会话的代理挡住，CI 自带的 `GITHUB_TOKEN` 和 App 的安装令牌都访问不了看板。

| 用途 | GraphQL | 谁调用 |
| --- | --- | --- |
| 找看板、Status 字段和六个列的编号 | `user(login: "kurin0u0") { projectV2(number: N) { id field(name: "Status") { ... on ProjectV2SingleSelectField { id options { id name } } } } }` | `board_sync.py` |
| 找 PR 关联的派活单 | `repository(...) { pullRequest(number: N) { isDraft headRepository { nameWithOwner } closingIssuesReferences(first: 20) { nodes { id number } } } }` | `board_sync.py` |
| 把 Issue 加进看板（已在就返回原来那张卡） | `addProjectV2ItemById(input: {projectId, contentId})` | `board_sync.py` |
| 改列 | `updateProjectV2ItemFieldValue(input: {projectId, itemId, fieldId, value: {singleSelectOptionId}})` | `board_sync.py` |
