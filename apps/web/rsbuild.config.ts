import { defineConfig, loadEnv } from '@rsbuild/core';
import { pluginReact } from '@rsbuild/plugin-react';

// 只有 PUBLIC_ 前缀的变量会进入浏览器包；内网地址、内部 token 不得以 PUBLIC_ 命名。
const { publicVars } = loadEnv({ prefixes: ['PUBLIC_'] });

// 本地开发时浏览器请求同源 /api/v1，由 dev server 代理到 Java business-api。
const apiTarget = process.env.LLM_API_PROXY_TARGET ?? 'http://127.0.0.1:8080';

export default defineConfig({
  plugins: [pluginReact()],
  source: {
    entry: { index: './src/main.tsx' },
    // 未设置的变量给出默认值，让 `import.meta.env.PUBLIC_API_MOCK` 在构建期变成常量，真实构建可删掉 mock 代码
    define: {
      'import.meta.env.PUBLIC_API_MOCK': JSON.stringify('false'),
      'import.meta.env.PUBLIC_TURNSTILE_MODE': JSON.stringify('mock'),
      'import.meta.env.PUBLIC_TURNSTILE_SITE_KEY': JSON.stringify(''),
      ...publicVars,
    },
  },
  resolve: {
    alias: { '@': './src' },
  },
  html: {
    template: './index.html',
    title: '百模百味 · Large Lunch Model',
  },
  output: {
    distPath: { root: 'dist' },
    // 立绘等静态资源走 public/，不内联
    dataUriLimit: 4096,
  },
  performance: {
    chunkSplit: { strategy: 'split-by-experience' },
  },
  server: {
    port: 5173,
    proxy: {
      '/api/v1': { target: apiTarget, changeOrigin: false },
    },
  },
});
