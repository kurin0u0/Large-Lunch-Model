# ADR 0020 · 生产构建守卫：Turnstile 默认 live、产物不带 mock、CSP 不用内联脚本

**状态** 已采纳（2026-12-20，Opus）。来自 Codex P1-10、P2-09、P2-11 与 Antigravity P1-1、P3-2、P3-3。

**背景** 第一版前端有三处默认值对生产不安全：

- `pnpm build` 默认用 mock Turnstile，产物只会发 `mock:<action>:<uuid>`，部署到 Java live 环境后，发码、登录和 AI 请求全部失败；
- `public/mockServiceWorker.js` 会被原样复制进真实产物；
- `index.html` 里有一段内联主题脚本，严格 CSP 只能放开 `'unsafe-inline'` 或维护 hash。

本地开发端口 5173 也不在 Java local 的 Origin 允许列表里（只有 3000 和 8080），refresh 和 logout 会被拒。

**选项**
1. 只在文档里提醒部署时要设变量。容易漏，出问题时只在线上暴露。
2. 构建期强制：缺配置时构建直接失败，CI 里专门检查一次。

**决定** 采用第 2 种。

- `rsbuild.config.ts` 按命令决定 Turnstile 模式：
  - `pnpm dev` 与 `pnpm build:mock` 默认 mock，对应 Java local 的 `TURNSTILE_MODE=mock`；
  - `pnpm build` 默认 live，没有 `PUBLIC_TURNSTILE_SITE_KEY` 就报错退出；
  - 显式设 `PUBLIC_TURNSTILE_MODE=mock` 的真实构建只给 Java local 用，构建时打印警告；
  - 变量留空（`.env.example` 里就是空的）按没设置处理，所以照着示例复制出 `.env.local` 再 `pnpm build`，同样会因为缺 site key 失败。
- `pnpm build:check` 使用 Cloudflare 公开的“总是通过”测试 site key，只用来检查产物，不能部署。
- 真实构建复制 `public/` 时忽略 `mockServiceWorker.js`。代码里判断 mock 一律直接比较构建期常量 `import.meta.env.PUBLIC_API_MOCK`，让压缩器删掉 mock 分支。
- `scripts/check-dist.mjs`（`pnpm check:dist`）在真实产物上检查四件事：
  - 没有 MSW worker；
  - 没有 mock 数据和场景开关的字符串；
  - `index.html` 没有内联脚本；
  - 全部 JS gzip 不超过 380 KB（现状约 310 KB）。
- 主题初始化脚本改成同源外部文件 `/theme-init.js`，仍在 `<head>` 里同步执行，首屏不闪。
- Nginx 参考配置的每个 location 都 include 同一份安全头（`deploy/security-headers.conf`）：
  - CSP 的 `script-src` 只允许 `'self'` 和 `https://challenges.cloudflare.com`；
  - `style-src` 保留 `'unsafe-inline'`，因为 Ant Design 6 运行时会注入 `<style>`；
  - `/swagger-ui`、`/v3/api-docs`、`/mockServiceWorker.js`、`/internal/`、`/actuator/` 一律返回 404。
- dev server 端口改为 3000（`strictPort`），不改 Java 的 Origin 校验。
- 去掉未使用的直接依赖 `dayjs`。Ant Design 仍按 ADR 0015 保留，体积由 `check:dist` 的预算盯住。

**后果**
- CI `web` 任务增加两步：
  - 不带 site key 的 `pnpm build` 必须失败；
  - `pnpm build:check && pnpm check:dist` 必须通过。
- 部署时必须提供真实的 `PUBLIC_TURNSTILE_SITE_KEY`（这是公开值，不是密钥）。
- 已用 nginx 1.24 加载参考配置，确认各路径的响应头和 404 规则符合预期。也用 Chromium 打开真实产物的 5 个页面，没有出现 CSP 违规。
