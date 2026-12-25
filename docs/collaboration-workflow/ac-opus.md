# AC：多 Agent 协作流程 v2（Opus）

| 编号 | 验收标准 | 验证方式 | 结果 |
| --- | --- | --- | --- |
| AC-1 | 原图里每个框、判断、带字的连线和泳道名，在流程文档的正文里都有对应的原话；两块灰底区域（合并闭环、合进 main 以后）在 mermaid 图里也画全 | `check_workflow_docs.py` 的“流程图在正文里”“流程图在 mermaid 图里”两项检查，对照见 [TDD 第 2 节](tdd-opus.md#2-流程图对照) | 通过，正文 132/132，图 54/54。第一轮审阅前报的 116/116 是全文匹配，其中 35 个只出现在图里，还有 4 个不是原文，已按[审阅处理记录](review-resolution-opus.md) P1-1、P2-9 改正 |
| AC-2 | 新旧规则不矛盾：`AGENTS.md`、`CONTRIBUTING.md`、`README.md`、规则文档和流程文档里，不再有被取代的说法（如“每次合并 `main` 都是一个开发节点”“何时合并由 Owner 决定”），也不再有对原图的误读（如“拿不准就是重大事务”“解完冲突再测一次”） | 脚本的旧说法检查（12 种）；人工通读这五个文件 | 通过 |
| AC-3 | 所有 Markdown 的相对链接和锚点都能打开 | 脚本的链接检查（路径和锚点先做 URL 解码） | 通过，105 个文件 0 处问题（含 PR #10 的审阅和复查原文） |
| AC-4 | 流程文档、`CONTRIBUTING.md` 和 HLD 里的 5 张 mermaid 图都能渲染，内容和原图一致 | mermaid 11.17.2 渲染并截图，人工对照原图 | 通过（6.3 和第 7 节改了标签后重新渲染过）；GitHub 上的显示在 PR 页面确认 |
| AC-5 | PR 模板能写下关联的派活单、改了什么、怎么测的、风险等级、高危操作、功能开关、节点文档、审阅和自查；三个 Issue 模板和 `config.yml` 符合 GitHub issue form 的结构，带流程用到的字段 | 脚本的模板检查（PyYAML 解析，按 GitHub 要求的结构校验） | 通过。脚本检查 PR 模板的九个小节和 Issue 模板的结构；模板已于 2026-12-21 随 PR #8 合进 `main`。New issue 页面要登录 GitHub 才能看，由 Owner 开下一张 Issue 时顺带确认 |
| AC-6 | 节点按规则 4 带齐九项：Spec、AC、TDD、HLD、LLD、ADR、API doc、CHANGELOG、README | 查看 `docs/collaboration-workflow/`、`docs/adr/0021`–`0023`、`CHANGELOG.md`、`README.md` | 通过；API doc 写明本节点无此项 |
| AC-7 | 命名规则：分支、PR 标题和每条 commit 以 `-opus` 结尾；新文档带后缀（审阅原文用审阅方的 `-neon`）；模板、脚本、图片不带 | `git log --format=%s origin/main..HEAD`、文件列表 | 通过 |
| AC-8 | 没有改动后端、前端、迁移、OpenAPI 和 CI workflow | `git diff --stat origin/main` 只有文档、模板、图片和 `tools/docs/` | 通过 |
| AC-9 | Owner 确认流程文档第 11 节的补充规则 | Owner 回复 | 通过。第 2 条（节点按需求算）2026-12-21 确认；10 条全部 2026-12-25 确认 |
| AC-10 | 审阅方一给出“审阅结论：批准”，所有意见都处理完 | PR #8 的审阅评论；[审阅处理记录](review-resolution-opus.md) | 通过。第一轮需修改（CR），15 条全部处理；第二轮复查 `e9fde45`，结论批准，另有 3 条不阻塞的 P3 建议，记在审阅处理记录的“复查”一节。PR #10（Owner 确认后的小单）第一轮需修改 3 条全部处理，复查 `0dbf371` 批准 |

本节点不上线部署，按[规则 4](../00-workflow/agent-workflow.md#规则-4开发节点按需求算)，合进 `main`、Owner 确认验收、九项齐全就算完成。PR #8 于 2026-12-21 合进 `main`，Owner 于 2026-12-25 确认，本节点完成。Owner 同日提出用 GitHub 自带的看板、原生 Review 和规则集落地流程，另算一个需求，见 [#11](https://github.com/kurin0u0/Large-Lunch-Model/issues/11)。
