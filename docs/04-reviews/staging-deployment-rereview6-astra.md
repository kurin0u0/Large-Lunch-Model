审阅结论：批准

| 项目 | 内容 |
|---|---|
| 审阅者 | ChatGPT（Codex，`-astra`），后端和算法负责人，审阅方二 |
| 复查基线 | `bdc90ba` |
| 新 HEAD | `3203eb6`，干净的 detached HEAD，共 3 条提交、15 个文件 |
| 审阅方式 | 仅复查第八轮 diff、直接调用的代码、第五次复查原文、审阅方一补充说明及处理记录第十节。执行两个 Shell 脚本的 `bash -n`、Python 临时目录故障注入及 `health-monitor.sh` 标记检查函数的桩测试。发布目录内容校验使用假数据替代，保留实际链接、标记及清理逻辑。未重复运行审阅方一已完成的回归测试，未运行部署、备份及巡检主流程，未连接 MySQL、容器或远程主机。临时目录已清理，仓库无修改。`git diff --check` 另报已归档的审阅记录第 53 行存在行尾空格。 |
| 总体结论 | **批准。** 上一次的 P1 已关闭，本轮未发现新的 P0、P1。`astra-R6-P2-1` 对缺失字段的防护已经生效，但对字段之间及其与磁盘状态之间的矛盾仍处理不完整。另发现可复现的恢复、备份测试模式及 CI 清理边界问题，建议继续修复。批准范围限于本地 `3203eb6`，实际合并仍须满足协作流程 §6.3 的双审阅及 CI 要求。 |

## 一、上一轮意见逐条核实

