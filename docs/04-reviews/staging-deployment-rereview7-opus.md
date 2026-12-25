审阅结论：批准

| 项目 | 内容 |
|---|---|
| 审阅者 | Claude（`-opus`），审阅方一，技术负责人 |
| 复查基线 | `8817e76`，也就是审阅方二第四次复查和我第六次复查补充说明针对的版本 |
| 新 HEAD | `bdc90ba`：第七轮 4 条提交（`3fa1651`、`6c2ae6c`、`12482ec`、`bdc90ba`），19 个文件，+2455/−590。写这份复查时还在作者本地分支上，没有推送，GitHub 上 PR #9 的 head 仍是 `608c798` |
| 审阅方式 | 逐个提交看 diff，读了每个改动文件；跑静态检查和 `check-staging-config.py`；在临时 MySQL 实例上预跑 CI 的 `mysql-migrations` 和 `repo-hygiene`，另加两个「运行前已有同名库或账号」的反例，并用真实备份脚本写出的 manifest 试新的核对；把每条修复分别改回去，看测试会不会失败 |
| 总体结论 | 批准。审阅方二第四次复查的 3 条 P1 都已解决，10 条要在本单修的 P2 和 3 条 P3 也都已解决；移到第二阶段的 3 条 P2 理由可以接受，本单该补的文档前提已经补上。这一轮没有发现新的 P0、P1、P2，只有 2 条 P3 和几条说明，都不阻塞合并 |

## 一、上一轮意见核实

我在第六次复查补充说明里撤回了批准，确认了审阅方二的 3 条 P1，并列出了要在本单修的条目和移到第二阶段的条目。下面逐条核实。审阅方二的条目由审阅方二自己再复查一遍。下文的「反向验证」，指把这条修复改回去，再跑对应的测试，看它会不会失败。

