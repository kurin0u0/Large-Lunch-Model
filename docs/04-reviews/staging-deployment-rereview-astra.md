审阅结论：需修改（CR）

| 项目 | 复查信息 |
|---|---|
| 审阅者 | ChatGPT（`-astra`），审阅方二，后端与算法负责人 |
| 复查基线 | `abeaaac` |
| 新 HEAD | `a0ce98d`，基于 `origin/main` @ `9c7940d`，共 6 条提交。第一轮截至 `67dd6d5`，第二轮为 `67dd6d5..HEAD` |
| 审阅方式 | 本地只读复查两轮 diff、原始 CR、处理记录、Claude 复查意见及相关实现。逐表核对 Flyway V1–V12、Java 主代码、MyBatis XML 与授权清单。8 个 Shell 文件分别通过 `bash -n`，2 个 Python 文件通过 `py_compile`，staging 与本地 Compose 均通过禁用环境文件解析的 `config` 检查，相关 12 份文档通过 workflow 文档检查。未安装 `shellcheck`、`actionlint`。`check-staging-config.py` 会主动读取 `.env` 模板，按本次禁止读取任何 `.env` 的要求，仅审阅其源码并独立核对迁移表覆盖。未连接远程主机，未运行部署、备份、恢复或 E2E，未启动容器。 |
| 总体结论 | **需修改（CR）**。原 P0 已解决，但新引入的跨 schema 验权逻辑存在误删既有数据库的 P0。发布配置回滚、备份成功判定、恢复校验仍有 P1 缺口。Owner 已决定的受限 SSH 部署通道按第二阶段单处理，本轮不要求提前实现。 |

## 一、上一轮 38 条意见逐条复查

以下行号均以 `a0ce98d` 为准。Java 文件使用仓库内唯一文件名定位。

