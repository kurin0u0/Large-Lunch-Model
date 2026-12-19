# 后端修复验收记录

验收基线为 `4fb68f0`。本节点沿用 [规则 4](../00-workflow/agent-workflow.md) 的九类交付要求。详细命令、测试位置和数据边界见 [TDD](tdd-astra.md)。以下编号对应独立评审中的原始编号。

## Opus

| 编号 | 可复核的结果 | 验证与决定 |
| --- | --- | --- |
| P1-1 | 普通模式排除已知和可能含有的成分。未知项有警告。人工 UNKNOWN 不会清除原有阳性。STRICT 只返回已核实规格，硬预算不会被放宽 | CatalogSearchTest、AdmissionTest、带忌口的 SSE E2E 通过 |
| P1-2 | 无关核实不打断 cursor、claim 或 complete。选中规格改变后旧结果被隐藏。并发批次编号独立，失败批次无残留 | CatalogReleaseTest、AdmissionTest 通过 |
| P2-1 | 两次同时轮换只有一个新 Cookie。15 秒内重复请求返回 REFRESH_RETRY，超窗撤销 family | AuthFlowTest 通过。前端跨 tab 协调写入认证契约 |
| P2-2 | 邮箱达到阈值要求挑战并审计，来源 IP 保留硬上限。注册额度与重置额度隔离 | AuthFlowTest 通过 |
| P2-3 | SMTP 失败后可重新申请，迟到补偿不会删除新验证码 | AuthFlowTest 通过 |
| P2-4 | 单次加载和 60 秒缓存，网络或 5xx 可限时降级。凭证与格式错误不沿用旧值 | AiGatewayTest 通过 |
| P2-5 | 无敏感参数的匿名目录支持条件 GET，内容变化后旧标签不能返回 304 | CatalogSearchTest 通过。分类可缓存 60 秒，动态数据每次重校，原因见 [ADR 0004](../adr/0004-public-cache-astra.md) |
| P2-6 | 30 天后仍可判断营业状态，超过 90 天为 UNKNOWN，价格时效独立 | CatalogSearchTest 通过 |
| P2-7 | 保留精确子串匹配。当前本地投影 9,910 条报价，尚未达到评审建议的约 5 万条规格或相关度排序需求 | 只读 importer 与关键词回归通过。未新增 FULLTEXT 索引。达到规模条件后评估 ngram 召回、短词与执行计划 |
| P2-8 | 真实 release 禁止导入人员自审、自发或自行回滚，ADMIN 也受约束 | CatalogReleaseTest 通过，历史纯上传人员限制见 [ADR 0005](../adr/0005-release-separation-astra.md) |
| P2-9 | 非 local 应用和独立迁移要求 MySQL TLS，取公钥参数仅限 local | profile 检查、独立迁移和 MySQL 8.4 E2E 通过 |
| P2-10 | 在途重放只发状态，完成后重放可见 result，与 GET 相同，不再 dispatch 或付费 | backend-e2e.py 通过，20 次重复仅一次 dispatch |
| P2-11 | 未批准或浮动模型名启动失败，模型名与 registry 一致 | FastAPI pytest、AiGatewayTest 通过，未使用真实 API key |
| P2-12 | JDK 25 在 validate 失败并提示 JDK 21。JDK 21 通过 Spotless 与 verify | 两种本地 JDK 实测通过 |

## Antigravity / Gemini Neon

[独立报告](../04-reviews/backend-code-review-neon.md) 保留基线上的结论。下表按修复后的行为验收。

| 编号 | 可复核的结果 | 验证 |
| --- | --- | --- |
| CR-01 · P0 | 5 个终态待核账请求不阻塞第 6 用户。原用户的并发与费用预留仍生效。只对确认未推理的请求回报零用量 | AdmissionLifecycleTest、FastAPI provider 测试通过 |
| CR-02 · P0 | STRICT 排除蛋白必须有人工缺失证据，AI 的饮食认证必须有人工阳性证据。普通模式按 Opus P1-1 处理 | CatalogSearchTest、AdmissionTest 通过 |
| CR-03 | 允许的 Origin 在认证或请求体校验失败后仍收到 CORS 响应头，不可信 Origin 不获授权。补充角色矩阵与审计主体回归 | AuthFlowTest、HttpErrorTest、CatalogReleaseTest 通过 |
| CR-04 | refresh 后的有效后继能延续同一 family 已开始的请求，旧凭证不能新建请求。登出后继可取消原请求 | AdmissionLifecycleTest 通过 |
| CR-05 | 跨门店、跨属性风险升高和冲突阻断继承。每批最多 500 项，队列分页读取不加发布写锁。直接核实可移除对应通用冲突项，AI 仍排除原始冲突报价 | CatalogReleaseTest 通过，逐属性复核条件见[目录 API](../03-specs/api/catalog-api.md) |
| CR-06 | 未准入失败释放 key 并保留频率记录。准入后禁止重复 dispatch。断线只触发一次取消，心跳不等待网络，已提交的 SSE 不追加 JSON | AdmissionLifecycleTest、HttpErrorTest、双实例 E2E 通过 |
| CR-07 | claim 业务码跨服务保留。按实际回执结账，超预估仍可人工核账。未知用量不填零 | AiGatewayTest、AdmissionLifecycleTest、FastAPI pytest、MySQL V12 通过 |
| CR-08 | 环境缺省按非 local 处理，拒绝占位密钥和空白 provider 凭证。staging 仅信任指定反代，JDBC 强制加密 | FastAPI pytest、Compose config、Nginx 配置及 MySQL TLS 检查通过 |
| CR-09 | 先校验 2,000 个 code points 和双层 JSON 内容的 4,000 UTF-8 bytes 上限，再消耗 challenge。两端边界一致 | AdmissionLifecycleTest、FastAPI pytest 通过 |
| CR-10 | 资源缺失是 404，存在但筛空仍展示空集原因。429 按具体限流类型区分重试提示 | CatalogSearchTest、HttpErrorTest、AuthFlowTest 通过 |
| CR-11 | CI 扫描 scripts，检查 V9 六列、V10 队列与外键、V11 双版本、V12 核账约束与清理门闩。启动要求版本至少为 12 | 本地执行 repo-hygiene、MySQL 8.4 建库断言、StartupTest 通过 |
| CR-12 | 过期任务互斥并限批，清完消息才删会话。控制地址超过 5 个或格式错误会被拒绝。中英文菜名、规格标签均进入鱼类检查 | AdmissionLifecycleTest 的 1,001 条测试、AiGatewayTest、CatalogReleaseTest、Python importer 回归通过 |

## 数据与上线边界

D1 沿用 Neon 已合入的 V10，增加跨门店保护与原始证据时间保留。D2 沿用 GUEST 预算口径。D3 保持来源授权默认关闭。本地只读复验 Round 3 的 300 条声明盲标，protein precision 95.31%，allergen recall 89.34%，10 家门店预算核对一致。`independence_verified=false`，`acceptance_status=PENDING_INDEPENDENCE_AUDIT`，不能作为人工独立验收通过的证明。真实来源、生产模型和上线环境不在本节点的验证范围内。
