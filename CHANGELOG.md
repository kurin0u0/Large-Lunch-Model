# Changelog

每次合并 `main` 即完成一个开发节点，在最上方追加一节。格式：

```text
## <日期> · <节点名> · <模型名>
- 新增 / 变更 / 修复 / 移除：……
- 节点文档：docs/<node>/
```

## 2026-12-14 · 开发计划、协作规则与后端审阅 · opus

- 新增：[开发计划书](docs/development-plan-opus.md)，梳理现状差距与 M0–M5 里程碑。
- 变更：[Agent 分支、提交与文档命名规则](docs/agent-workflow.md) 增加文档文件名 `-模型名` 后缀、先开分支再提交，以及"每次合并 `main` 都是一个开发节点、须带齐节点文档"的规则；同步 `CONTRIBUTING.md`、`README.md`，新增 `AGENTS.md` 与 `CLAUDE.md`。
- 新增：[后端代码审阅](docs/backend-code-review-opus.md)，对照设计列出实现差异，给出 2 个 P1、12 个 P2 问题与修改建议。
- 说明：本条之前的历史变更见 Git 提交记录与 README 中各节点说明。
