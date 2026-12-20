import { defineConfig, loadEnv } from '@rsbuild/core';
import { pluginReact } from '@rsbuild/plugin-react';

// 只有 PUBLIC_ 前缀的变量会进入浏览器包；内网地址、内部 token 不得以 PUBLIC_ 命名。
const { publicVars } = loadEnv({ prefixes: ['PUBLIC_'] });

// 本地开发时浏览器请求同源 /api/v1，由 dev server 代理到 Java business-api。
const apiTarget = process.env.LLM_API_PROXY_TARGET ?? 'http://127.0.0.1:8080';

/**
 * Turnstile 模式（P1-10）：
 * - mock 构建（PUBLIC_API_MOCK=true）与本地开发默认 mock，对应 Java local 的 TURNSTILE_MODE=mock；
 * - 生产构建默认 live，必须提供 PUBLIC_TURNSTILE_SITE_KEY，缺了直接构建失败，
 *   不会悄悄产出一个只会发 mock token、上线后所有验证都失败的包。
 */
function turnstileEnv(command: string) {
  const mock = process.env.PUBLIC_API_MOCK === 'true';
  // 空字符串（.env 里写了 `PUBLIC_TURNSTILE_MODE=`）按没设置处理
  const explicit = process.env.PUBLIC_TURNSTILE_MODE || undefined;
  const mode = explicit ?? (mock || command === 'dev' ? 'mock' : 'live');
  if (mode !== 'mock' && mode !== 'live') {
    throw new Error(`PUBLIC_TURNSTILE_MODE 只能是 mock 或 live，收到 "${mode}"`);
  }
  const siteKey = process.env.PUBLIC_TURNSTILE_SITE_KEY ?? '';
  if (command === 'build' && mode === 'live' && !siteKey) {
    throw new Error(
      '生产构建需要 PUBLIC_TURNSTILE_SITE_KEY（Cloudflare Turnstile site key）。' +
        '只想要演示包请用 pnpm build:mock；对接 Java local 可显式设 PUBLIC_TURNSTILE_MODE=mock。',
    );
  }
  if (command === 'build' && mode === 'mock' && !mock) {
    console.warn('[turnstile] 真实 API 构建在用 mock Turnstile：只适合对接 Java local，不能上线。');
  }
  return { mock, mode, siteKey };
}

export default defineConfig(({ command }) => {
  const env = turnstileEnv(command);
  return {
    plugins: [pluginReact()],
    source: {
      entry: { index: './src/main.tsx' },
      // 构建期常量：真实构建里 import.meta.env.PUBLIC_API_MOCK 是 'false'，mock 代码整块删掉
      define: {
        ...publicVars,
        'import.meta.env.PUBLIC_API_MOCK': JSON.stringify(env.mock ? 'true' : 'false'),
        'import.meta.env.PUBLIC_TURNSTILE_MODE': JSON.stringify(env.mode),
        'import.meta.env.PUBLIC_TURNSTILE_SITE_KEY': JSON.stringify(env.siteKey),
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
      // Java local 的 Origin 允许列表只有 3000 和 8080（AuthSettings），refresh / logout 会校验 Origin（P2-09）
      port: 3000,
      strictPort: true,
      // MSW 的 Service Worker 只给 mock 构建；真实构建不复制它（P2-11）
      publicDir: { name: 'public', ignore: env.mock ? [] : ['**/mockServiceWorker.js'] },
      proxy: {
        '/api/v1': { target: apiTarget, changeOrigin: false },
      },
    },
  };
});
