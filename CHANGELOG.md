# Changelog

每次合并 `main` 即完成一个开发节点，在最上方追加一节。格式：

```text
## <日期> · <节点名> · <模型名>
- 新增 / 变更 / 修复 / 移除：……
- 节点文档：docs/<node>/
```

## 2026-12-19 · 后端双评审修复 · astra

- 合入 Opus 开发计划、提交规则和后端 CR，保留 Gemini Neon 针对含 V10 的基线所做的独立评审。[验收表](docs/backend-review/ac-astra.md) 逐项记录处理结果和范围。
- 新增 V11、批量核实 API、发布职责分离、目录条件 GET 和显式营业证据时间。普通模式保留未知项警告，严格模式不放宽。选中规格的核实变化会让过时的结果失效，无关规格的变更不打断推荐。
- 修复并发 refresh、邮箱限流、邮件失败补偿与 SSE 结果重放。Agent 信息增加有界缓存，模型快照由启动配置与 allowlist 控制。
- 新增 V12，隔离并发与待核账预留，允许记录超预估回执。修复 CORS、同一会话轮换、断线取消、严格饮食证据与跨版本复核。队列支持分页。
- 合入 Opus 的前端设计、交互原型和按开发阶段整理的[文档索引](docs/README.md)。
- 构建限定 JDK 21，非 local JDBC 与独立迁移要求 TLS。CI 增加 V9–V12 schema 断言和双实例回归。参见 [节点规格](docs/backend-review/spec-astra.md) 与 [API 变更](docs/backend-review/api-astra.md)。

## 2026-12-14 · 开发计划、协作规则与后端审阅 · opus

- 新增：[开发计划书](docs/01-requirements/development-plan-opus.md)，梳理现状差距与 M0–M5 里程碑。
- 变更：[Agent 分支、提交与文档命名规则](docs/00-workflow/agent-workflow.md) 增加文档文件名 `-模型名` 后缀、先开分支再提交，以及"每次合并 `main` 都是一个开发节点、须带齐节点文档"的规则；同步 `CONTRIBUTING.md`、`README.md`，新增 `AGENTS.md` 与 `CLAUDE.md`。
- 新增：[后端代码审阅](docs/04-reviews/backend-code-review-opus.md)，对照设计列出实现差异，给出 2 个 P1、12 个 P2 问题与修改建议。
- 说明：本条之前的历史变更见 Git 提交记录与 README 中各节点说明。
