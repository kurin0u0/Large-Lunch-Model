审阅结论：需修改（CR）

| 项目 | 审阅信息 |
|---|---|
| 审阅者 | ChatGPT（`-astra`），审阅方二，后端与算法负责人 |
| 基线 | `origin/main` @ `9c7940d`，merge-base `fbbd636` |
| HEAD | `feat/staging-deployment-neon` @ `abeaaac`，作者 Gemini（`-neon`） |
| 变更规模 | 29 个文件，+2343 / -69 |
| 审阅方式 | 独立只读审阅 `git diff origin/main...HEAD`，对照 Flyway V1–V12、业务 SQL、Spring Boot 配置、FastAPI Settings、API 契约、ADR 0004 和 `origin/main` 协作流程第 6 节。7 个 Shell 文件逐个通过 `bash -n`，Python 通过 `py_compile`，staging 和本地 Compose 均通过禁用环境文件解析的 `config` 检查。未安装 `shellcheck`、`actionlint`。未连接远程主机、运行项目脚本或启动容器，未核验 GitHub 后台设置。 |
| 总体结论 | **需修改（CR）**。发布前备份仍未加密，已有环境升级存在卷切换和代理地址冲突，回滚无法恢复配套配置，另有权限边界、恢复校验和验收误报问题。 |

## 一、发布、迁移与回滚

| 级别 | 文件:行号 | 问题及核对依据 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P0** | `deploy/staging.sh:43–48` | 发布前备份只经过 gzip，直接写入 `pre-*.sql.gz`。对照 `backup-mysql.sh:58–83`，该路径既没有公钥加密，也不受定时备份的 retention 管理。 | 每次发布都会生成一份可直接解压的数据库副本，包含账号、会话和私人对话数据。后续迁移失败也不会清除它。 | 发布前复用加密备份脚本，校验密文及 checksum 后再迁移。统一 retention 和失败清理逻辑。 |
| **P1** | `deploy/compose.staging.yaml:161–165`、`deploy/staging.sh:41–48` | 使用相同 Compose project 分别渲染基线和 HEAD，确认 MySQL、Redis 的实际 volume name 均已改变。发布脚本先启动新卷，再备份。 | 从基线升级时会挂载新建空卷，原数据仍在旧卷中，但发布前备份已经针对空库执行。新 MySQL 卷也没有既有业务账号。 | 保留原卷映射，或提供明确的升级流程，在切换前备份旧卷、恢复并核对数据。发现已有环境与预期卷不一致时中止。 |
| **P1** | `deploy/compose.staging.yaml:108–129`、`deploy/staging.sh:53–54,72–76` | 基线 `nginx` 与新 `web` 使用同一个固定 proxy 地址。脚本未处理旧 `nginx` 容器，且旧版两行 `last-good` 会被直接跳过。 | 已运行基线部署的环境首次升级时，旧容器仍占用地址，新 `web` 无法启动，自动回滚也没有可用的三镜像记录。 | 增加一次性升级步骤，明确停止旧代理、释放地址、迁移发布记录及失败时恢复旧代理的方法。 |
| **P1** | `deploy/staging.sh:35–37,71–86`、`deploy/compose.staging.yaml:119–121` | 发布前覆盖 Compose、Nginx 和安全头配置，回滚只恢复三个镜像 digest。`web` 镜像内的安全头文件还会被宿主机挂载覆盖。 | 新 Nginx 路由、CSP 或 Compose 配置导致 smoke 失败时，旧镜像仍使用同一份错误配置，回滚可以再次失败。 | 按 release 保存镜像 digest 和配套配置，验证成功后切换版本指针。回滚时一并恢复配置并重新 smoke。 |
| **P1** | `deploy/staging.sh:50–79`、`docs/staging-deployment/hld-neon.md:44` | 迁移失败依靠 `set -e` 中止，缺少部分迁移后的处置流程。对照 `V12__admission_receipts_and_cleanup.sql:2–15`，其中包含多条独立 DDL 和 DML，MySQL DDL 会隐式提交。 | 某条 DDL 成功、后续语句失败时，库可能停在中间状态。迁移成功后 smoke 失败，也没有验证旧应用与新 schema 的兼容性。本单未新增迁移，不能据此断言当前旧镜像一定不兼容。 | 增加 expand-and-contract 兼容性验收，记录迁移前后版本。补齐失败后暂停写入、核对 Flyway history、修复或经批准恢复的 runbook。 |
| **P1** | `deploy/staging.sh:81–86`、`deploy/compose.staging.yaml:136–148` | Tunnel 启动在 rollout 的失败处理之外，使用 `up -d`，没有 readiness 检查，随后立即更新 `last-good`。 | Tunnel 配置错误、进程启动后立即退出或持续重启时，内部 smoke 仍可成功，发布记录会指向公网不可用的版本。 | Phase 2 将 Tunnel readiness 和外部 HTTPS smoke 纳入发布成功条件，失败进入统一回退流程。 |
| **P2** | `.github/workflows/deploy.yml:5–7`、`deploy/staging.sh:33–50,85–86` | 同一新版 workflow 已由 `concurrency` 串行化，但宿主机脚本没有互斥锁，且本次更换了 concurrency group。 | 新旧 workflow 重叠、人工执行脚本，或定时备份与迁移重叠时，可能同时修改发布文件或在 dump 期间执行 DDL。 | 在宿主机增加部署锁，并让备份和迁移共享适当的互斥机制。临时文件使用独立名称。 |

