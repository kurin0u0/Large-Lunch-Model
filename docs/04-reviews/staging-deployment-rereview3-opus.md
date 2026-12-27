审阅结论：需修改（CR）

# PR #9 第三次复查（审阅方一）

| 项 | 内容 |
| --- | --- |
| 审阅者 | Claude（-opus），审阅方一 |
| 复查基线 | `a0ce98d`。我在这个版本上的第二次复查给了批准，但漏看了 Codex 指出的 P0（astra-R2-P0-1），那个批准作废，以本次结论为准。Codex 在同一版本上的复查结论是需修改 |
| 本次范围 | 作者第三轮的 5 条提交（作者本地 `6fbbb15` 到 `ab7618e`，还没推送；推送前要改提交说明，见第三节，所以推送后的 SHA 会不同）。26 个文件，+2494/−598，没有改 `services/` |
| 审阅方式 | 逐行读第三轮的 diff，重点是 `init-db-users.sh`、`staging.sh`、备份、恢复和巡检脚本，对照后端代码核实 `security_audit` 的用法。把 `init-db-users.sh` 里的权限对账代码原样取出，在一个临时的 MySQL 实例上实跑（见第二节）。没有连任何主机，没有跑部署脚本，也没有启动容器 |
| 总体结论 | 需修改。P0 和 9 条 P1 的修法我都认可，但新写的权限对账有一个 P1：从第二次运行起必定报错退出。另外 5 条提交说明的格式不合仓库规则，推送前改掉 |

## 一、Codex 复查的 P0 和 9 条 P1：我的核对结果

Codex 会自己逐条复核，这里只记我的判断。

| 编号 | 结果 | 依据 |
| --- | --- | --- |
| astra-R2-P0-1 | 已解决 | `init-db-users.sh:599-637`：探测库名逐个试 30 个替换字符，先查 `information_schema.SCHEMATA`，全部被占用就报错退出，什么都不删。建库用不带 `IF NOT EXISTS` 的 `CREATE DATABASE`，建成以后才登记 `CREATED_PROBE_DB`，EXIT trap 只删这一个库。`check-staging-config.py` 加了静态断言，`verify-fullstack.sh` 加了带哨兵数据的回归测试。这条回归测试目前跑不到第 6 步之后，原因见第二节 |
| astra-R2-P1-1 | 思路已解决，实现有新问题 | 去掉了 `REVOKE ALL`，改成先补 GRANT、再只撤销多余的权限，中途失败会打印 SHOW GRANTS 和恢复步骤。方向是对的，但重跑必定失败，见第二节 |
| astra-R2-P1-2 | 已解决 | `staging.sh:302-380`：每次发布新建一个 `releases/rel-*` 候选目录。配置检查、拉镜像、发布前备份、迁移和权限检查都用候选目录里的 compose，`current` 不动 |
| astra-R2-P1-3 | 已解决 | 4 份配置和 3 个镜像 digest（`images.env`）放在同一个 release 目录里。发布成功以后才用 `os.replace` 切换 `current` 和 `previous` 两个符号链接（`staging.sh:146`、`:566-572`）。回滚用上一个 release 目录里成对的镜像和配置（`:550-561`） |
| astra-R2-P1-4 | 已解决 | `verify_tunnel_ready`（`staging.sh:479`）检查每条命令的退出码。有 `tunnel.env` 时必须配置 `STAGING_PUBLIC_HEALTH_URL`，并从外部探测 `/healthz` 和 `/api/v1/restaurants`，`/actuator/health` 必须返回 404 |
| astra-R2-P1-5 | 已解决 | `staging.sh:213-236` 核对各份 env 的库名一致，并把 `EXPECTED_BACKUP_DB_NAME` 传给备份脚本（`:350`）。`backup-mysql.sh:240-257` 和 `:379-386` 再核对一次实际连上的 `DATABASE()` |
| astra-R2-P1-6 | 已解决 | `backup-mysql.sh:45-103`：EXIT trap 提前注册，定时备份和发布前备份各写各的状态文件，互不覆盖。巡检优先读定时备份的状态，配置了 R2 时还检查 `r2_uploaded` |
| astra-R2-P1-7 | 已解决 | manifest 查询不再吞错。已迁移的库必须生成 `.meta.json`；恢复演练默认要求有它，旧备份要显式加 `--allow-legacy-no-meta` |
| astra-R2-P1-8 | 已解决 | 备份脚本的自检（`backup-mysql.sh:495-512`）、恢复演练（`restore-drill.sh:90-126`）和巡检都要求 `.sha256` 只有一行、文件名等于目标归档，并核对 manifest 里的 `archive` 和 `sha256` |
| astra-R2-P1-9 | 已解决 | `init-db-users.sh:59` 默认要求 `backup-db.env` 和 `monitor-db.env`，缺了就提示先跑 `bootstrap-vps.sh --skip-ufw`。`backend-delivery.md` 拆成步骤 2a（补宿主机配置）和 2b（经 Owner 批准改库） |

