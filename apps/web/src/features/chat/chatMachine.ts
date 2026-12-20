import type { RecommendationResult } from '@/api/types';
import type { MascotState } from '@/features/persona/agents';

/**
 * 聊天状态机：把 SSE 事件与 HTTP 错误码映射到规范 §6.1 的状态。
 * 纯函数，便于逐条测试；组件只负责发请求和渲染。
 */
export type ChatPhase =
  | 'idle'
  | 'thinking'
  | 'speaking'
  | 'result'
  | 'confirm'
  | 'noCandidates'
  | 'strict'
  | 'cancelled'
  | 'dataChanged'
  | 'authRequired'
  | 'verify'
  | 'challengeFailed'
  | 'tooLong'
  | 'rateLimited'
  | 'concurrency'
  | 'quota'
  | 'busy'
  | 'error'
  /** 流断了、已拿到 requestId：只用 GET 查原请求（不重发） */
  | 'recovering'
  /** 查了一阵还没终态：给“再查一次 / 停止它” */
  | 'pending';

export interface ChatState {
  phase: ChatPhase;
  /** 本轮发出的消息（显示在“我”的气泡里；重试也用它） */
  message: string | null;
  requestId: string | null;
  delta: string;
  result: RecommendationResult | null;
  /** 原始错误码（“其他错误”文案按它选） */
  errorCode: string | null;
  retryable: boolean;
  /** 发送按钮禁用到这个时间点（毫秒时间戳） */
  blockedUntil: number | null;
  /** 禁用的原因：限流（显示秒数）或额度用完（显示重置时刻） */
  blockKind: 'rate' | 'quota' | null;
  /** 额度用完且查不到重置时间：保持禁用，不伪造时间（P2-1） */
  quotaBlocked: boolean;
  /** 并发限制后，用量接口确认之前的请求已经结束（P1-09） */
  concurrencyCleared: boolean;
  /** 待确认条件的消息（条件变更待确认） */
  pendingMessage: string | null;
  /** 条件变更提示里列出的关键词 */
  confirmHint: string | null;
  /** 本轮属于哪个会话；路由切到别的会话时据此复位（P1-08） */
  convId: string | null;
}

export const initialChatState: ChatState = {
  phase: 'idle',
  message: null,
  requestId: null,
  delta: '',
  result: null,
  errorCode: null,
  retryable: false,
  blockedUntil: null,
  blockKind: null,
  quotaBlocked: false,
  concurrencyCleared: false,
  pendingMessage: null,
  confirmHint: null,
  convId: null,
};

export type ChatAction =
  | { type: 'reset' }
  | { type: 'sent'; convId: string | null; message: string }
  | { type: 'bound'; convId: string }
  | { type: 'status'; requestId: string }
  | { type: 'delta'; text: string }
  | { type: 'result'; result: RecommendationResult }
  | { type: 'streamError'; code: string }
  | {
      type: 'httpError';
      code: string;
      retryable: boolean;
      retryAfter: number | null;
      now: number;
      resetAt?: string | null;
    }
  | { type: 'cancelled' }
  | { type: 'recovering'; requestId: string }
  | { type: 'pending'; requestId: string }
  | { type: 'needConfirm'; message: string; hint: string }
  | { type: 'confirmDismissed' }
  | { type: 'needVerify' }
  | { type: 'tooLong' }
  | { type: 'authRequired' }
  | { type: 'unblock' }
  | { type: 'concurrencyCleared' };

/** 在事件处理里构造 httpError 动作（取当前时间用于倒计时） */
export function httpErrorAction(
  code: string,
  retryable: boolean,
  retryAfter: number | null,
  resetAt: string | null = null,
): ChatAction {
  return { type: 'httpError', code, retryable, retryAfter, now: Date.now(), resetAt };
}

/** HTTP / SSE 错误码 → 状态 */
export function phaseForCode(code: string): ChatPhase {
  switch (code) {
    case 'AUTH_REQUIRED':
      return 'authRequired';
    case 'DATA_CHANGED':
      return 'dataChanged';
    case 'BOT_VERIFICATION_FAILED':
      return 'challengeFailed';
    case 'VALIDATION_ERROR':
    case 'REQUEST_TOO_LARGE':
      return 'tooLong';
    case 'USER_RATE_LIMITED':
      return 'rateLimited';
    case 'USER_CONCURRENCY_LIMITED':
      return 'concurrency';
    case 'USER_DAILY_QUOTA_EXCEEDED':
      return 'quota';
    case 'AI_CAPACITY_EXHAUSTED':
    case 'AI_TEMPORARILY_UNAVAILABLE':
      return 'busy';
    case 'CANCELLED':
      return 'cancelled';
    default:
      return 'error';
  }
}

