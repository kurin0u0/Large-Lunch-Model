审阅结论：批准

- **评审者**：Antigravity（`gemini-4-neon-high`）
- **审阅位**：Gemini（数据 · 评审），审阅方一
- **评审对象**：PR #8（多 Agent 协作流程 v2 文档、模板与检查脚本，第二轮复查）
- **基线**：`origin/main`（`fbbd636`）
- **第一轮 HEAD**：`58e0036`
- **本轮 HEAD**：`e9fde4540fe45aa848e6d5d7cba4e67c377b2d08`（`e9fde45`，分支 `docs/agent-collaboration-workflow-opus`）
- **日期**：2026-12-21

---

## 总体评价

作者针对第一轮 CR 的全部 15 条意见逐项完成修订并补齐了处理记录（`docs/collaboration-workflow/review-resolution-opus.md`）与反向验证记录（`docs/collaboration-workflow/tdd-opus.md` 第 5 节）。对照原图 `docs/00-workflow/collaboration-flow.webp`、`git diff 58e0036..e9fde45`、现行 CI/部署脚本以及检查脚本实测结果：

- 第一轮 **15 条意见（2 条 P1、8 条 P2、5 条 P3）全部已解决**；
- 新增提交 `63e177f`、`e9fde45` 均符合 `-opus` 提交后缀与变更范围约束（未改动业务代码、迁移、OpenAPI 快照和 `.github/workflows/`）；
- 本轮修改**未引入需要阻塞合并的 P0–P2 新问题或回归**，仅列出 3 条不阻塞批准的 P3 优化建议供后续参考。

---

## 第一轮 15 条意见逐条复核表

