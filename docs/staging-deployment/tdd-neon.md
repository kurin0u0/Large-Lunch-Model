# TDD：全栈云部署与运维工程（Neon）

## 1. 测试策略

部署与运维脚本同样按“先定风险清单与失败断言，再落地脚本并在真实容器环境验证”的原则执行，覆盖五层：

| 层 | 入口 | 覆盖风险 |
| --- | --- | --- |
| 静态与契约 | `bash -n`、`py_compile`、`docker compose config`、`actionlint`、`nginx -t` | Shell 语法错误、Compose schema/profile 断链、工作流 YAML 缺陷、Nginx 指令或 include 路径错误 |
| 构建守卫（负向） | `docker build apps/web`（缺 site key） | ADR 0020 生产构建守卫在 Docker 化后被意外绕过 |
| 安全权限（正负向） | `deploy/init-db-users.sh` | 应用 DB 用户拿到 DDL 权限或未强制 TLS |
| 真后端全栈 E2E | `scripts/verify-fullstack.sh` + `scripts/fullstack-e2e.py` | SPA/CSP 丢失、路径大小写绕过 404、条件 GET ETag 失效、Origin/Cookie/Redis 故障降级漏洞、SSE 被代理缓冲、超大请求返回 HTML 而非 JSON 413、日志泄露密码/验证码/Token/IP |
| 灾备与巡检（正负向） | `scripts/backup/backup-mysql.sh`、`restore-drill.sh`、`health-monitor.sh` | 备份损坏或未加密、私钥无法解密、删数重放失败、磁盘超阈值未触发非零告警 |

## 2. 用例清单与风险矩阵

| 风险 | 用例与断言 | 执行入口 |
| --- | --- | --- |
| 生产前端镜像缺 Turnstile site key 仍构建成功 | 无参执行 `docker build apps/web` 必须非零失败并提示 `PUBLIC_TURNSTILE_SITE_KEY` | 手动负向验证 + CI `web` |
| 生产前端镜像夹带 MSW / mock 数据 / 内联脚本 | `docker build --build-arg PUBLIC_TURNSTILE_MODE=live --build-arg PUBLIC_TURNSTILE_SITE_KEY=1x00000000000000000000AA apps/web` 内执行 `pnpm check:dist` | CI `web` + 本机验证 |
| 只读根文件系统或 `cap_drop: ALL` 导致容器运行异常 | `api`、`ai`、`web` 全部以 `read_only: true` + `cap_drop: [ALL]` + 有界 `tmpfs` 启动并跑完全套读写/SSE 流程 | `compose.fullstack.local.yaml` |
| 大小写变体绕过 Nginx 屏蔽进入 SPA 或 Java | 访问 `/INTERNAL/v1/agents`、`/Actuator/health`、`/Swagger-UI/index.html`、`/V3/API-DOCS`、`/doc.html`、`/mockServiceWorker.js` 全部返回 `404` | `fullstack-e2e.py` `[1/6]` |
| Nginx 注入 `X-Request-Id` 破坏公开目录条件缓存 | 连续请求 `GET /api/v1/restaurants`，第二次携带 `If-None-Match` 必得 `304 Not Modified` | `fullstack-e2e.py` `[2/6]` |
| Redis 密码鉴权或宕机导致已注销 Token 复活 | 开启 Redis `requirepass`；登出后停止 `redis` 容器，重放旧 Access Token 仍回查 MySQL 返回 `401` | `fullstack-e2e.py` `[3/6]` |
| 非法 Origin 刷新 Cookie（CSRF）或并发刷新误吊销 family | 错误 `Origin` 返回 `403`；15s 宽限内重提交旧 Cookie 返回 `401 REFRESH_RETRY` 且新 Token 保持有效 | `fullstack-e2e.py` `[3/6]` |
| 超大 AI 请求触发 Nginx 返回 HTML 413 破坏前端解析 | 35 KiB 请求命中 Java 返回 JSON `413 REQUEST_TOO_LARGE`；50 KiB 请求命中 Nginx `@request_too_large` 同样返回 JSON `413 REQUEST_TOO_LARGE` | `fullstack-e2e.py` `[4/6]` |
| Nginx 缓冲 SSE 或重放扣减用户日额度 | 断言 `X-Accel-Buffering: no`、单调递增 `seq`、相同 `request_id`；幂等重放与空候选均不增加 `/me/ai-usage` | `fullstack-e2e.py` `[4/6]` |
| 访问日志泄露凭证或原始客户端 IP | 解析全部 JSON 访问日志，断言无 `remote_addr`/`ip` 字段、无 query string、无密码/OTP/Bearer/Refresh Cookie | `fullstack-e2e.py` `[5/6]` |
| 加密备份不可恢复或忽略删数重放 | 流式 OpenSSL CMS 加密备份 → `.sha256` 校验 → `--network none` 临时 MySQL 8.4.13 管道解密恢复 → 应用 `--replay-sql` → 断言 Flyway V12 / 53 表 / 实测 RTO | `verify-fullstack.sh` 步骤 9 |
| 巡检脚本静默吞错或误报 | 正常阈值返回 `status=OK`（退出码 0）；`MAX_DISK_USED_PCT=1` 返回 `status=ALERT` 且含 `disk_usage_high`（退出码 1） | `verify-fullstack.sh` 步骤 10 |

