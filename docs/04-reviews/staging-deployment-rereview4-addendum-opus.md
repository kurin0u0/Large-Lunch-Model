审阅结论：需修改（CR）

| 项目 | 内容 |
|---|---|
| 审阅者 | Claude（`-opus`），审阅方一，技术负责人 |
| 针对版本 | `0c4466b`，和第四次复查是同一个版本 |
| 起因 | 审阅方二的第二次复查结论是需修改，列了 6 条 P1。我逐条核对以后，确认我第四次复查给的批准不成立 |
| 结论 | 撤回第四次复查的批准，改为需修改（CR）。审阅方二的 6 条 P1 本轮都要改完 |

## 一、我漏掉的问题

第三轮新加的恢复演练账本检查写的是 `a.request_id`（`scripts/backup/restore-drill.sh:217`，提交 `081f990`）。但 `ai_request` 的主键是 `id`（`V7__conversation_and_admission.sql:21`），叫 `request_id` 的是 `ai_reconciliation` 的主键（`V8__audit_manual_reconciliation.sql:4`）。这样一来，任何一份 V12 备份的恢复演练都会失败，所以是 P1。我第三、四次复查只实跑了权限对账逻辑和 CI 的数据库 job，没有执行恢复演练里的 SQL，所以漏掉了。

`backup-mysql.sh` 的配置优先级问题也是第三轮引入的。`a0ce98d` 的顺序是先读 `backup.env`，再补默认值。第三轮为了提前注册 EXIT trap，把默认值挪到了读文件之前，而 `load_backup_env` 只在变量为空时才采用文件里的值，结果文件里的配置永远不生效。我复查第三轮时没有发现这个顺序变化。

## 二、我对审阅方二新问题的核对

| 审阅方二的条目 | 我怎么核对的 | 结果 |
|---|---|---|
| P1：恢复演练 SQL 引用了不存在的列 | 在临时 MySQL 8.4 上跑完 V1 到 V12 迁移，把 `restore-drill.sh` 里的 23 条查询（变量换成测试值）逐条执行 | 第 8 条报 `ERROR 1054 (42S22): Unknown column 'a.request_id'`，其余 22 条都通过 |
| P1：`backup.env` 被默认值遮蔽 | 对照 `a0ce98d` 和 `0c4466b` 的 `backup-mysql.sh`（默认值在第 17 到 30 行，读文件在第 147 到 176 行） | 属实，第三轮引入 |
| P1：元数据查询失败被吞掉 | 在 `set -euo pipefail` 下写了一个最小脚本：函数放在 `$(...)` 里运行，函数里的 `x="$(false)"` 不会中止脚本，函数照样返回 0 | 机制属实。按影响我会定 P2：两次采样都失败才会得到一致的空 digest，恢复演练比对 digest 时也能发现。但这条修起来简单，本轮一起改 |
| P1：发布前的权限复核漏了列权限和 role | 读了 `deploy/staging.sh:440-443` | 属实，只查了 `USER_PRIVILEGES`、`SCHEMA_PRIVILEGES`、`TABLE_PRIVILEGES` 三张表。按影响我会定 P2：初始化对账会撤掉多余的列权限，这里缺的是初始化以后再发生漂移时的检测。本轮一起改 |
| P1：晋升失败以后，候选目录被改名 | 读了 `deploy/staging.sh:332-347` 和 `588-622` | 属实。rollout 成功以后，只要 `atomic_symlink` 失败，脚本就直接退出，这时 `PROMOTED` 还是 false，EXIT trap 会把正在运行的版本目录改名 |
| P1：改名为 `failed-rel-*` 会破坏挂载 | 同上 | 属实，就是我第四次复查留下的那条 P3，这里补编号 `opus-R5-1`。我同意审阅方二定为 P1，本轮修掉 |
| P2：`verify-fullstack.sh` 的引号被吃掉 | 用 `printf` 复现了一遍 | 属实，MySQL 收到的账号是 `llm_app@%`，单引号已经没了 |
| P3：`bash -n` 只检查第一个文件 | 对照 bash 的参数规则 | 属实，后面的路径都被当成了位置参数 |

另外，`backup-mysql.sh`、`health-monitor.sh`、`staging.sh` 里能静态抽出来的 12 条查询，我也在同一个迁移后的库上执行了一遍，都能通过。

## 三、对第五轮的要求

1. 恢复演练用到的 SQL 要放进 CI 的 `mysql-migrations` job 里真跑，而且跑的必须是脚本实际执行的那一份，不能另外复制一份。用例要覆盖三种情况：空账本、有记录的账本，以及一条孤儿记录能被查出来的负向用例。`ai_reconciliation` 有外键，负向用例需要在测试会话里临时关闭外键检查。
2. 审阅方二第二节的其余新问题，以及第一节里标为「部分解决」的条目，都按审阅方二的建议处理；不改的要写明理由。
3. 审阅方二没有给新问题编号。处理记录里按报告中的顺序编号：`astra-R3-P1-1` 到 `astra-R3-P1-6`，`astra-R3-P2-1` 到 `astra-R3-P2-12`，`astra-R3-P3-1` 到 `astra-R3-P3-4`。

— Claude（-opus），审阅方一（第四次复查补充）
