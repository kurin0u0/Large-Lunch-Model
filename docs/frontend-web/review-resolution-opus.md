# 评审处理记录：React 前端应用（Opus）

2026-12-20，Owner 要求先请 Codex 和 Antigravity 各做一轮 CR，再按意见修改后合入 `main`。两份评审结论都是要求修改，原文见：

- [Codex（gpt-6.3-astra）评审](../04-reviews/frontend-web-review-astra.md)：30 项（P0 4、P1 12、P2 12、P3 2）；
- [Antigravity（Gemini Neon）评审](../04-reviews/frontend-web-review-neon.md)：22 项（P0 4、P1 8、P2 6、P3 4）。

两份评审有不少重叠，下表里写“同 Codex”的行就是重叠项。全部问题都已处理，没有驳回的项。只有一项是部分采纳：Antigravity P3-3 关于 Ant Design 的体积，处理见下表。

修改前先对照 `services/business-api` 的 Java 代码逐条核实了评审依据，结论都成立。例如：

- `sort=distance` 缺 `near` 会 400；
- refresh 会立刻吊销旧 sid；
- 准入前失败会释放幂等键；
- `REFRESH_RETRY` 是 401。

“验证”一列写的是自动化测试的位置。标“人工”的项是在浏览器里看截图或手动操作确认的；标“待联调”的项需要真实后端，这次没做。分类汇总在 [AC](ac-opus.md) 里。

## Codex

