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

`./scripts/verify-backend.sh` 创建随机命名的独立 Compose project，使用现成 JAR 构建镜像，启动 MySQL 8.4、Redis 7、Mailpit，单独执行 Flyway，再运行 2 个 Java 和 2 个 FastAPI 实例（占用本机 18000、18001、18025、18080、18081）。`./scripts/verify-fullstack.sh` 则拉起真实非特权 `web`（Nginx + React SPA）+ `api` + `ai` + 带密码 `redis` + `mysql` + `mailpit`（占用本机 18088、18026），验证最小权限 DB 账号、SPA/CSP、大小写不敏感 404 屏蔽、ETag 条件 GET、Mailpit 真实注册登录/刷新/退出、Redis 故障回查 MySQL、真实 SSE、脱敏 JSON 日志、非对称加密备份与隔离恢复演练以及监控巡检。

## 云端 CI

[ci.yml](../../.github/workflows/ci.yml) 在 PR 到 main、push 到 main 或手动运行时触发。六个 job 分别负责仓库卫生（含全部 shell/python 语法）、enrichment、MySQL 迁移、FastAPI 质量与测试、Java 构建及多实例验收（含 `deploy/compose.staging.yaml` 校验）、前端质量与构建守卫（含 `apps/web/Dockerfile` 与 `deploy/nginx*.conf` 的 `nginx -t` 校验）。云端没有真实 SQLite，依赖本机数据的 invariants 自动跳过；不使用真实菜单、生产凭证或收费 provider。

## Staging 一次性准备（分两阶段）

[deploy.yml](../../.github/workflows/deploy.yml) 仅支持在 `main` 手动触发。需要为仓库创建受保护的 `staging` environment，限制到 `main` 并由负责人审批。目标机为 Linux x86_64（`amd64`，建议 ≥ 4 GB RAM），专用 self-hosted runner 增加 `large-lunch-staging` label，配置为只允许受信任的部署 workflow 使用。禁止让非受信任的 PR 使用部署 runner。无专用 runner 时不要触发发布。

### Phase 1：VPS 宿主机准备（零 Cloudflare 依赖）

1. 在目标 VPS 上审阅并运行 `deploy/bootstrap-vps.sh`（支持 `--dry-run` 预检）：
   - 核对 `x86_64` 架构、内存、磁盘、Docker Engine + Compose v2 与 SSH 密钥登录；
   - 配置 UFW 默认拒绝入站、仅放行 SSH 端口，关闭 `80/443/3000/8080/8000/3306/6379` 全部公网业务端口；
   - 创建 `/opt/large-lunch/{env,staging,backups,keys,logs}` 与独立 `large-lunch-edge` Docker 网络；
   - 生成 `600` 权限且互不相同的随机凭证文件（绝不覆盖已有文件），并生成非对称备份加密密钥对（**务必将私钥拷贝到离线密码管理器后从 VPS 删除**）。
2. 启动数据库与带密码 Redis，并用 `deploy/init-db-users.sh` 初始化最小权限账号（`llm_migrator` 仅目标 schema DDL/DML，`llm_app` 仅 `SELECT/INSERT/UPDATE/DELETE`，两者均强制 `REQUIRE SSL`）：

```sh
API_IMAGE=local/api AI_IMAGE=local/ai WEB_IMAGE=local/web \
  docker compose -p large-lunch-staging -f deploy/compose.staging.yaml up -d --wait mysql redis
LUNCH_COMPOSE_FILE=$PWD/deploy/compose.staging.yaml bash deploy/init-db-users.sh
```

3. 首次安装 `deploy/compose.staging.yaml`、`deploy/nginx.conf`、`apps/web/deploy/security-headers.conf` 到 `/opt/large-lunch/staging/` 后，即可演练本地加密备份与隔离恢复（`scripts/backup/backup-mysql.sh` + `scripts/backup/restore-drill.sh`）。

### Phase 2：接入 Cloudflare 与真实 SMTP（触发正式 Staging 上线）

`AuthSettings.java` 与前端构建守卫（ADR 0020）在非 local 环境强制校验以下配置，未配置前 `api` 与生产 `web` 会 fail closed 拒绝启动/构建：

1. 在 GitHub 仓库/环境 Variables 设置公开变量 `STAGING_TURNSTILE_SITE_KEY`（live Turnstile site key，非 `1x0000...` 测试 key）。
2. 在 VPS `/opt/large-lunch/env/` 补齐以下权限为 `600` 的配置：

