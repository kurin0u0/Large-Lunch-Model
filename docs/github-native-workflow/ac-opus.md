# AC：用 GitHub 自带功能落地协作流程（Opus）

来自需求 [#11](https://github.com/kurin0u0/Large-Lunch-Model/issues/11) 的验收标准。结果列在对应的单合并后填写。

| 编号 | 验收标准 | 怎么验证 | 结果 |
| --- | --- | --- | --- |
| AC-1 | 需求、数据需求单、派活单三个 Issue 模板开出来的 Issue 自动带上对应的类型标签 | 文档检查脚本核对模板里的 `labels`；用每个模板各开一张 Issue 看标签 | 待设置单 |
| AC-2 | 看板链接到本仓库，六列齐全；新开的 Issue 自动进看板；派活单随 PR 的状态在“待开发”“开发中”“审阅中”之间自动移动，关闭后到“已完成”；fork 来的 PR 挪不动卡 | 按 [TDD](tdd-opus.md) 第 4 节和 E-4 走一遍 | 待 Owner 建看板和令牌、看板同步单 |
| AC-3 | 每个需求节点一个里程碑，节点下的 Issue 和 PR 都挂在上面，节点完成时关闭 | 「协作流程 v2」已关闭；本节点的 Issue 和 PR 都挂在「GitHub 原生协作」 | 进行中 |
| AC-4 | 三个 App 建好、只装在本仓库、权限和 [HLD 第 3 节](hld-opus.md#3-身份与密钥)一致；私钥只在 Owner 的 Mac 上，权限 600 | `submit_review.py --check`；`ls -l` 看私钥目录 | 待 Owner 建 App |
| AC-5 | App 提交的批准能被规则集算进去；算不进去时按 LLD 第 10 节的备选执行 | [LLD 第 9 节](lld-opus.md#9-实测-app-的批准算不算数)的探针测试 | 待测 |
| AC-6 | 规则集第一步生效：必须走 PR、CI 六项必过、禁止强推和删除 `main` | `GET .../rules/branches/main` 列出四类规则；`check_settings.py` 无差异 | 待 Owner 导入 |
| AC-7 | 规则集第二步生效：至少 1 个批准、新提交后旧批准作废、对话要解决、`review-gate` 必过 | 同上；一张只有作者角色批准的探针 PR 被挡住 | 待 AC-5 |
| AC-8 | 审阅位检查按流程 6.3 第 3 步判断：写过代码的角色批准不算，方案原稿不算写过代码，高风险要两个不同角色，有人要求修改就不过 | `review_gate.py` 的单元测试，见 [TDD](tdd-opus.md) | 待审阅位检查单 |
| AC-9 | 配置写成代码：规则集、标签、角色表都在仓库里，比对脚本能发现 GitHub 上的设置和仓库里的不一致 | `check_settings.py` 对故意改坏的配置报错 | 待设置单 |
| AC-10 | 文档以 GitHub 设置为准：流程文档、`CONTRIBUTING.md`、`AGENTS.md`、PR 模板和规则文档不再写“没法点 Approve”“以评论为准”这类说法，过渡期写法写清楚何时结束 | 文档检查脚本的旧说法检查；人工通读 | 契约单 |
| AC-11 | 节点九项齐全 | 查看本目录、ADR 0024–0025、`CHANGELOG.md`、`README.md` | 契约单 |
| AC-12 | 每张单按流程 6.3 审阅；本节点涉及密钥，契约单和实现单都有审阅方二 | 各 PR 的 Review 或审阅评论 | 进行中 |
| AC-13 | Owner 验收 | Owner 回复 | 待验收 |

本节点不上线部署。按[规则 4](../00-workflow/agent-workflow.md#规则-4开发节点按需求算)，各单合进 `main`、Owner 确认验收、九项齐全就算完成，完成时关闭里程碑「GitHub 原生协作」。
