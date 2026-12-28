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
| 查剩下的额度：`GITHUB_TOKEN` 看 `resources.core` 和 `resources.graphql`，gate App 看 `resources.core`（它的 `limit` 是每小时的总额度，LLD 7.3 第 6 步的“整个仓库的容量”用）。`GITHUB_TOKEN` 的在运行开头最先读，REST 不到 10 次就什么都不做（LLD 7.3 第 1 步） | `GET /rate_limit`，两个令牌各在开头读一次；之后看每个回应头里的 `x-ratelimit-remaining`。GitHub 说这个接口给的只是定期的概况，以回应头为准；回应头的剩余数也不精确：请求可能在不同区域处理，连续几个回应里的剩余数可能跳动，不能当成精确计数（LLD 7.3 第 6 步）；它不占主要额度，但可能算进次级限流，也看不出次级限流的状态 | `GITHUB_TOKEN`；gate App 读写结果用的令牌（同一个安装换出来的令牌共用额度） |
| 读 `main` 现在的提交，和本次运行的 `GITHUB_SHA` 比对（运行开头和每次写前复核） | `GET /repos/{repo}/branches/main` | `GITHUB_TOKEN`，只读 |
| 读本次运行建的时间，看排了多久的队：`created_at` 到回应的 `Date` 超过 6 小时就不写结果（LLD 7.3 第 1 步） | `GET /repos/{repo}/actions/runs/{GITHUB_RUN_ID}` | `GITHUB_TOKEN`，要有 `actions: read` |
| 列出所有打开着的 PR（含 fork 来的），按 head SHA 分组；写前复核时再列一次 | `GET /repos/{repo}/pulls?state=open` | `GITHUB_TOKEN`，只读 |
| 列出最近 7 天内更新过的关闭的 PR（关了以后又有人评论、改标签的也在里面；`merged_at`、`base.ref`、`head.sha`） | `GET /repos/{repo}/pulls?state=closed&sort=updated&direction=desc`，读到更新时间早于 7 天前为止 | 同上 |
| 读 PR 的 head、目标分支和它的 SHA、草稿状态、来源仓库、标题、标签、正文（`body`，和标题、草稿状态、标签一起算结果里的 `meta`，LLD 7.5）、提交数（`commits`）和改动文件数（`changed_files`）；标题、草稿状态和标签（按名字的集合比，不看顺序）要和 PR 列表里的一样（LLD 7.2） | `GET /repos/{repo}/pulls/{n}` | 同上 |
| 读 PR 改动的文件：`filename`、`previous_filename`、`status`。GitHub 最多列 3,000 个：`changed_files` 超过 3,000 不读，不超过的读到的个数要等于它 | `GET /repos/{repo}/pulls/{n}/files` | 同上 |
| 读提交：完整的 `commit.message`（标题认角色，全文查关闭关键字）、`parents`。GitHub 最多列 250 条：`commits` 超过 250 不读，不超过的读到的条数要等于它 | `GET /repos/{repo}/pulls/{n}/commits` | 同上 |
| 契约单上读候选原稿提交改动的文件：`filename`、`status`、`sha`（blob SHA）。最多三条候选，每条只读第一页：文件超过三个，或者还有下一页，就不是原稿（LLD 7.4 第 1 步） | `GET /repos/{repo}/commits/{sha}` | 同上 |
| 读 Review：`user.login`、`user.id`、`user.type`、`state`、`commit_id`。最多读 3 页，第 3 页以后还有就判不过（LLD 7.4 第 3 步） | `GET /repos/{repo}/pulls/{n}/reviews` | 同上 |
| 读 PR 关联的单 | GraphQL，见下 | 同上 |
| 核对 gate App 的 App ID：`id` 要等于角色表的 `gate_app.app_id`，也等于环境变量 `GATE_APP_ID` | `GET /app` | gate App 的 JWT，私钥来自环境 `review-gate` |
| 核对 gate App 的安装：只有一个、`selected`、`permissions` 正好是 `checks: write`、`statuses: write`、`metadata: read` | `GET /app/installations`；再换一个不带 `repositories`、正文只有 `{"permissions": {"metadata": "read"}}` 的令牌，读 `GET /installation/repositories`（这个令牌和读写结果的令牌是同一个安装换出来的，按占同一份额度算，TDD E-22 实测） | 同上 |
| 换读写结果用的令牌 | `POST /app/installations/{id}/access_tokens`，正文 `{"repositories": ["Large-Lunch-Model"], "permissions": {"checks": "write"}}` | 同上 |
| 列一个 head 上本 App 已有的 `review-gate`（可能不止一个）：`id`、`conclusion`、`external_id`、`output`。每读一页以前看一次 gate App 剩下的，低于相应的读取条件就不再读（预读和换上新 head 时剩下的要不少于必要收尾加 50，正好相等还能读；写了没收到回应以后重新列，剩下的要严格多于还要写的次数，包括没收到回应的那一次；没有新回应头时先按发出的请求花了 1 次记），停在中间的 head 没列全，记成“不知道”（LLD 7.3 第 6 步“列现有结果时”）。报错不当成没有结果，各步不一样：第 3 步的 head（共用的、fork 来的、关闭了的）不重新列，作废和共用这次做不全，运行标成失败；第 4 步要细算的，等所有 head 列过一遍、算第一个 PR 的停止线以前再列一次，还报错就记成“不知道”，这次不细算、不写这个 head，运行标成失败；第 5 步重新分组换上的没列过的 head，在开始新的一轮以前只列一次，报错或者没列全就记成“不知道”、不写，运行标成失败；写了以后没收到回应时重新列，用的是停止线留的 50 次，每读一页以前剩下的要多于这次运行还要写的次数（没收到回应的那一个也算 1 次），不够或者报错就不再写这个 head，运行标成失败（容量异常的 head 不重新列）。还没有 suite 的 head 第一次新建结果时，GitHub 默认顺带建一个 suite，以后列它多一页，整个仓库的容量按建了以后的算（LLD 7.3 第 6 步）。列全的按 head SHA 记下来，每个结果的编号和内容都记，随这次运行的写更新；上面本 App 的结果超过 1,000 个的是容量异常（LLD 7.3 第 3 到 6 步） | 先 `GET /repos/{repo}/commits/{sha}/check-suites?app_id={gate App ID}`，读到最后一页（一般只有一个）；再对每个 suite `GET /repos/{repo}/check-suites/{suite_id}/check-runs?check_name=review-gate&filter=all`。不用 `GET /repos/{repo}/commits/{sha}/check-runs`：一个提交上的 check suite 超过 1,000 个时，它只看最近的 1,000 个（[REST API endpoints for check runs](https://docs.github.com/en/rest/checks/runs)），gate App 的 suite 建得早，可能被挤出去 | 读写结果用的令牌（Checks 写包括读） |
| 新建或更新结果，包括把旧的通过改成不过 | 没有就 `POST /repos/{repo}/check-runs`（`name: review-gate`、`head_sha`、`status: completed`、`conclusion`、`external_id`、`output`）；有一个或几个，就逐个 `PATCH /repos/{repo}/check-runs/{id}` 成一样的内容（LLD 7.3 第 5 步；容量异常的 head 只改上面的通过，第 6 步）。`external_id` 的格式见 [LLD 7.5](lld-opus.md#75-结果和摘要)，目标分支名长的或者带别的字符的写成固定长度的标识（`~` 加 SHA-256 的前 32 个十六进制字符），带着运行编号和第几次执行（`GITHUB_RUN_ATTEMPT`），完整判定还带 `meta`（PR 的标题、正文、草稿状态和标签的指纹），PR 编号 7 位、运行编号 13 位、第几次执行 2 位时，这样写最长 237 个字符，检查程序仍限定最多 255 个（GitHub 文档没写上限）；`output.summary` 最多 65,535 个字符 | 同上 |

- 读取开始时间取最后一轮第一个回应的 `Date` 头（GitHub 的服务器时间），不取运行机器的时钟，写成 `YYYY-MM-DDTHH:MM:SSZ`。
- 手动运行（`workflow_dispatch`）可以带一个输入 `pr`，只影响先算哪个 PR。它经环境变量交给程序、当成整数解析，不拼进命令行。
- 回应按下表认，审阅位检查和看板同步都照这张表（GitHub 的说明：[REST 的限流](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)、[GraphQL 的限流](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api)）。一个回应能对上几行时，按更严的那行算：次级限流先于主要限流，主要限流先于读失败。次级限流要等的取 `retry-after` 和这一次的退避时间里长的（LLD 7.3 第 8 步）；等完以后，同一个回应里 `x-ratelimit-remaining` 是 0、`x-ratelimit-reset` 还没到的，这份额度再按主要限流处理，摘要写明两个恢复时间。实现时以录下来的真实回应为准，测试用的回应照它们录。

| 回应 | 认作 | 怎么办 |
| --- | --- | --- |
| REST `403` 或 `429`、GraphQL `200`、`403` 或 `429`，带 `retry-after`，或者错误信息写着 secondary rate limit；还有只回了一个 `429`、认不出正文也没有限流头的 | 次级限流 | 整个运行先停下所有请求，这次运行用的令牌都不发（审阅位检查是 `GITHUB_TOKEN` 和 gate App 的两个令牌、三份额度，看板同步是 `GITHUB_TOKEN` 和 `PROJECT_TOKEN`）；等多久（不短于 `retry-after`，按退避递增）、最多重发几次、等不过来怎么办，见 LLD 7.3 第 8 步。同一个回应里 `x-ratelimit-remaining` 也是 `0` 的，等完以后 `x-ratelimit-reset` 还没到，这份额度按下一行处理 |
| REST `403` 或 `429`，`x-ratelimit-remaining` 是 `0`；GraphQL 回应（常是 `200`）里有 `errors`，`x-ratelimit-remaining` 是 `0`；都不带上一行的信号 | 主要限流：这份额度用完了，看是哪个令牌的哪一份 | `GITHUB_TOKEN` 的 GraphQL：正在算的 PR 和后面的当成没算到，第 7 步照常看版本、写“没算到”；`GITHUB_TOKEN` 的 REST：没法再确认 `main` 的版本，不再写任何结果，运行标成失败（LLD 7.3 第 8 步）；gate App 的：不再列、不再写任何结果，运行标成失败，摘要用已经记下的页数和结果算整个仓库的容量，不再为它发请求（LLD 7.3 第 6、8 步）；看板同步按 LLD 4.2 停。`x-ratelimit-reset` 是恢复的时间 |
| 别的 `401`、`403`（比如权限不够）、`404`、`422`、`5xx`、超时；GraphQL 回应里别的 `errors`（哪怕同时有部分 `data`），或者缺 `data` | 读失败；写的时候是写失败 | 读失败按 LLD 7.3 第 8 步；写的时候明确被拒、或者没收到回应，按 7.3 第 5 步 |

读 PR 关联的单：

```graphql
query($number: Int!) {
  rateLimit { cost remaining resetAt }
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
- 一次只读一个 PR：停止线按每一轮一个这样的查询算（LLD 7.3 第 6 步）。按 GitHub 的算法（每一层 connection 按 `first` 的上限算要几次请求，加起来除以 100，四舍五入，最少 1 点），这个查询是 1 + 50 = 51 次请求，1 点；实际花的以回应里的 `rateLimit.cost` 为准，停止线按这次运行里上一次实际花的算。GraphQL 每个仓库每小时 1,000 点，和 REST 的 1,000 次分开算。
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
  rateLimit { cost remaining resetAt }
  repository(owner: "kurin0u0", name: "Large-Lunch-Model") {
    issues(states: OPEN, first: 50, after: $cursor) {
      totalCount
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
  rateLimit { cost remaining resetAt }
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
  rateLimit { cost remaining resetAt }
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
  rateLimit { cost remaining resetAt }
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
  rateLimit { cost remaining resetAt }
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
- 第一个查询一页约 11 点（按 GitHub 的算法：每一层 connection 按上限算要几次请求，加起来除以 100），接着读的查询一次约 1 点。每个查询都带 `rateLimit { cost remaining resetAt }`，按实际花的和剩下的点数停（LLD 4.2）；改卡的 mutation 带不了 `rateLimit`（它是查询根类型上的字段），按回应头里的 `x-ratelimit-remaining` 和 `x-ratelimit-reset` 看 `PROJECT_TOKEN` 剩下的点数和恢复时间。`GITHUB_TOKEN` 留 200 点给审阅位检查，`PROJECT_TOKEN` 留 100 点。改卡的两个 mutation 一次只发一个，前一个回来以后至少隔 1 秒再发下一个，不并发（[GitHub 的建议](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api)）；这只保证碰不到每分钟 2,000 点的那一项，GitHub 另有每分钟约 80 次、每小时约 500 次的内容创建限制（[REST 的限流](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)），一次改几百张卡可能碰上。碰上次级限流，还没发的也先停下。限流和读失败按第 2 节的表认；全量核对不承诺一次做完，见 LLD 4.2 的“规模”。

个人账号下的看板只有这条路：REST 的 Projects 接口和 GraphQL 都被云端会话的代理挡住，`GITHUB_TOKEN` 和 App 的安装令牌都访问不了个人账号的看板。

## 4. 设置比对（`check_settings.py`，从可信副本跑）

| 用途 | 接口 | 凭据 |
| --- | --- | --- |
| 读规则集 | `GET /repos/{repo}/rulesets`、`GET /repos/{repo}/rulesets/{id}`、`GET /repos/{repo}/rules/branches/main` | 云端会话里由代理带上会话的凭据；Owner 本机用 `--token-env` 指定的令牌（LLD 第 8 节）。`bypass_actors` 只返回给对规则集有写权限的调用者（[REST API endpoints for rules](https://docs.github.com/en/rest/repos/rules)），核对过没有以回应里有没有这个字段为准 |
| 读标签、里程碑、仓库设置（`delete_branch_on_merge`、`allow_merge_commit`、`merge_commit_title`、`merge_commit_message`） | `GET /repos/{repo}/labels`、`GET /repos/{repo}/milestones?state=all`、`GET /repos/{repo}` | 同上 |
| 核对角色表里的编号 | `GET /apps/{slug}`（`id`）；`GET /users/{slug}[bot]` 和 `GET /users/kurin0u0`（`id`、`type`） | 同上。四个 App 都不公开，`GET /apps/{slug}` 用这个令牌能不能读到，在设置单上实测（TDD E-2）；`403`、`404` 报“无法验证”（TDD S-13）。`GET /users/kurin0u0` 是公开的 |

`--scope rules` 只发前两行的请求，`--scope ids` 只发第三行的，默认两样都发；退出码和验收怎么用见 [LLD 第 8 节](lld-opus.md#8-设置比对脚本)。

只发 GET。用到真实凭据的时候只从可信副本跑，启动前按 [LLD 第 5 节](lld-opus.md#5-提交-review-的脚本)核对；连 GitHub 跑的时候，脚本启动后自己再查一遍：所在目录按 LLD 第 5 节“认副本”的四行是可信副本，副本干净，HEAD 是 `origin/main` 现在的提交；不满足以 1 退出、不发请求（LLD 第 8 节）。令牌只从 `--token-env` 指定的环境变量读，不读 `GITHUB_TOKEN`、`GH_TOKEN`，不调用 `gh`，任何时候都不打印。`--config-dir` 给的目录里的配置只当数据解析，不导入、不执行。开发时只用录好的回应跑单元测试，不连 GitHub。

规则集只读不写。写规则集由 Owner 在网页上操作：云端会话的代理不放行规则集的写接口，Owner 本机也没有装 `gh`。

## 5. 合并前核对（`merge_check.py`，作者合并前跑）

只发 GET 请求，从可信副本运行（[LLD 第 5 节](lld-opus.md#5-提交-review-的脚本)）。仓库是公开的，默认不带令牌，也不读 `GITHUB_TOKEN` 和别的环境变量（匿名每小时 60 次，跑一次一般十几次；云端会话里，代理会给发往 GitHub 的请求带上会话的凭据，脚本自己照样不带）。给了 `--token-env <变量名>`，才从这个环境变量读令牌，用 `Authorization: Bearer` 带上；这个令牌应当是只能读公开仓库的 fine-grained 令牌（Repository access 选 Public repositories，不加任何权限）。两种方式核对的内容一样，任何时候都不打印令牌。步骤见 [LLD 7.7](lld-opus.md#77-合并前核对)。

| 用途 | 接口 |
| --- | --- |
| 读 `main` 现在的提交，记作 M，和副本的 HEAD、结果里的 `main`（M 的前 12 位，LLD 7.7）比对 | `GET /repos/{repo}/branches/main` |
| 读 `main` 上的角色表，取 `gate_app.app_id` | `GET /repos/{repo}/contents/.github/review-roles.yml?ref=<上一行读到的提交>`，不用本地副本里的 |
| 读工作流 `review-gate.yml` 的编号：`id`、`path` | `GET /repos/{repo}/actions/workflows/review-gate.yml` |
| 读作者那次手动运行 R：`workflow_id`、`path`、`event`、`head_branch`、`head_sha`、`run_attempt`、`status`、`conclusion`、`created_at`、`updated_at` | `GET /repos/{repo}/actions/runs/{run_id}` |
| 读 R 第 1 次执行的 job：正好一个，`run_attempt`（带着的要是 1）、`conclusion`、`started_at`（记作 S），`steps` 里 `重算并写结果` 的 `conclusion` | `GET /repos/{repo}/actions/runs/{run_id}/attempts/1/jobs`（[按执行读 job 的接口](https://docs.github.com/en/rest/actions/workflow-jobs#list-jobs-for-a-workflow-run-attempt)），不用 `filter=latest`：R 被 Re-run 以后，最近一次就不是这一次 |
| 列 `review-gate` 在 M 上、R 建之前 6 小时 10 分钟以来建的运行：`id`、`path`、`status`、`conclusion`、`created_at`、`updated_at`、`run_attempt`、`run_started_at`，还有 `total_count`；R 要在里面、只有一个，和前面读的一致。有运行缺 `run_attempt`（R 也算；不是正整数的也算缺），或者 `run_attempt` 大于 1 却缺 `run_started_at`，是读失败 | `GET /repos/{repo}/actions/workflows/review-gate.yml/runs?head_sha=<main 的提交>&created=>=<R 的 created_at 往前 6 小时 10 分钟，写成 YYYY-MM-DDTHH:MM:SSZ>`，读到最后一页。按 `head_sha`、`created` 这些参数过滤时，GitHub 一次最多给 1,000 个（[workflow runs 的接口](https://docs.github.com/en/rest/actions/workflow-runs)），到了 1,000 认不出是不是截断了：`total_count` 不小于 1,000，“不能合并：运行太多，核对不了”；读到的不同运行的个数要等于 `total_count`，不等就重读一次，还不等是读失败 |
| `updated_at` 不早于 S 的运行（R 除外），读它在列表里那一次执行的 job：`run_attempt`（带着的要等于列表里的）、`conclusion`、`created_at`、`started_at`、`runner_id`、`steps` | `GET /repos/{repo}/actions/runs/{run_id}/attempts/{列表里的 run_attempt}/jobs`（[workflow jobs 的接口](https://docs.github.com/en/rest/actions/workflow-jobs)） |
| 读这个 PR：`state` 要是 `open`，`draft` 要是 `false`，`labels` 里正好有 `风险:普通`、`风险:高` 中的一个；记下 `head.sha`（H）、`head.repo.full_name`、`base.ref`、`title`、`draft` 和标签名，按 LLD 7.5 用 `title`、`body`、`draft` 和标签名算出 `meta`，和结果里的比；`base.ref` 也按 LLD 7.5 换成目标分支的标识，和结果里的 `base` 比 | `GET /repos/{repo}/pulls/{n}` |
| 读 head 上 gate App 写的全部 `review-gate`：`app.id`、`conclusion`、`external_id`、`output.title`、`output.summary` | 先 `GET /repos/{repo}/commits/{sha}/check-suites?app_id={gate_app.app_id}`，再对每个 suite `GET /repos/{repo}/check-suites/{suite_id}/check-runs?check_name=review-gate&filter=all`，和审阅位检查一样（第 2 节） |
| 列打开着的 PR（含 fork 来的）：这个 PR 要正好出现一次，`head.sha`、`head.repo.full_name`、`base.ref`、`title`、`draft` 和标签名（按集合比，不看顺序）都和单独读的一样（`body` 不在这里比）；别的 PR 的 head 都不是 H。`base.sha` 不比（LLD 7.7 第 3 步） | `GET /repos/{repo}/pulls?state=open`，读到最后一页 |
| 最后复核：再读一次 R 和写结果的运行，`run_attempt`、`status`、`conclusion`、`updated_at` 要和列表里的一样；按同样的条件再列一次运行，先按第一次列的规矩认字段（R 和写结果的运行要各正好有一个，有运行缺 `run_attempt`（R 也算；不是正整数的也算缺）、或者 `run_attempt` 大于 1 却缺 `run_started_at`，都是读失败），再比集合和每个运行的这四项（R 和写结果的运行变了按上一项不能合并，别的运行变了是“等一下”）；再读一次 `main`，要还是 M；再读一次这个 PR，要还是 `open`、不是草稿，H、来源仓库、目标分支和 `meta` 都没变 | `GET /repos/{repo}/actions/runs/{run_id}`，写结果的就是 R 时只读一次；`GET /repos/{repo}/actions/workflows/review-gate.yml/runs`，参数和第一次列的一样，读到最后一页；`GET /repos/{repo}/branches/main`；`GET /repos/{repo}/pulls/{n}` |

- 列运行不按 `status` 过滤，读回来以后看 `status` 是不是 `completed`：没跑完的状态不止 `queued` 和 `in_progress`，还有 `requested`、`waiting`、`pending`（[workflow runs 的接口](https://docs.github.com/en/rest/actions/workflow-runs)）。工作流按 `workflow_id` 认，不按名字；`path` 只认 `.github/workflows/review-gate.yml` 和它后面接 `@main`、`@refs/heads/main` 这三种整段的写法（GitHub 的例子里运行的 `path` 带着 `@` 和 ref），实际是哪种以 TDD E-16、E-17 录下的为准。
- 运行和 job 都按执行认：R 只认第 1 次执行，别的运行认列表里的那一次（`run_attempt`），job 都按 `attempts/{n}/jobs` 读；`external_id` 里的 `run` 和 `attempt` 要对上写结果的那一次执行。核对途中有运行被 Re-run 或者新建了运行，出现在最后复核再列一次的回应里的都读得到：R 和写结果的运行按 Re-run 不合并，别的运行是“等一下”，再跑一次脚本从头核对；最后一次列以后才出现的，或者列表里还没显示出来的，检查不到（LLD 7.7 第 3 步）。
- 运行的先后按 job 开始的时间认，不按运行建的时间：GitHub 不保证同一个并发组里先建的先跑（[Control the concurrency of workflows and jobs](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)）。被 `if` 跳过的 job 也可能让运行报成功（[Using conditions to control job execution](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-jobs-with-conditions)），所以“成功跑完了重算”要看 job 和 `重算并写结果` 这一步，不只看运行的结论（LLD 7.7 第 3 步）。
- 这些读不是同一时刻的快照，每一项只代表读它的那一刻：核对途中出现在回应里、又是规定要比的字段的变化都拦得住（PR 列表里的 `body` 不比，正文按 `meta` 比）；两次读之间改了又改回去的、读完以后才改又不在最后复核里重读的，检查不到。规则集是 Active、没有绕过时，`main` 不能强推也不能删，只会往前走，两次直接读到的都是 M，就没观察到它变过；这靠规则集一直有效，不是 GitHub 对几次请求给的保证（LLD 7.7 第 3 步）。
- 任何一个请求报错、分页读不全，都输出“不能合并：读失败”，不当成没有别的运行、没有别的 PR。碰上限流也一样，不等，打印什么时候再跑：`retry-after` 加上回应的 `Date`；`x-ratelimit-remaining` 是 0 时的 `x-ratelimit-reset`；两个都有取晚的；都没有的次级限流（第 2 节的表认出来的），至少过 60 秒，再碰上依次过 120、240、480 秒。作者过了这个时间再跑脚本，不用重新手动运行（LLD 7.7 第 3、5 步）。
