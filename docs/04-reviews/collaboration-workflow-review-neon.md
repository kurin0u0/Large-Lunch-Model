审阅结论：需修改（CR）

- **评审者**：Antigravity（`gemini-4-neon-high`）
- **审阅位**：Gemini（数据 · 评审），审阅方一
- **评审对象**：PR #8（多 Agent 协作流程 v2 文档、模板与检查脚本）
- **基线**：`origin/main`（`fbbd636`）
- **HEAD**：`origin/docs/agent-collaboration-workflow-opus`（`58e0036`）
- **日期**：2026-12-21

---

## 总体评价

本次 PR 整体结构清晰，覆盖了 `docs/00-workflow/collaboration-process-opus.md`、核心规则与入口文档同步、GitHub Issue/PR 模板、节点九项文档（`docs/collaboration-workflow/`、`docs/adr/0021`–`0023`、`CHANGELOG.md`、`README.md`）以及检查脚本 `tools/docs/check_workflow_docs.py`，分支、提交后缀、文件命名与变更范围（未改动业务代码、迁移与 workflow）均符合约定。

但核对原图 `docs/00-workflow/collaboration-flow.webp`、现有后端测试/CI（`OpenApiTest.java`、`.github/workflows/ci.yml`、`.github/workflows/deploy.yml`、`deploy/staging.sh`）以及检查脚本逻辑后，发现 **2 项 P1（高）**、**8 项 P2（中）** 和 **5 项 P3（低）** 问题，主要集中在：原图“当事方回避”条件被误读并错归入第 11 节、“契约先合”直接与现有 `OpenApiTest` CI 冲突、正文遗漏原图两处回环步骤、`agent-workflow.md` 示例表与新流程角色矛盾、第 11 节第 10 条可能误放行红框高危审批、模板与检查脚本逻辑缺陷、以及 CI/部署现状描述偏差。建议修改后再合入。

---

## 问题清单

### P1（高）

#### 1. 原图 `Claude 裁决分歧` 的“当事方回避”条件被误读，并被错误归类为“图里没画的补充规则”
- **等级**：P1 高
- **文件:行号**：
  - `docs/00-workflow/collaboration-process-opus.md:122`
  - `docs/00-workflow/collaboration-process-opus.md:135`
  - `docs/00-workflow/collaboration-process-opus.md:229`
  - `docs/adr/0021-role-lanes-and-author-merge-opus.md:23`
  - `tools/docs/check_workflow_docs.py:50`
- **问题**：
  对照原图 `docs/00-workflow/collaboration-flow.webp`，`Claude 裁决分歧` 框内的副标题原文是 **`拿不准或是当事方，交给你`**（即 Claude 拿不准、或 Claude 本身是当事方时，交给 Owner）。但文档和脚本存在连环误读：
  1. `collaboration-process-opus.md:122` 的 Mermaid 图把原图副标题改写为 `拿不准就是重大事务，交给 Owner`，丢掉了“或是当事方”，并引入了原图不存在的“重大事务”概念；
  2. `collaboration-process-opus.md:135` 正文虽补充了“Claude 自己是作者或审阅方时，直接交给 Owner”，但仍保留了虚构的“拿不准就当重大事务交给 Owner”；
  3. `collaboration-process-opus.md:229`（第 11 节第 6 条）和 `docs/adr/0021-role-lanes-and-author-merge-opus.md:23` 错误地把“Claude 是争议一方时交 Owner”宣称为“图里没画、为了能落地补上的，Owner 可以改”，与原图事实不符；
  4. `tools/docs/check_workflow_docs.py:50` 把误读后的 `"拿不准就是重大事务"` 写进 `FLOW_PHRASES`，导致脚本校验的是错误文案而非原图内容。
- **修改建议**：
  1. 将 `collaboration-process-opus.md:122` 改为 `J["Claude 裁决分歧<br/>拿不准或是当事方，交给 Owner"]`；
  2. 将 `collaboration-process-opus.md:135` 改为“拿不准，或 Claude 自己是当事方（作者或审阅方）时，直接交给 Owner”，删去“重大事务”；
  3. 从第 11 节（`collaboration-process-opus.md:229`）和 `ADR 0021:23` 中移除“Claude 是争议一方时交 Owner 属于本文补充”的说法；
  4. 将 `tools/docs/check_workflow_docs.py:50` 的 `"拿不准就是重大事务"` 修正为 `"拿不准或是当事方"`。

