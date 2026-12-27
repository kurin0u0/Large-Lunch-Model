# API：用 GitHub 自带功能落地协作流程（Opus）

本节点没有业务接口变更：`docs/03-specs/api/` 和 `contracts/openapi/` 都不动。

本节点的脚本会调用下面这些 GitHub 接口。REST 请求头统一带 `Accept: application/vnd.github+json` 和 `X-GitHub-Api-Version: 2022-11-28`；列表接口都用 `per_page=100`，按 `page=N` 读到最后一页。GraphQL 都发到 `POST https://api.github.com/graphql`，每一层 connection 都带 `pageInfo`，回应里有 `errors` 或者缺 `data` 都算读失败。下文 `{repo}` 指 `kurin0u0/Large-Lunch-Model`。

## 1. 提交 Review（`submit_review.py`，Owner 本机）

| 用途 | 接口 | 凭据 |
| --- | --- | --- |
| 核对 App 名、App ID 和申请的权限 | `GET /app`；`id` 要等于角色表里的 `app_id` | 角色 App 的 JWT |
| 核对安装：只有一个、账号是 `kurin0u0`、`repository_selection` 是 `selected`、权限一致 | `GET /app/installations` | 同上 |
| 找本仓库的安装 | `GET /repos/{repo}/installation` | 同上 |
| 换提交 Review 用的令牌 | `POST /app/installations/{installation_id}/access_tokens`，正文 `{"repositories": ["Large-Lunch-Model"], "permissions": {"pull_requests": "write"}}` | 同上 |
| 换 `--check` 用的令牌 | 同一个接口，正文只有 `{"permissions": {"metadata": "read"}}`，不带 `repositories` | 同上 |
| 核对安装范围只有本仓库（`--check`） | `GET /installation/repositories`，读到最后一页；`total_count` 是 1，唯一的 `full_name` 是 `kurin0u0/Large-Lunch-Model` | `--check` 用的令牌 |
| 读 PR 当前的 head，和 `--expected-head` 比对 | `GET /repos/{repo}/pulls/{n}` | 提交 Review 用的令牌 |
| 提交 Review | `POST /repos/{repo}/pulls/{n}/reviews`，正文 `{commit_id, body, event, comments}`，`commit_id` 是 `--expected-head`，`event` 是 `APPROVE` 或 `REQUEST_CHANGES` | 同上 |

- JWT 用 RS256 签名，`iat` 往前拨 60 秒防止时钟偏差，`exp` 不超过 10 分钟；`iss` 填 App 的 Client ID。
- 安装令牌 1 小时内有效，只在内存里用，用完即丢。换令牌的请求任何时候都不要 Contents 写。
- 换令牌时带了 `repositories`，令牌就只看得到这些仓库，`GET /installation/repositories` 也只返回它们，看不出安装还选了别的哪些仓库。所以核对安装范围要用不带 `repositories` 的令牌，权限只要 Metadata 只读。

## 2. 审阅位检查（`review_gate.py`，GitHub Actions 里、`main` 上）