## 二、权限、凭证与部署边界

| 级别 | 文件:行号 | 问题及核对依据 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P1** | `deploy/init-db-users.sh:94`、`deploy/compose.staging.yaml:38`、`scripts/backup/restore-drill.sh:68` | 数据库验权将密码展开进 `docker compose exec -e` 参数，Redis 将密码展开进 `redis-server --requirepass` 参数，恢复演练也将临时 root 密码放进 Docker CLI 参数。 | 执行期间，具备相应进程查看权限的用户或进程采集工具可以读取 argv。脚本默认没有开启 shell tracing，但这不能保护命令行参数。 | 通过 stdin、受限凭证文件或仅传变量名的环境注入传递密码。Redis 使用受限配置文件，避免展开到 argv。 |
| **P1** | `deploy/init-db-users.sh:81–88` | 迁移账号持有 `TRIGGER`、`CREATE TEMPORARY TABLES`、`LOCK TABLES` 等当前 V1–V12 未使用的权限。应用账号获得整个 schema 的四项 DML，包括 `flyway_schema_history` 和审计表。对照 `AccountStore.java:194–214`、`AdmissionLedger.java:388–417`，业务删除只涉及部分表。 | 应用账号可以修改迁移记录、删除安全审计记录，超出实际业务 SQL 所需范围。现有授权足够执行当前 SQL，但未实现最小权限。 | 逐项收紧 migrator 权限。迁移后按业务表和所需操作授予应用权限，排除 Flyway history，限制审计表的修改和删除权限。 |
| **P1** | `deploy/init-db-users.sh:20–25,82–88` | 数据库名允许下划线，直接用于数据库级 `GRANT`。MySQL 在 `partial_revokes=OFF` 时将此处的 `_` 解释为单字符通配符，反引号不能消除该语义。 | 同一实例存在名称匹配该模式的其他 schema 时，两套账号会获得目标库之外的权限。 | 分开处理数据库 identifier 和授权模式，正确转义授权中的通配符，并增加跨 schema 拒绝访问测试。 |
| **P1** | `deploy/bootstrap-vps.sh:124–126,147–225`、`docs/staging-deployment/tdd-neon.md:53` | bootstrap 创建 `700` 目录和 `600` 凭证文件，但没有设置部署账号的 ownership。TDD 只记录了将父目录改为 `755`。 | 按手册由 root 执行含 UFW 的初始化后，独立非 root runner 仍无法读取凭证、写入备份或安装 staging 配置。 | 明确部署账号，并由 bootstrap 设置目标目录和文件的 owner/group。使用该身份执行权限预检，保持凭证原有的严格 mode。 |
| **P1** | `deploy/bootstrap-vps.sh:158–167,181–208` | Redis 密码只在新建 `api.env` 时写入。保留旧 API 配置时，仅回读两枚内部 token。`application.yml:23` 在缺少 Redis 密码时使用空值。 | 从旧版无密码 Redis 配置升级，或单独重建 Redis 凭证文件时，API 与 Redis 密码不一致。`AuthRedisManager.java:114–123` 会令登录和验证码业务返回 503，目录缓存回查数据库仍可能让 smoke 通过。 | 对既有配置执行跨文件一致性检查。缺失或不匹配时拒绝发布，并提供显式、可审计的凭证同步流程。 |
| **P1** | `deploy/bootstrap-vps.sh:192–200`、`deploy/staging.sh:23–31,55–68`、`docs/05-delivery/backend-delivery.md:59` | 自动生成的 Phase 2 占位内容能通过 `AuthSettings.java:82–105` 的非空、HTTPS 和 dummy key 检查。该配置类没有验证 SMTP 密码真实性，发布 smoke 也没有覆盖认证链路。 | 只补齐前端构建变量，遗留后端占位配置时，API 可以启动并通过现有 smoke，但真实发码、注册和 Turnstile 验证不可用。 | 给 staging 增加占位值拒绝检查，发布前核对域名、Turnstile 和 SMTP 配置，Phase 2 增加受控认证 smoke。 |
| **P1** | `deploy/nginx.conf:59,77,93`、`deploy/compose.staging.yaml:122–127,146,157–159` | Nginx 无条件使用 `CF-Connecting-IP` 构造 `X-Forwarded-For`，没有验证请求是否来自 `cloudflared`。Tomcat 的可信代理配置只能约束 Nginx 到 Java 这一跳。 | 能直接访问 `web` 的同网容器提交该 Header 时，其值会被 Java 视为客户端地址，影响 `AuthController.java:64,83` 的 IP 限流。正常经过 Tunnel 的公网请求不能仅凭客户端原始 `X-Forwarded-For` 达到这一效果。 | 固定并限制 Tunnel 的可信来源，在 Nginx 验证来源后解析真实 IP，其他来源拒绝或使用实际 peer 地址。增加内部直连的负向测试。 |
| **P1** | `.github/workflows/deploy.yml:12–14,81–92`、`docs/staging-deployment/ac-neon.md:38,46` | 当前部署 workflow 仅允许 main 手动触发，现有 PR CI 也全部使用 GitHub-hosted runner。但 AC 没有把部署 runner 的 workflow 级隔离列为注册验收条件，`staging` environment 只能保护引用它的 job。 | 若公开仓库直接注册可供全仓库调度的 runner，获准执行的 fork PR workflow 仍有机会申请该 runner。该账号拥有 Docker 操作权限。实际 GitHub 策略未远程核验。 | 注册前落实仅允许受信部署 workflow 使用的 runner group，或隔离到受控部署仓库。验收 main 限制、Owner 审批和未授权 job 拒绝调度，并保留高危操作的书面批准记录。 |
| **P1** | `docs/staging-deployment/ac-neon.md:29,33–38` | 公开 AC 已写入可识别的实机标识、同机服务、管理入口和详细运维信息。 | 分支公开或合入后，外部读者可直接获取部署目标及其环境细节。 | 公开版本仅保留脱敏规格、操作类别和验收结果。将实机识别信息及详细证据移至受限记录，并检查已经推送的提交历史。 |
| **P2** | `deploy/init-db-users.sh:79–101` | 两个账号确实都设置了 `REQUIRE SSL`，`SchemaMigration.java:17–23` 和非 local JDBC URL 也要求 TLS。但验权只验证应用账号的 TLS 正向连接，并把任何 `CREATE TABLE` 失败都当成权限拒绝。 | 移除服务端 TLS 强制要求后，现有测试仍可通过。重复执行时，已有同名测试表或其他 SQL 错误也会造成 DDL 拒绝误报。 | 两个账号都验证非 TLS 连接被拒，检查实际授权及预期 MySQL 错误码。重复执行两次并核对最终权限，清理异常创建的测试表。 |
| **P2** | `scripts/backup/backup-mysql.sh:59–67`、`scripts/ops/health-monitor.sh:90–95` | 定时备份和 AI 巡检持续使用 MySQL root，违反部署要求 §5.1 对 root 仅用于初始化的约束。 | 每次定时 dump 和每轮只读巡检都使用实例最高权限。 | 设置独立的 backup 和 monitor 账号，分别授予 dump 所需权限及巡检查询所需的只读权限。 |
| **P2** | `deploy/staging.sh:7–31,81–82` | `host.env` 在 digest 校验之后通过 `source` 加载，且未参加权限检查。`tunnel.env` 同样未检查 mode。 | 主机配置可以覆盖已经校验的镜像变量，或以 Shell 代码形式执行。包含 Tunnel 凭证的文件权限过宽时脚本仍会继续。 | 只解析允许的资源配置项，先检查 owner、mode，再读取文件。所有变量加载完成后重新校验镜像引用。 |

