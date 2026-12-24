审阅结论：需修改（CR）

| 项目 | 内容 |
|---|---|
| 审阅者 | ChatGPT（`-astra`），审阅方二，后端和算法负责人 |
| 复查基线 | `0c4466b` |
| 新 HEAD | `608c798`，已核对本地 Git 历史，共 7 条提交 |
| 审阅方式 | 对照第二次复查原文、审阅方一补充说明及作者处理记录，检查本轮代码、CI、相关 Java 实现与部署文档。7 个 Shell 脚本逐文件 `bash -n` 通过，相关代码 `git diff --check` 通过。使用临时目录和假数据测试了三个新增 Python 模块，临时目录已清理。未连接远程主机，未运行部署、数据库、容器或全栈测试，未读取真实 `.env`。 |
| 总体结论 | 账本 SQL、备份配置优先级、快照查询失败传播、直接列权限与 role 核验、精确请求体边界等修复成立。仍有发布状态恢复、部署前备份保障和直连只读边界方面的 P1，暂不批准。 |

## 一、上一轮意见逐条核实

以下行号均对应 `608c798`。表中“已解决”表示原意见指出的具体问题已关闭，本轮发现的其他问题单列在第二节。

| 编号 | 核实结果 | 依据 |
|---|---|---|
| astra-R3-P1-1 | 已解决 | `scripts/backup/restore-drill.sh:289–300` 已使用 `a.id = rec.request_id` 和 `a.id IS NULL`。`.github/workflows/ci.yml:633–739` 直接调用恢复脚本，覆盖空账本、正常记录和孤儿记录。 |
| astra-R3-P1-2 | 已解决 | `scripts/backup/backup-mysql.sh:26–45,153–188` 只提前初始化 trap 状态，在加载文件后才补默认值。`scripts/ops/check-staging-config.py:913–984` 覆盖文件配置、进程覆盖和默认值。 |
| astra-R3-P1-3 | 已解决 | `scripts/backup/backup-mysql.sh:246–275,308–318,379,560–562` 三组 metadata 查询均显式传播失败，并核对 `source_policy` 实际读取条数与 `COUNT(*)`，调用点也检查返回码。 |
| astra-R3-P1-4 | 已解决 | `deploy/staging.sh:400–433`、`deploy/init-db-users.sh:694–734`、`deploy/verify_db_grants.py:174–177,220–272` 已核对直接列权限、动态权限、role edges 和默认 role。临时假数据测试确认额外列权限、role 和默认 role 均被拒绝。 |
| astra-R3-P1-5 | 部分解决 | `deploy/release_manager.py:133–142,159–206` 和 `deploy/staging.sh:513–549` 已将普通晋升失败接入 rollback。临时测试确认普通 `current` 切换失败能够恢复旧链接，但恢复 `previous` 再失败时错误被吞掉，晋升中断也存在运行版本与指针不一致的路径。 |
| astra-R3-P1-6（同 opus-R5-1） | 已解决 | `deploy/release_manager.py:238–277`、`deploy/staging.sh:275–287,520–538` 已区分 rollout 前失败、回滚成功、回滚失败或首次发布失败。后两种未恢复情形保留原目录并写标记，原先立即改名破坏挂载的问题已关闭。独立清理入口仍有新问题。 |
| astra-R3-P2-1 | 已解决 | `scripts/verify-fullstack.sh:117–119,127–128,138–139` 三处改用 `CHECK_SQL` 传递完整 SQL，账号两侧的 SQL 单引号得到保留。`bash -n` 通过。 |
| astra-R3-P2-2 | 已解决 | `deploy/init-db-users.sh:477–517,601–614`、`deploy/verify_db_grants.py:97–126,220–242` 分开处理静态与动态权限，逐项核对 `WITH_GRANT_OPTION`。CI 首次授权后独立断言 `SHOW_ROUTINE:N`，见 `.github/workflows/ci.yml:456–461`。c4 的断言方式另有缺陷。 |
| astra-R3-P2-3 | 已解决 | `deploy/verify_db_grants.py:213–218` 精确比较 `CURRENT_USER()` 与预期 `user@host`，初始化和发布均传入 `%`。`.github/workflows/ci.yml:517–532` 要求出现指定 mismatch 错误，临时假数据测试也确认其他 Host 被拒绝。实际应用来源 Host 的覆盖范围见第二节。 |
| astra-R3-P2-4 | 已解决 | `deploy/init-db-users.sh:251,311–315,334–370` 对全部 `BASE TABLE` 判断非空，不再限于授权清单。`.github/workflows/ci.yml:549–571` 使用仅有离线表的独立库验证两个阶段。 |
| astra-R3-P2-5 | 部分解决 | `scripts/ops/env_file.py:41–101` 已拒绝引号、变量展开、重复 key 和行内注释，允许受限 JSON 数组。临时测试确认这些规则有效，但文件读取会提前转换 CR，`splitlines()` 还接受额外分隔符，仍不能保证全部输入与 Compose 一致。 |
| astra-R3-P2-6 | 已解决 | `scripts/ops/validate_staging_env.py:37–40,49–59,78–108` 已要求末段以 ASCII 字母开头，原来的 `sample.123` 和 `app.1a` 会被拒绝。`deploy/fixtures/staging-origin-hostname-cases.json:11–26` 已增加对应 fixture，部分 fixture 的 Java 分类见第二节。 |
| astra-R3-P2-7 | 已解决 | `scripts/ops/validate_staging_env.py:78–117,138–144,199–230,272–287` 不再把无效 origin、hostname 或整数原值拼入错误消息。`scripts/ops/check-staging-config.py:583–637` 有 canary 断言，临时测试也确认解析错误不含测试值。 |
| astra-R3-P2-8 | 已解决 | `scripts/backup/backup-mysql.sh:494–512,590–618` 在获取 DB 锁后生成时间戳和随机后缀，归档、checksum、manifest 临时文件分别使用 `mktemp`，消除了原先同秒必然共用路径的问题。 |
| astra-R3-P2-9 | 已解决 | `scripts/backup/backup-mysql.sh:523–536,554–562,594–612` 仅在实际业务表数为零时启用空库分支。`scripts/ops/health-monitor.sh:199–208` 已对 `empty_db_mode=true` 发出独立告警。 |
| astra-R3-P2-10 | 已解决 | `scripts/backup/restore-drill.sh:387–451,459–509` 对原先可缺失的 snapshot 标记、digest、active release 等字段实施 v2 必填及条件核验。`.github/workflows/ci.yml:704–721` 有截断 manifest 负向用例。其他字段及验证等级仍有新问题。 |
| astra-R3-P2-11 | 已解决 | `scripts/backup/backup-mysql.sh:248–265,284–305`、`scripts/backup/restore-drill.sh:307–336,369–370,580–594` 使用独立 NULL 标志并输出 JSON `null`。CI Case 1、2 分别断言 `None` 和字符串 `"NONE"`。 |
| astra-R3-P2-12 | 部分解决 | `deploy/staging.sh:170–218,336–367` 已统一读取配置并在迁移前检查 `SELECT DATABASE()`，重复 key 会被拒绝。但该查询是 MySQL 容器内的另一条连接，没有核对迁移容器实际使用的 `DB_PORT`，见第二节。 |
| astra-R3-P3-1 | 已解决 | `.github/workflows/ci.yml:111–113,788–793` 两处均逐文件执行 `bash -n`。本次也逐个检查了本轮涉及的 7 个 Shell 文件，全部通过。 |
| astra-R3-P3-2 | 已解决 | `scripts/ops/check-staging-config.py:243–249,286–319` 已通过负向前瞻排除 `RENAME COLUMN`、`RENAME INDEX`、`RENAME KEY`，并保留整表重命名和 DDL 顺序 fixture。 |
| astra-R3-P3-3 | 已解决 | `deploy/init-db-users.sh:750–779,797–799,868–872` 仅登记本次成功创建的探测库，清理失败会告警并非零退出。`.github/workflows/ci.yml:575–591` 增加失败注入和残留检查。 |
| astra-R3-P3-4 | 已解决 | `.github/workflows/ci.yml:435–446,454,468,510,542` 每个账号的 `SHOW GRANTS` 均检查退出码和非空结果，排序及各调用点也显式传播失败。 |
| astra-R2-P1-3 | 部分解决 | `deploy/release_manager.py:185–206`、`deploy/staging.sh:533–551` 正常晋升失败可以回滚，但尚未覆盖链接恢复再次失败以及切换完成后进程异常退出的情形。 |
| astra-R2-P1-7 | 已解决 | `scripts/backup/backup-mysql.sh:248–275,308–318,560–562` 已关闭 command substitution 吞掉查询失败的路径，前后两次快照均要求成功且行数相符。 |
| astra-R2-P2-2 | 部分解决 | `deploy/verify_db_grants.py:88–179,213–272` 已覆盖两种视角下的直接权限集合、动态权限和显式 role。`deploy/staging.sh:386–413` 仍仅在 MySQL 容器内用 loopback 验证身份，无法排除实际 API 来源命中另一个同名账号。 |
| astra-R2-P2-6 | 部分解决 | `scripts/backup/restore-drill.sh:289–345,397–451,471–538` 已修复账本关联，并核验发布详情及策略 digest。v2 的 `database` 仍只检查存在性，直连模式也可在未验证归档时报告 `full`。 |
| astra-R2-P2-7 | 部分解决 | `scripts/ops/validate_staging_env.py:44–59,78–117,130–248` 已补 hostname 和错误脱敏。`scripts/ops/env_file.py:53,94–101` 的物理换行处理仍会造成解析差异。 |
| astra-R2-P2-11 | 已解决 | `scripts/fullstack-e2e.py:470–475,490–523,642–668` 先 UTF-8 编码再按字节差额补 ASCII 空格，并断言最终长度；`:52–60,70–75,99–105` 直接发送 `raw_bytes`。四条分别为 32,768 B 接受、32,769 B Java 拒绝、40,960 B 到达 Java、40,961 B Nginx 拒绝。独立 dispatch 计数延期理由仍可接受，实际全栈运行结果待联调补证。 |
| astra-R2-P3-1 | 已解决 | `deploy/sql/flyway-latest-version.sql:1` 是默认执行查询；`deploy/init-db-users.sh:229,261`、`deploy/staging.sh:315–320,366–367`、`scripts/backup/backup-mysql.sh:205,248`、`scripts/backup/restore-drill.sh:78,269` 和 `.github/workflows/ci.yml:327–362` 均读取该文件。直连模式允许覆盖 SQL 文件的问题另列。 |
| astra-P1-3 | 部分解决 | `deploy/staging.sh:269–287,489–551` 和 `deploy/release_manager.py:159–206` 已建立统一的正常失败处理路径，但中断情况下尚不能保证运行版本与 `current` 一致。 |
| astra-P1-7 | 部分解决 | `deploy/init-db-users.sh:558–621,694–734` 已实现先补授权，再依次处理默认 role、role 边、列、表、库及全局权限。实际 API 来源身份和额外授权能力仍需进一步核实。 |
| astra-P1-11 | 部分解决 | `deploy/staging.sh:170–184,289–293` 已在迁移前调用共享解析器和认证配置校验器，但额外行分隔符仍可使预检得到与 Compose 不同的配置。活体认证冒烟继续归 Phase 2。 |
| astra-P1-16 | 部分解决 | `scripts/backup/restore-drill.sh:145–197,289–345,397–538,541–559` 已修复 V12 账本 SQL 和 replay 校验，v2 关键业务字段核验成立。直连模式的只读约束、验证等级及部分 manifest 字段仍需完善。 |

