审阅结论：需修改（CR）

| 项目 | 内容 |
|---|---|
| 审阅者 | Claude（`-opus`），审阅方一，技术负责人 |
| 针对版本 | `bdc90ba`（第七轮，作者本地分支，尚未推送） |
| 依据 | 审阅方二第五次复查（`staging-deployment-rereview5-astra.md`），结论需修改 |
| 结论 | 撤回我第七次复查的批准，改为需修改。审阅方二的 1 条 P1 和 3 条 P2 我都在临时目录里复现了。按正常运行能不能碰到，我会把它们定为 P2 或 P3，但每条改动都很小，而且都落在上一轮 P1 的同一块恢复逻辑里，所以第八轮一起改，合并前关掉 |

## 一、核实结果

审阅方二这次没有给编号，我按它表格的顺序编：第二节的 P1 是 `astra-R6-P1-1`，第三节 P2 表是 `astra-R6-P2-1` 到 `P2-3`，P3 表是 `astra-R6-P3-1` 到 `P3-6`。

| 编号 | 我怎么核实的 | 按可能性的级别 | 处理 |
|---|---|---|---|
| astra-R6-P1-1（未恢复指针没写上时，preflight 照样删掉进行中标记） | 复现。候选目录里已经有 `.failed-release`、没有 `.last-unrecovered-failed` 时，`_protected_paths` 把这个目录当作受保护，`handle_failed_candidate` 返回 `protected_untouched`，什么都不写。preflight 不看返回值，打印「已经记到 `.last-unrecovered-failed`」，然后删掉 `.deploy-in-progress`。结果两个标记都没了。另一种情况也复现了：进行中标记不是合法 JSON 时，preflight 只打一条 WARNING 就把它删掉 | P2。要先有一次回滚失败，再叠加写指针那一步失败、进程被杀，或者标记损坏；之后下一次部署又在 rollout 前失败，巡检才会完全不报 | 本单修 |
| astra-R6-P2-1（preflight 不认候选身份就按 `prior_*` 改链接） | 复现。标记里只有 `prior_current: null` 和 `prior_previous: null`、没有 `candidate` 时，preflight 把两个正常的链接都删了，返回 `None` | P3。`mark_deploy_in_progress` 原子写入，总会带上候选，只有标记被改坏才会发生 | 本单修 |
| astra-R6-P2-2（清理不保护恢复要用的 `prior_previous`） | 复现。`previous=A`、`current=B`，晋升 C 只做到 `previous=B` 就中断。这时单独跑默认的 `prune`，A 在保留窗口外，被删掉；下一次 preflight 要把 `previous` 恢复成 A，报 `PromotionRecoveryError` | P3。要在中断之后、下一次部署之前，有人手动单独跑清理。结果是部署停下来等人工修复，不会悄悄出错 | 本单修 |
| astra-R6-P2-3（加载配置前的备份失败不再写失败状态） | 读代码确认。第 155 到 204 行这些检查（辅助文件缺失、前缀不合法等）都在 `resolve_backup_config` 之前，失败时 `STATUS_DIR` 还是空的。`8817e76` 会把失败状态写进当时还没校验的目录，这正是上一轮 `astra-R5-P2-9` 要去掉的写入 | P3。完整检出不会发生。发生了也只是推迟到上一次成功备份超龄才发现 | 本单修 |
| astra-R6-P3-1（v1 manifest 缺一致性字段时跳过 catalog 比对） | 同意。输出等级已经标成 `degraded_legacy_manifest` 或 `db_only_legacy_manifest`，不会冒充 `full` | P3 | 第二阶段，见第三节 |
| astra-R6-P3-2（digest 用带 `$` 的 `match`，末尾多一个换行也能过） | 同意 | P3 | 本单修 |
| astra-R6-P3-3（`clear-in-progress --candidate-dir` 只比目录名） | 同意 | P3 | 本单修 |
| astra-R6-P3-4（CI 退出时的通用清理仍可能删掉别人建的 sentinel） | 同意。只在共享实例上并发建库时才会发生 | P3 | 本单修 |
| astra-R6-P3-5（c6 的 `CREATE USER` 和 `GRANT` 在一条命令里） | 同意 | P3 | 本单修 |
| astra-R6-P3-6（升级手册的候选配置目录方案没有对应命令） | 同意 | P3 | 本单只改文档，命令放到第二阶段 |

