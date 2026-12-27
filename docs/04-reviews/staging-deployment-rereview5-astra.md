审阅结论：需修改（CR）

| 项目 | 内容 |
|---|---|
| 审阅者 | ChatGPT（Codex，`-astra`），后端和算法负责人，审阅方二 |
| 复查基线 | `8817e76` |
| 新 HEAD | `bdc90ba`，干净的 detached HEAD，共 4 条提交、19 个文件 |
| 审阅方式 | 仅审阅本轮 diff、直接调用的代码、第四次复查原文、审阅方一补充说明及处理记录第九节。执行 `git diff --check`、6 个 Shell 脚本的 `bash -n`、Bash 3.2 信号及退出陷阱桩测试、Python 临时目录故障注入和 manifest 假数据测试。未运行部署及运维脚本、MySQL、容器或远程操作，未重复审阅方一已经完成的实库检查。临时目录已清理，仓库无修改。 |
| 总体结论 | **需修改（CR）**。上次 3 条 P1 中，回滚入口信号窗口、双链正确时仍强制重写的问题已解决。`astra-R5-P1-3` 的常规路径已修复，但故障注入仍能复现未恢复状态丢失。另发现本轮新增的链接恢复、清理及备份巡检问题。按协作流程 §6.3，修复后应发回两个审阅位复查。 |

## 一、上一轮意见逐条核实

### 1.1 第四次复查第二节的 19 条意见

