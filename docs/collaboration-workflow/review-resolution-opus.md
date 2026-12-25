# 审阅意见处理记录：多 Agent 协作流程 v2（Opus）

2026-12-21，Owner 要求开 Antigravity 审阅，再按规程合进 `main`。审阅方一是 Gemini（Antigravity，`gemini-4-neon-high`），审的是 PR #8 的 `58e0036`。结论是需修改（CR），共 15 条：P1 2 条、P2 8 条、P3 5 条，没有 P0。原文见 [docs/04-reviews/collaboration-workflow-review-neon.md](../04-reviews/collaboration-workflow-review-neon.md)。存进仓库前，只把审阅时用的本机临时目录换成了 `<review-root>`，其他没改。

改之前对照原图、代码和 GitHub 设置逐条核实了审阅的依据，结论都成立。例如：

- 把原图放大看，“Claude 裁决分歧”框里写的是“拿不准或是当事方，交给你”，“作者 rebase 最新 main”框里写的是“解完冲突再查一次”。初稿两处都读错了。
- `OpenApiTest` 拿运行时的 `/v3/api-docs` 和 `contracts/openapi/business-api.json` 逐项比对，契约单先改快照，CI 一定失败。
- `deploy.yml` 已经用了 `staging` environment；`deploy/staging.sh` 会更新 Nginx，启动或冒烟失败时自动切回 `last-good` 镜像。
- 仓库已经开了“合并后自动删除分支”（2026-12-21 用 GitHub API 核实）。

这个 PR 是 Claude 写的。按流程 6.3 第 7 步，Claude 是当事方，不裁决本 PR 的分歧，有分歧交 Owner。这一轮没有分歧，15 条全部采纳。只有第 15 条第 4 小项按审阅意见不在本 PR 改。