## 二、本轮发现的新问题

### P1

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P1** | `deploy/staging.sh:278–287,489–549`、`deploy/release_manager.py:188–206,255–257` | 晋升子进程的退出状态与 `current` 的实际切换结果没有对账，存在运行旧版、`current` 却指向新版的路径。 | `os.replace` 已成功切换 `current`，随后 Python 在正常退出前被中断。Shell 将非零退出视为晋升失败并回滚旧版；EXIT trap 又因候选目录已受 `current` 保护而保持不动。临时测试在替换后注入中断，确认 `current` 指向候选版，失败处理返回 `protected_untouched`。 | 在决定 rollback 前重新解析并核对 `current`，明确晋升的提交点。已完成切换时按已晋升状态处理，或先可靠恢复两个链接再回滚容器。补充替换完成后异常退出的测试。 |
| **P1** | `deploy/staging.sh:275–287,489–510,533–549` | Shell 自身在 rollout 期间收到终止信号时，EXIT trap 只处理目录，没有执行运行版本恢复。 | 新 `api`、`ai`、`web` 已部分或全部替换，尚未完成冒烟或晋升时，部署进程被取消。此时 `ROLLOUT_STARTED=true`、`PROMOTED=false`，trap 会保留并标记候选目录，但 `do_rollback` 没有被调用，运行版本与旧 `current` 可以长期不一致。 | 为可捕获的 `TERM`、`INT` 等信号设置统一失败处理，避免重复 rollback，并在下次部署前检查未完成发布状态。对无法捕获的中断提供可恢复的持久化状态。 |
| **P1** | `deploy/staging.sh:323–345`、`scripts/backup/backup-mysql.sh:192–202,208–225,376–389` | 新增备份测试开关能够让部署前备份以成功状态提前结束，随后部署仍继续迁移。 | 部署进程继承 `BACKUP_TEST_PRINT_EFFECTIVE_CONFIG=true` 时，备份脚本打印配置后直接返回 0，未执行任何加密归档。直连快照测试模式也有成功提前退出路径。`staging.sh` 仅依据脚本退出码决定是否继续。 | 部署入口明确拒绝所有备份测试模式，生产备份与测试入口分离。迁移前核对本次 `pre` 备份产生的归档、checksum、manifest 及目标库，不能仅凭退出码放行。 |
| **P1** | `scripts/backup/restore-drill.sh:18,77–79,85–104,257–269,543–554` | 直连模式虽然禁止 replay 参数，但仍允许通过 `FLYWAY_VERSION_SQL_FILE` 指定其他 SQL 文件，随后将文件内容交给现有数据库连接执行。 | 直连核验进程设置了该覆盖变量时，实际执行内容不再由仓库的固定查询决定，默认直连账号又是 root。禁止两个 replay 参数无法保证该模式只读。 | 直连模式固定使用仓库内规范查询，拒绝 SQL 文件覆盖，并使用仅有必要读取权限的专用账号。CI 增加覆盖变量必须被拒绝的负向用例。 |
| **P1** | `deploy/staging.sh:386–413`、`deploy/init-db-users.sh:658–675,694–712`、`deploy/compose.staging.yaml:24–26,79–94` | 精确 `CURRENT_USER()` 核验覆盖了检查连接，仍未覆盖实际应用连接来源。 | MySQL 中同时存在受管的 `%` 账号和只匹配 API 所在网络来源的同名具体 Host 账号。容器内 loopback 检查命中 `%`，root 查询也只筛选 `%`，两者都能通过；实际 API 连接会优先匹配更具体的账号，其权限或认证配置可能完全不同。CI c5 只验证当前测试客户端来源。 | 对受管用户名从 root 视角枚举全部 Host，明确拒绝未经批准的同名具体 Host 账号，或从与应用相同的连接来源核验实际身份及权限。增加只影响应用来源的同名账号 fixture。 |