| 编号 | 核实结果 | 依据 |
|---|---|---|
| astra-R5-P1-1 | 已解决 | `deploy/staging_runtime.sh:101–134,151–185` 先置 `ROLLBACK_IN_PROGRESS=true`，再置 `ROLLBACK_ATTEMPTED=true`。Bash 3.2 用 DEBUG trap 在第 102、107、108、111–115、117–119 行分别注入 TERM，11 组均恰好回滚一次、退出 143，成功和失败分别进入正确的收尾路径。 |
| astra-R5-P1-2 | 已解决 | `deploy/release_manager.py:143–170,678–735` 先比较链接，仅修复不一致项，最后按重读结果判断。临时目录中以绝对路径链接和等价相对路径预期值测试，注入禁止写入的函数，零写入并返回 `not_promoted`。 |
| astra-R5-P1-3 | **部分解决** | `deploy/release_manager.py:475–503,809–815,850–852,869–874`、`scripts/ops/health-monitor.sh:13–54`。普通中断后已能持久告警，但在 `.failed-release` 写成功、`.last-unrecovered-failed` 写失败后，下一次 preflight 会把候选认作已受保护，跳过补写指针并删除进行中标记，实测复现。详见第二节。 |
| astra-R5-P2-1 | 已解决 | `deploy/release_manager.py:563–575,644–676` 在提交点之后重抛原异常，不回退 `previous`。临时注入完成 `current` 替换后抛异常，实测 `previous` 保留原 `current`，对账返回 `promoted`；代码亦检查恢复标记及上一版目标。 |
| astra-R5-P2-2 | 部分解决 | `deploy/release_manager.py:263–283,420–466` 已持久化原始双链，模拟仅完成 `previous` 切换即中断，preflight 成功恢复原目标。但恢复所依赖的 `prior_previous` 尚未纳入独立清理保护，实测可先被删除。 |
| astra-R5-P2-3 | 已解决 | `deploy/release_manager.py:143–157,598–608,718–729,883–886,918–923` 通过解析后的直接子目录名收集保护对象，并在恢复标记存在时拒绝两条清理路径。`scripts/ops/check-staging-config.py:1494–1535` 增加绝对路径及双重故障回归测试。 |
| astra-R5-P2-4 | 不改的理由可以接受 | `deploy/release_manager.py:121–132,935–943` 仍依赖时间排序。`docs/staging-deployment/review-resolution-neon.md:330` 已明确由第二阶段引入 generation，当前延期可以接受；`docs/05-delivery/backend-delivery.md:87` 和 `docs/staging-deployment/lld-neon.md:47` 的 NTP 前提只能降低风险，不能保证时钟单调，实际放开独立清理前仍须落实加固。 |
| astra-R5-P2-5 | 已解决 | `deploy/release_manager.py:746–768,783–786,848–852,929–949` 将进行中候选纳入清理保护，同时允许失败处理操作本次候选。`scripts/ops/check-staging-config.py:1536–1570` 覆盖保留窗口外候选、损坏标记及失败改名。原问题已关闭，其他恢复目标的保护见第二节。 |
| astra-R5-P2-6 | 已解决 | `deploy/staging_runtime.sh:84–99,145–149,179–198`、`deploy/staging.sh:308–310,629–646`。桩测试确认晋升后 TERM 会清标记且不回滚，清除失败保留 143 或原错误码 44，正常晋升清除失败退出 5。`set -e` 跳过 `prune` 是可接受的保守行为，退出陷阱可重试清除，首次失败仍使任务标红。 |
| astra-R5-P2-7 | 已解决 | `deploy/staging_runtime.sh:6–47`、`deploy/init-db-users.sh:21–25,46–66,86–99,780–793`、`scripts/backup/backup-mysql.sh:21–25,39–55,218–222,238–246,412–422`、`scripts/backup/restore-drill.sh:34,76,89–109,119–141`。四处均捕获枚举失败，实际测试入口另查授权；共享入口实测非 export 变量和 `compgen` 失败均返回 2，未发现可进入测试分支的未授权路径。 |
| astra-R5-P2-8 | 已解决 | `scripts/backup/restore-drill.sh:168–208,408–413,439–449`、`scripts/backup/verify_restore_manifest.py:121–136,220–245,315–349`。两种模式的 15 个位置参数及 3 个环境变量与原内嵌代码对应。假数据验证严格一致性拒绝缺字段、字符串、整数和布尔 `false`，正常 v2 分别返回 `db_only`、`full`。非强制模式下的行为变化见第二节。 |
| astra-R5-P2-9 | 已解决 | `scripts/backup/backup-mysql.sh:87–89,120–151,203–208`、`scripts/ops/backup_config.sh:46–59,81–90`。`STATUS_DIR` 只在目录校验成功后赋值，失败陷阱写入前再次校验，原有被拒绝路径仍产生写入的问题已关闭。早期失败的可观测性另见第二节。 |
| astra-R5-P2-10 | 已解决 | `scripts/ops/health-monitor.sh:89–128,174–191,295–296,344–373` 捕获两个配置 helper 的失败，跳过依赖无效配置的检查，保留其他告警及最终输出。`source` 实测无主流程副作用，异常指针内容降级为 `unknown`，新告警进入 JSON 前经 `json.dumps` 编码。 |
| astra-R5-P2-11 | 已解决 | `.github/workflows/ci.yml:381–385,397–411,424–434,499–505,682–708`。sentinel 已存在时停止创建，首次快照和后续枚举失败均不能通过清理断言，正常清理由本次创建标志控制。EXIT 清理仍有一个特殊误删条件，见第二节。 |
| astra-R5-P2-12 | 不改的理由可以接受 | `docs/05-delivery/backend-delivery.md:86–93`、`docs/staging-deployment/lld-neon.md:47` 已限定 `web`、命名卷、原子发布链接三个前提，旧 `nginx` 栈另走第二阶段迁移单。与 `deploy/staging.sh:278–288` 的实际拒绝条件一致，本单文档前提足够。 |
| astra-R5-P2-13 | 不改的理由可以接受 | `docs/05-delivery/backend-delivery.md:88–93`、`docs/staging-deployment/lld-neon.md:47` 已要求实机核对凭据选择规则，并提供暂停旧 cron 的可行路径。`deploy/bootstrap-vps.sh:55,201,253–263` 和 `deploy/init-db-users.sh:82–83,210–248` 支持分离配置，但候选配置方案的命令仍需在第二阶段补齐，见第二节。 |
| astra-R5-P3-1 | 已解决 | `scripts/backup/backup-mysql.sh:317–371,384–404,455–459,540–544,629–648` 与 `scripts/backup/verify_backup_artifact.py:41–169,209–214,253–273` 的归档名、空库和非空库结构一致。`deploy/staging.sh:360–381` 固定使用 `pre` 和本次 `run_id`，未发现正常产物被系统性误拒的问题。 |
| astra-R5-P3-2 | 已解决 | `.github/workflows/ci.yml:381–382,419–421,608–619` 已检查既有账号并按创建标志清理，既有具体 Host 账号不会因本次创建失败而被删除。创建与授权之间的异常清理另见第二节。 |
| astra-R5-P3-3 | 已解决 | `scripts/backup/restore-drill.sh:40–41,54–55,106–109,124–141` 的直连 Usage 示例已包含 `--ci-test-mode`，与实际参数门禁一致。 |

