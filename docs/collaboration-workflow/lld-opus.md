# LLD：多 Agent 协作流程 v2（Opus）

本节点只改文档、模板和一个检查脚本，没有类、SQL、迁移和错误码。下面写的是流程落到文件和 Git 操作上的细节。

## 1. 文件清单

| 文件 | 改动 |
| --- | --- |
| `docs/00-workflow/collaboration-process-opus.md` | 新增，流程正文 |
| `docs/00-workflow/collaboration-flow.webp` | 新增，Owner 的原图 |
| `docs/00-workflow/agent-workflow.md` | 规则 3、规则 4、示例、推送前检查 |
| `CONTRIBUTING.md` | §1–§6 按新流程改写 |
| `AGENTS.md` | 四条硬规则和合并闭环摘要 |
| `docs/README.md` | 目录表、00 节、节点文档链接、新文档放哪里 |
| `CHANGELOG.md` | 说明改为按需求记；顶部加「未发布」；本节点条目 |
| `README.md` | 本节点小节；协作规则两条；文档表一行 |
| `.github/pull_request_template.md` | 新增 |
| `.github/ISSUE_TEMPLATE/config.yml`、`1-requirement.yml`、`2-data-request.yml`、`3-work-ticket.yml` | 新增 |
| `tools/docs/check_workflow_docs.py` | 新增，见第 8 节 |
| `docs/adr/0021`–`0023` | 新增 |
| `docs/04-reviews/collaboration-workflow-review-neon.md` | 新增，第一轮审阅原文（Antigravity） |
| `docs/collaboration-workflow/review-resolution-opus.md` | 新增，审阅意见处理记录 |

## 2. Issue 模板

| 模板 | 标题前缀 | 字段（id） |
| --- | --- | --- |
| 需求 | `[需求] ` | `ask` 想要什么（必填）、`users` 用户、`problem` 问题、`acceptance` 验收标准、`metrics` 成功指标 |
| 数据需求单 | `[数据] ` | `requirement` 所属需求（必填）、`need` 要什么数据（必填）、`sources` 来源和条款核对、`annotation` 标注规范、`spot-check` 抽检（必填）、`delivery` 交付、`compliance` 四项合规勾选 |
| 派活单 | `[单] ` | `requirement` 所属需求和节点（必填）、`owner` 负责人（必填）、`paths` 涉及目录、`task` 要做什么（必填）、`done` 完成标准、`risk` 风险等级（普通 / 高风险，必填）、`risk-areas` 高风险类别（接口、数据、权限、算法，可多选）、`dangerous` 高危操作、`flag` 功能开关、`branch` 分支名、`depends` 依赖 |

- 用标题前缀区分类型，不依赖标签，仓库里不用先建标签。
- 优先级写在标题里：Owner 定稿时把 `[需求] …` 改成 `[需求][P0] …` 到 `[需求][P3] …`。需求池 = 标题里写了优先级、打开着的「需求」Issue，按标题里的优先级排；标题只有 `[需求]` 的还没定稿。
- 领取：在 Issue 下评论 `领取：<角色>（-后缀）`，先到先得。DeepSeek 接手时评论 `接手：DeepSeek，原作者 <角色>`。

## 3. PR

- 模板分节：关联、改了什么、怎么测的、风险等级、高危操作、功能开关、节点文档、审阅、自查。
- 审阅结论评论的格式：

```text
审阅结论：批准
（意见正文）
— Gemini（-neon），审阅方一
```

```text
审阅结论：需修改（CR）
1. 文件:行号 问题与建议
— ChatGPT（-astra），审阅方二
```

- Claude 裁决：评论第一行 `裁决：采纳 <角色> 的意见` 或 `裁决：交 Owner`，后面写理由。
- 合并条件：每个审阅位最新的一条结论都是“批准”，并且 CI 全绿。
- 关联一栏只填派活单：`Closes #<派活单号>`。填了需求 Issue，合并这张单时 GitHub 会把整个需求关掉。没有派活单的小单写“无”。

