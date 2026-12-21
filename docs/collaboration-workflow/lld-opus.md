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

## 2. Issue 模板

| 模板 | 标题前缀 | 字段（id） |
| --- | --- | --- |
| 需求 | `[需求] ` | `ask` 想要什么（必填）、`users` 用户、`problem` 问题、`acceptance` 验收标准、`metrics` 成功指标、`priority` 优先级（未定 / P0–P3）、`final` Owner 已定稿 |
| 数据需求单 | `[数据] ` | `requirement` 所属需求（必填）、`need` 要什么数据（必填）、`sources` 来源和条款核对、`annotation` 标注规范、`spot-check` 抽检（必填）、`delivery` 交付、`compliance` 三项合规勾选 |
| 派活单 | `[单] ` | `requirement` 所属需求和节点（必填）、`owner` 负责人（必填）、`paths` 涉及目录、`task` 要做什么（必填）、`done` 完成标准、`risk` 风险等级（必填）、`dangerous` 高危操作、`flag` 功能开关、`branch` 分支名、`depends` 依赖 |

- 用标题前缀区分类型，不依赖标签，仓库里不用先建标签。
- 需求池 = 标题以 `[需求]` 开头、打开着、勾了“Owner 已定稿”的 Issue，按 `priority` 排。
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

## 4. 审阅位怎么配

1. 审阅方一 = Gemini；如果 Gemini 在这个 PR 里写过代码，改为 DeepSeek。
2. 风险等级是高风险时加审阅方二，从作者和审阅方一以外选：
   1. 改接口时，选接口另一端的负责人（后端改接口找 Claude，前端要求改接口找 ChatGPT）。
   2. 改数据、权限、算法时，选该目录的负责人。
   3. 以上人选写过这个 PR 的代码，就由 Claude 担任；Claude 也写过，就由 DeepSeek 担任。
3. 判断风险等级时可以参考下表，最后以作者在模板里的勾选为准，审阅方可以要求升级。

| 改动路径 | 通常算 |
| --- | --- |
| `contracts/openapi/**`、`docs/03-specs/api/**`、SSE 事件和错误码定义 | 高风险：接口 |
| `services/business-api/**/db/migration/**`、`services/enrichment/rules/**`、`docs/03-specs/data/**` | 高风险：数据 |
| 认证、角色、会话、CORS、CSP、`deploy/security-headers.conf`、密钥配置 | 高风险：权限 |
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

在 GitHub 网页上合并时选 Create a merge commit，把合并提交标题改成同样的格式。仓库开了“合并后自动删除分支”，不用手动删。不在本地合并后直接推 `main`。

## 6. CHANGELOG

- 顶部固定一节 `## 未发布`。每张单在这一节的末尾加一行：`- <新增/变更/修复/移除>：<一句话>（#PR，节点 <node>）`。只在末尾追加，减少冲突。
- 全量发布时，把属于这个节点的行移到新的标题 `## <日期> · <节点名> · <模型名>` 下面，并加一行 `- 节点文档：docs/<node>/`。
- 不属于任何需求的小单，括号里写 `无节点`，在下一次发布时随最近的节点一起移走，或者单独成节。

## 7. 功能开关、发布报告与复盘

- 功能开关：仓库还没有开关机制，由运维和后端另开单实现。在此之前，开关名先按 `<方向>.<功能>` 命名（例如 `web.dish-filter`），写进 PR 和节点 LLD，生产默认关，全量发布后删除开关和旧代码。
- 发布报告的固定小节：版本（commit、镜像 digest）、包含的单和 PR、预发冒烟、高危操作与批准记录、Owner 验收结论、灰度比例和时长、监控指标（错误率、延迟、花费）、回滚或事故、遗留问题、未执行的步骤和原因。
- 复盘的固定小节：目标和成功指标达成情况、做得好的、要改的、事故经过（时间线）、下一轮进需求池的条目。

## 8. 检查脚本

`tools/docs/check_workflow_docs.py`，只用标准库，有 PyYAML 时额外解析 Issue 模板。

| 检查 | 做法 |
| --- | --- |
| 链接 | 遍历 Markdown（默认所有已跟踪的 `*.md`），跳过代码块和行内代码；相对路径要存在；指向 `.md` 的 `#锚点` 按 GitHub 规则从标题生成后比对 |
| 流程图覆盖 | 原图里每个框、判断和带字的连线对应一个短语（共 116 个），都要在流程正文里出现 |
| 旧规则 | 规则文件里不再出现已被取代的说法，例如“每次合并 `main` 都是一个开发节点” |
| 模板 | PR 模板有五个必需的小节；三个 Issue 模板有 `name`、`description`、`body` 和流程用到的字段 |

退出码 0 为通过，1 为有问题。本节点没有把它接进 CI。

## 9. 并发与冲突

- 两个角色抢同一张单：以 Issue 上第一条领取评论为准。
- 多张单同时改 `CHANGELOG.md`：都只在「未发布」末尾追加一行，冲突时由后合并的作者 rebase 解决。
- 节点文档被多张单同时更新：契约单之后，每张单只改自己相关的小节；冲突照第 5 节 rebase。