| 编号 | 原等级 | 第一轮问题摘要 | 复核结论 | 复核依据（文件:行号） |
| --- | --- | --- | --- | --- |
| 1 | P1 高 | 原图 `Claude 裁决分歧` 的“拿不准或是当事方，交给你”被误读为“重大事务”，且当事方回避被错列为第 11 节补充规则 | **已解决** | `docs/00-workflow/collaboration-process-opus.md:13,127,140` 已按原图修正为“拿不准或是当事方，交给 Owner”，`231-244` 已从第 11 节移除旧第 6 条；`docs/adr/0021-role-lanes-and-author-merge-opus.md:5,18`、`AGENTS.md:14`、`CONTRIBUTING.md:99`、`README.md:12` 同步修正；`tools/docs/check_workflow_docs.py:111,136-137` 已按原图校验并将旧误读列入 `RETIRED_PHRASES`。 |
| 2 | P1 高 | 契约单要求改 `contracts/openapi/` 快照，与 CI 的 `OpenApiTest` 直接冲突 | **已解决** | `docs/00-workflow/collaboration-process-opus.md:78,81,224-225,238` 明确契约单只改设计文档（`docs/03-specs/api/`、节点 API 说明与 LLD），`contracts/openapi/business-api.json` 快照与 Flyway 迁移随实现后端单由 ChatGPT 用 `./mvnw -DupdateOpenApi=true verify` 生成并提交；`docs/00-workflow/agent-workflow.md:41`、`docs/collaboration-workflow/api-opus.md:7`、`CONTRIBUTING.md:26` 及 `tools/docs/check_workflow_docs.py:141-142` 同步更新。 |
| 3 | P2 中 | 正文漏写原图两处核心回环（作者按 CR 改/复查、验收不过改单子重做），回滚未写明 Grok | **已解决** | `docs/00-workflow/collaboration-process-opus.md:139,141` 在 6.3 补齐第 6 步（按 CR 修改并明确发回复查对象与高风险单复查范围）与第 8 步（自动检查不过修好复查）；`179-185` 在第 7 节补齐 7 步编号流程，第 4 步（`182`）补上验收不过由 Claude 改单子重做并重走审阅，第 6 步（`184`）明确由 Grok 关开关或回滚。 |
| 4 | P2 中 | “暂时做不到的步骤记为未执行”未豁免红框“高危操作 Owner 手动批准” | **已解决** | `docs/00-workflow/collaboration-process-opus.md:180,197,244` 均明确高危操作（改库、动防火墙、删数据）的 Owner 手动批准永远不能跳过、也不能记为“未执行”，并在拆出独立审批任务前要求由 Grok 在 PR/派活单写明、Owner 回复批准后再执行；`AGENTS.md:14`、`CONTRIBUTING.md:100,122`、`README.md:13`、`docs/adr/0021-role-lanes-and-author-merge-opus.md:22` 同步。 |
| 5 | P2 中 | 审阅位选法在 DeepSeek 救火接手场景下无有效兜底或导致自审 | **已解决** | `docs/00-workflow/collaboration-process-opus.md:136-137` 与 `docs/collaboration-workflow/lld-opus.md:59-65` 改为先列排除名单（所有在本 PR 提交过代码的角色，含原作者和接手过的 DeepSeek），审阅方一按 `Gemini → DeepSeek → Claude → ChatGPT` 取首位，高风险审阅方二从剩余未排除且非审阅方一的角色中优先接口另一端/领域负责人，不可用则按 `Claude → ChatGPT → DeepSeek → Grok` 顺延，都取不到交 Owner 指定；`lld-opus.md:68-73` 附 4 个场景推演示例。 |
| 6 | P2 中 | `agent-workflow.md` 示例表中 ChatGPT 写合成方案、Grok 写发布报告，与新分工矛盾 | **已解决** | `docs/00-workflow/agent-workflow.md:57,59-60` 已将 Claude 行补入发布报告示例，ChatGPT 行改为 `docs/02-design/backend/<topic>-feasibility-astra.md`，Grok 行改为 `—（发布报告由 Claude 写）`。 |
| 7 | P2 中 | 规则 4“节点完成条件”与纯文档/本地工具类不上线节点存在口径矛盾 | **已解决** | `docs/00-workflow/agent-workflow.md:42,46`、`CHANGELOG.md:3`、`docs/adr/0022-node-per-requirement-opus.md:17,24`、`docs/collaboration-workflow/lld-opus.md:106`、`docs/collaboration-workflow/ac-opus.md:16`、`docs/00-workflow/collaboration-process-opus.md:236` 均补齐纯文档/流程/本地工具类不上线节点的完成条件（合进 `main`、Owner 确认验收、九项齐全）及直接归入节点 CHANGELOG 标题的口径。 |
| 8 | P2 中 | 模板三处可用性问题：派活单风险单选、需求池无法按优先级/定稿筛选、`Closes #` 易误关父需求 | **已解决** | `.github/ISSUE_TEMPLATE/3-work-ticket.yml:40-58` 拆为必填 `risk`（普通 / 高风险）+ 多选 `risk-areas` 复选框；`.github/ISSUE_TEMPLATE/1-requirement.yml:2,10,11-37` 移除提交后不可筛选的正文字段，改为 Owner 定稿时在标题写 `[需求][P0]`–`[需求][P3]`，并在 `CONTRIBUTING.md:123-124` 与 `docs/adr/0023-issues-for-requirements-and-tickets-opus.md:15,22` 说明标题约定与可选标签；`.github/pull_request_template.md:5` 明确只填派活单号、勿填需求 Issue。 |
| 9 | P2 中 | `check_workflow_docs.py` 四处缺陷：全文匹配放过正文缺失、无 PyYAML 静默通过且缺 YAML 异常与结构校验、`git ls-files` 未用 `-z`、锚点未 URL 解码 | **已解决** | `tools/docs/check_workflow_docs.py:50-126,197-222,251-279` 逐字转录 132 处原图文字，分别执行正文覆盖（剥离代码块与 Mermaid，短词带上下文）和 6.3/7 节 Mermaid 图覆盖（54 处）；`290-381` 默认强制要求 PyYAML（缺失返回退出码 1，仅 `--skip-yaml` 跳过并告警），捕获 `(OSError, yaml.YAMLError)` 并校验 `config.yml` 及 3 份表单完整结构；`384-388` 改用 `git ls-files -z`；`238` 对路径与锚点调用 `unquote()`。 |
| 10 | P2 中 | §6.4 漏写 `mysql-migrations` 且单测缺口写 `—`；§7.1 对 `deploy.yml` / `staging.sh` 现状描述有三处出入 | **已解决** | `docs/00-workflow/collaboration-process-opus.md:148-150` 补入 `mysql-migrations`，代码规范与单元测试缺口补齐 `services/ingestion`、`services/annotation` 与 `tools/`；`191-195` 按实际脚本写明手动触发、`large-lunch-staging` self-hosted runner、Nginx 部署、`staging` environment 整体审批以及 `deploy/staging.sh` 失败自动切回 `last-good` 镜像 digest；`docs/collaboration-workflow/hld-opus.md:33-34` 同步。 |
| 11 | P3 低 | `lld-opus.md` 安全头路径误写为 `deploy/security-headers.conf` | **已解决** | `docs/collaboration-workflow/lld-opus.md:79` 已改为 `apps/web/deploy/security-headers.conf`，并补上 `apps/web/deploy/nginx.conf`、`deploy/nginx.conf`（均核实存在）。 |
| 12 | P3 低 | 原图“解完冲突再查一次”被写成“解完冲突再测一次” | **已解决** | `docs/00-workflow/collaboration-process-opus.md:118,134`、`docs/00-workflow/agent-workflow.md:25` 及 `tools/docs/check_workflow_docs.py:106,138` 均已改为原图原文“解完冲突再查一次”，正文补明确认不再冲突并重跑本单测试，“解完冲突再测一次”列入 `RETIRED_PHRASES`。 |
| 13 | P3 低 | `CONTRIBUTING.md` 允许 `Squash and merge` 未排除含多角色提交的 PR | **已解决** | `CONTRIBUTING.md:81`、`docs/00-workflow/collaboration-process-opus.md:142,241`、`docs/adr/0021-role-lanes-and-author-merge-opus.md:21`、`docs/collaboration-workflow/lld-opus.md:99` 均明确含多角色提交的 PR（如合入三份方案原稿、DeepSeek 接手写过）不能用 squash，必须 merge commit。 |
| 14 | P3 低 | 四处配套文档细节口径不齐（`AGENTS.md` 例外、`collaboration-process-opus.md` 硬编码后缀与目录表、`lld-opus.md` 自动删分支状态） | **已解决** | `AGENTS.md:9` 补齐 `docs/<目录>/<topic>-<模型名>.md` 与固定入口文件全表；`docs/00-workflow/collaboration-process-opus.md:69-70` 改用 `<模型名>` 并明确 Claude 手动删三条草案远端分支；`93,97,99` 补 `tools/docs/`、`scripts/` 及 `CHANGELOG.md`/`README.md` 例外；`docs/collaboration-workflow/lld-opus.md:99` 与 `CONTRIBUTING.md:108-111` 统一口径为仓库已开启自动删分支但仅限 PR 远端分支。 |
| 15 | P3 低 | 模板与外围文档小幅完善（数据单登记项、派活单 Claude 选项、PR 自查两项、`backend-delivery.md` 范围外提示） | **已解决** | `.github/ISSUE_TEMPLATE/2-data-request.yml:49` 补入来源展示/外发登记勾选项；`.github/ISSUE_TEMPLATE/3-work-ticket.yml:18` 改为 `Claude（技术负责人、前端）`；`.github/pull_request_template.md:51-52` 补齐新文档后缀与审阅方未在本 PR 写代码两项自查；`docs/05-delivery/backend-delivery.md` 按第一轮建议保留本 PR 不改并记入 `review-resolution-opus.md:12,32` 和 `spec-opus.md:65`。 |