## 4. 审阅位怎么配

1. 先列排除名单：所有在这个 PR 里提交过代码的角色，包括原作者和接手过的 DeepSeek。契约单合入的三份方案原稿不算，写过原稿的角色不因此被排除；只看为这张单本身写的提交。
2. 审阅方一：按 Gemini → DeepSeek → Claude → ChatGPT 的顺序，取第一个不在排除名单里的。
3. 风险等级是高风险时加审阅方二，从排除名单和审阅方一以外的角色里选：
   1. 改接口时，优先接口另一端的负责人（后端改接口找 Claude，前端要求改接口找 ChatGPT）。
   2. 改数据、权限、算法时，优先该领域的负责人：数据找 Gemini，后端的权限和算法找 ChatGPT，前端的会话和 CSP 找 Claude。
   3. 上面的人选不可用时，按 Claude → ChatGPT → DeepSeek → Grok 的顺序取第一个可用的。
4. 都取不到时由 Owner 指定。
5. 判断风险等级时可以参考下面第二张表，最后以作者在模板里的勾选为准，审阅方可以要求升级。

| 场景 | 排除 | 审阅方一 | 审阅方二（高风险时） |
| --- | --- | --- | --- |
| Claude 写前端，普通 | Claude | Gemini | — |
| ChatGPT 改接口 | ChatGPT | Gemini | Claude（接口另一端） |
| Gemini 写的数据单，DeepSeek 接手写过 | Gemini、DeepSeek | Claude | ChatGPT（顺延） |
| Claude 写的单改了接口，DeepSeek 接手写过 | Claude、DeepSeek | Gemini | ChatGPT（接口另一端） |
| Claude 的契约单，合入了三份方案原稿，改了接口 | Claude（原稿不算） | Gemini | ChatGPT（接口另一端） |

| 改动路径 | 通常算 |
| --- | --- |
| `contracts/openapi/**`、`docs/03-specs/api/**`、SSE 事件和错误码定义 | 高风险：接口 |
| `services/business-api/**/db/migration/**`、`services/enrichment/rules/**`、`docs/03-specs/data/**` | 高风险：数据 |
| 认证、角色、会话、CORS、CSP 和安全头（`apps/web/deploy/security-headers.conf`、`apps/web/deploy/nginx.conf`、`deploy/nginx.conf`）、密钥配置 | 高风险：权限 |
| 推荐和排序逻辑、`services/ai-service/**` 里的模型和提示词 | 高风险：算法 |
| 其他 | 普通 |

## 5. 分支与 Git 操作

```bash
# 领单
git fetch origin && git switch -c feat/42-dish-filter-opus origin/main

# 和 main 冲突
git fetch origin && git rebase origin/main
# 解完冲突，把本单的测试再跑一遍
git push --force-with-lease origin feat/42-dish-filter-opus

# 审阅都批准、CI 全绿以后由作者合并 PR（merge commit，标题带自己的后缀）
gh api -X PUT repos/kurin0u0/Large-Lunch-Model/pulls/42/merge \
  -f merge_method=merge -f commit_title="merge: integrate dish filter (#42)-opus"
```

在 GitHub 网页上合并时选 Create a merge commit，把合并提交标题改成同样的格式。PR 里有别的角色的提交时不能选 squash。仓库开了“合并后自动删除分支”（2026-12-21 核实），PR 的远端分支合并后会自动删；本地分支，以及没开 PR 的方案草案分支，要自己删（`git branch -d <分支>`、`git push origin --delete <草案分支>`）。不在本地合并后直接推 `main`。

## 6. CHANGELOG

