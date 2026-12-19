# ADR 0015 · 前端技术栈：React + Rsbuild + Ant Design（贴近国内大厂实践）

**状态** 已采纳（2026-12-19，Opus）。替代 [tech-stack-requirements.md §4](../../tech-stack-requirements.md) 里的前端默认选型；未列出的约束（Access Token 只在内存、同源 `/api/v1`、不自动重发收费请求等）全部保留。

**背景** Owner 要求“做全部前端，不要 Vue 要 React，其余技术栈越贴近中国大陆大厂越好”。原计划是 Next.js App Router + Tailwind + shadcn/ui + TanStack Query + React Hook Form + Zod。国内一线团队（字节、阿里、蚂蚁、腾讯）做中后台和 C 端 Web 时，常见组合是 React + 自研或开源构建工具（Rspack / Rsbuild、Vite、Umi）+ Ant Design（或 Semi、Arco）+ 请求库（Axios、TanStack Query、ahooks）+ Zustand / Redux Toolkit + i18next。规范 v0.4 的视觉是自定义的「港湾绘本 / 夜港」，不能直接用组件库的默认外观。

**选项**
1. 保持原计划：Next.js + Tailwind + shadcn/ui。
2. Umi 4 / Ant Design Pro 全家桶。
3. React 19 + Rsbuild（Rspack）+ React Router 7 + Ant Design 6 + TanStack Query 5 + Zustand 5 + Axios + i18next，样式用规范里的 CSS 变量直接移植原型。

**决定** 采用第 3 种。

| 用途 | 选型 | 说明 |
| --- | --- | --- |
| 框架 | React 19.3、TypeScript 6.0 strict | `noUncheckedIndexedAccess`、`verbatimModuleSyntax` |
| 构建 | Rsbuild 2.3（字节 Rspack） | 国内大厂主流的 Rust 构建链，dev 代理 `/api/v1` |
| 路由 | React Router 7（data router） | 页面按路由懒加载 |
| 组件库 | Ant Design 6 | 只用复杂交互件：Modal、Drawer、Slider；`ConfigProvider` 注入 §2.1 的浅色 / 暗色 token 与 `zh_CN` |
| 服务端状态 | TanStack Query 5 | 目录游标翻页 `useInfiniteQuery`，私人缓存按 key 清理 |
| 客户端状态 | Zustand 5 | 会话（内存）、偏好、导航记忆 |
| 请求 | Axios 1.x | 拦截器统一 401 单飞刷新、错误码；SSE 用 `fetch` 流单独实现 |
| 文案 | i18next + react-i18next | `src/i18n/locales/zh-CN.json`（规范 C-1） |
| 图标 | lucide-react | 线性图标，描边 1.75 |
| Mock | MSW 2 | 见 [ADR 0017](0017-msw-mock-first-opus.md) |
| 测试 | Vitest 4、React Testing Library、Playwright 1.63、axe-core | |
| 规范 | ESLint 9（react-hooks v7 编译器规则）、Prettier、pnpm 10 | |

**为什么不用 Tailwind / shadcn/ui**：原型已经用 CSS 变量写好了全部视觉（[ADR 0012](0012-dark-theme-tokens-opus.md)），直接移植比改写成原子类风险小，对比度检查结果也能沿用。Ant Design 在国内更常见，复杂交互件（焦点陷阱、Esc、无障碍）由它负责。

**为什么不用 React Hook Form + Zod**：本轮表单只有登录、注册三步、条件对话框，校验规则少（邮箱、密码规则、两位小数金额），手写受控组件即可，校验函数单独测试。表单变多后再引入（国内常用 antd Form 或 Formily）。

**为什么不用 Umi**：Umi 约定式路由和插件体系对 10 个页面过重，且同样基于 React Router 与 Rspack / Webpack；直接用底层库更透明。

**后果**
- 不提供 SSR，公开目录页由浏览器渲染，影响见 [ADR 0016](0016-csr-spa-opus.md)。
- Ant Design 让包变大：真实构建合计约 957 KB（gzip 约 318 KB），mock 构建约 1.28 MB（含 MSW 与虚构数据）；已按路由拆包，后续可以按需换成 antd 的 `@ant-design/cssinjs` 静态提取或换更轻的组件。
- antd 的主题 token 需要具体色值，不能引用 CSS 变量，所以 `src/app/Providers.tsx` 里和 `tokens.css` 各写一份，改配色要两处同步。
