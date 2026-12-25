审阅结论：批准

| 项目 | 内容 |
|---|---|
| 审阅者 | Claude（`-opus`），审阅方一，技术负责人 |
| 复查基线 | `0c4466b`，也就是我第四次复查和补充说明针对的版本 |
| 新 HEAD | `608c798`：第五轮 5 条提交，加上推送前的两条小修 |
| 审阅方式 | 本地核对 diff，跑静态检查；在临时 MySQL 8.4 实例上预跑 CI 的 `mysql-migrations` 和 `repo-hygiene` 两个 job；把关键修复改回去，看新测试会不会失败；逐行看清理、撤权、直连测试模式这些危险操作 |
| 总体结论 | 批准。我在补充说明里确认的 6 条 P1，以及我自己留下的 `opus-R5-1`，都已解决。推送前核对发现 1 处 CI 必然失败、1 处小修引入的回归和 3 条 P3，都在推送前改掉了，复核通过 |

## 一、上一轮意见核实

审阅方二的其余条目由审阅方二自己复查，我只抽查了一部分，写在表后面。

| 编号 | 核实结果 | 依据 |
|---|---|---|
| astra-R3-P1-1（恢复演练 SQL） | 已解决 | `restore-drill.sh` 的关联条件改成了 `a.id = rec.request_id`。CI 新加的步骤用直连模式真跑脚本本身，覆盖空账本、有记录的账本、孤儿记录负向用例和截断的 manifest，我预跑全部通过。把关联条件改回 `a.request_id` 以后，这一步报 `ERROR 1054` 失败 |
| astra-R3-P1-2（`backup.env` 优先级） | 已解决 | 默认值挪到了读文件之后。`check-staging-config.py` 的 4 种情况都通过。把默认值挪回读文件之前，测试报 `BACKUP_CRYPTO=age was masked` |
| astra-R3-P1-3（查询失败被吞） | 已解决 | `capture_snapshot_json` 里每条查询都有显式的 `\|\| return 1`，调用的地方有 `\|\| exit 1`，还核对了 `source_policy` 的行数。我用一个读不到 `source_policy` 的账号跑了直连快照模式：脚本报 `ERROR 1142`，以 1 退出，没有生成 manifest |
| astra-R3-P1-4（列权限和 role） | 已解决 | 新加的 `deploy/verify_db_grants.py` 由 `init-db-users.sh` 和 `staging.sh` 共用，比对 `CURRENT_USER()` 全名，以及全局、动态、库、表、列权限和 role。CI 里列权限、role、`WITH GRANT OPTION`、同名异 Host 这几个用例我都预跑通过了。去掉列权限撤销以后，初始化那一步会失败 |
| astra-R3-P1-5（晋升失败） | 已解决 | `staging.sh` 把晋升失败并进了回滚流程。`release_manager.promote_release` 切换 `current` 失败时，会把 `previous` 恢复原样。5 种场景的单元测试都通过 |
| astra-R3-P1-6、opus-R5-1（失败目录） | 已解决 | 只有回滚成功才改名为 `failed-rel-*`。其他情况下候选目录留在原路径，写入 `.failed-release` 标记和保护指针。清理不碰 `current`、`previous` 和没有恢复的失败目录。我看了 web 容器的挂载：挂进去的是 release 目录里的三份 nginx 配置文件，标记文件不会被对外提供 |
| astra-R3-P2-1（引号被吃掉） | 已解决 | 改成用 `CHECK_SQL` 环境变量传整条 SQL，MySQL 收到的是 `'llm_app'@'%'` |
| astra-R3-P3-1（`bash -n`） | 已解决 | 改成逐个文件检查 |

抽查过的其他条目：
- `astra-R3-P2-8`：归档名加了随机后缀，临时文件用 `mktemp`。本地清理和 R2 清理的匹配模式仍然能匹配新的文件名。
- `astra-R3-P2-9`：空库模式只在业务表数量为 0 时生效。
- `astra-R3-P2-11`：CI 的有记录用例故意把发布版本命名为 `NONE`。
- `astra-R3-P2-12`：迁移账号连上以后，会用 `SELECT DATABASE()` 核对目标库。

