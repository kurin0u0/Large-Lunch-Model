import { delay, http, HttpResponse } from 'msw';
import type { ItemVO, Page, RestaurantVO } from '@/api/types';
import { allOffers, restaurantsSeed, taxonomy } from './data';
import { getScenario } from './scenario';
import { mockDb } from './db';

/**
 * MSW 处理器：按 Java business-api 的契约（ApiResult 包装、错误码、SSE 事件）模拟 /api/v1。
 * 规则尽量贴近 catalog-api / recommendation-api / auth-api 文档，供开发、组件测试和 E2E 共用。
 */
const API = '/api/v1';

function ok<T>(data: T, init?: ResponseInit) {
  return HttpResponse.json(
    {
      code: 'OK',
      biz_code: '00000',
      message: 'OK',
      data,
      retryable: false,
      timestamp: new Date().toISOString(),
    },
    init,
  );
}

function fail(
  status: number,
  code: string,
  opts: { retryable?: boolean; retryAfter?: number; data?: unknown } = {},
) {
  const headers: Record<string, string> = {};
  if (opts.retryAfter != null) headers['Retry-After'] = String(opts.retryAfter);
  return HttpResponse.json(
    {
      code,
      message: code,
      data: opts.data ?? null,
      retryable: opts.retryable ?? false,
      timestamp: new Date().toISOString(),
    },
    { status, headers },
  );
}

/* ---------------- 目录 ---------------- */

const PAGE = 3;
const EXCLUDE_IN_NORMAL = new Set(['PRESENT', 'LIKELY_PRESENT', 'CONFIRMED_PRESENT']);

function filterOffers(
  sp: URLSearchParams,
  base: ItemVO[] = allOffers(),
): { items: ItemVO[]; strictEmpty: boolean } {
  const mode = sp.get('mode') ?? 'DINE_IN';
  const q = (sp.get('q') ?? '').toLowerCase();
  const max = sp.get('maxPrice');
  const allergens = (sp.get('allergens') ?? '').split(',').filter(Boolean);
  const strict = sp.get('allergenMode') === 'STRICT';
  const rest = new Map(restaurantsSeed.map((r) => [r.profile.restaurantId, r]));
  const areas = (sp.get('area') ?? '').split(',').filter(Boolean);
  const cuisines = (sp.get('cuisine') ?? '').split(',').filter(Boolean);
  const venueTypes = (sp.get('venueType') ?? '').split(',').filter(Boolean);
  const openOnly = sp.get('openOnly') === 'true';

  const ordinary: ItemVO[] = [];
  const strictItems: ItemVO[] = [];
  for (const o of base) {
    if (o.mode !== mode || o.priceCondition === 'ADDON_SIDE') continue;
    const r = rest.get(o.restaurantId);
    if (!r) continue;
    if (areas.length && !areas.includes(r.profile.area ?? '')) continue;
    if (cuisines.length && !cuisines.includes(r.profile.cuisine ?? '')) continue;
    if (venueTypes.length && !venueTypes.includes(r.profile.venueType ?? '')) continue;
    if (openOnly && r.openingStatus !== 'OPEN') continue;
    if (
      q &&
      ![o.dishName, o.nameZh ?? '', o.variantLabel ?? '', o.restaurantName].some((s) =>
        s.toLowerCase().includes(q),
      )
    )
      continue;
    if (max) {
      if (o.priceStatus !== 'KNOWN' || !['STANDARD', 'GUEST'].includes(o.priceCondition)) continue;
      if (Number(o.price?.amount) > Number(max)) continue;
    }
    const warnings = [...o.warnings];
    let excluded = false;
    let verifiedAll = true;
    for (const a of allergens) {
      const v = o.facets[`allergen_${a}`] ?? 'UNKNOWN';
      if (EXCLUDE_IN_NORMAL.has(v)) excluded = true;
      if (v === 'UNKNOWN') warnings.push(`ALLERGEN_UNKNOWN:${a}`);
      if (!(v === 'CONFIRMED_ABSENT' && (o.verifiedAttributes ?? []).includes(`allergen_${a}`)))
        verifiedAll = false;
    }
    if (excluded) continue;
    const item = { ...o, warnings };
    ordinary.push(item);
    if (verifiedAll) strictItems.push({ ...item, warnings: o.warnings });
  }
  if (strict && allergens.length)
    return { items: strictItems, strictEmpty: strictItems.length === 0 && ordinary.length > 0 };
  return { items: ordinary, strictEmpty: false };
}

