# Spec：全栈云部署与运维工程（Phase 1，Neon）

- 节点：`staging-deployment`。上一个节点是 [frontend-web](../frontend-web/spec-opus.md)。
- 日期：2026-12-21（Australia/Sydney）
- 依据：[tech-stack-requirements.md](../../tech-stack-requirements.md)、[VPS 与 Cloudflare 部署要求](../05-delivery/deployment-requirements.md)、[CI/CD 与部署手册](../05-delivery/backend-delivery.md)、[ADR 0016](../adr/0016-csr-spa-opus.md)、[ADR 0020](../adr/0020-production-build-guards-opus.md)、[auth-api.md](../03-specs/api/auth-api.md)、[Agent 交付规则](../00-workflow/agent-workflow.md)。

## 1. 目标

面向单台 Linux x86_64（≥ 4 GB RAM）VPS 与 GitHub Actions Self-hosted Runner（label `large-lunch-staging`），在**不依赖 Cloudflare 账号且不放宽任何生产安全守卫**的前提下，补齐仓库侧全部云部署、备份恢复、宿主机加固与真后端全栈联调工程（Phase 1），并为接入 Cloudflare 与真实发信（Phase 2）留好零代码改动的平滑开关：

1. 将 React CSR SPA 前端（`apps/web`）纳入容器构建与 staging 编排，与边缘 Nginx 反代统一为单一非特权容器（[ADR 0024](../adr/0024-unified-unprivileged-web-nginx-neon.md)）。
2. 按部署规范补齐基础镜像多架构 digest 固定、Redis 密码鉴权（`requirepass`）、容器内存预算、优雅停机、`read_only` 只读根文件系统与 `cap_drop: ["ALL"]`（[ADR 0025](../adr/0025-redis-auth-noeviction-and-resource-pinning-neon.md)）。
3. 升级 `.github/workflows/deploy.yml` 与 `deploy/staging.sh` 为 `api`、`ai`、`web` 三镜像 `@sha256:` digest 构建、校验、原子发布与回滚，并扩展 `ci.yml` 校验全部脚本、Compose 与 Nginx 配置。
4. 补齐 VPS 零公网业务端口加固脚本（`deploy/bootstrap-vps.sh`）、最小权限 MySQL 账号初始化脚本（`deploy/init-db-users.sh`）、非对称流式加密备份与隔离恢复演练脚本（`scripts/backup/`）以及轻量巡检告警脚本（`scripts/ops/health-monitor.sh`）（[ADR 0026](../adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md)）。
5. 提供可重复执行的本地全栈真后端联调套件（`compose.fullstack.local.yaml` + `scripts/verify-fullstack.sh` + `scripts/fullstack-e2e.py`），逐项验证 [apps/web AC](../frontend-web/ac-opus.md) 与 [deployment-requirements.md](../05-delivery/deployment-requirements.md) 中全部不依赖 Cloudflare 的验收项。

## 2. 范围

| 交付物 | 作用 |
| --- | --- |
| `apps/web/Dockerfile`、`apps/web/.dockerignore` | 多阶段构建 React SPA（保留 ADR 0020 生产守卫与 `pnpm check:dist`）+ 非特权 Nginx 1.30.6 运行时（8080 端口） |
| `deploy/nginx.conf`、`deploy/nginx.local.conf` | 统一边缘 Nginx：SPA 路由、静态长缓存、安全头与 CSP、大小写不敏感 404 屏蔽、SSE 40 KB/120s 无缓冲、条件 GET 保留、脱敏 JSON 访问日志 |
| `deploy/compose.staging.yaml` | 固定多架构 digest、零宿主机端口、`redis` 密码认证、4 GB 内存预算、`web` 替代旧纯 API `nginx`、预留 `cloudflared`（`profiles: [tunnel]`） |
| `deploy/staging.sh`、`.github/workflows/deploy.yml`、`.github/workflows/ci.yml` | 三镜像 digest 发布与回滚、全栈内部 smoke、Nginx 与脚本 CI 校验 |
| `deploy/bootstrap-vps.sh`、`deploy/init-db-users.sh` | VPS 审计/UFW 仅放行 SSH/目录与 600 权限密钥模板/非对称备份密钥；最小权限 `llm_migrator`（DDL）与 `llm_app`（仅 DML）+ `REQUIRE SSL` 校验 |
| `scripts/backup/backup-mysql.sh`、`scripts/backup/restore-drill.sh` | 零明文落盘非对称加密流式备份（`age` / OpenSSL CMS）+ 可选 R2 上传；零网络临时容器解密恢复、表计数、可选删数重放与 RTO 实测 |
| `scripts/ops/health-monitor.sh` | 容器健康与重启、`/healthz` 与 `/api/v1/restaurants` 内部探活、磁盘 < 20% 剩余告警、加密备份新鲜度、`ai_request` 未核账/超时租约巡检 |
| `compose.fullstack.local.yaml`、`scripts/verify-fullstack.sh`、`scripts/fullstack-e2e.py` | 本地全栈真后端联调 + 加密备份恢复演练 + 监控脚本闭环验收 |

## 3. 不做什么（Phase 2 边界）

- 不改业务 Java / Python / React 业务逻辑代码、不新增或修改 Flyway 迁移、不改 OpenAPI 契约。
- **不放宽任何安全启动守卫**：不绕过 `AuthSettings.java` 对 `staging` 环境的 HTTPS `AUTH_ALLOWED_ORIGINS`、`AUTH_COOKIE_SECURE=true`、live Turnstile 与真实 SMTP 的强校验，也不在 VPS 开放公网 `80/443` 端口裸跑 HTTP。
- 不在本节点开通 Cloudflare Tunnel / WAF / Rate Limiting / live Turnstile / R2 桶，也不配置真实 SMTP 发信域名或外部付费 LLM Key（待 Phase 2 逐项接通并独立验收）。
- 不公开发布未经授权的真实采集菜单（D3 确认前 staging 仅使用合成数据与 `AI_PROVIDER=mock`）。

## 4. 数据与接口变更

无数据库表结构、Flyway 迁移或公开业务 API 变更（详见 [API 说明](api-neon.md)）。
- 边缘容器新增仅用于容器健康探活的 `GET /healthz`（`200 text/plain "ok"`）；
- `POST /api/v1/recommendations/stream` 超过 40 KiB 时由 Nginx `@request_too_large` 直接返回同构 JSON `413 REQUEST_TOO_LARGE`（32,769 B–40 KiB 仍由 Java `RequestTraceFilter` 返回同构 JSON `413`）；
- Staging 环境变量目录新增 `/opt/large-lunch/env/redis.env`（`REDIS_PASSWORD`）与可选 `backup.env` / `tunnel.env`，`api.env` 补充 `REDIS_PASSWORD`。