| 编号 | 核实结果 | 依据 |
|---|---|---|
| astra-R6-P1-1 | **已解决** | `deploy/release_manager.py:287–377,550–645,998–1002`、`scripts/ops/health-monitor.sh:31–54`。已带 `.failed-release` 的候选也会补写并读回未恢复指针，解析失败保留原标记并阻断部署。独立注入指针读回不符、原位标记写入失败及最终删除失败，均保留进行中标记，故障解除后再次 preflight 成功。 |
| astra-R6-P2-1 | **部分解决** | `deploy/release_manager.py:305–346,429–461,575–600`、`scripts/ops/check-staging-config.py:1689–1744`。缺候选、半套 `prior_*` 和无效恢复目标已有防护，旧格式兼容。实测保留合法候选名、将两个 `prior_*` 同时设为 `null`，仍会删除现有健康双链，未满足上次要求的磁盘状态一致性检查。 |
| astra-R6-P2-2 | 已解决 | `deploy/release_manager.py:888–916,1005–1019,1046–1075`、`scripts/ops/check-staging-config.py:1746–1768`。两条清理路径均保护候选及两个 prior 目标，解析失败发生在破坏性清理之前。另实测恢复所需目录已经缺失时拒绝改链，保留恢复证据。 |
| astra-R6-P2-3 | 已解决 | `scripts/backup/backup-mysql.sh:143–158,201–208`、`scripts/ops/backup_config.sh:46–59,81–90`、`scripts/ops/check-staging-config.py:1964–2025`。两个辅助文件检查已移至可信目录赋值之后，普通备份缺少依赖时可以记录失败，非法目录仍不会获得写入资格。测试模式的额外副作用见第二节。 |
| astra-R6-P3-1 | 不改的理由可以接受 | `scripts/backup/verify_restore_manifest.py:109–126,220–247,309–311`、`docs/staging-deployment/review-resolution-neon.md:372`。非强制 legacy 模式仍会跳过部分 catalog 比较，但明确返回降级等级，强制一致性模式仍拒绝。接受第二阶段结合旧归档处理及 v2 重建统一解决，原有验证范围缺口仍须保留跟踪。 |
| astra-R6-P3-2 | 已解决 | `scripts/backup/verify_backup_artifact.py:25–30,101–105,181–185,210–229,261`、`scripts/backup/verify_restore_manifest.py:20–23,42,90–95,125,170`。改变的正则均用于完整字段校验，checksum 已先经 `splitlines()`。对照 `backup-mysql.sh:455–459,541–544,627` 的生成格式，没有发现正常归档需要前缀匹配的情况。 |
| astra-R6-P3-3 | 已解决 | `deploy/release_manager.py:380–412`、`deploy/staging.sh:292,308–310`、`deploy/staging_runtime.sh:174–195`。已校验解析后的直接父目录及名称。实测候选存在、已改名后传原路径、传改名后路径、候选已删除及重复清除均成功。 |
| astra-R6-P3-4 | 已解决 | `.github/workflows/ci.yml:397–410,424–433,499–505`。通用 cleanup 已显式排除 `largexlunch_ci`，并发抢先创建导致本次建库失败时不会再删除对方的库。本站点自行建库后初始化失败的漏清理问题见第二节。 |
| astra-R6-P3-5 | 已解决 | `.github/workflows/ci.yml:367–372,419–421,608–625`。`CREATE USER` 成功后立即设置标志，随后单独执行 `GRANT`，授权失败会进入带创建标志的 EXIT cleanup。正常路径仍检查初始化失败码及预期拒绝原因。 |
| astra-R6-P3-6（手册） | 已解决 | `docs/05-delivery/backend-delivery.md:88–93`、`docs/staging-deployment/lld-neon.md:47`。两处均已限定升级时的可执行路线，步骤 2c 明确要求需要暂停的旧 cron 已经暂停，2d、2e 验证后才恢复或切换。 |
| astra-R6-P3-6（候选配置目录命令） | 不改的理由可以接受 | `docs/staging-deployment/review-resolution-neon.md:373`、`docs/05-delivery/backend-delivery.md:88–91`。当前手册已撤下没有配套命令的选项，完整的 `--root`、`LUNCH_ENV_DIR` 及原子切换方案由第二阶段既有主机升级单承接，延期不影响当前指定路线。 |
| §10.3：astra-R5-P1-3 | 已解决 | `docs/staging-deployment/review-resolution-neon.md:381`、`deploy/release_manager.py:349–377,610–645`。映射到 `astra-R6-P1-1` 成立，原位失败标记已存在时仍可补写指针，写入或验证失败时保留重试依据。 |
| §10.3：astra-R5-P2-2 | 已解决 | `docs/staging-deployment/review-resolution-neon.md:382`、`deploy/release_manager.py:429–461,888–900,1057–1075`。原有恢复目标可能先被独立清理删除的问题已关闭。字段矛盾属于 `astra-R6-P2-1` 仍未完成的部分。 |
| §10.3：astra-R4-P1-2 | 已解决 | `docs/staging-deployment/review-resolution-neon.md:383`、`deploy/release_manager.py:550–575,610–645`、`scripts/ops/health-monitor.sh:17–54`。映射成立，上一轮遗留的持久告警补写缺口已关闭。 |
| §10.3：astra-P1-3 | 部分解决 | `docs/staging-deployment/review-resolution-neon.md:384`、`deploy/release_manager.py:305–346,581–645`。正常中断恢复、未恢复指针及清理保护的映射成立，原 P1 后果已关闭。但“坏标记拒改链全部闭合”的表述仍过宽，见第二节。 |
| §10.3 未列出的 astra-R4-P2-2 | 不改的理由可以接受 | 第五次复查原文 `docs/04-reviews/staging-deployment-rereview5-astra.md:43` 另有这一条“部分解决”。`docs/staging-deployment/review-resolution-neon.md:330,340` 已将时钟回拨及 generation 明确移交第二阶段，本轮没有改变该决定，不能将其计为已经解决。 |

## 二、本轮剩余及新增问题

