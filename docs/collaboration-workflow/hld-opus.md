# HLD：多 Agent 协作流程 v2（Opus）

## 1. 组成

流程由三层组成。上层是人和角色，中层是放东西的地方，下层是机器检查。

| 层 | 组成 | 本节点交付 |
| --- | --- | --- |
| 角色 | Owner、Claude、Gemini、ChatGPT、Grok、DeepSeek | 角色表、目录负责人表、可顶位置 |
| 载体 | GitHub Issue（需求池、数据需求单、派活单）、分支与 PR、`docs/` 下各阶段的文档 | Issue 模板、PR 模板、各类产出的存放位置 |
| 检查 | CI 的六个任务、部署到预发的 workflow、Owner 手动批准 | 五类自动检查与现有任务的对照、缺口清单 |

## 2. 一个需求的数据流

```mermaid
flowchart LR
    I["需求 Issue<br/>Owner 定稿、排优先级"] --> D["数据需求单 Issue<br/>（缺数据时）"]
    D --> R["docs/01-requirements/data-reports/"]
    I --> P["三份方案<br/>docs/02-design/方向/"]
    R --> P
    P --> F["合成方案<br/>…-final-模型名.md"]
    F --> C["契约单 PR<br/>设计稿、契约、节点文档"]
    C --> T["派活单 Issue × N"]
    T --> B["单分支 → PR → 审阅 → CI → main"]
    B --> S["预发 → 验收 → 灰度 → 全量"]
    S --> RR["发布报告<br/>docs/05-delivery/releases/"]
    RR --> A["分析报告、复盘<br/>docs/06-post-launch/"]
    A -->|更新需求池| I
```

## 3. 与现有系统的边界

- **CI**（`.github/workflows/ci.yml`）：本节点不改。五类自动检查里，代码规范和单元测试覆盖了大部分服务，但 `services/ingestion`、`services/annotation` 和 `tools/` 只查语法；契约测试覆盖后端的 OpenAPI 快照和 MySQL 迁移，不覆盖前端；安全扫描只有文件卫生检查；评测集回归没有。对照见流程文档 6.4，缺口由 Grok 和 Gemini 另开单补。
- **部署**（`.github/workflows/deploy.yml`）：就是流程里的“部署到预发”。现在要在 `main` 上手动触发，整个预发部署走 `staging` environment 审批；`deploy/staging.sh` 在启动或冒烟失败时自动切回上一次成功的镜像。本节点不改。改库这类高危操作还没有拆出来单独审批，生产、灰度和监控也还没有，列在流程文档 7.1。
- **GitHub 设置**：所有 PR 由同一个账号开，无法用 Approve 表示审阅通过，审阅结论改为固定格式的 PR 评论。分支保护不能开 Required approvals。
- **数据合规**：沿用 `CONTRIBUTING.md` §4 和[数据要求](../01-requirements/data-requirements.md)的来源授权规则，流程里新增“爬取前查条款和 robots”和“清洗时剔除注入指令”两条。
- **文档目录**：沿用 [ADR 0010](../adr/0010-docs-by-workflow-stage-opus.md) 的按环节分目录，新增 `01-requirements/data-reports/`、`05-delivery/releases/` 和 `06-post-launch/`，第一次用到时再建。

## 4. 关键决策

- [ADR 0021](../adr/0021-role-lanes-and-author-merge-opus.md)：按角色分泳道，每张单作者开 PR、作者合并。
- [ADR 0022](../adr/0022-node-per-requirement-opus.md)：开发节点按需求算。
- [ADR 0023](../adr/0023-issues-for-requirements-and-tickets-opus.md)：需求池和各类单用 GitHub Issue。
