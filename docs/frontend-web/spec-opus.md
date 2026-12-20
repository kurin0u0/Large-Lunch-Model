# Spec：React 前端应用（apps/web，Opus）

- 节点：`frontend-web`。上一个节点是 [frontend-theme-persona](../frontend-theme-persona/spec-opus.md)（规范与原型 v0.4）。
- 日期：2026-12-19；2026-12-20 按 Codex 与 Antigravity 的评审修订（[处理记录](review-resolution-opus.md)）
- 依据：[前端 UI/UX 设计规范 v0.4](../03-specs/frontend/frontend-ui-ux-spec-opus.md)、[原型 v0.4](../02-design/frontend/prototype-opus/index.html)、[技术栈 §4](../../tech-stack-requirements.md)、[认证](../03-specs/api/auth-api.md) / [目录](../03-specs/api/catalog-api.md) / [推荐](../03-specs/api/recommendation-api.md) API。

## 1. 目标

1. 按规范 v0.4 实现全部前端页面，React 技术栈，其余选型贴近国内大厂实践（[ADR 0015](../adr/0015-react-frontend-stack-opus.md)）。
2. 不改后端。所有接口先对 MSW mock 开发，mock 严格按 Java 现有契约（[ADR 0017](../adr/0017-msw-mock-first-opus.md)）。
3. 规范第 9 节 13 条验收项全部有自动化测试或可复现的验证方式。
4. CI 增加 `web` 任务：lint、格式、类型、单元与组件测试（含覆盖率门槛）、构建、产物检查、端到端。
5. 合入 `main` 前请 Codex 和 Antigravity 各评审一轮，按意见修改。两份评审的全部问题都已处理，见[处理记录](review-resolution-opus.md)。

## 2. 范围

| 路由 | 页面 | 说明 |
| --- | --- | --- |
| `/` | 首页 | 全身 AI 娘、搜索框、快捷条件、堂食 / 外卖入口、收录范围 |
| `/search` | 搜索 | 门店 / 菜品两个 tab，条件写进 URL；桌面侧栏筛选，手机抽屉筛选；游标翻页与 `DATA_CHANGED` 重载；8 种目录状态 |
| `/restaurants/:id` | 门店 | 按模式切换主行动、菜单标题、来源；AI 门店概览或「未就绪」；店内搜索与分类 |
| `/menu-items/:id` | 菜品 | 规格 × 渠道价格表、价格条件、三栏过敏原、未知不等于不含 |
| `/chat/:id?` | 问 AI 娘 | 半身像与状态行、条件条与条件对话框、SSE 流式、18 种状态（另有断流恢复的 2 种）、30 天会话列表、草稿 |
| `/login`、`/register`、`/forgot-password` | 账号 | 邮箱 → 6 位验证码 → 密码三步；Turnstile mock / live；全部账号错误 |
| `/account` | 我的 | 邮箱验证、今日额度、外观、我的 AI 娘、退出登录 |
| `*` | 404 | |

公共部分：顶栏模式切换与提示、跳到正文链接、悉尼线稿（只在规定页面）、页脚署名、手机底部 tab 栏、浅色 / 暗色主题、五位 AI 娘。

## 3. 不做什么

- 不改 `services/`、`contracts/`、Flyway 迁移或任何后端代码与 API 文档正文。
- 不做 SSR（[ADR 0016](../adr/0016-csr-spa-opus.md)），不做线上部署编排；只提供 Nginx 参考配置。
- 不按 AI 娘切换模型；界面不显示模型名（[ADR 0014](../adr/0014-persona-not-model-switch-opus.md)）。`result.model` 字段前端不读取。
- 不做 English 文案（规范 C-1 首版不验收）。
- 不使用真实菜单、评论或用户数据；mock 数据全部虚构。

## 4. 数据与接口变更

后端接口没有变更。前端使用的浏览器存储：

