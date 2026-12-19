# 百模百味 Web 前端（apps/web）

React 19 + TypeScript + Rsbuild + React Router 7 + Ant Design 6 + TanStack Query 5 + Zustand + Axios + i18next。选型理由见 [ADR 0015](../../docs/adr/0015-react-frontend-stack-opus.md)，实现以 [前端 UI/UX 规范 v0.4](../../docs/03-specs/frontend/frontend-ui-ux-spec-opus.md) 为准，节点文档在 [docs/frontend-web/](../../docs/frontend-web/spec-opus.md)。

## 运行

需要 Node 22+ 和 pnpm 10（`corepack enable`）。

```sh
pnpm install

# 不需要后端：浏览器内 MSW mock，右下角「Mock 场景」可切换全部状态
pnpm dev:mock            # http://localhost:5173

# 连本地 Java 后端（/api/v1 代理到 LLM_API_PROXY_TARGET，默认 http://127.0.0.1:8080）
pnpm dev
```

mock 账号：`demo@example.com` / `lunch1234`；验证码固定 `123456`。mock 数据全部虚构。

## 检查

```sh
pnpm lint && pnpm format:check && pnpm typecheck
pnpm test:coverage       # Vitest + RTL + MSW
pnpm build               # 生产构建（不含 mock）
pnpm e2e --trace off     # Playwright：先 build:mock 再 preview，桌面 1280 与手机 390
```

## 环境变量

复制 `.env.example` 为 `.env.local`。只有 `PUBLIC_` 前缀会进入浏览器包，不要放任何密钥或内部地址。

| 变量                        | 说明                         |
| --------------------------- | ---------------------------- |
| `PUBLIC_API_MOCK`           | `true` 时启用 MSW            |
| `PUBLIC_TURNSTILE_MODE`     | `mock` 或 `live`             |
| `PUBLIC_TURNSTILE_SITE_KEY` | live 模式的 site key         |
| `LLM_API_PROXY_TARGET`      | 只给 dev server 用的后端地址 |

## 部署

`pnpm build` 产出 `dist/`，由 Nginx 托管并反代 `/api/v1`，参考 [deploy/nginx.conf](deploy/nginx.conf)。说明见 [ADR 0016](../../docs/adr/0016-csr-spa-opus.md)。

## 安全约定

- Access Token 只在内存，不写 localStorage / sessionStorage（有测试）。
- 收费的 AI 请求从不自动重发；登录回来恢复草稿也要用户自己点发送。
- 界面不显示模型名；选 AI 娘只换形象（[ADR 0014](../../docs/adr/0014-persona-not-model-switch-opus.md)）。
- AI 娘素材 CC BY-NC-SA 4.0，仅非商业使用，署名见 [public/persona/README.md](public/persona/README.md)。