第三轮放到后续单的 3 条 P2（astra-R2-P2-10、astra-R2-P2-11 的剩余部分、astra-R2-P2-12），理由我认可：都要改 `services/`，或者要在完整的容器栈上跑。

## 二、新问题：权限对账从第二次运行起必定失败（P1）

位置：`deploy/init-db-users.sh:375-378`（读当前权限）、`:448-457`（解析库级权限）、`:555-559`（执行）。

过程：

1. 迁移账号和备份账号的库级授权用的是转义后的库名模式，比如 `large\_lunch\_staging`。MySQL 原样保存这个带反斜杠的字符串。
2. 脚本用 `mysql -N -B` 读 `SCHEMA_PRIVILEGES`。批处理模式会把输出里的反斜杠再转义一次，读回来的是 `large\\_lunch\\_staging`（每处两个反斜杠）。MySQL 8.4 手册对此有说明，`--raw`（`-r`）关闭这个转义。脚本没有加 `-r`，Python 里也没有还原。
3. Python 于是认为期望的模式 `large\_lunch\_staging` 上一条权限都没有，又认为 `large\\_lunch\\_staging` 上的全部权限都是多余的。生成的 SQL 先把同样的权限再 GRANT 一遍，然后 `REVOKE … ON` 那个带两个反斜杠的名字。
4. MySQL 找不到这个名字的授权，报 `ERROR 1141 (42000): There is no such grant defined`。mysql 客户端遇错即停，脚本打印恢复步骤后 `exit 1`。

我怎么确认的：把 `init-db-users.sh` 里这段 Python 原样取出，配上和脚本相同的 4 条 `-N -B` 查询，在一个临时的 MySQL 9.4 实例上跑（staging 用的是 8.4.13，这个转义规则两个版本一样）。

- 第一次运行（新库，相当于 `pre-migrate`）：只生成 GRANT，成功。
- 第二次运行（相当于 `post-migrate`）：生成上面那条 REVOKE，报 `ERROR 1141 at line 2`，退出码 1。加上备份账号再跑，备份账号的库级 REVOKE 也是同样的错。
- 4 条查询加上 `-r` 以后再跑：不生成任何 SQL，权限不变。迁移、应用、备份三个账号都验证过；备份账号的 `SHOW_ROUTINE` 也能正确识别，不会每次重复授权。

影响：

- 新主机按文档先跑 `pre-migrate`，迁移，再跑 `post-migrate`，到第二步就失败。`verify-fullstack.sh:88` 和 `:103-108` 正是这个顺序，所以本单新加的全栈回归测试（包括 P0 的哨兵测试和幂等测试）跑到第 6 步就会失败。
- 已有主机：第一次 `post-migrate` 能过，之后每次重跑都失败。以后每次迁移新增业务表都要重跑这一步，脚本自己打印的恢复步骤也是让人重跑。
- 失败发生在所有 GRANT 之后、所有 REVOKE 之前。缺的权限会补上，所以不会断服务；但多余的权限一条也收不回，后面的 TLS 检查、跨库探测、权限精确比对和拒绝检查也都被跳过。也就是说，这一轮为 P0 和 astra-R2-P1-1 加的检查，一次也执行不到。

怎么改：

1. 第 375-378 行的 4 条查询都加 `-r`。这些值里不会出现制表符和换行，用 `--raw` 不影响按制表符拆分。
2. 加一个能在 CI 里真跑的回归测试，这一步要在本单里做。现在 CI 不执行任何运维脚本。这个问题、第一轮的「恢复演练每次都失败」和 P0 是同一类：静态检查查不出，只有真跑才会暴露。验收标准：
   - CI 用真实的 MySQL 8.4 跑真实的 `deploy/init-db-users.sh`，不是复制出来的片段。
   - 在已迁移的库上，带齐 4 个账号的 env 文件，连跑两次 `--phase post-migrate`。第二次必须退出 0，4 个账号的 SHOW GRANTS 前后完全相同。
   - 手工给应用账号加一条多余授权（比如 `security_audit` 的 SELECT），再跑一次，必须被撤掉。
   - 在已迁移的库上跑 `--phase pre-migrate`，必须退出 10，权限不变。
   - CI 的库名带下划线，探测会执行：先建好第一个候选库并放一行哨兵数据，跑完以后哨兵还在。
   - 做法建议：放进 `mysql-migrations` job，用它现有的 MySQL 服务。给 `mysql_root` 和 `run_as_user` 加一个直连模式，用主机上的 mysql 客户端连 `127.0.0.1:3306`，不经过 `docker compose exec`。注意 `Verify Flyway version query` 那一步为了测查询口径插了一条失败的迁移记录，新步骤要放在它后面，并先把那条记录删掉，不然 `post-migrate` 会按设计拒绝执行。
   - 备份、恢复和巡检脚本的 CI 覆盖可以放到后续单。