## 二、我跑的检查

1. 关口检查：
   - 7 条提交说明都符合 `<type>: <summary>-neon`，作者和提交者邮箱都是 noreply；
   - 三份复查原文和我手上的文件逐字节相同；
   - 没有改 `services/`；
   - 新增内容里查不到主机细节，出现的 IPv4 只有 `127.0.0.1` 和文档示例地址 `203.0.113.10`。
2. 静态检查：
   - 9 个 `.sh` 跑 `bash -n`，6 个改过的 `.py` 跑 `py_compile`，两份 workflow 的 YAML 都能解析，全部通过；
   - `check_workflow_docs.py` 检查了 122 个 md 文件，通过；
   - `check-staging-config.py` 的 12 项全部通过，第 12 项是为 `opus-R6-6` 新加的静态断言。
3. CI 预跑：
   - `mysql-migrations` 的 6 个步骤在 `608c798` 上原样全部通过，在 `2393c64` 上也是。在 `3c4a9c4` 上，第四步因为下面的 `opus-R6-1` 失败。
   - `repo-hygiene` 的 4 个步骤全部通过。
4. 备份、恢复、部署、巡检 4 个脚本里能静态抽出来的 42 条 SQL，我在跑完迁移的库上逐条执行，都能通过。
5. 反向验证：把恢复演练的关联条件、配置优先级、列权限撤销这三处修复分别改回去，对应的新测试都会失败。
6. 运行时行为：
   - `docker compose config` 会把 `A=abc # inline` 读成 `abc`；
   - mysql 从标准输入读 SQL 时，不带 `-N` 会多输出一行列名；
   - 备份快照在查询被拒绝时会报错退出。

## 三、推送前核对发现、已经修掉的问题

| 编号 | 级别 | 问题 | 处理 |
|---|---|---|---|
| opus-R6-1 | 阻塞 | `ci.yml:482` 给 `source` 表的 `id` 列授权，但这张表的主键是 `source_id`，推上去 CI 必然失败 | `2393c64` 改成 `source_id`，预跑通过 |
| opus-R6-2 | P3 | `env_file.py` 接受「空白后跟 `#`」的值，而 Compose 会把它当成行内注释去掉，两边读到的值不一样 | `2393c64` 改为拒绝，并加了用例 |
| opus-R6-3 | P3 | `handle_failed_candidate` 在删除和改名之前，没有检查目录是否在 `releases/` 里面 | `2393c64` 加了检查和用例 |
| opus-R6-4 | P3 | 直连核对模式还允许 `--replay-sql`，会往已有的库里执行任意 SQL | `2393c64` 改为禁止 |
| opus-R6-5 | 文档 | 新的严格语法会拒绝 VPS 上不合规的 env 文件 | `2393c64` 在 LLD 和交付文档里加了一步：更新 VPS 上的脚本之前，先用 `env_file.py check` 预检 |
| opus-R6-6 | P1 | `2393c64` 合并重放分支时，把重放后校验查询的 `-N -B` 弄丢了。从此只要用 `--replay-sql`，演练就必定失败 | `608c798` 恢复了这两个参数，并加了静态断言；去掉 `-N` 以后断言会报错 |

## 四、新问题

没有阻塞合并的新问题。有两点要在第二阶段留意：
- 恢复演练的容器模式和重放路径还没有在 CI 里真跑，现在只有静态断言保护。第一次在 VPS 上做恢复演练时要完整跑一遍。
- 更新 VPS 上的脚本之前，要按 `opus-R6-5` 的步骤先预检现有的 env 文件。

## 五、接下来的流程

1. 作者把 `cr5-neon` 快进推送到 `feat/staging-deployment-neon`，不强推，然后看 GitHub 上的 CI。
2. 审阅方二对新 HEAD 做第三次复查。
3. 两边最新的结论都是批准、CI 全绿以后，由作者合并。
4. 这份复查和审阅方二的下一份复查，在合并前用一条只改文档的提交放进仓库。

— Claude（-opus），审阅方一（第五次复查）