## 三、备份、恢复与巡检

| 级别 | 文件:行号 | 问题及核对依据 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P1** | `scripts/backup/backup-mysql.sh:70–98`、`scripts/ops/health-monitor.sh:71–85` | 定时备份具备 `pipefail` 和 `.part` 清理，但在生成 checksum 和完成 R2 上传之前已经发布正式文件名。巡检只检查文件名与 mtime。 | checksum 生成失败、上传失败或远端校验失败时，备份脚本退出非零，下一轮巡检仍可能报告备份正常。 | 完成密文、checksum 和启用的远端校验后再原子发布成功标记。巡检检查最近成功记录，并对上传失败单独告警。 |
| **P1** | `scripts/backup/restore-drill.sh:45–54,117–152`、`scripts/verify-fullstack.sh:105–113` | 缺少 `.sha256` 时仍允许恢复。实际断言只有失败迁移数为零、表数至少 38。Flyway 版本、发布指针和业务表计数仅打印。逐条统计 V1–V12，共 52 张 InnoDB 业务表，加 Flyway history 应为 53 张。 | 缺少 V12、业务数据为空、发布指针异常或部分业务表丢失时，仍可能输出 `PASS`。TDD 第 29 行声称的 V12、53 表断言没有实现。 | 强制校验 checksum、预期迁移版本和表集合。对照备份时记录的校验信息检查已发布菜单、来源授权、账号、会话及 `ai_request` 账本，并验证登录和目录查询。 |
| **P1** | `scripts/backup/restore-drill.sh:104–110`、`scripts/verify-fullstack.sh:107–113` | `replay_applied=true` 仅表示 SQL 命令成功执行，没有检查恢复后的撤销状态。 | 重放 SQL 更新零行、条件写错或只覆盖部分应撤销会话时，演练仍然通过。 | 在 fixture 中建立明确的待撤销会话和保留会话，重放后分别验证两者状态，并检查恢复点之后的来源撤销记录。 |
| **P1** | `scripts/backup/backup-mysql.sh:93–95` | `rclone delete` 对整个 `R2_REMOTE` 应用时间条件，没有限制为本脚本生成的备份对象。部署要求 §5.3 还规定该 bucket 保存删除和撤销审计归档。 | 备份与审计归档共用目标路径时，超过备份保留期的审计记录也会被删除，影响后续恢复重放。 | 为数据库备份分配独立 prefix，删除时限制文件模式。审计归档采用独立的 retention 策略。 |
| **P2** | `scripts/backup/restore-drill.sh:60–73,85–102` | 解密管道没有生成明文 SQL 文件，但临时 MySQL 的数据目录没有使用 tmpfs 或加密存储。`--network none` 只隔离网络。 | 恢复过程中数据库内容仍写入 Docker 数据卷。宿主机异常或清理失败时，恢复数据可能残留。 | 使用有容量预算的 tmpfs 或加密临时卷，验证清理结果。文档明确区分 SQL 流式传输与恢复数据库的存储边界。 |
| **P2** | `scripts/ops/health-monitor.sh:92–95` | `reconcile=TRUE` 与 V7、`AdmissionLedger.java:288–292` 一致。超时条件却缺少 `PENDING`，并使用秒级 `< UTC_TIMESTAMP()`。后端 `AdmissionLedger.java:388–395` 清理三个非终态且使用 `<=UTC_TIMESTAMP(6)`。 | 准入前进程中断、清理任务停滞，留下超时 `PENDING` 时，巡检可以报告零积压。 | 与后端清理条件同步，或分别统计超时 `PENDING` 和占用并发槽位的 `ADMITTED/RUNNING`，增加对应 SQL fixture。 |
| **P2** | `deploy/compose.staging.yaml:38–39,68–72`、`docs/staging-deployment/ac-neon.md:33` | 使用合成参数渲染确认，只把 `REDIS_MEM_LIMIT` 降至 `128m` 时，Redis `maxmemory` 仍为 `192mb`。`noeviction` 无法在更低的容器上限前发挥作用。Java 镜像则按 `MaxRAMPercentage=70` 设置堆，精简配置还需要验证堆外余量。 | 按 AC 的精简预算只调整容器上限时，Redis 可能先被 OOM killer 终止。AC 只记录了 MySQL 和 Redis 启动后的余量，未证明全栈负载可承受。 | 对 `REDIS_MAXMEMORY` 和容器上限做联动校验，预留 AOF、allocator 等开销。补充精简配置下全栈及迁移期间的内存验收。 |

