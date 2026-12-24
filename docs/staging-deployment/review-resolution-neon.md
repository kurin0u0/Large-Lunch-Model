# 审阅意见处理记录：全栈云部署与运维工程（Neon）

2026-12-25，对 PR #9（分支 `feat/staging-deployment-neon`，审阅基线 `abeaaac`，作者 Gemini `-neon`）的两份独立高风险 CR 审阅意见逐条核实与处理：

- 审阅方一 Claude（`-opus`）：结论**需修改（CR）**，共 16 条（P0 0 条、P1 2 条、P2 7 条、P3 7 条），原文见 [docs/04-reviews/staging-deployment-review-opus.md](../04-reviews/staging-deployment-review-opus.md)。
- 审阅方二 ChatGPT（Codex，`-astra`）：结论**需修改（CR）**，共 38 条（P0 1 条、P1 20 条、P2 17 条、P3 0 条），原文见 [docs/04-reviews/staging-deployment-review-astra.md](../04-reviews/staging-deployment-review-astra.md)。

按协作流程 6.3，先基于最新 `origin/main`（`9c7940d`）重建并压缩为干净基础提交（同步解决冲突、重排 ADR 编号 `0024`–`0026` 并彻底清除公开历史中的主机识别细节），再逐条落实 CR 修复。本轮未修改任何 Java / Python / React 业务代码与 Flyway 迁移，也未连接预发主机执行高危操作或重跑本机重型容器构建/全栈测试；容器构建与 CI 校验交由 PR 上的 GitHub Actions 运行。

“验证”一列里：`check_workflow_docs` 指 `python3 tools/docs/check_workflow_docs.py`；`check-staging-config` 指 `python3 scripts/ops/check-staging-config.py`；`bash -n` / `py_compile` / `compose config` 为静态与配置解析校验；`待 CI / 实机` 表示已改写脚本或测试代码，待 PR CI 或 Phase 2 实机运行。

## 一、审阅方一 Claude（`-opus`）意见处理表（16 条）