| 编号 | 核实结果 | 依据 |
|---|---|---|
| astra-P0-1 | 已解决 | `deploy/staging.sh:262–269` 已复用加密备份脚本。`scripts/backup/backup-mysql.sh:184–218,247–252` 先流式加密，再校验密文，`pre-*` 已纳入本地 retention。 |
| astra-P1-1 | 部分解决 | `deploy/staging.sh:185–192` 能阻止旧 MySQL 卷存在、目标卷不存在的升级。两个卷同时存在时没有验证目标卷数据，Redis 旧卷也没有对应守卫。`docs/staging-deployment/lld-neon.md:55–58` 已补人工迁移流程。 |
| astra-P1-2 | 已解决 | `deploy/staging.sh:193–201` 检查同 project 的旧 `nginx` 容器及不足三行的 `last-good`。`docs/staging-deployment/lld-neon.md:59–60` 已明确释放地址、保留旧发布记录和失败回退方式。 |
| astra-P1-3 | 部分解决 | `deploy/staging.sh:408–419` 已在 rollout 失败时恢复四份配置、三个 digest 并重跑冒烟。但 `248–356` 的提前失败路径没有恢复活动配置，`424–439` 的两份发布记录也不能原子切换。 |
| astra-P1-4 | 已解决 | `deploy/staging.sh:254–293` 已按 `installed_rank` 查询迁移前后版本并检查失败记录。`docs/staging-deployment/hld-neon.md:48–53` 补齐 expand-and-contract、停写、DDL 核查、前向修复及经批准恢复的 runbook。本单没有新增迁移。 |
| astra-P1-5 | 部分解决 | `deploy/staging.sh:358–405` 已将 Tunnel 纳入 rollout，检查运行状态和重启次数。外部探活仍为可选，进程持续运行但没有建立可用 Tunnel 时仍能更新 `last-good`。 |
| astra-P1-6 | 已解决 | `deploy/init-db-users.sh:295–302`、`scripts/backup/restore-drill.sh:88–100` 仅按变量名传递密码。`deploy/compose.staging.yaml:36–51` 使用 `umask 077` 写 Redis 配置文件，`redis-server` 的 argv 只含配置文件路径。 |
| astra-P1-7 | 部分解决 | `deploy/db-app-grants.json:3–85` 的 18 张授权表覆盖当前业务 SQL，包括两处 upsert、加锁读和三张删除目标表。`deploy/init-db-users.sh:248–269` 已收紧 migrator，但 `security_audit` 仍有主代码未使用的 `SELECT`，且重复授权存在短暂撤权窗口。 |
| astra-P1-8 | 已解决 | `deploy/init-db-users.sh:72–75,147,249–250,268,281` 已分离数据库 identifier 与库级授权模式，默认 `partial_revokes=OFF` 下 `_` 得到转义。新增跨库负向测试的清理逻辑另有 P0，见下文。 |
| astra-P1-9 | 已解决 | `deploy/bootstrap-vps.sh:170–190,409–422` 已创建部署账号、配置 Docker 组、设置 ownership 与 mode，并切换到部署身份检查读取和写入权限。 |
| astra-P1-10 | 已解决 | `deploy/bootstrap-vps.sh:227–236,333–352` 和 `deploy/staging.sh:122–145` 均检查 Redis 密码与内部 token 一致性，缺失或漂移会中止。`AI_PROVIDER` 一致性由发布脚本检查。 |
| astra-P1-11 | 部分解决 | `deploy/bootstrap-vps.sh:285–295` 已将 Phase 2 字段留空，`deploy/staging.sh:148–183` 能拦住原模板占位值。仍未覆盖 `AuthSettings.java:43–80,89–112` 的完整校验，也未检查手册列为必填的 SMTP 用户名。真实认证 smoke 已列入 `docs/staging-deployment/ac-neon.md:47–48`。 |
| astra-P1-12 | 已解决 | `deploy/nginx.conf:7–18,110,128,144` 仅信任固定 Tunnel peer，其他来源回落 `$remote_addr`。`deploy/compose.staging.yaml:129–135,154–170` 将 `web` 与 Tunnel 放入独立内部 ingress 网络，`web` 已退出 external edge 网络。负向测试本身仍有缺口。 |
| astra-P1-13 | 不改的理由可以接受 | `docs/adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md:24–26`、`docs/staging-deployment/ac-neon.md:38,46`、`.github/workflows/deploy.yml:81–85` 与 Owner 决定一致。本单只记录方案，第二阶段由 Gemini 实现 GitHub 托管 job 和受限 SSH，期间不注册公开仓库自托管 Runner。 |
| astra-P1-14 | 已解决 | `docs/staging-deployment/ac-neon.md:27–38` 已移除原实机识别信息。复查本地 `origin/main..HEAD` 的提交说明与相关新增内容，未发现原公开目标地址残留。未核验远程历史副本。 |
| astra-P1-15 | 部分解决 | `scripts/backup/backup-mysql.sh:131–148,214–245` 已建立成功与失败标记，`scripts/ops/health-monitor.sh:84–133` 会检查 checksum 和龄期。但部分失败发生在 trap 注册前，且 `pre` 成功会覆盖定时备份的失败状态。 |
| astra-P1-16 | 部分解决 | `scripts/backup/restore-drill.sh:63–74,136–198` 已强制 checksum、Flyway ≥ 12、至少 53 张表和 12 张核心表，版本查询也已修正。manifest 仍允许缺失，未完整核对发布数据、来源授权内容和恢复后的登录查询路径。 |
| astra-P1-17 | 部分解决 | `scripts/verify-fullstack.sh:143–170` 已验证指定会话撤销、另一会话保留及来源授权撤销。`scripts/backup/restore-drill.sh:200–217,225–248` 仍允许仅传 `--replay-sql`，不验证状态也能输出 `PASS`。 |
| astra-P1-18 | 已解决 | `scripts/backup/backup-mysql.sh:230–236` 已限制删除对象的文件模式，`deploy/bootstrap-vps.sh:399–401` 与 `docs/staging-deployment/ac-neon.md:49` 明确数据库备份和审计归档使用不同 prefix。 |
| astra-P1-19 | 已解决 | `deploy/nginx.conf:20–44,52–85,102–104` 与 `ApiResult.java:7–14,20–27,58–59` 的字段、`A0100`、`retryable=false` 和合法调用方 ID 一致。`apps/web/Dockerfile:42` 固定 UTC，`docs/03-specs/api/recommendation-api.md:22` 已说明两层时间格式差异。`RequestTraceFilter.java:29–41` 确认第 32,769 B 开始由 Java 拒绝，超过 40 KiB 由 Nginx 拒绝。 |
| astra-P1-20 | 已解决 | `docs/05-delivery/backend-delivery.md:56–74` 已补齐空库 `pre-migrate`、独立 migration、版本与失败记录核对、`post-migrate`、备份恢复的执行顺序。 |
| astra-P2-1 | 部分解决 | `deploy/staging.sh:87–92,262–283` 与 `scripts/backup/backup-mysql.sh:75–79` 在默认目录下使用相同 DB 锁，部署先等待备份进程退出，再申请迁移锁，没有嵌套自锁。自定义 `BACKUP_DIR` 会使锁路径分离，R2 操作也会延长持锁时间。 |
| astra-P2-2 | 已解决 | `deploy/init-db-users.sh:305–324,349–387` 已验证各账号 TLS 正反向连接，权限负向检查限定 `1142/1044`。`scripts/verify-fullstack.sh:100–115` 增加两次 `post-migrate` 和已迁移库拒绝 `pre-migrate` 的用例。实际 MySQL 执行结果待复验。 |
| astra-P2-3 | 已解决 | `deploy/init-db-users.sh:262–283` 已配置专用账号。`scripts/backup/backup-mysql.sh:81–100,152–174` 默认使用 backup 账号与 TLS，`scripts/ops/health-monitor.sh:141–165` 的三项查询只读取 `ai_request`。两处 root fallback 均须显式开启。 |
| astra-P2-4 | 部分解决 | `deploy/staging.sh:21–29,48–77,94–112` 已改用白名单解析，检查必填和可选文件 mode，并重新验证 digest。权限检查仍未核验文件 owner。 |
| astra-P2-5 | 已解决 | `scripts/backup/restore-drill.sh:80–110` 已使用有容量上限的 tmpfs、隔离网络，并在退出清理后检查容器是否仍存在。 |
| astra-P2-6 | 已解决 | `scripts/ops/health-monitor.sh:141–144,168–180` 已分别统计超时 `PENDING` 和 `ADMITTED/RUNNING`，使用 `<= UTC_TIMESTAMP(6)`，与 `AdmissionLedger.java:388–395` 一致。 |
| astra-P2-7 | 部分解决 | `deploy/staging.sh:114–120`、`scripts/ops/check-staging-config.py:107–129` 已加入至少 32 MiB 余量检查。`docs/staging-deployment/ac-neon.md:33` 如实标注全栈及迁移期负载待验证。本轮未读取 `.env` 模板，未独立确认其实际数值。 |
| astra-P2-8 | 部分解决 | `deploy/nginx.conf:22–38` 及本地同名映射能透传合法 ID，但不合法的非空 ID 会被当成未传。`CatalogCacheAdvice.java:50–70` 根据 Header 是否存在决定能否公开缓存，这一情形仍可能错误进入公共缓存。 |
| astra-P2-9 | 已解决 | `deploy/nginx.conf:95–102,121,138,154,161` 及本地配置已覆盖 Swagger、OpenAPI 扩展名和大小写变体。现有 `^~` 前缀与要求屏蔽的根路径不重叠，`scripts/fullstack-e2e.py:168–186` 已加入对应断言。 |
| astra-P2-10 | 部分解决 | `deploy/nginx.conf:46–50,69–70` 的 access log 已脱敏，但原生 error log 仍可输出错误请求行。`scripts/fullstack-e2e.py:608–622` 对原始 IP 和 query 的检查仍限于 JSON 行，完整日志仅检查指定秘密字符串。 |
| astra-P2-11 | 部分解决 | `scripts/fullstack-e2e.py:69–102,473–503,570–602` 已加入逐行读取和主动断线，但读取底层 `resp.fp` 绕过 HTTP chunk 解码，耗时断言与断线终态断言也不能证明代理无缓冲、取消已传播。 |
| astra-P2-12 | 部分解决 | `scripts/fullstack-e2e.py:418–471,543–568` 已区分 Java 与 Nginx 消息，并核对空候选结果、`emptyReason`、终态及额度。仍没有精确字节边界、完整字段断言或独立的零 dispatch 证据。 |
| astra-P2-13 | 已解决 | `scripts/fullstack-e2e.py:307–338,346–388` 已在 Redis 停机期间验证有效会话 200 和已撤销会话 `401 SESSION_REVOKED`，密码重置后检查三枚旧 Token。`SessionManager.java:93–98` 证实这些登录产生独立 family。 |
| astra-P2-14 | 部分解决 | `scripts/fullstack-e2e.py:105–111,256–260` 已停止输出原始 Cookie。`scripts/verify-fullstack.sh:17–29` 的失败日志过滤仅覆盖部分格式，未覆盖新增 canary、Turnstile token 及普通文本中的敏感内容。 |
| astra-P2-15 | 已解决 | `docs/05-delivery/backend-delivery.md:85,95–101` 已明确使用 Repository Variables，并要求 Java 和 Python 同步切换 `AI_PROVIDER`。`.github/workflows/deploy.yml:12–19,44–50` 确认读取变量的 `release` job 没有绑定 environment。 |
| astra-P2-16 | 已解决 | `scripts/ops/check-staging-config.py:49–104` 已结构化检查端口、digest、`read_only`、`cap_drop` 等，`.github/workflows/ci.yml:345–346,385–390` 已接入。`apps/web/Dockerfile:3,40` 固定两个基础镜像 digest，AC 和 CHANGELOG 已收窄声明范围。 |
| astra-P2-17 | 已解决 | 核对 `git ls-tree HEAD:docs/adr`，原协作流程保留 0021–0023，本单使用 0024–0026。`docs/staging-deployment/spec-neon.md:14,34–36` 等引用已同步，相关文档检查通过。 |

