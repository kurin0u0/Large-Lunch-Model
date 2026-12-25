# AC：用 GitHub 自带功能落地协作流程（Opus）

来自需求 [#11](https://github.com/kurin0u0/Large-Lunch-Model/issues/11) 的验收标准。结果列在对应的单合并后填写。

| 编号 | 验收标准 | 怎么验证 | 结果 |
| --- | --- | --- | --- |
| AC-1 | 需求、数据需求单、派活单三个 Issue 模板开出来的 Issue 自动带上对应的类型标签 | 文档检查脚本核对模板里的 `labels`；用每个模板各开一张 Issue 看标签 | 待设置单 |
| AC-2 | 看板链接到本仓库，六列齐全；Issue 自动进看板；派活单随 PR 的状态在“待开发”“开发中”“审阅中”之间自动移动，关闭后到“已完成”；fork 来的 PR、不是自己人开的 Issue 和提交的 Review 都挪不动卡；同步上线后看板的 Auto-add 和 Item added 已关闭 | [TDD](tdd-opus.md) 第 4 节，E-4、E-10 | 待 Owner 建看板和令牌、看板同步单 |
| AC-3 | 每个需求节点一个里程碑，需求定稿时建，节点下的 Issue 和 PR 都挂在上面，节点完成时关闭 | 「协作流程 v2」已关闭；本节点的 Issue 和 PR 都挂在「GitHub 原生协作」 | 进行中 |
| AC-4 | 三个角色 App 和 gate App 建好：每个只有一个安装、只选了本仓库、权限和 [LLD 第 2 节](lld-opus.md#2-app-和环境owner-在网页上做)一致、Webhook 关着；角色 App 的私钥只在 Owner 的 Mac 上，权限 600；gate App 的私钥只在环境 `review-gate` 里 | 角色 App 跑 `submit_review.py --check`（安装、仓库、权限）；Owner 在 App 设置页核对 Webhook 和 gate App；`ls -l` 看私钥目录 | 待 Owner 建 App |
| AC-5 | 测出 App 的批准算不算进规则集的必需批准，Contents 只读、读写各测一次，结果和依据记进 TDD，并据此定第二步走情况 A 还是 B | [LLD 第 9 节](lld-opus.md#9-实测-app-的批准算不算数)第一次探针，TDD E-1 | 待测 |
| AC-6 | 规则集第一步生效：必须走 PR、CI 六项必过、只能用 merge commit、禁止强推和删除 `main`、没有绕过名单 | TDD E-2；用 Owner 令牌跑 `check_settings.py` 以 0 退出 | 待 Owner 导入 |
| AC-7 | 规则集第二步按情况 A 或 B 生效（[LLD 第 10 节](lld-opus.md#10-切换与回退)）：`review-gate` 必过且只认 gate App；当前 head 上的批准才算；对话要解决；情况 A 另外要求 1 个原生批准 | LLD 第 9 节第二次探针，TDD E-3、E-5 到 E-7、E-11、E-12 | 待 AC-5 |
| AC-8 | 审阅位检查：写过代码的角色批准不算，方案原稿不算写过代码，风险等级以 PR 标签为准且不低于派活单，高风险要两个不同角色，有人要求修改就不过，读不全就判失败。人选审阅位，检查只核对 | `review_gate.py` 的单元测试，TDD 第 1 节 | 待审阅位检查单 |
| AC-9 | 带凭据的任务只跑 `main` 上的代码：两个环境只允许 `main`；PR 改检查程序、角色表或工作流绕不过审阅条件 | TDD E-8、E-9、E-12 | 待审阅位检查单、看板同步单 |
| AC-10 | 配置写成代码：规则集、标签、角色表、看板配置都在仓库里，比对脚本能发现 GitHub 上的设置和仓库里的不一致，读不到的项目报“无法验证” | `check_settings.py` 的单元测试，TDD 第 3 节 | 待设置单 |
| AC-11 | 文档以 GitHub 设置为准：流程文档、`CONTRIBUTING.md`、`AGENTS.md`、PR 模板和规则文档不再写“没法点 Approve”“以评论为准”这类说法，过渡期的结束条件写清楚 | 文档检查脚本的旧说法检查（规则文档和 PR 模板）；人工通读 | 契约单 |
| AC-12 | 节点九项齐全 | 查看本目录、ADR 0024–0026、`CHANGELOG.md`、`README.md` | 契约单 |
| AC-13 | 每张单按流程 6.3 审阅；本节点涉及密钥，契约单和实现单都有审阅方二 | 各 PR 的 Review 或审阅评论；契约单的见[处理记录](review-resolution-opus.md) | 进行中 |
| AC-14 | Owner 验收，并确认流程文档第 11 节第 11 条 | Owner 回复 | 待验收 |

本节点不上线部署。按[规则 4](../00-workflow/agent-workflow.md#规则-4开发节点按需求算)，各单合进 `main`、Owner 确认验收、九项齐全就算完成，完成时关闭里程碑「GitHub 原生协作」。