#### 2. “契约先合”要求在契约单中更新 `contracts/openapi/` 快照，与现有 CI（`OpenApiTest`）直接冲突，无法执行
- **等级**：P1 高
- **文件:行号**：
  - `docs/00-workflow/collaboration-process-opus.md:78`
  - `docs/00-workflow/collaboration-process-opus.md:81`
  - `docs/00-workflow/collaboration-process-opus.md:227`
  - `docs/00-workflow/agent-workflow.md:41`
- **问题**：
  `collaboration-process-opus.md:78,81` 规定“Claude 定接口契约：API 写进 `contracts/openapi/` 和 `docs/03-specs/api/`，schema 写进迁移和数据规范……作为这个需求的第一张单先合进 `main`”；`agent-workflow.md:41` 也把“同步 `contracts/openapi/` 快照”列在“契约单”阶段。
  但实际代码中，`services/business-api/llm-bootstrap/src/test/java/com/largelunch/OpenApiTest.java:27-36` 在每次 CI（`business-api-verify` 执行 `./mvnw -B -ntp verify`）都会把 Spring Boot 运行时生成的 `/v3/api-docs` 与 `contracts/openapi/business-api.json` 做精确比对（`assertThat(spec).isEqualTo(json.readTree(snapshot.toFile()))`）。若在 ChatGPT 实现后端代码之前，Claude 在契约单里手改 `contracts/openapi/business-api.json`，**CI 必定失败**，契约单无法在“CI 全绿”的前提下合入 `main`。此外，`contracts/openapi/` 和 `services/business-api/` 迁移目录在 6.1 节均归属 ChatGPT，也存在职责边界模糊。
- **修改建议**：
  明确区分“设计期契约规范”与“代码生成的 OpenAPI 快照”：
  - 在契约单中，由 Claude 将接口契约写入 `docs/03-specs/api/*-api.md` 和 `docs/<node>/api-<模型名>.md`，将 schema 设计写入数据规范与 `lld-<模型名>.md`（或约定单独的草案契约目录，不修改 `contracts/openapi/business-api.json`）；
  - `contracts/openapi/business-api.json` 快照由 ChatGPT 在后端实现单中通过 `./mvnw -DupdateOpenApi=true verify` 生成并同步提交（与 `docs/05-delivery/backend-delivery.md:21` 一致）；
  - 若希望在契约单先提交 Flyway 迁移，也应注明须保证对现有代码向前兼容且通过 `mysql-migrations` 与 `business-api-verify`。同步更新 `collaboration-process-opus.md:78,81` 和 `agent-workflow.md:41`。

---

### P2（中）

#### 3. 流程正文漏写了原图的两处核心回环步骤（“作者按 CR 改/复查”与“验收不过改单子重做”）
- **等级**：P2 中
- **文件:行号**：
  - `docs/00-workflow/collaboration-process-opus.md:129-137`
  - `docs/00-workflow/collaboration-process-opus.md:172-175`
- **问题**：
  1. 第 6.3 节编号步骤（129–137 行）只写了“审阅结论格式”（第 6 步）、“意见打架”（第 7 步）和“自动检查不过”（第 8 步），**漏掉了原图中的 `都批准了？ -> 否：带 CR -> 作者按 CR 改 -> 发回复查`** 正文步骤；同时对于高风险单（同时存在审阅方一与审阅方二），当审阅方二提出 CR 或 CI 失败后作者修改代码时，正文和 Mermaid（121 行仅指向 `A1`）未明确是否必须同时发回审阅方二复查。
  2. 第 7 节正文（172–175 行）只写了“Owner 在预发上按验收标准逐条用一遍”，**完全漏掉了原图中的 `验收过了？ -> 否 -> 改单子重做（退回作者，重走审阅）`** 这一分支；且 174 行“指标异常就关开关或回滚”未写明执行角色是 Grok。
- **修改建议**：
  1. 在 `collaboration-process-opus.md:134` 后补一条编号步骤：明确任一审阅方给出 `需修改（CR）` 时，作者按 CR 修改并发回相关审阅方复查；高风险单若审阅方二提出 CR 或修改涉及其审阅面，须一并复查，直至每个审阅位最新结论均为“批准”。
  2. 在 `collaboration-process-opus.md:173` 后补齐“验收不过时，由 Claude 改单子重做，退回作者按第 6 节重走审阅和合并，再重新预发验收”；在 174 行明确由 Grok 执行关开关或回滚。

