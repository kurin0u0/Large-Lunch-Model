审阅结论：需修改（CR）

| 项目 | 复查信息 |
|---|---|
| 审阅者 | ChatGPT（Codex，`-astra`），审阅方二，后端与算法负责人 |
| 复查基线 | `a0ce98d` |
| 新 HEAD | `0c4466b`，已核实第三轮 5 条、第四轮 3 条提交，历史线性，detached HEAD，工作区干净 |
| 审阅方式 | 本地只读核对两轮 diff、两份复查原文、处理记录及相关实现。7 个 Shell 文件分别通过 `bash -n`，新增 CI 回归步骤通过 `bash -n`，3 个 Python 文件通过 `py_compile`，12 份相关文档通过 workflow 文档检查。未安装 `shellcheck`、`actionlint`。`check-staging-config.py` 会读取 `.env` 模板，因此只审阅源码。未连接远程主机，未启动 MySQL、容器或执行部署、备份、恢复、E2E。Claude 的 MySQL 实跑结果作为已有验证证据，本次未重复执行。 |
| 总体结论 | **需修改（CR）**。原跨库误删 P0 已解决，第四轮 `-r` 修复正确。但新写的恢复 SQL 引用了不存在的列，标准 V12 恢复演练必然失败。另外，备份配置加载、manifest 查询失败处理、权限精确核验及发布失败处理仍存在 P1 问题。本轮未发现新增 P0。 |

## 一、上一轮意见逐条核实

以下行号均以 `0c4466b` 为准。Java、Flyway 文件使用仓库内唯一文件名定位。

### 1. 上一次复查新增的 29 条问题