### 1.2 第九节 9.3 的 10 条关闭映射

| 编号 | 核实结果 | 依据 |
|---|---|---|
| astra-R4-P1-2 | 部分解决 | `deploy/staging_runtime.sh:101–134` 的回滚入口修复成立。`deploy/release_manager.py:483–503,850–874` 仍有未恢复指针补写缺口，映射到 `astra-R5-P1-3` 成立，尚不能关闭。 |
| astra-R4-P2-1 | 已解决 | `deploy/release_manager.py:563–575,598–608,644–676,918–923` 已覆盖提交点后异常、绝对路径保护及恢复期间禁止清理，映射到 `astra-R5-P2-1`、`P2-3` 成立。 |
| astra-R4-P2-2 | 部分解决 | `deploy/release_manager.py:783–786,929–949` 已保护进行中候选。时间回拨部分由 `docs/staging-deployment/review-resolution-neon.md:330,340` 明确承接，映射成立，尚有第二阶段工作。 |
| astra-R4-P2-3 | 不改的理由可以接受 | `deploy/release_manager.py:121–132,937–943` 的先后判断未变，`docs/staging-deployment/review-resolution-neon.md:330,341` 映射到 generation 加固单成立。 |
| astra-R4-P2-13 | 已解决 | `.github/workflows/ci.yml:397–411,499–505,682–708` 已修复既有 sentinel 初始化和枚举失败误通过，映射到 `astra-R5-P2-11` 成立。 |
| astra-R4-P2-15 | 不改的理由可以接受 | `docs/05-delivery/backend-delivery.md:88–93` 已取消旧脚本一律不读取新增配置的假设，映射到 `astra-R5-P2-13` 成立。实际主机升级仍由第二阶段验证。 |
| astra-R3-P1-5 | 已解决 | `deploy/release_manager.py:565–575,644–676,682–735` 已分别修复提交点后错误回退和双链一致时强制重写，独立故障注入通过，映射成立。 |
| astra-R2-P1-3 | 已解决 | `deploy/staging_runtime.sh:101–134,151–172`、`deploy/release_manager.py:682–735` 已关闭回滚入口漏执行和不必要的对账失败，映射成立。 |
| astra-P1-3 | 部分解决 | `deploy/release_manager.py:420–503,746–786,848–874,918–949` 的映射覆盖了原有主要生命周期，但未恢复状态补写和中断恢复所需目录保护尚有缺口，不能整体关闭。 |
| astra-P1-16 | 已解决 | `scripts/backup/restore-drill.sh:168–208,439–449`、`scripts/backup/verify_restore_manifest.py:121–136,220–245` 已阻止 legacy 参数放宽显式来源库及强制一致性要求，映射成立。 |