| 编号 | 核实结果 | 依据 |
|---|---|---|
| astra-R5-P1-1（回滚入口的信号窗口） | 已解决 | `deploy/staging_runtime.sh` 的 `attempt_rollback_once` 先设 `ROLLBACK_IN_PROGRESS=true`，再设 `ROLLBACK_ATTEMPTED=true`。信号落在两行之间时，信号处理函数看到回滚已在进行，只记下信号，回滚照常执行。新用例在 bash 3.2 上用 `set -o functrace` 加 DEBUG trap，分别在第一条赋值前、两条赋值之间、重定向前注入信号。反向验证：把两行换回原来的顺序，「两条赋值之间」用例失败，轨迹里没有回滚 |
| astra-R5-P1-2（对账重写已经正确的链接） | 已解决 | `reconcile_promotion` 先读 `current` 和 `previous`，和预期一致就不写，只修不一致的那个；写失败只记 `WARNING`，最后重读仍不一致才判失败。反向验证：让 `current` 或 `previous` 无条件重写，用例 13a、13b 都失败 |
| astra-R5-P1-3（巡检忽略未恢复的发布） | 已解决 | `health-monitor.sh` 把标记检查提成可以 `source` 的 `check_deploy_state_markers`，新增 `unrecovered_failed_release:<目录名>` 告警，目录名先过严格的正则，不合格就写 `unknown`。连续部署用例覆盖了「上次未恢复、这次在 rollout 前失败」，指针不会丢。反向验证：去掉这条告警，或者让 rollout 前失败时删掉指针，或者恢复旧的 preflight 提示文字，对应用例都失败 |
| astra-R5-P2-1（提交点） | 已解决 | `promote_release` 出错时先看 `current`，已经指向候选目录就直接重抛，不再去恢复 `previous`；`reconcile_promotion` 返回「已晋升」之前还要核对 `previous`，并且确认没有 `.promotion-recovery-needed`。反向验证：去掉重抛、去掉恢复标记检查或去掉 `previous` 核对，三处都会让测试失败 |
| astra-R5-P2-2（没记录晋升前的 `previous`） | 已解决 | `.deploy-in-progress` 新增 `prior_current` 和 `prior_previous`，preflight 按它们核对并修复两个链接，字段不合法就写恢复标记并拒绝继续。反向验证：标记里不写这两个字段，或者 preflight 不按它们修复，SIGKILL 用例都失败 |
| astra-R5-P2-3（绝对路径链接和恢复期清理） | 已解决 | 新加 `_extract_release_dir_name`，复用链接槽位的同一套解析，不再按字符串前缀判断；`prune` 和只清理改名失败目录的路径在恢复标记存在时都拒绝执行。反向验证：改回前缀判断，或者去掉清理时的恢复标记检查，测试都失败 |
| astra-R5-P2-5（清理不看进行中标记） | 已解决 | 新加 `_in_progress_candidate_path`，只在清理路径里保护进行中的候选目录；`handle_failed_candidate` 仍按原逻辑处理当前候选。反向验证：清理不保护进行中候选，或者失败处理也去保护它，两边的用例都失败 |
| astra-R5-P2-6（`PROMOTED=true` 到清除标记之间的窗口） | 已解决 | 新加 `clear_deploy_in_progress_once`，主流程和退出陷阱都调用它；陷阱末尾对 `PROMOTED=true` 统一再清一次。清除失败会打印 `ERROR`，原退出码是 0 时改成清除的退出码，原来非 0 就保留。`clear-in-progress` 新增 `--candidate-dir`，标记属于别的候选就不删。反向验证：去掉陷阱里的统一清除，或者让清除失败返回 0，测试都失败 |
| astra-R5-P2-7（测试开关的枚举） | 已解决 | 四个脚本都先把 `compgen -e` 的输出存进变量，枚举失败就以 2 退出；`staging_runtime.sh` 另外直接检查 15 个已知的测试变量名，所以 `source` 进来以后、没有导出的变量也能拦住。反向验证：任何一个脚本改回忽略枚举失败，或者去掉直接检查，测试都失败 |
| astra-R5-P2-8（恢复演练放宽来源库和一致性检查） | 已解决 | 比对逻辑抽到新文件 `scripts/backup/verify_restore_manifest.py`。我逐段对照了原来内嵌在 `restore-drill.sh` 里的 Python，改动只有这几处：指定 `--expected-source-db` 时 v1 manifest 也必须核对来源库；`catalog_snapshot_consistent` 只认 JSON 布尔值，v2 缺字段算不一致，不再用 `bool()` 转字符串；`tables` 的类型更严。脚本最后还有一道检查：指定了来源库却没有核对过 manifest，就报错退出。反向验证：放过 v1 缺 `database`，或者把一致性缺省为真，测试都失败 |
| astra-R5-P2-9（`BACKUP_DIR` 校验失败后仍写状态） | 已解决 | `STATUS_DIR` 一开始是空的，`resolve_backup_config` 通过以后才赋值；退出时清理之前还会用 `validate_abs_backup_dir` 再查一遍。反向验证：两处同时改回去，用例报「EXIT trap created directory/status file after BACKUP_DIR validation failed」 |
| astra-R5-P2-10（巡检在辅助命令失败时提前退出） | 已解决 | `resolve-compose` 失败记 `release_pointer_invalid`，跳过容器和积压检查；`resolve_backup_config` 失败记 `backup_config_invalid`；两种情况都照常输出 JSON，以 1 退出。端到端用例同时制造这两种失败，用桩 `docker` 确认没有调用 docker。反向验证：让任一处失败时直接退出，用例都失败 |
| astra-R5-P2-11（CI 的 sentinel 库和探测库清理） | 已解决 | 建 `largexlunch_ci` 之前先查运行前的库列表，已存在就失败退出，自己建成以后才置标记，清理只删自己建的；枚举库列表失败时直接报错，不再被 `\|\| true` 盖住。我在临时实例上预先放了一个带数据的同名库再跑这一步：这一步失败退出，原有数据还在 |
| astra-R5-P3-1（部署前备份的归档名和 v2 结构） | 已解决 | 归档名必须匹配 `<前缀>-<UTC 时间>-<8 位十六进制>.sql.gz.(age\|cms)`；新加 `_validate_manifest_v2_structure` 检查 v2 的必填字段和 `empty_db_mode` 的分支。反向验证：放宽归档名，或者去掉结构检查，测试都失败 |
| astra-R5-P3-2（c6 账号清理） | 已解决 | 跑 c6 之前先查 `mysql.user`，账号已存在就拒绝，自己建成以后才置标记。我预先建了一个同名账号再跑这一步：这一步失败退出，账号没有被删 |
| astra-R5-P3-3（用法示例） | 已解决 | 直连模式的用法示例补上了 `--ci-test-mode`，有静态检查。反向验证：去掉这个参数，检查失败 |
| astra-R5-P2-4（时钟回拨） | 移到第二阶段，理由可以接受 | 需要改发布记录的格式，引入单调的发布序号。第二阶段主机基线要求开启时间同步 |
| astra-R5-P2-12、P2-13（旧 `nginx` 栈的升级路线、旧备份脚本的凭据选择） | 本单只改文档，理由可以接受 | 都要先看实机状态，本单不连主机。`backend-delivery.md` 和 `lld-neon.md` 已写明：2a 到 2f 只适用于已经是本单布局（服务名 `web`、命名卷、`releases/` 软链）的主机；执行 2c 之前先在实机核对旧备份脚本怎么选凭据 |