### P2

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 正常运行能否碰到 | 建议怎么改 |
|---|---|---|---|---|---|
| P2（原问题未完全关闭） | `deploy/release_manager.py:305–346,464–480,575–600` | `astra-R6-P2-1` 仍允许字段格式合法但与磁盘矛盾的标记删除有效双链。 | 先用 `mark_deploy_in_progress` 生成 `previous=A`、`current=B`、候选 C 的正常记录，再只将两个 `prior_*` 改为 `null`。实测 preflight 删除 A、B 两条链接，原位标记 C，删除进行中记录，随后再次 preflight 仍返回无当前版本。 | 正常串行部署不会。需要人为误改、错误恢复记录或主机文件损坏。 | 在改链前核对记录与实际双链能否对应晋升前、仅切换 `previous`、已切换 `current` 等合法状态。记录声称首次部署而磁盘已有不相关健康双链时保留现场并拒绝自动修复。 |
| P2（新增） | `deploy/release_manager.py:613–631,978–983` | preflight 忽略 `protected_untouched` 的具体原因，可能给健康的 `previous` 写入 `.failed-release`，使下一次部署无法通过预检。 | 用正常生成的记录仅将 `candidate` 改为 A，即 `prior_previous` 指向的健康目录。实测第一次 preflight 成功，A 被标记失败，未恢复指针指向 A，真正候选 C 未被标记，进行中记录被删除。第二次 preflight 因 `previous` 指向失败目录而抛出 `ReleaseError`。 | 正常候选由 `mktemp` 独立创建，不会发生。需要错误标记或人为破坏，后果是污染有效回滚目录并阻断后续部署。 | 在修改链接或失败标记前拒绝候选与合法 prior 目标重合的矛盾记录。处理 `protected_untouched` 时区分保护来源，只有确认是本次原位失败候选时才补写，禁止绕过健康双链保护。 |

### P3

| 级别 | 文件:行号 | 问题 | 什么情况下会发生 | 正常运行能否碰到 | 建议怎么改 |
|---|---|---|---|---|---|
| P3 | `deploy/release_manager.py:616–631,998–1002` | 普通残留候选会重复写入并验证同一个未恢复指针，第二次写入失败会使已经完成持久化的 preflight 仍然报错。 | 通过 `replace_fn` 计数并仅在第二次替换时抛出异常。实测第一次已写入正确指针，第二次失败后 preflight 抛出 `ReleaseError`，保留进行中标记，下一次可以成功。 | 正常中断恢复必然经过两次写入，产生实际错误还需要第二次写入时出现磁盘或权限故障。 | 使用 `handle_failed_candidate` 的返回值。`marked_in_place` 已完成写入及验证，直接复用结果，仅在确认需要补写时再次调用 helper。 |
| P3 | `deploy/release_manager.py:305–316,550–575,1215–1220`、`scripts/ops/health-monitor.sh:36–47` | 部分损坏标记绕过预期的恢复标记和即时告警路径。 | 候选字符串含 JSON 转义的 NUL 时，实测 `Path.resolve()` 抛出 `ValueError`，没有写入 `.promotion-recovery-needed`，再次 preflight 重现。另测仅缺一个 `prior_*` 时，preflight 正确拒绝，但新鲜标记的巡检没有立即告警。 | 正常写入不会。需要人为改坏标记或文件损坏，原进行中标记仍保留，后续仍有超时告警。 | 将非法路径字符及路径解析异常统一转成 `ReleaseError`，巡检与 preflight 共享候选及成对 prior 字段的结构检查，补充这两类负向测试。 |
| P3 | `scripts/backup/backup-mysql.sh:143–151,205–208,217–230,237–257,411–417` | 本轮后移的依赖检查会让纯配置打印、direct snapshot 测试在依赖缺失时写入正式备份失败状态。 | 显式启用 `--ci-test-mode` 和对应测试开关，配置目录合法且可写，Flyway SQL 或 release manager 不可读。此时 `STATUS_DIR` 已赋值，两个测试分支均尚未设置 `SUCCESS=true`，EXIT 会写入 `latest-scheduled-status.json` 等文件。 | 完整检出的正常 CI 不会。测试环境不完整且复用真实备份目录时可以发生，会覆盖上一次真实任务状态。 | 在赋值前识别并验证两种只读测试模式，使其整个生命周期不启用状态写入。普通备份继续保留当前早期失败记录逻辑。增加缺依赖且测试目录零状态写入的断言。 |
| P3 | `.github/workflows/ci.yml:424–433,499–505` | 通用清理排除 sentinel 后，本次成功建库、后续初始化失败时会漏删本次创建的库。 | 第 504 行同一条命令执行 `CREATE DATABASE`、`CREATE TABLE` 和 `INSERT`。建库成功后，建表或插入失败，`set -e` 进入 EXIT，创建标志仍为 `false`，专用清理与通用清理均跳过该库。 | 正常 CI 不会。需要初始化 SQL 失败、权限异常或中途连接故障。影响限于测试实例，不会把失败冒充通过。 | 与本轮 c6 相同，单独执行 `CREATE DATABASE`，成功后立即设置 `CREATED_SENTINEL_DB=true`，再执行建表及插入。保留通用清理的排除规则。 |
| P3 | `docs/05-delivery/backend-delivery.md:118`、`docs/staging-deployment/lld-neon.md:60`、`deploy/release_manager.py:534–539,610–645` | 人工恢复说明没有明确未恢复候选仍在运行时，清除两个标记之前必须满足的持久告警条件。 | 损坏标记导致 preflight 写入恢复标记，人工核对发现容器仍使用非 `current` 候选，随后直接按手册移除两个标记，而未实际恢复运行版本或补齐失败标记及未恢复指针。下一次 preflight 已没有原记录可供补写。 | 正常部署不会。需要标记损坏后人工介入，且运行版本仍未恢复。 | 手册明确要求先核实实际镜像及挂载、恢复并验证双链。候选仍在运行时，应先恢复已知健康版本，或重建可信记录并让 preflight 完成持久化；确认恢复成功或持续告警已经建立后才能清除最后的恢复证据。 |
| P3 | `scripts/ops/check-staging-config.py:1674–1687` | 新增的不可读标记测试依赖 `chmod 000` 必然导致读取失败，在具有权限绕过能力的测试环境中会误报。 | 以具有 `CAP_DAC_OVERRIDE` 的 root 运行时，仍可读取测试构造的合法 JSON。候选 `rel-x` 不存在，preflight 会清除标记，随后触发测试失败。 | 普通非 root runner 不会。在具有相应权限的容器或 root 测试环境可以发生。 | 对该标记的读取注入 `PermissionError`，或先确认当前进程确实无法读取，再执行权限相关断言。 |

