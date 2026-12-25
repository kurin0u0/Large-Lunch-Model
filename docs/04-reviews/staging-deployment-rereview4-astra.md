审阅结论：需修改（CR）

| 项目 | 内容 |
|---|---|
| 审阅者 | ChatGPT（Codex，`-astra`），后端和算法负责人，审阅方二 |
| 复查基线 | `608c798`，变基后对应 `5c795d7`。已核对这两个提交在 `deploy/`、`scripts/` 和 `.github/workflows/ci.yml` 下无差异 |
| 新 HEAD | `8817e76`，干净的 detached HEAD，本轮共 10 条提交 |
| 审阅方式 | 核对本轮 diff、第三次复查原文、处理记录第八节及相关代码。执行 `git diff --check`、9 个 Shell 脚本的 `bash -n`、Bash 3.2 信号与回滚桩测试、Python 临时目录故障注入及假数据验证。静态检查和正常路径测试通过，异常路径发现下述问题。未运行部署和运维脚本、MySQL、容器或远程操作。隔离环境下 Docker Compose CLI 不可用，未完成 Compose 实际渲染对照。临时目录已清理，仓库无修改 |
| 总体结论 | **需修改（CR）**。上一轮 5 条 P1 中，备份测试开关、任意 SQL 覆盖及应用账号 Host 检查的主要问题已修复，但发布恢复仍存在可复现的 P1。特别是回滚入口的信号窗口、晋升失败后不必要的双链重写，以及未恢复发布标记被提前清除。按协作流程 §6.3，修复后需两个审阅位再次复查 |

## 一、上一轮意见逐条核实

### 1.1 第三次复查提出的 25 条新问题及审阅方一补充意见

