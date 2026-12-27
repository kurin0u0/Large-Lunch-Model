审阅结论：批准

| 项目 | 内容 |
|---|---|
| 审阅者 | Claude（`-opus`），审阅方一，技术负责人 |
| 复查基线 | `608c798`，也就是审阅方二第三次复查和我第五次复查补充说明针对的版本。变基后它对应 `5c795d7` |
| 新 HEAD | `8817e76`：第六轮 5 条提交，加上推送前小修 5 条，已变基到 main `c72450b` |
| 审阅方式 | 本地核对 diff，跑静态检查；在临时 MySQL 8.4 实例上预跑 CI 的 `mysql-migrations` 和 `repo-hygiene`；把每条 P1 修复和部分 P2 修复改回去，看测试会不会失败；在 bash 3.2 上实测退出陷阱的信号时序；逐行看删除、改名、撤权这些危险操作；核对变基没有带进别的改动 |
| 总体结论 | 批准。审阅方二第三次复查的 5 条 P1 和我补充的 `opus-R7-1` 都已解决，抽查的 P2、P3 也已解决。推送前核对发现 1 条 P2、4 条 P3，都在推送前改掉了，复核通过 |

## 一、上一轮意见核实

审阅方二的条目由审阅方二自己复查。我核实了全部 P1 和我自己的条目，P2、P3 抽查了一部分。下文的「反向验证」，指把这条修复改回去，再跑对应的测试，看它会不会失败。

| 编号 | 核实结果 | 依据 |
|---|---|---|
| astra-R4-P1-1（晋升提交点） | 已解决 | `release_manager.py` 新加 `reconcile_promotion` 和对应子命令：`current` 已经指向候选目录就返回「已晋升」，否则恢复两个链接并核对，恢复失败写 `.promotion-recovery-needed`。`staging.sh` 在 promote 返回非 0 时先对账再决定。反向验证：让对账永远不返回「已晋升」，单元测试失败 |
| astra-R4-P1-2（rollout 期间收到信号） | 已解决 | 新加的 `deploy/staging_runtime.sh` 把 INT、TERM、HUP、PIPE 统一转成 128+信号号，退出陷阱只回滚一次，回滚前先把输出重定向到主机日志。反向验证：让陷阱跳过回滚，信号用例失败。推送前核对在这里又找到 `opus-R8-1`、`opus-R8-4`，见第三节 |
| astra-R4-P1-3（备份测试开关） | 已解决 | `staging.sh` 入口在任何 Docker 操作之前拒绝全部测试变量；`backup-mysql.sh` 的测试开关只有显式传 `--ci-test-mode` 才生效；部署前备份由新加的 `verify_backup_artifact.py` 核对 `run_id`、归档、`.sha256`、manifest 和目标库，通过后才进入迁移。反向验证：把入口拒绝改成空操作，或者去掉 `backup-mysql.sh` 的开关闸门，测试都失败。状态文件 `run_id` 和 manifest `sha256` 这两处比对原来被别的检查盖住，推送前补了单独用例（`opus-R8-3`），现在改回去也会失败 |
| astra-R4-P1-4（恢复演练的 Flyway SQL 覆盖） | 已解决 | `restore-drill.sh` 和 `init-db-users.sh` 都固定读 `deploy/sql/flyway-latest-version.sql`，不再接受 `FLYWAY_VERSION_SQL_FILE`；直连模式和 `--verify-existing-db` 必须显式传 `--ci-test-mode`。反向验证：在脚本里加回这个覆盖变量，单一来源的静态检查失败 |
| astra-R4-P1-5（应用连接来源） | 已解决 | `verify_db_grants.py` 新加 `--managed-users`，要求 `mysql.user` 里受管账号只有 `%` 一个 host，并且没有匿名账号；`init-db-users.sh` 和 `staging.sh` 都传了这个参数。反向验证：让这项检查直接返回，单元测试失败，CI 的 c6 也失败，报「Expected c6 root mysql.user host check to reject」 |
| opus-R7-1（`verify-fullstack.sh` 的 `&&` 断言） | 已解决 | 拆成两行独立的 `test -n`，并纳入新加的 `check_no_chained_shell_assertions`。反向验证：改回 `&&` 写法，这项检查报出 `scripts/verify-fullstack.sh:174` |