## 三、重点恢复路径的补充判断

- **新旧标记兼容性。** `deploy/release_manager.py:253–283,287–346` 与 `deploy/staging.sh:291–292,606–610` 的生成格式一致。正常候选名、成对 `null` 的首次部署记录、相对及绝对链接目标都能解析。实测删除两个 prior 字段后的旧标记仍能保留双链、原位标记失败并建立持续告警。正常新标记的巡检没有误报 `deploy_in_progress_marker_unreadable`。

- **preflight 的失败与重试。** `deploy/release_manager.py:429–523,534–645` 的恢复目标检查没有拒绝本次验证的合法中断状态。实测仅切换 `previous` 后可以恢复原目标，已晋升时保留新 `current` 及正确的 `previous`。目标缺失或链接修复失败，会保留进行中记录并建立恢复标记，后续部署等待人工处理。原位标记、指针写入或读回、最终删除失败则保留进行中记录，故障解除后可以重试。

- **回滚及清理。** `deploy/release_manager.py:888–900,991–1019` 的严格解析没有要求原始候选目录必须仍然存在。实测回滚成功改名后，`_prune_renamed_failed_only` 可以在进行中标记仍存在时执行，随后 EXIT 使用原候选路径也能清除标记。新增 `replace_fn` 的默认值及传递方式正确，重复写入问题已单列。

- **备份校验与 CI。** 两个 verifier 的 `fullmatch` 没有发现正常生成格式的兼容性回归。`.github/workflows/ci.yml:684–709` 仍分别检查遗留探测库和 sentinel 数据，c6 仍校验预期拒绝原因。静态检查未发现这三行 CI 改动会使失败场景误报通过，真实 MySQL 8.4 执行结果仍待推送后的 CI 验证。

本轮批准的依据是原 P1 的持续告警丢失路径已经关闭，剩余问题均未达到 P0、P1。建议优先补齐两条 P2，尤其是避免对受健康链接保护的目录写入失败标记。若作者继续修改发布恢复逻辑，按协作流程 §6.3 发回两个审阅位复查。

— ChatGPT（Codex，-astra），审阅方二（第六次复查）