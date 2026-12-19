// Automated checks for the static UI/UX prototype (docs/02-design/frontend/prototype-opus).
// Usage: node tools/prototype/check_prototype.mjs [--shots <dir>]
// Requires the `playwright` package and a Chromium build available to it.
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';
import fs from 'node:fs';

// CommonJS require so a globally installed playwright (NODE_PATH) also resolves.
const { chromium } = createRequire(import.meta.url)('playwright');
const here = path.dirname(fileURLToPath(import.meta.url));
const page = path.resolve(here, '../../docs/02-design/frontend/prototype-opus/index.html');
const url = pathToFileURL(page).href;
const shotsIdx = process.argv.indexOf('--shots');
const shots = shotsIdx > 0 ? process.argv[shotsIdx + 1] : null;
if (shots) fs.mkdirSync(shots, { recursive: true });

const screens = ['home', 'search', 'dishes', 'store', 'dish', 'chat', 'login', 'register', 'forgot', 'account'];
const pageStates = ['normal', 'loading', 'nomatch', 'strict', 'options', 'changed', 'error', 'notready', 'authlimit', 'mailfail', 'botfail'];
const chatStates = ['result', 'thinking', 'speaking', 'confirm', 'empty', 'strict', 'cancelled', 'changed', 'stale', 'login', 'verify', 'challenge', 'toolong', 'ratelimit', 'concurrency', 'quota', 'busy'];

