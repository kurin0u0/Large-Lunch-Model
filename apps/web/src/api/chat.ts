import { config } from '@/lib/env';
import { ApiError, NETWORK_ERROR, toApiError } from './errors';
import { get, post } from './http';
import { createSseParser, type StreamEnvelope } from './sse';
import type {
  ChatConditions,
  Conversation,
  ConversationDetail,
  RecommendationResult,
  RequestStatus,
} from './types';

export const conversationApi = {
  list: () => get<Conversation[]>('/conversations', { limit: 20 }),
  create: (title: string) => post<Conversation>('/conversations', { title }),
  detail: (id: string) => get<ConversationDetail>(`/conversations/${encodeURIComponent(id)}`),
  /** 只读查询原请求状态（GET，不收费，可以反复调用） */
  status: (requestId: string, signal?: AbortSignal) =>
    get<RequestStatus>(`/recommendations/${encodeURIComponent(requestId)}`, undefined, {
      signal,
    }),
  cancel: (requestId: string) =>
    post<RequestStatus>(`/recommendations/${encodeURIComponent(requestId)}/cancel`),
};

/** Java 推荐请求的终态（AdmissionLedger）：ADMITTED / RUNNING 之后只会落到这三个之一 */
export function isTerminalState(state: string | null | undefined): boolean {
  return state === 'COMPLETED' || state === 'FAILED' || state === 'CANCELLED';
}

/**
 * 把用户确认过的条件转成 Java 的 filters（catalog-api：多选逗号分隔）。
 * 空值一律不传：Java 对空白值和逗号间的空项返回 400。maxPrice、portion 由后端按 budget 补。
 */
export function toFilters(c: ChatConditions): Record<string, string> {
  const f: Record<string, string> = { mode: c.mode };
  if (c.area) f.area = c.area;
  if (c.allergens.length > 0) f.allergens = c.allergens.join(',');
  if (c.excludeProteins.length > 0) f.excludeProteins = c.excludeProteins.join(',');
  if (c.allergenMode === 'STRICT') f.allergenMode = 'STRICT';
  return f;
}

export type StreamEvent =
  | { type: 'status'; requestId: string; state: string; replay: boolean }
  | { type: 'delta'; requestId: string; text: string }
  | { type: 'result'; requestId: string; result: RecommendationResult }
  | { type: 'error'; requestId: string; code: string }
  | { type: 'done'; requestId: string; state: string };

export interface StreamRequest {
  conversationId: string;
  expectedConversationVersion: number;
  message: string;
  conditions: ChatConditions;
  turnstileToken: string;
  idempotencyKey: string;
  /** 发起时核对过身份的 Access Token；不在这里读全局 store，避免换号后用新账号发出（P0-02） */
  accessToken: string;
  signal?: AbortSignal;
}

/**
 * 一条流的结局。200 SSE 表示 Java 已经准入（admission 之后才建流），可能已计额度，
 * 所以只要拿到 requestId，任何不完整的结局都只能用 GET 查原请求，不能重发 POST。
 */
export interface StreamOutcome {
  requestId: string | null;
  /** 最后一次 status / done 里的状态 */
  state: string | null;
  replay: boolean;
  result: RecommendationResult | null;
  errorCode: string | null;
  /** 收到了 done 事件 */
  done: boolean;
  /** 读流异常、提前 EOF、envelope 不合法或顺序异常 */
  broken: boolean;
}

function toEvent(name: string, env: StreamEnvelope<Record<string, unknown>>): StreamEvent | null {
  const d = env.data ?? {};
  const requestId = env.request_id;
  switch (name) {
    case 'status':
      return { type: 'status', requestId, state: String(d.state ?? ''), replay: d.replay === true };
    case 'delta':
      return { type: 'delta', requestId, text: typeof d.text === 'string' ? d.text : '' };
    case 'result':
      return { type: 'result', requestId, result: d as unknown as RecommendationResult };
    case 'error':
      return { type: 'error', requestId, code: String(d.code ?? 'INTERNAL_ERROR') };
    case 'done':
      return { type: 'done', requestId, state: String(d.state ?? '') };
    default:
      return null;
  }
}

function parseEnvelope(raw: string): StreamEnvelope<Record<string, unknown>> | null {
  try {
    const v = JSON.parse(raw) as Partial<StreamEnvelope<Record<string, unknown>>>;
    if (typeof v.request_id !== 'string' || !v.request_id) return null;
    if (typeof v.seq !== 'number' || !Number.isFinite(v.seq)) return null;
    if (v.data != null && typeof v.data !== 'object') return null;
    return v as StreamEnvelope<Record<string, unknown>>;
  } catch {
    return null;
  }
}

/**
 * 发起一轮推荐（POST /recommendations/stream）。
 * - 建流前的错误（Java prepare / admission 失败，普通 JSON）抛 ApiError，此时没有准入；
 * - 连不上服务器抛 NETWORK_ERROR：不知道是否已准入，调用方用同一个幂等键让用户手动重试；
 * - 建流后无论正常结束还是中断都返回 StreamOutcome，不抛错（中止除外）。
 * 本函数只发一次请求：不刷新重放、不自动重试（收费请求必须由用户再次点击）。
 */