| 编号 | 核实结果 | 依据 |
|---|---|---|
| astra-R4-P1-1 | 已解决 | `deploy/release_manager.py:412–415`、`deploy/staging.sh:623–644`、`deploy/staging_runtime.sh:108–123` 均以实际 `current` 判断提交点。桩测试确认晋升期间收到 TERM、对账返回 `promoted` 时跳过回滚并退出 143；双链恢复的其他异常路径见第二节。 |
| astra-R4-P1-2 | 部分解决 | `deploy/staging_runtime.sh:56–155`、`deploy/staging.sh:605–644` 已覆盖常规 rollout 中断、重复信号和持久标记。桩测试仍能复现回滚刚开始时收到 TERM 却完全没有调用 `do_rollback`，另有残留标记提前删除问题。 |
| astra-R4-P1-3 | 已解决 | `deploy/staging.sh:40–43,357–381`、`scripts/backup/backup-mysql.sh:21–52,364–387,685–691`、`scripts/backup/verify_backup_artifact.py:42–128` 已增加入口拒检、随机 `run_id` 和产物核验。假数据验证确认旧 status、旧 manifest、错误 digest 和错误库名均被拒绝；原有测试开关提前返回 0 已无法单独放行迁移。 |
| astra-R4-P1-4 | 已解决 | `scripts/backup/restore-drill.sh:18,83–99,116–124,288–289`、`scripts/backup/backup-mysql.sh:60,224`、`deploy/init-db-users.sh:62,241` 已固定仓库 SQL 路径。直连恢复仍禁止 replay，原有 `FLYWAY_VERSION_SQL_FILE` 覆盖路径已移除。 |
| astra-R4-P1-5 | 已解决 | `deploy/verify_db_grants.py:182–214,309–310`、`deploy/init-db-users.sh:725–748`、`deploy/staging.sh:437–453,483–505` 已从 root 视角枚举受管账号及匿名账号。纯函数测试确认仅 `%` 通过，同名具体 Host、匿名 localhost 和匿名 `%` 均被拒绝。 |
| astra-R4-P2-1 | 部分解决 | `deploy/release_manager.py:349–385,437–461` 已保留主异常、恢复异常并复核双链；恢复失败有独立退出码和标记。但故障注入确认，部分合法链接目标未纳入保护，且提交点之后发生异常时可能留下错误的 `previous`。 |
| astra-R4-P2-2 | 部分解决 | `deploy/release_manager.py:474–515,627–665` 已保护所有按目录时间排序晚于 `current` 的原位失败目录。正常递增时间戳的三次连续失败测试通过，但时钟回拨时仍能删除可能正在挂载的目录，且 `.deploy-in-progress` 本身没有加入保护集合。 |
| astra-R4-P2-3 | 部分解决 | `deploy/release_manager.py:112–123,617–625` 增加了严格先后比较。正常顺序下传入旧 `current` 不再清指针，但排序依据仍为目录时间戳、mtime 和名称；临时测试复现时钟回拨后旧 `current` 能清掉更新失败的保护指针。 |
| astra-R4-P2-4 | 已解决 | `scripts/ops/env_file.py:46–71,114–123` 已改为原始字节严格 UTF-8 解码及仅按 LF 分行。临时文件实测 CR、CRLF、VT、FF、U+0085、U+2028、U+2029 均拒绝，正常 LF 通过。 |
| astra-R4-P2-5 | 已解决 | `scripts/ops/env_file.py:90–108`、`deploy/init-db-users.sh:157–171,196–201,239–241` 在账号修改前调用严格解析器。临时文件实测反斜杠被拒绝，原有 MySQL 字符串转义差异已阻断。 |
| astra-R4-P2-6 | 已解决 | `deploy/compose.staging.yaml:65–68,80–85` 将 migration、api 的 `DB_PORT` 固定为 `3306`；`deploy/staging.sh:203–220`、`scripts/ops/validate_staging_env.py:186–187` 同步拒绝非空的其他端口。 |
| astra-R4-P2-7 | 已解决 | `scripts/ops/backup_config.sh:61–90`、`scripts/backup/backup-mysql.sh:198–203`、`scripts/ops/health-monitor.sh:149–164`、`deploy/staging.sh:361–366` 共用配置加载逻辑。仅在 `backup.env` 设置自定义目录时，三个入口均能读取同一配置。 |
| astra-R4-P2-8 | 已解决 | `scripts/ops/backup_config.sh:46–59,81–90` 在正常执行路径拒绝相对目录和独立的 `..` 路径分量，发生在 `scripts/backup/backup-mysql.sh:496` 的 `cd` 之前。失败陷阱仍有单独的路径处理问题，见第二节。 |
| astra-R4-P2-9 | 已解决 | `scripts/backup/restore-drill.sh:380–386,415–427,520–528,592–600,631–634` 已区分 `db_only`、无 manifest、legacy 及不一致快照等级；直连不再将归档字段与自身比较，也不会报告 `full`。 |
| astra-R4-P2-10 | 已解决 | `scripts/backup/restore-drill.sh:103–107,442–451` 对 v2 `database` 校验类型、格式和直连目标，隔离恢复支持独立来源库核对；`scripts/verify-fullstack.sh:191–194` 已传入 `--expected-source-db`。legacy 参数组合仍有缺口。 |
| astra-R4-P2-11 | 已解决 | `scripts/backup/restore-drill.sh:156–187,627–630` 已在直连无 manifest、隔离恢复无 manifest 以及最终输出前分别设防，原有缺 manifest 仍可满足强制一致性要求的路径已关闭。 |
| astra-R4-P2-12 | 已解决 | `.github/workflows/ci.yml:527–565` 已拆分 role/default role 断言，c4 明确核对 `INSERT/SELECT/UPDATE` 三项可转授权限及 `SHOW_ROUTINE` 的 `Y → N`。`:565–568` 还核对最终授权快照；`scripts/ops/check-staging-config.py:2034–2067` 增加条件链静态检查。 |
| astra-R4-P2-13 | 部分解决 | `.github/workflows/ci.yml:381–420,656–664` 已移除宽泛 `LIKE` 删除，改为候选集合与新增 schema 的交集。但 `:486` 仍无条件删除首个候选库，且枚举失败会被当作没有残留库。 |
| astra-R4-P2-14 | 已解决 | `docs/05-delivery/backend-delivery.md:86–92`、`docs/staging-deployment/lld-neon.md:47` 已写明独立完整检出、候选 helper 预检、最后切换及回退旧入口。独立准备 helper 的问题已关闭，旧环境兼容性另见第二节。 |
| astra-R4-P2-15 | 部分解决 | `docs/05-delivery/backend-delivery.md:89–92` 已将专用账号初始化和手动备份放在切换前。但基线 `5c795d7` 的 `scripts/backup/backup-mysql.sh:437–448` 已优先读取 `backup-db.env`，不能对所有既有版本断言旧 cron 不受新增文件影响。 |
| astra-R4-P3-1 | 已解决 | `deploy/fixtures/staging-origin-hostname-cases.json:65–70,109–143` 已将超范围端口和额外 DNS 约束移入 Python 专属拒绝组；`scripts/ops/check-staging-config.py:694–709` 分组消费 fixture。 |
| astra-R4-P3-2 | 已解决 | `deploy/init-db-users.sh:376` 增加稳定拒绝标记；`.github/workflows/ci.yml:472–483,630–643` 同时检查非零退出、指定原因和四账号授权快照一致。普通连接失败不能通过该断言。 |
| astra-R4-P3-3 | 已解决 | `.github/workflows/ci.yml:867–881` 匹配完整六元组，与 `scripts/backup/restore-drill.sh:319–329` 的输出顺序一致，`neg_recon=1` 或 `recon=10` 均不能冒充目标结果。 |
| astra-R4-P3-4 | 已解决 | `deploy/release_manager.py:518–526,588–599,651–668` 已捕获删除异常并验证目录消失。临时注入不实际删除的函数，确认返回错误，不会把未删除目录计为成功。 |
| astra-R4-P3-5 | 已解决 | `deploy/release_manager.py:173–211`、`deploy/init-db-users.sh:88–94`、`scripts/backup/backup-mysql.sh:416–421`、`scripts/ops/health-monitor.sh:20–24` 已统一默认指针解析。临时测试确认拒绝无失败标记的 `failed-rel-*` 和不完整目录。 |
| opus-R7-1 | 已解决 | `scripts/verify-fullstack.sh:172–175` 已独立断言 `REVOKE_SID` 与 `KEEP_SID`，不再通过 `&&` 串联；`scripts/ops/check-staging-config.py:2034–2067` 将该脚本纳入静态检查。 |

