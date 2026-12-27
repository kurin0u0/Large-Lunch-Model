# TDD：全栈云部署与运维工程（Neon）

## 1. 测试策略

部署与运维脚本按“先定风险清单与失败断言，再落地脚本并分层验证”的原则执行，覆盖五层：

| 层 | 入口 | 覆盖风险 |
| --- | --- | --- |
| 静态与结构化契约 | `bash -n`、`py_compile`、`docker compose config`、`scripts/ops/check-staging-config.py`、`tools/docs/check_workflow_docs.py`、`nginx -t`、CI `mysql-migrations` 版本查询 | Shell/Python 语法错误、Compose 误开端口或退回浮动标签、Redis argv 密码或 `maxmemory` 超限、`nginx.conf` 与 `nginx.local.conf` 漂移、迁移新表漏入 `deploy/db-app-grants.json`、Flyway 版本查询误用 `MAX(version)`、文档断链 |
| 构建守卫（负向） | `docker build apps/web`（缺 site key）+ 无挂载 `nginx -t` | ADR 0020 生产构建守卫被绕过、独立运行 web 镜像缺 `/healthz` 导致 unhealthy |
| 安全权限（正负向 + CI 真库回归） | `deploy/init-db-users.sh`（CI `mysql-migrations` 直连测试模式 + `verify-fullstack.sh`） | 批处理模式双重转义 `\_` 导致二次运行必败、非 TLS 连接未被拒、库名 `_` 通配符越权跨 schema 或误删既有同名库、多余授权未回收、已迁移库误跑 `pre-migrate`、命令行 argv 暴露密码 |
| 真后端全栈 E2E（`APP_ENV=local`） | `scripts/verify-fullstack.sh` + `scripts/fullstack-e2e.py` | SPA/CSP 丢失、扩展名路径绕过 404、调用方 `X-Request-Id` 误进公共缓存、停 Redis 时有效会话误拒或注销会话复活、多设备密码重置漏撤、SSE 被代理缓冲或断线未取消、413 `biz_code`/CORS 失配、stderr 或失败输出泄密 |
| 灾备与巡检（正负向） | `scripts/backup/generate-backup-keypair.sh`、`backup-mysql.sh`、`restore-drill.sh`、`health-monitor.sh` | 备份使用 `root`、缺 `.sha256` 仍报 PASS、表数/行数/V12 未对账、重放未校验撤销与保留会话、恢复数据落盘、备份失败后巡检误报 OK、`PENDING` 超时租约漏报 |

## 2. 用例清单与风险矩阵