---

## 重点项专项复查记录

1. **原图对照（`docs/00-workflow/collaboration-flow.webp`）与 6.3 / 第 7 节 Mermaid 图**：
   - 逐框核对原图 6 条泳道及各阶段文案，确认本轮修改后的正文引用和顺带修正项（DeepSeek 泳道“盯部署、盯卡住、听 Owner 喊”“接手那张派活单”“可顶”、6.3 的“作者按 CR 改 / 改完发回复查 / 发回复查”、第 7 节的“是：改库、动防火墙、删数据”“是：验收通过”）均与原图一致。
   - 6.3 Mermaid（`docs/00-workflow/collaboration-process-opus.md:115-132`）和第 7 节 Mermaid（`160-177`）节点、判断分支与标签均与原图两块灰底区域一一对应（54/54），`style AP` 红框高亮保留完好。
2. **`tools/docs/check_workflow_docs.py` 新检查逻辑**：
   - `CHART` + `BANDS` 共 132 处原图文字，分别做正文检查（`prose()` 剥离代码块与 Mermaid）和双灰底区域 Mermaid 图检查（54 处，去除 `<br/>` 后匹配），彻底消除了第一轮“只在图里出现也算通过”的假阳性。
   - 无 PyYAML 时默认失败（实测 `python3 -B -S` 退出码 1），加 `--skip-yaml` 才告警跳过；表单结构校验、重复 `id` 拦截、`config.yml` 校验、`git ls-files -z` 与 `unquote()` 均正确实现。
