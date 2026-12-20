/**
 * Mock 场景开关：用于在 mock 下逐一复现规范 §6.1–§6.3 的全部状态（AC 9）。
 * 浏览器里存在 sessionStorage（只影响当前 tab），测试里直接调用 setScenario。
 */
export const CATALOG_SCENARIOS = [
  'normal',
  'loading',
  'nomatch',
  'strict',
  'options',
  'changed',
  'error',
  'notready',
  'notfound',
] as const;
export const CHAT_SCENARIOS = [
  'result',
  'thinking',
  'speaking',
  'empty',
  'strict',
  'changed',
  'stale',
  'verify',
  'challenge',
  'toolong',
  'ratelimit',
  'concurrency',
  'quota',
  'busy',
  'unavailable',
  'emailverify',
  'disabled',
  'revoked',
  'convbusy',
  'idempotency',
  'timeout',
  'invalid',
  'botunavailable',
  'toolarge',
  // 流在中途断开：dropped 后台照常完成（查状态能拿到结果）；lost 一直没有终态
  'dropped',
  'lost',
] as const;
export const AUTH_SCENARIOS = [
  'normal',
  'authlimit',
  'mailfail',
  'botfail',
  'badcode',
  'expired',
  'registered',
  'weak',
  'creds',
  'botunavailable',
  'refreshretry',
] as const;

export type CatalogScenario = (typeof CATALOG_SCENARIOS)[number];
export type ChatScenario = (typeof CHAT_SCENARIOS)[number];
export type AuthScenario = (typeof AUTH_SCENARIOS)[number];

export interface MockScenario {
  catalog: CatalogScenario;
  chat: ChatScenario;
  auth: AuthScenario;
}

const KEY = 'llm-mock-scenario';
const DEFAULT: MockScenario = { catalog: 'normal', chat: 'result', auth: 'normal' };
let memory: MockScenario = { ...DEFAULT };

export function getScenario(): MockScenario {
  try {
    const raw = sessionStorage.getItem(KEY);
    if (raw) return { ...DEFAULT, ...(JSON.parse(raw) as Partial<MockScenario>) };
  } catch {
    /* ignore */
  }
  return memory;
}

export function setScenario(patch: Partial<MockScenario>) {
  memory = { ...getScenario(), ...patch };
  try {
    sessionStorage.setItem(KEY, JSON.stringify(memory));
  } catch {
    /* ignore */
  }
}

export function resetScenario() {
  memory = { ...DEFAULT };
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    /* ignore */
  }
}