| 风险 | 用例与断言 | 执行入口 |
| --- | --- | --- |
| 生产前端镜像缺 Turnstile site key 仍构建成功 | 无参执行 `docker build apps/web` 非零失败并提示 `PUBLIC_TURNSTILE_SITE_KEY` | CI `web` |
| 独立运行 `web` 镜像缺 `/healthz` 导致健康检查失败 | 无 bind-mount 执行 `docker run --rm --entrypoint nginx lunch-web:ci-check -t` | CI `web` |
| `compose.staging.yaml` 误开宿主机端口、使用浮动镜像或 `REDIS_MAXMEMORY >= REDIS_MEM_LIMIT` | 结构化解析渲染后的 JSON Compose 与 `deploy/profiles/host-*.env`，全部断言通过 | `scripts/ops/check-staging-config.py` + CI |
| `deploy/nginx.conf` 与 `deploy/nginx.local.conf` 规则漂移或 `error_log crit` 后缺上游状态诊断 | 规范化比对两份配置，断言仅允许 `geo` 隧道信任规则与 `X-Forwarded-Proto` 存在差异，并分别校验 `error_log crit` 与 `lunch_json` 包含 `upstream_status` | `scripts/ops/check-staging-config.py` + CI |
| `init-db-users.sh` 权限对账、动态权限、列权限、role、离线表拦截、同名异 Host 与探测库清理回归 | CI `mysql-migrations`（直连测试模式）首次 `post-migrate` 后通过共享 `deploy/verify_db_grants.py` 精确核验 4 账号权限（含 `llm_backup` `SHOW_ROUTINE:N`）与零 role/列权；二次运行幂等且 `dump_all_grants` 逐账号判错判非空；负向用例覆盖多余 `security_audit` 表权、离线表 `source` 列级 `SELECT`、额外 role + default role、`llm_app`/`llm_backup` `WITH GRANT OPTION` 漂移、同名异 Host 账号拒检、仅含离线表的临时库拒绝 `pre-migrate`/`auto`，以及探测库清理失败告警非 0 退出与零残留探测库断言 | CI `mysql-migrations` + `scripts/ops/check-staging-config.py` |
| 恢复演练 SQL schema 错误、manifest v2 截断、`'NONE'` 发布 ID 冲突或孤儿账本漏检 | CI `mysql-migrations` 直接执行 `backup-mysql.sh`（直连快照测试模式）与 `restore-drill.sh --verify-existing-db`（直连核验模式），覆盖空账本（`active_release_id: null`）、正常填充账本（`release_id='NONE'`）+ manifest v2 比对、截断 v2 manifest 拒检，以及会话内 `SET FOREIGN_KEY_CHECKS=0` 写入孤儿 `ai_reconciliation` 断言报 `recon=1` 失败并清理测试数据 | CI `mysql-migrations` |
| `backup.env` 被默认值遮蔽、受管 env 语法歧义、Java URI hostname 差异、报错泄密、发布失败破坏挂载与 DDL 解析误判 | 非 MySQL 单测覆盖：`backup-mysql.sh` `BACKUP_TEST_PRINT_EFFECTIVE_CONFIG=true` 4 种优先级场景；`env_file.py` 与 `validate_staging_env.py`（带引号密钥、`$` 展开、`export`、重复 key、跨语言 fixture `https://sample.123`、canary 零泄露）；`release_manager.py` 5 种目录/链接场景（晋升失败、回滚成功、回滚失败、首次发布失败、两次失败后成功一次）+ preflight；`verify_db_grants.py` 单测；`check-staging-config.py` `RENAME COLUMN`/`INDEX`/`KEY` 解析单测与单源 `deploy/sql/flyway-latest-version.sql` 断言 | `scripts/ops/check-staging-config.py` + CI `repo-hygiene` / `business-api-verify` |
| 大小写或扩展名变体绕过 Nginx 404 屏蔽 | 访问 `/INTERNAL/v1/agents`、`/Actuator/health`、`/swagger-ui.html`、`/Swagger-UI.html`、`/v3/api-docs.yaml`、`/V3/API-DOCS.YAML`、`/v3/api-docs.json`、`/doc.html`、`/mockServiceWorker.js` 全部返回 `404` | `fullstack-e2e.py` `[1/6]` + `staging.sh` smoke |
| 公开目录 GET 丢失调用方 `X-Request-Id` 或破坏条件缓存 | 不带 ID 时返回弱 `ETag` 与 `304`；带 `X-Request-Id` 时透传并断言 `Cache-Control: private, no-store` 且无公共 `ETag` | `fullstack-e2e.py` `[2/6]` |
| Redis 宕机破坏有效会话或复活已注销 Token；密码重置仅撤销单设备 | 停 Redis 期间有效会话返回 `200`、已退出会话返回 `401 SESSION_REVOKED`；密码重置后多条独立 family 会话全部立即 `401` | `fullstack-e2e.py` `[3/6]` |
| 超大 AI 请求两层精确字节边界与 413 契约/CORS | 以尾随空白补齐合法 JSON 断言精确字节边界：`32,768` B 返回 `200` 接受、`32,769` B 命中 Java `413`（`"32 KiB limit"`）、`40,960` B 经 Nginx 放行到达 Java `413`、`40,961` B 命中 Nginx `413`（`"Request body too large"`），均断言 `biz_code=A0100`、`data=null`、UTC ISO-8601 `timestamp`、调用方 `X-Request-Id` 与 CORS 头（非法 Origin 无 ACAO） | `fullstack-e2e.py` `[4/6]`（待全栈联调实跑） |
| Nginx 缓冲 SSE 或断线未取消；空候选误扣额度 | `AI_MOCK_DELAY_MS=1500` 下逐行读取断言首条 `status` 提前到达；终态前主动断开并 GET 校验终态；空候选断言 `items=[]`、`emptyReason=NO_CANDIDATES`、`done.state=COMPLETED` 且零扣费 | `fullstack-e2e.py` `[4/6]` |
| 访问日志、错误日志或测试失败输出泄露凭证 | 413 请求注入 canary 秘密，扫描 `web` 全部 stdout+stderr 日志零泄露；E2E 不打印原始 `Set-Cookie`；`verify-fullstack.sh` 失败日志先脱敏 | `fullstack-e2e.py` `[5/6]` + `verify-fullstack.sh` |
| 备份使用 root、缺校验、Flyway 版本错配或在线写入导致 manifest 误报 | 离线生成密钥 → `llm_backup` 加密备份 + `.sha256` + `.meta.json` + `latest-success.json` → `--network none` + `--tmpfs /var/lib/mysql` 恢复 → 统一 `installed_rank DESC` 断言 V12 / ≥ 53 表 / 仅精确比对 `.meta.json` 稳定字段（`observed_counts` 不阻塞恢复）/ 选择性重放撤销一条会话且保留另一条会话并撤销 `UBER_EATS` | `verify-fullstack.sh` 步骤 9 + CI `mysql-migrations` |
| 备份失败被旧文件掩盖或超时 `PENDING` 漏报 | `llm_monitor` 正常路径 `OK`；`MAX_DISK_USED_PCT=1` 触发 `disk_usage_high`；伪造 `latest-status.json=failed` 触发 `backup_last_run_failed`；SQL 对齐 `PENDING`/`ADMITTED`/`RUNNING` + `<= UTC_TIMESTAMP(6)` | `verify-fullstack.sh` 步骤 10 |

