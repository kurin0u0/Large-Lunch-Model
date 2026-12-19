# ADR 0010 · `docs/` 按开发流程环节分目录

**状态** 已采纳（2026-12-19，Opus；用户要求）

**背景** `docs/` 下 20 多份文档平铺，需求、提案、规范、评审和部署手册混在一起，新人和其他 Agent 很难判断哪份是现行依据。

**选项** 按服务分（frontend / backend / data）；按作者分；按开发流程环节分。

**决定** 按环节编号分为 `00-workflow`、`01-requirements`、`02-design`、`03-specs`、`04-reviews`、`05-delivery`，环节内再按方向分子目录。原则是提案放 `02-design`，定稿、可据以实现和验收的放 `03-specs`。开发节点文档按 Agent 规则 4 放在 `docs/<node>/`，ADR 放在 `docs/adr/`。只做 `git mv` 并更新相对链接，正文不改；`docs/README.md` 提供索引与旧路径对照。

**后果** 评审记录里写成纯文本的旧路径作为历史保留，按对照表查找。Flyway V1、V4 注释中的旧路径不改，以免改变迁移校验和。新增文档时需同时更新 `docs/README.md`。
