# Large-Lunch-Model：现状差距与开发计划书

- **文档版本**：v0.1（计划，待 Owner 确认）
- **日期**：2026-12-14（Australia/Sydney）
- **作者**：Opus
- **基线**：`main` `bcf4c44`（V5 同行审阅修复已合入）
- **对照目标**：项目方向"前端开发与代码审计"、[技术栈与架构要求](../../tech-stack-requirements.md)、[Sprint 1 MVP 与 User Stories](sprint-1-mvp-and-user-stories.md)、[后端开发提案（Opus）](../02-design/backend/backend-development-proposal-opus.md)、[后端最终设计（Astra）](../02-design/backend/backend-final-astra.md)、[数据挖掘 V5 规范（Neon）](../03-specs/data/data-mining-v5-spec-neon.md)、[V5 审阅（Opus）](../04-reviews/data-mining-v5-review-opus.md)

---

## 1. 结论

后端和数据挖掘已经能支撑 Sprint 1 的全部目录类 Story，**最大的缺口是前端尚未开始**（仓库没有 `apps/web/`）。其余缺口集中在三类：V5 数据挖掘的收尾验收、两项待 Owner 拍板的产品口径、上线前置条件。项目方向里的"代码审计"也还没有做过一次覆盖整个后端的审计。

建议顺序：先用一周左右收掉 V5 尾巴并拍板两项口径（M0），同时启动前端骨架（M1）；前端目录页（M2）完成后做第一次全仓审计（M3），再做认证与 AI 聊天前端（M4），最后处理上线前置（M5）。

## 2. 现状盘点

| 模块 | 已完成 | 证据 |
| --- | --- | --- |
| 采集与标注 | 99 家门店、8,160 道菜、9,953 条价格的本地 DRAFT 库（gitignored） | `services/ingestion/`、`services/annotation/` |
| 数据挖掘 | V5 管线（规则 `allergens:1.5.0`），0 次外部 LLM 调用；P0-A..P0-D 修复，含我审阅点名的复数 `squids`、Tom Yum 回落、"Not Vegetarian" 否定 | `services/enrichment/`；本次在干净工作树复跑 enrichment 测试：143 通过、13 项实库测试跳过（工作树无本地库） |
| 业务后端 | Java 21 / Spring Boot 3.5 六模块；目录、整批发布与回滚、逐属性核实、认证、会话、SSE 推荐、配额与核账；Flyway V1–V9 | `services/business-api/`；README 记录 31 项 Java 集成测试通过 |
| AI 服务 | FastAPI + mock provider，可选 OpenAI adapter | `services/ai-service/`，35 项测试 |
| 契约 | OpenAPI 快照 42 个路径、44 个操作 | `contracts/openapi/business-api.json` |
| CI/CD | 五项 CI 检查；手动 staging 部署 workflow | `.github/workflows/ci.yml`、`deploy.yml` |
| **前端** | **无** | `apps/web/` 不存在 |

## 3. 差距清单

### 3.1 前端（阻塞 Sprint 1 交付）

Sprint 1 的 18 个 User Story 都需要页面。技术栈已定：Next.js App Router、TypeScript strict、Tailwind + shadcn/ui、TanStack Query、React Hook Form + Zod、pnpm、Vitest、RTL、Playwright。

| 缺口 | 对应 Story | 依赖的后端能力 |
| --- | --- | --- |
| 工程骨架、同源 `/api/v1` rewrite、由 OpenAPI 生成 TS 类型、CI job | US01、E01 | 已有 |
| mode 选择与 URL 状态（`mode`、区域、关键词、筛选、排序） | US02 | 已有 |
| 门店搜索、类型和菜系筛选、距离排序与定位 fallback | US03–US05 | `GET /restaurants`、`/taxonomy` |
| 忌口与过敏原筛选、未知字段警告、空结果原因 | US06 | 菜品搜索的 `warnings`、`emptyReason` |
| 跨店菜品搜索、门店详情、门店菜单、菜品详情与返回门店 | US07–US10 | 已有 |
| 导航与外卖平台链接 | US11、US12 | 门店详情的渠道链接 |
| 注册、验证码、登录、找回密码、退出与多 tab 同步 | US16、US17 | `/auth/*`，Access Token 只放内存 |
| AI 门店概览、聊天、SSE 状态机、私人会话恢复 | US13–US15、US18 | 会话与推荐 API（mock provider） |
| 中英文文案分离、键盘与手机布局、CSP | 全部 | Nginx 与安全头 |

### 3.2 数据挖掘 V5 收尾

