# 多 Agent 协作流程 v2（Opus）

- 状态：现行，2026-12-21 起执行。
- 来源：Owner 画的[泳道图](collaboration-flow.webp)。本文把图逐框写成可执行的步骤，两者不一致时以图为准。
- 取代：[CONTRIBUTING.md](../../CONTRIBUTING.md) 旧版的“草案分支 → 拍板合并 → 实现落地”三段式。
- 分支、提交、文件命名和节点文档这几条硬规则见 [Agent 分支、提交与文档命名规则](agent-workflow.md)。
- 图里没画、为了能落地补上的规则集中列在[第 11 节](#11-本文补充的规则)：第 1–10 条 Owner 已于 2026-12-25 确认，第 11 条随 [GitHub 原生协作](../github-native-workflow/spec-opus.md)节点验收时确认。
- 承载方式：Issue、标签、里程碑、看板、PR 上的 Review 和 `main` 的规则集，见 [ADR 0024](../adr/0024-role-github-apps-and-native-review-opus.md)、[ADR 0025](../adr/0025-rulesets-board-and-milestones-opus.md)、[ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)。本文写清每一步在 GitHub 上怎么做，GitHub 上的设置出问题时照本文恢复。

## 1. 角色

| 角色 | 定位 | 负责 | 后缀 |
| --- | --- | --- | --- |
| Owner | 产品经理 | 提需求；定稿、排优先级；拍板方案的范围和排期；接 Claude 拿不准或身为当事方的分歧；批准高危操作；在预发上验收；收发布报告；看数据、定复盘 | — |
| Claude | 技术负责人 · 前端 | 起草需求文档；领需求；出技术方案，并把三份方案合成一份；出设计稿、定接口契约、拆派活单；领前端的单；裁决审阅分歧；验收不过或指标异常时定位并退单；核实线上；写复盘初稿 | `-opus` |
| Gemini | 数据 · 评审 | 处理数据需求单（爬取、清洗、标注、抽检、分析报告）；独立出一份方案；审设计稿的交互和文案；默认的审阅方一；领数据、评测的单；上线后拉数据做分析 | `-neon` |
| ChatGPT | 后端 · 算法 | 评估方案的可行性和工作量；领后端、算法的单 | `-astra` |
| Grok | 运维 · 发布 | 领运维的单，配置写成代码；部署预发、跑冒烟；灰度、盯监控、全量发布、回滚 | 首次提交前登记 |
| DeepSeek | 救火队长 | 平时待命，可以顶任何一个位置，见[第 9 节](#9-deepseek-救火) | 首次提交前登记 |

后缀用模型名，不用工具名。表里是各角色现在用的后缀：Antigravity 里的 Gemini 用 `-neon`，Codex 用 `-astra`。换了模型就换后缀，同时更新这张表。

## 2. 全流程一览

```mermaid
flowchart TD
    A["Owner 提需求"] --> B["Claude 起草需求文档<br/>用户、问题、验收标准、指标"]
    B -->|初稿| C["Owner 定稿、排优先级<br/>放进需求池"]
    C --> D["Claude 领一个需求<br/>优先级最高的先做；查代码、数据、线上"]
    D --> E{"缺数据？"}
    E -->|是：数据需求单| F["Gemini 爬取 → 清洗 → 标注 → 抽检 → 分析报告"]
    F -->|数据报告| G
    E -->|否| G["三方各出一份，互不看<br/>Claude 技术方案 · Gemini 独立方案 · ChatGPT 可行性与工作量"]
    G --> H["Claude 逐条对比、合成一份<br/>标清采纳了谁、没采纳为什么"]
    H --> I{"Owner 拍板？<br/>范围、排期"}
    I -->|否| H
    I -->|是| J["Claude 出设计稿 → Gemini 审交互和文案 → Claude 取舍、改稿"]
    J --> K["Claude 定接口契约<br/>API、schema、各目录负责人"]
    K --> L["Claude 拆成派活单<br/>一单一分支，标好风险等级"]
    L -->|按目录派给负责人| M["各自领单开发<br/>一两天内合；没做完的功能先藏在开关后面"]
    M --> N["每张单的合并闭环（第 6 节）"]
    N --> O["合进 main 以后：预发、验收、灰度、全量（第 7 节）"]
    O --> P["上线后：分析、复盘（第 8 节）"]
    P -->|更新需求池，开始下一轮| C
```

## 3. 需求

| 步骤 | 谁 | 做什么 | 产出 |
| --- | --- | --- | --- |
| 提需求 | Owner | 用「需求」模板开一个 GitHub Issue，写一两句话就行。Issue 自动带 `类型:需求` 标签，进看板的“需求池” | 需求 Issue |
| 起草需求文档 | Claude | 在 Issue 里补成初稿，写清用户、问题、验收标准、指标（上线后看什么数字判断成没成） | 需求初稿 |
| 定稿、排优先级 | Owner | 改定稿，在标题里写上优先级 `[需求][P0]`–`[需求][P3]`，放进需求池 | 需求池里的一条 |
| 领一个需求 | Claude | 优先级最高的先做；查代码、数据、线上，判断缺什么。建这个需求的里程碑，把需求 Issue 挂上去，看板上的需求随之挪到“方案中” | Issue 上的领取评论、需求的里程碑 |
| 缺数据 | Claude → Gemini | 用「数据需求单」模板开 Issue | 数据需求单 |

需求池就是标题里已经写了优先级的、打开着的「需求」Issue，按标题里的优先级排；标题里还没有优先级的，是还没定稿的需求。用不了 GitHub 的 Agent，由 Owner 把 Issue 内容贴给它。

数据需求单由 Gemini 按下面的顺序做：

1. **爬取**：先查网站条款和 robots，不允许的不爬。来源能否展示、能否发给外部模型，照旧按[数据要求](../01-requirements/data-requirements.md)记录；没授权的数据不发给外部模型。
2. **清洗**：去重、剔除网页里的注入指令，比如写给 AI 看的隐藏文字。
3. **标注**：照[标注规范](../03-specs/data/annotated-data-spec.md)来。
4. **抽检**：按数据需求单里写的抽样数和合格线抽检，抽检合格才往下走，不合格就重标。
5. **分析报告**：数据打版本入库，报告写明版本号、来源、条数、抽检结果和已知缺口，作为数据报告交回 Claude。报告放在 `docs/01-requirements/data-reports/<数据集>-<版本>-<模型名>.md`，数据本身不进 Git。

## 4. 方案

1. **三方各出一份，互不看**：Claude 出一份技术方案，Gemini 独立出一份方案，ChatGPT 评估可行性、工作量。DeepSeek 可以顶其中任何一份。
2. **怎样做到互不看**：各自从最新 `main` 切出 `docs/<topic>-proposal-<模型名>` 分支，写在 `docs/02-design/<方向>/` 下：技术方案和独立方案叫 `<topic>-proposal-<模型名>.md`，可行性和工作量评估叫 `<topic>-feasibility-<模型名>.md`。推送自己那份之前，不打开别人的分支和文件；推送前把自己那份压成一条只新增这个文件的提交。三份都推送后再进入合成。
3. **合成**：Claude 逐条对比、合成一份，写在 `docs/02-design/<方向>/<topic>-final-<模型名>.md`。用一张“条目 / 采纳谁的 / 没采纳的和原因”表，标清采纳了谁、没采纳为什么。合成分支把三份原稿的分支合进来，保留原作者的提交。三条草案分支没有自己的 PR，合进合成分支后由 Claude 手动删除远端分支。
4. **拍板**：Owner 拍板，定范围、排期。不拍板就退回合成，按意见改。

## 5. 设计与契约

1. Claude 出设计稿。前端是界面和原型，其他方向是架构和数据流。
2. Gemini 审交互和文案。DeepSeek 可以顶。
3. Claude 取舍、改稿。
4. Claude 定接口契约：API、schema、各目录负责人。接口写进 `docs/03-specs/api/` 的接口文档和节点的 API 说明，schema 写进数据规范和节点 LLD，并写明这个需求涉及的每个目录由谁负责。`contracts/openapi/business-api.json` 是后端代码生成的快照，CI 的 `OpenApiTest` 会拿它和运行时生成的接口逐项比对，所以契约单不改它；快照由实现接口的后端单用 `./mvnw -DupdateOpenApi=true verify` 生成，和代码一起提交。Flyway 迁移也跟着后端实现单走。
5. Claude 拆成派活单：一单一分支，标好风险等级（[6.2](#62-风险等级)），用「派活单」模板开 Issue。每张单挂上这个需求的里程碑，打上负责角色的 `角色:*` 标签，再按 6.2 打上 `风险:普通` 或 `风险:高` 中的一个；派活单自动进看板的“待开发”。一个需求一个里程碑，领需求时建，节点完成时关闭。

**契约先合**：设计稿、接口和 schema 的设计文档，以及节点的 Spec、AC、TDD、HLD、LLD、ADR、API 说明，作为这个需求的第一张单先合进 `main`。契约单只改文档和检查这些文档的脚本（`tools/docs/`），不改 OpenAPI 快照和迁移。契约单的派活单打上 `契约单` 标签；Claude 照 Owner 拍板的三份原稿，在派活单的「已拍板的原稿」里逐行登记后缀、文件路径和 blob SHA，每个文件一行，最多三行（[LLD 7.4](../github-native-workflow/lld-opus.md#74-判断步骤)）。后面的开发单都从已经带契约的 `main` 切分支；实现时要改契约，先改文档再改代码。

## 6. 开发：每张单都走这一套

每张单都走这一套：谁写的谁开合并请求、谁合进 main。

### 6.1 按目录派单

Claude 拆完单，按目录派给负责人：Claude 领前端的单，Gemini 领数据、评测的单，ChatGPT 领后端、算法的单，Grok 领运维的单（配置写成代码，一单一分支）。

| 目录 | 负责人 |
| --- | --- |
| `apps/web/`、`tools/prototype/`、`tools/docs/`、`docs/02-design/frontend/`、`docs/03-specs/frontend/` | Claude |
| `services/ingestion/`、`services/annotation/`、`services/enrichment/`、`tools/ingestion/`、`docs/03-specs/data/`、评测集 | Gemini |
| `services/business-api/`、`services/ai-service/`、`contracts/openapi/`、`tools/auth/`、`tools/catalog-release/` | ChatGPT |
| `deploy/`、`.github/workflows/`、`compose*.yaml`、`apps/web/deploy/` | Grok |
| `docs/00-workflow/`、`docs/01-requirements/`、根目录的说明文件 | Claude 起草，Owner 定。每张单按规则 4 追加 `CHANGELOG.md`、更新 `README.md` 不受此限 |

- `scripts/` 按用途归属：`verify-backend.sh`、`backend-e2e.py` 归 ChatGPT，`open-login-chrome.ps1`（采集时登录用）归 Gemini，以后新增的发布和冒烟脚本归 Grok。
- 一单一个短分支，一两天内合；没做完的功能先藏在开关后面。功能开关在生产环境默认关，全量发布后删掉开关和旧代码。
- 跨目录的单，由主要改动所在目录的负责人领。
- 运维的单把配置写成代码，改 `deploy/`、workflow 或 Compose 文件，不在服务器上手改。

### 6.2 风险等级

| 等级 | 什么算 | 审阅 |
| --- | --- | --- |
| 普通 | 下面四类以外的改动 | 审阅方一 |
| 高风险 | 改**接口**：OpenAPI、SSE 事件、错误码；改**数据**：迁移、数据口径、标注规则、过敏原和忌口规则；改**权限**：认证、角色、会话、CORS、CSP、密钥，以及审阅和看板的自动化（`.github/workflows/`、`tools/github/`、角色表、看板和规则集配置，审阅位检查按这些路径核对）；改**算法**：推荐、排序、规则引擎、模型和提示词 | 审阅方一和审阅方二 |

发布时还有一道单独的闸：高危操作要 Owner 批，见[第 7 节](#7-合进-main-以后预发验收上线)。

### 6.3 合并闭环

```mermaid
flowchart TD
    S["领单，从最新 main 切短分支"] --> C{"和 main 冲突？"}
    C -->|是| R["作者 rebase 最新 main<br/>解完冲突再查一次"]
    R --> C
    C -->|否| P["作者开合并请求<br/>写清改了什么、怎么测的"]
    P -->|所有改动| A1["审阅方一<br/>每次都要"]
    P -.->|高风险才加：接口、数据、权限、算法| A2["审阅方二<br/>高风险改动才加"]
    A1 --> Q{"都批准了？"}
    A2 --> Q
    Q -->|否：带 CR| F["作者按 CR 改<br/>改完发回复查"]
    F -->|发回复查| A1
    Q -->|意见打架| J["Claude 裁决分歧<br/>拿不准或是当事方，交给 Owner"]
    J -->|"裁完<br/>回到这里"| Q
    Q -->|是| CI["自动检查（机器跑）<br/>代码规范 · 单元测试 · 契约测试 · 安全扫描 · 评测集回归"]
    CI -->|不过| F
    CI -->|全绿| M["作者合进 main"]
```

1. **和 `main` 冲突**：作者 rebase 最新 `main`，解完冲突再查一次：确认不再冲突，并把本单的测试再跑一遍。rebase 后只能用 `git push --force-with-lease` 推自己的单分支，不动别人的分支，不强推 `main`。
2. **作者开合并请求**：按 [PR 模板](../../.github/pull_request_template.md)写清改了什么、怎么测的（命令和结果）、风险等级、关联的单和功能开关。PR 标题以自己的后缀结尾，正文写 `Closes #<派活单号>`；关闭关键字只写在 PR 正文里，PR 标题和提交信息里都不写，否则审阅位检查判不过。PR 挂上同一个里程碑，打上自己的 `角色:*` 标签和一个风险标签，风险不低于派活单；没有派活单的小单按 6.2 自己定。审阅位检查以 PR 的风险标签为准。看板上的派活单随 PR 自动移动：草稿时在“开发中”，标记可审阅后到“审阅中”。
3. **审阅位**：先排除所有在这个 PR 里提交过代码的角色，包括原作者和接手过的 DeepSeek；合并提交也算提交过代码。契约单合入的三份方案原稿不算：原稿在 Owner 拍板时已经看过，写过原稿的角色仍然可以审这张单。只算登记在契约单派活单「已拍板的原稿」里的那几份；审阅方批准前，对照 Owner 拍板的记录核对 `review-gate` 摘要里列出的例外，在审阅结论里列出核对过的提交、文件路径和 blob SHA；批准以后登记改了，要重新核对。审阅方一对所有改动每次都要，按 Gemini → DeepSeek → Claude → ChatGPT 的顺序，取第一个没被排除的。审阅方二高风险改动才加（高风险才加：接口、数据、权限、算法，见 6.2），从排除后剩下、又不是审阅方一的角色里选：优先接口另一端或该领域的负责人，比如后端改接口就找前端的 Claude；没有合适的就按 Claude → ChatGPT → DeepSeek → Grok 顺延。还没登记、没有审阅身份的角色（现在是 Grok 和 DeepSeek）跳过，顺延到下一位。都被排除时由 Owner 指定。
4. 任何人都不审自己写过代码的 PR。DeepSeek 接手写过的单也算。
5. **审阅结论**用审阅方自己角色的 GitHub App 提交成 PR 的 Review（[ADR 0024](../adr/0024-role-github-apps-and-native-review-opus.md)）：事件选 Approve 或 Request changes，正文第一行固定为 `审阅结论：批准` 或 `审阅结论：需修改（CR）`，和事件一致，末尾署名角色、后缀和审阅位，例如 `— Gemini（-neon），审阅方一`。逐行意见写成 Review 里的行内评论。用不了 GitHub 的 Agent，由 Owner 本机上的 Claude 用该角色的 App 代为提交。Review 留在 PR 上；很长或要离线保存的另存 `docs/04-reviews/`，要在批准之前存，因为批准以后的新提交会让批准作废。审阅方开始审阅时记下 PR 当前 head 的完整 SHA，Review 绑定这个提交。过渡期：规则集第二步生效之前（两种情况见[节点 LLD 第 10 节](../github-native-workflow/lld-opus.md#10-切换与回退)），照旧写成同样格式的 PR 评论也算。
6. **都批准了？否：带 CR**：任何一位审阅方给出“需修改（CR）”，作者按 CR 改，改完发回复查。复查发给提出 CR 的审阅方；高风险单里，改动碰到另一位审阅方看过的部分时，也一并发回。直到每个审阅位最新的一条结论都是“批准”。规则集第二步生效后，审阅位检查只认当前 head 上的批准：有新提交以后，审阅方要对新的 head 重新批。
7. **意见打架**：Claude 裁决分歧，把理由写进 PR 评论。拿不准或是当事方，交给 Owner：当事方指 Claude 自己是这个 PR 的作者或审阅方。裁完回到这里，也就是回到“都批准了？”重新判断。
8. **自动检查（机器跑）不过**：作者修好，再发回审阅方复查。
9. **全绿以后，作者合进 `main`**：用 merge commit，标题以自己的后缀结尾，标题和正文都不写关闭关键字；合完删除分支，看一眼关掉的只有 PR 关联的单。规则集第二步生效后，合并前先勾好 PR 模板里的自查（之后不再改 PR 正文：勾选会改结果里的指纹），再按 [LLD 7.7](../github-native-workflow/lld-opus.md#77-合并前核对) 在 Actions 页对 `main` 手动运行一次 `review-gate`（不用 Re-run），跑完以后从可信副本（只用来跑这类脚本的干净 `main` clone）跑只读的 `tools/github/merge_check.py` 核对，输出“可以合并”才合。输出“等一下”的（有运行没跑完，或者核对的时候又有运行），等它们结束再跑一次脚本，脚本自己读失败（包括碰上限流）的，过一会儿再跑一次脚本，都不重新手动运行；输出“不能合并”或者手动运行没成功的，按 LLD 7.7 第 5 步分情况处理：PR 还在变、还是草稿，或者结果算完以后改过标题、正文、草稿状态或标签的，等它不再变，从头再来；要重新手动运行的（结果过期、认不准，`main` 已更新，额度恢复以后），第一次也算，一共最多三次；有提交容量异常、上面还有通过没改完的，全仓库先暂停合并，按 [LLD 7.3](../github-native-workflow/lld-opus.md#73-每次运行怎么算) 第 6 步恢复；别的情况不合并，交给 Owner。`main` 的规则集挡住没走 PR、CI 没过、不是 merge commit 的合并，第二步生效后也挡住对话没解决、审阅位检查没过（批准不够、风险标签不对）的合并（[ADR 0025](../adr/0025-rulesets-board-and-milestones-opus.md)）。PR 里有别的角色的提交时（比如合入了三份方案原稿，或 DeepSeek 接手写过），不能用 squash，以免抹掉原作者的提交。

### 6.4 自动检查对照

| 图里的检查 | 现在由哪个 CI 任务跑 | 缺口 |
| --- | --- | --- |
| 代码规范 | `repo-hygiene`；`ai-service` 的 Ruff 和 mypy；`business-api-verify` 的 Spotless 和 ArchUnit；`web` 的 ESLint、Prettier 和 tsc | `services/enrichment`、`ingestion`、`annotation` 和 `tools/` 只查语法，没有 lint |
| 单元测试 | `enrichment-unit-tests`、`ai-service`、`business-api-verify`、`web` | `services/ingestion`、`services/annotation` 和 `tools/` 在 CI 里没有单元测试 |
| 契约测试 | `business-api-verify` 比对 OpenAPI 快照；`mysql-migrations` 在真实 MySQL 8.4 上按顺序执行全部迁移，校验表结构和约束 | 前端类型和 mock 没有自动对照 `contracts/openapi/` |
| 安全扫描 | `repo-hygiene` 拦截误提交的数据和凭证文件 | 没有依赖漏洞扫描、密钥扫描和静态分析 |
| 评测集回归 | 没有。`eval_gold_set.py` 只在本地跑 | 需要一份能放进 CI 的脱敏评测集 |

缺口按第 5 节拆成派活单：CI 里的检查由 Grok 补，评测集由 Gemini 补。补上之前，PR 里要写明哪些检查是在本地跑的。

另有一个 `review-gate` 任务核对审阅位：只认当前 head 上的批准，写过代码的角色批准不算，风险标签不低于派活单，高风险要两个不同角色批准。它只跑 `main` 上审过的代码，每次按当前状态列出所有打开着的 PR，额度够就都细算，不够按规则分批（[LLD 7.3](../github-native-workflow/lld-opus.md#73-每次运行怎么算)），结果由专用的 `large-lunch-gate` App 报告：PR 改不了它的程序，也伪造不了它的结果；PR 改 relay 改不了检查怎么算，只能让结果更新得慢，所以改审阅和看板自动化的单算高风险（6.2，[ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)）。它不属于图上的五类检查，规则集第二步把它设为必过（[ADR 0025](../adr/0025-rulesets-board-and-milestones-opus.md)）。

## 7. 合进 main 以后：预发、验收、上线

合进 main 以后：预发、验收，再一路到上线；红框那一步要 Owner 批。

```mermaid
flowchart TD
    M["合进 main"] -->|触发部署| S["Grok 部署到预发<br/>跑冒烟测试"]
    S --> H{"高危操作？"}
    H -->|"是：<br/>改库、动防火墙、删数据"| AP["Owner 手动批准"]
    AP -->|批准| UA["Owner 上线前验收<br/>预发上自己用一遍"]
    H -->|否| UA
    UA --> OK{"验收过了？"}
    OK -->|否| RE["Claude 改单子重做<br/>退回作者，重走审阅"]
    OK -->|是：验收通过| CA["Grok 灰度发布<br/>功能开关先开给一小部分人"]
    CA --> MO["Grok 盯监控<br/>错误率、延迟、花费"]
    MO --> MN{"指标正常？"}
    MN -->|否：关开关或回滚| LO["Claude 定位出问题的单<br/>交回作者修，重走审阅"]
    MN -->|是| FULL["Grok 全量发布<br/>开关全部打开"]
    FULL -->|已上线| V["Claude 核实线上"]
    V --> RP["Owner 收发布报告"]
    style AP fill:#fde8e8,stroke:#d33,stroke-width:2px
```

1. **触发部署**：合进 `main` 以后，Grok 部署到预发，跑冒烟测试。现在要在 `main` 上手动触发，见 7.1。
2. **高危操作**：冒烟通过后，判断这次发布有没有改库、动防火墙、删数据。有就必须 Owner 手动批准，DeepSeek 顶运维时也一样。这是唯一必须 Owner 批的发布步骤，任何时候都不能跳过，也不能记为“未执行”。在拆出单独的审批任务之前，Grok 先在 PR 或派活单里写明要做哪些高危操作，Owner 回复批准以后再执行。
3. **上线前验收**：Owner 在预发上自己用一遍，按需求的验收标准逐条过，结论写进节点 AC。
4. **验收过了？否**：Claude 改单子重做：退回作者，重走审阅（按第 6 节审阅、合并），再重新部署到预发验收。
5. **灰度发布**：验收通过后，Grok 把功能开关先开给一小部分人，盯监控：错误率、延迟、花费。
6. **指标正常？否**：Grok 关开关或回滚。Claude 定位出问题的单，交回作者修，重走审阅。
7. **全量发布**：指标正常就由 Grok 把开关全部打开。已上线以后，Claude 核实线上，写发布报告交给 Owner，Owner 收发布报告。报告写明版本（commit 和镜像 digest）、包含哪些单和 PR、冒烟结果、高危操作和批准记录、Owner 的验收结论、灰度比例和时长、监控指标、有没有回滚或事故、遗留问题。放在 `docs/05-delivery/releases/<日期>-<主题>-<模型名>.md`。

### 7.1 现状和缺口

| 环节 | 现在有什么 | 缺什么 |
| --- | --- | --- |
| 部署到预发 | [deploy.yml](../../.github/workflows/deploy.yml) 只能在 `main` 上手动触发，跑在 VPS 上带 `large-lunch-staging` 标签的 self-hosted runner 上。[deploy/staging.sh](../../deploy/staging.sh) 先备份数据库、跑迁移，再更新 Java、AI 服务和 Nginx 并冒烟 | 合进 `main` 后不会自动触发；前端还没有预发部署 |
| 高危操作审批 | 部署任务用了 `staging` environment，按 [CI/CD 手册](../05-delivery/backend-delivery.md)应由负责人审批，所以每次预发部署（包括其中的迁移）都要整体批准 | 改库、动防火墙、删数据还没有从常规部署里拆出来单独审批；拆出来之前按第 7 节第 2 步由 Owner 书面批准 |
| 灰度、全量 | 没有生产环境，也没有功能开关。[CI/CD 手册](../05-delivery/backend-delivery.md)写明没有自动发布到 production 的任务 | 生产环境、功能开关、按比例放量 |
| 盯监控 | [上线要求 §7](../05-delivery/deployment-requirements.md) 只有规划 | 错误率、延迟、花费的看板和告警 |
| 回滚 | `deploy/staging.sh` 在启动或冒烟失败时自动切回上一次成功的镜像 digest（`last-good`）；[上线要求](../05-delivery/deployment-requirements.md)规定回滚时切回上一版 GHCR digest | 手动回滚入口、数据和开关的回滚方案、恢复演练记录 |

这些缺口由 Grok（运维）和 ChatGPT（后端）各开派活单补。补上之前做不到的步骤，在发布报告里写明“未执行”和原因。**高危操作的 Owner 批准除外**，它永远不能跳过。

## 8. 上线后

1. Gemini 拉数据、做分析，看指标达成、用户反馈，写成分析报告交给 Owner。
2. Owner 看数据和反馈：成功指标达到没。
3. Claude 写复盘初稿：做得好的、要改的、事故经过。
4. Owner 定复盘、排下一轮：更新需求池。然后回到需求池，开始下一轮（第 3 节）。

分析报告和复盘放在 `docs/06-post-launch/<日期>-<主题>-analysis-<模型名>.md` 和 `docs/06-post-launch/<日期>-<主题>-retro-<模型名>.md`，第一次复盘时建这个目录。

## 9. DeepSeek 救火

- **待命**：盯部署、盯卡住、听 Owner 喊，也就是看着部署和卡住的单，Owner 喊了就上。
- **有人顶不住**：作者自己求助，或者一张单超过两天没合，或者 Owner 点名。等前置单、等审阅或等 Owner 批准的时间不算在两天里。
- **接手那张派活单**：在原分支上接着写，分支名不改；自己的提交用自己的后缀，不改写原分支已有的提交。
- **交回原主人**：照常走审阅，由原作者开 PR 或继续原来的 PR，审阅通过后由原作者合并。DeepSeek 写过代码的 PR 不能由它审。
- **可顶**：出方案、评估；审设计稿；任一张单的作者（前端、后端、数据都行）；任一审阅位（不能审自己写的）；运维（高危操作同样要 Owner 批）。

## 10. 产出放哪里

| 产出 | 谁写 | 放哪里 |
| --- | --- | --- |
| 需求、需求池 | Owner 提，Claude 起草 | GitHub「需求」Issue |
| 数据需求单、派活单 | Claude | GitHub「数据需求单」「派活单」Issue |
| 数据报告 | Gemini | `docs/01-requirements/data-reports/` |
| 三份方案、合成方案、设计稿 | Claude、Gemini、ChatGPT | `docs/02-design/<方向>/` |
| 接口和 schema 的设计（契约） | Claude | `docs/03-specs/api/`、`docs/<node>/api-<模型名>.md`、`docs/<node>/lld-<模型名>.md` |
| OpenAPI 快照、Flyway 迁移 | ChatGPT，随后端实现单提交 | `contracts/openapi/`、`services/business-api/**/db/migration/` |
| 节点文档 | 需求负责人，通常是 Claude | `docs/<node>/`、`docs/adr/`，见[规则 4](agent-workflow.md#规则-4开发节点按需求算) |
| 审阅意见 | 审阅方 | PR 上的 Review，用自己角色的 App 提交；很长或要离线保存的另存 `docs/04-reviews/` |
| 进度 | Claude 维护，人人可看 | GitHub Projects 看板和里程碑 |
| 发布报告 | Claude | `docs/05-delivery/releases/` |
| 分析报告、复盘 | Gemini、Claude | `docs/06-post-launch/` |

## 11. 本文补充的规则

下面这些图里没画，是为了能落地补上的。第 1–10 条 Owner 已于 2026-12-25 确认；第 11 条是 GitHub 原生协作节点加的，第 4 条里的“和检查这些文档的脚本”也是这个节点补的，和第 5 节的正文一致，两处都待 Owner 验收时确认。以后要改，照常开单，改这一节和对应正文。

1. 需求池、数据需求单和派活单都用 GitHub Issue，附模板；Owner 定稿时在需求标题里写上优先级，例如 `[需求][P1]`（[ADR 0023](../adr/0023-issues-for-requirements-and-tickets-opus.md)）。
2. 节点文档按需求算，每张单只更新受影响的部分；纯文档、流程或本地工具类、不上线部署的节点，合进 `main`、Owner 验收、九项齐全即算完成（[规则 4](agent-workflow.md#规则-4开发节点按需求算)，[ADR 0022](../adr/0022-node-per-requirement-opus.md)）。
3. 方案“互不看”的做法，以及合成后删除三条草案分支（第 4 节）。
4. 契约先合：契约单只改文档和检查这些文档的脚本（`tools/docs/`），OpenAPI 快照和迁移跟着后端实现单走（第 5 节）。
5. 审阅位的选法（先排除写过代码的人，再按顺序取；契约单合入的方案原稿不算）、高风险单的复查范围、审阅结论的固定格式（6.3）。
6. rebase 以后只允许对自己的单分支用 `--force-with-lease`（6.3）。
7. PR 里有别的角色的提交时不能 squash（6.3）。
8. 什么算“顶不住”：作者求助、单子超过两天没合（等待的时间不算）、Owner 点名（第 9 节）。
9. 发布报告、分析报告和复盘的内容与位置（第 7、8 节）。
10. 第 7 节暂时做不到的步骤，在发布报告里写明“未执行”；高危操作的 Owner 批准除外，永远不能跳过（7.1）。
11. GitHub 上的承载方式：Issue 的类型、角色标签，派活单和 PR 各带一个风险标签、PR 不低于派活单；一个需求一个里程碑，领需求时建；看板的六列和自动同步；各角色的 App 提交绑定审阅提交的 Review，还没登记的角色选审阅位时跳过；`main` 的规则集分两步上、只允许 merge commit，加上 `review-gate` 审阅位检查，改审阅和看板自动化的单算高风险；带凭据的自动任务只跑 `main` 上审过的代码，每次按当前状态全量列出，额度够就都细算，不够按规则分批（[ADR 0024](../adr/0024-role-github-apps-and-native-review-opus.md)、[ADR 0025](../adr/0025-rulesets-board-and-milestones-opus.md)、[ADR 0026](../adr/0026-credentials-only-in-reviewed-main-opus.md)）。这一条待 Owner 在节点验收时确认。
