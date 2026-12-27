# Spec：全栈云部署与运维工程（Phase 1，Neon）

- 节点：`staging-deployment`。上一个节点是 [frontend-web](../frontend-web/spec-opus.md)。
- 日期：2026-12-21（CR 修订：2026-12-25，Australia/Sydney）
- 依据：[tech-stack-requirements.md](../../tech-stack-requirements.md)、[VPS 与 Cloudflare 部署要求](../05-delivery/deployment-requirements.md)、[CI/CD 与部署手册](../05-delivery/backend-delivery.md)、[ADR 0016](../adr/0016-csr-spa-opus.md)、[ADR 0020](../adr/0020-production-build-guards-opus.md)、[auth-api.md](../03-specs/api/auth-api.md)、[Agent 交付规则](../00-workflow/agent-workflow.md)。

## 1. 目标

面向单台 Linux x86_64 预发主机，在**不依赖 Cloudflare 账号且不放宽任何生产安全守卫**的前提下，补齐仓库侧全部云部署、加密备份恢复、宿主机加固与真后端全栈联调工程（Phase 1），并为接入 Cloudflare、真实发信及经 Owner 拍板的安全部署通道（Phase 2）留好平滑开关：

1. 将 React CSR SPA 前端（`apps/web`）纳入容器构建与 staging 编排，与边缘 Nginx 反代统一为单一非特权容器，隔离 Tunnel 可信来源、对齐 413/CORS 契约并保留调用方 `X-Request-Id` 语义（[ADR 0024](../adr/0024-unified-unprivileged-web-nginx-neon.md)）。
2. 将本节点管理的部署 Compose 与 `apps/web/Dockerfile` 外部基础镜像固定为多架构 digest，使用受限配置文件开启 Redis `requirepass`（命令行零密码）并维持 `noeviction`，配套版本化内存预算模板（`4gb` / `2.4gb`）、`read_only` 与 `cap_drop: ["ALL"]`（[ADR 0025](../adr/0025-redis-auth-noeviction-and-resource-pinning-neon.md)）。
3. 升级 `.github/workflows/deploy.yml`、`deploy/staging.sh` 与 `.github/workflows/ci.yml`：三镜像 `@sha256:` digest 构建与发布、加密部署前备份、配置与镜像联动回滚、Tunnel 就绪纳入发布成功条件、宿主机互斥锁与 CI 结构化配置校验（`scripts/ops/check-staging-config.py`）。
4. 补齐宿主机基线脚本（`deploy/bootstrap-vps.sh`，含部署账号、属主、cron、内存档与保留同机服务的 UFW 模式；Phase 2 字段留空严格 fail closed）、最小权限四账号初始化脚本（`deploy/init-db-users.sh`：`llm_migrator`、按表授权的 `llm_app`、专用 `llm_backup` 与 `llm_monitor`，转义库名通配符且均强制 `REQUIRE SSL`）、离线密钥生成与非对称流式加密备份恢复套件（`scripts/backup/`）以及轻量巡检告警脚本（`scripts/ops/health-monitor.sh`）（[ADR 0026](../adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md)）。
5. 提供可重复执行的本地全栈真后端联调套件（`compose.fullstack.local.yaml` + `scripts/verify-fullstack.sh` + `scripts/fullstack-e2e.py`），逐项验证不依赖 Cloudflare 的本地联调验收项。

## 2. 范围

