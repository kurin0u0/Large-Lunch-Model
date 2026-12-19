/**
 * 浏览器可见的配置，只读 PUBLIC_ 前缀变量。
 * 逐个写全名，Rsbuild 会在构建期替换成常量（见 rsbuild.config.ts 的 source.define）。
 */
export const config = {
  apiBase: '/api/v1',
  mock: import.meta.env.PUBLIC_API_MOCK === 'true',
  turnstileMode: (import.meta.env.PUBLIC_TURNSTILE_MODE === 'live' ? 'live' : 'mock') as
    'live' | 'mock',
  turnstileSiteKey: import.meta.env.PUBLIC_TURNSTILE_SITE_KEY ?? '',
};