### P2

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P2** | `deploy/release_manager.py:185–206` | 晋升失败后恢复 `previous` 的异常被 `except Exception: pass` 吞掉，无法保证两个链接恢复原样。 | 原始 `previous=A`、`current=B`，晋升先把 `previous` 改为 B，切 `current` 失败，恢复 `previous` 又失败。临时故障注入实测两个链接最终都指向 B，调用者只收到第一次错误。 | 保留并报告原始异常和恢复异常，恢复后复核两个链接。恢复不完整时明确记录需要人工修复的状态，禁止将对应目录按正常 retention 处理。 |
| **P2** | `deploy/release_manager.py:221–235,270–277,298–355,381–383` | 独立 `prune` 只保护最后一次未恢复失败目录，不能保证保护所有仍可能被挂载的原位失败目录。 | 已有健康 `current`，第一次失败后 web 仍挂载第一个候选目录，后续两次失败都发生在 web 替换以前。保护指针被后两次覆盖。临时测试连续三次原位失败后调用默认 `prune`，最早目录被列入 `removed_failed` 并实际删除。当前 `staging.sh` 成功晋升后的自动清理不触发这个前提，但独立 CLI 允许直接调用。 | 未确认新 web 已成功接管前，保护所有原位失败目录。将已确认可清理的失败记录与未恢复记录分开管理，增加连续失败且尚无成功晋升的测试。 |
| **P2** | `deploy/release_manager.py:312–318,323–355` | 清除未恢复保护指针时只比较传入路径是否等于 `current`，没有验证它是发生失败之后的新晋升。 | 旧 `current` 仍然存在，独立调用 `prune --promoted-release` 并传入这个旧版本，路径比较仍成立，未恢复保护指针会被删除。 | 记录最后一次成功晋升的 generation 或发布事务标识，仅允许本次真实完成的晋升清除对应保护记录。 |
| **P2** | `scripts/ops/env_file.py:47–55,94–101` | `Path.read_text()` 的 universal newline 转换先于 CR 检查，`splitlines()` 又接受 LF 之外的多种行分隔符。 | 临时文件分别使用 CRLF、单独 CR、垂直制表符和 Unicode `U+2028` 分隔两项配置，四种情况均被解析为两个合法 key。Compose 按物理行处理时，额外分隔符可能仍属于前一个值。现有文本级测试不能覆盖该文件读取行为。 | 使用 `read_bytes().decode("utf-8")` 或禁用 newline 转换，明确只按 LF 拆行，拒绝其余控制字符和 Unicode 行分隔符。增加经过 `parse_strict_env_file()` 的文件级 fixture。 |
| **P2** | `scripts/ops/env_file.py:72–90`、`deploy/init-db-users.sh:136–138,226–228,376–397` | 严格解析器允许反斜杠，但账号初始化只转义 SQL 单引号，未保持密码在 MySQL 字符串字面量中的原始字节。 | 既有受管数据库密码包含反斜杠转义序列时，解析器和 `MYSQL_PWD` 保留原值，默认 MySQL 字符串解析却会处理转义。`ALTER USER` 可以先修改账号密码，后面的连接验权才失败。bootstrap 默认生成的随机值不含此字符。 | 在任何账号修改之前限制受管数据库密码的允许字符，或使用能够完整保持字节值的 SQL 参数处理方式，并增加既有密码含反斜杠的回归测试。 |
| **P2** | `deploy/staging.sh:194–202,336–345`、`deploy/compose.staging.yaml:65–68`、`SchemaMigration.java:10–19` | 新增 `SELECT DATABASE()` 没有验证 Flyway 实际连接的完整目标。 | `migration.env` 允许设置 `DB_PORT`，Compose 仅固定 `DB_HOST`。Java 读取该端口，预检却在 MySQL 容器内使用默认端口连接。指定不同端口时预检可以通过，实际迁移连接随后失败，或连接到该端口上的其他实例。 | 固定迁移及 API 的数据库端口，或显式校验端口与实际目标，并在执行 Flyway 的同一连接配置上核对数据库身份。 |
| **P2** | `scripts/backup/backup-mysql.sh:153–188,409,479,505–512`、`scripts/ops/health-monitor.sh:24,121–136,177` | 备份脚本恢复了自定义 `BACKUP_DIR` 的优先级，巡检脚本却没有从 `backup.env` 读取该目录。 | 只在 `backup.env` 指定自定义目录，cron 未额外导出 `BACKUP_DIR` 时，备份成功写入新目录，巡检继续检查默认目录，可能误报缺失或继续读取旧成功记录。 | 两个脚本共享相同的配置加载与优先级逻辑，增加仅通过 `backup.env` 设置自定义目录的备份和巡检联动测试。 |
| **P2** | `scripts/backup/backup-mysql.sh:153–188,409,479,508–512` | `BACKUP_DIR` 接受相对路径，但切换工作目录后又重复使用该相对路径。 | 文件配置为相对目录时，先创建并进入该目录，随后 `mktemp` 再以该目录为前缀，实际访问重复嵌套的路径。若嵌套目录不存在，备份直接失败。 | 要求 `BACKUP_DIR` 为绝对路径，或在 `cd` 前将其规范化为绝对路径，对其他文件路径采用相同规则。 |
| **P2** | `scripts/backup/restore-drill.sh:130–143,375–418,453–469,533–538,581–589` | 直连模式从同一份 manifest 读取归档名和 hash，再拿它们与自身比较，最后能够输出 `verification_level="full"`。 | 传入一份业务数据匹配但 `sha256` 内容无效的 v2 manifest，直连模式没有真实归档参与校验，仍可获得 `full` 和 `meta_verified=true`。CI Case 1、2 还明确要求该等级。 | 为直连数据库核验使用独立的验证等级，明确区分业务数据对账与完整归档恢复。即便不验证归档内容，也应校验归档名、hash 的类型与格式。 |
| **P2** | `scripts/backup/restore-drill.sh:397–451,471–538` | v2 的 `database` 字段只要求存在，没有检查类型、非空性和来源库身份。 | 将正常 manifest 的 `database` 改为 `null`、数组或其他库名，保留其他数据及 hash，在现有比较逻辑中没有任何分支拒绝该修改，仍可报告 `full`。 | 验证来源库名类型和格式。直连模式与目标库核对，隔离恢复模式允许恢复库改名，但应提供独立的预期来源库参数并核对。 |
| **P2** | `scripts/backup/restore-drill.sh:130–143,154–158,349–358,464–469,581–589` | `--require-consistent-snapshot` 只有进入 manifest 比较后才生效，缺少 manifest 的模式可以绕过该要求。 | 直连核验不传 `--meta-file`，或隔离恢复同时使用 `--allow-legacy-no-meta` 且归档确实没有 manifest，再指定 `--require-consistent-snapshot`，脚本仍能结束为 `PASS`，同时报告 `catalog_snapshot_consistent=false`。 | 在参数及 manifest 就绪阶段拒绝无法证明一致性的组合，最终输出成功前再次检查强制一致性要求。 |
| **P2** | `.github/workflows/ci.yml:462–464,489–508`、`deploy/db-app-grants.json:22–26` | c3、c4 的多处 `test ... && test ...` 会让第一项失败绕过 `set -e`，c4 的表级授权计数还与 MySQL 的表级 `GRANT OPTION` 语义不符。 | `users` 已有 `SELECT`、`INSERT`、`UPDATE` 三个权限。表级 `WITH GRANT OPTION` 会使该表的多项权限可转授，`:504` 却要求计数恰好为 1。第一项失败后 Bash 跳过第二项并继续执行后续命令，因此 CI 仍可通过，且可能根本没有检查 backup 的初始漂移。 | 每项断言独立成行，或使用统一的 `if ...; then exit 1; fi`。按目标表及权限明确检查 `IS_GRANTABLE`，同时独立断言动态权限的 `Y → N`。 |
| **P2** | `.github/workflows/ci.yml:382–393,575–590` | 本轮新增的 CI 探测库清理根据宽泛 `LIKE` 模式执行 `DROP DATABASE`，没有限定为本次测试实际创建的库。 | SQL `LIKE 'large_lunch_ci'` 中两个 `_` 都是单字符通配符。临时 MySQL 实例中只要存在其他符合模式的 schema，清理循环就会将其删除，即使该 schema 与探测过程无关。 | 记录测试执行前后的 schema 差集，仅清理本次创建且符合精确候选集合的探测库。不要用宽泛的 `LIKE` 结果直接决定删除范围。 |
| **P2** | `docs/05-delivery/backend-delivery.md:86–89`、`docs/staging-deployment/lld-neon.md:46–47`、`scripts/backup/backup-mysql.sh:21–24,109–110` | 既有主机升级顺序缺少新 helper 的独立准备步骤，以及脚本更新期间的定时任务切换保障。 | 旧检出没有新增的 `env_file.py`，不能直接按步骤 2a 在更新前运行它。若先覆盖运行中的脚本，再逐个补齐 `env_file.py`、共享 SQL 等依赖，期间触发的备份任务会因缺少文件退出。 | 先在独立候选检出中准备同一 SHA 的完整脚本与 helper，从候选检出运行既有配置预检，再一次性切换 cron 和部署入口。写明切换失败时如何保留旧入口。 |
| **P2** | `docs/05-delivery/backend-delivery.md:87–89,115`、`deploy/bootstrap-vps.sh:251–275,432–445`、`scripts/backup/backup-mysql.sh:432–451,514–517` | 升级手册允许在专用数据库账号真正可用之前启用依赖该账号的新版备份任务。 | 步骤 2b 创建 `backup-db.env`，步骤 2c 才经 Owner 批准创建和授权账号。若二者之间跨过定时备份时间，新脚本会优先使用尚不存在或尚未授权的 dedicated user，备份失败。 | 明确将脚本准备、配置补齐、Owner 批准后的权限初始化、一次成功的专用账号备份与巡检验证、cron 切换按顺序执行。保留旧备份能力直到新链路验证成功。 |