3. **`.github/` 下 Issue 与 PR 模板**：
   - `config.yml`、`1-requirement.yml`、`2-data-request.yml`、`3-work-ticket.yml` 均符合 GitHub Issue Forms 结构且字段与正文流程一致；`pull_request_template.md` 风险等级、高危操作、派活单 `Closes #` 防误关提示和自查项均完整对齐。
4. **`docs/collaboration-workflow/lld-opus.md` 第 4 节审阅位选法与 4 个示例**：
   - 逐例推演 4 个场景（Claude 普通前端、ChatGPT 改接口、Gemini 数据单 + DeepSeek 接手、Claude 改接口 + DeepSeek 接手），排除名单、审阅方一与高风险审阅方二的推演结果全部准确；且因 Gemini 在未排除时必先占审阅方一，审阅方二顺延表 `Claude → ChatGPT → DeepSeek → Grok` 逻辑自洽，全部不可用时有“由 Owner 指定”兜底。

---

## 新问题清单

**P0（阻断）/ P1（高）/ P2（中）**：无（0 条）。

### P3（低，仅作后续建议，不阻塞批准）

#### 1. PR 模板的 CHANGELOG 勾选文案未顺带注明纯文档/工具类不上线节点例外
- **等级**：P3 低
- **文件:行号**：`.github/pull_request_template.md:38`
- **问题**：本轮已在 `docs/00-workflow/agent-workflow.md:42`、`CHANGELOG.md:3` 和 `docs/collaboration-workflow/lld-opus.md:106` 明确“不上线部署的节点（纯文档、流程或本地工具）合并时直接写在节点标题下，不经过「未发布」”，但 PR 模板第 38 行仍只写 `` - [ ] `CHANGELOG.md` 的「未发布」已加一条 ``。
- **修改建议**：后续顺手改为 `` - [ ] `CHANGELOG.md` 的「未发布」已加一条（不上线部署的纯文档/工具节点直接写在节点标题下） ``。

#### 2. `check_workflow_docs.py` 三处小边界防御可顺手加固
- **等级**：P3 低
- **文件:行号**：
  - `tools/docs/check_workflow_docs.py:146-149`
  - `tools/docs/check_workflow_docs.py:240`
  - `tools/docs/check_workflow_docs.py:360`
- **问题**：
  1. `PR_TEMPLATE_HEADINGS` 检查了前 8 个二级标题，未包含 `.github/pull_request_template.md:48` 的 `## 自查`；
  2. `check_links()` 第 240 行直接调用 `md.relative_to(ROOT)`，若命令行传入仓库根目录之外的 Markdown 路径会抛 `ValueError`；
  3. `check_templates()` 第 360 行直接 `read_text()` 读取 `PR_TEMPLATE`，未像 YAML 模板那样捕获 `OSError`。
- **修改建议**：后续维护脚本时可将 `## 自查` 纳入 `PR_TEMPLATE_HEADINGS`（同步更新 `lld-opus.md:124`/`tdd-opus.md:13` 的小节数），对外部路径回退显示 `str(md)`，并对 `PR_TEMPLATE` 缺失做 `OSError` 捕获。

#### 3. 契约单合并三方方案原稿后，审阅位排除名单口径可再明确一句
- **等级**：P3 低
- **文件:行号**：
  - `docs/00-workflow/collaboration-process-opus.md:70,136`
  - `docs/collaboration-workflow/lld-opus.md:59`
- **问题**：契约单合成分支会保留 Claude、Gemini、ChatGPT 三方原稿提交，且会修改 `docs/03-specs/api/`（属高风险：接口）。按 6.3 第 3 步“先排除所有在这个 PR 里提交过代码的角色”，若将三方原稿文档提交计入排除名单，审阅方一与审阅方二将自然落到 DeepSeek 和 Grok（无死锁、无自审）；但“提交过代码”在纯文档契约单上是否含合并进来的他人方案原稿，字面上略有歧义。
- **修改建议**：后续实践需要时，可在 `lld-opus.md` 第 4 节加一行说明（例如明确凡在本 PR 有提交的角色均排除，或明确方案原稿提交的排除口径）。