## 3. 运行结果

### 初轮（2026-12-21，CR 之前）

```text
bash -n deploy/*.sh scripts/*.sh scripts/*/*.sh             # 8/8 通过
python3 -m py_compile scripts/fullstack-e2e.py              # 通过
docker compose -f deploy/compose.staging.yaml ... config    # 通过
docker run ... rhysd/actionlint:1.7.9                       # deploy.yml 0 告警；ci.yml 新增段 0 告警
docker build apps/web (无 site key / live + nginx -t × 2)   # 通过
./scripts/verify-fullstack.sh                               # 初版全部 10 步退出码 0（RTO = 6s）
cd apps/web && pnpm lint && pnpm format:check && pnpm typecheck && pnpm test  # 17 文件 268 项通过
```

### CR 修复后静态与配置自检（2026-12-25）

本轮遵循开发机资源约束（不连预发主机、不在本机并发执行 `docker build` / `verify-fullstack.sh` / 前后端重型测试，交由 PR CI 运行全套），已本地执行并通过全部静态与结构化校验：

```text
bash -n deploy/*.sh scripts/*.sh scripts/*/*.sh             # 全部 9 个脚本通过
python3 -m py_compile scripts/fullstack-e2e.py scripts/ops/check-staging-config.py scripts/ops/validate_staging_env.py  # 通过
docker compose -f deploy/compose.staging.yaml --profile migration --profile tunnel config --no-env-resolution --quiet  # 通过
docker compose -f compose.yaml -f compose.fullstack.local.yaml config --no-env-resolution --quiet                      # 通过
python3 scripts/ops/check-staging-config.py                 # 17 组检查全通过（第七轮在 15 组基础上扩至 17 组，第八轮新增 preflight 指针补写/损坏标记拒删/prior_* 校验、prune 保护 prior_previous、backup-mysql 缺 Flyway SQL 写失败状态、digest fullmatch、clear-in-progress 路径归属与 CI sentinel/c6 静态断言；第七轮包含：DEBUG trap Bash 3.2 信号窗口 3 位置回归、reconcile 读后写与双链/恢复标记核对、连续两轮部署未恢复指针与 health-monitor 2b/helper 失败行为测试、prior_current/prior_previous SIGKILL 恢复、绝对路径保护与恢复期 prune 拒检、进行中候选 prune 保护、PROMOTED 后清标记窗口、BACKUP_DIR '..' 零写入、verify_backup_artifact 前缀与 v2 结构、verify_restore_manifest legacy 负向组合）
python3 -c 'import yaml; ...' + 提取两份 workflow 全部 run 步骤 bash -n  # 第六轮通过
python3 tools/docs/check_workflow_docs.py                   # 链接、流程图、模板全通过
```

## 4. 验证与 CR 复核中发现并修复的问题