function paginate<T>(items: T[], sp: URLSearchParams, key: (t: T) => string): Page<T> {
  const cursor = sp.get('cursor');
  let start = 0;
  if (cursor) {
    const [, last] = atob(cursor).split(':');
    const idx = items.findIndex((t) => key(t) === last);
    start = idx + 1;
  }
  const size = Math.min(Number(sp.get('limit') ?? 20) || 20, PAGE);
  const slice = items.slice(start, start + size);
  const lastItem = slice[slice.length - 1];
  const next = start + size < items.length && lastItem ? btoa(`1218:${key(lastItem)}:0`) : null;
  return { items: slice, cursor: next, total: items.length };
}

async function catalogGate(sp: URLSearchParams) {
  const s = getScenario().catalog;
  if (s === 'loading') {
    await delay('infinite');
  }
  if (s === 'error') return fail(503, 'SERVICE_UNAVAILABLE', { retryable: true });
  if (s === 'changed' && sp.get('cursor') && !mockDb.changedServed) {
    mockDb.changedServed = true;
    return fail(409, 'DATA_CHANGED');
  }
  return null;
}

function emptyFor(sp: URLSearchParams, strictEmpty: boolean, count: number) {
  const s = getScenario().catalog;
  if (s === 'nomatch') return 'NO_MATCH';
  if (s === 'strict') return 'STRICT_NO_VERIFIED_DATA';
  if (s === 'options') return 'REQUIRED_OPTIONS_UNKNOWN';
  if (strictEmpty) return 'STRICT_NO_VERIFIED_DATA';
  if (count === 0 && sp.get('maxPrice')) return 'NO_MATCH';
  return count === 0 ? 'NO_MATCH' : null;
}

function forcedEmpty() {
  return ['nomatch', 'strict', 'options'].includes(getScenario().catalog);
}