## 二、本轮仍未关闭的阻断项

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 正常运行能否碰到 | 建议怎么改 |
|---|---|---|---|---|---|
| **P1** | `deploy/release_manager.py:475–503,809–815,848–852,867–874`、`scripts/ops/health-monitor.sh:13–54` | **`astra-R5-P1-3` 仍有持久化缺口。** 候选已有 `.failed-release` 时，`handle_failed_candidate` 会返回 `protected_untouched`，preflight 却无条件认为未恢复指针已写入，随后删除 `.deploy-in-progress`。 | 回滚失败或没有上一版，写入 `.failed-release` 后，写 `.last-unrecovered-failed` 因磁盘、权限故障或进程中断未完成。临时注入指针 `os.replace` 失败，再执行 preflight，实测打印已记录指针的 WARNING，但进行中标记和未恢复指针均不存在，候选只剩目录内失败标记。若下一次部署又在 rollout 前退出，巡检无法识别仍可能运行的候选。 | 健康主机正常发布不会。需要一次未恢复发布，叠加第二个持久化步骤失败或中断。该路径正是恢复机制需要兜底的主机故障，后果仍是运行版本偏离 `current` 且持续告警消失，因此保留原 P1。 | 将原位失败标记和未恢复指针的写入做成可重入操作。preflight 对已标记的未恢复候选也必须补写并重读确认指针，只有确认存在有效持续告警后才删除进行中标记。无法读取或确认残留标记时保留证据并拒绝继续。补充两个持久化步骤之间的故障注入测试。 |

此外，`deploy/release_manager.py:411–418,497–503` 对不可读的进行中标记仍会吞掉读取异常并删除文件。临时注入 `PermissionError` 后确认两个持续告警标记均不存在。这是同一条 P1 的另一种未关闭情况。

## 三、第七轮引入的新问题

### P2

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 正常运行能否碰到 | 建议怎么改 |
|---|---|---|---|---|---|
| **P2** | `deploy/release_manager.py:322–338,410–466,503` | preflight 未验证进行中记录的候选身份，就允许依据两个 `prior_*` 字段改写甚至删除有效发布链接。 | 临时构造只含 `prior_current:null`、`prior_previous:null` 的 JSON，原有 `current` 和 `previous` 均指向完整健康目录。实测 preflight 删除两个链接和进行中记录，返回 `None`，后续部署会按无上一版处理。 | 正常写入的标记不会。需要人为误改、异常恢复记录或主机上的文件损坏。后果是丢失正常发布指针及自动回滚依据。 | 任何链接变更前完整校验记录，至少要求合法候选身份、两个 prior 字段及可解释的磁盘状态。缺少候选、字段矛盾或无法证明属于本次中断事务时，保留双链并拒绝自动修复。 |
| **P2** | `deploy/release_manager.py:430–466,746–786,929–974` | 独立 `prune` 只保护进行中候选，没有保护恢复原始双链需要的 `prior_previous`。 | 初始 `previous=A`、`current=B`，晋升 C 只完成 `previous=B` 时被中断。若另有一个较新的健康目录，A 会落到默认保留窗口之外。临时目录实测默认 `prune_releases` 删除 A，随后 preflight 尝试恢复 A，产生失效链接并抛出 `PromotionRecoveryError`。 | 常规串行发布不会。需要中断后、下一次 preflight 前执行独立清理，并且 A 排在保留窗口之外。无需时钟回拨或破坏标记。 | 在清理路径中解析并保护 `candidate`、`prior_current`、`prior_previous` 的所有合法目标。恢复记录不完整时拒绝破坏性清理，并在修复链接前确认目标目录仍有效。 |
| **P2** | `scripts/backup/backup-mysql.sh:87–89,143–160,203–208`、`scripts/ops/health-monitor.sh:97–100,190–225,278–282` | `STATUS_DIR` 延后赋值使部分早期备份失败不再产生失败状态，巡检可能继续报告上一次成功。 | 例如仓库中的 Flyway 查询文件缺失或不可读，定时备份在第 156 行退出，此时 `STATUS_DIR` 为空。巡检不检查该 SQL 文件，若已有有效成功归档且尚未超龄，仍可报告正常。配置解析失败本身已有 `backup_config_invalid` 兜底，但不能覆盖此例。 | 完整检出正常运行不会。部署文件缺失、权限变更或不完整更新时可发生，不需要人为构造 JSON。默认配置下可能延迟至旧备份超过新鲜度阈值才发现。 | 尽早独立完成可信状态目录解析，再检查其余备份依赖；或者另设固定且经校验的任务失败记录，由巡检独立检查。保留对非法 `BACKUP_DIR` 零写入的约束。 |

