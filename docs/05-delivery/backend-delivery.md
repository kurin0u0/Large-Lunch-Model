# 全栈 CI/CD 与部署手册

## 本地验收

在仓库根目录使用 Java 21、Python 3.12、Node 22、pnpm 10、Docker Compose v2.24.4+ 和 uv 0.13.15。Docker Desktop 若只提供用户级 socket，可在当前 shell 先执行以下配置。

```sh
if [ -S "$HOME/.docker/run/docker.sock" ] && [ ! -S /var/run/docker.sock ]; then
  export DOCKER_HOST="unix://$HOME/.docker/run/docker.sock"
  export TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE=/var/run/docker.sock
fi
```

```sh
# 1. 后端单测、静态检查与 2×2 多实例并发验收
(cd services/business-api && ./mvnw -B -ntp clean verify)
(cd services/ai-service && uv sync --locked --python 3.12 && uv run --locked ruff check && uv run --locked ruff format --check && uv run --locked mypy app && uv run --locked pytest -q)
uv run --no-project --with-requirements services/enrichment/requirements.txt python -m pytest -q services/enrichment/tests
./scripts/verify-backend.sh

# 2. 前端检查、产物守卫与 E2E
(cd apps/web && pnpm install --frozen-lockfile && pnpm verify && pnpm e2e --trace off)

# 3. 本地全栈真后端联调（不依赖 Cloudflare：web Nginx+SPA + api + ai + mysql + redis(auth) + mailpit + 加密备份恢复 + 监控）
./scripts/verify-fullstack.sh
```

Maven Enforcer 在 validate 阶段要求 JDK 21。可用 `./mvnw -v` 核对实际 JVM，在 macOS 安装 JDK 21 后可运行 `export JAVA_HOME=$(/usr/libexec/java_home -v 21)`。Maven Wrapper 构建 `services/business-api/llm-bootstrap/target/business-api.jar`。Spotless 检查格式，运行 `./mvnw spotless:apply` 可修正。变更 API 后在 Maven 根目录运行 `./mvnw -DupdateOpenApi=true verify`，审阅并提交 [OpenAPI diff](../../contracts/openapi/business-api.json)。普通 verify 只对照快照，不会自动接受变化。

`./scripts/verify-backend.sh` 创建随机命名的独立 Compose project，使用现成 JAR 构建镜像，启动 MySQL 8.4、Redis 7、Mailpit，单独执行 Flyway，再运行 2 个 Java 和 2 个 FastAPI 实例（占用本机 18000、18001、18025、18080、18081）。`./scripts/verify-fullstack.sh` 则拉起真实非特权 `web`（Nginx + React SPA）+ `api` + `ai` + 带密码 `redis` + `mysql` + `mailpit`（占用本机 18088、18026），验证结构化配置断言、两阶段最小权限 DB 账号、SPA/CSP、大小写与扩展名 404 屏蔽、ETag 条件 GET 与调用方 `X-Request-Id` 私有缓存、Mailpit 真实注册登录/刷新/退出、Redis 故障回查 MySQL、逐行无缓冲 SSE 与双层 413/CORS、脱敏日志、专用账号加密备份与 tmpfs 隔离恢复演练以及监控巡检。

## 云端 CI

[ci.yml](../../.github/workflows/ci.yml) 在 PR 到 main、push 到 main 或手动运行时触发。六个 job 分别负责仓库卫生（含全部 shell/python 语法，以及非 MySQL 的 `backup.env` 优先级、`env_file.py`/`validate_staging_env.py`、`verify_db_grants.py`、`release_manager.py` 5 场景与 `RENAME COLUMN/INDEX/KEY` 单测）、enrichment、MySQL 迁移（含单源 `deploy/sql/flyway-latest-version.sql` 查询断言、真实 MySQL 8.4 上以 CI 专用直连模式运行的 `deploy/init-db-users.sh` 4 账号精确权限/列权限/role/`GRANT OPTION`/离线表/探测库清理回归、`restore-drill.sh --verify-existing-db` + `backup-mysql.sh` manifest v2 恢复 SQL 回归，以及 `scripts/ops/check-staging-config.py` 实库表清单覆盖校验）、FastAPI 质量与测试、Java 构建及多实例验收（含逐文件 `bash -n`、`deploy/compose.staging.yaml` 与 `scripts/ops/check-staging-config.py` 全量校验）、前端质量与构建守卫（含 `apps/web/Dockerfile` 独立及挂载 `deploy/nginx*.conf` 的 `nginx -t` 校验）。云端没有真实 SQLite，依赖本机数据的 invariants 自动跳过；不使用真实菜单、生产凭证或收费 provider。

