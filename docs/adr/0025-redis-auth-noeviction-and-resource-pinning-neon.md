# ADR 0025 · Compose/前端外部基础镜像多架构 Digest 固定、Redis 强制鉴权与 noeviction 策略

**状态** 已采纳（2026-12-21，CR 修订 2026-12-25，Neon）。

**背景** [deployment-requirements.md](../05-delivery/deployment-requirements.md) 存在三处需要落地的细节与一处内部口径冲突：
1. §2 要求禁止在部署配置中使用浮动标签（如 `mysql:8.4`、`redis:7-alpine`、`nginx:stable-alpine`）；
2. §5.2 要求 Redis 开启 `requirepass` 密码认证，且不应把密码暴露在进程命令行参数（`ps` / `/proc/*/cmdline`）中，同时需为容器设定内存上限、联动 `maxmemory` 与优雅停机时间；
3. §4.1 参考表写了 Redis `LRU` 策略，但 Redis 同时承载邮箱 6 位验证码、登录防爆破计数、会话撤销黑名单与目录缓存；若内存打满触发 LRU 驱逐，可能在 TTL 到期前静默抹掉防爆破窗口或撤销加速键。

**选项**
1. 按 §4.1 使用 `allkeys-lru` / `volatile-lru` 并维持无密码内网 Redis。违反 §5.2 密码要求，且存在限流/防爆破键被静默驱逐的风险。
2. 将本节点管理的部署 Compose 与 `apps/web/Dockerfile` 外部基础镜像全部固定为多架构 OCI index digest，通过 `umask 077` 临时配置文件启用 Redis `requirepass`（避免密码出现在 argv），沿用并固化 `maxmemory-policy noeviction`，同时在 `deploy/profiles/` 中维护 `REDIS_MAXMEMORY` 与 `REDIS_MEM_LIMIT` 联动的内存档模板。

**决定** 采用第 2 种。

- 本节点管理的部署 Compose 与 `apps/web/Dockerfile` 外部基础镜像均固定为经核实的多架构（`linux/amd64` + `linux/arm64`）版本 + OCI index digest：`mysql:8.4.13@sha256:2eefa3...`、`redis:7.4.12-alpine@sha256:7f7d30...`、`node:22.24.0-alpine@sha256:83d923...`、`nginxinc/nginx-unprivileged:1.30.6-alpine@sha256:f5116e...`、`cloudflare/cloudflared:2026.12.2@sha256:1984c6...`（由 `scripts/ops/check-staging-config.py` 在 CI 中结构化校验；`services/business-api/Dockerfile` 与 `services/ai-service/Dockerfile` 属后端目录，留作后续后端维护单收口）。
- `redis` 启动命令先校验 `REDIS_PASSWORD` 非空且仅含安全字符，再以 `umask 077` 写入 `/tmp/redis.conf` 并 `exec redis-server /tmp/redis.conf`，彻底消除 `--requirepass` 命令行参数泄密；健康检查通过 `REDISCLI_AUTH` 环境变量传入。
- 保留 `maxmemory-policy noeviction`：目录缓存 key 仅 90–120 秒 TTL，宁可显式报错触发告警和 MySQL 认证降级回查，也绝不静默淘汰安全键。
- 版本化内存预算模板：`deploy/profiles/host-4gb.env`（默认，`redis 256m / maxmemory 192mb`）与 `deploy/profiles/host-2.4gb.env`（精简档，`redis 128m / maxmemory 64mb`）；`deploy/staging.sh` 与 `scripts/ops/check-staging-config.py` 强制断言 `REDIS_MAXMEMORY` 至少低于 `REDIS_MEM_LIMIT` 32 MiB，避免 OOM killer 早于 `noeviction` 终止进程。
- 应用容器（`api`、`ai`、`web`、`migration`、`cloudflared`）统一启用 `cap_drop: ["ALL"]`、`read_only: true`、`security_opt: ["no-new-privileges:true"]` 与有界 `tmpfs`；卷名采用 `${LUNCH_ENV_NAME:-llm-staging}-mysql-data` / `-redis-data` 对齐 spec §2，并在 `deploy/staging.sh` 加入旧卷名检测保护（迁移步骤见 [LLD §5](../staging-deployment/lld-neon.md#5-旧版环境升级与卷代理迁移说明)）。

**后果**
- 本地 Apple Silicon（`arm64`）与线上预发主机（`amd64`）共用同一份镜像索引 digest，消除小版本漂移。
- 线上运维需要维护 `/opt/large-lunch/env/redis.env`（`chmod 600`），`deploy/bootstrap-vps.sh` 与 `deploy/staging.sh` 均校验 `redis.env` 与 `api.env` 中 `REDIS_PASSWORD` 一致。
