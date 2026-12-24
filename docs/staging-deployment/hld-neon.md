# HLD：全栈云部署与运维工程（Neon）

## 1. 系统拓扑与网络边界

```mermaid
flowchart TD
    USER["Browser (HTTPS)"] --> EDGE["Cloudflare Edge (Phase 2: DNS / WAF / Rate Limit / Turnstile)"]
    EDGE -->|"Encrypted Outbound Tunnel (Phase 2, edge net)"| CF["cloudflared (profile: tunnel, ingress 172.30.84.2)"]
    CF -->|"HTTP :8080 (ingress internal 172.30.84.0/28)"| WEB["web / alias: nginx (unprivileged UID 101, 172.30.84.3 / 172.30.83.2)"]
    WEB -->|"/static/* /persona/* /* (CSP + Security Headers)"| SPA["Built dist/ (read-only rootfs)"]
    WEB -->|"/internal /actuator /swagger-ui* /v3/api-docs* /doc.html /mockServiceWorker.js"| DENY["404 (case-insensitive)"]
    WEB -->|"/api/v1/* (proxy internal 172.30.83.2 -> .3)"| API["api:8080 (Spring Boot, non-root, read-only)"]
    API -->|"storage net (internal)"| DB[("mysql 8.4.13 (TLS REQUIRED)")]
    API -->|"storage net (internal)"| REDIS[("redis 7.4.12 (config requirepass, noeviction)")]
    API -->|"services net"| AI["ai:8000 (FastAPI, non-root, read-only)"]
    AI -->|"claim / usage callback"| API
    MIG["migration (one-shot profile)"] -->|"storage net (llm_migrator DDL)"| DB
    BACKUP["scripts/backup/backup-mysql.sh (llm_backup)"] -->|"mysqldump | gzip | public-key encrypt"| ENC[("Encrypted .cms/.age + .sha256 + .meta.json")]
    ENC -->|"Phase 2 rclone (dedicated mysql/ prefix)"| R2[("Cloudflare R2: llm-staging-backups/mysql")]
```

五张 Docker 网络严格隔离：
1. `edge`（外部桥接网络 `large-lunch-edge`）：仅 `cloudflared` 加入用于出网连接 Cloudflare；`web` 与业务容器不直接加入，任何容器均不向宿主机 `0.0.0.0` 映射业务端口。
2. `ingress`（`internal: true`，`172.30.84.0/28`）：仅 `cloudflared`（`.2`）与 `web`（`.3`，别名 `nginx`）加入；Nginx 用 `geo` 仅信任 `172.30.84.2/32` 提交的 `CF-Connecting-IP`，防止同网容器伪造客户端 IP。
3. `proxy`（`internal: true`，`172.30.83.0/28`）：仅 `web`（`.2`）与 `api`（`.3`）通信；Tomcat `SERVER_TOMCAT_REMOTEIP_INTERNAL_PROXIES` 精确锁定 `172.30.83.2`。
4. `storage`（`internal: true`，无出网）：仅 `mysql`、`redis`、`api` 与一次性 `migration` 加入，`web` 与 `ai` 不可达数据库和缓存。
5. `services`（可出网桥接）：仅 `api`（调用 Turnstile Siteverify / SMTP）与 `ai`（授权后调用外部模型）加入。

## 2. 模块与职责划分

| 模块 | 路径 | 职责 |
| --- | --- | --- |
| 前端镜像 | `apps/web/Dockerfile`、`apps/web/.dockerignore` | Node 22 + pnpm 10 严格构建，执行 `pnpm check:dist`，复制至非特权 Nginx 1.30.6 并内置独立 `/healthz` 默认配置 |
| 统一边缘配置 | `deploy/nginx.conf`、`deploy/nginx.local.conf`、`deploy/cors-origins.local.conf`、`apps/web/deploy/security-headers.conf` | 可信 Tunnel IP 校验、SPA 路由、安全头与 CSP、大小写与扩展名完整 404 阻断、SSE 透传、同构 413 + CORS、有效/非法调用方 `X-Request-Id` 私有缓存保护、脱敏 JSON 访问日志与 `crit` 级错误日志 |
| Staging 编排与内存档 | `deploy/compose.staging.yaml`、`deploy/profiles/host-*.env` | 多架构固定 digest、零公网端口、`ingress` 隔离、Redis 配置文件鉴权、4 GB / 2.4 GB 内存档模板、`migration` 与 `tunnel` profile |
| 发布流水线与校验 | `.github/workflows/deploy.yml`、`deploy/staging.sh`、`scripts/ops/validate_staging_env.py`、`.github/workflows/ci.yml`、`scripts/ops/check-staging-config.py` | 校验 main CI → 后端 2×2 → `web` 构建与双 `nginx -t` → CI 实库表清单对照 `db-app-grants.json` 与 Flyway 三场景版本查询 → 宿主互斥锁/`AuthSettings`+SMTP 等价预检/双卷升级守卫/候选目录隔离预检/加密部署前备份/精确 `llm_app` 验权/不可变 `releases/` + 原子 `current` 指针切换/强制外部 HTTPS Tunnel 冒烟（第二阶段切换为托管 job + 受限 SSH 通道） |
| 宿主机与 DB 准备 | `deploy/bootstrap-vps.sh`、`deploy/init-db-users.sh`、`deploy/db-app-grants.json` | 审计/同机安全 UFW/部署账号与属主/cron/离线公钥接入/空白 Phase 2 fail-closed 模板；`db-app-grants.json` 单一事实来源驱动四类最小权限 DB 账号（`security_audit` 仅 `INSERT`、先补后撤差量授权、非破坏性跨库探测、就绪库以退出码 10 拒绝 `pre-migrate`、零 argv 密码） |
| 备份恢复与监控 | `scripts/backup/generate-backup-keypair.sh`、`backup-mysql.sh`、`restore-drill.sh`、`scripts/ops/health-monitor.sh` | 离线工作站密钥生成、专用 `llm_backup` 加密备份（定时/`pre` 状态分离、共享 DB 锁 dump 后即释放、前后双采样快照与强制 `.meta.json`）、文件名+hash 强绑定 `--network none` + tmpfs 隔离恢复（含 active release/`source_policy` 与完整性 SQL 校验、重放强制配对断言）、专用 `llm_monitor` 含 R2 状态巡检 |
| 全栈联调验证 | `compose.fullstack.local.yaml`、`scripts/verify-fullstack.sh`、`scripts/fullstack-e2e.py` | 无 Cloudflare 本地端到端验证 Nginx+SPA+Java+FastAPI+MySQL+Redis(auth)+Mailpit、备份恢复与巡检 |

