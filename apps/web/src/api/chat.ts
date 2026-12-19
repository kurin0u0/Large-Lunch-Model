import { config } from '@/lib/env';
import { useSession } from '@/stores/session';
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
  status: (requestId: string) =>
    get<RequestStatus>(`/recommendations/${encodeURIComponent(requestId)}`),
  cancel: (requestId: string) =>
    post<RequestStatus>(`/recommendations/${encodeURIComponent(requestId)}/cancel`),
};

/** 把用户确认过的条件转成 Java 的 filters（catalog-api：多选逗号分隔） */
export function toFilters(c: ChatConditions): Record<string, string> {
  const f: Record<string, string> = { mode: c.mode };
  if (c.area) f.area = c.area;
  if (c.allergens.length > 0) f.allergens = c.allergens.join(',');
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
  signal?: AbortSignal;
}

function toEvent(name: string, raw: string): StreamEvent | null {
  let env: StreamEnvelope<Record<string, unknown>>;
  try {
    env = JSON.parse(raw) as StreamEnvelope<Record<string, unknown>>;
  } catch {
    return null;
  }
  const d = env.data ?? {};
  const requestId = env.request_id;
  switch (name) {
    case 'status':
      return { type: 'status', requestId, state: String(d.state ?? ''), replay: d.replay === true };
    case 'delta':
      return { type: 'delta', requestId, text: String(d.text ?? '') };
    case 'result':
      return { type: 'result', requestId, result: d as RecommendationResult };
    case 'error':
      return { type: 'error', requestId, code: String(d.code ?? 'INTERNAL_ERROR') };
    case 'done':
      return { type: 'done', requestId, state: String(d.state ?? '') };
    default:
      return null;
  }
}

/**
 * 发起一轮推荐。建立流之前的错误抛 ApiError（如 429、503、409）；之后按事件回调。
 * 本函数只发一次请求：不刷新重放、不自动重试（收费请求必须由用户再次点击）。
 */
export async function streamRecommendation(
  req: StreamRequest,
  onEvent: (e: StreamEvent) => void,
): Promise<void> {
  const token = useSession.getState().accessToken;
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
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(body),
      signal: req.signal,
    });
  } catch (e) {
    if ((e as Error)?.name === 'AbortError') throw e;
    throw new ApiError({ code: NETWORK_ERROR, status: 0, retryable: true });
  }
  if (!res.ok || !res.body) {
    let payload: unknown = null;
    try {
      payload = await res.json();
    } catch {
      /* 无正文 */
    }
    throw toApiError(res.status, payload, res.headers.get('Retry-After'));
  }
  const parser = createSseParser((m) => {
    const e = toEvent(m.event, m.data);
    if (e) onEvent(e);
  });
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    parser.push(value);
  }
  parser.end();
}