#### 4. 第 11 节第 10 条“暂时做不到的步骤记为未执行”未豁免红框“高危操作手动批准”，存在与原图硬红线冲突的风险
- **等级**：P2 中
- **文件:行号**：
  - `docs/00-workflow/collaboration-process-opus.md:182`
  - `docs/00-workflow/collaboration-process-opus.md:187`
  - `docs/00-workflow/collaboration-process-opus.md:233`
- **问题**：
  原图明确标红强调 **`红框那一步要我批`**（改库、动防火墙、删数据必须 Owner 手动批准，DeepSeek 顶运维时也一样）。但 7.1 节把“高危操作审批”列入缺口表，紧接着 187 行和第 11 节第 10 条（233 行）一概规定“补上之前做不到的步骤，在发布报告里写明‘未执行’和原因”。按字面执行，可能被误解为“在 `deploy.yml` 拆出独立高危 job 之前，高危操作审批也可以标为未执行而直接跳过”，直接违反原图红框约束。
- **修改建议**：
  在 `collaboration-process-opus.md:187` 和 `233` 明确加一条硬例外：**高危操作（改库、动防火墙、删数据）的 Owner 手动批准不可记为“未执行”或跳过**；在拆出独立 GitHub Environment 之前，必须通过现有 `staging` Environment 的 Required reviewers 或 PR/Issue 评论取得 Owner 明确书面批准后再执行。

#### 5. 审阅位分配规则在“DeepSeek 救火接手”场景下存在无有效兜底或导致自审的漏洞
- **等级**：P2 中
- **文件:行号**：
  - `docs/00-workflow/collaboration-process-opus.md:131-133`
  - `docs/collaboration-workflow/lld-opus.md:56-60`
- **问题**：
  1. `collaboration-process-opus.md:131` 与 `lld-opus.md:56` 写“审阅方一 = Gemini；如果 Gemini 在这个 PR 里写过代码，改为 DeepSeek”。但若 **Gemini 是作者且 DeepSeek 接手救火写过代码**，两人都在 PR 里写过代码（按 133 行均不能审），此时审阅方一没有兜底人选。
  2. `lld-opus.md:60` 写审阅方二“以上人选写过这个 PR 的代码，就由 Claude 担任；Claude 也写过，就由 DeepSeek 担任”。若 **Claude 是作者且 DeepSeek 接手救火写过代码**，按此规则仍会指派 DeepSeek，违反“不能审自己写的”红线；同时 `lld-opus.md:59`“改数据、权限、算法时，选该目录的负责人”通常就是作者本人，几乎总会直接落入第 3 步。
- **修改建议**：
  将审阅方一与审阅方二的选人规则改为完整的排除列表：先排除所有在本 PR 提交过代码的角色（含原作者与接手过的 DeepSeek），审阅方一按 `Gemini → DeepSeek → Claude → ChatGPT` 顺序取首位；高风险审阅方二从剩余未写代码且非审阅方一的角色中优先选接口/上下游另一端负责人，再按 `Claude → ChatGPT → DeepSeek → Grok` 顺延。

#### 6. `agent-workflow.md` 示例表与新协作流程的角色职责直接矛盾
- **等级**：P2 中
- **文件:行号**：
  - `docs/00-workflow/agent-workflow.md:58-59`
- **问题**：
  1. 第 59 行把 `docs/05-delivery/releases/<日期>-<主题>-<后缀>.md` 列为 **Grok** 的文档示例，但 `collaboration-process-opus.md:175` 和第 10 节产出售卖表（`217` 行）明确规定发布报告由 **Claude** 核实线上后撰写，Grok 并不写发布报告；
  2. 第 58 行把 `docs/02-design/backend/backend-final-astra.md` 列为 **ChatGPT** 的文档示例，但在新流程第 4 节（`collaboration-process-opus.md:69-70`）中，`-final-` 合成方案统一由 **Claude** 撰写，ChatGPT 负责的是 `<topic>-feasibility-<模型名>.md`（可行性与工作量评估）。
- **修改建议**：
  将 `agent-workflow.md:58` 的 ChatGPT 文档示例改为 `docs/02-design/backend/<topic>-feasibility-astra.md`，将 `59` 行的 Grok 文档示例改为运维类文档或 `—`（并在 Claude 行补充发布报告路径示例，或在表格中注明各角色对应产出）。