| 编号 | 核实结果 | 依据 |
|---|---|---|
| astra-R2-P0-1 | 已解决 | `deploy/init-db-users.sh:628–660` 逐个检查候选库，使用不带 `IF NOT EXISTS` 的创建语句，成功后才登记清理。`.github/workflows/ci.yml:429–435,473–479` 已增加既有碰撞库及哨兵数据保留测试。 |
| astra-R2-P1-1 | 已解决 | `deploy/init-db-users.sh:394–397,504–579` 对四类权限进行差量计算，先输出全部 `GRANT`，再定向 `REVOKE`，中途失败打印实际授权。第四轮加入 `-r`，消除了库名模式反斜杠二次转义问题。其他授权覆盖缺口见第二节。 |
| astra-R2-P1-2 | 已解决 | `deploy/staging.sh:328–364,368–413,513` 在独立候选目录完成配置校验、备份、迁移及验权，进入 rollout 前不修改 `current`，提前失败由 EXIT trap 清理。 |
| astra-R2-P1-3 | 部分解决 | `deploy/staging.sh:119–170,355–364,606–622` 已将配置与 digest 放在同一 release，并分别通过 `os.replace` 切换链接。rollout 成功后、链接晋升失败时仍缺少恢复路径。 |
| astra-R2-P1-4 | 已解决 | `deploy/staging.sh:254–266,517–561,564–585` 强制外部 HTTPS 探活，显式检查 `--force-recreate`、容器状态、重启次数及三条外部路径。`.github/workflows/deploy.yml:100` 已传入探活变量。 |
| astra-R2-P1-5 | 已解决 | `deploy/staging.sh:223–245,383–391` 跨文件核对库名并传入 `EXPECTED_BACKUP_DB_NAME`。`scripts/backup/backup-mysql.sh:241–258,380–386` 再核对配置及实际连接的 `DATABASE()`。 |
| astra-R2-P1-6 | 已解决 | `scripts/backup/backup-mysql.sh:45–103,542–550` 在加载配置前注册 EXIT trap，并分离 scheduled 与 pre 状态。`scripts/ops/health-monitor.sh:117–172` 已检查定时任务状态及 R2 上传结果。 |
| astra-R2-P1-7 | 部分解决 | `scripts/backup/backup-mysql.sh:300–366,404–431,460–488` 和 `restore-drill.sh:80–126` 已默认强制 manifest，但 `source_policy` 查询失败仍可能被 Bash command substitution 吞掉，见第二节。 |
| astra-R2-P1-8 | 已解决 | `scripts/backup/restore-drill.sh:91–126` 直接计算目标密文 SHA-256，校验唯一 checksum 记录、文件名及 manifest 中的 `archive`、`sha256`。`scripts/ops/health-monitor.sh:173–199` 使用相同绑定规则。 |
| astra-R2-P1-9 | 已解决 | `deploy/init-db-users.sh:48,170–210` 默认要求两份专用账号配置。`deploy/bootstrap-vps.sh:250–271,341–348` 补建并核对库名，`docs/05-delivery/backend-delivery.md:86–88` 已明确升级顺序。 |
| astra-R2-P2-1 | 已解决 | `deploy/init-db-users.sh:235–256,296–355` 在修改授权前检查 Flyway 失败记录、最新成功版本、授权表与三条关键种子记录。`post-migrate` 和已初始化库的 `auto` 均使用该判断。 |
| astra-R2-P2-2 | 部分解决 | `deploy/staging.sh:440–510` 已双向比较逐表权限并拒绝额外 schema/global 权限，但遗漏 column grants，且 `CURRENT_USER()` 只比较用户名部分。初始化后的检查也没有覆盖完整有效权限。 |
| astra-R2-P2-3 | 已解决 | `deploy/db-app-grants.json:62–64` 已收紧为 `INSERT`。`AccountStore.java:194–205` 的两处写入符合清单，`deploy/init-db-users.sh:714` 和 `scripts/ops/check-staging-config.py:316–317` 均增加了对应检查。 |
| astra-R2-P2-4 | 已解决 | `deploy/staging.sh:180,387,397–407` 与 `scripts/backup/backup-mysql.sh:193–194,369–377,434–438,514–538` 使用相同的独立 DB 锁，完成 dump 和后置采样后释放，R2 操作另行上锁。 |
| astra-R2-P2-5 | 已解决 | `scripts/backup/backup-mysql.sh:407–431,460–486` 增加前后采样与重试，不一致时明确标记。`restore-drill.sh:283–289` 对这类备份跳过不可靠的目录精确比较，并提供严格开关。双采样仍不等同于共享事务快照。 |
| astra-R2-P2-6 | 部分解决 | `scripts/backup/backup-mysql.sh:305–364` 已增加 active release、当版数量和 `source_policy_digest`。`restore-drill.sh:212–253,290–335` 增加业务核验，但账本关联 SQL 存在确定性错误，且部分新字段仍允许缺失。 |
| astra-R2-P2-7 | 部分解决 | `scripts/ops/validate_staging_env.py:111–231` 已覆盖密钥长度、互异性、旧密钥、TTL、hostname、SMTP 认证等主要规则。对照 `AuthSettings.java:43–112`，仍存在 URI 与 Compose 实际解析值的差异，以及错误信息泄露风险。 |
| astra-R2-P2-8 | 已解决 | `deploy/nginx.conf:23–54,157` 与 `deploy/nginx.local.conf` 同步区分未传、合法及非法非空 ID。结合 `CatalogCacheAdvice.java:50–70` 和 `RequestTraceFilter.java:24–27`，非法非空 ID 会转发安全生成值，保持私有缓存。 |
| astra-R2-P2-9 | 已解决 | `scripts/fullstack-e2e.py:70–130,538–554` 已使用 `HTTPResponse.readline()`，按空行组装 SSE event，分别记录首个 `status` 和 `done` 到达时间，收到终态即停止。 |
| astra-R2-P2-10 | 不改的理由可以接受 | `scripts/fullstack-e2e.py:625–657` 仍允许 `COMPLETED` 与 `CANCELLED`。确定性取消传播验证确实需要 mock barrier、后端观测及全栈时序验证，可以留到后续联调单；本轮不能将其计作取消传播验收通过。 |
| astra-R2-P2-11 | 部分解决 | `scripts/fullstack-e2e.py:470–503,598–623` 已补 `data=null` 和 ISO-8601 解析。独立 dispatch 计数延期可以接受；精确字节边界延期理由不能接受，合法 JSON 可通过尾随空白补齐目标字节数，无需修改 `services/`。 |
| astra-R2-P2-12 | 不改的理由可以接受 | `scripts/fullstack-e2e.py:264–277` 仍只检查 HTTP 200。真实代理信任链和 per-IP 限流桶需要活体联调，允许后续验证。`docs/staging-deployment/ac-neon.md:40–49` 已将真实边缘验收放入 Phase 2。 |
| astra-R2-P2-13 | 已解决 | 两份 Nginx 配置 `57–60,79–82` 使用脱敏访问日志和 `error_log crit`，`scripts/fullstack-e2e.py:447,483,663–687` 扫描完整日志及 query canary。`scripts/verify-fullstack.sh:17–24` 已停止输出原始应用日志。 |
| astra-R2-P2-14 | 已解决 | `scripts/ops/check-staging-config.py:227–292,329–345` 按语句出现顺序处理 DDL，并对照实际表集合。`.github/workflows/ci.yml:482–488` 导出迁移后的 `information_schema.TABLES`，传给检查脚本。 |
| astra-R2-P2-15 | 已解决 | `scripts/ops/check-staging-config.py:110–128,180–224` 分别检查 Redis entrypoint、command、认证配置、healthcheck、`noeviction`，以及两份 Nginx 的独立信任规则和配置一致性。 |
| astra-R2-P2-16 | 已解决 | `docs/05-delivery/backend-delivery.md:56–69` 的 Compose 配置渲染、数据库启动及迁移命令已显式加载 `host.env`，并要求先核对资源档位。 |
| astra-R2-P3-1 | 部分解决 | `.github/workflows/ci.yml:324–359` 增加空 history、小版本排序、repeatable 和更高 rank 失败记录。`scripts/ops/check-staging-config.py:350–373` 仍依赖 SQL 文本匹配，不能保证运行时实际执行的查询就是 fixture 使用的查询。 |
| astra-R2-P3-2 | 已解决 | `deploy/init-db-users.sh:318–327` 返回专用退出码 `10` 与拒绝标记，`.github/workflows/ci.yml:458–471` 对四账号授权进行前后比较。本地 `verify-fullstack.sh` 的 SQL quoting 存在另一个独立问题，见第二节。 |
| astra-R2-P3-3 | 已解决 | `scripts/fullstack-e2e.py:376–395` 已读取 `.State.Health.Status` 并严格比较 `healthy`，等待超时会明确失败。 |