## 四、API 契约与全栈验收

| 级别 | 文件:行号 | 问题及核对依据 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P1** | `deploy/nginx.conf:28–35`、`deploy/nginx.local.conf:25–32` | Nginx 413 的 `biz_code` 与 `ApiResult.java:20–27` 定义的 `A0100` 不一致，缺少 `timestamp` 和 `X-Request-Id` 响应头，也没有后端 CORS 处理。`recommendation-api.md:22` 仍写超限返回 400。 | 35 KiB 与超过 40 KiB 的请求分别由 Java 和 Nginx 拒绝，客户端收到不同错误结构。允许的跨域调用方也可能无法读取边缘 413。 | 统一两端的错误 envelope、追踪 Header 和允许来源的 CORS 行为，同步 API 文档。E2E 对两条路径断言完整响应。 |
| **P2** | `deploy/nginx.conf:13–16,94`、`deploy/nginx.local.conf:10–13,85` | 公开目录 GET 一律清空 `X-Request-Id`，连调用方主动传入的 ID 也会被删除。`catalog-api.md:41` 和 `CatalogCacheAdvice.java:50–70` 要求此类请求保持 `private, no-store`。 | 调用方显式携带请求 ID 查询目录时，Java 看不到该 Header，可能返回公共 ETag 和 304，并丢失调用方的追踪关联。 | 无调用方 ID 时不注入新 ID，有调用方 ID 时保留其存在性并由 Java 校验。增加带 ID 的私有缓存负向测试。 |
| **P2** | `deploy/nginx.conf:45–47,129–134`、`deploy/nginx.local.conf:40–42,117–121` | 屏蔽正则要求名称后紧跟 `/` 或路径结束，未覆盖部署要求 §3.2 中的 `/swagger-ui*`、`/v3/api-docs*`。 | `/swagger-ui.html`、`/v3/api-docs.yaml` 等路径会进入 SPA fallback，返回首页 200。当前 E2E 没有覆盖这些路径。 | 补齐文档入口及扩展名的匹配规则，并对大小写变体验证真实 404。 |
| **P2** | `deploy/nginx.conf:24–25`、`scripts/fullstack-e2e.py:470–484` | 结构化 access log 已去掉 query，但 `error_log` 仍使用原生 warn 格式。E2E 只对 JSON 行检查 IP 字段和 query。 | 请求体超限、上游连接错误等产生原生错误日志时，日志可以包含 peer 地址和原始请求行。现有断言会跳过这些非 JSON 行。 | 明确 error log 的脱敏处理，在受控错误请求中加入可识别的测试标记，对完整 stdout、stderr 检查泄露。 |
| **P2** | `scripts/fullstack-e2e.py:49–64,381–402,437–442` | HTTP helper 使用 `resp.read()` 等待完整响应结束，之后才解析 SSE。所谓断线恢复是在正常收到 `done` 后执行 GET。 | 即使代理将所有 SSE event 缓冲到最后一次性返回，或真正断线时取消传播失效，测试仍能通过。 | 使用 AI mock delay 或 barrier，逐段读取首个 `status` 和 heartbeat，在终态前主动断开，再检查 GET 恢复、取消状态和额度。 |
| **P2** | `scripts/fullstack-e2e.py:354–369,444–465` | 413 测试只检查 HTTP 状态与 `code`，没有区分实际拒绝层。空候选只检查 HTTP 200 和额度，没有检查 SSE 内容。 | Nginx 40 KiB 限制被移除、50 KiB 请求全部由 Java 拒绝，或空候选返回 SSE `error` 且未扣额度时，测试仍可通过。 | 区分边缘与 Java 413，增加 32 KiB、40 KiB 精确边界。空候选断言 `result.items=[]`、`emptyReason`、`done.state=COMPLETED` 和零 dispatch。 |
| **P2** | `scripts/fullstack-e2e.py:253–275,277–315` | Redis 停机后只检查已注销 Token 返回 401，无法证明 `SessionManager.java:72–80` 的 MySQL fallback 可正常服务有效会话。密码重置也只验证一条旧会话。 | Redis 故障时所有 Token 一律被拒，或密码重置只撤销一个设备时，AC #11 仍可能通过。 | 停 Redis 前保留一条有效会话，分别验证 200 和 `401 SESSION_REVOKED`。建立多个独立 session family 后验证密码重置全部撤销。 |
| **P2** | `scripts/fullstack-e2e.py:203–204,470–484`、`scripts/verify-fullstack.sh:17–23` | Cookie 属性断言失败时直接输出完整 `Set-Cookie`，日志脱敏检查失败后的 cleanup 又会打印容器日志。 | 认证响应异常或恰好发现日志泄密时，测试失败输出会再次暴露凭证或敏感内容。 | 错误消息只输出缺失属性、状态码和脱敏摘要。对失败日志先做过滤，再输出诊断信息。 |

