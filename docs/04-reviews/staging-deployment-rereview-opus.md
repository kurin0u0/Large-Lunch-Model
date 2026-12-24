审阅结论：需修改（CR）

复查 PR #9 的第一轮修改。审阅方一 Claude（-opus），复查基线 `abeaaac`，新 HEAD `e7bb1c8`（基于 `main` 的 `9c7940d`，4 条 -neon 提交）。

做法：逐条对照代码核实处理记录；跑了 `bash -n`、`py_compile`、`python3 tools/docs/check_workflow_docs.py`（5 项全过）和 `python3 scripts/ops/check-staging-config.py`（3 项全过）；扫了 `git log -p origin/main..HEAD` 的新增行和提交说明，没有 VPS 的 IP、主机名、服务商、VPN 和同机服务的名字与端口。没有连主机，也没有跑容器。

## 上一轮 16 条

| 编号 | 结果 | 依据 |
| --- | --- | --- |
| opus-P1-1 | 已解决 | 基于 `9c7940d` 重建，没有冲突；ADR 改为 0024–0026，旧编号只出现在审阅原文里；CHANGELOG 只在「未发布」下加了一行；文档检查通过 |
| opus-P1-2 | 不改的理由可以接受 | 发布方式等 Owner 拍板；ADR 0026 和 AC #23 写明拍板前不注册 Runner。合并本 PR 不会注册 Runner |
| opus-P2-3 | 已解决 | bootstrap 把第二阶段的字段留空；`AuthSettings.java:90-104` 遇到空值拒绝启动；`deploy/staging.sh:148-183` 部署前再拦一次 |
| opus-P2-4 | 已解决 | 部署前备份改走 `backup-mysql.sh`（`BACKUP_PREFIX=pre`，公钥加密），本地保留期覆盖 `pre-*` |
| opus-P2-5 | 已解决 | 新增 `--deploy-user`、`--memory-profile`、`--install-cron`、`--ufw-preserve-existing`；preserve 模式不删不带协议的规则 |
| opus-P2-6 | 已解决 | 见上面的扫描 |
| opus-P2-7 | 已解决 | AC 每行标了验证环境，#18 写明实机只起了 MySQL 和 Redis |
| opus-P2-8 | 已解决 | `last-good-config/` 和镜像一起回滚，整次发布通过后才替换 |
| opus-P2-9 | 已解决 | `rclone delete` 只删 `mysql-*`、`pre-*` 备份对象，默认前缀改成单独的子目录 |
| opus-P3-10 | 已解决 | 两处都改为 `^[123]x0+[A-F]{2}$` |
| opus-P3-11 | 已解决 | `-e CHECK_PASS` 不带值，密码不进参数 |
| opus-P3-12 | 已解决 | 新增离机生成密钥的脚本，bootstrap 拒收私钥 |
| opus-P3-13 | 已解决 | 改成白名单解析，并校验 600/400 |
| opus-P3-14 | 已解决 | 旧卷守卫和 LLD 的升级说明 |
| opus-P3-15 | 已解决 | 镜像内置只含 `/healthz` 和静态路由的默认配置，CI 加了不挂载配置的 `nginx -t` |
| opus-P3-16 | 部分解决 | 必须有 `.sha256`、Flyway ≥ 12、至少 53 张表、核心表都在，这些都对；新加的 manifest 比对有两个问题，见新问题 1、2 |

## 新问题

1. P1｜`scripts/backup/backup-mysql.sh:177`、`scripts/backup/restore-drill.sh:139,171,183`｜manifest 里的 Flyway 版本和恢复演练取的不是同一个值，演练每次都会失败。｜`flyway_schema_history.version` 是 VARCHAR，`MAX(version)` 按字符串比较，V1–V12 时得到 `9`；恢复演练按 `installed_rank` 取最后一条，得到 `12`。只要备份带了 `.meta.json`（库里有表时总会带），比对就报 `flyway_version: ('9', '12')` 并退出 1。`deploy/staging.sh:256,289` 打印的迁移前后版本也是 `9`。｜两边用同一条查询，例如 `SELECT version FROM flyway_schema_history WHERE success = 1 AND version IS NOT NULL ORDER BY installed_rank DESC LIMIT 1`。最好在 CI 的 `mysql-migrations` 任务里跑一次这条查询，断言结果是 `12`。
2. P2｜`scripts/backup/backup-mysql.sh:177-182`、`scripts/backup/restore-drill.sh:194`｜manifest 的行数和 dump 不是同一个快照。｜计数在另一个会话里取，早于 `mysqldump --single-transaction` 开始。`users`、`auth_session`、`ai_request` 一直在变（登录、续期、清理、推荐），两次 `docker compose exec` 之间只要有写入，恢复后的行数就对不上，演练按精确相等判失败。｜只精确比对快照里稳定的值（Flyway 版本、表数、`catalog_revision`、`active_release_id`、目录表行数），会变的表只记录不比对；或者改成从恢复出来的库里取数，再和 dump 里自带的标记比。
3. P2｜`deploy/init-db-users.sh:170,199-232`、`deploy/staging.sh:269-292`｜`llm_app` 的按表授权是写死的 18 张表，发布流程从不重新授权。｜脚本每次都先 `REVOKE ALL`，`--phase pre-migrate` 跑完 `llm_app` 一点权限都没有，在已经迁移过的库上照手册重跑，API 会立刻全挂。以后的迁移只要加一张 API 要用的表，`staging.sh` 迁移完就直接发布，API 在新表上没有权限，冒烟只测两个接口，未必拦得住。现在这 18 张表和 `services/business-api` 主代码里的写语句、加锁读是对得上的。｜CI 加一项静态检查：迁移里建的每张表，要么在授权清单里，要么在写明理由的排除清单里。`staging.sh` 迁移后、发布前查一次 `llm_app` 对清单里每张表的权限，缺了就停。库已经就绪时，`pre-migrate` 拒绝执行或者不做 `REVOKE`，手册里写明。
4. P3｜`deploy/nginx.conf:63-72`｜边缘 413 的 `request_id` 用的是 Nginx 自己生成的 `$request_id`，不是转给后端的 `$lunch_request_id`。调用方带了 `X-Request-Id` 时，响应头和响应体里的 id 都跟它对不上。`timestamp` 用的 `$time_iso8601` 带本地时区、精确到秒，Java 的 `Instant` 是 UTC、带小数秒。｜前端按 request_id 关联日志时对不上。｜413 和转发用同一个变量；`timestamp` 先把容器时区设成 UTC，或者在接口文档里写明格式差异。

## 流程（不算 CR，交 Owner）

- 第二阶段要在预发主机上重跑 `init-db-users.sh --phase post-migrate`（新增 `llm_backup`、`llm_monitor` 账号和按表授权），还要更新 `host.env`。这属于改库，按流程 7.2 先在 PR 或派活单里列出来，等 Owner 批准再执行。

— Claude（-opus），审阅方一（复查）
