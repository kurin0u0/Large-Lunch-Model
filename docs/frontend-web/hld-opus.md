# HLD：React 前端应用（Opus）

## 1. 位置与边界

```text
浏览器 ── 同源 /api/v1 ──► 本地：Rsbuild dev（:3000）代理 → Java business-api :8080
                       └► 线上：Cloudflare Tunnel → 内网 Nginx（apps/web/deploy/nginx.conf，带 CSP）→ Java
mock 构建：MSW Service Worker 在浏览器内拦截 /api/v1，不出网
```

- 代码在 `apps/web/`，独立 `package.json` 与 `pnpm-lock.yaml`，不影响 Java / Python 服务。
- 前端只和 Java business-api 说话，不直接调 FastAPI，也不知道内部地址。
- 后端代码、OpenAPI、迁移本节点都没有改。

## 2. 模块划分

| 目录 | 职责 |
| --- | --- |
| `src/app/` | 入口 Providers（i18n、TanStack Query、antd 主题、会话启动）、路由表、QueryClient 配置 |
| `src/api/` | Axios 实例与拦截器、错误模型、SSE 解析、各域接口函数、类型 |
| `src/stores/` | Zustand：会话（只在内存）、偏好（主题 / AI 娘 / 模式）、草稿、导航记忆 |
| `src/features/home` | 首页 |
| `src/features/catalog` | 搜索、门店、菜品、筛选、卡片、目录查询 hooks |
| `src/features/chat` | 聊天页、状态机、条件与对话框、结果卡片 |
| `src/features/auth` | 登录、注册、找回密码、验证码输入、Turnstile、退出与跨 tab 同步 |
| `src/features/account` | 我的 |
| `src/features/persona`、`theme` | AI 娘形象与选择、主题同步 |
| `src/components/` | 外壳、图标、线稿、状态块、模式切换、Mock 场景面板 |
| `src/lib/` | 纯函数：文本长度、金额、时间、过敏原归类、标签、倒计时 hooks |
| `src/mocks/` | MSW 处理器、虚构数据、内存库、场景开关 |
| `src/styles/` | 规范 §2.1 token 与从原型移植的样式 |
| `src/i18n/` | 中文文案 |

## 3. 关键数据流

**目录**：URL query ⇄ `SearchFilters` → `toQueryParams(mode)` → `useInfiniteQuery`（key 含条件与模式）→ 卡片。

- 门店按距离排序时带固定参考点 `near`；公开接口不带 Bearer。
- 门店菜单和菜品规格也走游标分页。
- 翻页遇 `409 DATA_CHANGED` 时，`resetQueries` 从第一页重载并提示。
- 切换堂食 / 外卖写入偏好并在顶栏提示。所有目录 key 都带 mode，所以会自动重查。门店资料本身不带 mode 请求。

**认证**（[ADR 0018](../adr/0018-session-identity-coordination-opus.md)）：

- 启动时 `refreshSession()` 拿到内存 token：tab 内单飞，跨 tab 用 Web Locks 排队，排到时 token 已被别的 tab 换新就直接用。
- 拿到新 token 的 tab 通过 `BroadcastChannel('llm-auth')` 发给其他 tab，只在内存里传。
- Axios 拦截器在私人请求遇 401 时刷新并重放一次；刷新后换了账号就抛 `IDENTITY_CHANGED`，不重放。
- 身份纪元 `epoch` 在主动退出或换账号时加 1。私人缓存按用户 id 分开，聊天页按纪元重建。
- 退出：调接口，清内存与私人缓存，清草稿，通知其他 tab。服务端没确认时留下 `llm-logout-pending` 标记，不再静默刷新。

**聊天**（[ADR 0019](../adr/0019-paid-request-idempotency-recovery-opus.md)）：

1. 所有发送走同一个闸门：在途、限流、额度、并发期间不发。然后依次做本地检查：长度 → 登录 → 条件变化确认 → Turnstile。
2. 按“账号 + 会话 + 消息 + 条件 + 版本”决定复用还是换新幂等键。
3. 没有会话就先建会话并替换 URL；已有会话就重新读取最新版本。
4. `fetch` POST SSE，带当时核对过的 token。事件送进 `chatReducer`，状态驱动立绘、状态行、发送按钮和卡片。
5. 断流或 envelope 异常时，只用 GET 查原请求；查不到就显示待确认卡片，由用户再查或停止。
6. 所有异步回调更新界面前，都要核对操作归属。所有重试都要用户自己点。

**主题**：`<head>` 里同步加载同源脚本 `/theme-init.js`，首帧前设置 `data-theme`（没有内联脚本，CSP 不用放开 `'unsafe-inline'`）。运行时 `useThemeSync` 监听系统变化，同时切换 antd 的 `darkAlgorithm`；系统要求减少动态效果时，antd 的动画也一起关闭。

**构建与部署**（[ADR 0020](../adr/0020-production-build-guards-opus.md)）：生产构建默认 live Turnstile，缺 site key 时直接失败。真实产物不复制 MSW worker，`check:dist` 检查产物里没有 mock、没有内联脚本、JS 不超预算。Nginx 每个 location 都带安全头和 CSP，并屏蔽接口文档和 mock 路径。

## 4. 质量保障

- 本地与 CI 相同：lint、format、typecheck、`test:coverage`（有门槛）、`build:check` + `check:dist`、`e2e`（mock 构建、桌面与手机两个视口、浅色与暗色 axe）。
- CI 新增 `web` 任务，并检查不带 site key 的生产构建会失败，见 `.github/workflows/ci.yml`。
- 合入前经过 Codex 与 Antigravity 两轮独立评审，处理结果见[评审处理记录](review-resolution-opus.md)。

## 5. 风险与后续

- mock 与真实后端可能有偏差：这次已按 Java 代码重写 mock 的账本、幂等、版本和参数校验，联调时仍按 [API 说明](api-opus.md) 的清单逐条核对。
- 多 tab 的 Web Locks 与 BroadcastChannel 只在 jsdom 里做了单页测试，真实浏览器多 tab 需要人工验证（见 [AC](ac-opus.md)）。
- CSR 对 SEO 不友好：需要时对公开详情页做预渲染（[ADR 0016](../adr/0016-csr-spa-opus.md)）。
- 素材授权：仍是 CC BY-NC-SA 4.0，正式上线前要取得授权或换自有形象（[ADR 0013](../adr/0013-public-ai-chan-personas-opus.md)）。