### P3

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 正常运行能否碰到 | 建议怎么改 |
|---|---|---|---|---|---|
| **P3** | `scripts/backup/verify_restore_manifest.py:220–245,247–306`、`scripts/backup/restore-drill.sh:408–413,468–476` | 非强制一致性模式下，缺少一致性字段的 v1 manifest 现在会跳过已有 catalog 内容的比较，仍报告 `PASS` 和 `meta_verified=true`。 | 与 `8817e76` 的 `restore-drill.sh:515–535` 对照，旧逻辑会进入 catalog 比较。假数据令 manifest 的 `catalog_revision=999`、实际为 7，省略一致性字段并允许 legacy，两种模式均返回降级成功；增加布尔 `true` 后才拒绝不匹配。 | 使用旧归档进行非强制恢复演练时可以发生。结果已标明 legacy 和一致性为 `false`，不会冒充 `full`，因此定为 P3。 | 将「一致性未经证明」和「明确发生快照变化」分开处理。对缺字段的 legacy 归档保留可比较内容的核对，或在报告中明确哪些字段根本没有核对，避免单一 `meta_verified=true` 掩盖验证范围缩小。 |
| **P3** | `scripts/backup/verify_restore_manifest.py:22,170–173`、`scripts/backup/verify_backup_artifact.py:28,101–105` | `source_policy_digest` 从原先的 `re.fullmatch` 改为带 `$` 的 `match`，会接受末尾多一个 LF 的字符串。 | 假数据使用 64 个小写十六进制字符后附 LF，两个结构检查均通过；不一致快照的恢复路径随后直接降级返回，不再进行 digest 值比较。 | 正常备份脚本不会生成这种值，需要归档元数据被改写或损坏。 | 对固定长度 digest 使用 `fullmatch`，补充末尾 LF 的负向测试。 |
| **P3** | `deploy/release_manager.py:287–306,1011–1013` | `clear-in-progress --candidate-dir` 只比较解析后目录的 basename，没有验证候选属于本 staging 的 `releases/`。 | 临时测试传入另一目录下同名候选，实测成功删除本 staging 的进行中标记，即使传入目录并不存在。 | `staging.sh` 使用自己创建的候选不会触发。需要独立调用 CLI 时误传路径，且 basename 相同。 | 与 `mark_deploy_in_progress` 复用直接子目录及 `rel-*` 格式校验，保留候选已因成功回滚改名时的幂等清理能力。 |
| **P3** | `.github/workflows/ci.yml:397–410,424–433,499–505` | sentinel 的创建标志没有覆盖 EXIT 中的通用探测库清理，后者仍可能删除本次未创建的 sentinel。 | 初始 schema 快照完成后，其他进程抢先创建 `largexlunch_ci`。本次 `CREATE DATABASE` 失败且 `CREATED_SENTINEL_DB=false`，但 cleanup 调用 `list_new_probe_dbs ""`，仍会将该库判为新增探测库并删除。 | 当前独立 CI service 正常运行不会。共享测试实例并发建库时可能发生；运行前已经存在的 sentinel 已受到保护。 | 通用 cleanup 始终排除 sentinel，仅允许 `CREATED_SENTINEL_DB=true` 的分支删除它。 |
| **P3** | `.github/workflows/ci.yml:419–421,608–619` | c6 将 `CREATE USER` 和 `GRANT` 放在同一次命令中，创建标志只在两者都成功后设置。 | `CREATE USER` 成功而随后的 `GRANT` 失败时，Shell 在第 614 行退出，`CREATED_C6_USER` 仍为 `false`，EXIT 不会清理已经创建的账号。 | 正常 CI 不会。需要授权失败、目标表异常或两个语句之间的连接故障，影响限于测试实例。 | 分开执行创建和授权，创建成功后立即设置标志，再执行 `GRANT`。 |
| **P3** | `docs/05-delivery/backend-delivery.md:88–91`、`deploy/bootstrap-vps.sh:23,55,201,253–263`、`deploy/init-db-users.sh:82–83,172–185,210–248` | 升级手册提供了候选配置目录方案，但公布的 2c、2d 命令仍使用默认配置目录。 | 操作者选择候选配置目录方案并照抄命令时，`bootstrap-vps.sh` 仍会向现行目录创建文件，`init-db-users.sh` 也不会自动读取候选目录。旧 cron 仍有机会提前使用新凭据。 | 实际升级选择这条方案时可以遇到。采用手册给出的暂停旧 cron 方案可以避免。 | 第二阶段升级单补齐候选目录的 `--root`、`LUNCH_ENV_DIR`、原有配置同步和原子到位步骤。补齐前明确推荐暂停旧 cron 的可执行路线。 |