#### 7. 规则 4 的“节点完成条件”与纯文档/工具类需求（含本 PR 自身）存在口径矛盾
- **等级**：P2 中
- **文件:行号**：
  - `docs/00-workflow/agent-workflow.md:45`
  - `CHANGELOG.md:3`
  - `CHANGELOG.md:14-24`
- **问题**：
  `agent-workflow.md:45` 规定“节点完成要同时满足：全量发布，Claude 核实线上，发布报告交给 Owner，上面九项齐全”，`CHANGELOG.md:3` 规定“每张单合并时在「未发布」末尾加一行；节点全量发布时，把属于它的行移到新的一节”。但纯文档、规范或开发工具类需求（例如本 PR `collaboration-workflow` 节点本身）不会走预发/灰度/全量部署流程，没有“核实线上”和“发布报告”，因此本 PR 在 `CHANGELOG.md:14-24` 也直接归档到了正式节点标题下而非「未发布」。按现有文字定义，纯文档节点永远无法满足“节点完成”条件。
- **修改建议**：
  在 `agent-workflow.md:45` 和 `CHANGELOG.md:3` 增加一句明确口径：纯文档、流程或本地工具类且不涉及线上部署的需求节点，合入 `main`、Owner 确认验收且九项节点文档齐全即算完成，合并时可直接归入该节点的 CHANGELOG 标题下。

#### 8. GitHub Issue / PR 模板存在三处落地可用性问题
- **等级**：P2 中
- **文件:行号**：
  - `.github/ISSUE_TEMPLATE/3-work-ticket.yml:40-52`
  - `.github/ISSUE_TEMPLATE/1-requirement.yml:36-53`
  - `.github/pull_request_template.md:5`
- **问题**：
  1. **派活单风险等级无法多选**：`3-work-ticket.yml:40-52` 中 `risk` 是单选 `dropdown`（未配置 `multiple: true`），但一张派活单完全可能同时触及多类高风险（如“接口 + 权限”或“数据 + 算法”），且 `.github/pull_request_template.md:16-21` 已设计为多选复选框，两者不一致。
  2. **需求池无法在 GitHub 上按优先级或“已定稿”筛选/排序**：`1-requirement.yml:36-53` 把 `priority`（P0–P3）和 `final`（Owner 已定稿）放在表单正文中，且 `ADR 0023:14` 决定不依赖任何标签。GitHub Issue Forms 的下拉框只在创建时生效，提交后变成普通 Markdown 文本：一则 Owner 定稿时只能手动改正文文本把 `未定` 改成 `P0`、把 `[ ]` 改成 `[x]`；二则 Claude 领需求时无法通过 GitHub UI 或 `gh issue list` 按优先级和定稿状态筛选，只能逐个点开所有打开的 `[需求]` Issue 看正文。
  3. **PR 模板 `Closes #` 存在误关父需求 Issue 风险**：`.github/pull_request_template.md:5` 只写了 `- 单：Closes #`，未提示不要填父需求 Issue 编号（如无派活单的小单或契约单，如果误填了需求 Issue 编号，合并单分支 PR 时 GitHub 会自动关闭整个需求 Issue）。
- **修改建议**：
  1. 将 `3-work-ticket.yml:40-52` 改为与 PR 模板对齐的结构（拆为“普通 / 高风险”加高风险类别 `checkboxes`，或在 `dropdown` 上启用 `multiple: true` 并注明普通与高风险不混选）；
  2. 在 `CONTRIBUTING.md` §5 建议可选轻量标签（如 `priority:P0`–`P3`、`ready`），或在 `1-requirement.yml` / `lld-opus.md:31` 明确说明不用标签时如何在标题中标注优先级（如 `[需求][P1] ...`）以便直接从列表排序筛选；
  3. 将 `.github/pull_request_template.md:5` 改为 `- 派活单：Closes #<派活单号>（只填派活单，勿填需求 Issue 以免误关；无派活单写“无”）`。

#### 9. `tools/docs/check_workflow_docs.py` 存在四处校验盲区与健壮性缺陷
- **等级**：P2 中
- **文件:行号**：
  - `tools/docs/check_workflow_docs.py:34-60`
  - `tools/docs/check_workflow_docs.py:126-129`
  - `tools/docs/check_workflow_docs.py:133-135`
  - `tools/docs/check_workflow_docs.py:146-162`
  - `tools/docs/check_workflow_docs.py:169-172`