## 二、两轮修改引入的新问题

### P0

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P0** | `deploy/init-db-users.sh:326–347` | 跨 schema 验权使用确定性库名，执行 `CREATE DATABASE IF NOT EXISTS` 后，EXIT trap 无条件执行 `DROP DATABASE IF EXISTS`，没有记录该库是否由本次测试创建。 | 目标库名含 `_`，将第一个 `_` 替换为 `x` 后恰好命中既有数据库。即使负向验权成功，脚本退出时也会删除该既有库及其全部数据。负向验权失败同样触发清理。 | 创建前确认探测库不存在，发生碰撞立即拒绝执行。使用不带 `IF NOT EXISTS` 的创建语句，只有本次创建成功后才登记清理责任。增加既有同名库保留测试，优先将跨库探测放在隔离测试实例。 |

### P1

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P1** | `deploy/init-db-users.sh:241–286`、`docs/staging-deployment/lld-neon.md:45` | 将 `REVOKE ALL` 和多条 `GRANT` 放进一次 mysql 客户端批处理，仍然存在零权限和部分授权窗口。MySQL 的授权语句分别生效，末尾 `FLUSH PRIVILEGES` 不提供事务原子性。 | 在已运行环境重复执行 `post-migrate` 或 `auto`，并发业务查询可能收到权限错误。中途任意一条 `GRANT` 失败时，已撤销的权限不会自动恢复。 | 先计算权限差集，优先补齐缺失权限，再撤销超额权限。需要完整替换权限时使用维护窗口或受控账号切换，失败后核对实际授权并提供恢复步骤。 |
| **P1** | `deploy/staging.sh:232–252,262–293,356,408–422` | 候选配置在验证前已经写入活动目录，统一回滚只覆盖 `rollout()`。 | Compose 校验、镜像拉取、数据库启动、备份、迁移或迁移后验权任一步失败，脚本会直接退出。活动目录继续保留未验收配置，后续重启、巡检或人工操作将使用这份配置。 | 使用独立 release 目录完成候选校验，保留现有活动配置直至切换。在配置安装后的整个失败路径恢复旧配置，数据库部分迁移则单独进入停写处置流程。 |
| **P1** | `deploy/staging.sh:411–419,424–439` | `last-good-config/` 与 `last-good` 分别更新，中间删除旧配置，无法保证镜像与配置属于同一 release。 | 旧目录移走后进程中断会暂时缺少 `last-good-config/`。新目录就位后、digest 更新前中断会留下新配置配旧镜像，且回滚代码允许缺少配置时仅恢复镜像。 | 将三枚 digest 和四份配置存入同一个不可变 release 目录，验证成功后原子替换唯一的活动版本指针。保留上一份完整 release，拒绝使用不完整的回滚记录。 |
| **P1** | `deploy/staging.sh:358–384,403–405`、`.github/workflows/deploy.yml:94–105` | Tunnel readiness 仍可误报成功。调用链位于 `if ! rollout` 条件中，`verify_tunnel_ready` 的 `up` 没有显式检查退出码，外部探活也没有被强制启用。 | Tunnel 进程保持 running 却无法连接外部网络，或者更新失败后仍存在旧的 running 容器，均可能通过五秒稳定性检查。现有 workflow 没有传入外部探活地址。 | 显式检查 Tunnel 启动命令退出码，启用 Tunnel 时要求真正的连接 readiness 和受控 HTTPS smoke 成功。缺少必要探活配置时拒绝标记发布成功。 |
| **P1** | `deploy/staging.sh:122–145,262–269`、`scripts/backup/backup-mysql.sh:86–95,152–168` | 发布前备份使用 `backup-db.env` 中独立读取的数据库名，发布脚本只对 MySQL、migration、API 三份数据库配置做一致性检查。 | 备份账号配置指向另一个仍可访问的已有库时，另一库的 dump 和 checksum 可以成功，随后对目标业务库执行迁移。目标库没有对应的发布前备份。 | 发布前强制核对备份目标与当前迁移目标一致，将实际 `DATABASE()` 和预期库名一致性作为备份成功条件。 |
| **P1** | `scripts/backup/backup-mysql.sh:50–99,108–148,240–245`、`scripts/ops/health-monitor.sh:86–133` | 定时备份的失败状态可以被遗漏或覆盖。公钥缺失、锁超时、专用凭证缺失等错误发生在 EXIT trap 注册前，`pre` 成功也会覆盖共享的 `latest-status.json`。 | 昨日成功备份仍在 26 小时窗口内，今日定时备份在早期失败，或 R2 上传失败后恰好完成一次本地发布前备份，巡检仍可返回 `OK`。 | 尽早建立本次运行状态，分别维护定时备份和发布前备份的状态与最后成功记录。启用 R2 后巡检还应确认最近一次定时备份的 `r2_uploaded`。 |
| **P1** | `scripts/backup/backup-mysql.sh:181–208,226–229,240–245`、`scripts/backup/restore-drill.sh:163–198,225–248` | manifest 查询通过 `2>/dev/null \|\| true` 吞掉全部错误，备份可以没有 `.meta.json` 就发布成功，恢复也能跳过全部业务对账并输出 `PASS`。 | 已迁移库的 metadata 查询因权限、SQL 或连接问题失败，但后续 dump 成功。恢复时只需通过最低版本、表数和核心表名称检查，即可获得成功报告。 | 对已迁移库强制生成、解析并验证 manifest，失败立即中止。空库等特殊场景通过明确模式处理，恢复时对当前格式备份强制要求 manifest。 |
| **P1** | `scripts/backup/restore-drill.sh:63–74,163–198`、`scripts/backup/backup-mysql.sh:192–203` | checksum 校验没有将实际恢复的归档与校验文件中的目标文件名绑定，manifest 的 `archive`、`sha256` 也从未比对。 | 同一目录存在两份备份，恢复目标的 `.sha256` 被错误配成另一份备份的校验文件。`sha256sum -c` 校验的是文件内部列出的归档，随后脚本仍解密指定的目标归档。 | 对指定归档直接计算 SHA-256，要求校验文件只包含该归档的唯一记录，再核对 manifest 中的归档名及 hash。 |
| **P1** | `docs/05-delivery/backend-delivery.md:84–94`、`deploy/init-db-users.sh:113–145,262–283`、`scripts/backup/backup-mysql.sh:86–100` | 既有环境的 Phase 2 升级顺序漏掉了创建新增专用账号配置的前置步骤。初始化脚本将两份配置视为可选，备份脚本却默认强制要求专用账号。 | 从初版已初始化的环境按手册先执行 `post-migrate`，此时未创建 `backup-db.env` 和 `monitor-db.env`，脚本会跳过两个账号并报告成功。随后补文件也不会自动创建数据库账号，发布前备份失败。 | 在执行 `post-migrate` 前生成并校验两份专用账号配置，明确既有环境的升级命令顺序。正式 staging 模式下缺失任一必需账号时直接中止。 |

