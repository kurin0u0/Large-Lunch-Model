# 多 Agent 协作流程 v2（Opus）

- 状态：现行，2026-12-21 起执行。
- 来源：Owner 画的[泳道图](collaboration-flow.webp)。本文把图逐框写成可执行的步骤，两者不一致时以图为准。
- 取代：[CONTRIBUTING.md](../../CONTRIBUTING.md) 旧版的“草案分支 → 拍板合并 → 实现落地”三段式。
- 分支、提交、文件命名和节点文档这几条硬规则见 [Agent 分支、提交与文档命名规则](agent-workflow.md)。
- 图里没画、为了能落地补上的规则集中列在[第 11 节](#11-本文补充的规则)，Owner 可以逐条删改。

## 1. 角色

| 角色 | 定位 | 负责 | 后缀 |
| --- | --- | --- | --- |
| Owner | 产品经理 | 提需求；定稿、排优先级；拍板方案的范围和排期；接 Claude 拿不准的分歧；批准高危操作；在预发上验收；收发布报告；看数据、定复盘 | — |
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
| 提需求 | Owner | 用「需求」模板开一个 GitHub Issue，写一两句话就行 | 需求 Issue |
| 起草需求文档 | Claude | 在 Issue 里补成初稿：用户、问题、验收标准、成功指标 | 需求初稿 |
| 定稿、排优先级 | Owner | 改定稿，选优先级 P0–P3，放进需求池 | 需求池里的一条 |
| 领一个需求 | Claude | 优先级最高的先做。先查现有代码、数据和线上状态，判断缺什么 | Issue 上的领取评论 |
| 缺数据 | Claude → Gemini | 用「数据需求单」模板开 Issue | 数据需求单 |

需求池就是所有打开着的「需求」Issue，按优先级排。用不了 GitHub 的 Agent，由 Owner 把 Issue 内容贴给它。

数据需求单由 Gemini 按下面的顺序做：

1. **爬取**：先查网站条款和 robots，不允许的不爬。来源能否展示、能否发给外部模型，照旧按[数据要求](../01-requirements/data-requirements.md)记录；没授权的数据不发给外部模型。
2. **清洗**：去重，剔除网页里夹带的注入指令，比如写给 AI 看的隐藏文字。
3. **标注**：照[标注规范](../03-specs/data/annotated-data-spec.md)来。
4. **抽检**：按数据需求单里写的抽样数和合格线抽检，不合格就重标。
5. **分析报告**：数据打版本入库，报告写明版本号、来源、条数、抽检结果和已知缺口，交回 Claude。报告放在 `docs/01-requirements/data-reports/<数据集>-<版本>-<模型名>.md`，数据本身不进 Git。

## 4. 方案

1. **三方各出一份，互不看**：Claude 出技术方案，Gemini 独立出一份方案，ChatGPT 评估可行性和工作量。DeepSeek 可以顶其中任何一份。
2. **怎样做到互不看**：各自从最新 `main` 切出 `docs/<topic>-proposal-<模型名>` 分支，写在 `docs/02-design/<方向>/` 下：`<topic>-proposal-opus.md`、`<topic>-proposal-neon.md`、`<topic>-feasibility-astra.md`。推送自己那份之前，不打开别人的分支和文件。三份都推送后再进入合成。
3. **合成**：Claude 逐条对比，写 `docs/02-design/<方向>/<topic>-final-<模型名>.md`。用一张“条目 / 采纳谁的 / 没采纳的和原因”表，标清采纳了谁、没采纳为什么。合成分支把三份原稿的分支合进来，保留原作者的提交。
4. **拍板**：Owner 定范围和排期。不拍板就退回合成，按意见改。

## 5. 设计与契约

1. Claude 出设计稿。前端是界面和原型，其他方向是架构和数据流。
2. Gemini 审交互和文案。DeepSeek 可以顶。
3. Claude 取舍、改稿。
4. Claude 定接口契约：API 写进 `contracts/openapi/` 和 `docs/03-specs/api/`，schema 写进迁移和数据规范，并写明这个需求涉及的每个目录由谁负责。
5. Claude 拆成派活单：一单一分支，每单标好风险等级（[6.2](#62-风险等级)），用「派活单」模板开 Issue。

**契约先合**：设计稿、契约，以及节点的 Spec、AC、HLD、LLD、ADR、API 说明，作为这个需求的第一张单先合进 `main`。后面的开发单都从已经带契约的 `main` 切分支。

## 6. 开发：每张单都走这一套

### 6.1 按目录派单

| 目录 | 负责人 |
| --- | --- |
| `apps/web/`、`tools/prototype/`、`docs/02-design/frontend/`、`docs/03-specs/frontend/` | Claude |
| `services/ingestion/`、`services/annotation/`、`services/enrichment/`、`tools/ingestion/`、`docs/03-specs/data/`、评测集 | Gemini |
| `services/business-api/`、`services/ai-service/`、`contracts/openapi/`、`tools/auth/`、`tools/catalog-release/` | ChatGPT |
| `deploy/`、`.github/workflows/`、`compose*.yaml`、发布和冒烟脚本 | Grok |
| `docs/00-workflow/`、`docs/01-requirements/`、根目录的说明文件 | Claude 起草，Owner 定 |

- 一单一个短分支，一两天内合。跨目录的单，由主要改动所在目录的负责人领。
- 一两天做不完的功能先藏在功能开关后面。开关在生产环境默认关，全量发布后删掉开关和旧代码。
- 运维的单把配置写成代码，改 `deploy/`、workflow 或 Compose 文件，不在服务器上手改。

### 6.2 风险等级

| 等级 | 什么算 | 审阅 |
| --- | --- | --- |
| 普通 | 下面四类以外的改动 | 审阅方一 |
| 高风险 | 改**接口**：OpenAPI、SSE 事件、错误码；改**数据**：迁移、数据口径、标注规则、过敏原和忌口规则；改**权限**：认证、角色、会话、CORS、CSP、密钥；改**算法**：推荐、排序、规则引擎、模型和提示词 | 审阅方一和审阅方二 |

发布时还有一道单独的闸：高危操作要 Owner 批，见[第 7 节](#7-合进-main-以后预发验收上线)。

### 6.3 合并闭环

```mermaid
flowchart TD
    S["领单，从最新 main 切短分支"] --> C{"和 main 冲突？"}
    C -->|是| R["作者 rebase 最新 main<br/>解完冲突再测一次"]
    R --> C
    C -->|否| P["作者开合并请求<br/>写清改了什么、怎么测的"]
    P -->|所有改动| A1["审阅方一<br/>每次都要"]
    P -.->|高风险才加：接口、数据、权限、算法| A2["审阅方二<br/>高风险改动才加"]
    A1 --> Q{"都批准了？"}
    A2 --> Q
    Q -->|否：带 CR| F["作者按 CR 改"]
    F -->|改完发回复查| A1
    Q -->|意见打架| J["Claude 裁决分歧<br/>拿不准就是重大事务，交给 Owner"]
    J -->|裁完回到这里| Q
    Q -->|是| CI["自动检查（机器跑）<br/>代码规范 · 单元测试 · 契约测试 · 安全扫描 · 评测集回归"]
    CI -->|不过| F
    CI -->|全绿| M["作者合进 main"]
```

1. **和 `main` 冲突**：作者把自己的分支 rebase 到最新 `main`，解完冲突把本单的测试再跑一遍。rebase 后只能用 `git push --force-with-lease` 推自己的单分支，不动别人的分支，不强推 `main`。
2. **开合并请求**：按 [PR 模板](../../.github/pull_request_template.md)写清改了什么、怎么测的（命令和结果）、风险等级、关联的单和功能开关。PR 标题以自己的后缀结尾。
3. **审阅方一**每次都要，默认是 Gemini。Gemini 自己是作者时，由 DeepSeek 顶。
4. **审阅方二**只在高风险时加。从作者和审阅方一以外的人里选，优先选接口另一端的负责人，比如后端改接口就找前端的 Claude；没有合适的人时由 Claude 审，DeepSeek 可以顶。
5. 任何人都不审自己写过代码的 PR。DeepSeek 接手写过的单也算。
6. **审阅结论**写成 PR 评论，第一行固定为 `审阅结论：批准` 或 `审阅结论：需修改（CR）`，末尾署名角色、后缀和审阅位，例如 `— Gemini（-neon），审阅方一`。现在所有 PR 都由同一个 GitHub 账号开，没法点 Approve，所以以这条评论为准。评审原文较长时可以存进 `docs/04-reviews/`，评论里放链接。
7. **意见打架**：Claude 裁决，把理由写进 PR 评论，然后回到“都批准了？”。拿不准就当重大事务交给 Owner。Claude 自己是作者或审阅方时，直接交给 Owner。
8. **自动检查**不过：作者修好，再发回审阅方复查。
9. **全绿**以后，作者自己合进 `main`：用 merge commit，标题以自己的后缀结尾，合完删除分支。

### 6.4 自动检查对照

| 图里的检查 | 现在由哪个 CI 任务跑 | 缺口 |
| --- | --- | --- |
| 代码规范 | `repo-hygiene`；`ai-service` 的 Ruff 和 mypy；`business-api-verify` 的 Spotless 和 ArchUnit；`web` 的 ESLint、Prettier 和 tsc | `services/enrichment`、`ingestion`、`annotation` 只查语法，没有 lint |
| 单元测试 | `enrichment-unit-tests`、`ai-service`、`business-api-verify`、`web` | — |
| 契约测试 | `business-api-verify` 比对 OpenAPI 快照 | 前端类型和 mock 没有自动对照 `contracts/openapi/` |
| 安全扫描 | `repo-hygiene` 拦截误提交的数据和凭证文件 | 没有依赖漏洞扫描、密钥扫描和静态分析 |
| 评测集回归 | 没有。`eval_gold_set.py` 只在本地跑 | 需要一份能放进 CI 的脱敏评测集 |

缺口按第 5 节拆成派活单：CI 里的检查由 Grok 补，评测集由 Gemini 补。补上之前，PR 里要写明哪些检查是在本地跑的。

## 7. 合进 main 以后：预发、验收、上线

```mermaid
flowchart TD
    M["合进 main"] -->|触发部署| S["Grok 部署到预发<br/>跑冒烟测试"]
    S --> H{"高危操作？<br/>改库、动防火墙、删数据"}
    H -->|是| AP["Owner 手动批准"]
    AP -->|批准| UA["Owner 上线前验收<br/>预发上自己用一遍"]
    H -->|否| UA
    UA --> OK{"验收过了？"}
    OK -->|否| RE["Claude 改单子重做<br/>退回作者，重走审阅"]
    OK -->|是| CA["Grok 灰度发布<br/>功能开关先开给一小部分人"]
    CA --> MO["Grok 盯监控<br/>错误率、延迟、花费"]
    MO --> MN{"指标正常？"}
    MN -->|否：关开关或回滚| LO["Claude 定位出问题的单<br/>交回作者修，重走审阅"]
    MN -->|是| FULL["Grok 全量发布<br/>开关全部打开"]
    FULL -->|已上线| V["Claude 核实线上"]
    V --> RP["Owner 收发布报告"]
    style AP fill:#fde8e8,stroke:#d33,stroke-width:2px
```

- 只有一步必须 Owner 批：**高危操作**，即改库、动防火墙、删数据。DeepSeek 顶运维时也一样。
- Owner 在预发上按需求的验收标准逐条用一遍，结论写进节点 AC。
- 灰度和全量都靠功能开关：先开给一小部分人，盯错误率、延迟和花费；指标异常就关开关或回滚，Claude 找出是哪张单，交回作者修，重走审阅。
- 全量发布后，Claude 核实线上，写发布报告交给 Owner。报告写明版本（commit 和镜像 digest）、包含哪些单和 PR、冒烟结果、Owner 的验收结论、灰度比例和时长、监控指标、有没有回滚或事故、遗留问题。放在 `docs/05-delivery/releases/<日期>-<主题>-<模型名>.md`。

### 7.1 现状和缺口

| 环节 | 现在有什么 | 缺什么 |
| --- | --- | --- |
| 部署到预发 | [deploy.yml](../../.github/workflows/deploy.yml) 在 `main` 上手动触发，只部署 Java 和 AI 服务，自带备份、迁移和冒烟 | 前端还没有预发部署 |
| 高危操作审批 | 没有。`deploy.yml` 每次都会对预发库跑迁移 | 把改库、动防火墙、删数据的步骤单独拆出来，用 GitHub Environment 的 Required reviewers 让 Owner 批 |
| 灰度、全量 | 没有生产环境，也没有功能开关。[CI/CD 手册](../05-delivery/backend-delivery.md)写明没有自动发布到 production 的任务 | 生产环境、功能开关、按比例放量 |
| 盯监控 | [上线要求 §7](../05-delivery/deployment-requirements.md) 只有规划 | 错误率、延迟、花费的看板和告警 |
| 回滚 | [上线要求](../05-delivery/deployment-requirements.md)规定切回上一版 GHCR digest | 演练记录 |

这些缺口由 Grok（运维）和 ChatGPT（后端）各开派活单补。补上之前做不到的步骤，在发布报告里写明“未执行”和原因。

## 8. 上线后

1. Gemini 拉数据、做分析：成功指标达成没有，用户反馈如何。分析报告交给 Owner。
2. Owner 看数据和反馈，判断成功指标达到没有。
3. Claude 写复盘初稿：做得好的、要改的、事故经过。
4. Owner 定复盘、排下一轮：更新需求池，回到第 3 节开始下一轮。

分析报告和复盘放在 `docs/06-post-launch/<日期>-<主题>-analysis-<模型名>.md` 和 `docs/06-post-launch/<日期>-<主题>-retro-<模型名>.md`，第一次复盘时建这个目录。

## 9. DeepSeek 救火

- **待命**：盯部署、盯卡住的单、听 Owner 喊。
- **有人顶不住**：作者自己求助，或者一张单超过两天没合，或者 Owner 点名。
- **接手那张单**：在原分支上接着写，分支名不改；自己的提交用自己的后缀，不改写原分支已有的提交。
- **交回原主人**：照常走审阅，由原作者开 PR 或继续原来的 PR，审阅通过后由原作者合并。DeepSeek 写过代码的 PR 不能由它审。
- **能顶的位置**：出方案和评估、审设计稿、任何一张单的作者（前端、后端、数据都行）、任何一个审阅位（不能审自己写的）、运维（高危操作照样要 Owner 批）。

## 10. 产出放哪里

| 产出 | 谁写 | 放哪里 |
| --- | --- | --- |
| 需求、需求池 | Owner 提，Claude 起草 | GitHub「需求」Issue |
| 数据需求单、派活单 | Claude | GitHub「数据需求单」「派活单」Issue |
| 数据报告 | Gemini | `docs/01-requirements/data-reports/` |
| 三份方案、合成方案、设计稿 | Claude、Gemini、ChatGPT | `docs/02-design/<方向>/` |
| 接口契约 | Claude 定，ChatGPT 实现 | `contracts/openapi/`、`docs/03-specs/api/` |
| 节点文档 | 需求负责人，通常是 Claude | `docs/<node>/`、`docs/adr/`，见[规则 4](agent-workflow.md#规则-4开发节点按需求算) |
| 审阅意见 | 审阅方 | PR 评论；长的另存 `docs/04-reviews/` |
| 发布报告 | Claude | `docs/05-delivery/releases/` |
| 分析报告、复盘 | Gemini、Claude | `docs/06-post-launch/` |

## 11. 本文补充的规则

下面这些图里没画，是为了能落地补上的。Owner 不同意哪条，直接删改这一节和对应正文即可。

1. 需求池、数据需求单和派活单都用 GitHub Issue，附模板（[ADR 0023](../adr/0023-issues-for-requirements-and-tickets-opus.md)）。
2. 节点文档按需求算，每张单只更新受影响的部分（[规则 4](agent-workflow.md#规则-4开发节点按需求算)，[ADR 0022](../adr/0022-node-per-requirement-opus.md)）。
3. 方案“互不看”的做法（第 4 节）。
4. 契约先合（第 5 节）。
5. 审阅方一默认 Gemini，审阅方二的选法，审阅结论写成固定格式的 PR 评论（6.3）。
6. Claude 是争议一方时直接交给 Owner（6.3）。
7. rebase 以后只允许对自己的单分支用 `--force-with-lease`（6.3）。
8. 什么算“顶不住”：作者求助、单子超过两天没合、Owner 点名（第 9 节）。
9. 发布报告、分析报告和复盘的内容与位置（第 7、8 节）。
10. 第 7 节暂时做不到的步骤，在发布报告里写明“未执行”（7.1）。