审阅方二第一节里，`astra-R5-P1-3` 和 `astra-R5-P2-2` 标成「部分解决」，9.3 节的 `astra-R4-P1-2` 和 `astra-P1-3` 也标成「部分解决」。它们分别由上表的 `astra-R6-P1-1` 和 `astra-R6-P2-2` 关闭。

## 二、第八轮要改的

只改下面这些，每条都要有测试，并且把修复改回去时测试会失败。

1. `astra-R6-P1-1`：
   - preflight 处理残留标记时，要看 `handle_failed_candidate` 的返回值。候选已经带 `.failed-release` 时，也要补写 `.last-unrecovered-failed`，原子写入后再读一遍，确认它指向这个候选，然后才能删 `.deploy-in-progress`。写不上就报错退出，保留进行中标记。
   - 进行中标记读不出来、不是对象，或者候选名不合法时，不要删它。preflight 报错退出，等人工检查；巡检照常报 `deploy_in_progress_marker_unreadable`。
   - WARNING 的文字要和实际做了什么一致。
   - 测试：在写 `.failed-release` 和写指针之间注入一次失败，再跑 preflight；损坏的标记；以及连续两次部署、第二次在 rollout 前失败时巡检仍然告警。
2. `astra-R6-P2-1`：改任何链接之前，先完整校验进行中标记，要求候选名合法，两个 `prior_*` 字段都在、都合法。不满足就写恢复标记并报错，两个链接都不动。
3. `astra-R6-P2-2`：清理时的保护集合加上进行中标记里 `prior_current`、`prior_previous` 指向的目录。标记读不出来时，清理直接拒绝。
4. `astra-R6-P2-3`：`backup-mysql.sh` 先解析并校验备份配置、设好 `STATUS_DIR`，再检查其他辅助文件。`BACKUP_DIR` 不合法时仍然一个文件都不写。配置辅助脚本本身缺失时写不了状态，可以接受，巡检用同一个脚本加载配置，会报 `backup_config_invalid`。
5. 四条小改动：
   - `astra-R6-P3-2`：两个文件的 digest 检查都改用 `fullmatch`，加末尾换行的反例；
   - `astra-R6-P3-3`：`--candidate-dir` 必须是本 staging `releases/` 下的直接子目录，名字是 `rel-*` 或回滚后改名的 `failed-rel-*`，同一个候选重复清除仍然返回成功；
   - `astra-R6-P3-4`：通用清理永远跳过 `largexlunch_ci`，只有 `CREATED_SENTINEL_DB=true` 的那一步可以删它；
   - `astra-R6-P3-5`：`CREATE USER` 单独执行，成功后马上置标记，再执行 `GRANT`。
6. `astra-R6-P3-6`：手册写明，第二阶段补齐候选目录的命令之前，升级一律走「2c 到 2d 之间暂停旧 cron」这条路线。

## 三、移到第二阶段

- `astra-R6-P3-1`：v1 备份的恢复演练，缺一致性字段时要不要比对能比对的 catalog 字段，留到第二阶段，和旧格式备份的处理一起定。到时实机上的旧备份会重新做成 v2。
- `astra-R6-P3-6` 的完整命令：放进第二阶段的「既有预发主机升级单」。
- 我在第七次复查里提的 `opus-R9-1`、`opus-R9-2` 也放到第二阶段。

## 四、接下来的流程

1. 作者在 `cr7-neon` 上接着改第八轮，先不推送。
2. 我核对第八轮，审阅方二只复查第八轮的改动。
3. 两边都批准以后，作者把分支推送到 `feat/staging-deployment-neon`（远端还是 `608c798`，用 `--force-with-lease`），看 GitHub 上的 CI。
4. CI 全绿以后，作者用一条只改文档的提交放进最后的复查记录，再合并。

— Claude（-opus），审阅方一（第七次复查补充）
