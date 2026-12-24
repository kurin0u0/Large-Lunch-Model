审阅结论：批准

# PR #9 第二次复查（审阅方一）

| 项 | 内容 |
| --- | --- |
| 审阅者 | Claude（-opus），审阅方一 |
| 复查基线 | 第一轮修改 `67dd6d5`（作者本地原为 `e7bb1c8`）。我的第一次复查结论是需修改（CR），原文见 `docs/04-reviews/staging-deployment-rereview-opus.md` |
| 新 HEAD | `a0ce98d`（作者本地原为 `0c2311c`）。推送前只把提交的作者邮箱换成 noreply 地址，6 条提交的文件内容逐条不变 |
| 审阅方式 | 逐行读 `git diff 67dd6d5 a0ce98d`（25 个文件，+669/−154），对照后端代码核实，跑了下面第三节的静态检查。没有连任何主机，没有跑部署和备份脚本，也没有启动容器 |
| 总体结论 | 批准。第一次复查的 4 条都已解决，Owner 2026-12-25 的两项决定已如实写进文档。新发现 4 条 P3，都不阻塞，建议并入第二阶段的单 |

## 一、第一次复查的 4 条

| 编号 | 结果 | 依据 |
| --- | --- | --- |
| opus-R2-1（P1） | 已解决 | `backup-mysql.sh:181`、`restore-drill.sh:139` 和 `staging.sh:255` 现在用同一条查询：`ORDER BY installed_rank DESC LIMIT 1`，并加了 `version IS NOT NULL`。`MAX(version)` 已全部去掉。`check-staging-config.py` 新增一项检查：这三个脚本和 `ci.yml` 里缺这条查询，或者出现 `MAX(version)`，就报错。`ci.yml` 的 `mysql-migrations` 新增一步：按 Flyway 的真实列类型写入迁移记录，外加一条 version 为 NULL 的可重复迁移行，再断言查询结果等于迁移目录里的最大版本号。CI 不跑 Flyway，所以这一步验证的是查询口径，不是 Flyway 本身，对这个问题够用。 |
| opus-R2-2（P2） | 已解决 | `.meta.json` 拆成了两组。`stable_counts` 是 catalog_venue、catalog_offer、source_policy，`observed_counts` 是 users、auth_session、ai_request。`restore-drill.sh:173-196` 只精确比对 Flyway 版本、表数、active_release_id、catalog_revision 和 `stable_counts`，并兼容旧版的 `counts`。还剩一个小缺口，见第四节第 2 条。 |
| opus-R2-3（P2） | 已解决 | 授权清单只放一处：`deploy/db-app-grants.json`，18 张授权表加 34 张排除表，每张排除表都写了理由。合计 52 张，和恢复演练要求的 53 张（52 张业务表加 flyway_schema_history）一致。18 张表的权限和第一轮脚本里写死的逐张相同，我第一次复查时已对照后端主代码的写语句和加锁读核过。`init-db-users.sh` 从这个文件生成 GRANT。库里已有 Flyway 表或授权表时，`pre-migrate` 直接退出，不执行 REVOKE；`auto` 遇到迁移到一半的库也拒绝执行。`staging.sh:296-356` 在迁移之后、发布之前，用 `llm_app` 自己的连接（TLS REQUIRED）查 `TABLE_PRIVILEGES` 并对照清单，缺权限或持有 flyway_schema_history 的权限就停。`check-staging-config.py` 核对迁移里建的每张表都在 grants 或 excluded 里，并且审计表没有 UPDATE 和 DELETE。`verify-fullstack.sh` 加了一条回归测试：在已迁移的库上跑 `pre-migrate` 必须被拒绝。 |
| opus-R2-4（P3） | 已解决 | Nginx 按 Java `RequestTraceFilter` 相同的白名单 `[A-Za-z0-9._-]{1,64}` 校验调用方的 `X-Request-Id`（`nginx.conf:20-25`）。413 的响应头、响应体和访问日志都用 `$lunch_effective_request_id`：有合法的调用方 ID 时，它和转发给后端的值相同；没有时，用 Nginx 自己的 `$request_id`。非法 ID 不再原样转发。这时 `CatalogCacheAdvice` 看到的是没有这个请求头，缓存行为和调用方没传 ID 时一样，和原来由 Java 换成 UUID 的效果相当。web 镜像设了 `TZ=UTC`，`timestamp` 固定为 `+00:00`。它和 Java `Instant` 在 `Z` 后缀、小数秒上的差异，已写进 `recommendation-api.md` 和 `api-neon.md`。e2e 补了两条断言：调用方 ID 原样回显，没传 ID 时响应头和响应体里的 ID 一致。 |

## 二、Owner 决定的落地

