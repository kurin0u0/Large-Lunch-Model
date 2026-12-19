import type { RecommendationResult } from '@/api/types';
import zh from '@/i18n/locales/zh-CN.json';
import {
  type ChatPhase,
  type ChatState,
  chatReducer,
  detectConditionChange,
  initialChatState,
  mascotStateFor,
  phaseForCode,
  sendButtonFor,
  showRetry,
  statusLineKey,
} from '../chatMachine';

const run = (...actions: Parameters<typeof chatReducer>[1][]) =>
  actions.reduce<ChatState>((s, a) => chatReducer(s, a), initialChatState);

const NOW = 1_000_000;
const ALL_PHASES: ChatPhase[] = [
  'idle',
  'thinking',
  'speaking',
  'result',
  'confirm',
  'noCandidates',
  'strict',
  'cancelled',
  'dataChanged',
  'authRequired',
  'verify',
  'challengeFailed',
  'tooLong',
  'rateLimited',
  'concurrency',
  'quota',
  'busy',
  'error',
];

describe('§6.1 状态表：立绘与状态行', () => {
  it.each(ALL_PHASES)('%s 有状态行文案', (phase) => {
    const key = statusLineKey(phase).split('.').at(-1) as string;
    expect((zh.chat.line as Record<string, string>)[key]).toBeTruthy();
  });

  it.each<[ChatPhase, string]>([
    ['idle', 'idle'],
    ['thinking', 'thinking'],
    ['speaking', 'speaking'],
    ['result', 'idle'],
    ['confirm', 'idle'],
    ['noCandidates', 'idle'],
    ['strict', 'idle'],
    ['cancelled', 'idle'],
    ['dataChanged', 'error'],
    ['authRequired', 'idle'],
    ['verify', 'idle'],
    ['challengeFailed', 'error'],
    ['tooLong', 'idle'],
    ['rateLimited', 'error'],
    ['concurrency', 'thinking'],
    ['quota', 'error'],
    ['busy', 'error'],
    ['error', 'error'],
  ])('%s → 立绘 %s', (phase, mascot) => {
    expect(mascotStateFor(phase)).toBe(mascot);
  });
});

describe('错误码映射', () => {
  it.each<[string, ChatPhase]>([
    ['AUTH_REQUIRED', 'authRequired'],
    ['DATA_CHANGED', 'dataChanged'],
    ['BOT_VERIFICATION_FAILED', 'challengeFailed'],
    ['VALIDATION_ERROR', 'tooLong'],
    ['REQUEST_TOO_LARGE', 'tooLong'],
    ['USER_RATE_LIMITED', 'rateLimited'],
    ['USER_CONCURRENCY_LIMITED', 'concurrency'],
    ['USER_DAILY_QUOTA_EXCEEDED', 'quota'],
    ['AI_CAPACITY_EXHAUSTED', 'busy'],
    ['AI_TEMPORARILY_UNAVAILABLE', 'busy'],
    ['CANCELLED', 'cancelled'],
    ['INTERNAL_ERROR', 'error'],
    ['NETWORK_ERROR', 'error'],
  ])('%s → %s', (code, phase) => {
    expect(phaseForCode(code)).toBe(phase);
  });
});

const ok: RecommendationResult = {
  priceId: 'p1',
  dishId: 'd1',
  restaurantName: '店',
  dishName: '面',
  warnings: [],
} as unknown as RecommendationResult;