## Staging 一次性准备（分两阶段）

[deploy.yml](../../.github/workflows/deploy.yml) 仅支持在 `main` 手动触发，需要受保护的 `staging` environment（限 `main` 且由 Owner 人工审批）。**注意（Owner 2026-12-25 已拍板，见 [ADR 0026](../adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md)）：公开仓库严禁注册自托管 Runner；第二阶段将把 `deploy` job 改造为「GitHub 托管 job + 受限 SSH 密钥部署」（主机 `authorized_keys` 强制 `command=` 加 `no-port-forwarding` 等限制，私钥存 `staging` environment secret），该通道改造列入第二阶段单，由第二阶段运维负责人 Gemini（`-neon`）落实。**

### Phase 1：VPS 宿主机准备（零 Cloudflare 依赖）

1. **在离线运维工作站生成备份密钥对**（私钥绝不在预发主机上生成或长期留存）：
   ```sh
   bash scripts/backup/generate-backup-keypair.sh --out-dir ./backup-keys
   ```
   将私钥离线保管，仅将公钥/证书（`backup-public.age` 或 `backup-public.crt`）上传至预发主机临时路径。
2. **审阅并运行 `deploy/bootstrap-vps.sh`**（支持 `--dry-run` 预检）：
   ```sh
   bash deploy/bootstrap-vps.sh      --deploy-user <deploy-user>      --memory-profile <4gb|2.4gb>      --backup-public-key /path/to/backup-public.crt      --ufw-preserve-existing      --install-cron
   ```
   - 核对 `x86_64` 架构、内存、磁盘、Docker Engine + Compose v2 与 SSH 密钥加固；
   - 配置 UFW 默认拒绝入站、仅放行 SSH 端口并关闭业务端口 `80/443/3000/8080/8000/3306/6379` TCP（`--ufw-preserve-existing` 保留同机原有服务的其他规则）；
   - 创建专用非 root 部署账号（锁定密码、无 sudo、加入 `docker` 组）、`/opt/large-lunch/{env,staging,backups,keys,logs}` 与 `large-lunch-edge` 网络，并校验属主与 `700`/`600` 权限；
   - 生成互异高熵凭证（含 `backup-db.env`、`monitor-db.env`），校验跨文件一致性；`api.env` 中 Phase 2 字段保持留空以确保 `AuthSettings.java` 与 `deploy/staging.sh` 均 fail closed；
   - 按 `--memory-profile` 从 `deploy/profiles/` 安装 `host.env`，并可选安装每日定时加密备份 cron。
3. **核对资源档位、启动数据库与 Redis，并执行迁移前账号初始化（仅限全新空库）**：
   先安装 `deploy/compose.staging.yaml`、`deploy/nginx.conf`、`apps/web/deploy/security-headers.conf` 到 `/opt/large-lunch/staging/`，核验 `/opt/large-lunch/env/host.env` 权限为 `600`/`400`，用 `--env-file` 显式加载该资源配置并先检查渲染后的内存上限与所选档位一致，再启动 `mysql` 与 `redis` 并执行 `--phase pre-migrate`（创建目标库、`llm_migrator`、`llm_backup` 及零表权限的 `llm_app`/`llm_monitor` 壳账号，转义库名 `_` 通配符且全部强制 `REQUIRE SSL`）：
   ```sh
   stat -c '%a %u' /opt/large-lunch/env/host.env
   API_IMAGE=local/api AI_IMAGE=local/ai WEB_IMAGE=local/web      docker compose --env-file /opt/large-lunch/env/host.env -p large-lunch-staging      -f /opt/large-lunch/staging/compose.staging.yaml config | grep -E 'mem_limit|innodb-buffer-pool-size|maxmemory'
   API_IMAGE=local/api AI_IMAGE=local/ai WEB_IMAGE=local/web      docker compose --env-file /opt/large-lunch/env/host.env -p large-lunch-staging      -f /opt/large-lunch/staging/compose.staging.yaml up -d --wait mysql redis
   bash deploy/init-db-users.sh --phase pre-migrate
   ```
   **注意**：`--phase pre-migrate` 仅用于 Flyway 尚未建表的空库。若目标库已存在 `flyway_schema_history` 或业务表，`init-db-users.sh --phase pre-migrate` 会以专用退出码 `10`（`REFUSED_PRE_MIGRATE_ALREADY_INITIALIZED`）直接拒绝执行且**不会改动**线上 `llm_app` 已有权限；在已迁移库上同步权限请先确保 `backup-db.env`/`monitor-db.env` 已存在，再直接执行第 5 步 `--phase post-migrate`（或 `--phase auto`）。