### 1.2 上一次第一节标为「部分解决」的 11 条

| 编号 | 核实结果 | 依据 |
|---|---|---|
| astra-R3-P1-5 | 部分解决 | `deploy/release_manager.py:340–385,412–463` 已补提交点判断和恢复异常报告。双链已经正确时仍强制重写，以及提交后异常导致 `previous` 被错误恢复的问题尚存。 |
| astra-R3-P2-5 | 已解决 | `scripts/ops/env_file.py:46–71,90–123` 已处理原始字节、LF 分行、控制字符和反斜杠。文件级假数据验证通过，未独立验证当前 Compose 实现的全部取值语义。 |
| astra-R3-P2-12 | 已解决 | `deploy/compose.staging.yaml:65–68,80–85`、`deploy/staging.sh:203–220,385–395` 已固定实际迁移端口并保留目标库连接检查。 |
| astra-R2-P1-3 | 部分解决 | `deploy/staging.sh:605–646`、`deploy/staging_runtime.sh:56–142` 已统一普通失败和大部分信号路径，但回滚入口存在遗漏信号窗口，晋升失败对账也可能不必要地跳过回滚。 |
| astra-R2-P2-2 | 已解决 | `deploy/verify_db_grants.py:182–214,250–287,309–310`、`deploy/staging.sh:469–505` 已将精确身份、直接权限、动态权限、显式 role/default role 和受管账号 Host 检查组合起来。 |
| astra-R2-P2-6 | 已解决 | `scripts/backup/restore-drill.sh:415–451,453–507,549–600` 已核验 v2 来源库，并将数据库对账等级与真实归档恢复等级分离。 |
| astra-R2-P2-7 | 已解决 | `scripts/ops/env_file.py:46–123`、`deploy/fixtures/staging-origin-hostname-cases.json:65–70,109–143` 已修复物理分行差异及跨语言 fixture 分类。 |
| astra-P1-3 | 部分解决 | `deploy/release_manager.py:242–290,474–515,529–570`、`deploy/staging_runtime.sh:56–142` 已覆盖常规失败目录生命周期。临时测试确认 rollout 前删除、成功回滚后改名、未恢复原位标记、受保护目录不动；异常恢复和清理仍有缺口。 |
| astra-P1-7 | 已解决 | `deploy/init-db-users.sh:587–626,718–757,837–880`、`deploy/verify_db_grants.py:182–214,257–310` 已覆盖目标账号的直接授权、转授权、显式角色、其他 Host 和匿名账号检查；c3、c4、c6 有对应回归断言。 |
| astra-P1-11 | 已解决 | `deploy/staging.sh:178–220,323–327`、`scripts/ops/env_file.py:46–123`、`scripts/ops/validate_staging_env.py:186–187` 已在迁移前处理上次指出的解析和端口问题。活体认证冒烟仍归 Phase 2。 |
| astra-P1-16 | 部分解决 | `scripts/backup/restore-drill.sh:83–124,156–187,442–451,515–528,592–634` 已修复固定查询、直连等级、v2 来源库及无 manifest 强制一致性检查；允许 legacy manifest 时，来源库和强制一致性仍可缺少有效证据。 |

