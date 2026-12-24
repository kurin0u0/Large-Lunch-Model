# HLD：全栈云部署与运维工程（Neon）

## 1. 系统拓扑与网络边界

```mermaid
flowchart TD
    USER["Browser (HTTPS)"] --> EDGE["Cloudflare Edge (Phase 2: DNS / WAF / Rate Limit / Turnstile)"]
    EDGE -->|"Encrypted Outbound Tunnel (Phase 2)"| CF["cloudflared (profile: tunnel, edge net)"]
    CF -->|"HTTP :8080"| WEB["web / alias: nginx (unprivileged UID 101, CSR SPA + Proxy)"]
    WEB -->|"/static/* /persona/* /* (CSP + Security Headers)"| SPA["Built dist/ (read-only rootfs)"]
    WEB -->|"/internal /actuator /swagger-ui /v3/api-docs /doc.html /mockServiceWorker.js"| DENY["404 (case-insensitive)"]
    WEB -->|"/api/v1/* (proxy net 172.30.83.2 -> .3)"| API["api:8080 (Spring Boot, non-root, read-only)"]
    API -->|"storage net (internal)"| DB[("mysql 8.4.13 (TLS REQUIRED)")]
    API -->|"storage net (internal)"| REDIS[("redis 7.4.12 (requirepass, noeviction)")]
    API -->|"services net"| AI["ai:8000 (FastAPI, non-root, read-only)"]
    AI -->|"claim / usage callback"| API
    MIG["migration (one-shot profile)"] -->|"storage net (llm_migrator DDL)"| DB
    BACKUP["scripts/backup/backup-mysql.sh"] -->|"mysqldump | gzip | public-key encrypt"| ENC[("Encrypted .cms/.age + .sha256")]
    ENC -->|"Phase 2 rclone"| R2[("Cloudflare R2: llm-staging-backups")]
```

四张 Docker 网络严格隔离：
1. `edge`（外部桥接网络 `large-lunch-edge`）：仅 `web`（别名 `nginx`）与 Phase 2 `cloudflared` 加入；任何容器均不向宿主机 `0.0.0.0` 映射业务端口。
2. `proxy`（`internal: true`，`172.30.83.0/28`）：仅 `web`（`.2`）与 `api`（`.3`）通信；Tomcat `SERVER_TOMCAT_REMOTEIP_INTERNAL_PROXIES` 精确锁定 `172.30.83.2`。
3. `storage`（`internal: true`，无出网）：仅 `mysql`、`redis`、`api` 与一次性 `migration` 加入，`web` 与 `ai` 不可达数据库和缓存。
4. `services`（可出网桥接）：仅 `api`（调用 Turnstile Siteverify / SMTP）与 `ai`（授权后调用外部模型）加入。

## 2. 模块与职责划分

| 模块 | 路径 | 职责 |
| --- | --- | --- |
| 前端镜像 | `apps/web/Dockerfile`、`apps/web/.dockerignore` | Node 22 + pnpm 10 严格构建，执行 `pnpm check:dist` 产出无 mock 静态文件，复制至非特权 Nginx 1.30.6 |
| 统一边缘配置 | `deploy/nginx.conf`、`deploy/nginx.local.conf`、`apps/web/deploy/security-headers.conf` | 托管 SPA、安全头与 CSP、大小写不敏感 404 阻断、SSE 透传、条件 GET `X-Request-Id` 保留、脱敏 JSON 日志 |
| Staging 编排 | `deploy/compose.staging.yaml` | 多架构固定 digest、Redis 密码、4 GB VPS 资源上限、零公网端口、`migration` 与 `tunnel` profile 隔离 |
| 发布流水线 | `.github/workflows/deploy.yml`、`deploy/staging.sh` | 校验 main CI → 后端 2×2 验收 → `linux/amd64` live `web` 构建与 `nginx -t` → GHCR `@sha256:` 推三镜像 → 备份/迁移/发布/全栈 smoke/失败回滚三镜像 |
| 宿主机与 DB 准备 | `deploy/bootstrap-vps.sh`、`deploy/init-db-users.sh` | 架构/内存/磁盘/SSH 审计、UFW 仅放行 SSH、600 权限密钥生成、非对称备份公钥生成、最小权限 DB 账号（`llm_migrator` / `llm_app`）与 TLS 验证 |
| 备份恢复与监控 | `scripts/backup/backup-mysql.sh`、`scripts/backup/restore-drill.sh`、`scripts/ops/health-monitor.sh` | 零明文落盘公钥加密备份、隔离 `--network none` MySQL 解密恢复并实测 RTO、容器/磁盘/备份/未核账巡检 |
| 全栈联调验证 | `compose.fullstack.local.yaml`、`scripts/verify-fullstack.sh`、`scripts/fullstack-e2e.py` | 在无 Cloudflare 条件下本地端到端验证 Nginx+SPA+Java+FastAPI+MySQL+Redis(auth)+Mailpit、备份恢复与巡检 |

## 3. 两阶段推进与回滚边界

- **Phase 1（本节点已闭环）**：仓库编排、CI 校验、本地全栈真后端联调 + 加密备份恢复演练全部通过；随后可直接对已有 VPS 执行 `bootstrap-vps.sh` → `init-db-users.sh` → Flyway 迁移 → 本地加密备份与恢复演练，全程无需 Cloudflare。
- **Phase 2（接入 Cloudflare + SMTP）**：补齐 `api.env` 中的 HTTPS `AUTH_ALLOWED_ORIGINS`、live Turnstile secret、真实 SMTP、`tunnel.env`（`TUNNEL_TOKEN`）、`backup.env`（`R2_REMOTE`）与 GitHub 仓库变量 `STAGING_TURNSTILE_SITE_KEY`，触发 `deploy.yml` 完成公网上线与外部验收。
- **回滚**：`deploy/staging.sh` 仅在三镜像 smoke 全部通过后原子更新 `/opt/large-lunch/staging/last-good`；新发布失败时自动回退至上一组已验证的 `API_IMAGE`、`AI_IMAGE`、`WEB_IMAGE` digest，数据库坚持向前兼容迁移原则。