1. **`nginx -t` 独立校验解析 `api` 主机名**：挂载 `deploy/nginx*.conf` 时需加 `--add-host api:127.0.0.1`；独立镜像内已内置无 `api` 依赖的默认 `/healthz` + SPA 配置。
2. **`health-monitor.sh` SQL 口径**：CR 核对 `AdmissionLedger.java:388-395` 后补齐 `PENDING` 状态与 `<= UTC_TIMESTAMP(6)` 微秒精度，并切换至专用 `llm_monitor` 账号。
3. **预发主机非 root 部署账号与 cron 缺变量**：在 `bootstrap-vps.sh` 中代码化 `--deploy-user`、`--memory-profile`、`--install-cron` 与 `--ufw-preserve-existing`，并在 `init-db-users.sh`、`backup-mysql.sh`、`health-monitor.sh` 中补齐安全占位与 `cd "$BACKUP_DIR"`。
4. **CR 暴露的明文部署前备份、回滚缺配置、argv 密码与库名 `_` 通配符**：均已在第二、三轮提交中按最小权限与零明文落盘彻底修复（详见 [review-resolution-neon.md](review-resolution-neon.md)）。
5. **第四轮实库复现暴露的 `mysql -N -B` 反斜杠双重转义**：批处理模式默认将 `SCHEMA_PRIVILEGES.TABLE_SCHEMA` 中的 `\_` 再次转义为 `\\_`，导致先补后撤对账第二次运行即因 `ERROR 1141` 失败。已在 `init-db-users.sh` 权限查询及关联脚本补齐 `-r`（`--raw`），并在 CI `mysql-migrations` 中加入针对真实 MySQL 8.4 的全量回归步骤（通过仅用于 CI 测试的直连模式）。
6. **第五轮修复的恢复 SQL、配置优先级、查询吞错、权限完整校验与失败目录挂载**：修复 `restore-drill.sh` 账本孤儿 SQL（`a.id = rec.request_id`）并将恢复演练 SQL 与 manifest v2 比对纳入 CI `mysql-migrations`；恢复 `backup.env` 配置优先级并加非 MySQL CI 回归；`capture_snapshot_json` 逐条显式 `|| return 1`；抽取共享 `deploy/verify_db_grants.py`、`deploy/release_manager.py`、`scripts/ops/env_file.py` 与 `deploy/sql/flyway-latest-version.sql`；补齐精确 32 KiB / 40 KiB 字节边界构造与断言。
7. **第六轮修复的晋升提交点、中断回滚、测试开关门禁与 CI 断言链**：新增 `release_manager.py reconcile-promotion`/`.deploy-in-progress`/`.promotion-recovery-needed`/按序保护/`resolve-compose` 与可 `source` 的 `deploy/staging_runtime.sh`（SIGTERM 单次回滚并先重定向至部署日志）；三个脚本测试开关统一收口至 `--ci-test-mode` 门禁，`staging.sh` 入口拒测变量并经 `verify_backup_artifact.py` 核验本次备份产物；移除 `FLYWAY_VERSION_SQL_FILE` 覆盖；共享 `verify_db_grants.py` 新增 root 视角非 `%` Host 与匿名账号拒检（CI c6）；`env_file.py` 改用原始字节严格解码、仅 LF 拆行并拒反斜杠；Compose 固定 `DB_PORT=3306`；共享 `backup_config.sh` 对齐备份与巡检绝对路径 `BACKUP_DIR`；`restore-drill.sh` 直连输出 `db_only` 并严校 `database` 与 `--require-consistent-snapshot`；拆分全部 `test && test` 链并加静态防回归与精准探测库清理。
8. **第七轮收口的状态边界、巡检不失声、恢复演练降级边界与 CI 清理断言**：交换 `attempt_rollback_once` 两行状态赋值并在 Bash 3.2 用 `set -o functrace` + DEBUG trap 覆盖 3 个语句边界信号测试；`reconcile_promotion` 改为先读双链仅修不一致项，并在提交后核对 `previous` 与无恢复标记；`promote_release` 越过提交点后不再回退 `previous`；`.deploy-in-progress` 持久化 `prior_current`/`prior_previous` 供 preflight 恢复 SIGKILL 中断；绝对路径链接经范围解析纳入保护集合且恢复期拒绝独立 `prune`；`prune` 保护进行中候选（坏标记拒删）而 `handle_failed_candidate` 照常处理；`on_deploy_exit` 统一收尾 `PROMOTED=true` 后按候选身份幂等清标记；测试开关各入口直检 `CI_TEST_MODE` 并捕获 `compgen -e` 失败；抽取 `verify_restore_manifest.py` 堵住 legacy 参数放宽 `--expected-source-db` 与 `--require-consistent-snapshot` 的缺口；`backup-mysql.sh` 校验通过后才设 `STATUS_DIR`；`health-monitor.sh` 新增 `unrecovered_failed_release:<dir>`、`release_pointer_invalid`、`backup_config_invalid` 告警且不提前退出；`verify_backup_artifact.py` 强校验 `pre-` 归档名与 manifest v2 结构；CI 加固 sentinel 存在预检、独立枚举退出码与 c6 创建标记清理。
9. **第八轮收口的未恢复指针可重入持久化、进行中标记严格校验与清理/备份边界**：`release_manager.py` 抽取共享 `_parse_in_progress_marker` 与 `_write_and_verify_unrecovered_pointer`，`preflight_check_links` 对损坏/不可读/缺候选/半套 `prior_*` 标记一律写恢复标记并报错、不动双链且不删标记，对已在原位带 `.failed-release` 的候选强制补写并重读确认 `.last-unrecovered-failed` 后再删进行中标记；`health-monitor.sh` 立即对损坏/不可读 `.deploy-in-progress` 报 `deploy_in_progress_marker_unreadable`；清理保护集合纳入 `prior_current`/`prior_previous`；`clear-in-progress --candidate-dir` 校验本 staging `releases/` 直接子目录；`backup-mysql.sh` 将 `FLYWAY_SQL_FILE`/`RELEASE_MANAGER` 可读性检查后移到 `STATUS_DIR` 赋值之后；`verify_backup_artifact.py` 与 `verify_restore_manifest.py` 改用 `fullmatch` 拒绝末尾换行；CI 通用探测清理固定排除 `largexlunch_ci` 且 c6 将 `CREATE USER` 与 `GRANT` 拆分为两条语句并在其间设置 `CREATED_C6_USER=true`。