作者的处理记录 `review-resolution-neon.md` 第九节逐条对应上面 19 条，审阅方二第一节的 10 条「部分解决」也都写明了由哪条关闭或承接。我核对过，和代码一致。

## 二、我跑的检查

1. 关口检查：
   - 4 条提交的说明都符合 `<type>: <summary>-neon`，作者和提交者邮箱都是 noreply；
   - 主机细节的关键词扫描为空，新增行里的 IPv4 只有 `127.0.0.1` 和文档保留地址 `203.0.113.10`；
   - 没有改 `services/` 下的代码；
   - 新放进仓库的三份复查和 PR 上贴的原文逐字节相同，只少了贴评论时自动加的页脚。
2. 静态检查：
   - 仓库里全部 11 个 shell 脚本跑 `bash -n`；
   - CI 列出的 7 个 Python 文件跑 `py_compile`，包括新加的 `verify_restore_manifest.py`；
   - 两个 workflow 能正常解析 YAML；`check_workflow_docs.py` 通过；
   - `check-staging-config.py` 17 项全部通过。我先统计了它起的子进程：一共 37 个，都在临时目录里用桩函数和桩 `docker` 跑，只调用一次 `docker compose config` 渲染配置，不连数据库，不启动容器。
3. 预跑 CI：在临时 MySQL 实例上，原样跑通 `mysql-migrations` 的 6 个执行步骤和 `repo-hygiene` 的 4 个执行步骤。再加两个反例：
   - 运行前已有带数据的 `largexlunch_ci`：init 这一步拒绝并失败，数据还在；
   - 运行前已有 `'llm_app'@'192.0.2.%'`：第一次核对就报出这个多余的 host，这一步失败，账号没有被删。
   
   另外，部署前备份的核对这一轮变严了，我担心真实备份产出的 manifest 会被误拒，让每次部署都卡在这里。所以在一份临时副本里，给恢复演练这一步加了一行：`backup-mysql.sh` 用生产同一个 `write_manifest_v2` 写出 manifest 以后，马上交给新加的 `_validate_manifest_v2_structure` 检查。空库和有数据两种情况都通过。归档名的生成规则（前缀、UTC 时间、`openssl rand -hex 4`、扩展名）我也对照过，和新的正则一致。

   更正：前几轮复查写的「临时 MySQL 8.4 实例」不准确。本机这个实例其实是 9.4，CI 用的是 8.4。两者在这些语句上的行为没有差别，GitHub 上的 CI 仍会在 8.4 上再跑一遍。