describe('reducer', () => {
  it('发送 → 思考 → 说话 → 结果', () => {
    let s = run({ type: 'sent' });
    expect(s.phase).toBe('thinking');
    s = chatReducer(s, { type: 'status', requestId: 'r1' });
    s = chatReducer(s, { type: 'delta', text: '好' });
    s = chatReducer(s, { type: 'delta', text: '的' });
    expect(s).toMatchObject({ phase: 'speaking', delta: '好的', requestId: 'r1' });
    s = chatReducer(s, { type: 'result', result: ok });
    expect(s.phase).toBe('result');
  });

  it('结束后的 delta 被忽略', () => {
    const s = run({ type: 'sent' }, { type: 'cancelled' }, { type: 'delta', text: 'x' });
    expect(s).toMatchObject({ phase: 'cancelled', delta: '' });
  });

  it('空结果区分无候选与严格模式', () => {
    expect(
      run(
        { type: 'sent' },
        { type: 'result', result: { items: [], emptyReason: 'NO_CANDIDATES' } as never },
      ).phase,
    ).toBe('noCandidates');
    expect(
      run(
        { type: 'sent' },
        { type: 'result', result: { items: [], emptyReason: 'STRICT_NO_VERIFIED_DATA' } as never },
      ).phase,
    ).toBe('strict');
  });

  it('429 限流按 Retry-After 倒计时，缺省 60 秒', () => {
    const a = run({
      type: 'httpError',
      code: 'USER_RATE_LIMITED',
      retryable: true,
      retryAfter: 12,
      now: NOW,
    });
    expect(a.blockedUntil).toBe(NOW + 12_000);
    const b = run({
      type: 'httpError',
      code: 'USER_RATE_LIMITED',
      retryable: true,
      retryAfter: null,
      now: NOW,
    });
    expect(b.blockedUntil).toBe(NOW + 60_000);
    expect(sendButtonFor(a, false, true)).toEqual({ kind: 'countdown', until: NOW + 12_000 });
    expect(sendButtonFor(a, false, false)).toEqual({ kind: 'send', disabled: false });
  });

  it('额度用完禁用到 reset_at；不知道重置时间也保持禁用', () => {
    const resetAt = '2026-12-19T13:00:00Z';
    const a = run({
      type: 'httpError',
      code: 'USER_DAILY_QUOTA_EXCEEDED',
      retryable: false,
      retryAfter: null,
      now: NOW,
      resetAt,
    });
    expect(sendButtonFor(a, false, true)).toEqual({ kind: 'until', until: Date.parse(resetAt) });
    const b = run({
      type: 'httpError',
      code: 'USER_DAILY_QUOTA_EXCEEDED',
      retryable: false,
      retryAfter: null,
      now: NOW,
    });
    expect(sendButtonFor(b, false, false)).toEqual({ kind: 'until', until: 0 });
    expect(showRetry(a)).toBe(false);
  });

  it('并发：等待中，不显示重试', () => {
    const s = run({
      type: 'httpError',
      code: 'USER_CONCURRENCY_LIMITED',
      retryable: true,
      retryAfter: null,
      now: NOW,
    });
    expect(sendButtonFor(s, false, false)).toEqual({ kind: 'waiting' });
    expect(showRetry(s)).toBe(false);
  });

  it('retryable=false 不显示重试', () => {
    const s = run({
      type: 'httpError',
      code: 'INTERNAL_ERROR',
      retryable: false,
      retryAfter: null,
      now: NOW,
    });
    expect(showRetry(s)).toBe(false);
    const t = run({
      type: 'httpError',
      code: 'AI_TEMPORARILY_UNAVAILABLE',
      retryable: true,
      retryAfter: null,
      now: NOW,
    });
    expect(showRetry(t)).toBe(true);
  });

  it('流内错误：额度/并发不可重试', () => {
    expect(
      run({ type: 'sent' }, { type: 'streamError', code: 'USER_DAILY_QUOTA_EXCEEDED' }).retryable,
    ).toBe(false);
    expect(run({ type: 'sent' }, { type: 'streamError', code: 'DATA_CHANGED' })).toMatchObject({
      phase: 'dataChanged',
      retryable: true,
    });
  });

  it('done 兜底：流结束却没有 result', () => {
    expect(run({ type: 'sent' }, { type: 'done', state: 'FAILED' })).toMatchObject({
      phase: 'error',
      retryable: true,
    });
    expect(run({ type: 'sent' }, { type: 'done', state: 'CANCELLED' }).phase).toBe('cancelled');
    expect(
      run({ type: 'sent' }, { type: 'result', result: ok }, { type: 'done', state: 'SUCCEEDED' })
        .phase,
    ).toBe('result');
  });

  it('条件确认、验证、超长、需登录、解除禁用', () => {
    const c = run({ type: 'needConfirm', message: 'm', hint: '预算' });
    expect(c).toMatchObject({ phase: 'confirm', pendingMessage: 'm', confirmHint: '预算' });
    expect(chatReducer(c, { type: 'confirmDismissed' })).toMatchObject({
      phase: 'idle',
      pendingMessage: null,
    });
    expect(run({ type: 'needVerify' }).phase).toBe('verify');
    expect(run({ type: 'tooLong' }).phase).toBe('tooLong');
    const auth = run({ type: 'authRequired' });
    expect(sendButtonFor(auth, false, false)).toEqual({ kind: 'loginFirst' });
    const rl = run({
      type: 'httpError',
      code: 'USER_RATE_LIMITED',
      retryable: true,
      retryAfter: 1,
      now: NOW,
    });
    expect(chatReducer(rl, { type: 'unblock' }).blockedUntil).toBeNull();
    expect(run({ type: 'sent' }, { type: 'reset' })).toEqual(initialChatState);
  });

  it('发送中显示停止；超长禁用发送', () => {
    expect(sendButtonFor(run({ type: 'sent' }), false, false)).toEqual({ kind: 'stop' });
    expect(sendButtonFor(initialChatState, true, false)).toEqual({ kind: 'send', disabled: true });
  });
});

describe('条件变化检测（只做本地提示）', () => {
  it.each([
    ['不要海鲜', '排除海鲜'],
    ['我花生过敏', '排除食材'],
    ['20 刀以内', '预算'],
    ['改成外卖吧', '就餐方式'],
    ['换到 Kensington', '区域'],
  ])('%s → %s', (msg, hint) => {
    expect(detectConditionChange(msg)).toContain(hint);
  });
  it('普通口味描述不触发', () => {
    expect(detectConditionChange('想吃热的汤面，不要太辣')).toBeNull();
  });
});