## 3. 两阶段推进、迁移与回滚边界

- **Phase 1（零 Cloudflare 依赖）**：完成仓库编排、CI 结构化校验、本地全栈真后端联调与预发主机基线初始化（MySQL + Redis + Flyway V1–V12 + 加密备份恢复演练）；公开仓库严禁注册自托管 Runner。
- **Phase 2（运维负责人：Gemini `-neon`；接入受限 SSH 部署通道 + Cloudflare + SMTP）**：
  - **部署执行通道（Owner 2026-12-25 拍板，列入第二阶段单，本单不实现）**：将 `deploy.yml` 的 `deploy` job 改造为 GitHub 托管 `ubuntu-latest` job 通过受限 SSH 密钥部署——SSH 私钥存放在受保护 `staging` environment secret（限 `main` + Owner 人工审批），预发主机部署账号 `authorized_keys` 通过 `command=` 强制命令加 `no-port-forwarding,no-X11-forwarding,no-agent-forwarding,no-pty` 限定仅执行部署入口（见 [ADR 0026](../adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md)）。
  - **配置补齐与实机上线**：按流程 7.2 经 Owner 批准后在预发主机同步执行 `init-db-users.sh --phase post-migrate` 与更新 `host.env`，补齐 `api.env` 真实配置、`tunnel.env`、`backup.env`（R2 独立前缀）与 GitHub Repository Variable `STAGING_TURNSTILE_SITE_KEY`，触发正式发布并完成公网 HTTPS、受控认证、2.4 GB 全栈内存与 R2 恢复演练验收。
- **不可变发布目录与原子切换回滚**：`deploy/staging.sh` 将 4 份配置文件与 3 枚镜像 digest（`images.env`）一同写入不可变目录 `/opt/large-lunch/staging/releases/rel-...`；进入 `rollout()` 前的所有步骤（配置解析、拉镜像、启 DB/Redis、部署前备份、迁移与精确权限核对）均在候选目录执行，任一步失败均不触碰当前生效指针 `/opt/large-lunch/staging/current`。仅当 `rollout()`、内部冒烟及启用 Tunnel 时的外部 HTTPS 冒烟全部通过后，才以单次原子 `rename(2)` 切换 `current` 并保留完整上一版 `previous`；回滚严格校验发布目录完整性，拒绝不完整记录。
- **数据库迁移兼容性与部分迁移失败 Runbook**：
  1. **Expand-and-contract 要求**：任何新增 Flyway 迁移在合并前必须保证旧一版已发布的 `api` 镜像在新 schema 上可正常工作（先增列/增表、后切流量、下轮再删旧列），使应用回滚无需回退数据库。
  2. **部分迁移失败处置（MySQL DDL 隐式提交）**：`deploy/staging.sh` 在迁移前已生成经 `.sha256` 校验的加密备份 `pre-*.sql.gz.{cms,age}` 并记录迁移前 Flyway 版本；若迁移中途失败（或 `flyway_schema_history.success=0` > 0）：
     - 立即中止应用切换（保持停写/旧只读或暂停入口流量，防止脏写扩大）；
     - 查询 `flyway_schema_history` 与 `SHOW CREATE TABLE` 核对已隐式提交的 DDL 语句；
     - 优先采用前向幂等修复迁移（`flyway repair` 后推进新版本），若需整库回退则必须经 Owner 书面批准，使用离线私钥在隔离容器先验证 `pre-*` 备份，再按恢复流程重建目标库并重放审计撤销清单。
