# Large-Lunch-Model

百模百味，寻找你最喜欢的赛博饭友。

面向悉尼 CBD 及周边的门店和菜品目录，以可追溯的菜单事实支持预算内选餐，逐步扩展不同 Model、Persona 与 Skill。

## 2026-12-21 · 多 Agent 协作流程 v2（Opus）

协作方式换成 Owner 画的[泳道图](docs/00-workflow/collaboration-flow.webp)，完整说明见[协作流程 v2](docs/00-workflow/collaboration-process-opus.md)。

- **角色**：Owner 是产品经理。Claude 负责技术和前端，Gemini 负责数据和评审，ChatGPT 负责后端和算法，Grok 负责运维和发布，DeepSeek 救火，可以顶任何位置。
- **每张单**：一单一个短分支，一两天内合。作者开 PR，审阅方一每次都要，高风险加审阅方二，写过代码的人不能审；意见打架由 Claude 裁决，拿不准或是当事方时交 Owner。自动检查全绿后作者自己合进 `main`。
- **发布**：预发冒烟，高危操作（改库、动防火墙、删数据）由 Owner 手动批准，任何时候都不能跳过；Owner 在预发上验收，然后灰度、全量、核实线上，最后交发布报告。
- **节点文档**改为按需求算（[规则 4](docs/00-workflow/agent-workflow.md#规则-4开发节点按需求算)）。需求、数据需求单和派活单用 GitHub Issue 模板开，PR 用 [PR 模板](.github/pull_request_template.md)。
- **审阅**：合入前由 Antigravity（Gemini，审阅方一）审阅。第一轮 15 条意见全部处理，第二轮复查批准，见[审阅处理记录](docs/collaboration-workflow/review-resolution-opus.md)；文档检查脚本 `tools/docs/check_workflow_docs.py` 逐字核对原图的 132 处文字。
- **确认**：2026-12-25 Owner 确认流程文档第 11 节的 10 条补充规则，本节点完成。用 GitHub 自带的看板、原生 Review 和规则集落地流程，另开需求 [#11](https://github.com/kurin0u0/Large-Lunch-Model/issues/11)。
- 安全扫描、评测集回归、灰度和监控等还没有，缺口清单在流程文档的 6.4 和 7.1。节点文档：[docs/collaboration-workflow/](docs/collaboration-workflow/spec-opus.md)。

## 2026-12-21 · 全栈云部署与运维工程 Phase 1（Neon）

补齐面向单台 Linux x86_64 预发主机的全栈云部署编排、加密备份恢复与本地真后端联调工程（零 Cloudflare 依赖即可完成 Phase 1，不弱化任何线上安全守卫；公开仓库部署执行通道在 Owner 拍板前不注册自托管 Runner）：

- **统一前端与边缘容器**：新增 [apps/web/Dockerfile](apps/web/Dockerfile)（构建期保留 ADR 0020 live Turnstile 守卫与 `pnpm check:dist`，运行期使用固定 digest 的非特权 Nginx 1.30.6 并内置独立 `/healthz` 配置），统一 [deploy/nginx.conf](deploy/nginx.conf) 与本地版 [deploy/nginx.local.conf](deploy/nginx.local.conf)（内部 `ingress` 固定 `cloudflared` 可信 IP、SPA/CSP、大小写与扩展名完整 404 屏蔽、SSE 无缓冲与同构 JSON 413 + CORS、调用方 `X-Request-Id` 透传与脱敏日志，见 [ADR 0024](docs/adr/0024-unified-unprivileged-web-nginx-neon.md)）。
- **Staging 编排与三镜像 CI/CD**：升级 [deploy/compose.staging.yaml](deploy/compose.staging.yaml)、[deploy/staging.sh](deploy/staging.sh)、[deploy.yml](.github/workflows/deploy.yml) 与 [ci.yml](.github/workflows/ci.yml)（含 `scripts/ops/check-staging-config.py` 结构化校验）；本节点管理的 Compose 与前端 Dockerfile 外部基础镜像均固定多架构 digest；Redis 通过受限配置文件开启 `requirepass`（零 argv 密码）并保持 `noeviction`；配套 `4gb` / `2.4gb` 版本化内存档模板、应用容器 `read_only` + `cap_drop: [ALL]`、加密部署前备份、镜像+配置原子回滚与 `cloudflared` 就绪校验（[ADR 0025](docs/adr/0025-redis-auth-noeviction-and-resource-pinning-neon.md)）。
- **宿主机、离线备份恢复与巡检**：新增 [deploy/bootstrap-vps.sh](deploy/bootstrap-vps.sh)（部署账号/属主/cron/内存档/同机安全 UFW/Phase 2 留空 fail closed，绝不在主机生成备份私钥）、[deploy/init-db-users.sh](deploy/init-db-users.sh)（四类最小权限账号、转义库名 `_` 通配符、迁移后按表授权与正负向验权）、[scripts/backup/generate-backup-keypair.sh](scripts/backup/generate-backup-keypair.sh)、[scripts/backup/backup-mysql.sh](scripts/backup/backup-mysql.sh)（专用 `llm_backup` 加密备份、校验后发布成功标记与限定范围 R2 清理）、[scripts/backup/restore-drill.sh](scripts/backup/restore-drill.sh)（`--network none` + tmpfs 数据目录 + 强制 `.sha256`/`.meta.json`/选择性重放校验）与 [scripts/ops/health-monitor.sh](scripts/ops/health-monitor.sh)（专用 `llm_monitor` 巡检，[ADR 0026](docs/adr/0026-asymmetric-streaming-backup-and-two-phase-rollout-neon.md)）。
- **评审与验证**：合入前由 Claude（`-opus`）与 Codex（`-astra`）独立双审（共 54 条意见），逐条处理记在[审阅意见处理记录](docs/staging-deployment/review-resolution-neon.md)；完整本地真后端验证入口见 [scripts/verify-fullstack.sh](scripts/verify-fullstack.sh)，各验收项的实际验证环境与 Phase 2 待执行项见 [AC](docs/staging-deployment/ac-neon.md)。

```sh
./scripts/verify-fullstack.sh   # 本地零 Cloudflare 跑通全栈真后端联调 + 加密备份恢复演练 + 监控验证
```

本节点文档：[Spec](docs/staging-deployment/spec-neon.md)、[AC](docs/staging-deployment/ac-neon.md)、[TDD](docs/staging-deployment/tdd-neon.md)、[HLD](docs/staging-deployment/hld-neon.md)、[LLD](docs/staging-deployment/lld-neon.md)、[ADR 0024–0026](docs/adr/)、[API 说明](docs/staging-deployment/api-neon.md)、[审阅意见处理记录](docs/staging-deployment/review-resolution-neon.md)、[全栈 CI/CD 与部署手册](docs/05-delivery/backend-delivery.md) 与 [CHANGELOG](CHANGELOG.md)。

## 2026-12-20 · React 前端应用（Opus）

前端应用写好了，在 [apps/web/](apps/web/README.md)。目前先连 mock 数据，后端接口稳定后可以直接联调。

- **页面**：首页、搜门店、搜菜品、门店详情、菜品详情、问 AI 娘、登录、注册、找回密码、我的，桌面和手机两种布局，浅色和暗色两种主题，五位 AI 娘可选，与 [规范 v0.4](docs/03-specs/frontend/frontend-ui-ux-spec-opus.md) 和原型一致。
- **技术栈**：React 19、TypeScript、Rsbuild（字节 Rspack）、React Router 7、Ant Design 6、TanStack Query、Zustand、Axios、i18next，测试用 Vitest、React Testing Library、Playwright。选型理由见 [ADR 0015](docs/adr/0015-react-frontend-stack-opus.md)。
- **评审**：合入前由 Codex 和 Antigravity 各做了一轮 CR，52 条意见全部处理，见[评审处理记录](docs/frontend-web/review-resolution-opus.md)。
- **安全**：登录 token 只放在内存里，换账号会清掉上一个账号的内容；收费的 AI 请求从不自动重发，断线后只查原请求；生产构建缺 Turnstile site key 会直接失败，产物里没有 mock；Nginx 配置带 CSP。界面不显示模型名。
- **验证**：268 项单元与组件测试、58 项端到端测试（桌面 1280 与手机 390、无横向滚动、浅色和暗色 axe 无障碍、暗色首屏无闪烁、键盘走完整条流程），CI 的 `web` 任务还检查生产构建和产物。要连真实后端才能确认的项列在 [AC](docs/frontend-web/ac-opus.md) 最后一节。

试用：

```sh
cd apps/web && pnpm install && pnpm dev:mock   # 打开 http://localhost:3000，账号 demo@example.com / lunch1234
```

右下角的「Mock 场景」可以切换各种状态。本节点的文档有 [Spec](docs/frontend-web/spec-opus.md)、[AC](docs/frontend-web/ac-opus.md)、[TDD](docs/frontend-web/tdd-opus.md)、[HLD](docs/frontend-web/hld-opus.md)、[LLD](docs/frontend-web/lld-opus.md)、[ADR 0015–0020](docs/adr/)、[API 说明](docs/frontend-web/api-opus.md)（没有后端接口变更，列出了联调前要确认的缺口）、[评审处理记录](docs/frontend-web/review-resolution-opus.md)和 [CHANGELOG](CHANGELOG.md)。

## 2026-12-19 · 暗色主题与 AI 娘看板娘（Opus）

前端规范和原型升到 v0.4。

- **暗色主题「夜港」**：底色是深海军蓝，主色是港湾灯光蓝，樱粉和暖黄仍然只做点缀。默认跟随系统设置，也可以在「我的 → 外观」里手动切换。浅色效果和以前完全一样。
- **AI 娘看板娘**：使用 [lmy414/ai-chan-sheets](https://github.com/lmy414/ai-chan-sheets) 的公开形象（原作 ZipZipPipe），有 GPT、Claude、Gemini、Grok、DeepSeek 五位可选。首页和登录页显示全身立绘，聊天页显示半身像，表情会跟着思考、说话、出错等状态变化。**选哪位只影响形象，不会切换模型**。
- **授权**：素材许可是 CC BY-NC-SA 4.0，只能非商业使用。素材目录附有[署名说明](docs/02-design/frontend/prototype-opus/assets/ai-chan/README.md)。网站加广告、收费或正式公开上线之前，需要先取得原作者的授权。
- **验证**：`node tools/prototype/check_prototype.mjs` 共 257 项检查，全部通过。检查覆盖两种主题下的 10 个界面、两种视图、全部状态、27 组对比度、五位 AI 娘的立绘与表情，以及主题和角色选择在刷新后是否保留。

查看方法：用浏览器打开[原型](docs/02-design/frontend/prototype-opus/index.html)，顶部工具条可以切换主题和 AI 娘。本节点的文档有 [Spec](docs/frontend-theme-persona/spec-opus.md)、[AC](docs/frontend-theme-persona/ac-opus.md)、[TDD](docs/frontend-theme-persona/tdd-opus.md)、[HLD](docs/frontend-theme-persona/hld-opus.md)、[LLD](docs/frontend-theme-persona/lld-opus.md)、[ADR 0012–0014](docs/adr/)、[API 说明](docs/frontend-theme-persona/api-opus.md)（本节点没有 API 变更）和 [CHANGELOG](CHANGELOG.md)。

## 2026-12-19 · 前端 UI/UX 设计（Opus）

前端的样子和每种情况下显示什么，现在都有了可以照着实现和验收的规范。前端应用代码还没有开始写。

- **视觉**：「港湾绘本」风格。港湾蓝主色、樱粉点缀、暖白底，页脚上方有一条淡淡的悉尼线稿天际线。看板娘是原创角色「小午」，即 Large Lunch Model 本身的娘化，有 idle / thinking / speaking / error 四种状态，与模型解耦。
- **页面**：首页、搜门店、搜菜品、门店详情、菜品详情、问小午、登录、注册、找回密码、我的，共 10 个界面，桌面和手机两种布局。
- **状态**：18 种聊天状态、8 种目录状态和账号错误，与当前后端的错误码和空结果原因一一对应。忌口分普通 / 严格两种模式，普通模式必须展示未知警告。
- **验证**：`node tools/prototype/check_prototype.mjs` 对原型做 111 项检查（10 个界面在两种视图下的显示、横向溢出、控件可访问名称、全部状态、外卖切换、文字对比度），全部通过。需要 `playwright` 与 Chromium。

直接用浏览器打开[原型](docs/02-design/frontend/prototype-opus/index.html)即可查看，顶部工具条可以切换界面、状态和手机视图。本节点包含 [Spec](docs/frontend-ui-ux/spec-opus.md)、[AC](docs/frontend-ui-ux/ac-opus.md)、[TDD](docs/frontend-ui-ux/tdd-opus.md)、[HLD](docs/frontend-ui-ux/hld-opus.md)、[LLD](docs/frontend-ui-ux/lld-opus.md)、[ADR 0008–0011](docs/adr/)、[API 说明](docs/frontend-ui-ux/api-opus.md)（本节点无 API 变更）和 [CHANGELOG](CHANGELOG.md)。完整规范见 [前端 UI/UX 设计规范 v0.3](docs/03-specs/frontend/frontend-ui-ux-spec-opus.md)。

## 2026-12-19 · 后端双评审与修复（Astra）

本次结合 [Claude Code / Opus](docs/04-reviews/backend-code-review-opus.md) 与 [Antigravity / Gemini Neon](docs/04-reviews/backend-code-review-neon.md) 的独立 CR，按新版交付规则合入开发计划、评审、实现与回归测试。

- 普通忌口模式排除已知和疑似成分，保留未知项并显示警告。`STRICT` 要求人工证据。推荐返回警告并区分无候选与缺少核实，已完成的 SSE 重放可直接恢复结果。
- Flyway V11 分离发布与核实版本。审核员可一次原子提交 1–100 项属性，无关核实不打断翻页和推荐。真实 release 要求导入人员和审核、发布人员分离。
- V12 分开计算在途请求与待核账费用，保留超出预估的真实用量。未准入失败可重用幂等键。正常 refresh 不再中断已开始的推荐，跨域客户端能够读取认证失败响应。
- 并发刷新提供 15 秒宽限。发信失败退还对应用途额度。公开目录支持条件 GET，Agent 元数据有界缓存。非 local 数据库连接要求 TLS，Maven 构建要求 JDK 21。

同步合入 [Opus 前端设计规范](docs/03-specs/frontend/frontend-ui-ux-spec-opus.md) 与[可点击原型](docs/02-design/frontend/prototype-opus/index.html)。原型使用示例数据，前端应用尚未接入后端。

本地运行见[启动说明](#启动本地后端)，复验见 [CI/CD 手册](docs/05-delivery/backend-delivery.md)。本节点包含 [Spec](docs/backend-review/spec-astra.md)、[AC 与 CR 处理记录](docs/backend-review/ac-astra.md)、[TDD](docs/backend-review/tdd-astra.md)、[HLD](docs/backend-review/hld-astra.md)、[LLD](docs/backend-review/lld-astra.md)、[ADR](docs/adr/)、[API 变更](docs/backend-review/api-astra.md) 和 [CHANGELOG](CHANGELOG.md)。

## 2026-12-19 · 数据挖掘 V5 后续三项闭环（Neon）

在完成 V5 四项 P0 修复与两份同行审阅闭环后，进一步落地了 [数据挖掘 V5 规范（Neon）](docs/03-specs/data/data-mining-v5-spec-neon.md) §8 的全部三项产品与验收决策（**零修改既有 Flyway `V1`–`V9`**；新增前向迁移 `V10__facet_verification_carry_forward.sql`）：

| 项目 | 落地与验证摘要 |
| --- | --- |
| **1. 隔离盲标验证与 `allergens:1.7.0`**（P0-B / Opus P1-7 / Astra B4） | [eval_gold_set.py](services/enrichment/eval_gold_set.py) 升级为全 172 分层保底抽样（支持 `--seed`/`--out`）；通过只读隔离 `blind-food-annotator` 子 Agent 完成三轮 300 规格盲标（`seed=20261213` 暴露 `1.5.0` 仅 55.93% 过敏原召回 -> `1.6.0` 修复蛋白误报与酱油/菜系传导 -> `seed=20261214` 暴露烧烤/小吃/韩式芝麻缺口 -> 冻结 **`allergens:1.7.0`**）。在全新零样本 Round 3 留出集（`seed=20261215`，250 条未见规格）上实测蛋白 Precision **95.31%**、12 项过敏原 Recall **89.34%**（花生/树坚果 100%、鱼类 98.28%，CLI 退出码 `0`，诚实保留 `independence_verified=false` / `PENDING_INDEPENDENCE_AUDIT` 待外部人工签字） |
| **2. 跨 Release `facet_verification` 结转**（Opus P1-3） | 新增 [V10__facet_verification_carry_forward.sql](services/business-api/src/main/resources/db/migration/V10__facet_verification_carry_forward.sql)（为 `facet_verification` 增加 `source_release_id`/`content_fingerprint` 并新建 `facet_reverification_queue`）与纯领域服务 [ReleaseCarryForward.java](services/business-api/llm-domain/src/main/java/com/largelunch/domain/catalog/ReleaseCarryForward.java)；前向发布仅在规格内容 `SHA-256` 指纹一致、无新增冲突且无风险升级时安全结转核实记录，否则失效并自动进入优先复核队列，且严禁合成 `demo` 泄漏或回滚误结转 |
| **3. `GUEST` 计入门店 `budget_tier`**（Opus P2-3） | [tier1.py](services/enrichment/tier1.py)、[tier2.py](services/enrichment/tier2.py)、[migrate.py](services/enrichment/migrate.py) 与 [eval_gold_set.py](services/enrichment/eval_gold_set.py) 统一计入 `price_condition IN ('STANDARD', 'GUEST')`，与 Java 预算准入完全对齐；`Sundeck Brasserie` 堂食中位价为 **AUD 28.00**（`22_TO_30`），全库 `UNKNOWN` 门店 `24 -> 23`，`MEMBER_ONLY`/`UNKNOWN` 继续严格排除 |

## 2026-12-13 · 数据挖掘 V5 修复与同行审阅闭环（Neon）

基于 [Opus V4 复核提案](docs/02-design/backend/backend-development-proposal-opus.md)（P0-A..P0-D 与 §2.4）以及两份独立同行审阅（[Codex/Astra 审阅](docs/04-reviews/data-mining-v5-review-astra.md) 与 [Claude Code/Opus 审阅](docs/04-reviews/data-mining-v5-review-opus.md)），完成了 V5 数据挖掘与安全缺陷的完整闭环修复，详见正式 [数据挖掘 V5 规范（Neon）](docs/03-specs/data/data-mining-v5-spec-neon.md)（**零修改既有 Flyway `V1`–`V8`**；新增前向迁移 `V9__exact_variant_key_collation.sql` 消除 MySQL 大小写/重音碰撞；SQLite 侧通过原子化 `BEGIN IMMEDIATE` 的 V5 迁移对齐）：

| 编号 | 修改内容 | 关键落地与验证 |
| --- | --- | --- |
| **P0-A** 刺身/寿司与海鲜过敏原 | [allergens_and_proteins.yaml](services/enrichment/rules/allergens_and_proteins.yaml) 升级至 **`1.5.0`**（补齐鱼类/刺身/日文鱼名/繁体词、`shrimps?`/`squids?`/`crabs?`/`lobsters?`/`octopuses?`/`eels?` 等复数、CJK 混排、`California`/`Volcano` 卷、`agedashi`/`dashimaki` + `kombu dashi` 屏蔽、`shellfish` 否定屏蔽）；[tier1.py](services/enrichment/tier1.py) 规范化标签并解析带冒号/列表 `Contains` 子句；[tier2.py](services/enrichment/tier2.py) 修复 `desc_confirmed` 跳过后回落 `likely`、`Not Vegetarian` 否定与肉类冲突不被 `(V)` 压制；[guard.py](services/enrichment/guard.py)/[reduce.py](services/enrichment/reduce.py) 局部阴性兜底并写可追溯证据；[import_catalog.py](tools/catalog-release/import_catalog.py) 与 [CatalogValidation.java](services/business-api/llm-domain/src/main/java/com/largelunch/domain/catalog/CatalogValidation.java) 同步反模式鱼类屏蔽 | 本地主库按 `v5.0.0-neon` 重算：`allergen_fish` 达 `761` 确认 / `676` 可能（`CONFIRMED_ABSENT 0`），海鲜蛋白无过敏原漏标 = **0**，`shrimps`/`squids` 与非素 `laksa`/`tom yum` 漏标 = **0**，导入器反模式 0 误改 |
| **P0-B** 盲标严格拒收与口径统一 | [eval_gold_set.py](services/enrichment/eval_gold_set.py) 实施严格嵌套白名单（禁额外顶层键、`gold` 嵌套键与重复 JSON 键）、枚举类型校验、95%/85% 门槛判定与 `independence_verified=false` 分离（未审核或未达标 `acceptance_passed` 恒为 `false`）；缺文件、非盲标、未达标或十店价格失配均返回退出码 **`2`** 并原子写入失败报告；新增 `price-audit` 独立子命令 | 统一将历史 95.36% / 96.92% 改称“自检一致率”并注明原分母；[test_blind_review.py](services/enrichment/tests/test_blind_review.py) 覆盖嵌套泄漏/缺文件/低召回/畸形行拒收；独立人工盲标仍待人工执行 |
| **P0-C** 逐属性 `facet_verification` 与精确键隔离 | 新增 [V9__exact_variant_key_collation.sql](services/business-api/src/main/resources/db/migration/V9__exact_variant_key_collation.sql) 将 MySQL `catalog_offer`/`facet_verification` 键列统一为 `COLLATE utf8mb4_0900_bin`，杜绝 `CHICKEN`/`chicken` 与 `CAFE`/`CAFÉ` 跨规格误放行；SQLite V5 建 `facet_verification` 与离线参考器 [strict_filter.py](services/enrichment/strict_filter.py)（`has_human_verified` 仅作展示） | Python（[test_v5_p0_fixes.py](services/enrichment/tests/test_v5_p0_fixes.py)）与 Java/MySQL 8.4（[CatalogReleaseTest.java](services/business-api/llm-bootstrap/src/test/java/com/largelunch/catalog/CatalogReleaseTest.java)）双端证明：仅核 `protein_chicken` 不放行 AUTO 花生阴性，且核实严格区分大小写与重音（覆盖 `items` 与 `candidates`） |
| **P0-D** `price_condition` 默认 `UNKNOWN`、原子迁移与预算隔离 | SQLite V5 通过 `BEGIN IMMEDIATE` 原子重建 `prices`（`DEFAULT 'UNKNOWN'` + `CHECK` + 先检 FK 后记账）；MySQL V9 将 `price_condition` 升为 `utf8mb4_0900_bin` 拒收小写；[phase0.py](services/enrichment/phase0.py) 实施单调优先级（上游 `MEMBER_ONLY`/`PROMO` 不弱化、粘性 `UNKNOWN` 不静默升格、检查描述/连字符/分钟）；[import_catalog.py](tools/catalog-release/import_catalog.py) 精确匹配窗口、拦截旧快照脏 `STANDARD` 并校验同批 `mining_run_id`；独立 MySQL dump 补 V5 安全 DDL | 实库分布：`STANDARD 8,145`、`UNKNOWN 1,611`（全部非 `VALID` 行）、`GUEST 107`、`MEMBER_ONLY 84`、`TIME_WINDOW 4`、`PROMO 2`；Python 与 Java/MySQL 8.4（[CatalogSearchTest.java](services/business-api/llm-bootstrap/src/test/java/com/largelunch/catalog/CatalogSearchTest.java)）双端验证默认 `UNKNOWN`、大小写敏感 `CHECK` 及 `MEMBER_ONLY`/`UNKNOWN` 不进预算 |

### V5 数据挖掘复现与验收命令（本地）

```bash
# 1. 运行全量 V5 管线（SQLite V5 原子迁移 + Phase 0 + Tier 1/2 + Guard + Reduce + 原子导出，0 次外部 LLM 调用）
python3 services/enrichment/run_pipeline.py

# 2. 运行 160 项 enrichment 单测与本地主库不变量 + 52 项多格式对账 + 目录导入器只读校验
PYTHONPATH=. pytest -v services/enrichment/tests/
python3 services/annotation/verify_db.py
python3 tools/catalog-release/import_catalog.py

# 3. 盲标验收检查（默认退出码 2 拒收；对本地盲标集跑 evaluate 退出码 0；十店价格独立复核用 price-audit）
python3 services/enrichment/eval_gold_set.py price-audit
python3 services/enrichment/eval_gold_set.py --allow-self-check

# 4. 运行 Java 全套 32 项 MySQL 8.4 集成测试与 Spotless（需 Java 21 与 Docker）
(cd services/business-api && ./mvnw -B -ntp verify)
```

> 本地已通过 **160 / 160** 项 enrichment 测试（含 14 项本地 SQLite 不变量）、**32 / 32** 项 Java/MySQL 8.4 集成测试（Flyway V1–V10 + Java 21 Spotless 通过）、**52 / 52** 项 `verify_db.py` 与 `import_catalog.py` 只读校验（99 门店 / 9,910 报价，`allergens:1.7.0`）。真实菜单、盲标工作表与本地数据库均保持 gitignored，未上传、未公开、未送外部模型。

## 2026-12-13 · Astra 后端交付

[最终设计](docs/02-design/backend/backend-final-astra.md) 合并了 [Opus](docs/02-design/backend/backend-development-proposal-opus.md) 与 [Neon](docs/02-design/backend/backend-development-proposal-neon.md) 的草稿。后端包括一个六模块 Java 服务和一个内部 FastAPI 服务。前端可按 [OpenAPI](contracts/openapi/business-api.json) 联调，当前契约有 43 个路径、45 个 HTTP 操作。

| 模块 | 已实现内容 |
| --- | --- |
| [Business API](services/business-api) | Java 21、Spring Boot 3.5、Spring Security、MyBatis-Plus 与 XML、MySQL 8.4、Redis 7、Caffeine、Flyway V1–V12。统一响应、业务错误码、request ID、Spotless 与 ArchUnit |
| [目录与发布](docs/03-specs/api/catalog-api.md) | 门店、菜单、规格级搜索、预算与忌口过滤、来源授权、逐属性人工核实、整批导入、审核、原子发布、撤回与回滚 |
| [认证](docs/03-specs/api/auth-api.md) | 邮箱验证码、Redis Lua 防刷、BCrypt、Access JWT、Refresh Cookie 轮换与重放撤销、密码重置、RBAC |
| [会话与推荐](docs/03-specs/api/recommendation-api.md) | 私人会话、SSE、幂等、跨实例配额、候选与来源复核、取消、迟到 usage 和人工核账 |
| [AI Service](services/ai-service/README.md) | FastAPI、LangChain、mock provider、可选 OpenAI adapter。Java 先审核候选，AI 只在一次性 claim 成功后调用模型 |
| [CI/CD](docs/05-delivery/backend-delivery.md) | GitHub Actions 运行五项 CI 检查。手动 staging pipeline 校验同一提交的 CI，发布测试过的 GHCR 镜像，备份 MySQL，执行 Flyway、健康检查和应用回退 |

### 启动本地后端

使用 Docker Compose v2.24.4+ 和 BuildKit 即可启动。容器会自行编译 Java 21 项目，无需在本机安装 JDK。运行以下命令会使用本机 loopback 端口和独立开发数据库。完整 Compose 模式下，MySQL 与 Redis 只走容器网络，不占用宿主机的 3306 和 6379。

```sh
docker compose -f compose.yaml -f compose.local.yaml up -d --build --wait
curl -fsS http://127.0.0.1:8080/actuator/health/readiness
```

本地打开 [Swagger UI](http://127.0.0.1:8080/swagger-ui/index.html) 或 [Mailpit](http://127.0.0.1:8025/)。默认使用 mock provider、模拟 Turnstile 和本地邮件捕获。空库启动后不会自动发布任何菜单。下列命令只在没有 release 的开发库加载合成样本，随后查询预算内的菜品。

```sh
docker compose exec -T mysql sh -ec '
  export MYSQL_PWD="$MYSQL_PASSWORD"
  test "$(mysql -u "$MYSQL_USER" -N -B "$MYSQL_DATABASE" -e "SELECT COUNT(*) FROM catalog_release")" = 0
  exec mysql --default-character-set=utf8mb4 -u "$MYSQL_USER" "$MYSQL_DATABASE"
' < services/business-api/llm-bootstrap/src/test/resources/catalog/demo.sql
curl -fsS 'http://127.0.0.1:8080/api/v1/menu-items/search?mode=DINE_IN&maxPrice=12.00'
```

停止服务可执行 `docker compose -f compose.yaml -f compose.local.yaml down`，保留开发数据卷。需要开发或运行全套测试时，依照[本地验收说明](docs/05-delivery/backend-delivery.md)使用 Java 21、Maven Wrapper 与 `./scripts/verify-backend.sh`。后端 HTTP 与 SSE 示例见[推荐协议](docs/03-specs/api/recommendation-api.md)。

### 验收与边界

- 本轮后端复验通过 89 项 Java 测试、80 项 FastAPI 测试、161 项 enrichment 测试（含 13 项本地 SQLite 不变量）。2 Java + 2 FastAPI 的 mock 压测中，50 个用户同时提交最多 5 个在途，同账号 10 个 tab 最多 1 个在途，20 个相同 key 只触发 1 次 dispatch。这些是配额验证，不能作为生产吞吐量承诺。
- [V5 数据挖掘规范](docs/03-specs/data/data-mining-v5-spec-neon.md)（承接 [V4 规范](docs/03-specs/data/data-mining-enrichment-spec.md)）已完成规则 `allergens:1.7.0`、三轮 300 规格隔离盲标验证（零样本 Round 3 蛋白 P 95.31% / 过敏原 R 89.34%，待外部人工独立性签字）、MySQL Flyway `V9` 精确键隔离与 `V10` 跨 release 核实结转、SQLite V5 原子迁移与 `GUEST` 预算档统一，并在本地重算主库（0 次外部 LLM 调用）；旧 300 菜样本仅作自检一致率。真实菜单与本地盲标工作表均未上传、未公开、未送外部模型，真实来源默认 `UNKNOWN`，只读校验可运行 `python3 tools/catalog-release/import_catalog.py`。
- 首版推荐限定单人、单店、单渠道的一份已知价规格，未覆盖多件组合或加料定价。Next.js、真实模型、线上发信、live Turnstile、VPS / Cloudflare 和异地备份恢复仍需独立验收。
- [Agent 分支、提交与文档命名规则](docs/00-workflow/agent-workflow.md)：除非 Owner 已决定直接合入 `main`，每张单先开一个短分支；分支名、PR 标题、每条 commit subject（含 merge、squash）以及 Agent 新写的文档文件名，都以执行者的**模型名**小写后缀结尾，例如 `-astra`、`-opus`、`-neon`（是模型名，不是 harness 名）。
- 开发节点按需求算（2026-12-21 起）：一个需求从拍板到全量发布是一个节点，须带齐 Spec、AC、TDD、HLD、LLD、ADR、API doc、[CHANGELOG](CHANGELOG.md) 与本 README 的更新，详见[规则 4](docs/00-workflow/agent-workflow.md#规则-4开发节点按需求算)。
- 当前差距与后续里程碑见 [开发计划书（Opus）](docs/01-requirements/development-plan-opus.md)。

## 2026-12-12

完成了 Kingsford 与 Kensington 两区 99 家餐馆、9,095 个菜品规格的**数据挖掘、忌口/过敏原增强与 Phase 0 数据地基修复（Flyway V4）**，并产出了正式 [数据挖掘与忌口过敏原增强规范（V4）](docs/03-specs/data/data-mining-enrichment-spec.md)：

- **跨 Agent 设计演进**：本轮挖掘**先由 Neon 提出初版设计草案**（[Neon 草案](docs/02-design/data-mining/data-mining-enrichment-design-neon.md)，确立不对等安全原则、卫星表解耦、三层漏斗、`STRICT` / `EXCLUDE_PRESENT` 双轨过滤与 8 类语义陷阱防呆），**随后经 Opus 评审与补充修订**（[Opus 评审版](docs/02-design/data-mining/data-mining-enrichment-design-opus.md)，补充 Phase 0 价格/配送费/新鲜度/占位行清洗、规格级 `(dish_id, variant_key)` 粒度、窄表证据 + 可重建宽表投影、澳洲 FSANZ PEAL 12 项过敏原拆分、美食广场归入 `venue_type`、仅中餐启用二级菜系、`CATERING` 团餐类、以及 `llm_processing_allowed` 合规门禁与 18 个月半衰期时间衰减内部评论特征）；**本轮实施全面采纳了 Opus 补充修订后的方案**，并已将两份设计分支完整合入 `main`。
- **数据库 Schema（Flyway V4）**：在 `services/business-api/src/main/resources/db/migration/V4__add_enrichment_evidence_and_facets.sql` 新增 `channel_fee_observation`（订单级配送费迁出）、`mining_run`、`item_attribute_evidence`（43,962 条字段级证据）、`dish_filter_facets`（9,095 行规格级筛选投影，含 12 项 PEAL 过敏原、6 蛋白、4 认证、内脏/酒精、辣度、份量与 Wilson 热度分）、`restaurant_profile`（99 家门店 13 菜系/中餐 7 细分/餐段/分渠道单人主菜预算档）与 `restaurant_review_features`（99 家内部时间衰减口碑特征，零 PII）；同时为 `prices` 增补 `price_condition`、`evidence_age`、`freshness_state`、`is_placeholder`、`base_price_cents`，为 `dishes` 增补 `menu_label_raw_json`。
- **纯本地合规挖掘管线与验收（`services/enrichment/`）**：严格遵守 `source.llm_processing_allowed = UNKNOWN` 门禁，**0 次外部 LLM 调用**即完成全量确定性 + 规则引擎挖掘与硬代码安全守卫（拦截 2 条 LOW OCR 标签、识别 50 条菜单/配料冲突、强制 5,278 条肉类排素与 1,087 条猪肉排清真）；**64 / 64 项 pytest 单元测试与全库不变量通过**（8 类语义陷阱实库 0 误判），300 菜历史样本的**自检一致率**为 95.36% 和 96.92%（非独立盲标，不可称为 Precision / Recall，亦不可作验收依据），**10 家门店中位价/预算档 10/10 一致**，`verify_db.py` **48 / 48 项全通过**。

### 数据挖掘管线运行与验收（本地）

```bash
# 1. 执行 Phase 0 清洗 + Tier 1/2 挖掘 + Guard 守卫 + Reducer 入库与 MySQL/CSV/规范库导出
python3 services/enrichment/run_pipeline.py

# 2. 运行语义陷阱、Guard 不变量与全库完整性单元测试
PYTHONPATH=. pytest -v services/enrichment/tests/

# 3. 运行 48 项 V1-V4 端到端数据与导出一致性校验，以及 10 店价格复核（历史非盲标样本须显式加 --allow-self-check 仅查看自检一致率）
python3 services/annotation/verify_db.py
python3 services/enrichment/eval_gold_set.py --allow-self-check
```

## 2026-12-10

完成了 Kingsford 与 Kensington 两区全部 99 家餐馆的**菜品数据标注、722 张菜单/菜品原图 CV 识别与分表数据库落地**，并产出了跨团队 [已标注数据与 CV 识别规范](docs/03-specs/data/annotated-data-spec.md)：

- **数据库 Schema（Flyway V3）**：在 `services/business-api/src/main/resources/db/migration/V3__add_annotated_catalog_and_cv_tables.sql` 新增拆分的**核心三表**（`restaurants` 餐馆、`dishes` 菜品、`prices` 价格）、**双渠道专表**（`delivery_ubereats` 外卖/Uber Eats 来源、`dine_in_google_maps` 堂食/Google Maps 来源）、**图片 CV 溯源台账**（`menu_image_cv_annotations`）与 **18 类标准菜品字典**（`dish_type_taxonomy`），继续统一 `utf8mb4`、`DECIMAL(12,2)` AUD、`MENU_SUBTOTAL` 与 `DRAFT` 审核红线。
- **CV 识别与标注管线（`services/annotation/`）**：采用本地 Apple Vision OCR 预扫 + 自适应密度分片（278 组任务）+ 多模态视觉辨析完成全部 **722/722** 张原图分类（`MENU_PRICE_LIST` 237、`MENU_NO_PRICE` 20、`DISH_PHOTO` 420、`DRINK_PHOTO` 29、`STOREFRONT` 11、`OTHER` 5）与菜品抽取，并结合规则+LLM 完成全部菜品 18 类 `dish_type` 归类、25 家缺菜系门店补全，以及 Uber Eats 103 条错位徽章行与 109 条跨类目重复行清洗。
- **本机标注交付里程碑（数据均 gitignored，不入库 Git）**：产出 `data/annotated/` 下的 SQLite、MySQL 8.0/8.4 `.sql`、7 份 UTF-8-BOM CSV 及 `data/exports/large_lunch_annotated_canonical.sqlite`（V1+V2+V3 融合库），覆盖 **99** 家餐馆、**8,160** 道标准菜品、**9,953** 条报价（外卖表 **3,792** 条 + 堂食表 **6,161** 条，其中 CV/OCR 提取 **4,568** 条有效堂食标价；有价门店覆盖率由 48.5% 提升至 **82.8%**，跨渠道对齐 609 对带价菜品），`verify_db.py` 32/32 项自动化校验零失败。

### 标注数据库重建与校验（本地）

```bash
# 从本地采集库与 CV 标注检查点幂等重建 SQLite / MySQL .sql / CSV 与融合规范库
python3 services/annotation/build_annotated_db.py

# 运行 32 项数据完整性、外键、价格合约与多格式对账校验
python3 services/annotation/verify_db.py
```

## 2026-12-02

完成了首批数据基础设施、Flyway SQL 表结构迁移脚本与多区域采集入库管线，并产出了面向数据标注、前后端、算法与运维的 [已采集数据格式规范](docs/03-specs/data/collected-data-spec.md)：

- **数据库 Schema（Flyway V1 + V2）**：在 `services/business-api/src/main/resources/db/migration/` 下实现符合 [数据要求](docs/01-requirements/data-requirements.md) 的核心目录/溯源表（`V1`）与店家评分、菜品评分、商家评论、菜单原图索引、断点续爬表（`V2`），统一 `utf8mb4`、`DECIMAL(12,2)` AUD、`MENU_SUBTOTAL`、UTC 时间与 `Australia/Sydney`。
- **采集与入库引擎**：在 `services/ingestion/` 与 `tools/ingestion/` 实现支持多区域（`kingsford` / `kensington`）的 Playwright 采集、正餐过滤（排除咖啡店/奶茶/甜品/面包房与歇业店）、跨平台地址与名称匹配、原图落盘校验（`data/raw/` + `SHA-256` + R2 `object_key`），支持写入本地 SQLite 并导出 MySQL 8.0 / 8.4 兼容 `.sql`（同时支持配置 `.env.local` 直写 MySQL）。
- **本机首轮采集里程碑（数据均 gitignored，不入库 Git）**：已完成悉尼 **Kingsford (NSW 2032)** 与 **Kensington (NSW 2033 / UNSW 2052)** 的本地采集，累计 **99** 家正餐饭馆（Google Maps 99 + Uber Eats AU 精准匹配 48）、**4,729** 条菜品/Offer、**138** 条店家评分、**1,141** 条菜品评分、**2,757** 条商家评论与 **722** 张高清菜单原图（均处于 `DRAFT` 状态待人工审核/OCR 补价）。DoorDash 触发 Cloudflare 验证已按合规要求停止未绕过；HungryPanda 澳洲区无公开 Web 端，已预留 `--input-json` 离线导入入口。
- **当时尚未实现的模块**：Next.js 前端、Spring Boot 业务服务、FastAPI AI 服务、Docker Compose 与线上 VPS / Cloudflare 部署仍处于待实现阶段。

### 采集管线快速开始（本地）

```powershell
# 1. 创建虚拟环境并安装依赖与 Chromium
cd services\ingestion
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\playwright.exe install chromium

# 2. 启动独立 Chrome 配置窗口完成 Google / Uber Eats 登录（不读取个人 Chrome）
powershell -ExecutionPolicy Bypass -File "..\..\scripts\open-login-chrome.ps1"

# 3. 按区域发现、抓取并同步写入本地 SQLite + 导出 MySQL .sql（支持 kingsford / kensington）
.\.venv\Scripts\python.exe -m ingestion.cli discover-gmaps --suburb kingsford
.\.venv\Scripts\python.exe -m ingestion.cli scrape-gmaps --suburb kingsford --headed --profile-dir ..\..\data\raw\.browser_profile
.\.venv\Scripts\python.exe -m ingestion.cli scrape-ubereats --suburb kingsford --headed --profile-dir ..\..\data\raw\.browser_profile
.\.venv\Scripts\python.exe -m ingestion.cli sync-db --backend sqlite
.\.venv\Scripts\python.exe -m ingestion.cli status
```

## 2026-11-26

这次把线上运行从 AWS 改成 **一台 Linux VPS 上的 Docker Compose**，边缘使用 **Cloudflare（DNS / WAF / Rate Limiting / Turnstile / Tunnel / R2）**。身份认证改为 **Spring Boot 自建闭环**：Spring Security 6、短效 Access JWT、HttpOnly Refresh Token 轮换、Redis、MySQL、BCrypt，以及邮箱 6 位验证码（Resend / SMTP）。`docs/aws-requirements.md` 由 [VPS 与 Cloudflare 部署要求](docs/05-delivery/deployment-requirements.md) 取代，技术基线、数据、本地开发、Sprint 1 和交付文档已按同一口径同步。

2026-11-26 记录的是最初方案，后端当前交付范围见页首。文档里的命令、API 和目录是初始化约定。VPS 公网不开放业务端口，由 `cloudflared` 主动连出 Cloudflare。注册、登录和发验证码位于自家域名的 `/api/v1/auth/*`，与 AI 接口使用同一套 WAF、Rate Limiting 和 Turnstile。

开发方式仍按一人开发、AI 辅助实现与 review 来排。本轮包含浏览和聊天两条路径。每周投入确认之前不设日期，也不能直接承诺两周全部完成。

用户已确认的预算规则：**按菜品小计计算，包含所选规格、必选加料、实际选择的可选加料和数量；配送费与平台 service fee 等订单级费用另列。** 页面使用“菜品小计，配送费及平台费用另计”。持久化口径是 `MENU_SUBTOTAL`，首版货币为 `AUD`。

继续保留的底线：

- 匿名用户可浏览、搜索、查看详情和跳转地图 / 外卖平台。新的付费 AI chat、推荐和概览生成要求登录、邮箱已验证、有效账号和 Turnstile 服务端验证。
- MySQL 仍是跨实例 admission 的权威记录，限制同一用户多 tab、全局与 provider 并发，并预留每日 request / token quota。重试、取消、重启或扩容后额度仍然有效。Redis 负责验证码、登录撤销加速、防爆破和可重建缓存。
- 云端路径是 **Cloudflare Edge → Cloudflare Tunnel → VPS 内网 Nginx → Next.js / Spring Boot / FastAPI**。公开素材和私有原始文件、备份使用 Cloudflare R2。并发和额度数值是可配置初值，要在压测之后调整。
- 私人会话按 owner 保存并隔离。菜单 provenance、版本复核、审核发布和 Java 最终校验继续沿用。

## 文档导航

`docs/` 按开发流程环节分为 00 协作流程、01 需求、02 设计、03 规范与契约、04 评审、05 交付部署，以及第一次复盘时建的 06 上线后，完整索引与旧路径对照见 [docs/README.md](docs/README.md)。

| 文件 | 解决的问题 |
| --- | --- |
| [MVP 与 User Stories](docs/01-requirements/sprint-1-mvp-and-user-stories.md) | 两条用户流程、S1-US01–18、安全 / 并发 enablers、单人开发顺序与验收 |
| [技术栈与架构要求](tech-stack-requirements.md) | 阶段范围、服务边界、预算、Spring Boot 认证、admission、API 与验收 |
| [数据要求](docs/01-requirements/data-requirements.md) | 来源权限、菜单版本、账号 / 会话 / 私人对话、quota ledger、导入审核发布与质量 |
| [已采集数据格式规范](docs/03-specs/data/collected-data-spec.md) | Kingsford & Kensington 实采数据字典、实测空值画像及标注 / 前后端 / 算法 / 运维对接要求 |
| [已标注数据与 CV 识别规范](docs/03-specs/data/annotated-data-spec.md) | V3 餐馆/菜品/价格三表与外卖/堂食双表 Schema、722 图 CV 辨析结果、18 类菜品字典与跨团队对接规范 |
| [数据挖掘与忌口过敏原增强规范（V4）](docs/03-specs/data/data-mining-enrichment-spec.md) | 采纳 Opus 修订后的 V4 规范：Phase 0 地基修复、FSANZ PEAL 12 过敏原、规格级筛选、时间衰减评论特征与 300 菜金标评估 |
| [数据挖掘设计草案（Neon / Opus）](docs/02-design/data-mining/data-mining-enrichment-design-neon.md) | 先出 [Neon 草案](docs/02-design/data-mining/data-mining-enrichment-design-neon.md)，再经 [Opus 评审补充](docs/02-design/data-mining/data-mining-enrichment-design-opus.md) 的跨 Agent 设计演进存档 |
| [前端 UI/UX 设计规范 v0.4](docs/03-specs/frontend/frontend-ui-ux-spec-opus.md) | 港湾蓝 / 夜港两套配色 Token、五位可选 AI 娘看板娘与状态、悉尼线稿背景、10 个界面、聊天 / 目录 / 账号全部状态、忌口模式、可访问性与验收清单；[原型](docs/02-design/frontend/prototype-opus/index.html) |
| [VPS 与 Cloudflare 部署要求](docs/05-delivery/deployment-requirements.md) | Compose、Tunnel / WAF / Turnstile / R2、Nginx、发信、CI/CD、备份恢复与成本 |
| [本地开发要求](docs/05-delivery/local-development.md) | Host + Docker Compose（MySQL / Redis / Mailpit）、Turnstile mock、fixture、多实例验收与排障 |
| [交付实践与团队组织](docs/01-requirements/delivery-model-comparison-au-us-cn.md) | 团队 ownership、Discovery / Alpha / Beta、Sprint 与交付协作建议 |
| [多 Agent 协作流程 v2](docs/00-workflow/collaboration-process-opus.md) | 角色泳道、需求到上线后的六个阶段、每张单的合并闭环和发布审批 |
| [协作、分支与 CI 规范](CONTRIBUTING.md) | 一单一分支 → 作者开 PR → 审阅 → 自动检查 → 作者合并的 Git 流程、Commit/PR 约定与 GitHub Actions CI 说明 |

先读 MVP 与 User Stories，再读总体技术栈和三份专题。User Stories 定义用户体验；技术基线第 5、7 节定义 Spring Boot 认证、admission 和 API contract；数据文档定义 schema；部署与本地文档规定各环境怎么执行和验收。相关 API、fixtures 和验收要一起改。

## 按文档的开发顺序

下面的 A–F 来自 Sprint 1 文档第 8.1 节：先让一条真实浏览路径可访问，再补查询，然后才接站内注册登录和固定模型。技术基线第 1.1 节仍划分启动准备、本地 walking skeleton、受控 Alpha、后续增量和 Production / Beta。团队人数、Sprint 长度和上线时间尚未确定。

```mermaid
flowchart TD
    a["A：最早部署。VPS 与 Cloudflare Tunnel 上的真实 URL，选择 mode 并打开门店与菜品"]
    b["B：浏览闭环。搜索、门店、菜品、返回、导航或外卖链接"]
    c["C：查询能力。类型、菜系、距离和组合条件"]
    d["D：AI 访问门槛。邮箱验证码注册登录、Turnstile、owner 隔离、共享额度，先用 mock"]
    e["E：固定 AI。一个 provider 的门店概览和聊天，经 Java 复核"]
    f["F：试用发布。两条 E2E、真实 provider smoke、备份恢复与受保护 HTTPS"]
    a --> b --> c --> d --> e --> f
```

匿名浏览可以先闭合。付费 AI 要等身份、Turnstile、owner 隔离和并发 / 额度控制一起通过，再打开真实 endpoint。本地用 Mailpit 接收验证码；真实发信、live Turnstile、Tunnel 和 R2 备份恢复在 staging 单独验收。

```mermaid
flowchart LR
    home["首页"] --> mode["选择堂食或外卖"]
    mode --> search["搜索门店或菜品"]
    search --> branch["门店详情"]
    branch --> item["菜品详情"]
    item --> branch
    branch --> out["地图导航或已核验的外卖平台页"]
```

```mermaid
flowchart LR
    chat["进入 AI 聊天"] --> login["站内邮箱验证码注册或登录"]
    login --> send["用户主动发送"]
    send --> gate["Turnstile 与 Java 身份 / 配额 / 并发校验"]
    gate --> model["一个 provider，Java 复核后的推荐卡片"]
    model --> detail["进入与浏览相同的门店和菜品详情"]
```

首轮是单人、单店、单渠道选餐，使用一个 provider 和一个 model。门店概览和聊天是同一 AI 服务的两个任务，页面不提供 model、Persona 或 Skill 切换。上线前仍按可审核质量发布（MVP 最小发布量级 5–10 家审核通过门店、30–50 个 MenuItems；本机已完成 Kingsford + Kensington 99 家门店的原始采集、722 张菜单图 CV/OCR `DRAFT` 标注与纯本地 V4 忌口/过敏原数据挖掘，详见 [已采集数据格式规范](docs/03-specs/data/collected-data-spec.md)、[已标注数据与 CV 识别规范](docs/03-specs/data/annotated-data-spec.md) 与 [数据挖掘与忌口过敏原增强规范（V4）](docs/03-specs/data/data-mining-enrichment-spec.md)）。多模型比较、收藏、多人点菜、站内下单、全自动无人审核发布、embedding、复杂 LangGraph、Live2D 和 3D 留在后续 backlog。

图使用 Markdown 的 `mermaid` 代码块。GitHub 和 Cursor 预览会直接渲染。
