# 百模百味 Web 前端（apps/web）

React 19 + TypeScript + Rsbuild + React Router 7 + Ant Design 6 + TanStack Query 5 + Zustand + Axios + i18next。选型理由见 [ADR 0015](../../docs/adr/0015-react-frontend-stack-opus.md)，实现以 [前端 UI/UX 规范 v0.4](../../docs/03-specs/frontend/frontend-ui-ux-spec-opus.md) 为准，节点文档在 [docs/frontend-web/](../../docs/frontend-web/spec-opus.md)。

## 运行

需要 Node 22+ 和 pnpm 10（`corepack enable`）。

```sh
pnpm install

# 不需要后端：浏览器内 MSW mock，右下角「Mock 场景」可切换全部状态
pnpm dev:mock            # http://localhost:3000

# 连本地 Java 后端（/api/v1 代理到 LLM_API_PROXY_TARGET，默认 http://127.0.0.1:8080）
pnpm dev                 # http://localhost:3000，Turnstile 默认 mock，对应 Java local 的 TURNSTILE_MODE=mock
```

dev server 固定在 3000 端口（`strictPort`），因为 Java local 的 Origin 允许列表只有 3000 和 8080。端口被占用时会直接报错，不会换端口。

mock 账号：`demo@example.com` / `lunch1234`；验证码固定 `123456`。mock 数据全部虚构。

## 检查

```sh
pnpm verify              # lint、格式、类型、单测覆盖率、生产构建、产物检查，一次跑完

pnpm lint && pnpm format:check && pnpm typecheck
pnpm test:coverage       # Vitest + RTL + MSW
pnpm build:check         # 用 Cloudflare 的测试 site key 做一次生产构建
pnpm check:dist          # 检查 dist/：没有 MSW worker 和 mock 数据、没有内联脚本、JS gzip 不超过 380 KB
pnpm e2e --trace off     # Playwright：先 build:mock 再 preview，桌面 1280 与手机 390
```

## 环境变量

复制 `.env.example` 为 `.env.local`。只有 `PUBLIC_` 前缀会进入浏览器包，不要放任何密钥或内部地址。

| 变量                        | 说明                                                |
| --------------------------- | --------------------------------------------------- |
| `PUBLIC_API_MOCK`           | `true` 时启用 MSW                                   |
| `PUBLIC_TURNSTILE_MODE`     | `mock` 或 `live`；留空时按下表决定                  |
| `PUBLIC_TURNSTILE_SITE_KEY` | live 模式的 site key；`pnpm build` 缺了它会直接失败 |
| `LLM_API_PROXY_TARGET`      | 只给 dev server 用的后端地址，不进浏览器包          |

Turnstile 模式留空时的默认值（[ADR 0020](../../docs/adr/0020-production-build-guards-opus.md)）：

| 命令                        | 默认   | 说明                                               |
| --------------------------- | ------ | -------------------------------------------------- |
| `pnpm dev`、`pnpm dev:mock` | `mock` | 对应 Java local 的 `TURNSTILE_MODE=mock`           |
| `pnpm build:mock`           | `mock` | 演示包和 e2e 用                                    |
| `pnpm build`                | `live` | 必须提供 `PUBLIC_TURNSTILE_SITE_KEY`，否则构建失败 |
| `pnpm build` + 显式 `mock`  | `mock` | 只用于对接 Java local，构建时会打印警告，不能上线  |

## 部署

`pnpm build` 产出 `dist/`，由 Nginx 托管并反代 `/api/v1`，参考 [deploy/nginx.conf](deploy/nginx.conf)，说明见 [ADR 0016](../../docs/adr/0016-csr-spa-opus.md)。

- 安全头和 CSP 在 [deploy/security-headers.conf](deploy/security-headers.conf)，部署到 `/etc/nginx/snippets/llm-security-headers.conf`，每个 location 都 include 它。
- 配置屏蔽了 `/internal/`、`/actuator/`、Swagger 和 `/mockServiceWorker.js`。
- 经 Cloudflare Tunnel 部署时，按注释打开 `set_real_ip_from` 和 `CF-Connecting-IP`，与 Java 的受信代理设置保持一致。
- 主题初始化脚本是同源的 `/theme-init.js`，页面里没有内联脚本，CSP 不需要 `'unsafe-inline'` 的 script。

## 安全约定

- Access Token 只在内存，不写 localStorage / sessionStorage（有测试）。其他 tab 通过 `BroadcastChannel` 在内存里拿到新 token，续期用 Web Locks 排队（[ADR 0018](../../docs/adr/0018-session-identity-coordination-opus.md)）。
- 换账号或退出会清空上一个账号的私人缓存、聊天内容和草稿；服务端没确认退出时，本机照样清掉，下次登录前先补发退出。
- 收费的 AI 请求从不自动重发；断线后只用 GET 查原请求；登录回来恢复草稿也要用户自己点发送（[ADR 0019](../../docs/adr/0019-paid-request-idempotency-recovery-opus.md)）。
- 公开的目录接口不带 Authorization。
- 界面不显示模型名；选 AI 娘只换形象（[ADR 0014](../../docs/adr/0014-persona-not-model-switch-opus.md)）。
- AI 娘素材 CC BY-NC-SA 4.0，仅非商业使用，署名见 [public/persona/README.md](public/persona/README.md)。