// WCAG 2.x relative luminance contrast for the spec's colour pairs.
const lum = (hex) => {
  const c = hex.match(/\w\w/g).map((h) => parseInt(h, 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
};
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
const pairs = [
  ['ink on paper', '#26324F', '#FFFAF4', 4.5], ['ink-2 on paper', '#4E5A75', '#FFFAF4', 4.5], ['ink-2 on paper-2', '#4E5A75', '#EEF5FB', 4.5],
  ['white on primary', '#FFFFFF', '#3272B6', 4.5], ['primary on white', '#3272B6', '#FFFFFF', 4.5], ['primary on paper', '#3272B6', '#FFFAF4', 4.5], ['primary on paper-2', '#3272B6', '#EEF5FB', 4.5],
  ['pink text on pink-soft', '#9A2F4F', '#FDE6EC', 4.5], ['matcha text on matcha-soft', '#2F5535', '#DDEBDB', 4.5],
  ['mustard text on mustard-soft', '#6B4D0A', '#F5E6BF', 4.5], ['chat byline on white', '#B23A62', '#FFFFFF', 4.5],
  // Dark theme 「夜港」 (v0.4). Text pairs need 4.5:1; component borders (input/card outline) need 3:1 (WCAG 1.4.11).
  ['dark ink on paper', '#E8EEF7', '#121A2C', 4.5], ['dark ink on surface', '#E8EEF7', '#1D2944', 4.5],
  ['dark ink-2 on paper', '#AEBBD2', '#121A2C', 4.5], ['dark ink-2 on paper-2', '#AEBBD2', '#18223A', 4.5], ['dark ink-2 on surface', '#AEBBD2', '#1D2944', 4.5],
  ['dark on-primary on primary', '#0F1A2E', '#8CBDF0', 4.5], ['dark primary on paper', '#8CBDF0', '#121A2C', 4.5], ['dark primary on surface', '#8CBDF0', '#1D2944', 4.5],
  ['dark ink on primary-soft', '#E8EEF7', '#24395C', 4.5], ['dark pink text on pink-soft', '#F7B8C8', '#3A2133', 4.5],
  ['dark matcha text on matcha-soft', '#A6D9AE', '#1E3527', 4.5], ['dark mustard text on mustard-soft', '#EDCB7C', '#3A3020', 4.5],
  ['dark ink-2 on unknown chip', '#AEBBD2', '#2A3349', 4.5], ['dark chat byline on surface', '#F49AB4', '#1D2944', 4.5],
  ['dark border on surface', '#7487AD', '#1D2944', 3], ['dark border on paper', '#7487AD', '#121A2C', 3],
];

const failures = [];
const fail = (m) => { failures.push(m); console.log('FAIL', m); };
let checks = 0;

for (const [name, fg, bg, min] of pairs) {
  checks++;
  const r = ratio(fg, bg);
  if (r < min) fail(`contrast ${name} ${r.toFixed(2)} < ${min}`); else console.log(`ok   contrast ${name} ${r.toFixed(2)}`);
}

const browser = await chromium.launch();
for (const [theme, phone] of [['light', false], ['light', true], ['dark', false], ['dark', true]]) {
  const ctx = await browser.newContext({ viewport: { width: phone ? 460 : 1360, height: 900 } });
  const p = await ctx.newPage();
  const errors = [];
  p.on('pageerror', (e) => errors.push(e.message));
  p.on('console', (m) => { if (m.type() === 'error' && !/fonts\.g/.test(m.text())) errors.push(m.text()); });
  await p.goto(url + '#home?theme=' + theme + (phone ? '&device=phone' : ''));
  await p.waitForTimeout(400);
  const dev = `${theme} ${phone ? 'phone' : 'desktop'}`;
  const pre = (theme === 'dark' ? 'dark-' : '') + (phone ? 'phone-' : '');
  checks++;
  const applied = await p.evaluate(() => document.documentElement.getAttribute('data-theme'));
  if (applied !== theme) fail(`${dev}: data-theme is ${applied}`);
  for (const s of screens) {
    await p.evaluate((h) => { location.hash = h; }, s);
    await p.waitForTimeout(80);
    checks++;
    const r = await p.evaluate(() => {
      const d = document.getElementById('device');
      const visible = (el) => el.offsetParent !== null && !el.closest('[hidden]');
      const unnamed = [...document.querySelectorAll('.screen.on a, .screen.on button, .screen.on input, .screen.on select, .screen.on textarea')]
        .filter(visible)
        .filter((el) => {
          if (el.type === 'hidden') return false;
          const name = (el.getAttribute('aria-label') || el.textContent || '').trim() || (el.labels && el.labels.length ? el.labels[0].textContent.trim() : '') || el.getAttribute('placeholder');
          return !name;
        }).map((el) => el.outerHTML.slice(0, 80));
      return { overflow: d.scrollWidth - d.clientWidth, unnamed, on: document.querySelector('.screen.on')?.id };
    });
    if (r.on !== 's-' + s) fail(`${dev} ${s}: screen not shown`);
    if (r.overflow > 1) fail(`${dev} ${s}: horizontal overflow ${r.overflow}px`);
    if (r.unnamed.length) fail(`${dev} ${s}: controls without accessible name ${JSON.stringify(r.unnamed)}`);
    await p.waitForFunction(() => [...document.images].every((i) => i.complete));
    if (shots && ['home', 'search', 'store', 'chat', 'login', 'account', 'dishes', 'dish'].includes(s)) {
      await p.addStyleTag({ content: '*{animation:none!important}.proto{display:none!important}' });
      await (await p.$('#device')).screenshot({ path: `${shots}/${pre}${s}.png` });
    }
  }
  for (const st of pageStates) {
    await p.evaluate((v) => { const el = document.getElementById('pageState'); el.value = v; el.dispatchEvent(new Event('change')); }, st);
    for (const s of ['search', 'store']) {
      checks++;
      await p.evaluate((h) => { location.hash = h; }, s);
      await p.waitForTimeout(40);
      const shown = await p.evaluate(() => [...document.querySelectorAll('.screen.on [data-ps]')].filter((e) => !e.hidden).length);
      if (!shown) fail(`${dev} page state ${st} on ${s}: nothing shown`);
    }
  }
  await p.evaluate(() => { const el = document.getElementById('pageState'); el.value = 'normal'; el.dispatchEvent(new Event('change')); });
  await p.evaluate(() => { location.hash = 'chat'; });
  for (const st of chatStates) {
    checks++;
    await p.evaluate((v) => { const el = document.getElementById('chatState'); el.value = v; el.dispatchEvent(new Event('change')); }, st);
    const r = await p.evaluate(() => ({ line: document.getElementById('stateLine').textContent, mascot: document.querySelector('[data-role="chat"] .mascot').getAttribute('data-state'), overflow: document.getElementById('device').scrollWidth - document.getElementById('device').clientWidth }));
    if (!r.line || !['idle', 'thinking', 'speaking', 'error'].includes(r.mascot)) fail(`${dev} chat ${st}: bad state ${JSON.stringify(r)}`);
    if (r.overflow > 1) fail(`${dev} chat ${st}: horizontal overflow`);
  }
  checks++;
  await p.evaluate(() => { const r = document.querySelector('input[name="mode"][value="delivery"]'); r.checked = true; r.dispatchEvent(new Event('change')); location.hash = 'store'; });
  const deliv = await p.evaluate(() => [...document.querySelectorAll('#s-store .only-deliv')].some((e) => e.offsetParent !== null) && [...document.querySelectorAll('#s-store .only-dine')].every((e) => e.offsetParent === null));
  if (!deliv) fail(`${dev} delivery mode does not swap store actions`);
  if (shots) { await p.addStyleTag({ content: '.proto{display:none!important}' }); await (await p.$('#device')).screenshot({ path: `${shots}/${pre}store-delivery.png` }); }
  if (errors.length) fail(`${dev} script errors: ${errors.join(' | ')}`);
  await ctx.close();
}
// AI 娘 personas: every agent's art loads in each slot, names follow the pick, and the pick survives a reload.
{
  const agents = ['gpt', 'claude', 'gemini', 'grok', 'deepseek'];
  const ctx = await browser.newContext({ viewport: { width: 1360, height: 900 } });
  const p = await ctx.newPage();
  await p.goto(url + '#home');
  for (const a of agents) {
    for (const s of ['home', 'chat', 'login', 'store']) {
      checks++;
      await p.evaluate(([h, ag]) => { location.hash = h + '?agent=' + ag; }, [s, a]);
      await p.waitForFunction(() => [...document.images].every((i) => i.complete));
      const r = await p.evaluate((ag) => {
        const imgs = [...document.querySelectorAll('.screen.on img.mascot')].filter((i) => i.offsetParent !== null);
        return { n: imgs.length, broken: imgs.filter((i) => !i.naturalWidth || !i.src.includes('/' + ag + '/')).map((i) => i.src), names: [...document.querySelectorAll('.screen.on .agent-name')].filter((e) => e.offsetParent !== null).map((e) => e.textContent) };
      }, a);
      if (!r.n || r.broken.length) fail(`agent ${a} on ${s}: art missing ${JSON.stringify(r)}`);
      if (await p.evaluate(() => document.body.innerText.includes('模型：'))) fail(`agent ${a} on ${s}: page claims a model`);
      if (r.names.some((n) => !n.toLowerCase().replace(/\s/g, '').startsWith(a))) fail(`agent ${a} on ${s}: names ${r.names}`);
      if (shots && (s === 'home' || s === 'chat')) {
        await p.addStyleTag({ content: '*{animation:none!important}.proto{display:none!important}' });
        await (await p.$('#device')).screenshot({ path: `${shots}/agent-${a}-${s}.png` });
      }
    }
  }
  for (const st of ['thinking', 'speaking', 'quota']) {
    checks++;
    await p.evaluate((v) => { location.hash = 'chat?agent=claude&state=' + v; }, st);
    await p.waitForFunction(() => [...document.images].every((i) => i.complete));
    const src = await p.evaluate(() => document.querySelector('.stagebox img.mascot').src);
    const want = { thinking: 'thinking', speaking: 'speaking', quota: 'error' }[st];
    if (!src.endsWith('/claude/' + want + '.webp')) fail(`chat ${st}: expression ${src}`);
  }
  checks++;
  await p.evaluate(() => { location.hash = 'account'; });
  await p.click('.agent-pick[data-group="agentAcct"] input[value="grok"] + img');
  await p.reload();
  const kept = await p.evaluate(() => [document.documentElement.getAttribute('data-agent'), document.querySelector('input[name="agentAcct"]:checked').value]);
  if (kept[0] !== 'grok' || kept[1] !== 'grok') fail(`saved agent not restored: ${kept}`);
  await ctx.close();
}
// Theme preference: follows the system until the user picks one, and the pick survives a reload.
{
  const ctx = await browser.newContext({ colorScheme: 'dark' });
  const p = await ctx.newPage();
  await p.goto(url + '#account');
  checks++;
  if (await p.evaluate(() => document.documentElement.getAttribute('data-theme')) !== 'dark') fail('system dark preference not followed');
  await p.click('input[name="theme"][value="light"] + span');
  await p.reload();
  checks++;
  const after = await p.evaluate(() => [document.documentElement.getAttribute('data-theme'), document.querySelector('input[name="theme"]:checked').value]);
  if (after[0] !== 'light' || after[1] !== 'light') fail(`saved light preference not restored: ${after}`);
  await ctx.close();
}
await browser.close();
console.log(`\n${checks} checks, ${failures.length} failed`);
process.exit(failures.length ? 1 : 0);
