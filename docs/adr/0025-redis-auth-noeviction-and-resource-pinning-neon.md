# ADR 0025 · 基础镜像多架构 Digest 固定、Redis 强制鉴权与 noeviction 策略

**状态** 已采纳（2026-12-21，Neon）。

**背景** [deployment-requirements.md](../05-delivery/deployment-requirements.md) 存在三处需要落地的细节与一处内部口径冲突：
1. §2 要求禁止在部署配置中使用浮动标签（如 `mysql:8.4`、`redis:7-alpine`、`nginx:stable-alpine`）；
2. §5.2 要求 Redis 开启 `requirepass` 密码认证，但既有 `deploy/compose.staging.yaml` 未配置密码，也未配置容器内存上限、`innodb_buffer_pool_size` 与优雅停机时间；
3. §4.1 参考表写了 Redis `LRU` 策略，但 Redis 同时承载邮箱 6 位验证码、登录防爆破计数、会话撤销黑名单与目录缓存；若内存打满触发 LRU 驱逐，可能在 TTL 到期前静默抹掉防爆破窗口或撤销加速键（虽然撤销有 MySQL 回查兜底，但验证码与限流状态会退化）。

**选项**
1. 按 §4.1 使用 `allkeys-lru` / `volatile-lru` 并维持无密码内网 Redis。违反 §5.2 密码要求，且存在限流/防爆破键被静默驱逐的风险。
2. 固定全部基础镜像为多架构 OCI index digest，强制开启 Redis `requirepass`（通过 `redis.env` 注入并同步至 `api.env`），沿用并固化 `--maxmemory 192mb --maxmemory-policy noeviction`，同时为 4 GB x86_64 VPS 设定明确的容器内存预算。

**决定** 采用第 2 种。

- 所有基础镜像固定为经核实的多架构（`linux/amd64` + `linux/arm64`）版本 + OCI index digest：`mysql:8.4.13@sha256:2eefa3...`、`redis:7.4.12-alpine@sha256:7f7d30...`、`node:22.24.0-alpine@sha256:83d923...`、`nginxinc/nginx-unprivileged:1.30.6-alpine@sha256:f5116e...`、`cloudflare/cloudflared:2026.12.2@sha256:1984c6...`。
- `redis` 启动命令强制校验 `REDIS_PASSWORD` 非空后启用 `--requirepass`，健康检查通过 `REDISCLI_AUTH` 环境变量传入，避免密码出现在进程命令行参数中。
- 保留 `--maxmemory-policy noeviction`：目录缓存 key 仅 90–120 秒 TTL（`VenueCacheManager`），且热点门店总量远小于 192 MB；一旦异常写爆内存，宁可显式报错触发告警和 MySQL 认证降级回查，也绝不静默淘汰安全键。
- 4 GB RAM VPS 默认预算：`mysql 1024m`（`innodb_buffer_pool_size=384M`、`max_connections=100`）、`api 1024m`（`-XX:MaxRAMPercentage=70`）、`ai 512m`、`redis 256m`、`web 192m`、`cloudflared 128m`，合计约 3.1 GB，保留约 900 MB 宿主机余量；卷名显式采用 `${LUNCH_ENV_NAME:-llm-staging}-mysql-data` / `-redis-data` 对齐 spec §2。
- 应用容器（`api`、`ai`、`web`、`migration`、`cloudflared`）统一启用 `cap_drop: ["ALL"]`、`read_only: true`、`security_opt: ["no-new-privileges:true"]` 与有界 `tmpfs`。

**后果**
- 本地 Apple Silicon（`arm64`）与线上 VPS（`amd64`）共用同一份镜像索引 digest，消除“开发机与线上小版本漂移”。
- 线上运维需要额外维护 `/opt/large-lunch/env/redis.env`（`chmod 600`），并确保 `redis.env` 与 `api.env` 中的 `REDIS_PASSWORD` 一致（已由 `deploy/bootstrap-vps.sh` 自动同步生成）。
- 升级基础镜像版本时需显式更新 digest 并通过 CI 与全栈测试验证。