export const catalogHandlers = [
  http.get(`${API}/taxonomy`, async () => ok(taxonomy)),

  http.get(`${API}/restaurants`, async ({ request }) => {
    const sp = new URL(request.url).searchParams;
    const gate = await catalogGate(sp);
    if (gate) return gate;
    const { items, strictEmpty } = filterOffers(sp);
    const hasDishFilter = Boolean(sp.get('maxPrice') || sp.get('allergens') || sp.get('q'));
    const mode = sp.get('mode') ?? 'DINE_IN';
    let list: RestaurantVO[] = restaurantsSeed
      .filter((r) => {
        const areas = (sp.get('area') ?? '').split(',').filter(Boolean);
        const cuisines = (sp.get('cuisine') ?? '').split(',').filter(Boolean);
        const venueTypes = (sp.get('venueType') ?? '').split(',').filter(Boolean);
        if (areas.length && !areas.includes(r.profile.area ?? '')) return false;
        if (cuisines.length && !cuisines.includes(r.profile.cuisine ?? '')) return false;
        if (venueTypes.length && !venueTypes.includes(r.profile.venueType ?? '')) return false;
        if (sp.get('openOnly') === 'true' && r.openingStatus !== 'OPEN') return false;
        if (mode === 'DELIVERY' && r.profile.delivery === false) return false;
        return true;
      })
      .map((r) => {
        const matches = items.filter((i) => i.restaurantId === r.profile.restaurantId);
        const sample = [...matches].sort(
          (a, b) => Number(a.price?.amount ?? 999) - Number(b.price?.amount ?? 999),
        )[0];
        return { ...r, matchCount: matches.length, sample: sample ?? null };
      })
      .filter((r) => !hasDishFilter || (r.matchCount ?? 0) > 0);
    list = list.sort((a, b) => (a.distanceMeters ?? 1e9) - (b.distanceMeters ?? 1e9));
    if (forcedEmpty()) list = [];
    const page = paginate(list, sp, (r) => r.profile.restaurantId);
    return ok({
      ...page,
      emptyReason: page.items.length ? null : emptyFor(sp, strictEmpty, list.length),
    });
  }),

  http.get(`${API}/restaurants/:id`, async ({ params }) => {
    const s = getScenario().catalog;
    if (s === 'loading') await delay('infinite');
    if (s === 'notfound') return fail(404, 'NOT_FOUND');
    if (s === 'error') return fail(503, 'SERVICE_UNAVAILABLE', { retryable: true });
    const r = restaurantsSeed.find((x) => x.profile.restaurantId === params.id);
    if (!r) return fail(404, 'NOT_FOUND');
    if (s === 'notready') return ok({ ...r, overviewStatus: 'NOT_READY', overview: null });
    return ok(r);
  }),

  http.get(`${API}/restaurants/:id/menu`, async ({ request, params }) => {
    const sp = new URL(request.url).searchParams;
    const r = restaurantsSeed.find((x) => x.profile.restaurantId === params.id);
    if (!r) return fail(404, 'NOT_FOUND');
    const gate = await catalogGate(sp);
    if (gate) return gate;
    const { items, strictEmpty } = filterOffers(
      sp,
      allOffers().filter((o) => o.restaurantId === params.id),
    );
    const list = forcedEmpty() ? [] : items;
    return ok({
      items: list,
      cursor: null,
      total: list.length,
      emptyReason: list.length ? null : emptyFor(sp, strictEmpty, 0),
    });
  }),

  http.get(`${API}/menu-items/search`, async ({ request }) => {
    const sp = new URL(request.url).searchParams;
    const gate = await catalogGate(sp);
    if (gate) return gate;
    const { items, strictEmpty } = filterOffers(sp);
    const sorted = forcedEmpty()
      ? []
      : items
          .filter((i) => i.priceCondition !== 'ADDON_SIDE')
          .sort((a, b) => Number(a.price?.amount ?? 999) - Number(b.price?.amount ?? 999));
    const page = paginate(sorted, sp, (i) => i.priceId.replace(/[^\w-]/g, '_'));
    return ok({
      ...page,
      emptyReason: page.items.length ? null : emptyFor(sp, strictEmpty, sorted.length),
    });
  }),

  http.get(`${API}/menu-items/:id`, async ({ params }) => {
    const s = getScenario().catalog;
    if (s === 'loading') await delay('infinite');
    if (s === 'notfound') return fail(404, 'NOT_FOUND');
    if (s === 'error') return fail(503, 'SERVICE_UNAVAILABLE', { retryable: true });
    const items = allOffers().filter((o) => o.dishId === params.id);
    if (!items.length) return fail(404, 'NOT_FOUND');
    return ok({ items, cursor: null, total: items.length, emptyReason: null });
  }),
];

/* ---------------- 认证 ---------------- */

function authScenario() {
  return getScenario().auth;
}

function bearerUser(request: Request) {
  const h = request.headers.get('Authorization') ?? '';
  return mockDb.userForToken(h.replace(/^Bearer\s+/, ''));
}