## 二、本轮发现的新问题

### P1

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P1** | `deploy/staging_runtime.sh:56–65,76–86,103–105,129–138` | `ROLLBACK_ATTEMPTED` 先置为 `true`，`ROLLBACK_IN_PROGRESS` 后置为 `true`，两个赋值之间存在完全跳过回滚的信号窗口。 | 主流程 rollout 失败或晋升对账返回 `not_promoted`，进入 `attempt_rollback_once`。若 TERM 恰好落在第 60 行之后、第 61 行之前，信号处理看到尚未开始回滚而退出，EXIT trap 又看到已经尝试过回滚而跳过。Bash 3.2 用 DEBUG trap 精确注入 TERM，实测退出 143，轨迹只有 `handle true false`，`do_rollback` 调用次数为 0。此时容器可能已部分替换，`current` 仍为旧版。 | 先进入受信号保护的回滚状态，再设置已尝试标记，或用同一个状态变量表达 `pending/running/succeeded/failed`。增加两个赋值边界的信号回归测试，要求实际回滚恰好一次。 |
| **P1** | `deploy/release_manager.py:417–463`、`deploy/staging.sh:624–639`、`deploy/staging_runtime.sh:108–125` | `reconcile_promotion` 在两个链接已经正确时仍强制重写，写入失败会被判为对账失败，导致本可安全执行的容器回滚被跳过。 | 新容器已通过 rollout，晋升第一次创建临时链接就因目录不可写、文件系统只读或资源耗尽失败，原有 `current` 和 `previous` 完全未变。对账再次尝试创建链接，即使随后重读发现两个目标都正确，仍因 `recovery_errors` 非空而失败。临时注入禁止写链接的函数已复现。Shell 随即设 `ROLLBACK_ATTEMPTED=true`，不执行回滚，留下旧指针和新版容器。 | 先读取并验证实际目标，仅对确实不一致的链接执行修复。若双链本来就正确，应直接返回 `not_promoted` 并执行一次回滚。将「恢复写操作报错」与「最终链接状态不可确认」分开处理，补只读条件下双链原本正确的测试。 |
| **P1** | `deploy/release_manager.py:242–290`、`deploy/staging.sh:288–321,340–394,610–613`、`deploy/staging_runtime.sh:129–138`、`scripts/ops/health-monitor.sh:113–138` | 上次发布尚未恢复，下一次 `preflight` 就删除 `.deploy-in-progress`，后续失败可能让运行版本长期偏离 `current`，同时失去巡检告警。 | 上次 rollout 中途遭 SIGKILL，或回滚失败，部分新版容器仍在运行。下一次部署的 `preflight` 标记旧候选失败并立即删除进行中标记，随后新部署在配置预检、拉镜像、备份、迁移或验权阶段失败，根本没有进入新 rollout。临时测试确认 `preflight` 返回时旧候选已有 `.failed-release`，进行中标记已消失。巡检没有检查 `.last-unrecovered-failed`，服务仍健康时可以报告正常。 | 将未恢复状态独立持久化，直到确认旧版回滚成功或新版完整接管后才能清除。巡检必须持续报告未恢复状态。新增「上次中断 → 下次 preflight → 下次 rollout 前失败」的连续两次部署测试。 |