## 四、重点路径的补充判断

- **回滚入口及最终退出码**。`deploy/staging_runtime.sh:101–149` 的赋值顺序正确。进入保护状态前收到信号，由 EXIT trap 接手；进入后收到信号，只记录信号并完成当前回滚；回滚完成后收到信号，不会重复回滚。独立桩测试符合该规则。
- **晋升后清除失败跳过 `prune`**。接受 `deploy/staging.sh:629–646` 当前行为。实测首次清除返回 5、退出陷阱第二次清除成功时，最终仍退出 5，没有回滚，也没有继续清理。代价是旧目录及可能存在的未恢复指针暂时保留，属于保守失败。现有 `check-staging-config.py:1964–2001` 只覆盖直接 `exit 0` 后清除失败，可以再增加主流程首次失败、EXIT 重试成功的测试。
- **恢复标记与未恢复指针**。`deploy/release_manager.py:883–886,918–923` 在 `.promotion-recovery-needed` 存在时明确拒绝清理，行为正确。`.last-unrecovered-failed` 的实际写入者是 `handle_failed_candidate`，清除者是满足晋升及时间条件的 `prune_releases`。当前阻断项集中在前者未完成写入后的恢复能力。
- **巡检与 JSON**。`scripts/ops/health-monitor.sh:371–373` 的执行保护正确。新增告警使用受限目录名、固定字符串或数字，报告数组经 Python JSON 编码，未发现新增告警导致正常 JSON 失效的路径。
- **部署前备份与恢复演练**。归档时间戳、随机后缀、`age`/`cms` 扩展名及 v2 两种结构与生成端一致。恢复演练两种模式共用相同的 15 参数顺序，直连保留空 `ACTUAL_SHA` 参数不会造成位置偏移，未发现导致正常部署或恢复演练普遍失败的回归。
- **CI 枚举失败**。前置快照在 `set -euo pipefail` 下执行，后续枚举显式检查退出状态。清理断言不再把 MySQL 查询失败视为空集合，EXIT 中枚举失败也不会继续执行该批探测库删除。

**合并前至少应完整关闭 `astra-R5-P1-3`，并补充指针写入失败、残留记录不可读以及下一次部署在 rollout 前失败的连续故障测试。** 本轮新增的两处发布恢复 P2 均可通过本地临时目录复现，建议一并修复，无需等待第二阶段实机条件。

— ChatGPT（Codex，-astra），审阅方二（第五次复查）