### P2

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P2** | `deploy/init-db-users.sh:189–226`、`V12__admission_receipts_and_cleanup.sql:12–15` | `post-migrate` 和 `auto` 仅凭 Flyway history 表存在及 18 张授权表齐全判断迁移就绪，没有核对成功版本、失败记录及关键初始化数据。 | V12 已建 `ai_cleanup_gate`，随后插入初始化行失败。表集合已经齐全，两个阶段仍会进入授权流程并通过现有验权。 | 授权前同时检查 Flyway 最新成功版本、失败记录和关键 gate 初始行，部分迁移状态拒绝重置权限。 |
| **P2** | `deploy/staging.sh:307–353`、`deploy/db-app-grants.json:62–73` | `verify_app_table_grants` 只计算缺失权限，除显式 Flyway 表授权外，不拒绝额外权限，也没有检查 schema 或 global 级授权。 | 账号保留清单要求的所有逐表权限，同时额外获得审计表 `DELETE`、离线表读权限或整库 DML，发布验权仍能成功。 | 集合比较同时计算 `missing` 和 `unexpected`，检查实际登录账号的有效授权及 schema 级权限，加入超额权限负向用例。 |
| **P2** | `deploy/db-app-grants.json:62–65`、`AccountStore.java:194–205` | `security_audit` 的 `SELECT` 超出当前运行时代码需要。 | 当前主代码仅对该表执行两种 `INSERT`，其中 `INSERT ... SELECT` 的读取来源是 `users`。应用账号仍可读取安全审计内容。 | 将该表收紧为 `INSERT`，补充应用账号读取审计表被拒绝的断言。 |
| **P2** | `scripts/backup/backup-mysql.sh:57,75–79,220–238`、`deploy/staging.sh:275–283` | 两端 DB 锁路径的配置来源不一致，并且备份持锁范围延伸至 R2 上传、校验及清理。 | 自定义 `BACKUP_DIR` 后迁移和定时备份锁住不同文件，失去互斥。默认目录下没有循环等待，但慢上传超过 300 秒会使并发发布或定时备份超时。 | 将 DB 锁路径固定为独立的共享配置，强制要求锁机制可用。完成一致性 dump 后释放 DB 锁，远端传输另行串行化。 |
| **P2** | `scripts/backup/backup-mysql.sh:181–188,200–203`、`scripts/backup/restore-drill.sh:154–195`、`ReleaseRepository.java:127–138,152–170,238–245` | `stable_counts` 拆分解决了用户流量导致的部分误报，但目录状态和目录总行数仍与 dump 分属不同快照。`db-ops.lock` 无法阻止 Java 管理接口写入目录。 | metadata 查询之后、dump 快照建立之前发生目录导入、发布、撤回或授权变更，恢复出的有效备份会因 `active_release_id`、revision 或目录行数不同被判失败。 | 明确禁止目录写入与 metadata/dump 窗口重叠，或从同一恢复快照生成可核验的目录基准。不能保证同一快照的字段应标为观测值。 |
| **P2** | `scripts/backup/backup-mysql.sh:182,203`、`scripts/backup/restore-drill.sh:154–195`、`CatalogMapper.xml:4–12` | 所谓已发布目录与来源授权对账只比较全表行数，没有检查 active release 对应的内容和来源授权状态。 | 两份数据库的目录总行数相同，但当前发布版本缺少部分菜品，或 `source_policy` 的授权字段被修改而行数不变，仍能通过比较。 | 按 active release 核对菜单数量与 manifest，检查发布状态、来源授权字段及引用关系，补充恢复后的登录、目录查询和账本一致性验收。 |
| **P2** | `deploy/staging.sh:148–183,203–228`、`AuthSettings.java:43–80,89–112`、`application.yml:27–37` | 发布预检与 Java 认证规则仍有差异。脚本没有验证 JWT 与服务 token 的长度、互异性、完整 URI 语法和 SMTP 用户名。CORS 生成器的正则也不能代替 URI 校验。 | 配置中存在过短或相同的服务 token，或仅包含逗号的 hostname 列表，预检可通过，直到迁移完成、启动 API 时才被 Java 拒绝。SMTP 用户名为空还可能导致认证邮件不可用。 | 在备份和迁移前调用与 `AuthSettings` 共用的配置校验入口，补齐 SMTP 必填项，使用同一份规范化 origin 列表生成 Nginx map。 |
| **P2** | `deploy/nginx.conf:22–38`、`deploy/nginx.local.conf:22–38`、`CatalogCacheAdvice.java:50–70` | 新增 ID 白名单将不合法的非空调用方 ID 映射为空，随后公开目录 GET 删除 Header，丢失“调用方传过 ID”这一缓存条件。 | 匿名目录请求携带超过 64 字符或含白名单外字符的 ID。Java 原本会生成新 ID 并保留私有缓存策略，经过 Nginx 后却可返回公共 ETag 或 304。 | 单独判断原始 Header 是否存在。调用方传入非法非空 ID 时转发安全生成的新 ID，只有未携带 ID 的目录 GET 才省略 Header。 |
| **P2** | `scripts/fullstack-e2e.py:85–101,493–499` | SSE helper 直接读取 `resp.fp.readline()`，绕过 `HTTPResponse` 的 chunked transfer decoding。结束时间按底层连接 EOF 计算，不能代表终态 event 到达时间。 | SSE 使用 HTTP/1.1 chunked 传输并保持连接时，读取可能一直等到 socket timeout。即使所有业务 event 一次到达，延迟关闭连接也能满足当前 0.5 秒差值断言。 | 使用 `resp.readline()` 完成 HTTP 解码，按 SSE 空行拼装 event，分别记录首个 `status` 和终态 event 的到达时间，在 `done` 后停止读取。 |
| **P2** | `scripts/fullstack-e2e.py:570–602`、`docs/03-specs/api/recommendation-api.md:41,48` | 断线测试接受 `COMPLETED` 和 `CANCELLED` 两种终态，没有确认断线发生时请求仍在执行，也未检查取消传播、额度或预留状态。 | 取消传播完全失效时，mock 仍可完成正常推理并返回 `COMPLETED`，测试照样通过。 | 使用 mock barrier 确保断线时请求处于指定阶段，验证取消通知、GET 状态和账本结果。对确实存在的完成竞态单独设计用例。 |
| **P2** | `scripts/fullstack-e2e.py:420–451,543–568` | 双层 413 测试按 padding 长度构造请求，实际正文还含 JSON 外壳。时间戳只查后缀，未断言 `data=null`，空候选只以额度不变推断零 dispatch。 | 32 KiB 或 40 KiB 限制发生小幅漂移、时间戳无效但后缀正确、响应缺少 `data`，或者错误 dispatch 后未记账，均可能通过。 | 按编码后总字节数构造 32,768、32,769、40,960、40,961 B 用例，解析 ISO-8601 并核对完整字段，独立断言 mock dispatch 次数。 |
| **P2** | `scripts/fullstack-e2e.py:227–240`、`deploy/nginx.local.conf:7–18`、`AuthController.java:64` | 新增的伪造 `CF-Connecting-IP` 用例只检查发码 HTTP 200，没有核对 Java 最终取得的客户端地址或 IP 限流行为。 | 代理错误地信任调用方 Header 时，同样可以收到 200。该用例无法发现可信代理规则回归。 | 使用隔离 fixture 核对限流计数所属的实际 peer，或验证变更伪造 Header 不会改变同一来源的限流结果。保留 Phase 2 真 Tunnel 验收。 |
| **P2** | `deploy/nginx.conf:69–73`、`scripts/fullstack-e2e.py:608–622`、`scripts/verify-fullstack.sh:17–29` | 原生错误日志仍可能含原始请求行，完整 stdout/stderr 检查没有覆盖 query 和 peer 地址。失败诊断的 `sed` 规则也未覆盖全部测试秘密格式。 | 带 query 的超大请求触发原生错误日志，当前测试中的 canary 只放在 body，因而发现不了 query 泄露。测试检测到未覆盖格式的敏感日志后，cleanup 还会再次输出。 | 对错误请求的 query 加入独立 canary，扫描全部日志行。脱敏失败时停止输出原始容器日志，改为字段白名单诊断。 |
| **P2** | `scripts/ops/check-staging-config.py:179–195,234–246` | 迁移表覆盖检查对每个文件先处理全部 `CREATE TABLE`，再处理全部 `DROP TABLE`，没有按 SQL 出现顺序更新表集合，也不处理表重命名。 | 同一迁移先删除再重建同名表时，最终表会被静态检查错误删除。使用 `RENAME TABLE` 时也会保留旧名、漏掉新名。 | 以 CI 实际执行完迁移后的 `information_schema.TABLES` 为最终依据，直接与 `grants ∪ excluded` 比较。保留静态检查作为快速反馈。 |
| **P2** | `scripts/ops/check-staging-config.py:83–102,146–164` | Redis 检查只搜索 entrypoint 中的 `--requirepass`，没有检查 `command`、认证配置是否存在及 `noeviction`。Nginx parity 也仅比较两份文件，未分别验证各自应具备的信任规则。 | 删除 Redis 认证配置、将密码参数移到 `command`，或者将 staging 和 local 同时改成错误的信任规则，结构化检查仍可通过。 | 分别断言 Redis 最终启动参数、认证配置与内存策略，单独校验 staging 的 Tunnel 信任来源及 local 不信任外部 Header 的约束。 |
| **P2** | `docs/05-delivery/backend-delivery.md:55–65`、`deploy/compose.staging.yaml:20–22,43–45` | Phase 1 手册安装了 `host.env`，但随后直接执行的 Compose 命令没有加载该资源配置。只有 `deploy/staging.sh` 显式解析它。 | 按精简内存档从空环境执行手册时，若调用环境没有预先导出资源变量，首次 MySQL 和 Redis 启动会使用 Compose 的默认预算。 | 在 Phase 1 启动和迁移命令中显式加载经过校验的资源参数，并在启动前核对渲染结果与所选档位一致。 |

