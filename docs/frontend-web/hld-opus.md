# HLD：React 前端应用（Opus）

## 1. 位置与边界

```text
浏览器 ── 同源 /api/v1 ──► 本地：Rsbuild dev 代理 → Java business-api :8080
                       └► 线上：Cloudflare Tunnel → 内网 Nginx（apps/web/deploy/nginx.conf）→ Java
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

**目录**：URL query ⇄ `SearchFilters` → `toQueryParams(mode)` → `useInfiniteQuery`（key 含条件与模式）→ 卡片。翻页遇 `409 DATA_CHANGED`：`resetQueries` 从第一页重载并提示。切换堂食 / 外卖写入偏好并在顶栏提示，所有目录 key 带 mode，所以自动重查。

**认证**：启动时 `refreshSession()`（tab 内单飞 + Web Locks 跨 tab 互斥）→ 内存 token。Axios 拦截器在带 token 的请求遇 401 时刷新并重放一次。退出：调接口、清内存与私人缓存、清草稿、`BroadcastChannel('llm-auth')` 通知其他 tab。

**聊天**：发送前本地检查（长度 → 登录 → 条件变化提示 → Turnstile）→ 没有会话先建会话并替换 URL → `fetch` POST SSE（带 `Idempotency-Key`）→ 解析事件送进 `chatReducer` → 状态驱动立绘、状态行、发送按钮和卡片。断线时用 `request_id` 查状态，不重发。所有重试都要用户点击。

**主题**：`index.html` 内联脚本在首帧前设置 `data-theme`；运行时 `useThemeSync` 监听系统变化，同时切换 antd 的 `darkAlgorithm`。

## 4. 质量保障

- 本地与 CI 相同：lint、format、typecheck、`test:coverage`（有门槛）、`build`、`e2e`（mock 构建、桌面与手机两个视口、axe）。
- CI 新增 `web` 任务，见 `.github/workflows/ci.yml`。

## 5. 风险与后续

- mock 与真实后端可能有偏差：联调时按 [API 说明](api-opus.md) 的清单核对。
- CSR 对 SEO 不友好：需要时对公开详情页做预渲染（[ADR 0016](../adr/0016-csr-spa-opus.md)）。
- 素材授权：仍是 CC BY-NC-SA 4.0，正式上线前要取得授权或换自有形象（[ADR 0013](../adr/0013-public-ai-chan-personas-opus.md)）。