/** 有请求在途（发送按钮变成“停止”） */
export const inFlight = (p: ChatPhase) =>
  p === 'thinking' || p === 'speaking' || p === 'recovering';

/** 发送后、新一轮开始前要沿用的限制：限流倒计时与额度用完不因为换了一条消息就解除 */
function carryLimits(
  state: ChatState,
): Pick<ChatState, 'blockedUntil' | 'blockKind' | 'quotaBlocked'> {
  return {
    blockedUntil: state.blockedUntil,
    blockKind: state.blockKind,
    quotaBlocked: state.quotaBlocked,
  };
}

export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case 'reset':
      return { ...initialChatState, ...carryLimits(state) };
    case 'sent':
      return {
        ...initialChatState,
        ...carryLimits(state),
        phase: 'thinking',
        convId: action.convId,
        message: action.message,
      };
    case 'bound':
      return { ...state, convId: action.convId };
    case 'status':
      return { ...state, requestId: action.requestId };
    case 'delta':
      if (!inFlight(state.phase)) return state;
      return { ...state, phase: 'speaking', delta: state.delta + action.text };
    case 'result': {
      const r = action.result;
      if (r.emptyReason === 'STRICT_NO_VERIFIED_DATA')
        return { ...state, phase: 'strict', result: r };
      if (r.emptyReason) return { ...state, phase: 'noCandidates', result: r };
      return { ...state, phase: 'result', result: r };
    }
    case 'streamError':
      // 流内错误：请求已准入并失败。重试是新的一次收费请求，由用户点击
      return {
        ...state,
        phase: phaseForCode(action.code),
        errorCode: action.code,
        retryable: !['USER_DAILY_QUOTA_EXCEEDED', 'USER_CONCURRENCY_LIMITED'].includes(action.code),
      };
    case 'httpError': {
      const phase = phaseForCode(action.code);
      let blockedUntil: number | null = state.blockedUntil;
      let blockKind = state.blockKind;
      let quotaBlocked = state.quotaBlocked;
      if (phase === 'rateLimited') {
        blockedUntil = action.now + (action.retryAfter ?? 60) * 1000;
        blockKind = 'rate';
      } else if (phase === 'quota') {
        blockKind = 'quota';
        const reset = action.resetAt ? Date.parse(action.resetAt) : NaN;
        blockedUntil = Number.isFinite(reset)
          ? reset
          : action.retryAfter != null
            ? action.now + action.retryAfter * 1000
            : null;
        quotaBlocked = blockedUntil == null;
      }
      return {
        ...state,
        phase,
        errorCode: action.code,
        retryable: action.retryable,
        blockedUntil,
        blockKind,
        quotaBlocked,
        concurrencyCleared: false,
      };
    }
    case 'cancelled':
      return { ...state, phase: 'cancelled' };
    case 'recovering':
      return { ...state, phase: 'recovering', requestId: action.requestId };
    case 'pending':
      return { ...state, phase: 'pending', requestId: action.requestId };
    case 'needConfirm':
      return {
        ...initialChatState,
        ...carryLimits(state),
        phase: 'confirm',
        pendingMessage: action.message,
        confirmHint: action.hint,
        convId: state.convId,
      };
    case 'confirmDismissed':
      return { ...state, phase: 'idle', pendingMessage: null, confirmHint: null };
    case 'needVerify':
      return { ...initialChatState, ...carryLimits(state), phase: 'verify', convId: state.convId };
    case 'tooLong':
      return {
        ...initialChatState,
        ...carryLimits(state),
        phase: 'tooLong',
        errorCode: 'VALIDATION_ERROR',
        convId: state.convId,
      };
    case 'authRequired':
      return { ...initialChatState, phase: 'authRequired', errorCode: 'AUTH_REQUIRED' };
    case 'unblock':
      return { ...state, blockedUntil: null, blockKind: null };
    case 'concurrencyCleared':
      return state.phase === 'concurrency' ? { ...state, concurrencyCleared: true } : state;
    default:
      return state;
  }
}

/**
 * 统一的发送资格（P1-09）：输入框、Enter、历史卡、错误卡上的重试都先过这一关。
 * 有请求在途、待查状态、并发未解除、限流或额度倒计时中都不能发。
 */
export function sendBlockedNow(state: ChatState): boolean {
  return sendBlocked(state, Date.now());
}