| 项 | 状态 | 需要做的事 |
| --- | --- | --- |
| Opus 审阅结论 | 仍为 REQUEST_CHANGES | 对 `2b2c960`、`24eccae`、`2c51323` 做复审；在有本地库的机器上跑全部 156 项（含 13 项实库不变量）与 `verify_db.py`；通过后在审阅文档追加"复审"一节并改为 APPROVE |
| 人工盲标 | 未执行 | 按 V5 规范 §4 的 SOP，先抽 100 条高风险规格（海鲜、坚果、麸质；日料、泰餐、马来菜优先），由人工盲标，再用 `eval_gold_set.py` 出正式指标。没有人工结果之前，任何数字都只能叫"自检一致率" |
| 召回测试独立性 | 回归用例多为已知漏标菜名 | 从盲标结果中拆出留出集，作为召回测试，不再只靠"补已知菜名" |
| P1/P2 遗留 | 已登记 | 多选项菜名拆规格（`炒拉面（素/鸡/牛/鸭）`）、`prices.delivery_fee` 废弃列清理、留出集重采样 |

### 3.3 待 Owner 拍板

| 决策 | 现状 | 建议 |
| --- | --- | --- |
| **D1 人工核实是否跨 release 继承** | `facet_verification` 按 `release_id` 绑定，每次重跑管线后核实全部清零，STRICT 长期为空 | 发布新 release 时按 `(dish_id, variant_key, attr_key)` 继承上一版核实；同时比对该规格菜名、描述、规格标签的哈希，变化则作废并进入复核队列 |
| **D2 Sundeck GUEST 价是否进入门店预算档** | Java 预算搜索放行 GUEST（附警告），SQLite 门店预算档排除，两边不一致 | 视为公开价进入预算档，详情页注明入场条件 |
| **D3 来源授权** | `source_policy` 全部 `UNKNOWN`，不能公开展示、不能送外部模型 | Alpha 先限本地或受邀用户；逐个核对来源条款后再开放 |

### 3.4 代码审计

后端是多 Agent 分批交付的，目前只有针对数据挖掘的同行审阅，没有一次覆盖整个后端与 AI 服务的审计。重点范围：

- 认证：Refresh 轮换与重放撤销、Origin 校验、Turnstile 服务端校验、限流 Lua 脚本。
- 授权：会话 owner 隔离、Admin 接口 RBAC、核实与发布接口的权限。
- 推荐链路：候选冻结、AI 返回 ID 的最终校验、配额与 claim 的并发正确性、取消与迟到 usage。
- 数据安全：Prompt 中的字段过滤是否严格按 `source_policy`；日志是否泄露邮箱、token 或原始菜单。
- 供应链与配置：依赖锁定、镜像来源、staging 环境变量与权限最小化。

### 3.5 上线前置

真实邮件发送、live Turnstile、Cloudflare Tunnel 与 WAF、VPS staging 实跑、加密异地备份与恢复演练、真实模型 smoke（依赖 D3）。这些在 [CI/CD 手册](../05-delivery/backend-delivery.md) 与 [上线要求](../05-delivery/deployment-requirements.md) 中已有步骤，但都没有验收记录。

## 4. 里程碑

| 里程碑 | 内容 | 完成标准 |
| --- | --- | --- |
| **M0 V5 收尾与拍板** | §3.2 的复审与实库复跑；D1、D2、D3 拍板；按 D1 结论实现核实继承（如采纳） | Opus 审阅改为 APPROVE；三项决策写入 V5 规范 §8；继承逻辑有 Java 集成测试 |
| **M1 前端骨架** | `apps/web/` 工程、OpenAPI 类型生成、rewrite、布局与 i18n 框架、mode 与 URL 状态、CI 增加 `web` job（lint、typecheck、Vitest） | `pnpm build` 与 CI 全绿；本地 Compose 起后端后首页可访问 |
| **M2 前端目录** | US02–US12 全部页面，基于合成样本与本地真实 release 联调 | Playwright 覆盖搜索、筛选、详情、返回恢复、空结果原因、未知过敏原警告；手机布局通过 |
| **M3 全仓代码审计** | §3.4 范围，输出审计报告（`docs/code-audit-<模型名>.md`）与修复分支 | 所有 P0 修复合入；P1 有排期 |
| **M4 前端认证与 AI** | US13–US18：认证表单、单飞 refresh、多 tab 退出、聊天 SSE 全部状态、会话恢复（mock provider） | Playwright 覆盖登录、401 刷新、取消、断线恢复、配额与 data-changed |
| **M5 上线前置** | §3.5；人工盲标完成后出正式指标 | staging 实跑记录；盲标指标达到 V5 规范 §5 门槛；D3 有书面结论 |

M1 可以和 M0 并行。M3 放在 M2 之后，是为了把前端对后端的实际调用一起纳入审计范围。

## 5. 风险

| 风险 | 影响 | 应对 |
| --- | --- | --- |
| 人工盲标迟迟不做 | 过敏原指标无法作为上线依据 | 先做 100 条高风险分层，其余后补 |
| D1 不继承 | 每次重跑规则后 STRICT 清空，严重过敏用户永远看不到结果 | M0 内拍板 |
| 多 Agent 并行改同一批文件 | 冲突与互相覆盖 | 按本文档里程碑拆分支，每个分支只动自己负责的目录；遵守 [Agent 分支和提交规则](../00-workflow/agent-workflow.md) |
| 来源授权长期 UNKNOWN | 无法公开上线或使用真实模型 | Alpha 限受邀范围，AI 先用 mock |