### 2. 更早一轮遗留的 8 条 P1

| 编号 | 核实结果 | 依据 |
|---|---|---|
| astra-P1-1 | 已解决 | `deploy/staging.sh:269–287` 同时检查 MySQL 和 Redis 的新旧卷，只有旧卷或未经确认的新旧卷并存都会中止。`docs/staging-deployment/lld-neon.md:59–64` 已补迁移、核验与显式确认步骤。 |
| astra-P1-3 | 部分解决 | `deploy/staging.sh:119–170,328–364,588–622` 已建立完整 release、旧版回滚及原子链接替换，但晋升阶段失败仍可能使运行版本与 `current` 不一致。 |
| astra-P1-5 | 已解决 | `deploy/staging.sh:254–266,517–561` 已要求启用 Tunnel 时进行外部 HTTPS 验证，旧容器无法直接掩盖 `up` 失败。 |
| astra-P1-7 | 部分解决 | `deploy/db-app-grants.json:62–64` 与 `deploy/init-db-users.sh:504–553` 已解决 `security_audit` 多余读取和先撤后补窗口。实际权限集合的完整性仍需修复。 |
| astra-P1-11 | 部分解决 | `deploy/staging.sh:350–353` 在迁移前调用共享校验器，`validate_staging_env.py:127–231` 覆盖主要认证与 SMTP 配置，但预检输入与 Compose 最终传入 Java 的值仍可能不同。 |
| astra-P1-15 | 已解决 | `scripts/backup/backup-mysql.sh:71–103,542–550` 已分离成功标记及失败状态。`scripts/ops/health-monitor.sh:117–208` 核对定时备份、R2 上传、密文和 manifest。新引入的配置优先级问题另列。 |
| astra-P1-16 | 部分解决 | `scripts/backup/restore-drill.sh:80–126,189–335` 已强制绑定归档、checksum 与 manifest，并增加业务检查，但当前 V12 schema 无法通过新增账本 SQL，恢复验收尚不能关闭。 |
| astra-P1-17 | 已解决 | `scripts/backup/restore-drill.sh:64–77,338–353` 强制重放 SQL 与验证 SQL 成对传入，且验证输出必须符合约定。`scripts/verify-fullstack.sh:175–195` 已检查指定会话撤销、另一会话保留及来源授权撤销。 |

## 二、第三轮、第四轮引入的新问题

以下问题均基于当前代码、迁移 schema 和实际调用关系核实。涉及运行时的结论来自静态执行路径分析，未将其表述为本次实跑结果。