export const authHandlers = [
  http.post(`${API}/auth/email-codes`, async ({ request }) => {
    const body = (await request.json()) as {
      email: string;
      purpose: string;
      turnstileToken?: string;
    };
    const s = authScenario();
    if (!body.turnstileToken) return fail(403, 'BOT_VERIFICATION_FAILED');
    if (s === 'authlimit') return fail(429, 'AUTH_RATE_LIMITED', { retryAfter: 58 });
    if (s === 'mailfail') return fail(503, 'EMAIL_DELIVERY_UNAVAILABLE', { retryable: true });
    if (s === 'botfail') return fail(403, 'BOT_VERIFICATION_FAILED');
    if (s === 'botunavailable')
      return fail(503, 'BOT_VERIFICATION_UNAVAILABLE', { retryable: true });
    mockDb.codes.set(`${body.purpose}:${body.email.trim().toLowerCase()}`, '123456');
    return ok(true);
  }),

  http.post(`${API}/auth/register`, async ({ request }) => {
    const body = (await request.json()) as { email: string; password: string; code: string };
    const s = authScenario();
    const email = body.email.trim().toLowerCase();
    if (s === 'badcode' || body.code !== (mockDb.codes.get(`REGISTER:${email}`) ?? '123456'))
      return fail(400, 'INVALID_VERIFICATION_CODE');
    if (s === 'expired') return fail(400, 'VERIFICATION_CODE_EXPIRED');
    if (s === 'registered' || mockDb.users.has(email)) return fail(409, 'EMAIL_ALREADY_REGISTERED');
    if (
      s === 'weak' ||
      !/[a-z]/i.test(body.password) ||
      !/\d/.test(body.password) ||
      body.password.length < 8
    )
      return fail(400, 'WEAK_PASSWORD');
    mockDb.users.set(email, { password: body.password, verified: true, id: mockDb.users.size + 1 });
    return ok(mockDb.issue(email));
  }),

  http.post(`${API}/auth/login`, async ({ request }) => {
    const body = (await request.json()) as {
      email: string;
      password: string;
      turnstileToken?: string;
    };
    const s = authScenario();
    const email = body.email.trim().toLowerCase();
    if (s === 'authlimit') return fail(429, 'AUTH_RATE_LIMITED', { retryAfter: 252 });
    if (s === 'botfail' && !body.turnstileToken) return fail(403, 'BOT_VERIFICATION_FAILED');
    if (s === 'botunavailable')
      return fail(503, 'BOT_VERIFICATION_UNAVAILABLE', { retryable: true });
    const u = mockDb.users.get(email);
    if (s === 'creds' || !u || u.password !== body.password)
      return fail(401, 'INVALID_CREDENTIALS');
    return ok(mockDb.issue(email));
  }),

  http.post(`${API}/auth/refresh`, async () => {
    if (authScenario() === 'refreshretry' && !mockDb.refreshRetried) {
      mockDb.refreshRetried = true;
      return fail(401, 'REFRESH_RETRY');
    }
    const email = mockDb.cookieEmail();
    if (!email) return fail(401, 'AUTH_REQUIRED');
    return ok(mockDb.issue(email));
  }),

  http.post(`${API}/auth/logout`, async () => {
    mockDb.logout();
    return ok(true);
  }),

  http.post(`${API}/auth/password/reset`, async ({ request }) => {
    const body = (await request.json()) as { email: string; password: string; code: string };
    const s = authScenario();
    if (s === 'badcode' || body.code !== '123456') return fail(400, 'INVALID_VERIFICATION_CODE');
    if (s === 'expired') return fail(400, 'VERIFICATION_CODE_EXPIRED');
    if (s === 'weak' || body.password.length < 8) return fail(400, 'WEAK_PASSWORD');
    const email = body.email.trim().toLowerCase();
    const u = mockDb.users.get(email);
    if (u) u.password = body.password;
    mockDb.logout();
    return ok(true);
  }),

  http.post(`${API}/auth/email/verify`, async ({ request }) => {
    const user = bearerUser(request);
    if (!user) return fail(401, 'AUTH_REQUIRED');
    const body = (await request.json()) as { code: string };
    if (body.code !== '123456') return fail(400, 'INVALID_VERIFICATION_CODE');
    user.verified = true;
    return ok(true);
  }),

  http.get(`${API}/me`, ({ request }) => {
    const email = mockDb.emailForToken(request.headers.get('Authorization'));
    if (!email) return fail(401, 'AUTH_REQUIRED');
    return ok(mockDb.profile(email));
  }),

  http.get(`${API}/me/ai-usage`, ({ request }) => {
    const email = mockDb.emailForToken(request.headers.get('Authorization'));
    if (!email) return fail(401, 'AUTH_REQUIRED');
    return ok(mockDb.usage());
  }),
];

/* ---------------- 会话与推荐 ---------------- */