### P3

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P3** | `.github/workflows/ci.yml:307–343`、`scripts/ops/check-staging-config.py:251–268` | Flyway 新增 CI fixture 已能识别原先字符串排序错误和最后一条 repeatable migration，但所有版本行都是成功记录。静态检查只确认目标文件中出现指定 SQL 片段。 | 查询错误地读取最后一条失败的 versioned migration 时，现有动态 fixture 无法发现。文件保留正确 SQL 片段但实际执行其他查询时，静态检查也可能通过。 | 追加一条更高 `installed_rank` 的失败版本记录和一个无成功版本场景，复用脚本实际使用的查询定义。 |
| **P3** | `scripts/verify-fullstack.sh:108–115` | 已迁移库拒跑 `pre-migrate` 的负向测试接受任意非零退出，没有核对拒绝原因及调用前后的实际授权集合。 | 初始化脚本因依赖缺失、配置解析错误或数据库连接失败退出，该条拒跑测试仍算成功。 | 断言专用退出码与拒绝原因，并比较执行前后的 `SHOW GRANTS` 或等价权限集合。 |
| **P3** | `scripts/fullstack-e2e.py:339–344` | Redis 重启等待使用字符串包含判断，`unhealthy` 同样包含 `healthy`，循环结束也没有强制失败。 | Redis 已启动但健康检查仍失败时，测试可能提前进入后续认证步骤，造成不稳定的误报。 | 读取精确 health 状态，要求严格等于 `healthy`，超时明确失败。 |