- 部署通道：ADR 0026 状态改为已采纳，写明 2026-12-25 拍板和理由，另外两个方案列为未采用。AC #23、Spec、HLD、LLD 和 `backend-delivery.md` 已同步。`deploy.yml` 的 deploy job 加了注释：第二阶段改为托管 job 通过受限 SSH 部署，不给公开仓库注册自托管 Runner。
- 负责人：第二阶段运维负责人写明为 Gemini（-neon）。
- 两项都和 Owner 原话一致。本单不实现部署通道，放到第二阶段的单，我同意。

## 三、我跑的检查

- 改过的 5 个 `.sh` 跑了 `bash -n`，改过的 2 个 `.py` 跑了 `py_compile`，都通过。`db-app-grants.json` 能正常解析。
- `python3 tools/docs/check_workflow_docs.py`：5 项通过，共 116 个 md 文件。
- `python3 scripts/ops/check-staging-config.py`：5 项通过，包括新加的迁移表覆盖检查和 Flyway 查询一致性检查。
- 敏感信息扫描，范围是第二轮的新增行和提交说明：没有主机地址、主机名、服务商、VPN 或同机服务的信息，也没有私人邮箱。第二轮两条提交的作者邮箱已经是 noreply。
- 我的第一次复查原文：仓库里那份和我的原文逐字节一致。
- 没跑：CI（推送后看）；`scripts/verify-fullstack.sh` 和 `fullstack-e2e.py`，因为要构建整套镜像；任何部署和备份脚本。

## 四、新问题（都是 P3，不阻塞，建议并入第二阶段的单）

| 级别 | 位置 | 问题 | 什么情况下会发生 | 建议 |
| --- | --- | --- | --- | --- |
| P3 | `deploy/staging.sh:248`、`:284-289`、`:356`；`deploy/compose.staging.yaml:126` | 候选配置在迁移之前就装进了生效目录。迁移失败或新的权限检查失败时脚本会退出，可这时生效目录里已经是新的 `nginx.conf` 和 `compose.staging.yaml`，跑着的还是旧容器。web 容器是 `restart: unless-stopped`，并按文件挂载 `./nginx.conf`。如果运维修好之前它重启，就会用旧镜像加载新配置。这个问题第一轮就有，本轮多了一个退出点。 | 第二阶段第一次发布时忘了先跑 `init-db-users.sh --phase post-migrate`，发布停在权限检查，这期间 web 容器正好重启 | 进入 `rollout()` 之前任何一步失败，都恢复 `last-good-config/`（用 EXIT trap 按阶段判断）。或者迁移和权限检查改用候选目录里的 compose，都通过以后再安装配置 |
| P3 | `scripts/backup/backup-mysql.sh:182`；`scripts/backup/restore-drill.sh:173-196` | 精确比对的那几个稳定字段仍然在 dump 快照之外读取：active_release_id、catalog_revision，以及 catalog_venue、catalog_offer、source_policy 的行数。备份期间如果有人发布目录，恢复演练会误报不一致 | 定时备份或发布前备份时，正好有人发布目录 | dump 前后各取一次稳定字段，两次相同才写进 manifest；不同就重试，或者把这一项标为未核验 |
| P3 | `deploy/staging.sh:307-350` | 权限检查只确认两件事：该有的权限都有，没有 flyway_schema_history 的权限。多余的权限它查不出来：库级权限（`SCHEMA_PRIVILEGES`）、全局权限（`USER_PRIVILEGES`），以及清单外的表上的权限，都会被放过 | 排障时有人手工给 `llm_app` 加了库级或全局授权，事后忘了收回 | 同时查 `SCHEMA_PRIVILEGES` 和 `USER_PRIVILEGES`，除 `USAGE` 外有任何一行就停；表级权限也要求和清单完全相等 |
| P3 | `deploy/init-db-users.sh:241-242` | 注释说放进同一个批次以后，`llm_app` 就不会出现零权限的空窗。实际上 REVOKE 和后面的 GRANT 仍然逐条生效，中间有毫秒级的空窗，这时正在执行的 API 语句可能报权限错误 | API 在线时重跑 `post-migrate` | 预发环境可以接受。把注释改成如实描述，或者改成先补齐 GRANT，再只撤销清单以外的权限 |

## 五、流程提醒

- 第二阶段第一次发布前，要先在主机上跑 `init-db-users.sh --phase post-migrate`，并更新 `host.env`。这属于改库，按流程 7.2 需要 Owner 手动批准。不跑的话，发布会按设计停在权限检查。
- 合并条件：审阅方二 Codex 的最新结论是批准，并且 CI 全绿。由作者合并。

— Claude（-opus），审阅方一（第二次复查）