| 交付物 | 作用 |
| --- | --- |
| `apps/web/Dockerfile`、`apps/web/.dockerignore` | 多阶段构建 React SPA（保留 ADR 0020 生产守卫与 `pnpm check:dist`）+ 非特权 Nginx 1.30.6 运行时（内置独立 `/healthz` 配置与默认 CORS 片段） |
| `deploy/nginx.conf`、`deploy/nginx.local.conf`、`deploy/cors-origins.local.conf` | 统一边缘 Nginx：固定 `cloudflared` 可信 IP 校验、SPA 路由、安全头与 CSP、扩展名完整覆盖的大小写 404 屏蔽、SSE 无缓冲与同构 JSON 413 + CORS、调用方 `X-Request-Id` 透传、脱敏 JSON 日志 |
| `deploy/compose.staging.yaml`、`deploy/profiles/host-*.env` | 多架构固定 digest、零宿主机端口、内部 `ingress` 网络隔离 Tunnel、Redis 配置文件鉴权、4 GB / 2.4 GB 内存档模板、`migration` 与 `tunnel` profile |
| `deploy/staging.sh`、`.github/workflows/deploy.yml`、`.github/workflows/ci.yml`、`scripts/ops/check-staging-config.py` | 宿主部署锁、跨文件凭证与占位值拦截、旧卷/旧代理升级保护、加密部署前备份、镜像+配置原子回滚、Tunnel 就绪校验、CI 结构化断言 |
| `deploy/bootstrap-vps.sh`、`deploy/init-db-users.sh`、`deploy/db-app-grants.json` | 宿主机基线/部署账号/属主/cron/UFW 同机安全模式/白名单 env 模板；`db-app-grants.json` 作为 `llm_app` 授权与排除表的单一事实来源；四类最小权限 DB 账号（转义 `_` 通配符、就绪库拒绝 `pre-migrate`、零 argv 密码、正负向 TLS 与权限码验权） |
| `scripts/backup/generate-backup-keypair.sh`、`backup-mysql.sh`、`restore-drill.sh` | 离线工作站密钥生成；专用 `llm_backup` 加密流式备份 + `.sha256`/`.meta.json`/校验后原子发布 `latest-success.json` + 严格限定范围的 R2 清理；`--network none` + `--tmpfs /var/lib/mysql` 隔离恢复演练与重放验证 |
| `scripts/ops/health-monitor.sh` | 专用 `llm_monitor` 账号巡检容器健康、`/healthz` 与 `/api/v1/restaurants`、磁盘 < 20%、成功标记+`.sha256` 备份新鲜度与 `PENDING`/`ADMITTED`/`RUNNING` 微秒级超时租约 |
| `compose.fullstack.local.yaml`、`scripts/verify-fullstack.sh`、`scripts/fullstack-e2e.py` | 本地 `APP_ENV=local` 全栈真后端联调 + 加密备份恢复演练 + 巡检告警双路径 |

## 3. 不做什么（Phase 2 边界）

- 不改业务 Java / Python / React 业务逻辑代码、不新增或修改 Flyway 迁移、不改 OpenAPI 快照（仅同步 `docs/03-specs/api/recommendation-api.md` 中对 32 KiB 413 现状的文档口径）。
- **不放宽任何安全启动守卫**：不绕过 `AuthSettings.java` 与 ADR 0020 生产守卫，也不开放公网 `80/443` 端口。
- **第二阶段部署执行通道与负责人（Owner 2026-12-25 拍板）**：
  - 部署执行通道采用「GitHub 托管 job + 受限 SSH 密钥部署」（主机 `authorized_keys` 使用 `command=` 与 `no-port-forwarding` 等限制，私钥存放在受保护 `staging` environment secret，见 [ADR 0026](../adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md)）；**本单不实现该通道，也不要给公开仓库注册自托管 Runner**，仅在 `.github/workflows/deploy.yml` 加注释说明，通道改造列入第二阶段单。
  - **第二阶段运维负责人：Gemini（`-neon`）**。
- 不在本节点开通 Cloudflare Tunnel / WAF / Rate Limiting / live Turnstile / R2 桶、真实 SMTP 发信域名或外部付费 LLM Key，也不修改后端目录的 `services/business-api/Dockerfile` 与 `services/ai-service/Dockerfile`。
- 不公开发布未经授权的真实采集菜单（D3 确认前 staging 仅使用合成数据与 `AI_PROVIDER=mock`）。

## 4. 数据与接口变更

无数据库表结构、Flyway 迁移或公开业务 API 行为变更（详见 [API 说明](api-neon.md)）：
- 边缘容器新增仅用于容器探活的 `GET /healthz`（`200 text/plain "ok
"`）；
- `POST /api/v1/recommendations/stream` 超过 40 KiB 时由 Nginx `@request_too_large` 返回与 Java `ApiResult` 完全同构的 JSON `413 REQUEST_TOO_LARGE`（`biz_code=A0100`、`timestamp`、`X-Request-Id` 与允许来源 CORS）；
- Staging 环境文件目录新增 `redis.env`、`backup-db.env`、`monitor-db.env` 及可选 `host.env` / `backup.env` / `tunnel.env`。