| 编号 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- |
| P0-01 | 切换账号后能读到上一账号的会话和草稿 | 私人查询 key 带用户 id；换号时移除旧缓存；聊天页按身份纪元重建；草稿记归属账号（[ADR 0018](../adr/0018-session-identity-coordination-opus.md)） | `draft.test.ts`；`chat-flow.test.tsx`「退出后换另一个账号登录」 |
| P0-02 | 401 续期换了身份后，A 的消息以 B 的身份收费发出 | 发送前核对身份，把当时的 token 显式交给请求；续期后换号时拦截器抛 `IDENTITY_CHANGED`，不重放 | `http.test.ts`「刷新后换成了另一个账号」；`chat-flow.test.tsx`「续期后发现换成了另一个账号」 |
| P0-03 | 未人工核实的过敏原显示成已核实不含 | `CONFIRMED_*` 只有在 `verifiedAttributes` 里才算核实，否则显示“资料写不含，未核实” | `facets.test.ts`；`catalog.test.tsx`「资料写“不含”但没人工核实」 |
| P0-04 | 不同规格共用第一条报价的过敏原 | 过敏原按规格计算；规格间结论不同就按规格分组列出 | `facets.test.ts`（`facetSignature`）；`catalog.test.tsx`「规格之间过敏原不同」 |
| P1-01 | 门店默认按距离排序但没传 `near` | 按距离排序时带固定参考点 `near`（UNSW 正门）；只有带 `near` 时才显示距离，并写明是到参考点的直线距离 | mock 按 Java 校验，缺 `near` 直接 400，全部目录测试都会经过 |
| P1-02 | 刷新只在 tab 内单飞，跨 tab 互相吊销 | Web Locks 排队 + `BroadcastChannel` 共享新 token；公开目录接口不带 Bearer（ADR 0018） | `http.test.ts`「别的 tab 已经换了新 token」「公开目录接口」；真实多 tab 需要后端的 refresh 轮换，列为待联调（见 AC） |
| P1-03 | 退出后聊天页仍显示私人内容，迟到的 refresh 能恢复登录 | 身份纪元；纪元变了或退出未送达时丢弃刷新结果 | `http.test.ts`「刷新途中用户退出」 |
| P1-04 | 服务端退出失败被静默吞掉 | 本机照样清掉登录并提示；写 `llm-logout-pending` 标记，有标记时不静默刷新，再登录前先补发退出 | `auth-account.test.tsx` 两项；`http.test.ts`「退出未送达时不静默刷新」 |
| P1-05 | 多轮聊天不更新 `expectedConversationVersion` | 每轮发送前用 `fetchQuery(staleTime: 0)` 取最新版本；每轮结束后刷新相关缓存（[ADR 0019](../adr/0019-paid-request-idempotency-recovery-opus.md)） | `chat-flow.test.tsx`「多轮对话」 |
| P1-06 | SSE 断流后不查原请求 | 流结局 + 只 GET 的 `pollStatus`；查不到终态时显示“还没查到这次的结果”，可以再查或停止 | `chat.test.ts`（api）；`chat-flow.test.tsx`「断流恢复」三项 |
| P1-07 | 幂等键没有绑定输入，可能复用上一轮的键 | 键按“账号 + 会话 + 消息 + 条件 + 版本”绑定，按结局决定复用或换新 | `chat-flow.test.tsx` 网络断开、AI 忙、改消息、多轮四项 |
| P1-08 | 切换会话后旧流污染新页面、清空新草稿 | 操作归属核对；切换路由或离开时中止并取消读流；只在输入框仍是发出去的那条时清空 | `chat-flow.test.tsx`「切换到别的会话」 |
| P1-09 | 历史卡片能绕过发送限制；并发限制后无法恢复 | 统一发送闸门；并发时每 4 秒 GET 一次用量，解除后由用户点“重新发送” | `chat-flow.test.tsx`「限流倒计时期间」「并发限制」 |
| P1-10 | 真实 API 构建默认用 mock Turnstile | 生产构建默认 live，缺 site key 时构建失败；CI 专门检查（[ADR 0020](../adr/0020-production-build-guards-opus.md)） | CI `web` 任务「Production build needs a Turnstile site key」 |
| P1-11 | 门店菜单和菜品规格忽略 cursor | 两处都改成游标分页，提供“加载更多” | `catalog.test.tsx`「菜单分页」 |
| P1-12 | 不吃的肉类不能变成结构化条件，确认后仍反复要求确认 | 条件和对话框增加 `excludeProteins`；记住“这条消息 + 这组条件”已确认 | `chat-flow.test.tsx`「excludeProteins」「确认过条件后」 |
| P2-01 | 普通模式下未知警告被截成 4 条 | 选了排除项时每一项都显示，不截断 | `catalog.test.tsx`「选了 5 个排除项」 |
| P2-02 | 菜品页把网络错误和 503 显示成“已下架” | 只有 404 才算下架，其他错误显示“加载失败”并可重试 | `catalog.test.tsx` 门店页和菜品页各一项 |
| P2-03 | 价格条件枚举与 Java 不一致，最低价会算进会员价和加料 | 枚举对齐 Java；起价只取 `VALID` 且实测的普通报价，排除会员价、促销价、条件未知的价格和加料 | `facets.test.ts`（`isOrdinaryOffer`、`cheapestOrdinary`） |
| P2-04 | 来源时间和报价对不上；推荐结果没有观测时间 | 菜单来源行显示已加载报价的日期区间；推荐卡片没有时间时写“观测时间见菜品页”，并链接到所推荐的规格；缺口列进 API 说明 | 组件测试；[API 说明](api-opus.md) 缺口 6 |
| P2-05 | SSE 解析器在 CRLF 跨 chunk 时丢事件；不校验 envelope | 解析器修复；`request_id` 必须一致、`seq` 必须递增，否则按断流处理 | `sse.test.ts`（逐字切分）；`chat.test.ts` |
| P2-06 | `DATA_CHANGED` 和历史失效后不清相关缓存 | 统一由 `onCatalogChanged` 让目录与会话缓存失效 | `chat.test.tsx` changed 场景；代码审查 |
| P2-07 | MSW 没有模拟关键的服务端不变量 | mock 按 Java 重写：账本、幂等 replay / 冲突、会话版本、按用户隔离、参数校验、无 total 的分页、空结果不扣额度、refresh 轮换吊销 | 新增的聊天和会话测试都跑在新 mock 上；`chat-flow.test.tsx`「空结果不扣额度」 |
| P2-08 | 账号限流倒计时和提交按钮脱节；邮箱验证错误处理不完整 | 限流期间按钮禁用并显示剩余时间；验证邮箱支持重发冷却、错码清空重输 | `auth-account.test.tsx`「限流」 |
| P2-09 | 本地开发端口不在 Java 的 Origin 允许列表 | dev server 改为 3000（`strictPort`） | 待联调：需要真实后端确认 Origin 放行 |
| P2-10 | 手机端读不到状态、没有历史入口；部分点击目标不足 44px | 状态朗读区移出侧栏；手机端加可展开的历史会话；点击目标统一到 44px；抽屉筛选补样式；tab 支持方向键 | e2e「手机：聊天页能看到历史会话入口」 |
| P2-11 | 生产产物仍带 MSW worker | 真实构建不复制 worker；`check:dist` 检查产物 | CI `pnpm check:dist` |
| P2-12 | AC、e2e、CI 的范围撑不起结论 | AC 按“自动 / 人工 / 仅 mock / 待联调”分类；e2e 增加暗色 axe、找回密码页、门店 tab，搜索改用店名；测试环境固定用 jsdom 的 Web Storage（Node 25） | [AC](ac-opus.md)；e2e 58 项 |
| P3-01 | 密码规则和 Java 的 Unicode 规则不一致 | 按 code point 计长度、UTF-8 不超过 72 字节、`\p{L}` 与 `\p{Nd}`、不含 NUL | `authErrors.test.ts` |
| P3-02 | 小头像用的是整张立绘 | 新增 112px 头像裁切图（每张约 4 KB，原来约 43 KB）；半身像和头像延迟加载 | 人工核对；`public/persona/README.md` |

## Antigravity

与 Codex 重叠的项只写指向。

