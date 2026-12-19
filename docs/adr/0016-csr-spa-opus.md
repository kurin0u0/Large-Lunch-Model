# ADR 0016 · 首版前端用 CSR SPA，不做 SSR

**状态** 已采纳（2026-12-19，Opus）。

**背景** [tech-stack-requirements.md §4](../../tech-stack-requirements.md) 原计划“公开目录采用 SSR，私人页面 client fetch”，依赖 Next.js。[ADR 0015](0015-react-frontend-stack-opus.md) 改用 Rsbuild + React Router 后，不再有 Next.js 的服务端渲染。目录数据只覆盖 Kingsford、Kensington 和部分 Randwick，首轮是受控 Alpha，搜索引擎收录不是首轮目标。

**选项**
1. CSR SPA：Nginx 托管静态文件，SPA 路由回落到 `index.html`，`/api/v1` 同源反代 Java。
2. 加 React Router 的 framework 模式或自建 Node SSR 服务。
3. 构建时预渲染公开页。

**决定** 采用第 1 种。

- 浏览器只调同源 `/api/v1`。本地由 Rsbuild dev 代理到 `LLM_API_PROXY_TARGET`（默认 `http://127.0.0.1:8080`）；线上按 [apps/web/deploy/nginx.conf](../../apps/web/deploy/nginx.conf) 由内网 Nginx 反代，SSE 关闭缓冲，`/internal`、`/actuator` 返回 404。
- 不存在 server-only 环境变量。只有 `PUBLIC_` 前缀的变量进入浏览器包，里面没有内部地址或 token。
- 首屏暗色无闪烁靠 `index.html` 里的内联脚本：在 CSS 加载前读 `llm-theme` 并设置 `data-theme`，替代 next-themes。
- 私人数据仍按原规则：Access Token 在内存，页面加载静默 refresh；私人接口由后端返回 `private, no-store`，前端不做共享缓存。

**后果**
- 公开目录页没有服务端渲染的 HTML，对搜索引擎和慢网首屏不友好。需要时可以选第 3 种，对门店和菜品详情页做构建时预渲染，不影响现有代码结构。
- 部署只需要静态文件和 Nginx，不需要再跑一个 Node 进程，VPS 资源更省。
- 线上部署编排（compose 里增加 web 容器）不在本节点范围，后端节点稳定后再接。
