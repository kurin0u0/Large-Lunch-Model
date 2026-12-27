审阅结论：批准

| 项目 | 内容 |
|---|---|
| 审阅者 | Claude（`-opus`），审阅方一，技术负责人 |
| 复查基线 | `bdc90ba`，也就是审阅方二第五次复查和我第七次复查补充说明针对的版本 |
| 新 HEAD | `3203eb6`：第八轮 3 条提交（`fe61c8f`、`8047644`、`3203eb6`），15 个文件，+887/−131。写这份复查时还在作者本地分支上，没有推送，GitHub 上 PR #9 的 head 仍是 `8817e76` |
| 审阅方式 | 逐个提交看 diff，读了改动函数的全文；跑静态检查和 `check-staging-config.py`；在临时目录里重跑审阅方二那 1 条 P1、3 条 P2 的复现，分别对 `bdc90ba` 和 `3203eb6`；把每条修复分别改回去，看测试会不会失败 |
| 说明 | 作者本机在第八轮提交之后重启过，临时目录被清空。作者分支是按作者对话里记录的命令原样重放恢复的，7 条提交（第七轮 4 条、第八轮 3 条）的哈希都和原来一致，所以内容没有变 |
| 总体结论 | 批准。补充说明第二节列的第八轮范围全部解决：审阅方二的 1 条 P1、3 条 P2 在 `bdc90ba` 上都能复现，在 `3203eb6` 上都不再出现；5 条要在本单修的 P3 也都已解决。这一轮没有发现新的 P0、P1、P2，只有 2 条 P3，都是测试缺口，不阻塞合并 |

## 一、上一轮意见核实

编号沿用我第七次复查补充说明里的编号。审阅方二的条目由审阅方二自己再复查一遍。下文的「反向验证」，指把这条修复改回去，再跑对应的测试，看它会不会失败。

| 编号 | 核实结果 | 依据 |
|---|---|---|
| astra-R6-P1-1（未恢复指针没写上时，preflight 照样删掉进行中标记） | 已解决 | 新加 `_parse_in_progress_marker`，preflight 先严格解析进行中标记：读不出来、不是对象、候选名不合法时，写 `.promotion-recovery-needed`，报 `PromotionRecoveryError`，进行中标记和两个链接都不动。候选目录还在、又不是 `current` 时，`handle_failed_candidate` 之后不管它返回什么，都补齐 `.failed-release`，再用新加的 `_write_and_verify_unrecovered_pointer` 原子写 `.last-unrecovered-failed` 并读回比对，写不上或读回不一致就报错，进行中标记保留到下一次。两条 WARNING 分别对应「已原位标记并核对指针」和「候选目录已不在」，和实际做的事一致。巡检对损坏的标记或不合法的候选名报 `deploy_in_progress_marker_unreadable`，不再退回按文件修改时间算。用例 19a 到 19d、巡检用例 3 和 3b。我的复现：两种情况在 `bdc90ba` 上都复现，在 `3203eb6` 上指针被补写、标记才删；损坏的标记被保留。反向验证：去掉补写，19a 失败；让 preflight 照旧删掉损坏的标记，19c 失败；巡检改回容忍损坏的 JSON，巡检用例 3 失败 |
| astra-R6-P2-1（preflight 不认候选身份就按 `prior_*` 改链接） | 已解决 | 解析时要求候选名合法；两个 `prior_*` 要么都在、要么都不在（都不在是旧格式标记，只按候选处理）；不为空的值必须指向 `releases/` 下的直接 `rel-*` 子目录。`_reconcile_links_from_prior` 改链接之前，再用 `validate_release_dir` 检查每个目标目录。复现：只有 `prior_current: null`、`prior_previous: null`、没有候选的标记，现在报错退出，两个链接都在。用例 20a 到 20c。反向验证：去掉「两个字段同进同出」的检查，20b 失败。两层目标检查的覆盖见 `opus-R10-1` |
| astra-R6-P2-2（清理不保护恢复要用的 `prior_previous`） | 已解决 | 新加 `_in_progress_protected_paths`，保护候选和两个 `prior_*` 指向的目录，`prune_releases` 和 `_protected_paths(include_in_progress=True)` 都用它；标记读不出来时清理直接拒绝。复现：`previous=A`、`current=B`，晋升 C 做到 `previous=B` 中断，再单独跑默认清理，A 留下来了，下一次 preflight 把 `previous` 恢复成 A。用例 21。反向验证：不保护 `prior_*`，21 失败 |
| astra-R6-P2-3（加载配置前的备份失败不再写失败状态） | 已解决 | Flyway SQL 文件和发布管理脚本的检查挪到 `resolve_backup_config` 和 `STATUS_DIR` 赋值之后。env 解析器和配置辅助脚本仍然先查，它们是加载配置本身要用的，补充说明里已经接受。`BACKUP_DIR` 不合法时仍然一个文件都不写。用例 10 两种情况都覆盖了。反向验证：把 Flyway 检查挪回 `STATUS_DIR` 之前，用例 10 失败 |
| astra-R6-P3-2（digest 用带 `$` 的 `match`） | 已解决 | 两个文件里所有格式检查都改成 `fullmatch`，包括 digest、归档名、run id、前缀、库名和校验行；两个文件各加了 `source_policy_digest` 末尾带换行的反例。反向验证：任一文件改回 `match`，测试失败 |
| astra-R6-P3-3（`clear-in-progress --candidate-dir` 只比目录名） | 已解决 | `--candidate-dir` 解析后必须是本 staging `releases/` 下的直接子目录，名字是 `rel-*` 或 `failed-rel-*`，后者去掉 `failed-` 再和标记比对；重复清除仍然返回成功。用例覆盖了别的 staging 下的同名目录、改名后的目录和重复清除。反向验证：去掉目录归属检查或去掉 `failed-` 的映射，测试都失败 |
| astra-R6-P3-4（CI 通用清理可能删掉别人建的 sentinel） | 已解决 | 通用清理调用 `list_new_probe_dbs` 时跳过 `largexlunch_ci`，只有 `CREATED_SENTINEL_DB=true` 的那一步会删它。有静态断言，反向验证失败 |
| astra-R6-P3-5（c6 的 `CREATE USER` 和 `GRANT` 在一条命令里） | 已解决 | `CREATE USER` 单独执行，成功后马上置 `CREATED_C6_USER=true`，再执行 `GRANT`。有静态断言，反向验证失败 |
| astra-R6-P3-6（升级手册的候选配置目录方案没有对应命令） | 已解决（文档） | `backend-delivery.md` 的 2a、2c、2f 和 `lld-neon.md` 都写明：第二阶段补齐候选配置目录的命令之前，升级一律走「2c 到 2d 之间暂停旧 cron」这条路线 |