## 五、交付文档与验收证据

| 级别 | 文件:行号 | 问题及核对依据 | 什么情况下会发生 | 建议怎么改 |
|---|---|---|---|---|
| **P1** | `docs/05-delivery/backend-delivery.md:47–55` | Phase 1 手册从初始化数据库账号直接跳到备份恢复，漏掉独立 Flyway migration。`init-db-users.sh` 只创建数据库和账号。 | 从空库按手册逐步执行时，恢复演练会在读取 `flyway_schema_history` 时失败。 | 补上使用已验证 API 镜像执行一次性 migration 的步骤、版本检查及失败处置，然后再备份恢复。 |
| **P2** | `docs/05-delivery/backend-delivery.md:61,69–74`、`.github/workflows/deploy.yml:44–51,81–84` | 手册允许将 `STAGING_TURNSTILE_SITE_KEY` 配置为 environment variable，但读取它的 `release` job 没有绑定 `staging` environment。另外，启用外部模型的配置说明漏掉 Java、Python 两端同步切换 `AI_PROVIDER`。 | 只在 environment 设置前端变量时构建失败。只增加外部模型凭证和许可开关时，`AiGateway.java:58`、`contracts.py:29` 仍使用 mock provider。 | 明确前端公开变量使用 repository scope。外部模型获授权后，按 AI 服务 README 同步设置两端 provider，并核实实际 registry 返回值。 |
| **P2** | `docs/staging-deployment/ac-neon.md:12–16`、`.github/workflows/ci.yml:330–334,372–385` | `compose config --quiet` 只校验配置合法性，不能证明不存在端口映射或镜像均已固定 digest。`CHANGELOG.md:15` 的全部基础镜像已固定声明也与现有 Java、Python Dockerfile 不符。 | 新增宿主机端口或改回浮动镜像后，该检查仍可通过。现有 API、AI 构建阶段已经存在未固定 digest 的基础镜像。 | 对渲染后的 Compose 做结构化断言，检查 ports、镜像引用和关键安全配置。补齐基础镜像固定或准确缩小验收声明范围。 |
| **P2** | `docs/adr/0021-unified-unprivileged-web-nginx-neon.md:1`、`docs/adr/0022-redis-auth-noeviction-and-resource-pinning-neon.md:1`、`docs/adr/0023-asymmetric-streaming-backup-and-two-phase-rollout-neon.md:1` | `git ls-tree origin/main` 确认 ADR 0021–0023 已被协作流程节点占用，与 main 上规则 4 的四位递增编号要求冲突。 | 合入后同一 ADR 编号对应两份不同决策，后续按编号检索和引用会产生歧义。 | rebase 最新 main 后重新分配未占用的 ADR 编号，并更新全部相关链接和正文引用。 |

审阅结论：需修改（CR）

— ChatGPT（Codex，-astra），审阅方二

> 协调者 Claude 代贴：Codex 在 Owner 的电脑上只读运行，没有连远程主机，也没有跑部署脚本，它没有 GitHub 权限。