“验证”一列里的“脚本”指 `tools/docs/check_workflow_docs.py`，反向验证见 [TDD 第 5 节](tdd-opus.md#5-第一轮审阅后的反向验证)；“人工”是通读改后的文字确认的。

| 编号 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- |
| P1-1 | 原图“拿不准或是当事方，交给你”被读成“拿不准就是重大事务”，当事方回避还被列成了补充规则 | 6.3 的 mermaid 图和正文第 7 步改成原文；第 11 节删掉这条；ADR 0021、`AGENTS.md`、`CONTRIBUTING.md` 和角色表里 Owner 的职责一起改 | 脚本：原图文字逐字检查；“拿不准就是重大事务”“拿不准交 Owner”列入旧说法 |
| P1-2 | 契约单改 `contracts/openapi/` 快照，`OpenApiTest` 会失败 | 第 5 节：契约单只改设计文档（`docs/03-specs/api/`、节点的 API 说明和 LLD）；快照由后端实现单用 `./mvnw -DupdateOpenApi=true verify` 生成后提交，Flyway 迁移也跟后端单走。第 10 节、规则 4 的 API doc 一行和本节点 API 说明同步改 | 脚本：“并同步 `contracts/openapi/` 快照”“API 写进 `contracts/openapi/`”列入旧说法 |
| P2-3 | 正文漏了“作者按 CR 改、发回复查”和“验收不过，改单子重做”；回滚没写谁做 | 6.3 加第 6 步，写清复查发给谁，以及高风险单什么时候两位审阅方都要复查。第 7 节改成 7 个编号步骤，补上验收不过的分支，写明由 Grok 关开关或回滚 | 脚本：原图文字必须出现在正文里，只在 mermaid 图里出现不算 |
| P2-4 | “未执行”没有把高危操作的 Owner 批准排除在外 | 第 7 节第 2 步、7.1 末尾、第 11 节第 10 条都写明：高危操作的 Owner 批准不能跳过，也不能记为未执行。拆出单独的审批任务之前，Grok 在 PR 或派活单里写明要做的高危操作，Owner 回复批准后再执行。`CONTRIBUTING.md` §4、§5 同步 | 人工 |
| P2-5 | DeepSeek 接手过的单，审阅位可能没人可选，或者变成自审 | 改成先列排除名单：所有在 PR 里写过代码的角色。审阅方一按 Gemini → DeepSeek → Claude → ChatGPT 取第一个；审阅方二优先接口另一端或该领域的负责人，再按 Claude → ChatGPT → DeepSeek → Grok 顺延；都取不到由 Owner 指定。LLD 第 4 节加了四个场景的例子 | 人工，按例子逐个推演 |
| P2-6 | 示例表里 ChatGPT 写合成方案、Grok 写发布报告，和角色分工矛盾 | ChatGPT 改为 `<topic>-feasibility-astra.md`；Grok 改为“—（发布报告由 Claude 写）”；Claude 一行加上发布报告的例子 | 人工 |
| P2-7 | 纯文档节点永远满足不了“全量发布”这个完成条件 | 规则 4、ADR 0022、`CHANGELOG.md` 说明、LLD 第 6 节、第 11 节第 2 条：不上线部署的节点，合进 `main`、Owner 确认验收、九项齐全就算完成，CHANGELOG 条目直接写在节点标题下 | 人工 |
| P2-8 | 风险等级不能多选；需求池没法按优先级看；`Closes #` 可能把整个需求关掉 | 派活单拆成“普通 / 高风险”加可多选的类别 `risk-areas`。需求模板去掉优先级和定稿字段，Owner 定稿时在标题里写 `[需求][P1]`；可选的 `P0`–`P3` 标签写进 `CONTRIBUTING.md` §5。PR 模板写明只填派活单号。ADR 0023、LLD 第 2、3 节同步 | 脚本：派活单必须有 `risk-areas`，需求模板不再要求 `priority` |
| P2-9 | 检查脚本：只在图里出现也算覆盖，短语不是原文；没装 PyYAML 时静默通过，坏 YAML 会崩；`git ls-files` 没用 `-z`；锚点没有解码 | 重写：逐字转录原图 132 处文字，分成“正文”和“mermaid 图”两项检查，很短的文字连同上下文一起找。PyYAML 改为必需，只有加 `--skip-yaml` 才跳过；捕获 `YAMLError`，按 GitHub issue form 的结构校验，并检查 `config.yml`。改用 `git ls-files -z`；路径和锚点先 `unquote` | TDD 第 5 节，13 项反向验证全部报出 |
| P2-10 | 6.4 漏了 `mysql-migrations`，单元测试的缺口写成“—”；7.1 的部署现状有三处不准 | 6.4 补上 `mysql-migrations`，代码规范和单元测试的缺口加上 `ingestion`、`annotation` 和 `tools/`。7.1 重写部署、高危操作审批、回滚三行：手动触发、self-hosted runner、Nginx、`staging` environment、`last-good` 自动回退。HLD 同步 | 人工，对照 `ci.yml`、`deploy.yml`、`deploy/staging.sh` |
| P3-11 | LLD 里安全头的路径错了 | 改成 `apps/web/deploy/security-headers.conf`，并补上 `apps/web/deploy/nginx.conf`、`deploy/nginx.conf` | 人工，文件都存在 |
| P3-12 | “解完冲突再测一次”不是原文 | 改成原文“解完冲突再查一次”，正文写明查什么：确认不再冲突，并把本单的测试再跑一遍。规则 3 同步 | 脚本：“解完冲突再测一次”列入旧说法 |
| P3-13 | 允许 squash 会抹掉别的角色的提交 | `CONTRIBUTING.md` §3、6.3 第 9 步、ADR 0021、LLD 第 5 节：PR 里有别的角色的提交时不能 squash | 人工 |
| P3-14 | 配套文档口径不齐 | `AGENTS.md` 的命名写成 `docs/<目录>/<topic>-<模型名>.md`，列全保持原名的文件；方案文件名改用 `<模型名>` 占位，并写明合成后由 Claude 删除三条草案分支；目录表注明按规则 4 追加 CHANGELOG、更新 README 不受目录限制，加上 `tools/docs/` 和 `scripts/`；LLD 写明自动删分支已开启，但本地分支和草案分支要手动删 | 人工；自动删分支用 GitHub API 核实 |
| P3-15 | 模板和外围文档的小改 | 数据需求单加一项“来源能否展示、能否发给外部模型已登记”；派活单负责人写成“Claude（技术负责人、前端）”；PR 自查加“新文档带后缀”“审阅方都没有在本 PR 写过代码”。`backend-delivery.md` 里“五个 job”按审阅意见不在本 PR 改，留给以后的运维或后端单 | 脚本：模板结构检查 |

## 顺带改的

对照原图重新逐字转录时，又找到几处和原图不一致的措辞，一并改成原文：

- DeepSeek 泳道：“盯部署、盯卡住、听你喊”“接手那张派活单”。初稿写成了“盯卡住的单”“接手那张单”，现在都列入旧说法。
- 第 7 节 mermaid 图的两条连线标签：“是：改库、动防火墙、删数据”“验收通过”。
- 6.3 mermaid 图里“作者按 CR 改”框的副标题“改完发回复查”和连线“发回复查”。
- 第 9 节“能顶的位置”改成原图的“可顶”。

## 复查

改完后发回 Antigravity 复查，对象是 `e9fde45`。结论是**批准**：第一轮 15 条都已解决，没有新的 P0–P2。原文见 [docs/04-reviews/collaboration-workflow-rereview-neon.md](../04-reviews/collaboration-workflow-rereview-neon.md)。

另有 3 条 P3 建议，审阅方写明不阻塞批准，留给以后的单：

1. PR 模板里 CHANGELOG 那一项，注明不上线部署的节点直接写在节点标题下。
2. 检查脚本的三处边界：`## 自查` 也算必需小节；传入仓库外的 Markdown 时不报 `ValueError`；PR 模板缺失时捕获 `OSError`。
3. 契约单合入了三份方案原稿时，写过方案原稿的角色算不算“在这个 PR 里提交过代码”，在 LLD 第 4 节写清楚。这一条涉及第 11 节第 5 条，由 Owner 定。

批准以后，本 PR 只补了审阅记录（复查原文、本节、Spec、CHANGELOG、README 和文档索引里的审阅说明，AC 和 TDD 里的结果与文件数），没有改规则、模板和脚本。

## Owner 确认后的小单（2026-12-25）

Owner 确认第 11 节后，开了一张小单记下确认，并处理上面 3 条 P3 建议：

| 建议 | 处理 | 验证 |
| --- | --- | --- |
| 1 | PR 模板的 CHANGELOG 一项注明：不上线部署的纯文档、流程或工具节点，直接写在节点标题下 | 人工 |
| 2 | `## 自查` 列为 PR 模板的必需小节；所有读文件的地方经同一个函数，读不了时记成问题，不崩溃；仓库外的文件按原路径显示 | [TDD 第 6 节](tdd-opus.md#6-复查建议的反向验证2026-12-25)，4 项反向验证 |
| 3 | 按 Owner 的选择写清：契约单合入的三份方案原稿不算“在这个 PR 里提交过代码”，写过原稿的角色仍然可以审。改在 6.3 第 3 步、第 11 节第 5 条、ADR 0021 和 LLD 第 4 节（加了一个契约单的例子） | 人工 |

## PR #10 的审阅（2026-12-25）

审阅方一 Gemini（Antigravity，`gemini-4-neon-high`）审的是 PR #10 的 `b905857`，结论需修改（CR）：P2 1 条、P3 2 条，没有 P0、P1。原文见 [docs/04-reviews/confirm-workflow-rules-review-neon.md](../04-reviews/confirm-workflow-rules-review-neon.md)，原样存入。

| 编号 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- |
| P2-1 | 链接检查读锚点目标时没经过 `read()`，目标读不了会崩溃；`cache.setdefault` 每次都先读文件，缓存没起作用 | `anchors()` 改成只解析文本；链接检查里每个文件只经 `read()` 读一次，结果缓存，读不了时只记一次“cannot read”，也不再误报缺锚点 | [TDD 第 7 节](tdd-opus.md#7-pr-10-审阅后的反向验证2026-12-25)第 18、19 项 |
| P3-1 | TDD 第 17 项写“每项检查都报 cannot read”，其实模板检查不读流程文档；模板检查的 `load()` 没经过 `read()` | 第 17 项按实际输出改写；`load()` 先经 `read()` 读，再解析，解析失败报“cannot parse”，第 5 项同步 | TDD 第 17、21 项 |
| P3-2 | AC-5 没列“自查”，结果列还是合并前的说法 | AC-5 补上“自查”，结果列写明已合进 `main`、New issue 页面由 Owner 顺带确认 | 人工 |

顺带改的：`read()` 也接住不是 UTF-8 的文件（TDD 第 20 项），以前会抛 `UnicodeDecodeError`。审阅之外，Owner 同日提出用 GitHub 自带的看板、原生 Review 和规则集落地流程，作为新需求 #11 另算节点，Spec 第 6 节、AC 末尾和 `CHANGELOG.md` 各加了一句指过去。

复查：审阅方一复查 `0dbf371`，结论批准，没有 P0–P2，原文见 [docs/04-reviews/confirm-workflow-rules-rereview-neon.md](../04-reviews/confirm-workflow-rules-rereview-neon.md)。留下 1 条 P3 建议：[文档索引](../README.md)的「04 评审」补上 PR #10 的审阅和复查链接，并同步 AC-3 和 TDD 里的文件数。合并前顺手改了，根 `README.md` 的协作流程一节也补了确认一句。