4. **使用已验证 API 镜像执行一次性 Flyway 迁移并核对版本**：
   ```sh
   API_IMAGE=<verified-api-image> AI_IMAGE=placeholder/ai WEB_IMAGE=placeholder/web      docker compose --env-file /opt/large-lunch/env/host.env -p large-lunch-staging      -f /opt/large-lunch/staging/compose.staging.yaml --profile migration run --rm --no-deps migration
   ```
   核对 `flyway_schema_history` 中 `success = 0` 为 `0` 且按 `installed_rank DESC` 查询的最新版本达到 `12`。若迁移中途失败（MySQL DDL 隐式提交），立即停止写入并按 [HLD §3](../staging-deployment/hld-neon.md#3-两阶段推进迁移与回滚边界) 部分迁移失败 runbook 处置。
5. **执行迁移后按表最小权限差量授权与负向验权**：
   ```sh
   bash deploy/init-db-users.sh --phase post-migrate
   ```
   此步骤默认强制要求 `backup-db.env` 与 `monitor-db.env` 已就位，先核验 Flyway 零失败、版本 ≥ 12 与关键闸门种子行，再以 [deploy/db-app-grants.json](../../deploy/db-app-grants.json) 为单一事实来源执行**先补后撤**差量授权（先 `GRANT` 缺失权限，再仅 `REVOKE` 多余的列/表/库/全局权限，不对在用账号先执行 `REVOKE ALL`；18 张业务表中 `security_audit` 仅 `INSERT`，`catalog_audit`/`ai_reconciliation` 为 `SELECT, INSERT`，仅 3 张表允许 `DELETE`；MySQL 授权语句无事务原子性，若中途失败脚本会自动打印实际 `SHOW GRANTS` 与恢复步骤）。权限查询使用 `mysql -N -B -r`（`--raw`）避免转义库名模式被批处理双重转义；跨库通配符探测在创建前确认候选库不存在且绝不删除既有库。（`init-db-users.sh`、`restore-drill.sh` 与 `backup-mysql.sh` 的直连/测试开关**仅在显式传入 `--ci-test-mode` 参数时生效**，未传参数设测试变量直接以退出码 `2` 拒绝；cron、`bootstrap-vps.sh` 与 `staging.sh` 永不传该参数，且 `staging.sh` 入口在任何 Docker 操作前拒绝全部测试变量。）受管 `.env` 文件须严格遵守 `KEY=VALUE` 语法（由 `scripts/ops/env_file.py` 原始字节 UTF-8 严格解码、仅按 LF 拆行校验：禁止引号、`$` 展开、反引号、反斜杠 `\`、`export` 前缀、重复 key、CR/除制表符外控制字符/U+0085/U+2028/U+2029 与空白后 `#` 行内注释，仅对 `OPENAI_MODEL_ALLOWLIST` 的非引号包裹 JSON 字符串数组例外）。后续迁移若新增业务表，须同步更新 `deploy/db-app-grants.json`（CI 实库表清单强制把关），并在发版前按流程 7.2 经 Owner 批准后重跑 `--phase post-migrate`；否则 `deploy/staging.sh` 会在迁移后、发布前拦截中止（且不触碰当前生效配置）。
6. **演练专用账号加密备份与隔离恢复**：
   运行 `scripts/backup/backup-mysql.sh`（按「进程环境变量 > `backup.env` > 默认值」生效，生成带随机后缀的密文 + `.sha256` + 强制 `manifest_version: 2` 的 `.meta.json`（无发布时用 JSON `null`）+ `latest-scheduled-success.json`，空库模式仅在实际业务表数为 `0` 时生效），再在离线工作站或隔离环境用离线私钥执行 `scripts/backup/restore-drill.sh`（文件名+hash 强绑定 `.sha256` 与 v2 `.meta.json`、tmpfs 数据目录、V12、≥ 53 表、active release/`source_policy`/账本与外键完整性校验、输出 `verification_level`，以及强制成对的 `--replay-sql` + `--replay-verify-sql` 断言）。

### Phase 2：受限 SSH 部署通道、Cloudflare 与真实 SMTP（运维负责人：Gemini `-neon`）

`AuthSettings.java`、`deploy/staging.sh` 与前端构建守卫（ADR 0020）在非 local 环境强制校验以下配置，未配置前 `api` 与生产 `web` 会 fail closed 拒绝启动/构建。第二阶段运维工作由 **Gemini（`-neon`）** 负责，按以下顺序开单推进：

1. **实现受限 SSH 部署执行通道（第二阶段单，按 Owner 2026-12-25 拍板的 [ADR 0026](../adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md)）**：
   - 将 `.github/workflows/deploy.yml` 的 `deploy` job 改为运行在 GitHub 托管的 `ubuntu-latest` + 受保护 `staging` environment（限 `main` + Owner 人工审批），绝不向公开仓库注册自托管 Runner；
   - 生成专用部署 SSH 密钥对：私钥存入 `staging` environment secret，公钥写入预发主机部署账号的 `~/.ssh/authorized_keys` 并附加强制命令与转发禁用限制（`command="/opt/large-lunch/bin/run-deploy.sh",no-port-forwarding,no-X11-forwarding,no-agent-forwarding,no-pty`）；
   - 在预发主机安装受限包装入口 `/opt/large-lunch/bin/run-deploy.sh`，仅接受并校验三个 `ghcr.io/...@sha256:` digest 后触发 `deploy/staging.sh`。
2. **既有预发主机 Phase 2 安全升级顺序（适用前提与 2a–2f 步骤）**：
   - **适用前提（`astra-R5-P2-12`）**：以下 2a–2f 顺序**仅适用于已经是本 PR 布局（服务名 `web`、命名卷、原子 `releases/` 软链）的主机**；仍运行旧版 `nginx` 栈（Compose 服务名 `nginx`、默认卷或 `last-good` 发布记录）的既有主机，须在第二阶段按实机实际状态单开升级单（先执行 [LLD §5](../staging-deployment/lld-neon.md#5-旧版环境升级与卷代理迁移说明) 卷/代理/发布记录迁移与首次完整 rollout）。第二阶段主机基线亦须开启 NTP 时间同步（在第二阶段发布序号加固落地前保证目录时间戳单调，`astra-R5-P2-4`）。
   - **步骤 2a（准备独立候选检出并核对旧脚本凭据规则，不动线上检出与 cron）**：在独立目录（如 `/opt/large-lunch/repo-candidates/<sha>`）检出同一目标 SHA 的完整仓库脚本与 helper；此时线上运行中的旧检出目录与 `/etc/cron.d/large-lunch-backup` 均保持不动。**执行 2c 前务必先在实机上核对旧备份脚本的凭据选择规则（`astra-R5-P2-13`）**：若旧脚本在 `backup-db.env` 出现后会优先使用专用账号，**在第二阶段补齐候选配置目录完整命令之前，升级一律走「在 2c 到 2d 之间暂停旧定时备份 cron（2d/2e 验证通过后再恢复或切换）」这条可执行路线**（`astra-R6-P3-6`）；
   - **步骤 2b（从候选检出预检既有受管 `.env`）**：从候选检出运行 `python3 <candidate>/scripts/ops/env_file.py check /opt/large-lunch/env/*.env`（只报文件名、行号、key 与原因，不打印值；新语法拒绝引号、`$`、反引号、反斜杠 `\`、`export`、重复 key、CR/非制表控制字符/Unicode 行分隔符 U+0085/U+2028/U+2029 与空白后 `#` 行内注释），全部通过后再继续；
   - **步骤 2c（从候选检出补齐专用账号配置）**：按 2a 核对结果（旧脚本优先读 `backup-db.env` 时已暂停旧 cron），运行 `bash <candidate>/deploy/bootstrap-vps.sh --skip-ufw --deploy-user <deploy-user> --memory-profile 2.4gb` 补齐缺失的 `backup-db.env` 与 `monitor-db.env`（不覆盖既有 env 文件，并确认 `host.env` 满足 `REDIS_MAXMEMORY <= REDIS_MEM_LIMIT - 32 MiB`）；
   - **步骤 2d（经 Owner 批准执行改库，流程 7.2 高危操作）**：从候选检出运行 `bash <candidate>/deploy/init-db-users.sh --phase post-migrate`，以先补后撤方式创建并校验全部 4 个最小权限账号（强制 `mysql.user` 仅含 `%` 且无匿名账号）；
   - **步骤 2e（从候选检出手动验证新版备份与巡检）**：手动运行一次 `bash <candidate>/scripts/backup/backup-mysql.sh` 与 `bash <candidate>/scripts/ops/health-monitor.sh`，确认专用 `llm_backup`/`llm_monitor` 链路、绝对路径 `BACKUP_DIR` 与状态文件全部成功；
   - **步骤 2f（一次性切换线上检出与 cron）**：验证全部通过后，一次性将线上检出软链与 `/etc/cron.d/large-lunch-backup` 切换到新版本。**切换失败回退方式**：若步骤 2e 手动验证失败或步骤 2f 切换异常，保持或将线上检出软链与 `/etc/cron.d/large-lunch-backup` 切回原封未动的旧检出目录即可恢复旧入口（若 2c 期间暂停了旧 cron，需同步恢复对应 cron）。
3. 在 GitHub **Repository Variables**（`STAGING_TURNSTILE_SITE_KEY` 必须为仓库级变量，因 `release` job 未绑定 `staging` environment）设置公开变量 `STAGING_TURNSTILE_SITE_KEY`（live Turnstile site key，不可使用 `^[123]x0+[A-F]{2}$` 测试 key）以及 `STAGING_PUBLIC_HEALTH_URL`（如 `https://<staging-host>/healthz`，启用 `tunnel.env` 时必填，也可写在 `tunnel.env` 中供 `deploy/staging.sh` 做端到端外部 HTTPS 探活）。
4. 在预发主机 `/opt/large-lunch/env/` 补齐以下权限为 `600` 的配置：

| 文件 | 必填配置 |
| --- | --- |
| `mysql.env` | `MYSQL_DATABASE`、`MYSQL_ROOT_PASSWORD`（仅数据库容器与一次性初始化使用） |
| `redis.env` | `REDIS_PASSWORD`（仅 Redis 容器使用，通过受限配置文件开启 `requirepass`） |
| `migration.env` | `DB_NAME`、`DB_MIGRATION_USER`、`DB_MIGRATION_PASSWORD`（仅目标 schema 迁移权限） |
| `backup-db.env` | `DB_NAME`、`DB_BACKUP_USER`、`DB_BACKUP_PASSWORD`（仅 `backup-mysql.sh` 使用） |
| `monitor-db.env` | `DB_NAME`、`DB_MONITOR_USER`、`DB_MONITOR_PASSWORD`（仅 `health-monitor.sh` 读 `ai_request`） |
| `api.env` | `DB_NAME`、`DB_APP_USER`、`DB_APP_PASSWORD`、`REDIS_PASSWORD`、`JWT_SIGNING_SECRET`、`JWT_KEY_ID`、`AUTH_ALLOWED_ORIGINS`（`https://...`）、`TURNSTILE_ALLOWED_HOSTNAMES`、`TURNSTILE_SECRET_KEY`、`MAIL_FROM_ADDRESS`、`SMTP_HOST`、`SMTP_PORT`、`SMTP_USERNAME`、`SMTP_PASSWORD` 与两端共享服务配置 |
| `ai.env` | 两端共享服务配置。仅批准来源授权（D3）后同步将 **`api.env` 与 `ai.env` 两端** `AI_PROVIDER` 切换为外部 provider（如 `openai`），并在 `ai.env` 增加 `AI_ALLOW_EXTERNAL=true`、`OPENAI_API_KEY`、`OPENAI_MODEL`、`OPENAI_MODEL_ALLOWLIST`（详见 [AI 服务 README](../../services/ai-service/README.md)） |
| `host.env` | 可选，从 `deploy/profiles/host-{4gb,2.4gb}.env` 选用，保持 `REDIS_MAXMEMORY` 至少低于 `REDIS_MEM_LIMIT` 32 MiB |
| `tunnel.env` | `TUNNEL_TOKEN`（Phase 2 启用 Cloudflare Tunnel，origin 指向 `http://nginx:8080`） |
| `backup.env` | `BACKUP_CRYPTO`、`BACKUP_PUBLIC_KEY`、`BACKUP_DIR`、`LOCAL_RETENTION_DAYS`；Phase 2 补充专用前缀 `R2_REMOTE=r2:llm-staging-backups/mysql`（与审计归档前缀隔离） |

两端共享配置是互不相同的 `JAVA_TO_AI_TOKEN`、`AI_TO_JAVA_TOKEN`（每项 ≥ 32 bytes 且与 `JWT_SIGNING_SECRET` 互异）及一致的 `AI_PROVIDER`（默认 `mock`）。详见[认证配置](../03-specs/api/auth-api.md)及 [provider 限制](../../services/ai-service/README.md)。

Flyway 独立迁移与非 local 业务连接要求 MySQL TLS（`sslMode=REQUIRED`），跨主机部署应配置信任链并启用 `VERIFY_IDENTITY`。代理网段默认 `172.30.83.0/28`（`web`/`nginx` 为 `.2`，`api` 为 `.3`），Tunnel 入口内网默认 `172.30.84.0/28`（`cloudflared` 为 `.2`，`web` 为 `.3`），如与宿主机冲突需同步调整 Compose、Nginx `geo` 与 Tomcat 可信代理表达式。

## 发布、回退与例行运维

1. 在第二阶段完成受限 SSH 部署通道单后，于 GitHub Actions 手动触发 **Deploy stack to staging**。`release` job 校验同一 SHA 的 `main` push CI 成功，运行 Maven 与 2×2 后端验收、`linux/amd64` live `web` 构建与 `nginx -t`，推三镜像至 GHCR 并输出 `@sha256:` digest。
2. 经 `staging` environment 人工审批后，托管 job 通过受限 SSH 触发 [deploy/staging.sh](../../deploy/staging.sh) 获取宿主排他锁，校验三镜像 digest、全部 `.env` 权限与属主、`REDIS_MAXMEMORY` 余量、跨文件凭证与 `backup-db.env` 库名一致性，调用 `scripts/ops/validate_staging_env.py` 执行与 `AuthSettings.java`/`application.yml`（含 `SMTP_USERNAME`）等价的预检并生成 `cors-origins.conf`，通过 MySQL/Redis 双卷与旧记录守卫后将 4 份配置与 3 枚 digest（`images.env`）写入不可变候选目录 `/opt/large-lunch/staging/releases/rel-...`；拉镜像、部署前加密备份（`BACKUP_PREFIX=pre` + 随机 `--run-id`，独立状态不覆盖定时备份，并由 `scripts/backup/verify_backup_artifact.py` 核验 `latest-pre-success.json` 中的 `run_id`、归档/`.sha256`/`.meta.json` 与目标库无误后再进入迁移）、`db-ops.lock` 下一次性 `migration`（`compose.staging.yaml` 已固定 `DB_PORT=3306`）、按 `installed_rank DESC` 核对 Flyway 版本与零失败，以及 `llm_app` 精确集合权限校验（零缺权、零多余表/库/全局权与 `GRANT OPTION`）全部在候选目录执行——**进入 `rollout()` 前任一步失败均保持原生效指针 `/opt/large-lunch/staging/current` 不动**。
3. 滚动更新 `ai`、`api`、`web`，在 `web` 内执行全栈冒烟（含扩展名 404 屏蔽与安全头），并在存在 `tunnel.env` 时 `--force-recreate` 启动 `cloudflared`、显式检查退出码与稳定性并强制执行 `STAGING_PUBLIC_HEALTH_URL` 外部 HTTPS 冒烟（`/healthz`、`/api/v1/restaurants`、`/actuator/health` 404）；全部通过后以单次原子 `rename(2)` 将 `current` 指向新 release 并保留完整上一版 `previous`。任一步失败且存在完整上一版 `current` 时，校验完整性后恢复该版全部 4 份配置与 3 枚 digest 并重跑完整冒烟（拒绝不完整回滚记录；任务仍标红）；发布前由 `deploy/release_manager.py` 预检 `current` 与 `previous` 链接有效性；晋升返回非 0 时先经 `release_manager.py reconcile-promotion` 对账提交点（`current` 已指向候选版时须同时核对 `previous` 等于晋升前 `current` 且不存在 `.promotion-recovery-needed` 才按已晋升处理；否则先读双链、仅修复不一致的链接并重读核对，写失败记 WARNING，重读仍不一致才写 `.promotion-recovery-needed` 并报错退出）。rollout 开始前写入持久 `.deploy-in-progress` 标记（记录 `prior_current`/`prior_previous` 与兼容旧字段 `previous`，晋升或回滚成功后在主流程与 EXIT trap 中按候选身份幂等清除，清除失败打印 `ERROR`；下次 preflight 发现残留标记时先严格校验标记完整性（若 `.deploy-in-progress` 损坏、不可读、缺合法候选或 `prior_*` 不完整，preflight 会不动任何链接、不删该标记，写入 `.promotion-recovery-needed` 并中止部署，需人工核对在跑容器与 `current`/`previous` 软链及中断候选状态后，再移除 `.deploy-in-progress` 与 `.promotion-recovery-needed`）；校验通过后按 `prior_current`/`prior_previous` 核对或修复双链、对非 `current` 候选目录原位写 `.failed-release` 并原子写入且重读确认 `.last-unrecovered-failed` 后再删除进行中标记，`health-monitor.sh` 亦持续对 `.last-unrecovered-failed`、损坏/超时 `.deploy-in-progress`、`.promotion-recovery-needed` 及辅助脚本配置失败告警且不提前退出）；`INT`/`TERM`/`HUP`/`PIPE` 统一以 `128+sig` 触发 EXIT trap（`attempt_rollback_once` 先进入 `ROLLBACK_IN_PROGRESS=true` 再置 `ROLLBACK_ATTEMPTED=true` 消除回滚入口信号窗口；若中断落在晋升期间则先调用 `reconcile-promotion` 对账提交点再决定是否回滚）；所有回滚路径（主流程失败与信号/EXIT trap）均在 `attempt_rollback_once` 零输出前将 stdout/stderr 重定向至宿主机回滚日志 `/opt/large-lunch/logs/deploy-rollback.log`（`$LUNCH_ROOT/logs/deploy-rollback.log`）防止 SSH 断开触发 SIGPIPE/EIO，排查回滚过程请查看该宿主机日志（不再输出到部署 job 屏幕）。rollout 之前失败直接删除候选目录；仅当回滚成功才改名为 `releases/failed-rel-*` 留存最近 2 个；无上一版或回滚失败时候选目录留在原路径并写入 `.failed-release` 标记与 `.last-unrecovered-failed`；`.promotion-recovery-needed` 存在或 `.deploy-in-progress` 不可解析时独立 `prune` 直接拒绝退出，正常清理同时保护进行中候选目录及任何晚于 `current` 的原位失败目录，仅当更新版本晋升为 `current` 后才解除保护并严格校验删除结果。
4. 在预发主机配置每日 cron（澳洲时间凌晨 03:00）运行 `scripts/backup/backup-mysql.sh`，每 5–15 分钟运行 `scripts/ops/health-monitor.sh`，并按[上线要求](deployment-requirements.md)留存公网端口扫描、真实邮件、live Turnstile、SSE 与 R2 恢复演练证据。