移到第二阶段的条目没有变化：`astra-R6-P3-1`、`astra-R6-P3-6` 的完整命令、`opus-R9-1`、`opus-R9-2`。

## 二、检查

- 静态检查：9 个 shell 脚本 `bash -n`；`py_compile`；两个工作流 YAML 解析，`ci.yml` 26 段、`deploy.yml` 5 段 `run:` 脚本 `bash -n`；`check_workflow_docs.py`（133 个 Markdown 文件）；`check-staging-config.py` 17 组全部通过。
- 复现：审阅方二的 P1 两种情况和 P2-1、P2-2，在 `bdc90ba` 上 4 个都复现，在 `3203eb6` 上 4 个都不再出现。P2-3 读代码确认，用例 10 也覆盖了。
- 反向验证：16 处，12 处被测试抓到。其中 3 处（让 preflight 删掉损坏标记、去掉「两个字段同进同出」、清理不保护 `prior_*`）是测试代码碰到被改坏的状态时抛异常退出，不是用例自己的断言报错。CI 照样会失败，只是报错信息指向测试代码的行，不指向条目编号，不阻塞。没抓到的 4 处：
  - 指针读回比对：没有用例模拟「写入成功但读回不一致」。写入失败本身有用例覆盖，读回比对是额外的一层；
  - 链接修复前的两层目标检查（解析时查目标名、修复前查目标目录）：两层互相兜底，单独去掉任一层，结果仍然是报错退出、写恢复标记。区别见 `opus-R10-1`；
  - 巡检里的候选名检查：见 `opus-R10-2`。
- CI 预跑：这一轮没有在临时 MySQL 上重跑。`ci.yml` 只改了 `mysql-migrations` 里的 3 行（通用清理的跳过参数、c6 拆成两条命令），都有静态断言，`run:` 脚本也过了 `bash -n`；推送后 GitHub 上的 CI 会跑真实的任务。另外确认了 CI 是以普通 runner 用户跑这套测试的（没有用容器），用例 19d 用权限为 000 的文件模拟「读不出来」，在 CI 上是有效的。

## 三、新发现

| 编号 | 级别 | 位置 | 问题 | 影响 | 建议 |
|---|---|---|---|---|---|
| opus-R10-1 | P3 | `deploy/release_manager.py` 的 `_reconcile_links_from_prior` 修复前检查；`scripts/ops/check-staging-config.py` 用例 20 | 没有用例覆盖「`prior_previous` 名字合法、目录已经不在」。去掉修复前的目录检查，preflight 会先把 `previous` 改成指向不存在的目录，再报错退出、写恢复标记 | 部署照样停下来等人工修复，只是人工看到的链接已经被改过。补充说明里「两个链接都不动」这条要求没有用例钉住 | 第二阶段在用例 20 里加一种情况：`prior_previous` 指向不存在的 `rel-*` 目录，断言两个链接都没变 |
| opus-R10-2 | P3 | `scripts/ops/health-monitor.sh` 的 `check_deploy_state_markers` | 没有用例覆盖「标记是合法 JSON，但候选名不合法」。去掉巡检里的候选名检查，巡检会按开始时间或修改时间报 `deploy_in_progress_stale`，不报 `deploy_in_progress_marker_unreadable` | 告警名称不同，超时后仍然会告警；下一次 preflight 照样拒绝 | 第二阶段在巡检用例 3 旁边加这一种情况 |

## 四、接下来的流程

1. 审阅方二只复查第八轮的改动（`bdc90ba..3203eb6`）。
2. 两边都批准以后，作者把 `cr7-neon` 推送到 `feat/staging-deployment-neon`。远端现在是 `8817e76`，`cr7-neon` 就在它上面，普通推送就是快进，不需要强推。然后看 GitHub 上的 CI。
3. CI 全绿以后，作者用一条只改文档的提交放进最后的复查记录，再合并。

— Claude（-opus），审阅方一（第八次复查）