- **问题**：
  1. **流程图覆盖检查存在“只命中 Mermaid、放过正文缺失”的假阳性且基准短语不准确**：`check_flow()`（133–135 行）直接对全文做子串匹配，不剥离 Mermaid 代码块。实测 116 个 `FLOW_PHRASES` 中有 **35 个只出现在 Mermaid 图里、正文并未写出**（包括 `作者按 CR 改`、`改完发回复查`、`改单子重做`、`退回作者，重走审阅` 等确实漏写于正文的步骤）；且 `FLOW_PHRASES` 中包含非原图原文（`"拿不准就是重大事务"`、`"解完冲突再测一次"`、`"接手那张单"`、`"盯部署、盯卡住的单、听 Owner 喊"`），还有过短易误命中的词（如 `"不过"`、`"初稿"`）。
  2. **缺少 `PyYAML` 时静默通过，且 YAML 异常处理缺失**：`check_templates()`（150–162 行）在无 PyYAML 时只打印 warning 并返回空错误列表（退出码 0）。而 `ci.yml` 的 `repo-hygiene` job（25–28 行）仅安装 Python 3.12 并不装 PyYAML——按 `tdd-opus.md:43` 接入 `repo-hygiene` 后，所有 Issue 模板校验都会静默失效。此外 `yaml.safe_load()` 未捕获 `yaml.YAMLError`，也未校验 `isinstance(form, dict)` 和 `isinstance(form.get("body"), list)`，遇到畸形或空 YAML 会直接抛异常崩溃；也未校验 `.github/ISSUE_TEMPLATE/config.yml` 和 GitHub Issue Form 必需字段（如每项的 `type`、`attributes.label`）。
  3. **`git ls-files` 未使用 `-z`**：第 169–171 行使用 `.stdout.split()`，一旦仓库出现含空格或被 Git 八进制转义的非 ASCII Markdown 路径就会解析失败（对比 `.github/workflows/ci.yml:117` 已正确使用 `git ls-files -z`）。
  4. **锚点校验未做 URL 解码**：第 128 行直接拿 `anchor.lower()` 比对，若 Markdown 链接中使用百分号编码的中文锚点（如 `#%E8%A7%84%E5%88%99-4`），未调用 `urllib.parse.unquote` 会误报缺失。
- **修改建议**：
  1. 对照原图逐项修正 `FLOW_PHRASES`；将“原图节点/分支在正文可执行步骤中覆盖”与“Mermaid 图覆盖”分开校验（或对 `strip_code(text)` 校验核心步骤），避免正文漏写却报 `116/116`；
  2. `check_templates()` 增加 `--require-yaml` 或在 CI 接入时明确安装 PyYAML；捕获 `yaml.YAMLError` 并检查顶层结构、字段 `type`/`attributes` 及 `config.yml`；
  3. 将第 170 行改为 `["git", "ls-files", "-z", "*.md"]` 并按 `\0` 切分；
  4. 第 120、128 行对 `path_part` 和 `anchor` 调用 `urllib.parse.unquote()`。

#### 10. 文档关于现有 CI、部署和缺口的表述与 `.github/workflows/ci.yml`、`deploy.yml` 不完全一致
- **等级**：P2 中
- **文件:行号**：
  - `docs/00-workflow/collaboration-process-opus.md:141-147`
  - `docs/00-workflow/collaboration-process-opus.md:181-185`