### P2

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P2** | `deploy/release_manager.py:336–384,412–415`、`deploy/staging.sh:627–630,646` | `promote_release` 在恢复 `previous` 前没有先确认 `current` 是否已经越过提交点，后续对账只确认候选目录，可能将不完整晋升报告为成功。 | 初始 `previous=A`、`current=B`，晋升 C 时先把 `previous` 改为 B。临时注入在成功替换 `current` 后抛出异常，实测函数又把 `previous` 恢复为 A，留下恢复标记，而 `reconcile_promotion` 返回 `promoted`。最终 `current=C`、`previous=A`，B 丢失上一版指针保护，主流程仍可继续成功路径。 | 捕获晋升异常后先读取提交点。若已切换到 C，核对 `previous=B` 并验证恢复标记状态；不能在双链仍不一致或存在未解决恢复标记时直接返回成功。 |
| **P2** | `deploy/release_manager.py:214–233,251–288,340–348`、`deploy/staging.sh:618–624` | 持久发布记录只保存旧 `current`，没有保存晋升前的 `previous`。整个部署进程在双链切换中间被强制终止后，无法恢复原来的两代发布关系。 | 初始 `previous=A`、`current=B`，晋升 C 只完成 `previous=B` 时进程遭 SIGKILL。临时目录模拟该磁盘状态后运行 `preflight_check_links`，实测两个链接均指向 B，进行中标记被删除，A 的原始指针信息已丢失。 | 在修改任一链接前持久化原始双链目标和晋升阶段。下次 `preflight` 按提交点恢复或核对双链，未完成恢复时保留人工修复标记。 |
| **P2** | `deploy/release_manager.py:173–196,371–380,448–457,494–505,651–665` | 合法的绝对路径链接在双重恢复失败时可能漏出保护集合。 | `_validate_link_slot` 接受解析后位于 `releases/` 内的绝对路径，但恢复标记只收集字符串以 `releases/` 开头的目标。临时测试以绝对路径指向原 `previous=A`，注入切换及恢复失败，再执行默认 `prune`，确认 A 未被保护且被实际删除。 | 所有合法目标统一通过经过范围校验的解析结果生成保护目录名。增加绝对路径和等价相对路径的双重故障测试。恢复标记存在时也可直接禁止独立清理。 |
| **P2** | `deploy/release_manager.py:112–123,474–515,617–665` | 目录时间戳不能可靠表示发布事务先后，清理仍可能解除未恢复目录的保护。 | 宿主机时钟回拨后，新失败目录的 UTC 名称早于原 `current`。临时测试先建立较晚时间戳的健康版本，再连续建立三个较早时间戳的原位失败目录，传旧 `current` 调用 `prune`，实测保护指针被清除且首个原位失败目录被删除。 | 用持久化发布 generation 或明确的未恢复目录集合建立先后关系。仅在确认一次完整 web 接管后解除对应保护，目录时间只用于展示和普通 retention 排序。 |
| **P2** | `deploy/release_manager.py:214–233,474–515,631–657` | 独立 `prune` 不读取 `.deploy-in-progress`，尚未标为失败的进行中候选目录被归为普通健康目录。 | rollout 执行中或强制中断后、下次 `preflight` 前调用独立清理。只要候选目录因时间回拨或已有更新目录而排在默认保留数之外，就可被删除。临时测试已复现标记仍存在而候选目录被列入 `removed_healthy`。 | 将进行中标记引用的目录加入保护集合，或让独立清理获取部署互斥锁并拒绝处理未完成发布。标记不能解析时应停止破坏性清理。 |
| **P2** | `deploy/staging.sh:629–630,642–646`、`deploy/staging_runtime.sh:103–142`、`scripts/ops/check-staging-config.py:1574–1599` | `PROMOTED=true` 与清除进行中标记之间仍有中断窗口，清除失败也被直接忽略。 | `current` 已切换且 Shell 刚设置 `PROMOTED=true`，此时收到 TERM，EXIT trap 跳过全部清理。桩测试实测退出 143，未回滚且没有调用 `CLEAR`。正常路径中 `clear_deploy_in_progress` 返回非零同样可被忽略。健康发布随后会触发超时告警。现有晋升后信号用例没有定义清理钩子，不能发现该问题。 | 将已晋升状态的标记清理纳入统一退出收尾，按候选身份幂等执行。清理失败需明确报告，增加 `PROMOTED=true` 后、首次清理前收到 TERM 的测试。 |
| **P2** | `deploy/staging_runtime.sh:6–19`、`scripts/backup/backup-mysql.sh:39–49,212–243`、`deploy/init-db-users.sh:46–56,76–86` | 测试开关的授权逻辑依赖 `compgen -e` 枚举成功，实际启用测试分支时没有再次检查 `CI_TEST_MODE`。 | Bash 进程内部存在未 export 的测试变量，或枚举命令失败时，拒检循环看不到变量，而后面的参数展开仍能读取。对共享入口的桩测试确认，非 export 变量返回 0，正常 export 返回 2，模拟枚举失败又返回 0。备份产物核验仍能阻断原来的部署放行路径，但独立初始化和备份入口缺少同等保障。 | 在每个实际测试分支入口直接要求 `CI_TEST_MODE=true`，枚举仅作为提前报错的额外检查。枚举失败应显式失败。现有 cron、bootstrap 和 staging 调用均未传 `--ci-test-mode`，这一点符合预期。 |
| **P2** | `scripts/backup/restore-drill.sh:156–188,388–390,432–451,515–528,627–630` | 降级恢复参数可以使显式来源库或一致性要求失去核验依据。 | 隔离恢复同时指定 `--expected-source-db` 和 `--allow-legacy-no-meta` 且没有 manifest 时，来源库比较整段不会执行。允许 v1 manifest 且缺少 `database` 时也跳过来源检查；缺少 `catalog_snapshot_consistent` 时默认取 `True`，字符串 `"false"` 经 `bool()` 转换也为真，从而可以满足强制一致性要求。 | 显式指定来源库时必须存在合法、可比较的 `database`。强制一致性时必须存在严格的 JSON boolean `true`，legacy 降级参数不能覆盖这两个要求。补齐三种参数组合的负向用例。 |
| **P2** | `scripts/ops/backup_config.sh:46–59,81–89`、`scripts/backup/backup-mysql.sh:83–89,112–120,136–148,201–202` | `BACKUP_DIR` 的 `..` 检查只约束正常路径，失败陷阱仍使用已拒绝的绝对路径创建目录、写状态文件。 | 配置的绝对路径包含 `..` 分量，`resolve_backup_config` 返回 2。此时 `EXIT` 陷阱已经安装，`cleanup` 和 `record_status` 只检查是否以 `/` 开头，随后仍对原路径执行 `mkdir -p` 和状态文件写入。错误配置因而可以在预期目录以外产生写入。 | 配置验证成功后再设置可信的状态目录。验证失败时只使用独立验证过的默认目录，或只向 stderr 报错；失败路径复用同一套路径验证。 |
| **P2** | `scripts/ops/health-monitor.sh:5,20–24,113–138,150–152,302–324` | 新增严格配置解析会让巡检在生成 JSON 和发送告警之前直接退出。 | `current` 为断链、越界链接或不完整目录时，`resolve-compose` 失败触发 `set -e`，连 `.promotion-recovery-needed` 检查都不会执行。备份配置权限或路径不合法时，`resolve_backup_config` 同样会中断已有告警的汇总和发送。 | 捕获 helper 的非零退出，记录明确的 `release_pointer_invalid` 或 `backup_config_invalid` 告警，跳过依赖无效配置的检查，继续完成其余检查和最终告警发送。 |
| **P2** | `.github/workflows/ci.yml:381–420,485–486,648–665` | 探测库保护没有覆盖 sentinel 初始化，且清理验证可能误报通过。 | 已有 `largexlunch_ci` 时，虽然它被记录在测试前快照中，第 486 行仍直接 `DROP DATABASE IF EXISTS`。另外，第 403 行枚举失败通过 `\|\| true` 转为空输出，`leftover_probes` 因而可能在查询失败时被判为空。当前 CI 使用独立 MySQL service，实际影响限于该测试环境。 | 创建 sentinel 前先检查是否存在，存在则停止或使用本次独占的名称。将 schema 查询结果与退出状态分别保存，只有查询成功且差集为空才能通过清理断言。 |
| **P2** | `docs/05-delivery/backend-delivery.md:86–92`、`docs/staging-deployment/lld-neon.md:47,65–72`、`scripts/ops/health-monitor.sh:80–111` | 既有主机升级步骤没有区分旧版 `nginx` 栈和已经完成 `web` 迁移的栈，前者无法按 2a–2f 顺序完成验证。 | 从 `c72450b` 的 `deploy/compose.staging.yaml:71–74` 所定义的旧版栈升级时，现网服务为 `nginx`。步骤 2e 要求新版巡检先成功，但新版巡检固定检查 `web` 并在其内部探活。LLD §5 又要求先处理旧卷、旧代理和旧发布记录。仅准备候选脚本、更新账号不会创建 `web`，切换退回旧检出也不会恢复已迁移的数据卷。 | 明确 2a–2f 的适用前提。旧版栈单列升级路线，将 LLD §5 的卷、代理、发布记录迁移和首次完整 rollout 插入正确位置，分别定义脚本回退与数据卷回退条件。 |
| **P2** | `docs/05-delivery/backend-delivery.md:89–92`、`docs/staging-deployment/lld-neon.md:47`、`deploy/bootstrap-vps.sh:253–275,432–445` | 升级手册把「旧脚本不读新增账号配置」作为普遍成立的前提，但现有版本并不都满足。 | 既有主机正在运行基线版本的备份脚本并启用了 root fallback、尚未配置专用账号时，基线 `scripts/backup/backup-mysql.sh:437–448` 会在 `backup-db.env` 出现后立即优先使用专用账号。若 2c 与 2d 之间触发旧 cron，仍会用尚未建立的账号连接并失败，切回旧脚本也无法恢复原 fallback 行为。 | 升级前核实实际旧脚本的凭证选择规则。将新增账号配置先放入独立候选配置目录，专用账号创建、验证完成后再原子切换，或在受控维护窗口暂停并恢复旧 cron。 |