| 文件 | 必填配置 |
| --- | --- |
| `mysql.env` | `MYSQL_DATABASE`、`MYSQL_ROOT_PASSWORD`（仅数据库容器使用） |
| `redis.env` | `REDIS_PASSWORD`（仅 Redis 容器使用，强制开启 `requirepass`） |
| `migration.env` | `DB_NAME`、`DB_MIGRATION_USER`、`DB_MIGRATION_PASSWORD`（仅目标 schema 迁移权限） |
| `api.env` | `DB_NAME`、`DB_APP_USER`、`DB_APP_PASSWORD`、`REDIS_PASSWORD`、`JWT_SIGNING_SECRET`、`JWT_KEY_ID`、`AUTH_ALLOWED_ORIGINS`（`https://...`）、`TURNSTILE_ALLOWED_HOSTNAMES`、`TURNSTILE_SECRET_KEY`、`MAIL_FROM_ADDRESS`、`SMTP_HOST`、`SMTP_PORT`、`SMTP_USERNAME`、`SMTP_PASSWORD` 与两端共享服务配置 |
| `ai.env` | 两端共享服务配置。仅批准外部模型后增加 `AI_ALLOW_EXTERNAL=true`、`OPENAI_API_KEY`、`OPENAI_MODEL`、`OPENAI_MODEL_ALLOWLIST` |
| `tunnel.env` | `TUNNEL_TOKEN`（Phase 2 启用 Cloudflare Tunnel，origin 指向 `http://nginx:8080`） |
| `backup.env` | `BACKUP_CRYPTO`、`BACKUP_PUBLIC_KEY`、`BACKUP_DIR`、`LOCAL_RETENTION_DAYS`；Phase 2 补充 `R2_REMOTE=r2:llm-staging-backups` |

两端共享配置是互不相同的 `JAVA_TO_AI_TOKEN`、`AI_TO_JAVA_TOKEN`（每项 ≥ 32 bytes 且与 `JWT_SIGNING_SECRET` 互异）及 `AI_PROVIDER=mock`。详见[认证配置](../03-specs/api/auth-api.md)及 [provider 限制](../../services/ai-service/README.md)。

Flyway 独立迁移与非 local 业务连接要求 MySQL TLS（`sslMode=REQUIRED`），跨主机部署应配置信任链并启用 `VERIFY_IDENTITY`。代理网段默认 `172.30.83.0/28`（`web`/`nginx` 为 `.2`，`api` 为 `.3`），如与宿主机冲突需同步调整 Compose 与 Tomcat 可信代理表达式。

## 发布、回退与例行运维

1. GitHub Actions 中手动触发 **Deploy stack to staging**。先查同一 SHA 的 `main` push CI 必须成功，再运行 Maven 验收、2×2 后端验收与 `linux/amd64` live `web` 构建及 `nginx -t`，将 `api`、`ai`、`web` 三个不可变镜像推至 GHCR 并输出 `@sha256:` digest。
2. `staging` environment 审批后，[deploy/staging.sh](../../deploy/staging.sh) 在 VPS 校验三个 digest 及 `env/*.env` 权限为 `600`/`400`，安装配置，拉取镜像，先执行 `mysqldump` + `gzip -t` 备份，再运行一次性 `migration` 容器。任一步失败即中止切换。
3. 滚动更新 `ai`、`api`、`web`，在 `web` 内执行全栈 smoke（`/healthz`、`/` SPA HTML + CSP/安全头、`/theme-init.js`、`/api/v1/restaurants`、`/api/v1/agents` 以及大小写变体的 `/internal` `/actuator` `/swagger-ui` `/v3/api-docs` `/doc.html` `/mockServiceWorker.js` 404 检查）。成功后原子写入三行 digest 到 `/opt/large-lunch/staging/last-good`，并在存在 `tunnel.env` 时确保 `cloudflared` 运行；失败且有历史 `last-good` 时自动回退三镜像（任务仍标红）。
4. 在 VPS 配置每日 cron（澳洲时间凌晨 03:00）运行 `scripts/backup/backup-mysql.sh`，每 5–15 分钟运行 `scripts/ops/health-monitor.sh`，并按[上线要求](deployment-requirements.md)留存公网端口扫描、真实邮件、live Turnstile、SSE 与 R2 恢复演练证据。