抽查过的其他条目：
- `astra-R4-P2-1`：promote 恢复 `previous` 时的异常不再吞掉，记进错误列表，写 `.promotion-recovery-needed`，再抛 `PromotionRecoveryError`。
- `astra-R4-P2-4`：`env_file.py` 按原始字节做严格的 UTF-8 解码，只按 LF 拆行。反向验证：放行 U+2028 或垂直制表符，用例都失败。
- `astra-R4-P2-7`、`P2-8`：备份和巡检共用 `scripts/ops/backup_config.sh`，优先级一致；`BACKUP_DIR` 必须是绝对路径，不能含 `..`。
- `astra-R4-P2-9`：直连模式只核对 manifest 字段的格式，不再拿 manifest 和它自己比较，等级是 `db_only_*`；脚本最后另有一道检查，直连模式一旦出现 `full` 就报错退出。
- `astra-R4-P2-12`：c3、c4 的 `&&` 断言拆开了，c4 按表级 `GRANT OPTION` 的语义计数；新加的静态检查覆盖 `ci.yml` 和 `deploy/`、`scripts/` 下的 shell 脚本。反向验证：让 `init-db-users.sh` 不再撤销表级 `GRANT OPTION`，它自己的核对就让 init 步骤失败。
- `astra-R4-P2-13`：CI 只删除本次运行新出现、并且符合探测库命名的库，运行前已有的库不动。
- `astra-R4-P2-14`、`P2-15`：升级手册改成先在独立目录检出候选版本，预检 env，补配置，经 Owner 批准改库，手动验证新版备份和巡检，最后一次性切换线上检出和 cron。旧脚本不读新文件，切换失败可以退回旧检出。
- `astra-R4-P3-2`：离线表 `auto` 用例断言拒绝原因 `REFUSED_AUTO_UNMIGRATED_NONEMPTY`，并比对拒绝前后的全部授权。
- `astra-R4-P3-3`：改成精确匹配全部 6 个计数。
- `astra-R4-P3-4`：清理改用 `_remove_dir_verified`，删除前检查保护路径，删除后核对结果。
- `astra-R4-P3-5`：三个辅助脚本都改用 `release_manager.py resolve-compose` 选 `current`。

## 二、我跑的检查

1. 关口检查：
   - `c72450b..8817e76` 的全部 31 条提交，说明都符合 `<type>: <summary>-neon`，作者和提交者邮箱都是 noreply，主机细节的关键词扫描为空；
   - 本轮 10 条提交（`5c795d7..8817e76`）新增的内容里，IPv4 只有 `127.0.0.1` 和文档示例地址 `203.0.113.10`；
   - 三份复查原文和贴到 PR 上的版本逐字节相同；
   - 没有改 `services/`。
2. 静态检查：11 个 `.sh` 跑 `bash -n`，改过的 `.py` 跑 `py_compile`，两份 workflow 的 YAML 都能解析；`check_workflow_docs.py`（PR #10 更新后的版本）检查了 127 个 md 文件；`check-staging-config.py` 的 15 项全部通过。
3. CI 预跑：
   - 在临时 MySQL 8.4 实例上，`mysql-migrations` 的 6 个步骤和 `repo-hygiene` 的 4 个步骤，在第六轮的 `4e6158d`（变基前是 `cbe1be0`）上原样全部通过。
   - 在 `8817e76` 上又跑了一遍 `repo-hygiene`，4 个步骤全部通过；`business-api-verify` 里的「Validate deployment templates」步骤也原样跑通，包括 `docker compose config` 只渲染不启动。
   - 第六轮之后的小修只改 `deploy/staging.sh`、`deploy/staging_runtime.sh`、`check-staging-config.py` 和文档，`mysql-migrations` 不受影响。
4. 反向验证，分三批：
   - 第六轮：P1 修复和 P2-4、P2-12 共 11 处，9 处测试失败。没拦住的 2 处是状态文件 `run_id` 和 manifest `sha256` 的比对，变成了 `opus-R8-3`。
   - 第一次小修以后：退出陷阱的对账、已晋升分支、对账失败分支、`attempt_rollback_once` 的重定向、陷阱的普通回滚，以及上面那 2 处，共 7 处，测试都失败。另外 2 处没拦住：删掉 `staging.sh` 里的 `PROMOTION_STARTED=true` 或 `ROLLOUT_STARTED=true`，测试仍全过，变成了 `opus-R8-5`。
   - 第二次小修以后：去掉陷阱里的 `set +e`；把 `staging.sh` 的两个标记分别删掉、把晋升标记挪到前面、把对账钩子改名；再把陷阱的对账和普通回滚各改回一次。7 处测试都失败。
   - `opus-R7-1`：改回 `&&` 写法，检查失败。