4. 反向验证：一共改回 33 处，30 处被测试抓到，见第一节。没抓到的 3 处，都是双重检查里的一层，另一层还在：
   - `backup-mysql.sh` 打印配置分支里单独的 `CI_TEST_MODE` 检查：入口的枚举检查先拦住了。脚本作为新进程启动，只能看到导出的变量，入口那一层已经覆盖，所以这一处只是多一道保险；
   - `STATUS_DIR` 的初始值：退出时的清理还会再校验一次路径，两处一起改回去才会出问题，而那样测试会失败；
   - `restore-drill.sh` 在 `--allow-legacy-no-meta` 下提前拒绝「指定来源库但没有 manifest」：去掉以后，脚本最后那道检查仍会失败退出，只是要等恢复跑完。见 `opus-R9-1`。
5. 每个修复提交都重新看了 diff，没有带进和意见无关的改动。

## 三、新问题

这一轮没有发现 P0、P1、P2。

| 编号 | 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 建议 |
|---|---|---|---|---|---|
| opus-R9-1 | P3 | `scripts/backup/restore-drill.sh:200`、`scripts/backup/verify_restore_manifest.py` 的 `validate_restore_preconditions` | 测试验证的是 Python 里的 `validate_restore_preconditions`，脚本自己并不调用它，用的是第 200 行附近的同一条 shell 判断。这条 shell 判断没有测试，改坏了也不会被发现 | 以后有人只改其中一边。改坏以后仍会在最后一道检查失败退出，不会误报通过，只是要等恢复跑完 | 让脚本调用这个函数，或者给脚本补一个用例。可以放到第二阶段 |
| opus-R9-2 | P3 | `scripts/ops/health-monitor.sh` 里调用 `resolve-compose` 和 `resolve_backup_config` 的两处 | 两个命令的错误输出都丢进了 `/dev/null`，告警只说是哪一类问题，没有原因 | 发布指针或备份配置出错时，值班的人要上主机手动重跑一遍才知道原因 | 把错误输出的第一行脱敏后放进 JSON。可以放到第二阶段 |

几条说明，不用改：
- preflight 在「已晋升」分支里把 `prior_current` 当作 `previous` 的预期值。如果部署之前根本没有 `current`，它会删掉一个多出来的 `previous`。「有 `previous` 没有 `current`」本身就是异常状态，删掉是对的，正常运行碰不到。
- `backup-mysql.sh` 现在在加载配置之前失败时，不再写失败状态。这类失败基本都是 `backup.env` 不合法，巡检用同一个函数加载同一份配置，会报 `backup_config_invalid`，不会没人知道。
- v1 manifest 没有 `catalog_snapshot_consistent` 时，现在跳过计数比对，结果等级降成 `degraded_legacy_manifest` 或 `db_only_legacy_manifest`，在输出里看得到；加了 `--require-consistent-snapshot` 就直接失败。
- 去掉提交点重抛的那次反向验证，测试是抛异常退出，不是打印一行错误。CI 照样失败，只是不太好读。

## 四、遗留风险

- 退出陷阱和对账仍然只靠桩用例和静态检查保护，还没有在真实的 Docker 环境里中断过部署。第二阶段第一次部署之前，建议在预发主机上分别在 rollout 期间和晋升期间各中断一次，确认 `current`、正在运行的容器、进行中标记和未恢复指针四者一致。这一步要先经 Owner 批准。
- 恢复演练的容器模式和重放路径，仍然只有静态断言保护。
- 移到第二阶段的 `astra-R5-P2-4`、`P2-12`、`P2-13`，开第二阶段的单时要一起带上。

## 五、接下来的流程

1. 审阅方二只复查第七轮的改动，也就是 `8817e76..bdc90ba`。
2. 作者把 `cr7-neon` 推送到 `feat/staging-deployment-neon`。第六轮还没推上去，远端仍是 `608c798`，所以用 `--force-with-lease`，限定远端是推送前看到的那个提交。一次推送就同时带上第六轮和第七轮。然后看 GitHub 上的 CI。
3. 两边最新的结论都是批准、CI 全绿以后，作者用一条只改文档的提交放进最后的复查记录，再合并。

— Claude（-opus），审阅方一（第七次复查）
