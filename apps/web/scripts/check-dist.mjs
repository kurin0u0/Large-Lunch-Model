// 检查真实 API 构建产物（P2-11、P3-2、P3-3）：
// 1. 不含 MSW Service Worker、mock 数据和场景开关；
// 2. index.html 没有内联脚本（生产 CSP 只允许同源脚本）；
// 3. 输出 JS 体积，超过预算时失败，防止依赖悄悄变重。
// 用法：pnpm build && pnpm check:dist
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { gzipSync } from 'node:zlib';

const DIST = new URL('../dist/', import.meta.url).pathname;
/** 全部 JS gzip 后的预算（KB）。现状约 330 KB，留一点余量 */
const JS_GZIP_BUDGET_KB = 380;
/** 只会出现在 mock 代码里的标记 */
const MOCK_MARKERS = [
  'demo@example.com',
  'lunch1234',
  'mock-access-',
  'llm-mock-scenario',
  'llm-mock-cookie',
  'mockServiceWorker',
  'Menya Kaze',
];

function walk(dir) {
  return readdirSync(dir).flatMap((name) => {
    const p = join(dir, name);
    return statSync(p).isDirectory() ? walk(p) : [p];
  });
}

let files;
try {
  files = walk(DIST);
} catch {
  console.error('没有找到 dist/，先运行 pnpm build');
  process.exit(1);
}

const problems = [];
const rel = (p) => relative(DIST, p);

for (const f of files) {
  if (f.endsWith('mockServiceWorker.js')) problems.push(`产物里有 MSW worker：${rel(f)}`);
  if (!/\.(js|html|css|json)$/.test(f)) continue;
  const text = readFileSync(f, 'utf8');
  for (const m of MOCK_MARKERS) {
    if (text.includes(m)) problems.push(`${rel(f)} 含 mock 标记 "${m}"`);
  }
}

const html = readFileSync(join(DIST, 'index.html'), 'utf8');
for (const tag of html.match(/<script\b[^>]*>/g) ?? []) {
  if (!/\bsrc=/.test(tag)) problems.push(`index.html 有内联脚本：${tag}`);
}

let raw = 0;
let gz = 0;
for (const f of files.filter((x) => x.endsWith('.js'))) {
  const buf = readFileSync(f);
  raw += buf.length;
  gz += gzipSync(buf).length;
}
const kb = (n) => (n / 1024).toFixed(1);
console.log(`JS 合计 ${kb(raw)} KB，gzip ${kb(gz)} KB（预算 ${JS_GZIP_BUDGET_KB} KB）`);
if (gz / 1024 > JS_GZIP_BUDGET_KB) problems.push(`JS gzip 超出预算：${kb(gz)} KB`);

if (problems.length) {
  console.error(problems.map((p) => `✗ ${p}`).join('\n'));
  process.exit(1);
}
console.log('✓ 真实构建产物检查通过');