- 顶部固定一节 `## 未发布`。每张单在这一节的末尾加一行：`- <新增/变更/修复/移除>：<一句话>（#PR，节点 <node>）`。只在末尾追加，减少冲突。
- 全量发布时，把属于这个节点的行移到新的标题 `## <日期> · <节点名> · <模型名>` 下面，并加一行 `- 节点文档：docs/<node>/`。
- 不属于任何需求的小单，括号里写 `无节点`，在下一次发布时随最近的节点一起移走，或者单独成节。
- 不上线部署的节点（纯文档、流程或本地工具，比如本节点），合并时直接写在节点标题下，不经过「未发布」。

## 7. 功能开关、发布报告与复盘

- 功能开关：仓库还没有开关机制，由运维和后端另开单实现。在此之前，开关名先按 `<方向>.<功能>` 命名（例如 `web.dish-filter`），写进 PR 和节点 LLD，生产默认关，全量发布后删除开关和旧代码。
- 发布报告的固定小节：版本（commit、镜像 digest）、包含的单和 PR、预发冒烟、高危操作与批准记录、Owner 验收结论、灰度比例和时长、监控指标（错误率、延迟、花费）、回滚或事故、遗留问题、未执行的步骤和原因。
- 复盘的固定小节：目标和成功指标达成情况、做得好的、要改的、事故经过（时间线）、下一轮进需求池的条目。

## 8. 检查脚本

`tools/docs/check_workflow_docs.py`，标准库加 PyYAML。解析 Issue 模板要用 PyYAML，没装时这一项报错；加 `--skip-yaml` 可以跳过这一项，脚本会打印警告。

| 检查 | 做法 |
| --- | --- |
| 链接 | 遍历 Markdown（默认 `git ls-files -z` 列出的所有已跟踪 `*.md`），跳过代码块和行内代码；路径和锚点先做 URL 解码；相对路径要存在；指向 `.md` 的 `#锚点` 按 GitHub 规则从标题生成后比对 |
| 流程图在正文里 | 脚本里逐字转录了原图的 132 处文字：框、判断、带字的连线和泳道名。“你”“我”写成 Owner，只写“是”“否”“批准”的分支标签不算。每一处都要出现在流程文档的正文里，也就是去掉代码块和 mermaid 图、链接只留文字、去掉 ` 和 ** 标记以后。很短的文字连同上下文一起找，例如“不过”要以“自动检查（机器跑）不过”出现 |
| 流程图在 mermaid 图里 | 原图两块灰底区域（每张单的合并闭环、合进 main 以后）的 54 处文字，还要分别出现在 6.3 和第 7 节的 mermaid 图里；标签里为排版加的 `<br/>` 换行不算字 |
| 旧规则 | 规则文件和流程文档里不再出现已被取代的说法，以及第一轮审阅查出的误读，例如“每次合并 `main` 都是一个开发节点”“拿不准就是重大事务” |
| 模板 | PR 模板有九个必需的小节；`config.yml` 和三个 Issue 表单按 GitHub 要求的结构校验：顶层字段、每一项的 `type` 和 `attributes.label`、下拉和勾选的选项、`id` 不重复；表单还要有标题前缀和流程用到的字段。YAML 解析失败时报错，不会崩溃 |

读不了的文件（不存在、没有权限、是目录或不是 UTF-8）记成“cannot read”，每项检查对同一个文件只记一次，脚本不会崩溃；Issue 模板读得了但 YAML 解析失败时记成“cannot parse”。命令行传入仓库外的文件时按原路径显示。

退出码 0 为通过，1 为有问题。本节点没有把它接进 CI；接进 `repo-hygiene` 时要先装 PyYAML。

## 9. 并发与冲突

- 两个角色抢同一张单：以 Issue 上第一条领取评论为准。
- 多张单同时改 `CHANGELOG.md`：都只在「未发布」末尾追加一行，冲突时由后合并的作者 rebase 解决。
- 节点文档被多张单同时更新：契约单之后，每张单只改自己相关的小节；冲突照第 5 节 rebase。