### P3

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P3** | `deploy/fixtures/staging-origin-hostname-cases.json:20–23,64–67,109–134`、`scripts/ops/check-staging-config.py:553–581`、`AuthSettings.java:43–51,88–103` | fixture 将部分 Python 额外限制归为 Java 与 Python 共同拒绝，当前 CI 又只调用 Python。 | Java `URI` 的端口解析不负责限制 TCP 端口上限，`AuthSettings` 也未检查该上限；其 Turnstile hostname 列表没有逐个通过 `URI.getHost()` 校验。现有 fixture 的共同拒绝分类无法由 Java 实现支持。 | 将端口上限、额外 DNS 约束及 Turnstile 列表格式收紧归入 Python 专属规则。后续让 Java 测试消费真正共享的 fixture。 |
| **P3** | `.github/workflows/ci.yml:564–570` | 离线表 `auto` 负向用例只要求非零退出，未断言拒绝原因和权限未改变。 | 连接、认证、配置解析或脚本执行异常均可让该测试通过，即使真正的 readiness 拒绝逻辑已经失效。 | 增加稳定的 `auto` 拒绝标记，断言指定原因，并比较调用前后四个账号的授权快照。 |
| **P3** | `.github/workflows/ci.yml:723–739`、`scripts/backup/restore-drill.sh:296–299` | Case 3 的 `grep -q "recon=1"` 不是精确字段匹配。 | 输出包含 `neg_recon=1` 或 `recon=10` 时也可匹配成功，不能严格证明指定孤儿计数为 1。 | 按字段边界匹配完整的 `recon=1`，同时断言其他五类完整性计数为零。 |
| **P3** | `deploy/release_manager.py:285–295,345–355` | 清理使用 `shutil.rmtree(..., ignore_errors=True)`，随后无条件把目录记入已删除列表。 | 目录内存在无权删除的文件或文件系统删除失败时，实际目录仍存在，但返回结果显示已经清理，调用者也不会收到失败信息。 | 捕获并报告实际删除异常，仅在确认目录已消失后记录删除成功。 |
| **P3** | `deploy/init-db-users.sh:73–80`、`scripts/backup/backup-mysql.sh:395–404`、`scripts/ops/health-monitor.sh:14–21` | 三个辅助脚本选择 `current` 时只检查 Compose 文件和 `.failed-release`，没有验证目录名及链接目标范围。 | 旧版本产生的 `failed-rel-*` 目录可能没有 `.failed-release`。若 `current` 错误指向该目录，三个脚本仍会使用它，与 `release_manager.py` 的拒绝规则不同。 | 共享同一套 release 目标验证逻辑。仅在 `current` 确实不存在时使用明确的旧版 fallback，遇到无效指针应报错。 |