---

## 实际运行过的命令和结果

以下命令均在只读评审克隆目录 `<review-root>`（`HEAD = e9fde45`）内执行，未修改仓库内任何文件：

1. **检查提交历史、两轮变更范围与工作区状态**
   - 命令：
     ```sh
     git rev-parse origin/main && git rev-parse 58e0036 && git rev-parse HEAD
     git log --format='%h %s' origin/main..HEAD
     git diff --stat 58e0036..e9fde45
     git diff --name-status origin/main...HEAD
     git status --short
     ```
   - 结果：
     - `origin/main` = `fbbd636b8d59960d749352d1616c9b05dc49ae86`
     - 第一轮 HEAD = `58e00362611be71a87e022b89eb8b8317add5875`
     - 本轮 HEAD = `e9fde4540fe45aa848e6d5d7cba4e67c377b2d08`
     - `origin/main..HEAD` 共 5 条提交，全部以 `-opus` 结尾（新增 `63e177f`、`e9fde45`）；`58e0036..e9fde45` 共变更 23 个文件（`878 insertions(+), 240 deletions(-)`）；`origin/main...HEAD` 共 25 个文件，全部为文档、模板、原图与 `tools/docs/check_workflow_docs.py`。
     - `git status --short` 输出为空（工作区干净）。

2. **运行工作流文档检查脚本与 Python 语法编译检查**
   - 命令：
     ```sh
     python3 tools/docs/check_workflow_docs.py
     PYTHONPYCACHEPREFIX=<pycache> python3 -m py_compile tools/docs/check_workflow_docs.py
     ```
   - 结果：
     - `check_workflow_docs.py` 退出码 `0`：
       ```text
       links: ok
       flow chart in prose: ok
       flow chart in diagrams: ok
       retired rules: ok
       templates: ok
       chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 102
       ```
     - `py_compile` 退出码 `0`（无错误输出）。

3. **只读验证检查脚本的 PyYAML 缺失拦截、`--skip-yaml` 与表单/配置边界逻辑**
   - 命令：
     ```sh
     python3 -B tools/docs/check_workflow_docs.py --skip-yaml
     python3 -B -S tools/docs/check_workflow_docs.py
     ```
     并通过 `python3 -B -c` 内存调用 `check_form()` / `check_config()` 验证空文档、空 `options`、畸形 `checkboxes`、重复 `id`、`blank_issues_enabled` 非布尔值与未知键等异常输入。
   - 结果：
     - `--skip-yaml` 打印 `warning: --skip-yaml given, issue template config and forms not checked` 并退出码 `0`；
     - `python3 -B -S`（屏蔽第三方 site-packages / PyYAML）报 `templates: 1 problem(s)` / `PyYAML is not installed: pip install pyyaml, or pass --skip-yaml` 并返回退出码 `1`；
     - 内存边界断言全部通过，克隆工作区保持洁净。

4. **全量检索旧说法残留与核对仓库路径、CI/部署文件**
   - 命令：
     ```sh
     git ls-files apps/web/deploy/ deploy/ scripts/ tools/
     git grep -n "重大事务\|再测一次\|盯卡住的单\|接手那张单\|priority\|final\|security-headers\|五个 job\|116" -- .github/ AGENTS.md CONTRIBUTING.md README.md CHANGELOG.md docs/README.md docs/00-workflow/ docs/collaboration-workflow/ docs/adr/0021-role-lanes-and-author-merge-opus.md docs/adr/0022-node-per-requirement-opus.md docs/adr/0023-issues-for-requirements-and-tickets-opus.md tools/docs/
     ```
   - 结果：确认规则与流程正文无旧误读残留（仅在审阅记录、处理记录、ADR 修订说明、TDD/AC 历史说明与 `RETIRED_PHRASES` 中引用）；确认 `apps/web/deploy/security-headers.conf`、`apps/web/deploy/nginx.conf`、`deploy/nginx.conf` 及 `scripts/` 文件均与文档描述一致；对照 `.github/workflows/ci.yml`、`.github/workflows/deploy.yml`、`deploy/staging.sh` 与原图 `docs/00-workflow/collaboration-flow.webp` 核实全部表述准确。

— Gemini（-neon），审阅方一