### P1

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P1** | `scripts/backup/restore-drill.sh:212–218`、`V7__conversation_and_admission.sql:20–23`、`V8__audit_manual_reconciliation.sql:3–11` | 新增账本孤儿检查引用了不存在的 `ai_request.request_id`。`ai_request` 的主键为 `id`，只有 `ai_reconciliation` 使用 `request_id`。 | 正常 V12 备份恢复后，执行 `ORPHAN_CHECK` 即报 unknown column。即使两张表都是空表也会失败，后续 manifest 对账和 replay 无法执行。 | 将关联条件改为 `a.id = rec.request_id`，空值判断改为 `a.id IS NULL`。在 `mysql-migrations` job 直接执行恢复脚本使用的完整性 SQL，覆盖空账本与有记录账本。 |
| **P1** | `scripts/backup/backup-mysql.sh:17–29,147–176,204–215,526–531,553–556`、`deploy/bootstrap-vps.sh:379–401` | 提前初始化默认值改变了 `backup.env` 的配置优先级。加载器只在变量为空时赋值，导致 `BACKUP_CRYPTO`、`BACKUP_DIR`、`LOCAL_RETENTION_DAYS`、`R2_RETENTION_DAYS` 的文件配置全部被默认值遮蔽。 | bootstrap 选择 `age` 时，备份仍进入 OpenSSL CMS 分支并尝试读取 age 公钥。自定义目录与保留周期也会被忽略，可能提前清理本应保留的备份。 | 保留早注册 trap，先初始化必要状态，加载配置后再应用默认值。明确进程环境变量、配置文件、默认值的优先级，增加仅通过配置文件选择 `age` 和自定义 retention 的回归测试。 |
| **P1** | `scripts/backup/backup-mysql.sh:300–316,342–352,410–418` | `capture_snapshot_json` 在 `$(...)` 内运行，`policy_rows="$(run_mysql_meta_query ...)"` 没有显式处理失败。默认 Bash 在 command substitution 中清除 `errexit`，后续 Python 成功即可掩盖查询失败。 | `source_policy` 查询因权限或连接错误失败，两次采样都得到空字符串，脚本会计算相同的空内容 digest，并可能写出 `catalog_snapshot_consistent=true` 和成功状态。当前 V5 已初始化两条来源策略。 | 每条 metadata 查询显式使用 `\|\| return 1`，同时核对返回行数与 `source_policy` 的 `COUNT(*)`，查询失败必须中止备份并记录失败。 |
| **P1** | `deploy/init-db-users.sh:394–397,671–708`、`deploy/staging.sh:440–489` | 发布前所谓精确权限比较未读取 `COLUMN_PRIVILEGES`，也未检查受管账号的 role 授权。初始化脚本虽然计算了直接列权限的撤销语句，最终复核仍缺少这两类检查。 | 在正常逐表权限之外，给应用账号增加离线表某一列的 `SELECT`，现有三个权限查询都不能完整反映这条授权，`verify_app_table_grants` 可以通过。被授予额外 role 时也缺少显式拒绝。 | 将应用账号允许的权限范围定义为完整集合，拒绝任何额外 column grants 与未经允许的 role。初始化和发布复用同一验证逻辑，CI 增加列授权及 role 的负向 fixture。 |
| **P1** | `deploy/staging.sh:332–346,588–622` | rollout 成功后，晋升 `previous` 或 `current` 失败不会进入回滚分支，EXIT trap 仍会改名候选目录。 | 例如 `previous` 被同名实体目录占用，导致 `os.replace` 失败。新应用已经运行，`current` 仍指向旧版，候选目录随后被改名，部署记录、实际运行版本和挂载源三者失去一致性。 | 将 rollout 与晋升纳入统一失败处理，提前验证两个链接的类型及目标。晋升失败时恢复旧版运行配置，清理前重新检查 `current` 实际指向，禁止移动已生效目录。 |
| **P1** | `deploy/staging.sh:332–340,588–600`、`deploy/compose.staging.yaml:125–128` | 第四轮将失败候选目录改名为 `failed-rel-*`，仍然破坏了运行中 web 容器记录的 bind mount 源路径。 | 首次发布已经启动 web，但外部冒烟失败，或者旧版回滚也失败。容器仍引用原 `rel-*` 路径，改名后原路径不存在，后续重启无法重新建立原挂载。 | 对仍被容器引用的失败目录保留原路径，用独立失败标记或索引记录状态。确认容器已经停止、替换或重新挂载后，再改名及执行 retention。 |