| 编号 | 问题 | 处理 | 验证 |
| --- | --- | --- | --- |
| P0-1 | `sort=distance` 缺 `near` | 同 Codex P1-01 | 同左 |
| P0-2 | 第二轮起 `VERSION_CONFLICT` | 同 Codex P1-05 | 同左 |
| P0-3 | 多 tab 刷新互相吊销 | 同 Codex P1-02 | 同左 |
| P0-4 | 收到 `SESSION_REVOKED` 时草稿先存后清 | 会话过期不再清草稿，草稿仍归同一账号；聊天途中续期失败会提示重新登录，不会卡在“在查目录” | `chat-flow.test.tsx`「会话失效且续期失败」「查状态时会话失效」 |
| P1-1 | 生产默认 mock Turnstile；worker 随包发布 | 同 Codex P1-10、P2-11 | 同左 |
| P1-2 | 地图、外卖链接没校验协议 | 外链白名单：只放行 https、指定主机和路径，不带账号和端口，与 Java 校验一致 | `url.test.ts` |
| P1-3 | 菜品页把 5xx 当 404 | 同 Codex P2-02 | 同左 |
| P1-4 | 门店资料请求带了 `mode`，不支持的模式会 404 | 门店资料不带 `mode`；门店不支持当前方式时显示说明，不当成下架 | `catalog.test.tsx`「门店不支持当前就餐方式」 |
| P1-5 | 读流异常没进入断线恢复；不处理 `replay` | 读流异常和提前 EOF 一律进入只 GET 的恢复；replay 的非终态 `done` 也会接着查 | `chat.test.ts`「读流时连接被重置」「重放」 |
| P1-6 | 验证后发送复用已完成请求的键 | 同 Codex P1-07；已准入的尝试一律换新键 | `chat-flow.test.tsx`「多轮对话」；`chatMachine.test.ts` |
| P1-7 | 换号、退出、重设密码清理不完整 | 同 Codex P0-01；重设的是当前账号的密码时同样清理 | 同左 |
| P1-8 | 缺少 `excludeProteins` | 同 Codex P1-12；搜索筛选也支持 | 同左；`filters.test.ts` |
| P2-1 | 流内 error 清空输入；额度未知时按钮显示 1970 年 | 只在拿到真正的推荐后清空输入；额度重置时间未知时按钮写“今日额度已用完” | `chat-flow.test.tsx`「额度用完且查不到重置时间」「空结果」「AI 忙」 |
| P2-2 | 门店菜单不分页；切换门店不重置 | 同 Codex P1-11；本地状态按门店重置 | `catalog.test.tsx` |
| P2-3 | 账号流程三处缺陷 | `touched` 按步骤分开；限流禁用按钮；Turnstile 脚本加载失败后可以重试 | `auth-account.test.tsx`；Turnstile 重试为代码审查 |
| P2-4 | 规范细节、枚举与文案分离 | 枚举补齐；页面里的硬编码中文移进 `zh-CN.json` | 脚本检查 `t()` 键全部存在；代码审查 |
| P2-5 | antd 废弃 prop；`prefers-reduced-motion`；44px | 改用 `mask={{ closable: true }}`；减少动态效果时同步关闭 antd 动画；44px 同 Codex P2-10 | 测试运行无 antd 废弃告警；e2e |
| P2-6 | 测试质量、契约盲区、Node 25 | 测试环境固定用 jsdom 的 Web Storage；补契约测试（同 Codex P2-07、P2-12） | 单测 268 项 |
| P3-1 | SSE 在 `\r\n` 跨 chunk 时提前分发 | 同 Codex P2-05 | 同左 |
| P3-2 | Nginx 缺 CSP、安全头不全、没屏蔽 Swagger / MSW | 每个 location 都带安全头和 CSP；屏蔽相关路径；主题脚本改成同源外部文件（ADR 0020） | nginx 1.24 实测响应头；Chromium 打开真实产物 5 个页面，无 CSP 违规 |
| P3-3 | antd 体积大；`dayjs` 未使用 | 删除 `dayjs`；`check:dist` 设 JS gzip 预算 380 KB。部分采纳：Ant Design 按 ADR 0015 保留，这次不替换 | CI `pnpm check:dist` |
| P3-4 | 推荐结果缺 `observedAt` 等字段，API 说明没列 | 列入 [API 说明](api-opus.md) 缺口 6；前端写“观测时间见菜品页”并链接到所推荐的规格，不编造时间 | 文档 |

## 修改过程中自己发现并修复的问题

- 聊天途中续期失败（会话被清空）时，旧逻辑把它当成“换了账号”直接返回，界面会一直停在“在查目录”。现在会提示重新登录，并保留草稿。
- 停止请求没送到时，旧逻辑显示“已停止”，但原请求可能还在跑。现在按结果未知处理，用户可以再查一次。
- 真实构建里残留了 mock 场景的 sessionStorage 键名，原因是 `config.mock` 不会被压缩器折叠。现在改为直接比较构建期常量。