- **问题**：
  1. **§6.4 漏掉了 `ci.yml` 的第 6 个 job `mysql-migrations`，且“单元测试”缺口写为 `—` 不准确**：
     - `ci.yml` 实际包含 6 个 job（`repo-hygiene`、`enrichment-unit-tests`、`mysql-migrations`、`ai-service`、`business-api-verify`、`web`），`CONTRIBUTING.md:118,128-135` 已写齐 6 个，但 `collaboration-process-opus.md:141-147`（被 `CONTRIBUTING.md:138` 指向的对照表）完全遗漏了 `mysql-migrations`（在真实 MySQL 8.4 中验证 V1–V12 迁移与表/约束/collation）；
     - §6.4 第 144 行写“单元测试”缺口为 `—`，但实际 `services/ingestion/`、`services/annotation/` 和 `tools/`（含 `tools/catalog-release/import_catalog.py`、`tools/docs/check_workflow_docs.py`）在 `ci.yml` 中均没有任何单元测试，仅在 `repo-hygiene` 做 `py_compile` 语法检查；第 143 行“代码规范”缺口也漏了 `tools/`。
  2. **§7.1 对 `deploy.yml` 与 `deploy/staging.sh` 的现状描述有三处出入**：
     - 第 182 行写高危操作审批现状为“没有。`deploy.yml` 每次都会对预发库跑迁移”，忽略了 `deploy.yml:64` 已经配置了 `environment: staging`（配合 `docs/05-delivery/backend-delivery.md:31` 的 Required reviewers，当前是整个预发部署都走环境审批，缺的是把“改库迁移、动防火墙、删数据”从常规预发部署中拆分成独立高危任务）；
     - 第 181 行写 `deploy.yml`“只部署 Java 和 AI 服务”，实际上 `deploy/staging.sh:20,30` 还同步拉起/更新 `nginx` 配置并保障 `mysql`/`redis`；同时 `deploy.yml:2-3` 是手动 `workflow_dispatch` 触发，而原图与第 7 节 Mermaid 写“合进 main → 触发部署”，§7.1 未说明目前仍是手动触发且依赖尚未开通的 VPS self-hosted runner（`large-lunch-staging`）；
     - 第 185 行写“回滚”现状仅为“上线要求规定切回上一版 GHCR digest”，遗漏了 `deploy/staging.sh:38-45` 已实现“启动/冒烟失败时自动回退到 `last-good` 镜像 digest”，真正缺失的是“手动触发回滚入口、数据/开关回滚方案及恢复演练记录”。
- **修改建议**：
  1. 在 `collaboration-process-opus.md:141-147` 补入 `mysql-migrations`（可归入契约/迁移检查或补充注释行），把“代码规范”缺口补上 `tools/`，把“单元测试”缺口改为 `services/ingestion`、`services/annotation` 与 `tools/` 暂无 CI 单测；
  2. 按 `deploy.yml` 和 `deploy/staging.sh` 实际内容修正 `collaboration-process-opus.md:181-185`（说明已有 `environment: staging` 整体门禁但尚未拆分高危步骤、`deploy/staging.sh` 含 `nginx` 及失败自动回退上一版 digest、且目前为手动触发）。

---

### P3（低）

#### 11. `lld-opus.md` 中安全头配置文件路径错误
- **等级**：P3 低
- **文件:行号**：`docs/collaboration-workflow/lld-opus.md:67`
- **问题**：高风险路径表中写了 `deploy/security-headers.conf`，但仓库中 `deploy/` 下只有 `compose.staging.yaml`、`nginx.conf`、`staging.sh`，该文件实际位于 `apps/web/deploy/security-headers.conf`。
- **修改建议**：改为 `apps/web/deploy/security-headers.conf`（并可补充 `deploy/nginx.conf`、`apps/web/deploy/nginx.conf`）。

#### 12. `作者 rebase 最新 main` 副标题措辞与原图有细微出入
- **等级**：P3 低
- **文件:行号**：
  - `docs/00-workflow/collaboration-process-opus.md:113`
  - `docs/00-workflow/collaboration-process-opus.md:129`
  - `tools/docs/check_workflow_docs.py:47`
- **问题**：原图 `作者 rebase 最新 main` 框内副标题写的是 **`解完冲突再查一次`**（箭头回到 `和 main 冲突？` 菱形），而文档和脚本写成了 **`解完冲突再测一次`**。工程上“解完冲突再跑一次本单测试”是好实践，但不应把改写后的措辞当作原图原文放进 `FLOW_PHRASES`。
- **修改建议**：正文与 Mermaid 保留原图语义“解完冲突再查一次（是否仍冲突），并把本单测试再跑一遍”，脚本对应改用原图短语。

#### 13. `CONTRIBUTING.md` 允许 `Squash and merge` 未排除含多人/多模型提交的 PR
- **等级**：P3 低
- **文件:行号**：`CONTRIBUTING.md:81`（对照 `docs/00-workflow/collaboration-process-opus.md:70,137`、`docs/00-workflow/agent-workflow.md:18`）
- **问题**：`CONTRIBUTING.md:81` 允许“琐碎提交较多时可用 Squash and merge”，而 `collaboration-process-opus.md:70` 和 `agent-workflow.md:18` 要求合并包含他人提交的分支（如合入三方方案原稿的契约单、DeepSeek 救火接手写过提交的单）时保留原作者和已有提交。若对这类 PR 执行 Squash and merge，会抹掉原作者/DeepSeek 的提交归属与模型后缀。
- **修改建议**：在 `CONTRIBUTING.md:81` 补充一句“包含多角色提交的 PR（如方案合成契约单、DeepSeek 接手过的单）不得使用 Squash and merge，必须使用 merge commit 保留原作者提交”。

