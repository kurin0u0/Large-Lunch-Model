# AC：多 Agent 协作流程 v2（Opus）

| 编号 | 验收标准 | 验证方式 | 结果 |
| --- | --- | --- | --- |
| AC-1 | 原图里每个框、判断和带字的连线，在流程正文里都有对应的步骤 | `check_workflow_docs.py` 的流程图覆盖检查，对照见 [TDD 第 2 节](tdd-opus.md#2-流程图对照) | 通过，116/116 |
| AC-2 | 新旧规则不矛盾：`AGENTS.md`、`CONTRIBUTING.md`、`README.md` 和规则文档里不再有“每次合并 `main` 都是一个开发节点”“何时合并由 Owner 决定”“不主动 rebase 后强推”“草案分支 → 拍板合并 → 实现落地” | 脚本的旧规则检查；人工通读四个文件 | 通过 |
| AC-3 | 所有 Markdown 的相对链接和锚点都能打开 | 脚本的链接检查 | 通过，100 个文件 0 处问题 |
| AC-4 | 流程文档、`CONTRIBUTING.md` 和 HLD 里的 5 张 mermaid 图都能渲染，内容和原图一致 | mermaid 11.17.2 渲染并截图，人工对照原图 | 通过；GitHub 上的显示在 PR 页面确认 |
| AC-5 | PR 模板能写下“改了什么、怎么测的、风险等级、高危操作、审阅”；三个 Issue 模板是合法的 issue form，带流程用到的字段 | 脚本的模板检查（PyYAML 解析） | 本地通过。模板合进 `main` 后才会出现在 GitHub 的 New issue 页面，届时再确认 |
| AC-6 | 节点按规则 4 带齐九项：Spec、AC、TDD、HLD、LLD、ADR、API doc、CHANGELOG、README | 查看 `docs/collaboration-workflow/`、`docs/adr/0021`–`0023`、`CHANGELOG.md`、`README.md` | 通过；API doc 写明本节点无此项 |
| AC-7 | 命名规则：分支、PR 标题和每条 commit 以 `-opus` 结尾；新文档带后缀；模板、脚本、图片不带 | `git log --format=%s origin/main..HEAD`、文件列表 | 通过 |
| AC-8 | 没有改动后端、前端、迁移、OpenAPI 和 CI workflow | `git diff --stat origin/main` 只有文档、模板、图片和 `tools/docs/` | 通过 |
| AC-9 | Owner 确认流程文档第 11 节的补充规则 | Owner 在 PR 上回复 | 第 2 条（节点按需求算）已于 2026-12-21 确认，其余待 Owner |