### P2

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P2** | `scripts/verify-fullstack.sh:117–127,137–139` | 新增三处 SQL 使用外层 Shell 单引号包裹 `'''llm_app'''@'''%'''`，经过 Bash 拼接后 SQL 所需的单引号被消耗，实际传入的是 `llm_app@%`。 | 第 6 步执行额外 `GRANT` 或 `SHOW GRANTS` 时出现 SQL 语法错误，后续全栈、备份和恢复测试无法继续。`bash -n` 无法发现被传入 MySQL 的 SQL quoting 错误。 | 使用带引号的 heredoc 传递 SQL，或通过环境变量传入完整 SQL，确保 MySQL 收到 `'llm_app'@'%'`。保持与 CI 直连测试一致的账号表达式。 |
| **P2** | `deploy/init-db-users.sh:451–463,507–509,542–546,734–741`、`.github/workflows/ci.yml:421–456` | 对账代码将 global `IS_GRANTABLE` 折叠为单个布尔值。backup 的 `SHOW_ROUTINE` 只有期望集合定义，最终验权没有断言该动态权限存在且不可转授，CI 也只比较前后是否一致。 | 如果首次授权遗漏 `SHOW_ROUTINE`，后续三次都保持同样的遗漏，`SELECT 1`、TLS 检查及当前 `SHOW GRANTS` 幂等性比较仍可全部通过。 | 对四个受管账号分别核验期望权限，动态权限按名称及可转授状态逐项比较。CI 显式断言 backup 拥有且仅拥有所需动态权限，并加入 `WITH GRANT OPTION` 漂移用例。 |
| **P2** | `deploy/staging.sh:433–456`、`deploy/init-db-users.sh:663–678` | `CURRENT_USER()` 使用 `startswith` 比较，接受同用户名的其他 Host 账号；初始化后的应用验权甚至没有查询 `CURRENT_USER()`。 | 存在更具体的同名 MySQL Host 账号时，容器内 loopback 验权可能命中该账号，实际 API 连接使用另一个账号。脚本会将前者的权限视为目标账号权限。 | 严格比较预期的 `user@host`，对受管的 `%` 账号同时进行 root 视角的直接授权核验，并补充不同 Host 同名账号测试。 |
| **P2** | `deploy/init-db-users.sh:296–298,318–342`、`deploy/db-app-grants.json:86–102` | 新的 readiness 判断仍将没有 Flyway history、没有授权清单内表的库视为全新空库，忽略已有的 excluded 业务表。 | 库中已有 V1–V4 离线数据表，但尚无应用授权表和 history 时，`pre-migrate` 与 `auto` 均可进入初始化和撤权流程，不符合 fresh DB only 的约定。 | `pre-migrate` 以目标库无任何业务 `BASE TABLE` 作为前提，`auto` 对非空且没有可靠迁移记录的库拒绝自动处理。 |
| **P2** | `scripts/ops/validate_staging_env.py:29–39,46–55,127–158,215–231`、`deploy/compose.staging.yaml:79–90,108–112` | Python 使用原始文本拆分配置，没有处理 Compose `env_file` 的引号和变量展开语义，长度与互异性校验可能基于错误的值。 | 用双引号包裹一个 30 字节的 JWT secret，Python 将引号一起计入 32 字节，Compose 去掉引号后 Java 实际收到 30 字节，直到迁移后的 API 启动才拒绝。 | 统一使用与 Compose 一致的解析规则，或明确限制配置语法并拒绝引号、展开表达式及重复 key。校验最终有效值，增加 quoted secret 测试。 |
| **P2** | `scripts/ops/validate_staging_env.py:58–88,111–124`、`AuthSettings.java:43–50` | `urlsplit` 配合当前 hostname 正则仍会接受 Java `URI.getHost()` 不接受的 authority。 | HTTPS origin 的域名最后一个 label 为纯数字，例如 `https://sample.123`，Python 校验可以通过，但 Java 无法将其解析为有效 hostname。 | 补齐 Java URI hostname 约束，增加跨语言正负向 fixture。对 Python 额外收紧的规则与 Java 必需规则分别记录。 |
| **P2** | `scripts/ops/validate_staging_env.py:58–97,179–189,262–267` | 多处错误消息直接输出无效 origin、hostname 和整数配置的原值。正常密钥字段报错没有回显内容，但误填到其他字段的敏感值仍会进入部署日志。 | 将带 userinfo、query token 的 URL 粘贴到 `AUTH_ALLOWED_ORIGINS`，或者将密钥误填到 TTL、hostname 时，报错内容包含原始值。 | 报错仅保留变量名、列表序号和失败原因，禁止输出未经验证的配置原文，并增加错误日志不包含 canary 的测试。 |
| **P2** | `scripts/backup/backup-mysql.sh:32–33,264–269,369–377,434–438,491–493` | 归档名称在获取 DB 锁之前按秒生成，DB 锁在最终归档发布前释放，同前缀并发任务会共享 `.part` 和最终文件名。 | 两次同前缀备份在同一秒启动，第二次等待 DB 锁后仍沿用相同名称。前一次可能仍在计算 checksum、移动文件或上传，后一次会删除或覆盖同名文件。 | 为每次备份使用独立随机临时文件及唯一归档名，或在同前缀下增加覆盖归档发布阶段的互斥锁。 |
| **P2** | `scripts/backup/backup-mysql.sh:404–406,444–458`、`scripts/backup/restore-drill.sh:274–276`、`scripts/ops/health-monitor.sh:177–197` | `BACKUP_ALLOW_EMPTY_DB=true` 无条件跳过业务 manifest 采样，没有判断实际数据库是否为空。巡检只核对文件名与 hash，而恢复脚本明确拒绝该模式的备份。 | 空库初始化后遗留这个开关，已迁移库的定时备份仍会写成功标记并通过巡检，但无法通过正常恢复验收。 | 只有实际业务表数量为零时才允许进入空库模式。已迁移库必须生成完整 manifest，正常定时备份巡检拒绝 `empty_db_mode=true`。 |
| **P2** | `scripts/backup/restore-drill.sh:283–325,335,363–368` | 新版 manifest 中 `catalog_snapshot_consistent` 缺失时默认按一致处理，`source_policy_digest` 和 `active_release` 也可以缺失，最后仍写 `meta_verified=true`。 | 新格式 manifest 被截减，保留文件名、hash、版本、行数与 revision，但删除来源授权 digest 或发布详情。修复账本 SQL 后，这类备份仍可获得完整验证标记。 | 给 manifest 增加明确的格式版本，对当前版本强制字段、类型及条件约束。旧格式通过显式兼容模式处理，报告区分完整验证与降级验证。 |
| **P2** | `scripts/backup/backup-mysql.sh:302–310,325–340`、`scripts/backup/restore-drill.sh:230–250`、`CatalogValidation.java:32–34`、`ReleaseService.java:80–85` | 用字符串 `NONE` 表示没有 active release，与业务允许的合法 `release_id` 冲突。 | 发布 ID 恰好为 `NONE` 时，备份跳过 active release 详情，恢复也跳过 `PUBLISHED` 状态、预期数量与实际数量的核验。 | 独立读取 `active_release_id IS NULL`，在 manifest 中使用 JSON `null` 表示无发布，避免使用业务可取值作为哨兵。 |
| **P2** | `deploy/staging.sh:70–73,223–245`、`scripts/ops/validate_staging_env.py:29–39`、`SchemaMigration.java:10–19` | 跨文件核对使用 `awk` 读取第一个匹配值，Python 字典及 Compose 配置解析采用后续覆盖语义，重复 key 没有被拒绝。 | `migration.env` 存在两个不同的 `DB_NAME` 时，预检和备份核对使用第一个值，迁移容器可能收到第二个值。若迁移账号有访问权限，实际迁移目标与备份目标会不同。 | 在所有受管配置读取前检查重复 key，统一解析器和有效值，迁移连接建立后再核对实际目标库。 |