## 三、重点交叉核对结果

### 1. MySQL 8.4 授权与业务 SQL

独立提取 V1–V12 的 `CREATE TABLE`，得到 **52 张不同业务表**。`deploy/db-app-grants.json` 包含 18 张授权表和 34 张有排除理由的表，当前集合完全一致，没有漏表或多表。

| 表或表组 | 实际 SQL 与权限核对 |
|---|---|
| `users`、`auth_session`、`user_role` | `AccountStore.java:33–213` 覆盖查询、注册、更新、会话撤销与删除。`users` 和 `auth_session` 的 `FOR UPDATE` 已有 `SELECT + UPDATE`。 |
| `conversation`、`ai_request` | `ConversationRepository.java:73–164`、`AdmissionLedger.java:106–416` 的创建、版本更新、准入、结算及清理分别需要四项 DML，清单已覆盖。 |
| `admission_gate`、`ai_cleanup_gate` | `AdmissionLedger.java:182,384` 只有加锁读。MySQL 8.4 的 `FOR UPDATE` 除 `SELECT` 外还要求 `UPDATE`、`DELETE` 或 `LOCK TABLES` 中至少一项。这里授予 `SELECT + UPDATE` 有实际依据。 |
| `catalog_release`、`facet_verification` | `ReleaseRepository.java:67–68,405–413,449–455` 有多行 `INSERT ... ON DUPLICATE KEY UPDATE`，所需 `SELECT/INSERT/UPDATE` 已覆盖。 |
| `facet_reverification_queue` | `ReleaseRepository.java:280–295,433–439,474–482` 包含查询、插入及更新，授权一致。 |
| `catalog_state`、`source_policy` | `ReleaseRepository.java:116–140,215–245` 与 `AdmissionLedger.java:273,337` 覆盖普通读、`FOR SHARE`、加锁更新和实际写入。MySQL 8.4 的 `FOR SHARE` 使用 `SELECT` 即可。 |
| `catalog_chunk`、`catalog_venue`、`catalog_offer` | `ReleaseRepository.java:145–201`、`CatalogMapper.java:26–31`、`CatalogMapper.xml:4–113` 覆盖插入及查询，无运行时更新或删除需求。 |
| `security_audit`、`catalog_audit`、`ai_reconciliation` | `AccountStore.java:194–205`、`ReleaseRepository.java:80–99`、`ReconciliationService.java:26–35` 已核对。后两张需要查询和插入，`security_audit` 的 `SELECT` 可以继续收紧。 |
| `llm_backup` | `deploy/init-db-users.sh:265–269` 与 `scripts/backup/backup-mysql.sh:152–174` 已对应 `SELECT`、`SHOW VIEW`、`TRIGGER`、`EVENT`、`SHOW_ROUTINE`。当前迁移没有自定义 routine、event 或 trigger，dump 使用 `--single-transaction`、`--no-tablespaces`、`--set-gtid-purged=OFF`。静态核对未发现当前 schema 必需权限遗漏，专用账号的实际 dump 仍待 MySQL 8.4 复验。 |
| `llm_monitor` | `deploy/init-db-users.sh:280–282` 的 `ai_request` 单表 `SELECT` 足以执行 `scripts/ops/health-monitor.sh:141–144` 的全部巡检 SQL。 |