### P3

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P3** | `scripts/backup/verify_backup_artifact.py:56–81,109–128`、`scripts/backup/backup-mysql.sh:522–525` | verifier 校验 status 中的 `prefix`，但未校验实际归档名属于 `pre`，也未要求 manifest 符合备份脚本输出的 v2 结构。 | 临时假数据使用旧的 `mysql-*.sql.gz.cms` 文件、正确 checksum、带本次 `run_id` 的 status 和仅有四个核对字段的 manifest，实测验证通过。未经改写的旧 status 或旧 manifest 均会失败，因此该问题需要元数据被重新生成或错误关联，不代表普通残留备份可直接绕过。 | 校验实际 basename 与 `pre-<UTC>-<随机后缀>.sql.gz.<格式>` 一致，要求 `manifest_version == 2` 并检查对应模式的必填字段。补充错误归档类别和截断 manifest 的用例。 |
| **P3** | `.github/workflows/ci.yml:406–414,589–597` | c6 的清理无条件删除固定具体 Host 账号，没有记录该账号是否由本次测试创建。 | 在复用测试实例且该账号原本已存在时，`CREATE USER` 会失败，随后 EXIT cleanup 仍会执行 `DROP USER IF EXISTS`。当前独立 CI service 降低了触发概率，但该清理逻辑没有保持测试前状态。 | 仅在 `CREATE USER` 成功后设置本次创建标记，cleanup 依据标记删除；初始账号已存在时明确拒绝执行该 fixture。 |
| **P3** | `scripts/backup/restore-drill.sh:39–40,53–55,87–100` | 直连恢复的 Usage 示例遗漏已强制要求的 `--ci-test-mode`。 | 按第 40 行公布的命令形式调用时，无论数据库状态如何，都会在参数门禁阶段退出 2。 | 在直连 Usage 示例中补上 `--ci-test-mode`，与参数说明及 CI 实际调用保持一致。 |