### P3

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P3** | `.github/workflows/ci.yml:529` | `bash -n` 后一次传入多个脚本路径，只解析第一个脚本，其余路径属于位置参数。 | `business-api-verify` 中该步骤会遗漏除 `staging.sh` 外的语法错误。当前 `repo-hygiene:108–113` 有逐文件检查兜底，因此没有造成整个 CI 的语法检查失效。 | 与 `repo-hygiene` 一样逐文件调用 `bash -n`，或删除重复检查并明确复用已有 job。 |
| **P3** | `scripts/ops/check-staging-config.py:230–234,261–263,287–292` | `ALTER TABLE ... RENAME` 的正则也会把 `RENAME COLUMN` 或 `RENAME INDEX` 识别为重命名整张表。 | 后续迁移仅重命名列或索引时，静态集合会删除原表并加入名为 `COLUMN` 或 `INDEX` 的表，即使实际 schema 与清单完全一致，CI 也会误报失败。 | 排除 `RENAME COLUMN`、`RENAME INDEX` 和 `RENAME KEY`，并为这些合法 DDL 增加 parser fixture。 |
| **P3** | `deploy/init-db-users.sh:628–634,652–658` | 探测库清理失败被完全忽略，脚本仍可以输出成功。 | 验权完成后连接中断或 `DROP DATABASE` 失败，临时库会残留，后续运行不断跳过已占用候选名。 | 保留仅清理本次创建库的约束，清理失败时输出明确告警并返回失败状态，CI 同时断言非哨兵探测库未残留。 |
| **P3** | `.github/workflows/ci.yml:421–427,433–437,451–456` | `dump_all_grants` 在 command substitution 中执行，循环内前几个账号的查询失败没有显式中止，函数返回值取决于最后一次查询。 | 前面某个账号的 `SHOW GRANTS` 持续失败、最后一个账号成功时，两次快照可能都缺同一账号的授权内容，字符串比较仍然相等。 | 每次 `mysql_root_ci ... \| sort` 失败立即 `return 1`，并断言四个账号各自至少返回一条授权记录。 |