#### 14. 多处配套文档的细节口径不够对齐
- **等级**：P3 低
- **文件:行号**：
  - `AGENTS.md:9`
  - `docs/00-workflow/collaboration-process-opus.md:69`
  - `docs/00-workflow/collaboration-process-opus.md:87-93`
  - `docs/collaboration-workflow/lld-opus.md:87`
- **问题**：
  1. `AGENTS.md:9` 写 `命名为 docs/<topic>-<模型名>.md`，省略了子目录层级，且固定原名例外列表漏了 `CHANGELOG.md`、`docs/README.md` 和各服务 `README.md`（与 `agent-workflow.md:11,13` 相比略不完整）；
  2. `collaboration-process-opus.md:69` 三方方案文件名硬编码了 `-opus`、`-neon`、`-astra`，未按规则写成 `-<模型名>` 以兼容 DeepSeek 顶班或换模型；同时 70 行合入三份原稿分支后不再单独开 PR，需注明合入后手动清理这三条远端草案分支；
  3. `collaboration-process-opus.md:87-93` 目录负责表把根目录说明文件归为“Claude 起草，Owner 定”，未加注“各单按规则 4 追加 `CHANGELOG.md`、同步 `README.md` 除外”；另外表里未涵盖 `tools/docs/`（本 PR 新增）和 `scripts/`；
  4. `lld-opus.md:87` 写“仓库开了‘合并后自动删除分支’，不用手动删”，但 `CONTRIBUTING.md:106` 与 `spec-opus.md:36` 均说明这是待确认/建议手动配置的仓库设置，且本地分支和未开 PR 的方案草案分支仍需手动清理。
- **修改建议**：逐一微调上述四处措辞，与规则正文保持同一口径。

#### 15. 模板与外围文档的小幅完善建议
- **等级**：P3 低
- **文件:行号**：
  - `.github/ISSUE_TEMPLATE/2-data-request.yml:47-49`
  - `.github/ISSUE_TEMPLATE/3-work-ticket.yml:18`
  - `.github/pull_request_template.md:50`
  - `docs/05-delivery/backend-delivery.md:27`（本 PR 范围外提示）
- **问题与修改建议**：
  1. `2-data-request.yml:47-49` 的合规勾选框建议补入“来源能否展示、能否发给外部模型已按 `data-requirements.md` 登记”，与 `collaboration-process-opus.md:60` 对齐；
  2. `3-work-ticket.yml:18` 负责人选项 `Claude（前端）` 建议改为 `Claude（技术负责人、前端）`，以便契约单和文档单选择；
  3. `.github/pull_request_template.md:50` 自查清单建议补齐“新增文档文件名以 `-<模型名>` 结尾”与“审阅方均未在本 PR 写过代码”（对应 `agent-workflow.md:64`）；
  4. 顺带提示：存量文档 `docs/05-delivery/backend-delivery.md:27` 仍写 `ci.yml` 有“五个 job”（未计入 `web`），本 PR 不改后端交付手册可保持不动，建议后续由运维/后端单顺带同步。

---

## 第 11 节补充规则（10 条）逐条评估摘要

| 编号 | 规则概要 | 合理性与可执行性 | 是否与原图冲突 |
| --- | --- | --- | --- |
| 1 | 需求池、数据需求单、派活单用 GitHub Issue + 模板 | 方向合理；但目前不建标签导致需求池无法按优先级/已定稿筛选排序（见问题 8） | 无冲突 |
| 2 | 节点文档按需求算，每张单更新受影响部分 | 合理且 Owner 已选定；建议补充纯文档/工具类非部署节点的完成口径（见问题 7） | 无冲突 |
| 3 | 方案“互不看”的分支与文件做法 | 可执行；文件名建议改用 `-<模型名>` 并补清理三条草案分支说明（见问题 14） | 无冲突 |
| 4 | 契约先合 | 理念合理，但**把 `contracts/openapi/business-api.json` 纳入契约单直接与 `OpenApiTest` CI 冲突**，必须拆分规范与快照（见问题 2） | 无冲突 |
| 5 | 审阅方一默认 Gemini、审阅方二选法、评论格式 | 评论格式适配单 GitHub 账号合理；DeepSeek 救火场景下审阅位兜底有漏洞（见问题 5） | 无冲突 |
| 6 | Claude 是争议一方时直接交 Owner | 规则本身正确，但**原图已明确写出 `拿不准或是当事方，交给你`，不应归类为本文补充规则**（见问题 1） | 归类与原图事实不符 |
| 7 | rebase 后仅对自己的单分支用 `--force-with-lease` | 合理可执行，安全边界清晰 | 无冲突 |
| 8 | “顶不住”触发条件（求助 / 超两天 / Owner 点名） | 合理可执行；可微调说明“等待前置依赖或外部审批时间另计” | 无冲突 |
| 9 | 发布报告、分析报告、复盘的内容与路径 | 合理可执行，符合 ADR 0010 目录规范 | 无冲突 |
| 10 | 第 7 节暂时做不到的步骤在发布报告记“未执行” | 过渡期可行，但**必须明确豁免红框“高危操作 Owner 手动批准”**，不可跳过（见问题 4） | 未豁免红框时有冲突风险 |