| 编号 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- |
| opus-P1-1 | 分支落后 `origin/main`（PR #8），`CHANGELOG.md`/`README.md` 冲突，ADR `0021`–`0023` 与 main 撞号 | 已改（基于 `origin/main` 重建分支；ADR 重命名为 `0024`–`0026`；`CHANGELOG.md` 按「未发布」单行格式更新；`README.md` 保留 main 并追加本节点；全仓更新链接） | `check_workflow_docs` 通过 |
| opus-P1-2 | 公开仓库使用 self-hosted runner 存在 fork PR 接管 VPS 风险，个人仓库无 runner 组 | 第二阶段（`Phase 2：部署执行通道拍板与接入`，本轮不改 `deploy.yml` 发布方式；已在 [ADR 0026](../adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md)、[AC](ac-neon.md) 与[部署手册](../05-delivery/backend-delivery.md)明确「Owner 拍板前不注册公开仓库自托管 Runner」，并列出三套候选方案：GitHub 托管 job + 受限 SSH `command=`；仓库改私有；JIT runner + 外部贡献者工作流审批） | `check_workflow_docs` + 人工核对 |
| opus-P2-3 | `bootstrap-vps.sh` 写入的 Phase 2 占位值能通过 `AuthSettings.java` 检查，无法 fail closed | 已改（`deploy/bootstrap-vps.sh` 将 Phase 2 认证/Turnstile/SMTP 字段留空使 `AuthSettings.java` 启动即拒绝；`deploy/staging.sh` 增加 `check_phase2_api_env` 拒绝空值、`PHASE2_REPLACE*`、`CHANGE_ME*`、`example.com`、`.test`、本地地址与 Cloudflare 测试 key；未改 Java 代码） | `bash -n` + 人工对照 `AuthSettings.java` |
| opus-P2-4 | `deploy/staging.sh` 部署前备份 `pre-*.sql.gz` 明文落盘且不受保留期清理 | 已改（`deploy/staging.sh` 改调 `scripts/backup/backup-mysql.sh` 并传 `BACKUP_PREFIX=pre` 生成公钥加密归档 + `.sha256` + `.meta.json`；`backup-mysql.sh` 本地与 R2 保留期同时覆盖 `mysql-*` 与 `pre-*`） | `bash -n` |
| opus-P2-5 | 预发主机实际手工步骤（部署账号、属主、cron、`host.env`、保留同机服务 UFW 规则）未代码化 | 已改（`deploy/bootstrap-vps.sh` 新增 `--deploy-user`、`--memory-profile <4gb\|2.4gb>`、`--install-cron`、`--ufw-preserve-existing`；新增版本化模板 `deploy/profiles/host-4gb.env` 与 `deploy/profiles/host-2.4gb.env`；仅改代码，未在预发主机执行） | `bash -n` + `check-staging-config` |
| opus-P2-6 | 公开 AC 泄露预发主机服务商、主机名、同机服务、端口与 SSH 细节 | 已改（重写基础提交彻底抹除公开提交历史与所有文档/脚本中的主机识别信息、同机具体服务名、端口、内网网段与 SSH 状态；`bootstrap-vps.sh` 改为通用非项目容器检测） | 敏感词全历史 `git log -p` 扫描为空 |
| opus-P2-7 | AC 将未在目标环境验证的项标为通过（2.4 GB 全栈内存仅启了 MySQL+Redis；7–13 为本地版 Nginx/local） | 已改（重写 [AC](ac-neon.md) 逐条标清验证环境：本机静态校验 / 本机 `APP_ENV=local` 全栈 / 预发主机实机（仅 MySQL+Redis）/ 留待 Phase 2；`scripts/ops/check-staging-config.py` 在 CI 校验 `deploy/nginx.conf` 与 `deploy/nginx.local.conf` 仅在边缘转发头处不同） | `check-staging-config` + 人工核对 |
| opus-P2-8 | `deploy/staging.sh` 回滚只恢复镜像 digest，不恢复 `compose.staging.yaml`、`nginx.conf`、`security-headers.conf` | 已改（`deploy/staging.sh` 维护 `last-good-config/` 保存全部 4 份配置含 `cors-origins.conf`，回滚时先恢复全部配置再恢复三镜像 digest 并重跑 `rollout` 冒烟；仅当完整 rollout 通过后才原子切换 `last-good` 与 `last-good-config/`） | `bash -n` |
| opus-P2-9 | `scripts/backup/backup-mysql.sh` 的 `rclone delete` 无过滤条件，可能误删同桶其他数据 | 已改（`rclone delete` 增加 `--include 'mysql-*.sql.gz.*' --include 'pre-*.sql.gz.*'`；默认前缀示例改为独立子目录 `r2:llm-staging-backups/mysql`） | `bash -n` |
| opus-P3-10 | `.github/workflows/deploy.yml` 测试 site key 正则仅匹配 `…AA`，漏掉 `…AB`/`…BB`/`…FF` | 已改（`.github/workflows/deploy.yml` 与 `deploy/staging.sh` 均改为 `^[123]x0+[A-F]{2}$`） | `bash -n` + 人工核对 |
| opus-P3-11 | `deploy/init-db-users.sh` 的 `-e "CHECK_PASS=$APP_PASS"` 将密码暴露在命令行参数里 | 已改（改为环境变量导出 + 无值 `-e CHECK_PASS` 注入，命令行 argv 不再含密码） | `bash -n` |
| opus-P3-12 | `deploy/bootstrap-vps.sh` 在 VPS 上生成备份私钥再 `shred -u` | 已改（彻底移除主机端私钥生成逻辑；新增离线工作站脚本 `scripts/backup/generate-backup-keypair.sh`，`bootstrap-vps.sh` 仅通过 `--backup-public-key` 接收公钥/证书并拒绝含私钥标记的文件） | `bash -n` |
| opus-P3-13 | `host.env` 与 `backup.env` 被直接 `source` 且缺少 `600`/`400` 权限检查 | 已改（`deploy/staging.sh` 与 `scripts/backup/backup-mysql.sh` 均改用白名单 `KEY=VALUE` 解析函数并强制校验 `600`/`400` 权限，不再 `source`） | `bash -n` |
| opus-P3-14 | 卷名由 Compose 默认改为 `llm-staging-mysql-data` 影响旧版升级 | 已改（预发主机仅用新卷名启动过，保留新卷名；在 `deploy/staging.sh` 新增旧卷存在且新卷不存在时的安全中止保护，并在 [LLD §5](lld-neon.md#5-旧版环境升级与卷代理迁移说明) 补全卷迁移手册） | `bash -n` + `check_workflow_docs` |
| opus-P3-15 | `apps/web/Dockerfile` 健康检查访问 `/healthz`，但默认镜像未内置该路径导致单独运行 unhealthy | 已改（`apps/web/Dockerfile` 构建阶段生成默认 `/etc/nginx/conf.d/default.conf`（含 `/healthz` 与 SPA 静态路由/安全头，不依赖 `api` 上游）及默认 `llm-cors-origins.conf` 并复制进运行镜像；`ci.yml` 增加无挂载 `nginx -t` 校验） | 待 CI `web` 任务运行 |
| opus-P3-16 | `scripts/backup/restore-drill.sh` 缺 `.sha256` 仍报 PASS，且仅检查表数 ≥ 38 | 已改（缺 `.sha256` 直接失败；强制校验 Flyway 版本 ≥ 12、表数 ≥ 53 与 12 张核心表存在；`backup-mysql.sh` 生成 `.meta.json` 记下核心表行数与 `catalog_revision`，`restore-drill.sh` 逐项比对） | `bash -n` |

## 二、审阅方二 ChatGPT（Codex，`-astra`）意见处理表（38 条）

| 编号 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- |
| astra-P0-1 | `deploy/staging.sh` 发布前备份仅 gzip 明文落盘且无保留期与校验 | 已改（调用 `scripts/backup/backup-mysql.sh` 执行公钥流式加密 + `.sha256` 校验 + `.meta.json`；`BACKUP_PREFIX=pre` 纳入统一本地与 R2 保留期；失败由 trap 清理 `.part`） | `bash -n` |
| astra-P1-1 | 新旧 Compose 卷名不一致导致旧环境升级挂载空卷并备份空库 | 已改（保留新卷名以匹配已初始化的预发主机；`deploy/staging.sh` 启动前检测若旧卷 `${COMPOSE_PROJECT}_mysql-data` 存在而目标卷不存在则立即中止；在 [LLD §5](lld-neon.md#5-旧版环境升级与卷代理迁移说明) 写明旧卷备份迁移与校验步骤） | `bash -n` + `check_workflow_docs` |
| astra-P1-2 | 旧版 `nginx` 容器占用固定 IP `172.30.83.2` 且 2 行 `last-good` 会被跳过 | 已改（`deploy/staging.sh` 启动前检测同 project 遗留 `nginx` 容器或不足 3 行的 `last-good` 时直接中止；在 [LLD §5](lld-neon.md#5-旧版环境升级与卷代理迁移说明) 写明一次性停旧代理、迁移发布记录与失败回退步骤） | `bash -n` + `check_workflow_docs` |
| astra-P1-3 | 发布前覆盖配置但回滚只恢复镜像 digest，错误配置会导致回滚再次失败 | 已改（`deploy/staging.sh` 按候选目录暂存配置，验证成功后原子写入 `last-good-config/` 与 `last-good`；回滚时同步恢复全部 4 份配置与三镜像并重跑完整 `rollout` 冒烟） | `bash -n` |
| astra-P1-4 | MySQL DDL 隐式提交导致部分迁移失败缺处置流程，且未记录迁移前后版本与兼容性要求 | 已改（`deploy/staging.sh` 记录迁移前后 Flyway 版本并校验 `flyway_schema_history` 零失败；在 [HLD §3](hld-neon.md#3-两阶段推进迁移与回滚边界) 与[部署手册](../05-delivery/backend-delivery.md)补齐 expand-and-contract 兼容性要求与部分迁移失败 runbook：暂停写入、核查 `flyway_schema_history`、前向修复或经 Owner 批准从加密备份恢复） | `bash -n` + `check_workflow_docs` |
| astra-P1-5 | `cloudflared` 启动在 `rollout` 失败处理之外且无 readiness 检查 | 已改（将 `cloudflared` 启动与稳定性检查（running + 5s 内重启计数不增 + Phase 2 可选 `STAGING_PUBLIC_HEALTH_URL` HTTPS 探活）移入 `rollout()`；失败触发完整回退且不更新 `last-good`） | `bash -n` |
| astra-P2-1 | 宿主机部署脚本无互斥锁，备份与迁移可能重叠 | 已改（`deploy/staging.sh` 增加 `$root/staging/deploy.lock` 排他锁；`deploy/staging.sh` 迁移与 `scripts/backup/backup-mysql.sh` 共享 `$root/backups/db-ops.lock` 互斥锁；临时文件全部改用 `mktemp`） | `bash -n` |
| astra-P1-6 | 密码出现在命令行 argv（`init-db-users.sh`、Redis `--requirepass`、`restore-drill.sh`） | 已改（`init-db-users.sh` 与 `restore-drill.sh` 改为仅传环境变量名 `-e CHECK_PASS` / `-e MYSQL_ROOT_PASSWORD`；`deploy/compose.staging.yaml` 与 `compose.fullstack.local.yaml` 中 Redis 改为 `umask 077` 写入 `/tmp/redis.conf` 后 `exec redis-server /tmp/redis.conf`，argv 零密码） | `bash -n` + `compose config` + `check-staging-config` |
| astra-P1-7 | `llm_migrator` 含未用权限；`llm_app` 获整库四项 DML 含 `flyway_schema_history` 和审计表 | 已改（`deploy/init-db-users.sh` 收紧 `llm_migrator` 去掉 `TRIGGER`/`CREATE TEMPORARY TABLES`/`LOCK TABLES`；拆分 `--phase pre-migrate\|post-migrate\|auto`，迁移后按 18 张业务表精确授予 `llm_app` 最小权限，排除 `flyway_schema_history`，审计表仅给 `SELECT, INSERT`，仅对 `auth_session`/`conversation`/`ai_request` 授予 `DELETE`） | `bash -n` + 静态对照 Java SQL 全量扫描 |
| astra-P1-8 | 数据库名含 `_` 直接进库级 `GRANT` 在 MySQL 中成为单字符通配符 | 已改（`deploy/init-db-users.sh` 分离库标识符 `DB_NAME` 与转义后的授权模式 `DB_GRANT_PATTERN`（`_` → `\_`），库级授权用转义模式、表级授权用字面库名，并新增跨 schema 临时库拒绝访问负向测试） | `bash -n` |
| astra-P1-9 | `bootstrap-vps.sh` 未设置部署账号及目录/文件属主 | 已改（`deploy/bootstrap-vps.sh` 新增 `--deploy-user`，自动建锁定密码非 sudo 系统账号、加入 `docker` 组、设置 `$LUNCH_ROOT` 子目录与 `.env` 属主并保持 `700`/`600` 权限，随后以该账号执行可读/可写预检） | `bash -n` |
| astra-P1-10 | 保留旧 `api.env` 时不检查 `REDIS_PASSWORD` 跨文件一致性 | 已改（`deploy/bootstrap-vps.sh` 与 `deploy/staging.sh` 均新增跨文件一致性校验，检查 `REDIS_PASSWORD`、`DB_NAME`、`JAVA_TO_AI_TOKEN`、`AI_TO_JAVA_TOKEN` 与 `AI_PROVIDER`，不匹配直接中止） | `bash -n` |
| astra-P1-11 | 自动生成的 Phase 2 占位值能通过 `AuthSettings.java` 校验且无发布前占位拦截 | 已改（`deploy/bootstrap-vps.sh` 将 Phase 2 字段留空使 `AuthSettings` fail closed；`deploy/staging.sh` 增加 `check_phase2_api_env` 严格拦截空值、占位符与测试 key；Phase 2 受控认证 smoke 记入 [AC §3](ac-neon.md#3-phase-2-待执行项需决策部署通道及接入-cloudflare--smtp)） | `bash -n` + 人工对照 `AuthSettings.java` |
| astra-P1-12 | Nginx 无条件信任 `CF-Connecting-IP`，同网容器直连可伪造客户端 IP 绕过限流 | 已改（`deploy/compose.staging.yaml` 新增内部 `ingress` 网络 `172.30.84.0/28`，固定 `cloudflared` 为 `.2`、`web` 为 `.3` 且 `web` 退出 `edge`；`deploy/nginx.conf` 用 `geo` 仅信任 `172.30.84.2/32` 的 `CF-Connecting-IP`，其他来源回落 `$remote_addr`；`fullstack-e2e.py` 增加伪造 Header 负向验证） | `compose config` + `check-staging-config` |
| astra-P1-13 | 公开仓库部署 runner 缺 workflow 级隔离与高危操作审批验收 | 第二阶段（`Phase 2：部署执行通道拍板与接入`，同 `opus-P1-2`；拍板前不注册公开仓库自托管 Runner；在 [ADR 0026](../adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md) 与 [AC](ac-neon.md) 明确隔离要求与三套备选方案，并补记高危操作审批要求） | `check_workflow_docs` |
| astra-P1-14 | 公开 AC 泄露实机标识、同机服务与运维细节 | 已改（同 `opus-P2-6`，公开提交历史与全部文档已彻底脱敏） | 敏感词全历史 `git log -p` 扫描为空 |
| astra-P2-2 | 验权只测 `llm_app` 正向 TLS 且任意 DDL 报错都当拒绝 | 已改（`deploy/init-db-users.sh` 对全部账号校验 `--ssl-mode=REQUIRED` 通过且 `--ssl-mode=DISABLED` 被拒；负向检查校验具体 MySQL 错误码 `1142`/`1044`；验前清理遗留测试表；`verify-fullstack.sh` 重复执行两次验证幂等） | `bash -n` |
| astra-P2-3 | 备份与巡检持续使用 MySQL `root`，违反部署要求 §5.1 | 已改（`bootstrap-vps.sh` 与 `init-db-users.sh` 新增专用 `llm_backup` 与 `llm_monitor` 账号及 `backup-db.env`/`monitor-db.env`；`backup-mysql.sh` 与 `health-monitor.sh` 默认走专用账号 + TLS，禁止静默回落 `root`） | `bash -n` |
| astra-P2-4 | `host.env` 在 digest 校验后被 `source` 且 `host.env`/`tunnel.env` 未检权限 | 已改（`deploy/staging.sh` 用白名单解析 `host.env`、校验全部必填与可选 `.env` 权限为 `600`/`400`，并在加载完成后再次校验三个镜像 digest） | `bash -n` |
| astra-P1-15 | 备份在 checksum 与 R2 校验前发布正式文件名；巡检只看文件名和 mtime | 已改（`backup-mysql.sh` 仅在加密、`.sha256` 落盘自检、`.meta.json` 与已启用的 R2 上传/校验全部成功后才原子发布 `latest-success.json`，失败时 trap 写 `latest-status.json=failed`；`health-monitor.sh` 核验 `latest-status.json`、`latest-success.json`、`.sha256` 校验与龄期） | `bash -n` |
| astra-P1-16 | `restore-drill.sh` 缺 `.sha256` 仍通过，表数断言仅 ≥ 38，未比对业务数据与 V12 | 已改（强制 `.sha256` 存在并通过校验；强制断言 Flyway ≥ 12、表数 ≥ 53 与 12 张核心表存在；对照 `backup-mysql.sh` 产出的 `.meta.json` 校验 `active_release_id`、`catalog_revision` 与 `catalog_venue`/`catalog_offer`/`source_policy`/`users`/`auth_session`/`ai_request` 行数） | `bash -n` |
| astra-P1-17 | `replay_applied=true` 未校验恢复后撤销与保留状态 | 已改（`restore-drill.sh` 新增 `--replay-verify-sql` 断言参数并输出 `revoked_sessions`/`active_sessions`；`verify-fullstack.sh` 构造两条活跃会话与来源撤销 SQL，重放后同时断言目标会话已撤销、另一会话仍有效且 `source_policy` 已置 `DENIED`） | `bash -n` |
| astra-P1-18 | `rclone delete` 对整个 `R2_REMOTE` 生效，可能误删审计归档 | 已改（同 `opus-P2-9`，`rclone delete` 严格限定 `--include 'mysql-*.sql.gz.*' --include 'pre-*.sql.gz.*'`，并将数据库备份默认配置为独立前缀 `r2:llm-staging-backups/mysql`） | `bash -n` |
| astra-P2-5 | `restore-drill.sh` 临时 MySQL 数据目录未用 tmpfs，异常退出可能残留明文数据 | 已改（`restore-drill.sh` 增加 `--tmpfs /var/lib/mysql:rw,size=${TMPFS_SIZE}`（默认 `512m`），清理后校验容器已移除；在 [LLD §4](lld-neon.md#4-脚本逻辑与安全边界) 写明流式传输与内存 tmpfs 存储边界） | `bash -n` |
| astra-P2-6 | `health-monitor.sh` 超时租约查询缺少 `PENDING` 且使用秒级 `< UTC_TIMESTAMP()` | 已改（对齐 `AdmissionLedger.java:388-395`，改为 `<= UTC_TIMESTAMP(6)` 并分别统计与告警 `stale_pending_leases`（`PENDING`）和 `stale_active_leases`（`ADMITTED`/`RUNNING`）） | `bash -n` |
| astra-P2-7 | 精简配置仅降 `REDIS_MEM_LIMIT=128m` 未同步降 `REDIS_MAXMEMORY=192mb`；2.4 GB 全栈未实测 | 已改（`deploy/profiles/host-2.4gb.env` 联动设 `REDIS_MEM_LIMIT=128m` + `REDIS_MAXMEMORY=64mb`；`deploy/staging.sh` 与 `scripts/ops/check-staging-config.py` 强制校验 `REDIS_MAXMEMORY` 至少低于 `REDIS_MEM_LIMIT` 32 MiB；[AC #18](ac-neon.md#2-phase-1b-预发主机实机验证记录2026-12-21零-cloudflare-依赖) 如实标注全栈负载内存待首次发布验证） | `check-staging-config` + `bash -n` |
| astra-P1-19 | Nginx 413 的 `biz_code` 与 `ApiResult.java`（`A0100`）不一致，缺 `timestamp`、`X-Request-Id` 与 CORS；`recommendation-api.md:22` 仍写 400 | 已改（`deploy/nginx.conf` 与 `deploy/nginx.local.conf` 统一返回 `biz_code: "A0100"`、`timestamp: "$time_iso8601"`、`X-Request-Id` 响应头，并通过 `llm-cors-origins.conf` 按 `AUTH_ALLOWED_ORIGINS` 条件输出 CORS 头；更新 [recommendation-api.md](../03-specs/api/recommendation-api.md#一轮选餐) 明确超 32 KiB 返回 `413 REQUEST_TOO_LARGE`；`fullstack-e2e.py` 双层断言完整响应） | `check-staging-config` + `py_compile` + `check_workflow_docs` |
| astra-P2-8 | 公开目录 GET 一律清空 `X-Request-Id` 会删掉调用方主动传入的 ID，破坏 `CatalogCacheAdvice` 私有缓存约束 | 已改（`deploy/nginx.conf` 与 `deploy/nginx.local.conf` 改为调用方未传 ID 时省略、传入时原样透传；`fullstack-e2e.py` 新增带调用方 `X-Request-Id` 断言 `Cache-Control: private, no-store` 且无公共 `ETag` 的负向测试） | `check-staging-config` + `py_compile` |
| astra-P2-9 | Nginx 屏蔽正则漏掉 `/swagger-ui.html`、`/v3/api-docs.yaml` 等带扩展名路径 | 已改（屏蔽正则改为 `^/(internal(/\|$)\|actuator(/\|$)\|swagger-ui\|v3/api-docs\|doc\.html($\|/)\|mockserviceworker\.js($\|/))`，覆盖 `/swagger-ui*` 与 `/v3/api-docs*` 大小写变体；`staging.sh` 与 `fullstack-e2e.py` 补全对应 404 断言） | `check-staging-config` + `bash -n` + `py_compile` |
| astra-P2-10 | `error_log` 使用原生 warn 格式且 E2E 只检查 JSON 行 | 已改（Nginx `error_log` 调为 `error` 级别并在 [LLD §2](lld-neon.md#2-统一-nginx-路由缓冲与日志设计deploynginxconf) 明确原生错误日志边界：staging 上对端仅为内网 `cloudflared` 地址 `172.30.84.2`；`fullstack-e2e.py` 向 413 错误请求注入 canary 秘密并检查完整 stdout+stderr 日志零泄露） | `check-staging-config` + `py_compile` |
| astra-P2-11 | E2E `resp.read()` 读完整个 SSE 再解析，且断线恢复在 `done` 后才查 | 已改（`compose.fullstack.local.yaml` 为 `ai` 开启 `AI_MOCK_DELAY_MS=1500`；`fullstack-e2e.py` 改用逐行流式读取 `http_stream_sse`，断言首条 `status` 提前到达证明无缓冲，并新增在终态前主动断开连接后通过 `GET /recommendations/{id}` 验证取消/恢复的用例） | `py_compile` + `compose config` |
| astra-P2-12 | 413 测试未区分拒绝层，空候选未断言 SSE `result.items=[]` / `emptyReason` / `done.state=COMPLETED` | 已改（`fullstack-e2e.py` 分别用 33 KiB 断言 Java 层消息 `"32 KiB limit"` 与 45 KiB 断言 Nginx 层消息 `"Request body too large"` 及完整信封/CORS；空候选显式解析 SSE 断言 `items=[]`、`emptyReason=NO_CANDIDATES`、`done.state=COMPLETED` 且零扣费） | `py_compile` |
| astra-P2-13 | 停 Redis 后未测有效会话仍 200；密码重置仅测一条会话 | 已改（`fullstack-e2e.py` 停 Redis 前保留一条有效会话与一条已退出会话，停机期间分别断言 `200` 与 `401 SESSION_REVOKED`；密码重置前建立多条独立会话 family 并断言全部立即失效） | `py_compile` |
| astra-P2-14 | E2E 失败输出原始 `Set-Cookie` 且 `verify-fullstack.sh` 失败日志未脱敏 | 已改（`fullstack-e2e.py` 仅输出解析后的 Cookie 属性名与状态码；`verify-fullstack.sh` 失败清理输出经 `redact_logs` 脱敏过滤 Bearer、`llm_refresh`、密码、token 与验证码） | `bash -n` + `py_compile` |
| astra-P1-20 | `docs/05-delivery/backend-delivery.md` Phase 1 手册漏掉独立 Flyway migration 步骤 | 已改（在[部署手册](../05-delivery/backend-delivery.md#phase-1vps-宿主机准备零-cloudflare-依赖)补齐 `init-db-users.sh --phase pre-migrate` → 一次性 `migration` 容器执行 V1–V12 与版本校验 → `init-db-users.sh --phase post-migrate` → 备份恢复的完整顺序与失败处置） | `check_workflow_docs` |
| astra-P2-15 | 手册允许将 `STAGING_TURNSTILE_SITE_KEY` 设在 environment，且外部模型说明漏掉同步切两端 `AI_PROVIDER` | 已改（[部署手册](../05-delivery/backend-delivery.md#phase-2接入-cloudflare-与真实-smtp触发正式-staging-上线)明确 `STAGING_TURNSTILE_SITE_KEY` 必须配置在 Repository Variables 作用域，并在 `api.env`/`ai.env` 说明中强调启用外部模型须两端同步切换 `AI_PROVIDER`） | `check_workflow_docs` |
| astra-P2-16 | `compose config --quiet` 不能证明零端口与 digest 固定；全部基础镜像已固定声明与 Java/Python Dockerfile 不符 | 已改（新增 `scripts/ops/check-staging-config.py` 并接入 `.github/workflows/ci.yml` 对渲染后的 `compose.staging.yaml` 做零端口、digest 固定、`read_only`/`cap_drop`、Redis 参数与 Nginx 对齐结构化断言；文档准确缩小声明范围为「Compose 与前端 Dockerfile 管理的外部基础镜像」；Java/Python Dockerfile 基础镜像 digest 固定留作后续后端基线收口单） | `check-staging-config` |
| astra-P2-17 | ADR `0021`–`0023` 与 `origin/main` 撞号 | 已改（同 `opus-P1-1`，已重排为 `0024`–`0026` 并同步全部引用） | `check_workflow_docs` |

## 三、待 Owner 决策与后续单

1. **公开仓库部署执行通道（`opus-P1-2` / `astra-P1-13`）**：在 Owner 拍板前不注册公开仓库自托管 Runner，备选方案见 [ADR 0026](../adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md)：
   - 方案 A：GitHub 托管 job 通过受限 SSH 私钥（存 `staging` environment secret + 人工审批）连接预发主机，VPS 侧公钥通过 `authorized_keys` 的 `command=` 限定仅允许执行部署脚本；
   - 方案 B：将仓库改为私有后再使用专用 self-hosted runner；
   - 方案 C：每次部署动态注册一次性 JIT runner，并强制外部贡献者 PR 需维护者审批工作流。
2. **第二阶段（Phase 2）派活单**：待 Owner 拍板部署通道并准备 Cloudflare（Tunnel / WAF / live Turnstile / R2）与真实 SMTP 后，另开 Phase 2 单完成公网发布、外部 HTTPS 冒烟、受控认证冒烟、2.4 GB 全栈内存实测与 R2 恢复演练。
3. **后端 Dockerfile 基础镜像 digest 收口**：`services/business-api/Dockerfile` 与 `services/ai-service/Dockerfile` 的基础镜像 digest 固定归后端目录，建议另开后端维护单收口。
4. **流程说明（来自审阅方一附注）**：本 PR 跨运维与前端构建目录且 Phase 1B 实机初始化在开 PR 前已获对话确认执行，将在 PR 正文「高危操作」一节补记已执行的防火墙与数据库操作。