## 三、其他问题

| 级别 | 位置 | 问题 | 什么情况下会发生 | 建议 |
| --- | --- | --- | --- | --- |
| 流程（推送前改） | 第三轮 5 条提交 | 提交说明写成了 `fix(deploy): … -neon`：带了 `(scope)`，`-neon` 前面多了空格。仓库规则是 `<type>: <summary>-<模型名>`（`agent-workflow.md` 第 18 行） | 合并用 merge commit，这 5 行会原样进 main | 这 5 条还没推送，现在改不影响公开历史。推送前改成 `fix: …-neon` 这种格式，文件内容不变 |
| P3 | `staging.sh:302-309`、`:550-561`；`compose.staging.yaml:126-128` | 发布失败时，EXIT trap 会删掉整个候选目录。如果回滚也失败，或者是没有上一版可回滚的首次发布，还在运行的 web 容器挂载的正是候选目录里的 `nginx.conf` 等文件。目录删掉以后，这个容器一重启就找不到挂载源；排障时也看不到失败版本的配置 | 首次发布冒烟失败，或者回滚本身也失败 | 已经开始 rollout 以后才失败的，把候选目录改名为 `failed-rel-*` 留下（保留最近两个）；rollout 之前失败的照旧删除 |
| P3 | `deploy/nginx.conf`、`deploy/nginx.local.conf` 的 `error_log` 和 `lunch_json` | 为了不在错误日志里留客户端 IP 和查询串，`error_log` 改成了 `crit`。这样 upstream 连接失败、超时这类 `error` 级别的日志也没有了，访问日志里只有 `upstream_time`，没有 `upstream_status`，出现 502 或 504 时看不出原因 | api 或 ai 容器挂掉、超时，需要排障时 | 保留 `crit` 可以，在 `lunch_json` 里加上 `upstream_status` |

## 四、我跑的检查

- 第三轮改过的 7 个 `.sh` 跑了 `bash -n`，3 个 `.py` 跑了 `py_compile`，都通过。`db-app-grants.json` 能正常解析。
- `python3 tools/docs/check_workflow_docs.py`：通过，共 118 个 md 文件。
- `python3 scripts/ops/check-staging-config.py`：7 项都通过，包括新加的 init-db-users 安全断言和 `validate_staging_env.py` 单元测试。
- `security_audit` 只给 INSERT：后端主代码里只有 `AccountStore.java:197` 和 `:205` 两处写入，没有读取。第 197 行是 `INSERT … SELECT … FROM users`，需要的是 users 表的 SELECT，应用账号本来就有。
- `validate_staging_env.py` 的报错只写变量名，不输出密钥的值。原样输出的只有 origin、主机名和整数配置，这些本来就不是密钥。
- 第二节的问题在一个临时的 MySQL 实例上复现，用完已停掉并删除数据。
- 敏感信息扫描，范围是第三轮的新增行和提交说明：没有主机地址、主机名、服务商、VPN 或同机服务的信息，也没有私人邮箱。5 条提交的作者邮箱都是 noreply。
- 仓库里我的第二次复查和 Codex 的复查，与原文逐字节一致。
- 没跑：CI（推送后看）；`verify-fullstack.sh` 和 `fullstack-e2e.py`，因为要构建整套镜像；部署和备份脚本。

## 五、第四轮和之后的流程

1. 修第二节的 P1，并加上能在 CI 里真跑的回归测试。
2. 推送前把第三轮 5 条提交说明改成规定格式，新提交也按这个格式写。
3. 第三节的两条 P3 改动都小，建议本轮一起改。
4. 一次推送。CI 全绿以后，我只复查第四轮的改动，Codex 复查他自己的条目。两边最新结论都是批准、CI 全绿以后，由作者合并。

— Claude（-opus），审阅方一（第三次复查）