---

## 实际运行过的命令与结果

以下命令均在评审克隆目录 `<review-root>` 内以只读方式执行（未修改仓库文件、未提交或推送）：

1. **查看基线、HEAD、提交记录与 diff 统计**
   - 命令：
     ```sh
     git status --short
     git rev-parse --short origin/main && git rev-parse --short HEAD
     git log --format='%h %s' origin/main..HEAD
     git diff --stat origin/main...HEAD
     git diff --name-status origin/main...HEAD
     ```
   - 结果：
     - 工作区干净；`origin/main` = `fbbd636`，`HEAD` = `58e0036`。
     - 共 3 条提交，均以 `-opus` 结尾：`bb1ce50`、`659158a`、`58e0036`。
     - 共变更 23 个文件（`1143 insertions(+), 86 deletions(-)`），全部为文档、模板、原图与 `tools/docs/check_workflow_docs.py`。

2. **运行工作流文档检查脚本与 Python 语法检查**
   - 命令：
     ```sh
     python3 tools/docs/check_workflow_docs.py
     python3 -m py_compile tools/docs/check_workflow_docs.py
     ```
   - 结果：
     - 退出码 `0`：
       ```text
       links: ok
       flow chart coverage: ok
       retired rules: ok
       templates: ok
       flow elements checked: 116; markdown files checked: 100
       ```
     - `py_compile: ok`（本机已安装 PyYAML 6.0.2，运行后已清理产生的 `__pycache__` 以保持克隆目录洁净）。

3. **只读验证 `check_workflow_docs.py` 正文与 Mermaid 覆盖差异及锚点逻辑**
   - 命令：通过 `python3 -c` 导入只读校验 `strip_code(PROCESS_DOC)` 对 `FLOW_PHRASES` 的覆盖情况，并检查 `slug()` 与 `git ls-files -z "*.md"`。
   - 结果：116 条 `FLOW_PHRASES` 中有 **35 条仅在 Mermaid 代码块中命中、正文缺失**（含 `作者按 CR 改`、`改完发回复查`、`改单子重做`、`退回作者，重走审阅` 等）。

4. **核对跨文档规则引用、OpenAPI 测试与仓库文件路径**
   - 命令：
     ```sh
     git grep -n "business-api.json\|updateOpenApi" services/business-api/
     git ls-files services/ tools/ deploy/
     git ls-files "*security*" "*nginx*"
     git grep -n "五项\|五个 job\|每次合并\|由 Owner 决定\|草案分支\|不主动\|后强推\|merge commit\|Squash" -- AGENTS.md CONTRIBUTING.md README.md CHANGELOG.md docs/README.md docs/00-workflow/ docs/collaboration-workflow/ docs/adr/ docs/05-delivery/backend-delivery.md
     ```
   - 结果：确认 `OpenApiTest.java:27-36` 严格校验 `contracts/openapi/business-api.json` 与运行时 `/v3/api-docs` 一致；确认 `security-headers.conf` 位于 `apps/web/deploy/security-headers.conf`；确认 `docs/05-delivery/backend-delivery.md:27` 仍写着 CI 有“五个 job”。

5. **直接读取并逐框核对原图 `docs/00-workflow/collaboration-flow.webp`（及同内容 PNG `collaboration-flow.png`）**
   - 通过图像读取与只读内存区域放大核对，确认原图关键文本为 `拿不准或是当事方，交给你`、`解完冲突再查一次`、`接手那张派活单`、`盯部署、盯卡住、听你喊` 等。

— Gemini（-neon），审阅方一