## 3. 运行结果（2026-12-21）

```text
bash -n deploy/*.sh scripts/*.sh scripts/*/*.sh             # 8/8 通过
python3 -m py_compile scripts/fullstack-e2e.py              # 通过
docker compose -f deploy/compose.staging.yaml ... config    # 通过
docker run ... rhysd/actionlint:1.7.9                       # deploy.yml 0 告警；ci.yml 新增段 0 告警
docker build apps/web (无 site key)                         # 按预期失败（提示 PUBLIC_TURNSTILE_SITE_KEY）
docker build apps/web (live + test key) + nginx -t × 2      # 通过
bash deploy/bootstrap-vps.sh --dry-run --skip-ufw           # 通过
./scripts/verify-fullstack.sh                               # 全部 10 步退出码 0（RTO = 6s，53 表，Flyway V12）
cd apps/web && pnpm lint && pnpm format:check && pnpm typecheck && pnpm test  # 17 文件 268 项全通过
```

## 4. 验证中发现并修复的问题

1. **`nginx -t` 独立校验无法解析 `api` 主机名**：`deploy/nginx.conf` 中的 `proxy_pass http://api:8080` 在隔离 `docker run` 下会报 `host not found in upstream "api"`；CI 与本地校验均补充 `--add-host api:127.0.0.1` 解决，不改变生产解析行为。
2. **`health-monitor.sh` 初始 SQL 列名偏差**：对照 Flyway `V7`/`V8`/`V12` 修正为 `ai_request.reconcile = TRUE` 与 `ai_request.deadline < UTC_TIMESTAMP()`，并改用 stdin 传 SQL 消除单引号嵌套转义隐患。
3. **`application-local.yml` 覆盖 `FLYWAY_ENABLED`**：local profile 写死了 `spring.flyway.enabled: true`，在 `compose.fullstack.local.yaml` 中改为 `SPRING_FLYWAY_ENABLED: "false"` 才真正把迁移权隔离到一次性 `migrate` 命令。
4. **35 KiB 请求体在 Nginx 产生临时文件告警**：为 `/api/v1/recommendations/stream` 增加 `client_body_buffer_size 40k`，合法请求全部在内存转发，避免写入 `/tmp/client_temp`。
5. **本机 APFS 磁盘 96% 触发真实磁盘告警**：验证了 `health-monitor.sh` 的磁盘 < 20% 告警真实生效，并在 `verify-fullstack.sh` 中拆成正常阈值与触发告警两条显式断言。
6. **预发主机专用非 root 部署账号权限与 cron 缺变量问题**：实测发现 `/opt/large-lunch` 在 `umask 077` 下创建为 `700` 会阻止非 root 部署账号进入，且 cron 运行 `backup-mysql.sh` 时未注入 `API_IMAGE`/`AI_IMAGE`/`WEB_IMAGE` 会导致 Compose 解析报错；已在 `bootstrap-vps.sh` 显式设 `chmod 755 "$LUNCH_ROOT"`，并在 `init-db-users.sh`、`backup-mysql.sh`、`health-monitor.sh` 增加安全占位默认值与 `cd "$BACKUP_DIR"`，实测以专用非 root 部署账号无 sudo、无环境变量执行通过。