export function sendBlocked(state: ChatState, now: number): boolean {
  if (inFlight(state.phase) || state.phase === 'pending') return true;
  if (state.phase === 'concurrency' && !state.concurrencyCleared) return true;
  if (state.quotaBlocked) return true;
  return state.blockedUntil != null && state.blockedUntil > now;
}

/** 规范 §6.1 “立绘状态”列 */
export function mascotStateFor(phase: ChatPhase): MascotState {
  switch (phase) {
    case 'thinking':
    case 'recovering':
    case 'pending':
    case 'concurrency':
      return 'thinking';
    case 'speaking':
      return 'speaking';
    case 'dataChanged':
    case 'challengeFailed':
    case 'rateLimited':
    case 'quota':
    case 'busy':
    case 'error':
      return 'error';
    default:
      return 'idle';
  }
}

/** 规范 §6.1 “状态行”列对应的文案 key */
export function statusLineKey(phase: ChatPhase): string {
  const map: Record<ChatPhase, string> = {
    idle: 'idle',
    thinking: 'thinking',
    speaking: 'speaking',
    result: 'result',
    confirm: 'confirm',
    noCandidates: 'noCandidates',
    strict: 'strict',
    cancelled: 'cancelled',
    dataChanged: 'dataChanged',
    authRequired: 'authRequired',
    verify: 'verify',
    challengeFailed: 'challengeFailed',
    tooLong: 'tooLong',
    rateLimited: 'rateLimited',
    concurrency: 'concurrency',
    quota: 'quota',
    busy: 'busy',
    error: 'error',
    recovering: 'recovering',
    pending: 'pending',
  };
  return `chat.line.${map[phase]}`;
}

export type SendButton =
  | { kind: 'send'; disabled: boolean }
  | { kind: 'stop' }
  | { kind: 'waiting' }
  | { kind: 'loginFirst' }
  | { kind: 'countdown'; until: number }
  | { kind: 'until'; until: number }
  /** 额度用完且不知道重置时间：只写“今日额度已用完”，不显示伪造的时间 */
  | { kind: 'quotaBlocked' };

/** 规范 §6.1 “发送按钮”列。blocked：倒计时是否还没走完 */
export function sendButtonFor(state: ChatState, tooLong: boolean, blocked: boolean): SendButton {
  if (inFlight(state.phase)) return { kind: 'stop' };
  if (state.phase === 'pending') return { kind: 'waiting' };
  if (state.phase === 'concurrency' && !state.concurrencyCleared) return { kind: 'waiting' };
  if (state.phase === 'authRequired') return { kind: 'loginFirst' };
  if (state.quotaBlocked) return { kind: 'quotaBlocked' };
  if (state.blockedUntil && blocked) {
    return state.blockKind === 'quota'
      ? { kind: 'until', until: state.blockedUntil }
      : { kind: 'countdown', until: state.blockedUntil };
  }
  return { kind: 'send', disabled: tooLong };
}

/** 错误卡是否显示“重试”：retryable=false 时不显示（§6.1） */
export function showRetry(state: ChatState): boolean {
  if (state.phase === 'quota' || state.phase === 'concurrency') return false;
  return state.retryable;
}

/**
 * 前端检测自然语言里的条件变化（§5.5）：只做本地关键词提示，不额外调用付费接口。
 * 返回命中的提示词，没有命中时返回 null。
 */
const CONDITION_PATTERNS: { re: RegExp; hint: string }[] = [
  { re: /不(要|吃|想吃)(海鲜|鱼|虾|蟹|贝)|海鲜过敏|seafood/i, hint: '排除海鲜' },
  { re: /不(要|吃|能吃)(花生|坚果|芝麻|鸡蛋|蛋|奶|牛奶|麸质|小麦|大豆)|过敏/, hint: '排除食材' },
  { re: /不(要|吃)(猪肉|牛肉|鸡肉|羊肉)|清真|halal/i, hint: '排除肉类' },
  { re: /(预算|以内|以下|不超过|便宜点|\$\s*\d+|aud\s*\d+|\d+\s*(块|刀|澳元))/i, hint: '预算' },
  { re: /(改成|换成|要)?(外卖|送餐|配送|堂食|到店)/, hint: '就餐方式' },
  { re: /(kensington|kingsford|randwick|换个区|别的区)/i, hint: '区域' },
];

export function detectConditionChange(message: string): string | null {
  const hits = CONDITION_PATTERNS.filter((p) => p.re.test(message)).map((p) => p.hint);
  return hits.length > 0 ? Array.from(new Set(hits)).join('、') : null;
}