三阶段的基本分支判断已正确区分全新空库和已完成迁移的库。`pre-migrate` 在发现 Flyway history 或已授权业务表后，会在撤权前拒绝执行。`post-migrate` 和就绪库的 `auto` 能生成完整授权清单，但重复执行的最终权限一致性与执行期间的业务连续性需要分别验证。

### 2. 备份 manifest 与恢复口径

| 字段 | 备份、恢复核对结论 |
|---|---|
| `archive`、`sha256` | `backup-mysql.sh:192–203` 写入归档名和密文 hash。恢复脚本没有读取这两个 manifest 字段，外部 checksum 文件也未绑定目标归档。 |
| `flyway_version` | `backup-mysql.sh:181–182`、`restore-drill.sh:139`、`staging.sh:255`、`ci.yml:341` 已统一使用最新成功且版本非空的 `installed_rank`。原先 V12 被错误读成 V9 的问题已解决。 |
| `tables` | 两侧均统计目标 schema 的 `BASE TABLE` 数量。当前正确结果为 52 张业务表加 1 张 Flyway history。 |
| `active_release_id` | 两侧均读取 `catalog_state.state_id=1`，指针为 NULL 时使用 `NONE`，正常数据下口径一致。 |
| `catalog_revision` | 两侧均读取同一行的 revision。`V1__init_catalog_and_source_schema.sql:5–11` 已将该列定义为非空并初始化。 |
| `stable_counts` | 两侧均对 `catalog_venue`、`catalog_offer`、`source_policy` 执行全表 `COUNT(*)`。恢复兼容第一轮的 `counts` 格式，但这些表不受 Java 写入互斥保护。 |
| `observed_counts` | 两侧均统计 `users`、`auth_session`、`ai_request`。恢复只展示观测结果，不再要求与备份前查询精确相等，处理在线流量漂移的方向正确。 |