| 键 | 位置 | 内容 | 说明 |
| --- | --- | --- | --- |
| `llm-theme` | localStorage | `system` / `light` / `dark` | 规范 T-1 |
| `llm-agent` | localStorage | 五位 AI 娘之一 | 默认 `gpt` |
| `llm-mode` | localStorage | `DINE_IN` / `DELIVERY` | 就餐方式 |
| `llm-chat-draft` | sessionStorage | 未发送草稿、保存时间、归属账号 id | 30 分钟过期；会话过期时保留给同一账号，换账号丢弃，主动退出清空 |
| `llm-chat-conditions` | sessionStorage | 本次聊天条件（含不吃的肉类） | 只在当前 tab，退出清空 |
| `llm-logout-pending` | localStorage | 固定值 `1` | 服务端退出没送达时留下，有它时不静默刷新，再登录前先补发退出；不含任何凭证（[ADR 0018](../adr/0018-session-identity-coordination-opus.md)） |
| `llm-nav` | sessionStorage | 上次搜索、门店菜单搜索与滚动位置 | 返回时恢复 |
| `llm-mock-scenario`、`llm-mock-cookie` | sessionStorage | mock 场景、模拟 Refresh Cookie（只存邮箱） | 只在 mock 构建 |

Access Token 只在内存（Zustand），任何存储里都没有，有测试覆盖。同源的其他 tab 通过 `BroadcastChannel('llm-auth')` 在内存之间收到新 token，不落盘（ADR 0018）。

## 5. 与规范的差异

- 消息字节上限按 Java `Turn.messageBytes` 的算法计算（原始 UTF-8 + 转义额外字节），前后端一致。
- 搜索结果的“共 N 条”：目录接口没有 total，前端显示“已显示 N”，有 total 时才显示分母（见 [API 说明](api-opus.md)）。
- 门店卡片的“N 道菜符合条件”和门店 AI 概览正文：当前 `RestaurantVO` 没有这些字段，前端在字段存在时显示，缺失时不显示。
- 推荐卡片的观测时间、规格名和距离：Java 的推荐结果里没有这些字段。前端在来源行写“观测时间见菜品页”，并链接到所推荐的那个规格；规格名退回显示 `variantKey`；不显示距离（API 说明缺口 6）。
- 菜品页“人工核实”没有核实日期：接口只给 `verifiedAttributes`，没有逐项日期，前端写“核实日期暂未提供”（API 说明缺口 8）。
- 门店距离：只在带参考点 `near` 时才有。没有定位时用固定参考点（UNSW 正门，`-33.9173,151.2313`）排序，门店卡片和门店页显示到这个点的直线距离，并写明参考点；菜品搜索不带 `near`，距离显示“距离未知”。

## 6. 评审后的规则补充

以下规则是评审后新增或写明的，实现与测试以此为准：

1. **身份**：换账号或主动退出会清空上一个账号的私人缓存、聊天内容和草稿。会话只是过期时，草稿保留给同一账号（ADR 0018）。
2. **收费请求**：幂等键和输入绑定。断网后重试沿用原键；上一轮已被准入后一律换新键。断流后只用 GET 查原请求，查不到就让用户“再查一次”或“停止它”，永不自动重发（[ADR 0019](../adr/0019-paid-request-idempotency-recovery-opus.md)）。
3. **发送闸门**：输入框、历史卡片、重试按钮共用同一个发送入口。限流倒计时、额度用完、并发限制期间都不能发。
4. **忌口**：`CONFIRMED_*` 必须在 `verifiedAttributes` 里才显示成已核实。规格之间结论不同就按规格分开列。选了排除项时每一项都显示，不截断。
5. **价格**：起价只取 `VALID` 且实测的普通报价。会员价、促销价、条件未知的价格和加料不算；午市等时段价按 Java 的时间窗口计入。
6. **外链**：地图、外卖、来源链接只放行白名单里的 https 地址。
7. **构建与部署**：生产构建默认 live Turnstile，缺 site key 时构建失败。真实产物不含 mock。Nginx 参考配置带 CSP（[ADR 0020](../adr/0020-production-build-guards-opus.md)）。
