# Spec：多 Agent 协作流程 v2（Opus）

- 节点：`collaboration-workflow`
- 日期：2026-12-21
- 来源：Owner 画的[泳道图](../00-workflow/collaboration-flow.webp)
- 规范正文：[多 Agent 协作流程 v2](../00-workflow/collaboration-process-opus.md)

## 1. 目标

1. 把 Owner 画的协作流程图写进仓库，成为每个角色都能照着执行的规范。
2. 改掉现行规则里和新流程冲突的地方，让 `CONTRIBUTING.md`、`AGENTS.md` 和规则文档说的是同一套。
3. 给需求、数据需求单、派活单和 PR 配上模板，让“写清改了什么、怎么测的”“标好风险等级”有固定的位置。

## 2. 范围

- 新增 `docs/00-workflow/collaboration-process-opus.md` 和原图 `collaboration-flow.webp`。
- 修改 `docs/00-workflow/agent-workflow.md`：
  - 规则 3 改成一单一个短分支、作者开 PR、作者合并，加上 rebase 和接手的规则。
  - 规则 4 改成开发节点按需求算（Owner 2026-12-21 选定）。
- 修改 `CONTRIBUTING.md`：
  - §1 的闭环换成新流程。
  - §2 加 `test/` 前缀和接手规则。
  - §3 加 PR 模板、审阅结论格式和作者合并。
  - §4 加三条硬约定。
  - §5 加 `web` 检查项和高危操作审批。
  - §6 的 CI 表补上 `web` 任务，并对照五类自动检查。
- 修改 `AGENTS.md`、`docs/README.md`、`CHANGELOG.md`（顶部加「未发布」）和 `README.md`。
- 新增 `.github/pull_request_template.md` 和三个 Issue 模板（需求、数据需求单、派活单）。
- 新增检查脚本 `tools/docs/check_workflow_docs.py`。
- ADR 0021、0022、0023。
- 第一轮审阅后新增：审阅原文 `docs/04-reviews/collaboration-workflow-review-neon.md` 和[审阅意见处理记录](review-resolution-opus.md)。

## 3. 不做什么

- 不改后端、前端、迁移、OpenAPI 和 CI workflow。后端还在改动中。
- 图里要求但仓库还没有的能力，这次不补：安全扫描、评测集回归、前端契约测试、前端预发、高危操作审批任务、生产环境、功能开关、灰度和监控。它们列在流程文档的 6.4 和 7.1，按新流程拆成派活单另做。
- 不建 GitHub 标签和 Environment，不改仓库设置。怎么配写在 `CONTRIBUTING.md` §5。
- 不重命名、不改写历史文档。旧版 `CONTRIBUTING.md` 的三段式留在 Git 历史里。

## 4. 和旧规则的差异

| 项 | 旧 | 新 |
| --- | --- | --- |
| 角色 | 按模型署名（Opus、Neon、Astra），没有固定分工 | Owner 加五个角色泳道，Grok 和 DeepSeek 是新加入的 |
| 方案 | 每个 Agent 的草案各开 PR，由 Owner 挑 | 三方互不看各出一份，Claude 逐条合成，Owner 拍板 |
| 分支与合并 | 先开分支再提交；何时开 PR、何时合并由 Owner 决定 | 一单一个短分支，一两天内合；作者开 PR，审阅批准、CI 全绿后作者合并 |
| 冲突 | 不主动 rebase 后强推 | 作者 rebase 自己的单分支，只用 `--force-with-lease` |
| 审阅 | 需要时请 Codex、Antigravity 做 CR | 审阅方一每次都要；高风险加审阅方二；不能审自己写的；分歧由 Claude 裁决 |
| 节点文档 | 每次合并 `main` 都带齐九项 | 按需求算：契约单里建好，之后每张单更新 |
| 发布 | 手动触发预发部署 | 预发 → 高危操作 Owner 批 → Owner 验收 → 灰度 → 全量 → 核实线上 → 发布报告 |
| 上线后 | 没有规定 | 数据分析、复盘、更新需求池 |
| 救火 | 没有 | DeepSeek 待命，可以顶任何位置 |

## 5. 数据与接口变更

没有。

## 6. Owner 确认

流程文档[第 11 节](../00-workflow/collaboration-process-opus.md#11-本文补充的规则)列了 10 条图里没画、为了落地补上的规则。“节点文档按需求算”由 Owner 在 2026-12-21 选定；2026-12-25 Owner 确认了全部 10 条，本节点验收完成。同一天 Owner 提出用 GitHub 自带的看板、原生 Review 和规则集落地流程，这是新需求 [#11](https://github.com/kurin0u0/Large-Lunch-Model/issues/11)，另算一个节点。

## 7. 审阅

- 审阅方一：Gemini（Antigravity，`-neon`）。本节点是 Claude 写的，按流程 6.3 第 4、7 步，Claude 不能审，也不裁决本 PR 的分歧，有分歧交 Owner。
- 第一轮（2026-12-21）：需修改（CR），2 条 P1、8 条 P2、5 条 P3，原文见 [docs/04-reviews/collaboration-workflow-review-neon.md](../04-reviews/collaboration-workflow-review-neon.md)。15 条全部处理。除了第 15 条第 4 小项（`backend-delivery.md` 里的 job 数）按审阅意见留给以后的运维或后端单，其余都在本 PR 里改完。逐条记在[审阅意见处理记录](review-resolution-opus.md)。
- 第二轮（2026-12-21）：复查 `e9fde45`，结论批准。原文见 [docs/04-reviews/collaboration-workflow-rereview-neon.md](../04-reviews/collaboration-workflow-rereview-neon.md)，3 条 P3 建议留给以后的单。
- 本节点不涉及接口、数据、权限、算法，按普通改动只配审阅方一。