## 三、推送前五项修复交叉核对

| 编号 | 核实结果 | 依据 |
|---|---|---|
| opus-R8-1 | 已解决 | `deploy/staging.sh:311–321,618–639`、`deploy/staging_runtime.sh:108–123` 已覆盖晋升期间及主流程写入 `PROMOTED` 前的对账。桩测试确认返回 `promoted` 时只对账、清标记，退出 143，不回滚。 |
| opus-R8-2 | 已解决 | `deploy/staging_runtime.sh:42–65,104–108` 已让主流程和 EXIT trap 共用日志重定向。`scripts/ops/check-staging-config.py:1780–1813` 覆盖直接调用回滚的输出检查。 |
| opus-R8-3 | 已解决 | `scripts/ops/check-staging-config.py:1929–1974` 已增加 status `run_id` 和 manifest `sha256` 的独立单错断言。另用假数据分别修改这两项，确认 verifier 均拒绝。 |
| opus-R8-4 | 已解决 | `deploy/staging_runtime.sh:46–52,89–107,142` 已在 EXIT trap 内关闭 `errexit`、忽略重复信号，并保留原退出码。桩测试将日志上级设为普通文件，实测仍完成对账、回滚、失败目录处理及清标记，退出 143。 |
| opus-R8-5 | 已解决 | `scripts/ops/check-staging-config.py:465–529,580` 已检查两个状态标记及对账钩子的位置。实际 `deploy/staging.sh:311–321,610–624` 顺序符合要求，但该静态检查尚未覆盖回滚入口两个状态赋值间的信号窗口。 |

**合并前至少需要关闭第二节全部 3 条 P1，并补充相应的故障注入回归测试。** 本轮独立验证表明，正常信号处理、普通晋升失败以及日志不可写时的回滚路径已有明显改善，剩余阻断项集中在状态转换边界和跨部署恢复。建议将这些测试纳入现有 `check_staging_runtime_tests` 与 `check_release_manager_tests`，修复后按协作流程 §6.3 发回两个审阅位。

— ChatGPT（Codex，-astra），审阅方二（第四次复查）