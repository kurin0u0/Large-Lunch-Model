审阅结论：批准

# PR #9 第四次复查（审阅方一）

| 项 | 内容 |
| --- | --- |
| 审阅者 | Claude（-opus），审阅方一 |
| 复查基线 | 我的第三次复查，结论需修改（CR），原文见 `docs/04-reviews/staging-deployment-rereview3-opus.md`。它针对的第三轮 5 条提交，作者推送前只改了提交说明 |
| 新 HEAD | `0c4466b`，从 `a0ce98d` 起共 8 条提交：第三轮 5 条（`9236c31`、`d4c9e7e`、`081f990`、`cb041a5`、`ed56fc7`）加第四轮 3 条（`73bf108`、`853b195`、`0c4466b`）。第四轮改了 13 个文件，+377/−52，没有改 `services/` |
| 审阅方式 | 核对第三轮 5 条提交改说明前后的 tree；逐行读第四轮的 diff；在一个临时的 MySQL 9.4 实例上把 CI `mysql-migrations` job 的全部步骤原样跑了一遍，包括新加的回归测试；再故意去掉修复，确认这个测试会失败。没有连任何主机，没有跑部署脚本，也没有启动容器 |
| 总体结论 | 批准。第三次复查的 4 条都已解决。新发现 1 条 P3，是我上一轮建议本身不够准确，不阻塞，可以放进第二阶段的单 |

## 一、第三次复查的 4 条

| 编号 | 结果 | 依据 |
| --- | --- | --- |
| opus-R4-1（P1） | 已解决 | `init-db-users.sh` 读权限表的 4 条查询都加了 `-r`（第 394-397 行），`run_as_user` 和失败时打印的 SHOW GRANTS 也加了。`staging.sh` 里读应用账号权限的 `run_app_sql` 同样加了 `-r`。作者把其余 `-N -B` 的用法逐处排查过：只取数字、版本号或 hash 的不用改；`source_policy` 摘要在备份和恢复两端都用 `-N -B`，结果一致，也不用改。我同意这个判断。CI 的 `mysql-migrations` job 新加了一步，用新的直连模式真跑 `init-db-users.sh`：建好带哨兵数据的冲突库，连跑两次 `post-migrate` 并比对 4 个账号的 SHOW GRANTS，加一条多余授权后再跑必须撤掉，`pre-migrate` 必须退出 10，最后核对哨兵数据。直连模式只有显式设置 `INIT_DB_DIRECT_MYSQL_HOST` 时才启用，密码只走 `MYSQL_PWD`，默认的 compose 路径没有变。`check-staging-config.py` 另加了静态断言：这 4 条查询必须带 `-r` |
| opus-R4-2（流程） | 已解决 | 第三轮 5 条提交的 tree 和正文改前改后逐条相同，只改了第一行。8 条提交说明都符合 `<type>: <summary>-neon`，作者邮箱都是 noreply |
| opus-R4-3（P3） | 已解决，但我的建议不够准确 | 已经开始 rollout 以后才失败的，候选目录改名为 `failed-rel-*` 保留最近两个；`validate_release_dir`、`current` 和 `previous` 都拒绝 `failed-rel-*`。排障时能看到失败版本的配置了。重启的问题还在，见第三节 |
| opus-R4-4（P3） | 已解决 | 两份 Nginx 配置的 `lunch_json` 都加了 `upstream_status`，`check-staging-config.py` 加了对应断言 |

## 二、我跑的检查

- 在一个临时的 MySQL 9.4 实例上按顺序跑了 CI `mysql-migrations` job 的全部步骤（CI 用的是 8.4）：执行 12 个迁移、结构检查、Flyway 版本查询的三个场景、新的 `init-db-users.sh` 回归测试、授权清单对照实际表结构，全部通过。回归测试里 3 次 `post-migrate` 都通过了 TLS 检查、跨库探测、权限精确比对和拒绝检查。
- 反向验证：把那 4 条查询的 `-r` 去掉再跑，新步骤在第二次 `post-migrate` 处失败退出。说明这个测试确实能抓住这个问题。
- 改过的 7 个 `.sh` 跑了 `bash -n`，3 个 `.py` 跑了 `py_compile`，两个 workflow 文件都能被 YAML 正常解析。
- `python3 tools/docs/check_workflow_docs.py`：通过，共 119 个 md 文件。
- `python3 scripts/ops/check-staging-config.py`：7 项都通过，包括新加的 `-r` 断言和 `upstream_status` 断言。
- 敏感信息扫描，范围是 `a0ce98d` 到 `0c4466b` 的全部新增行和提交说明：没有主机地址、主机名、服务商、VPN 或同机服务的信息，也没有私人邮箱和本地路径。
- 仓库里我的第三次复查与原文逐字节一致。
- 没跑：GitHub 上的 CI（推送后看）；`verify-fullstack.sh` 和 `fullstack-e2e.py`，因为要构建整套镜像；部署和备份脚本。

## 三、新问题（P3，不阻塞，建议放进第二阶段的单）

| 级别 | 位置 | 问题 | 什么情况下会发生 | 建议 |
| --- | --- | --- | --- | --- |
| P3 | `deploy/staging.sh:332-347`（`cleanup_candidate`） | 这是我上一轮建议本身的问题。容器的挂载记录的是启动时的路径。回滚失败或者首次发布失败时，还有容器挂载着候选目录里的文件，这时把目录改名和删除一样，容器一重启就找不到原来的路径，启动失败。改名只解决了排障时看不到配置的问题 | 首次发布冒烟失败，或者回滚本身也失败，之后容器正好重启 | 只有回滚成功时（这时已经没有容器挂载候选目录）才改名为 `failed-rel-*`。回滚失败或没有上一版时，目录保留原名，在里面放一个标记文件，`validate_release_dir` 遇到标记就拒绝，以后按普通 release 的规则清理 |

## 四、之后的流程

1. 作者把 `cr4-neon` 快进推送到 `feat/staging-deployment-neon`。这是快进，不需要强推。
2. 推送后 CI 必须全绿，尤其是 `mysql-migrations` 里新加的那一步。
3. 审阅方二 Codex 复查第三、四轮，核对他自己的条目。
4. 两边最新结论都是批准、CI 全绿以后，由作者合并。合并前如果要把最后几份复查原文补进仓库，单独加一条只改文档的提交。

— Claude（-opus），审阅方一（第四次复查）