function sse(
  events: { event: string; data: unknown; wait?: number }[],
  hang = false,
  id = `req-${Math.random().toString(36).slice(2, 10)}`,
) {
  const enc = new TextEncoder();
  let seq = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let cancelled = false;
  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      controller.enqueue(enc.encode(': heartbeat\n\n'));
      for (const e of events) {
        if (e.wait) await new Promise<void>((r) => (timer = setTimeout(r, e.wait)));
        if (cancelled) return;
        seq += 1;
        controller.enqueue(
          enc.encode(
            `event: ${e.event}\ndata: ${JSON.stringify({ request_id: id, seq, data: e.data })}\n\n`,
          ),
        );
      }
      if (!hang) controller.close();
    },
    cancel() {
      cancelled = true;
      if (timer) clearTimeout(timer);
    },
  });
  return new HttpResponse(stream, {
    headers: { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-store' },
  });
}

export const STREAM_STEP_MS = 30;

export const chatHandlers = [
  http.get(`${API}/conversations`, ({ request }) => {
    if (!bearerUser(request)) return fail(401, 'AUTH_REQUIRED');
    return ok(mockDb.conversations.map((c) => c.conversation));
  }),

  http.post(`${API}/conversations`, async ({ request }) => {
    if (!bearerUser(request)) return fail(401, 'AUTH_REQUIRED');
    const body = (await request.json()) as { title?: string };
    return ok(mockDb.createConversation(body.title ?? '今天午餐'));
  }),

  http.get(`${API}/conversations/:id`, ({ request, params }) => {
    if (!bearerUser(request)) return fail(401, 'AUTH_REQUIRED');
    const c = mockDb.conversations.find((x) => x.conversation.id === params.id);
    if (!c) return fail(404, 'NOT_FOUND');
    return ok(c);
  }),

  http.get(`${API}/recommendations/:id`, ({ request, params }) => {
    if (!bearerUser(request)) return fail(401, 'AUTH_REQUIRED');
    return ok({
      requestId: params.id,
      state: 'COMPLETED',
      conversationVersion: 1,
      errorCode: null,
    });
  }),

  http.post(`${API}/recommendations/:id/cancel`, ({ request, params }) => {
    if (!bearerUser(request)) return fail(401, 'AUTH_REQUIRED');
    mockDb.active = 0;
    return ok({ requestId: params.id, state: 'CANCELLED' });
  }),

  http.post(`${API}/recommendations/stream`, async ({ request }) => {
    const user = bearerUser(request);
    if (!user) return fail(401, 'AUTH_REQUIRED');
    const body = (await request.json()) as {
      conversationId: string;
      message: string;
      filters: Record<string, string>;
      budget: { amount: string };
      turnstileToken?: string;
    };
    const s = getScenario().chat;
    const codePoints = Array.from(body.message).length;
    if (s === 'toolong' || codePoints > 2000) return fail(400, 'VALIDATION_ERROR');
    if (s === 'toolarge') return fail(413, 'REQUEST_TOO_LARGE');
    if (!body.turnstileToken || s === 'challenge') return fail(403, 'BOT_VERIFICATION_FAILED');
    if (s === 'botunavailable')
      return fail(503, 'BOT_VERIFICATION_UNAVAILABLE', { retryable: true });
    if (s === 'emailverify' || !user.verified) return fail(403, 'EMAIL_VERIFICATION_REQUIRED');
    if (s === 'disabled') return fail(403, 'ACCOUNT_DISABLED');
    if (s === 'revoked') return fail(401, 'SESSION_REVOKED');
    if (s === 'ratelimit') return fail(429, 'USER_RATE_LIMITED', { retryAfter: 60 });
    if (s === 'concurrency') return fail(429, 'USER_CONCURRENCY_LIMITED');
    if (s === 'quota') {
      return fail(429, 'USER_DAILY_QUOTA_EXCEEDED', { retryAfter: mockDb.secondsToUtcMidnight() });
    }
    if (s === 'busy') return fail(503, 'AI_CAPACITY_EXHAUSTED', { retryable: true });
    if (s === 'unavailable') return fail(503, 'AI_TEMPORARILY_UNAVAILABLE', { retryable: true });
    if (s === 'convbusy') return fail(409, 'CONVERSATION_BUSY');
    if (s === 'idempotency') return fail(409, 'IDEMPOTENCY_CONFLICT');

    const rid = mockDb.recordRequest(body.conversationId, body.message);
    const mode = body.filters.mode ?? 'DINE_IN';
    const allergens = (body.filters.allergens ?? '').split(',').filter(Boolean);

    if (s === 'empty') {
      return sse(
        [
          { event: 'status', data: { state: 'COMPLETED' } },
          { event: 'result', data: { items: [], emptyReason: 'NO_CANDIDATES' } },
          { event: 'done', data: { state: 'COMPLETED' } },
        ],
        false,
        rid,
      );
    }
    if (
      s === 'strict' ||
      (body.filters.allergenMode === 'STRICT' && allergens.length > 0 && s === 'result')
    ) {
      if (s === 'strict') {
        return sse(
          [
            { event: 'status', data: { state: 'COMPLETED' } },
            { event: 'result', data: { items: [], emptyReason: 'STRICT_NO_VERIFIED_DATA' } },
            { event: 'done', data: { state: 'COMPLETED' } },
          ],
          false,
          rid,
        );
      }
    }
    if (s === 'thinking') return sse([{ event: 'status', data: { state: 'ADMITTED' } }], true, rid);
    if (s === 'speaking')
      return sse(
        [
          { event: 'status', data: { state: 'ADMITTED' } },
          { event: 'delta', data: { text: '我先按菜品小计筛了一遍，' }, wait: STREAM_STEP_MS },
        ],
        true,
        rid,
      );
    if (s === 'changed' || s === 'timeout' || s === 'invalid') {
      const code =
        s === 'changed'
          ? 'DATA_CHANGED'
          : s === 'timeout'
            ? 'PROVIDER_TIMEOUT'
            : 'INVALID_MODEL_OUTPUT';
      return sse(
        [
          { event: 'status', data: { state: 'ADMITTED' } },
          { event: 'delta', data: { text: '在核对价格……' }, wait: STREAM_STEP_MS },
          { event: 'error', data: { code }, wait: STREAM_STEP_MS },
          { event: 'done', data: { state: 'FAILED' } },
        ],
        false,
        rid,
      );
    }
    // 正常：从同条件的候选里选一份已知价规格
    const sp = new URLSearchParams({ ...body.filters, maxPrice: body.budget.amount });
    const pool = filterOffers(sp).items.filter(
      (i) => i.priceStatus === 'KNOWN' && i.priceCondition === 'STANDARD',
    );
    if (!pool.length) {
      return sse(
        [
          { event: 'status', data: { state: 'COMPLETED' } },
          { event: 'result', data: { items: [], emptyReason: 'NO_CANDIDATES' } },
          { event: 'done', data: { state: 'COMPLETED' } },
        ],
        false,
        rid,
      );
    }
    const pick = pool[0] as ItemVO;
    const result = {
      priceId: pick.priceId,
      dishId: pick.dishId,
      variantKey: pick.variantKey,
      variantLabel: pick.variantLabel,
      restaurantId: pick.restaurantId,
      restaurantName: pick.restaurantName,
      dishName: pick.dishName,
      mode,
      channel: pick.channel,
      catalogRevision: 1218,
      quantity: 1,
      warnings: pick.warnings,
      verificationRevision: 3,
      subtotal: { amount: pick.price?.amount ?? '0.00', currency: 'AUD', scope: 'MENU_SUBTOTAL' },
      notice: '菜品小计，配送费与平台费用另计。过敏原信息请向门店核实。',
      reason: '热汤面、不辣，在预算内且离你最近。',
      // Java 当前会带上 model 字段；前端不得展示（ADR 0014）
      model: 'mock-model-v1',
      truncated: false,
      distanceMeters: pick.distanceMeters,
      observedAt: pick.observedAt,
    };
    mockDb.completeRequest(body.conversationId, result);
    return sse(
      [
        { event: 'status', data: { state: 'ADMITTED' } },
        { event: 'delta', data: { text: '我先按菜品小计筛了一遍，' }, wait: STREAM_STEP_MS },
        { event: 'delta', data: { text: '再核对了价格和来源。' }, wait: STREAM_STEP_MS },
        { event: 'result', data: result, wait: STREAM_STEP_MS },
        { event: 'done', data: { state: 'COMPLETED' } },
      ],
      false,
      rid,
    );
  }),
];

export const handlers = [...catalogHandlers, ...authHandlers, ...chatHandlers];
