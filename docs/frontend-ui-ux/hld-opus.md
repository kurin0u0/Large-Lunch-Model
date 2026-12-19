# 概要设计：前端 UI/UX 设计节点（Opus）

本节点不交付运行代码。HLD 描述前端应用（`apps/web`，Next.js App Router）按本规范实现时的模块划分、数据流和边界，供实现节点直接采用。

## 1. 模块划分

| 模块 | 职责 | 对应规范 |
| --- | --- | --- |
| `app/(public)/` | 首页、搜索、门店详情、菜品详情；目录页 SSR | §5.1–5.4 |
| `app/(private)/chat`、`account` | 问小午、我的；只在浏览器端用内存 Access Token 读取 | §5.5、§5.7 |
| `app/(auth)/` | 登录、注册、找回密码 | §5.6 |
| `components/ui/` | 覆盖 shadcn/ui 的 Button、Card、Chip、Dialog、Sheet、RadioGroup、InputOTP 样式 | §2 |
| `components/persona/` | `<Mascot>`，只接收状态与尺寸，不读 model / provider | §3 |
| `components/decor/` | `<SydneySkyline>` 线稿 | §2.4 |
| `features/catalog/` | 筛选条件 ↔ URL query、目录查询、目录状态映射 | §5.2、§6.2 |
| `features/chat/` | SSE 客户端、聊天 reducer、推荐卡片、条件对话框 | §5.5、§6.1 |
| `features/auth/` | 认证 API、Token 内存存储、refresh 去重、跨标签页退出 | §5.6、§6.3 |
| `messages/` | 中文文案（English 后续） | §7 C-1 |

## 2. 数据流

```mermaid
flowchart LR
    U["用户操作"] --> F["筛选 / 条件状态<br/>(URL query + React state)"]
    F --> Q["TanStack Query"]
    Q -->|"同源 /api/v1"| J["Java 业务 API"]
    J --> Q
    Q --> M1["目录状态映射 §6.2"]
    M1 --> V["页面组件"]
    U --> C["聊天输入 + 已确认条件"]
    C -->|"Turnstile token + Idempotency-Key"| S["POST /recommendations/stream"]
    S -->|"SSE status / delta / result / error / done"| R["聊天 reducer §6.1"]
    R --> V
    R --> P["Mascot 状态"]
```

- 已确认的结构化条件（mode、区域、预算、排除项、忌口模式）是推荐请求的唯一硬条件来源；聊天文本只作为 `message`，不改条件。
- 只有 `result` 事件写入推荐卡片；`delta` 只显示临时文字。
- 目录页 SSR 只读公开数据；私人数据不进 SSR，也不进共享缓存。

## 3. 与现有系统的边界

| 边界 | 约定 |
| --- | --- |
| Java 业务 API | 只调用已存在的 `/api/v1` 接口，见 [API doc](api-opus.md)；不新增接口 |
| FastAPI AI 服务 | 前端不直接调用 |
| Cloudflare Turnstile | 前端只取 token 并随请求提交，校验在 Java |
| 本节点产物 | 规范、原型、检查脚本均为静态文件，不进入构建与部署 |