## 三、重点交叉核对结论

| 核对项 | 复查结论 |
|---|---|
| 第四轮 `mysql -N -B -r` | 修复正确。`deploy/init-db-users.sh:394–397` 四条权限查询、`:563` 诊断查询、`:592–597` 用户验权均已使用 raw 输出。`deploy/staging.sh:437` 同步处理，未发现第四轮继续对库名模式进行二次转义。 |
| MySQL 直连模式与密码 | `deploy/init-db-users.sh:49–72,223–229,359–380,589–599` 仅在显式设置直连参数时启用，单独提供端口会拒绝。连接密码通过 `MYSQL_PWD` 传递，建账号 SQL 通过 stdin 传递，未发现新增密码进入 mysql argv 的路径。 |
| `mysql-migrations` 回归步骤 | `.github/workflows/ci.yml:361–480` 在真实迁移 schema 上执行脚本，覆盖重复 `post-migrate`、额外审计表读取权限撤销、已迁移库拒绝 `pre-migrate`、哨兵数据保留。可以拦截审阅方一发现的 `ERROR 1141` 回归，但未证明四个账号的首次授权全部符合预期，也未执行恢复 SQL。 |
| Nginx 错误体与缓存 | 两份配置 `23–54,87–98` 的 ID 映射、413 JSON 与响应 Header 相互一致。`CatalogCacheAdvice.java:50–70` 所需的 Header 存在性已经得到保留。 |
| Nginx 日志 | 两份配置 `57–60,79–82` 已加入 `upstream_status`，使用 `$uri` 而非包含 query 的 `$request_uri`。第四轮保留了脱敏访问日志和 upstream 排障字段。`crit` 可抑制常规客户端错误日志，不能据此承诺所有致命错误日志绝无敏感上下文。 |
| 本地与 R2 retention | `scripts/backup/backup-mysql.sh:522–538,553–556` 本地仍限制在单层目录的 `mysql-*`、`pre-*` 加密归档及其附属文件，R2 使用两个独立 include 模式。清理范围未发现本轮新增的扩大，但实际保留天数受本轮配置优先级错误影响。 |
| 后续联调范围 | 取消传播、独立 mock dispatch、真实 Tunnel 信任及限流验证可以按后续单推进。精确请求字节边界建议本单补齐构造与断言，运行结果可以随全栈联调补证。 |

**本轮合并前应关闭全部 P1，尤其是恢复 SQL 的 schema 错误。** 建议将恢复完整性 SQL 纳入现有 MySQL CI，并补齐备份配置优先级、metadata 查询失败、额外列权限和晋升失败的回归测试。当前审阅方一的 MySQL 验证结果可以保留，其覆盖范围不足以关闭上述独立问题。

按协作流程 §6.3，本单仍需作者修改后发回复查。实际改库、数据清理及预发操作继续遵守 Owner 手动批准要求。

— ChatGPT（Codex，-astra），审阅方二（第二次复查）