export async function streamRecommendation(
  req: StreamRequest,
  onEvent: (e: StreamEvent) => void,
): Promise<StreamOutcome> {
  const body = {
    conversationId: req.conversationId,
    expectedConversationVersion: req.expectedConversationVersion,
    message: req.message,
    budget: { amount: req.conditions.budget, currency: 'AUD', scope: 'MENU_SUBTOTAL' },
    filters: toFilters(req.conditions),
    turnstileToken: req.turnstileToken,
  };
  let res: Response;
  try {
    res = await fetch(new URL(`${config.apiBase}/recommendations/stream`, window.location.href), {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
        'Idempotency-Key': req.idempotencyKey,
        Authorization: `Bearer ${req.accessToken}`,
      },
      body: JSON.stringify(body),
      signal: req.signal,
    });
  } catch (e) {
    if (req.signal?.aborted) throw e;
    throw new ApiError({ code: NETWORK_ERROR, status: 0, retryable: true });
  }
  if (!res.ok) {
    let payload: unknown = null;
    try {
      payload = await res.json();
    } catch {
      /* 无正文 */
    }
    throw toApiError(res.status, payload, res.headers.get('Retry-After'));
  }

  const out: StreamOutcome = {
    requestId: null,
    state: null,
    replay: false,
    result: null,
    errorCode: null,
    done: false,
    broken: false,
  };
  if (!res.body) return { ...out, broken: true };

  let lastSeq = -Infinity;
  const parser = createSseParser((m) => {
    if (out.broken || out.done) return;
    const env = parseEnvelope(m.data);
    // envelope 必须属于同一个请求且 seq 递增；不合法就停止相信这条流，改查原请求（P2-05）
    if (!env || (out.requestId && env.request_id !== out.requestId) || env.seq <= lastSeq) {
      out.broken = true;
      return;
    }
    lastSeq = env.seq;
    const e = toEvent(m.event, env);
    if (!e) return;
    out.requestId ??= e.requestId;
    switch (e.type) {
      case 'status':
        out.state = e.state;
        out.replay = e.replay;
        break;
      case 'result':
        out.result = e.result;
        break;
      case 'error':
        out.errorCode = e.code;
        break;
      case 'done':
        out.state = e.state;
        out.done = true;
        break;
      default:
        break;
    }
    onEvent(e);
  });

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  // 中止时主动取消读流：连接随之关闭，Java 据此取消请求；不依赖运行环境把 abort 传到响应体
  const onAbort = () => void reader.cancel().catch(() => {});
  req.signal?.addEventListener('abort', onAbort, { once: true });
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      parser.push(value);
      if (out.broken) {
        void reader.cancel().catch(() => {});
        break;
      }
    }
    parser.end();
  } catch (e) {
    if (req.signal?.aborted) throw e;
    out.broken = true;
  } finally {
    req.signal?.removeEventListener('abort', onAbort);
  }
  if (req.signal?.aborted) throw new DOMException('Aborted', 'AbortError');
  if (!out.done) out.broken = true;
  return out;
}

/** 断流后查原请求的节奏；测试里可以调小 */
export const recoveryTiming = { intervalMs: 1500, timeoutMs: 60_000, checkAgainTimeoutMs: 15_000 };

export interface PollOptions {
  signal?: AbortSignal;
  intervalMs?: number;
  timeoutMs?: number;
  /** 测试注入 */
  sleep?: (ms: number, signal?: AbortSignal) => Promise<void>;
  now?: () => number;
}

function abortableSleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('Aborted', 'AbortError'));
      return;
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      clearTimeout(timer);
      reject(new DOMException('Aborted', 'AbortError'));
    };
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

/**
 * 断流后只用 GET 轮询原请求，直到终态或超时（recommendation-api §断线恢复）。
 * 超时返回最后一次拿到的状态（可能仍是 RUNNING）；一次都没拿到返回 null。
 * 404（请求不属于当前账号或已被清理）直接抛出。
 */
export async function pollStatus(
  requestId: string,
  opts: PollOptions = {},
): Promise<RequestStatus | null> {
  const interval = opts.intervalMs ?? recoveryTiming.intervalMs;
  const timeout = opts.timeoutMs ?? recoveryTiming.timeoutMs;
  const sleep = opts.sleep ?? abortableSleep;
  const now = opts.now ?? Date.now;
  const deadline = now() + timeout;
  let last: RequestStatus | null = null;
  for (;;) {
    try {
      last = await conversationApi.status(requestId, opts.signal);
      if (isTerminalState(last.state)) return last;
    } catch (e) {
      if (opts.signal?.aborted) throw e;
      if (e instanceof ApiError && e.status !== 0 && !e.retryable) throw e;
    }
    if (now() + interval > deadline) return last;
    await sleep(interval, opts.signal);
  }
}