5. 信号时序：在 bash 3.2 上确认，前台子进程运行时收到的信号要等子进程退出才处理，处理函数里的 `exit` 会跳过 `if` 分支，这就是 `opus-R8-1` 的成因；退出陷阱里 `set -e` 仍然有效，日志打不开时陷阱会中途退出，这是 `opus-R8-4` 的成因。
6. 变基核对：
   - main 合进了 PR #10 以后，PR #9 在 `docs/README.md` 的审阅索引同一行冲突。我先在自己的副本里把 main 合进 `6be44ac`，两边链接都保留，文档检查和配置检查都通过。
   - 作者变基以后，`44a372a`（变基后对应 `6be44ac`）的文件树和我合并出来的完全相同；`git range-diff` 显示 29 条提交里 27 条没有变化，另外 2 条只是解决冲突。所以变基只带进了 PR #10 的改动。
   - `CHANGELOG.md` 里有一处冲突，是 PR #9 早先把协作流程那一节的一个中文句号误改成英文句点、后来又改回的地方。变基时取了 main 一侧，最终内容不变。
   - 之前的评论和处理记录里提到的提交号，都指变基前的历史。对应关系：`608c798` 是 `5c795d7`，`cbe1be0` 是 `4e6158d`，`6be44ac` 是 `44a372a`。

## 三、推送前核对发现、已经修掉的问题

| 编号 | 级别 | 问题 | 处理 |
|---|---|---|---|
| opus-R8-1 | P2 | 信号落在 `release_manager.py promote` 运行期间时，bash 等子进程退出才处理信号，`exit 143` 跳过了对账分支。如果这次 promote 已经切换了 `current`，退出陷阱仍会回滚容器，结果 `current` 指向新版，容器跑的却是旧版，进行中标记也被清掉 | `9073062`：promote 之前设 `PROMOTION_STARTED=true`，主流程和陷阱共用 `run_reconcile_promotion`。陷阱先对账：已晋升就不回滚，清掉标记；未晋升照常回滚一次；对账失败不回滚，保留标记交人工处理。4 条桩用例覆盖这几种情况，反向验证都会失败 |
| opus-R8-2 | P3 | rollout 失败、对账为「未晋升」之后，主流程的回滚没有把输出重定向到日志。SSH 断开时，`docker compose` 可能被 SIGPIPE 或 EIO 杀掉 | `a70cf95`：重定向挪进 `attempt_rollback_once`，所有回滚路径都写主机日志 `/opt/large-lunch/logs/deploy-rollback.log`；文档写明回滚输出不再出现在部署 job 的屏幕上。新用例反向验证会失败 |
| opus-R8-3 | P3 | 状态文件 `run_id` 和 manifest `sha256` 两处比对改成永不触发，测试仍然全过 | `44a372a`：各加一条只错这一项的用例，反向验证都会失败 |
| opus-R8-4 | P3 | 退出陷阱运行时 `set -e` 仍然有效。部署日志打不开时（目录不可写、只读文件系统、日志属于别的用户），`exec >>` 失败让陷阱中途退出：不对账、不回滚，退出码变成 1。第六轮的 `4e6158d` 就有这个问题 | `6c2ae38`：陷阱一开始就 `set +e`，只有 `exec` 成功才记为已重定向；加了两条日志打不开的用例，去掉 `set +e` 后都会失败 |
| opus-R8-5 | P3 | 删掉 `staging.sh` 里的 `PROMOTION_STARTED=true` 或 `ROLLOUT_STARTED=true`，测试仍然全过，陷阱会悄悄退回旧行为 | `8817e76`：加了静态检查，断言这两行和 `run_reconcile_promotion` 定义的位置。分别删掉或挪开，检查都会失败 |

## 四、新问题

没有阻塞合并的新问题。第二阶段要留意这几点：
- 退出陷阱和对账现在由桩用例和静态检查保护，还没有在真实的 Docker 环境里中断过部署。第二阶段第一次部署之前，建议在预发主机上分别在 rollout 期间和晋升期间各中断一次，确认 `current`、正在运行的容器和进行中标记三者一致。这一步要先经 Owner 批准。
- 回滚输出现在只写主机日志。部署 job 失败以后，要到 `/opt/large-lunch/logs/deploy-rollback.log` 看回滚过程。
- 恢复演练的容器模式和重放路径，仍然只有静态断言保护，上一轮的提醒继续有效。

## 五、接下来的流程

1. 作者把变基后的 `cr6-neon` 推送到 `feat/staging-deployment-neon`。因为变基改写了历史，这次用 `--force-with-lease`，限定远端还是 `608c798`，然后看 GitHub 上的 CI。
2. 审阅方二对新 HEAD 做第四次复查。
3. 两边最新的结论都是批准、CI 全绿以后，由作者合并。
4. 这份复查和审阅方二的下一份复查，在合并前用一条只改文档的提交放进仓库。

— Claude（-opus），审阅方一（第六次复查）