`backup-mysql.sh:182` 的 metadata 查询和 `184–188` 的 `mysqldump` 分别建立数据库连接。**两者没有共享同一个事务快照。** 默认 DB 锁只能协调遵守该文件锁的备份及迁移进程，不能阻止 Java 的目录写入。

### 3. Nginx、API 和发布边界

- **413 契约**。`RequestTraceFilter.java:24–41` 使用与 Nginx 相同的合法 ID 字符集，读取最多 32,769 B，再判断是否超过 32,768 B。API 文档新增的分层边界与实现一致。Java 的 `Instant` 和 Nginx 的 UTC 秒级时间戳格式差异已明确记录，客户端均可按 ISO-8601 解析。
- **CORS**。`SecurityConfig.java:26–39,49–53` 显示 Java 先执行 CORS，再进入请求体限制。允许来源的边缘 413 已返回相应 CORS Header。未获允许的跨域请求在 Java 层可能先被 CORS 拒绝，因此分层 413 约定应理解为通过前置 CORS 检查的请求。
- **可信代理与路由**。固定 Tunnel peer、Nginx 到 Tomcat 的代理信任配置及根路径屏蔽规则在当前拓扑下成立。没有发现现有 `^~` 前缀绕过指定根路径屏蔽的情况。
- **发布顺序**。当前主路径为获取部署锁、配置校验、安装候选配置、启动数据库与 Redis、加密备份、获取 DB 锁迁移、检查迁移与授权、更新应用、内部冒烟、Tunnel 检查、写发布记录。备份与迁移的先后正确。需要修复的是提前失败时的配置恢复、Tunnel 成功标准及发布记录的原子性。
- **CI 覆盖范围**。当前 CI 已加入 Flyway 查询 fixture、授权表覆盖检查及独立 Web 镜像 `nginx -t`。`.github/workflows/ci.yml:380–390,428–442` 没有执行增强后的 `verify-fullstack.sh`，因此 CI 全绿仍不能替代本轮专用账号授权、加密恢复、SSE、Redis 故障及日志脱敏的实际联调。

本轮应优先修复跨 schema 探测误删数据库的 P0，并关闭上述 P1 后再送复查。第二阶段的受限 SSH 通道、真实 SMTP、Cloudflare、R2 和实机负载验收继续按 Owner 已批准的范围推进。涉及实际数据库变更的操作仍须 Owner 手动批准。

— ChatGPT（Codex，-astra），审阅方二（复查）