| 用途 | 接口 | 凭据 |
| --- | --- | --- |
| 查剩下的额度：`resources.core` 和 `resources.graphql` 都看 | `GET /rate_limit`（不占额度）；之后看每个回应头里的 `x-ratelimit-remaining` | `GITHUB_TOKEN` |
| 读 `main` 现在的提交，和本次运行的 `GITHUB_SHA` 比对（运行开头和每次写前复核） | `GET /repos/{repo}/branches/main` | `GITHUB_TOKEN`，只读 |
| 列出所有打开着的 PR（含 fork 来的），按 head SHA 分组；写前复核时再列一次 | `GET /repos/{repo}/pulls?state=open` | `GITHUB_TOKEN`，只读 |
| 列出最近 7 天关闭的 PR（`merged_at`、`base.ref`、`head.sha`） | `GET /repos/{repo}/pulls?state=closed&sort=updated&direction=desc`，读到更新时间早于 7 天前为止 | 同上 |
| 读 PR 的 head、目标分支和它的 SHA、草稿状态、来源仓库、标题、标签、提交数和改动文件数（`changed_files`） | `GET /repos/{repo}/pulls/{n}` | 同上 |
| 读 PR 改动的文件：`filename`、`previous_filename`、`status`（GitHub 最多列 3,000 个） | `GET /repos/{repo}/pulls/{n}/files` | 同上 |
| 读提交（最多 250 条）：完整的 `commit.message`（标题认角色，全文查关闭关键字）、`parents` | `GET /repos/{repo}/pulls/{n}/commits` | 同上 |
| 契约单上读候选原稿提交改动的文件：`filename`、`status`、`sha`（blob SHA）。最多 3,000 个，回应里没有文件总数，读到 3,000 个就算读不全 | `GET /repos/{repo}/commits/{sha}`，文件多时按回应头里的分页链接往下读 | 同上 |
| 读 Review：`user.login`、`user.id`、`user.type`、`state`、`commit_id` | `GET /repos/{repo}/pulls/{n}/reviews` | 同上 |
| 读 PR 关联的单 | GraphQL，见下 | 同上 |
| 核对 gate App 的 App ID：`id` 要等于角色表的 `gate_app.app_id`，也等于环境变量 `GATE_APP_ID` | `GET /app` | gate App 的 JWT，私钥来自环境 `review-gate` |
| 核对 gate App 的安装：只有一个、`selected`、`permissions` 正好是 `checks: write`、`statuses: write`、`metadata: read` | `GET /app/installations`；再换一个不带 `repositories`、正文只有 `{"permissions": {"metadata": "read"}}` 的令牌，读 `GET /installation/repositories` | 同上 |
| 换读写结果用的令牌 | `POST /app/installations/{id}/access_tokens`，正文 `{"repositories": ["Large-Lunch-Model"], "permissions": {"checks": "write"}}` | 同上 |
| 读一个 head 上本 App 已有的 `review-gate`：`id`、`conclusion`、`external_id`。报错不当成没有结果（LLD 7.3 第 3、4 步） | `GET /repos/{repo}/commits/{sha}/check-runs?check_name=review-gate&app_id={gate App ID}` | 读写结果用的令牌（Checks 写包括读） |
| 新建或更新结果，包括把旧的通过改成不过 | `POST /repos/{repo}/check-runs`（`name: review-gate`、`head_sha`、`status: completed`、`conclusion`、`external_id`、`output`），已有就 `PATCH /repos/{repo}/check-runs/{id}`。`external_id` 的格式见 [LLD 7.5](lld-opus.md#75-结果和摘要)，最多 255 个字符（检查程序自己定的，GitHub 文档没写上限）；`output.summary` 最多 65,535 个字符 | 同上 |

- 读取开始时间取最后一轮第一个回应的 `Date` 头（GitHub 的服务器时间），不取运行机器的时钟。
- 手动运行（`workflow_dispatch`）可以带一个输入 `pr`，只影响先算哪个 PR。它经环境变量交给程序、当成整数解析，不拼进命令行。
- 读的时候碰上额度用完（`403` 或 `429`），按 LLD 7.3 第 6 步停下；写的时候碰上次级限流（带 `retry-after`），不重试，后面的都不再写（LLD 7.3 第 8 步）。

读 PR 关联的单：

```graphql
query($number: Int!) {
  repository(owner: "kurin0u0", name: "Large-Lunch-Model") {
    pullRequest(number: $number) {
      closingIssuesReferences(first: 50) {
        pageInfo { hasNextPage }
        nodes {
          id number state authorAssociation body
          repository { nameWithOwner }
          labels(first: 50) { pageInfo { hasNextPage } nodes { name } }
        }
      }
    }
  }
}
```

- 审阅位检查不翻标签的页：一张单的标签超过 50 个就判读不全（LLD 7.4 第 2 步）。
- `closingIssuesReferences` 用默认参数：正文关闭关键字关联的和侧栏手动关联的都返回（`excludeUserLinked` 默认 `false`）。GitHub 认的关闭关键字都算，不只是 `Closes`。
- 任何一层 `hasNextPage` 是 true，就判这个 PR 读不全。
- `body` 只用来读契约单的「已拍板的原稿」一节（[LLD 7.4](lld-opus.md#74-判断步骤)）。
- 可以把几个 PR 放进同一个查询里一起读，规则不变。这个查询一次约 1 点；GraphQL 每个仓库每小时 1,000 点，和 REST 的 1,000 次分开算。
- gate App 不读 PR、Review 和 Issue，所以它的安装不要这些权限；它的 Commit statuses 写只是规则集选来源的前提，不调用 statuses 接口（[LLD 2.2](lld-opus.md#22-审阅位检查用的-app)）。

## 3. 看板同步（`board_sync.py`，GitHub Actions 里、`main` 上）

读 Issue、PR 和 Review 用 `GITHUB_TOKEN`（只读）；Review 只认角色表里的机器人账号和 Owner 账号，按 [LLD 第 3 节](lld-opus.md#3-角色表)核对类型和编号。读写看板用环境 `board-sync` 里的 `PROJECT_TOKEN`。

| 用途 | 接口 | 凭据 |
| --- | --- | --- |
| 读所有打开着的 Issue，和关联它们的打开着的 PR、PR 上的 Review | GraphQL，见下面第一个查询 | `GITHUB_TOKEN` |
| 某张单关联的 PR、某个 PR 的 Review 或者某张单的标签还有下一页时，接着读完 | GraphQL，见下面第二、三、四个查询 | 同上 |
| 找看板、Status 字段和六个列的编号，读每张卡现在的列和对应 Issue 的状态 | GraphQL，见下面第五个查询 | `PROJECT_TOKEN` |
| 把 Issue 加进看板（已在就返回原来那张卡） | `addProjectV2ItemById(input: {projectId, contentId})`，`contentId` 是第一个查询返回的 Issue `id` | 同上 |
| 改列 | `updateProjectV2ItemFieldValue(input: {projectId, itemId, fieldId, value: {singleSelectOptionId}})` | 同上 |

读 Issue：

```graphql
query($cursor: String) {
  repository(owner: "kurin0u0", name: "Large-Lunch-Model") {
    issues(states: OPEN, first: 50, after: $cursor) {
      pageInfo { hasNextPage endCursor }
      nodes {
        id number authorAssociation milestone { number }
        labels(first: 50) { pageInfo { hasNextPage endCursor } nodes { name } }
        closedByPullRequestsReferences(first: 20, includeClosedPrs: false) {
          pageInfo { hasNextPage endCursor }
          nodes {
            number isDraft headRefOid headRepository { nameWithOwner }
            reviews(last: 100, states: [APPROVED, CHANGES_REQUESTED, DISMISSED]) {
              pageInfo { hasPreviousPage startCursor }
              nodes {
                author { __typename login ... on Bot { databaseId } ... on User { databaseId } }
                state commit { oid } submittedAt
              }
            }
          }
        }
      }
    }
  }
}
```

接着读一张单关联的 PR：

```graphql
query($number: Int!, $cursor: String) {
  repository(owner: "kurin0u0", name: "Large-Lunch-Model") {
    issue(number: $number) {
      closedByPullRequestsReferences(first: 20, after: $cursor, includeClosedPrs: false) {
        pageInfo { hasNextPage endCursor }
        nodes {
          number isDraft headRefOid headRepository { nameWithOwner }
          reviews(last: 100, states: [APPROVED, CHANGES_REQUESTED, DISMISSED]) {
            pageInfo { hasPreviousPage startCursor }
            nodes {
              author { __typename login ... on Bot { databaseId } ... on User { databaseId } }
              state commit { oid } submittedAt
            }
          }
        }
      }
    }
  }
}
```

接着读一个 PR 更早的 Review（往前翻，`$cursor` 是上一次给的 `startCursor`）：

```graphql
query($number: Int!, $cursor: String!) {
  repository(owner: "kurin0u0", name: "Large-Lunch-Model") {
    pullRequest(number: $number) {
      reviews(last: 100, before: $cursor, states: [APPROVED, CHANGES_REQUESTED, DISMISSED]) {
        pageInfo { hasPreviousPage startCursor }
        nodes {
          author { __typename login ... on Bot { databaseId } ... on User { databaseId } }
          state commit { oid } submittedAt
        }
      }
    }
  }
}
```

接着读一张单的标签（`$cursor` 是第一个查询给的标签的 `endCursor`）：

```graphql
query($number: Int!, $cursor: String!) {
  repository(owner: "kurin0u0", name: "Large-Lunch-Model") {
    issue(number: $number) {
      labels(first: 100, after: $cursor) { pageInfo { hasNextPage endCursor } nodes { name } }
    }
  }
}
```

读看板：

```graphql
query($number: Int!, $cursor: String) {
  user(login: "kurin0u0") {
    projectV2(number: $number) {
      id
      field(name: "Status") { ... on ProjectV2SingleSelectField { id options { id name } } }
      items(first: 100, after: $cursor) {
        pageInfo { hasNextPage endCursor }
        nodes {
          id
          fieldValueByName(name: "Status") { ... on ProjectV2ItemFieldSingleSelectValue { optionId } }
          content { ... on Issue { id number state authorAssociation repository { nameWithOwner } } }
        }
      }
    }
  }
}
```

- Issue 这一层和看板的卡都逐页读完。某张单关联的 PR 还有下一页（`hasNextPage`），用第二个查询从第一个查询给的 `endCursor` 接着读；接着读到的每个 PR 带着最近的 100 条 Review，和第一个查询一样。任何一个 PR 的 Review 还有更早的（`hasPreviousPage`），不管它是哪个查询读到的，都用第三个查询从它的 `startCursor` 往前读完。标签超过 50 个的，用第四个查询从标签的 `endCursor` 往后读完。翻完还读不全，这张不挪，在摘要里列出。
- `closedByPullRequestsReferences` 用默认参数，正文关键字关联的和侧栏手动关联的都返回；`includeClosedPrs: false` 只要打开着的 PR。
- 关闭的 Issue 不在第一个查询里：看板上它的卡由第五个查询带出的 `content.state` 认出来，列不是“已完成”才补挪。
- Review 的作者按 LLD 第 3 节认：`__typename` 是 `Bot`、`databaseId` 等于角色表的 `bot_id`、`login` 是 App 名（GraphQL 里不带 `[bot]`）；Owner 是 `User`，编号等于 `owner.id`。`author` 为空或者类型不对的，不算。实现时以录下来的真实回应为准。
- 第一个查询一页约 11 点（按 GitHub 的算法：每一层 connection 按上限算要几次请求，加起来除以 100），第二个查询一次约 1 点。`GITHUB_TOKEN` 的 GraphQL 剩下不到 200 点就停，留给审阅位检查（LLD 4.2）。

个人账号下的看板只有这条路：REST 的 Projects 接口和 GraphQL 都被云端会话的代理挡住，`GITHUB_TOKEN` 和 App 的安装令牌都访问不了个人账号的看板。

## 4. 设置比对（`check_settings.py`，云端会话或本机）

| 用途 | 接口 | 凭据 |
| --- | --- | --- |
| 读规则集 | `GET /repos/{repo}/rulesets`、`GET /repos/{repo}/rulesets/{id}`、`GET /repos/{repo}/rules/branches/main` | 能读仓库的令牌；`bypass_actors` 只返回给对规则集有写权限的令牌，核对过没有以回应里有没有这个字段为准 |
| 读标签、里程碑、仓库设置 | `GET /repos/{repo}/labels`、`GET /repos/{repo}/milestones?state=all`、`GET /repos/{repo}` | 同上 |
| 核对角色表里的编号 | `GET /apps/{slug}`（`id`）；`GET /users/{slug}[bot]` 和 `GET /users/kurin0u0`（`id`、`type`） | 同上。四个 App 都不公开，`GET /apps/{slug}` 用这个令牌能不能读到，在设置单上实测（TDD E-2）；`403`、`404` 报“无法验证”（TDD S-13）。`GET /users/kurin0u0` 是公开的 |

规则集只读不写。写规则集由 Owner 在网页上操作：云端会话的代理不放行规则集的写接口，Owner 本机也没有装 `gh`。

## 5. 合并前核对（`merge_check.py`，作者合并前跑）

只发 GET 请求。仓库是公开的，不带令牌也能跑（每小时 60 次，跑一次约 8 次）；环境里有 `GITHUB_TOKEN` 就带上，任何时候都不打印令牌。步骤见 [LLD 7.7](lld-opus.md#77-合并前核对)。

| 用途 | 接口 |
| --- | --- |
| 读 `main` 上的角色表，取 `gate_app.app_id` | `GET /repos/{repo}/contents/.github/review-roles.yml?ref=main`，不用本地副本里的 |
| 读作者那次手动运行：工作流是 `review-gate.yml`，`event` 是 `workflow_dispatch`，`head_branch` 是 `main`，`status`、`conclusion`、`created_at` | `GET /repos/{repo}/actions/runs/{run_id}` |
| 看 `review-gate` 有没有排队中或正在跑的运行 | `GET /repos/{repo}/actions/workflows/review-gate.yml/runs?status=queued`，`status=in_progress` 再读一次 |
| 读 PR 当前的 head 和目标分支 | `GET /repos/{repo}/pulls/{n}` |
| 读 `main` 现在的提交 | `GET /repos/{repo}/branches/main` |
| 读 head 上 gate App 写的 `review-gate`：`app.id`、`conclusion`、`external_id`、`output.title`、`output.summary` | `GET /repos/{repo}/commits/{sha}/check-runs?check_name=review-gate&app_id={gate_app.app_id}` |
| 列打开着的 PR（含 fork 来的），看有没有别的 PR 的 head 也是这个提交 | `GET /repos/{repo}/pulls?state=open`，读到最后一页 |

- 任何一个请求报错、分页读不全，都输出“不能合并：读失败”，不当成没有别的 PR、没有排队的运行。
