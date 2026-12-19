# 后端 CI/CD 与部署手册

## 本地验收

在仓库根目录使用 Java 21、Python 3.12、Docker Compose v2.24.4+ 和 uv 0.13.15。Docker Desktop 若只提供用户级 socket，可在当前 shell 先执行以下配置。

```sh
if [ -S "$HOME/.docker/run/docker.sock" ] && [ ! -S /var/run/docker.sock ]; then
  export DOCKER_HOST="unix://$HOME/.docker/run/docker.sock"
  export TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE=/var/run/docker.sock
fi
```

```sh
(cd services/business-api && ./mvnw -B -ntp clean verify)
(cd services/ai-service && uv sync --locked --python 3.12 && uv run --locked ruff check && uv run --locked ruff format --check && uv run --locked mypy app && uv run --locked pytest -q)
uv run --no-project --with-requirements services/enrichment/requirements.txt python -m pytest -q services/enrichment/tests
./scripts/verify-backend.sh
```

Maven Enforcer 在 validate 阶段要求 JDK 21。可用 `./mvnw -v` 核对实际 JVM，在 macOS 安装 JDK 21 后可运行 `export JAVA_HOME=$(/usr/libexec/java_home -v 21)`。Maven Wrapper 构建 `services/business-api/llm-bootstrap/target/business-api.jar`。Spotless 检查格式，运行 `./mvnw spotless:apply` 可修正。变更 API 后在 Maven 根目录运行 `./mvnw -DupdateOpenApi=true verify`，审阅并提交 [OpenAPI diff](../../contracts/openapi/business-api.json)。普通 verify 只对照快照，不会自动接受变化。

验收脚本创建随机命名的独立 Compose project，使用现成 JAR 构建镜像，启动 MySQL 8.4、Redis 7、Mailpit，单独执行 Flyway，再运行 2 个 Java 和 2 个 FastAPI 实例。全部使用合成菜单和 mock provider，本机需空出 18000、18001、18025、18080、18081。退出时清理该 project 的容器和测试卷。测试会检查同一用户多个 tab、全局并发、重复 key、跨用户隔离、取消、迟到 usage、目录变更和无候选路径。

## 云端 CI

[ci.yml](../../.github/workflows/ci.yml) 在 PR 到 main、push 到 main 或手动运行时触发。五个 job 分别负责仓库卫生、enrichment、MySQL 迁移、FastAPI 质量与测试、Java 构建及多实例验收。云端没有真实 SQLite，依赖本机数据的 invariants 自动跳过。云端 CI 不使用真实菜单、生产凭证或收费 provider。

## Staging 一次性准备

[deploy.yml](../../.github/workflows/deploy.yml) 仅支持在 main 手动触发。需要为仓库创建受保护的 `staging` environment，限制到 main 并由负责人审批。目标机为 Linux x64，专用 self-hosted runner 增加 `large-lunch-staging` label，配置为只允许受信任的部署 workflow 使用。禁止让非受信任的 PR 使用部署 runner。无专用 runner 时不要触发发布。

目标机需安装 Docker 与 Compose，部署账户可写 `/opt/large-lunch`。预建仅供受信 Tunnel 使用的 `large-lunch-edge` network，Tunnel 的 origin 为 `http://nginx:80`。代理网段默认 `172.30.83.0/28`，如与宿主机冲突，须同步调整 Compose 中 Nginx、API 地址和 Tomcat 的可信代理表达式。只信任经过 Cloudflare 的客户端地址。配置中没有公网端口映射。

Flyway 独立迁移与非 local 业务连接要求 MySQL TLS（`sslMode=REQUIRED`），未启用 TLS 的目标会连接失败。该模式不验证服务端身份，跨主机部署应配置信任链并启用 `VERIFY_IDENTITY`。仅 local profile 允许取回公钥。

在 `/opt/large-lunch/env` 分别创建以下权限为 600 的文件。运行时生成互不相同的随机凭证，不能复制本地默认值。仅向需要的服务注入各自凭证。

| 文件 | 配置 |
| --- | --- |
| `mysql.env` | `MYSQL_DATABASE`、`MYSQL_ROOT_PASSWORD`，只供数据库容器使用 |
| `migration.env` | `DB_NAME`、`DB_MIGRATION_USER`、`DB_MIGRATION_PASSWORD`，仅目标 schema 的迁移权限 |
| `api.env` | `DB_NAME`、`DB_APP_USER`、`DB_APP_PASSWORD`、`JWT_SIGNING_SECRET`、`AUTH_ALLOWED_ORIGINS`、`TURNSTILE_ALLOWED_HOSTNAMES`、`TURNSTILE_SECRET_KEY`、`MAIL_FROM_ADDRESS`、`SMTP_HOST`、`SMTP_PORT`、`SMTP_USERNAME`、`SMTP_PASSWORD` 和两端共享的服务配置 |
| `ai.env` | 两端共享的服务配置。只有批准使用外部模型后，才在此文件增加 `AI_ALLOW_EXTERNAL=true` 与 `OPENAI_API_KEY`，切换快照时同步更新 `OPENAI_MODEL` 与 JSON 数组 `OPENAI_MODEL_ALLOWLIST` |

两端共享的配置是两个不同方向的 `JAVA_TO_AI_TOKEN`、`AI_TO_JAVA_TOKEN` 及 `AI_PROVIDER=mock`。服务端 JWT 和两枚内部 token 每项至少 32 bytes 且相互独立。详见[认证配置](../03-specs/api/auth-api.md)及 [provider 限制](../../services/ai-service/README.md)。

首次部署前在目标机从已审核的 checkout 中单独启动数据库，再由 DBA 在目标 schema 初始化迁移用户和应用用户。应用用户只授予 SELECT、INSERT、UPDATE、DELETE。不要使用镜像自动创建并授予全部 schema 权限的应用用户。占位 image 变量只用于解析 Compose 配置，以下命令只启动数据库与 Redis。

```sh
API_IMAGE=local/api AI_IMAGE=local/ai docker compose -p large-lunch-staging -f deploy/compose.staging.yaml up -d --wait mysql redis
```

## 发布与回退

1. GitHub Actions 中选择 **Deploy backend to staging**。先查同一 SHA 的 main push CI 必须成功，再运行 Maven 验收与双实例测试。将同一对已测试镜像推送到 GHCR，记录完整 digest。
2. environment 审批后，[staging.sh](../../deploy/staging.sh) 在 VPS 上拉取镜像。先 `mysqldump --single-transaction`，用 `gzip -t` 校验备份，再运行独立 migration。任一步失败都会阻断后续切换。API 容器关闭 Flyway。
3. 更新 API 和 AI，检查健康状态，重建 Nginx，再检查目录、agent registry 和内部路径的 404。成功后将两个 digest 写入 `/opt/large-lunch/staging/last-good`。应用部署失败且有上次成功记录时自动尝试恢复旧镜像，任务仍标红。首次发布失败没有旧镜像可回退。数据库迁移须保持向前兼容。
4. 该流程会重建容器，可能有短暂中断。它只保留主机上的发布前逻辑备份。仍需配置加密异地备份与保留策略，执行恢复演练，并按[上线要求](deployment-requirements.md)独立完成真实邮件、live Turnstile、Tunnel、来源授权和真实模型 smoke。没有自动发布到 production 的任务。