## 三、重点交叉核对结论

| 核对项 | 复查结论 |
|---|---|
| 发布目录生命周期 | `ROLLOUT_STARTED=false` 时删除未受保护的候选目录；已开始 rollout 且 `ROLLBACK_SUCCEEDED=true` 时才改名；其余失败原位标记。`current`、`previous` 和最后一次未恢复失败指针受保护。`prune_releases` 默认保留最近 3 个正常目录及 2 个失败目录，受保护目录可额外保留。独立清理和中断恢复仍需修正。 |
| 权限撤销顺序 | `deploy/init-db-users.sh:558–621` 先输出全部缺失授权，再按默认 role、role 边、列、表、库、动态全局、静态全局权限的顺序撤销。对预期存在但可转授的动态权限执行 `REVOKE` 后重新 `GRANT`。此次未发现原先直接列权限遗漏或先撤空应用权限的问题。 |
| bootstrap 生成值 | `deploy/bootstrap-vps.sh:87–96,208–216,218–324,400–410` 默认随机凭证使用去除 padding 的 URL-safe Base64，固定 key、空值、默认目录及默认备份模式符合新增解析规则。未读取真实配置或 profile `.env` 文件。 |
| 精确请求体边界 | `RequestTraceFilter.java:29–41` 读取最多 32,769 B，并以 `> 32768` 判断。`deploy/nginx.conf:114–116` 和 `deploy/nginx.local.conf:114–116` 使用 `40k`。新增四条测试的字节长度、发送路径与分层错误消息相符。额外空候选轮次会推进 conversation version，`AdmissionLedger.java:158–176,203–206` 与 E2E 后续使用版本 3 一致。 |
| 恢复演练与 replay | `scripts/backup/restore-drill.sh:90–98,541–559` 已拒绝直连 replay 两个参数，隔离重放的校验查询恢复了 `-N -B`。`scripts/ops/check-staging-config.py:488–514` 的静态检查能约束 `-N`，但没有同时约束 `-B`。 |
| CI 覆盖边界 | c1、c2、c5 对应的授权漂移、列权限、Host mismatch 检查成立。c3、c4 存在 Bash 条件链误通过。Case 1、2、2b、3 确实执行了同一份恢复 SQL 和 manifest 比较代码，但直连模式没有覆盖实际解密、归档内容、隔离容器导入和 replay。 |

**合并前至少需要关闭第二节全部 P1，并补充对应的失败路径回归测试。** 按协作流程 §6.3，本单涉及数据、权限和发布流程，修改后需要两个审阅位再次复查。

— ChatGPT（Codex，-astra），审阅方二（第三次复查）