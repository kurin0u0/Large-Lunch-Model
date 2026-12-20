import { delay, http, HttpResponse } from 'msw';
import type { Fee, ItemVO, Page, RecommendationResult, RestaurantVO } from '@/api/types';
import { allOffers, restaurantsSeed, taxonomy } from './data';
import { getScenario } from './scenario';
import { mockDb, type LedgerEntry } from './db';

/**
 * MSW 处理器：按 Java business-api 的契约（ApiResult 包装、错误码、SSE 事件）模拟 /api/v1。
 * 正常路径遵守 Java 的基本不变量（参数校验、会话归属、版本、幂等、额度，见 mocks/db.ts）；
 * 强制错误只通过 Mock 场景开关触发（scenario.ts），供开发、组件测试和 E2E 共用（P2-07）。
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

/* ---------------- 目录：参数校验（Java CatalogQuery.parse） ---------------- */

const ALLOWED_KEYS = new Set([
  'q',
  'mode',
  'restaurantId',
  'area',
  'cuisine',
  'subCuisine',
  'venueType',
  'budgetTier',
  'servesLunch',
  'openOnly',
  'openAt',
  'sort',
  'near',
  'radiusMeters',
  'excludeRestaurants',
  'dishType',
  'portion',
  'spiceMax',
  'excludeProteins',
  'allergens',
  'diet',
  'allergenMode',
  'maxPrice',
  'limit',
  'cursor',
  'channel',
]);
const CSV_KEYS = [
  'area',
  'cuisine',
  'subCuisine',
  'venueType',
  'excludeRestaurants',
  'dishType',
  'excludeProteins',
  'allergens',
  'diet',
];
const SORTS = {
  restaurants: ['default', 'distance', 'rating', 'price'],
  items: ['default', 'price'],
};

/** 不合法返回 400 VALIDATION_ERROR；合法返回 null */
function validateQuery(sp: URLSearchParams, kind: 'restaurants' | 'items') {
  for (const [k, v] of sp) {
    if (!ALLOWED_KEYS.has(k) || !v.trim()) return fail(400, 'VALIDATION_ERROR');
  }
  for (const k of CSV_KEYS) {
    const v = sp.get(k);
    if (v != null && v.split(',').some((p) => !p.trim())) return fail(400, 'VALIDATION_ERROR');
  }
  const limit = sp.get('limit');
  if (limit != null && !(Number.isInteger(Number(limit)) && +limit >= 1 && +limit <= 50))
    return fail(400, 'VALIDATION_ERROR');
  const sort = sp.get('sort');
  if (sort && !SORTS[kind].includes(sort)) return fail(400, 'VALIDATION_ERROR');
  // 按距离排序或限定半径必须给参考点
  if ((sort === 'distance' || sp.has('radiusMeters')) && !sp.get('near'))
    return fail(400, 'VALIDATION_ERROR');
  const mode = sp.get('mode');
  if (mode && mode !== 'DINE_IN' && mode !== 'DELIVERY') return fail(400, 'VALIDATION_ERROR');
  return null;
}

/* ---------------- 目录：筛选 ---------------- */

const PAGE = 3;
/** 门店菜单与菜品详情每页条数（小于真实上限，便于测到翻页） */
const MENU_PAGE = 6;
const EXCLUDE_IN_NORMAL = new Set(['PRESENT', 'LIKELY_PRESENT', 'CONFIRMED_PRESENT']);
/** Java 预算口径：VALID、观测价、新鲜、普通条件，不含加料 */
const BUDGET_CONDITIONS = new Set(['STANDARD', 'GUEST', 'BEFORE_4PM', 'AFTER_4PM']);

const csv = (sp: URLSearchParams, k: string) => (sp.get(k) ?? '').split(',').filter(Boolean);
const venueOf = (id: string) => restaurantsSeed.find((r) => r.profile.restaurantId === id);

/** Java Venue.supports：外卖要有 delivery 且有已核验链接；堂食看 dineIn */
function supports(r: RestaurantVO, mode: string | null): boolean {
  if (!mode) return true;
  return mode === 'DELIVERY'
    ? Boolean(r.profile.delivery && r.profile.deliveryUrl)
    : Boolean(r.profile.dineIn);
}

function venueMatches(r: RestaurantVO, sp: URLSearchParams): boolean {
  const areas = csv(sp, 'area');
  const cuisines = csv(sp, 'cuisine');
  const venueTypes = csv(sp, 'venueType');
  if (areas.length && !areas.includes(r.profile.area ?? '')) return false;
  if (cuisines.length && !cuisines.includes(r.profile.cuisine ?? '')) return false;
  if (venueTypes.length && !venueTypes.includes(r.profile.venueType ?? '')) return false;
  if (sp.get('openOnly') === 'true' && r.openingStatus !== 'OPEN') return false;
  return supports(r, sp.get('mode'));
}

function budgetEligible(o: ItemVO): boolean {
  return (
    o.priceStatus === 'VALID' &&
    o.evidence === 'OBSERVED' &&
    o.freshness === 'FRESH' &&
    BUDGET_CONDITIONS.has(o.priceCondition) &&
    o.dishType !== 'ADDON_SIDE' &&
    o.price?.amount != null
  );
}

/**
 * 按 Java 规则筛菜品报价。普通模式排除已知含有的，未知的加 *_UNKNOWN 警告（只对筛选里的键）；
 * 严格模式只要每个排除项都人工核实为不含的。q 只匹配菜名与规格名。
 */
function filterOffers(
  sp: URLSearchParams,
  base: ItemVO[] = allOffers(),
  opts: { venueQ?: boolean } = {},
): { items: ItemVO[]; strictEmpty: boolean } {
  const mode = sp.get('mode');
  const q = opts.venueQ ? '' : (sp.get('q') ?? '').toLowerCase();
  const max = sp.get('maxPrice');
  const strict = sp.get('allergenMode') === 'STRICT';
  const keys = [
    ...csv(sp, 'allergens').map((k) => ({ attr: `allergen_${k}`, warn: `ALLERGEN_UNKNOWN:${k}` })),
    ...csv(sp, 'excludeProteins').map((k) => ({
      attr: `protein_${k}`,
      warn: `PROTEIN_UNKNOWN:${k}`,
    })),
  ];
  const dishTypes = csv(sp, 'dishType');

  const ordinary: ItemVO[] = [];
  const strictItems: ItemVO[] = [];
  for (const o of base) {
    if (mode && o.mode !== mode) continue;
    const r = venueOf(o.restaurantId);
    if (!r || !venueMatches(r, sp)) continue;
    if (dishTypes.length && !dishTypes.includes(o.dishType ?? 'OTHER')) continue;
    if (
      q &&
      ![o.dishName, o.nameZh ?? '', o.nameEn ?? '', o.variantLabel ?? ''].some((s) =>
        s.toLowerCase().includes(q),
      )
    )
      continue;
    if (max && (!budgetEligible(o) || Number(o.price?.amount) > Number(max))) continue;
    const warnings = [...o.warnings];
    let excluded = false;
    let verifiedAll = true;
    for (const k of keys) {
      const v = o.facets[k.attr] ?? 'UNKNOWN';
      if (EXCLUDE_IN_NORMAL.has(v)) excluded = true;
      if (v === 'UNKNOWN') warnings.push(k.warn);
      if (!(v === 'CONFIRMED_ABSENT' && (o.verifiedAttributes ?? []).includes(k.attr)))
        verifiedAll = false;
    }
    if (excluded) continue;
    const item = { ...o, warnings };
    ordinary.push(item);
    if (verifiedAll) strictItems.push({ ...item, warnings: o.warnings });
  }
  if (strict && keys.length)
    return { items: strictItems, strictEmpty: strictItems.length === 0 && ordinary.length > 0 };
  return { items: ordinary, strictEmpty: false };
}

function paginate<T>(
  items: T[],
  sp: URLSearchParams,
  key: (t: T) => string,
  pageSize = PAGE,
): Page<T> {
  const cursor = sp.get('cursor');
  let start = 0;
  if (cursor) {
    const [, last] = atob(cursor).split(':');
    const idx = items.findIndex((t) => key(t) === last);
    start = idx + 1;
  }
  const size = Math.min(Number(sp.get('limit') ?? 20) || 20, pageSize);
  const slice = items.slice(start, start + size);
  const lastItem = slice[slice.length - 1];
  const next = start + size < items.length && lastItem ? btoa(`1218:${key(lastItem)}:0`) : null;
  // Java 不返回总数（API 说明缺口）；mock 同样不给，界面只显示已加载数量
  return { items: slice, cursor: next };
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
  return count === 0 ? 'NO_MATCH' : null;
}

function forcedEmpty() {
  return ['nomatch', 'strict', 'options'].includes(getScenario().catalog);
}

/** Java CatalogService.fees：堂食或不支持外卖为空；否则配送费（可能已知）+ 服务费、小额订单费（未知） */
function feesFor(r: RestaurantVO, mode: string | null): Fee[] {
  if (mode === 'DINE_IN' || !r.profile.delivery) return [];
  const fee = r.profile.deliveryFee;
  return [
    {
      type: 'DELIVERY_FEE',
      amount: fee ? { amount: fee, currency: 'AUD' } : null,
      observedAt: fee ? (r.profile.feeObservedAt ?? null) : null,
    },
    { type: 'SERVICE_FEE', amount: null, observedAt: null },
    { type: 'SMALL_ORDER_FEE', amount: null, observedAt: null },
  ];
}

/** 距离只在带 near 时计算（mock 用预置值代替） */
function present(r: RestaurantVO, sp: URLSearchParams): RestaurantVO {
  return {
    ...r,
    distanceMeters: sp.get('near') ? (r.distanceMeters ?? null) : null,
    excludedFees: feesFor(r, sp.get('mode')),
  };
}

export const catalogHandlers = [
  http.get(`${API}/taxonomy`, async () => ok(taxonomy)),

  http.get(`${API}/restaurants`, async ({ request }) => {
    const sp = new URL(request.url).searchParams;
    const invalid = validateQuery(sp, 'restaurants');
    if (invalid) return invalid;
    const gate = await catalogGate(sp);
    if (gate) return gate;
    // 门店关键词只匹配门店名（Java CatalogService：name / nameEn / nameZh）
    const q = (sp.get('q') ?? '').toLowerCase();
    const { items, strictEmpty } = filterOffers(sp, allOffers(), { venueQ: true });
    const hasDishFilter = ['maxPrice', 'allergens', 'excludeProteins', 'dishType'].some((k) =>
      sp.get(k),
    );
    let list: RestaurantVO[] = restaurantsSeed
      .filter((r) => venueMatches(r, sp))
      .filter(
        (r) =>
          !q ||
          [r.profile.name, r.profile.nameEn ?? '', r.profile.nameZh ?? ''].some((s) =>
            s.toLowerCase().includes(q),
          ),
      )
      .map((r) => {
        const matches = items.filter((i) => i.restaurantId === r.profile.restaurantId);
        const sample = [...matches].sort(
          (a, b) => Number(a.price?.amount ?? 999) - Number(b.price?.amount ?? 999),
        )[0];
        // matchCount / sample 只是 mock 的演示字段，Java 目前不返回（API 说明缺口）
        return { ...present(r, sp), matchCount: matches.length, sample: sample ?? null };
      })
      .filter((r) => !hasDishFilter || (r.matchCount ?? 0) > 0);
    if (sp.get('sort') === 'distance')
      list = list.sort((a, b) => (a.distanceMeters ?? 1e9) - (b.distanceMeters ?? 1e9));
    if (forcedEmpty()) list = [];
    const page = paginate(list, sp, (r) => r.profile.restaurantId);
    return ok({
      ...page,
      emptyReason: page.items.length ? null : emptyFor(sp, strictEmpty, list.length),
    });
  }),

  http.get(`${API}/restaurants/:id`, async ({ params, request }) => {
    const sp = new URL(request.url).searchParams;
    const invalid = validateQuery(sp, 'restaurants');
    if (invalid) return invalid;
    const s = getScenario().catalog;
    if (s === 'loading') await delay('infinite');
    if (s === 'notfound') return fail(404, 'NOT_FOUND');
    if (s === 'error') return fail(503, 'SERVICE_UNAVAILABLE', { retryable: true });
    const r = venueOf(String(params.id));
    // 带 mode 且门店不支持该方式：Java 返回 404
    if (!r || !supports(r, sp.get('mode'))) return fail(404, 'NOT_FOUND');
    const v = present(r, sp);
    if (s === 'notready') return ok({ ...v, overviewStatus: 'NOT_READY', overview: null });
    return ok(v);
  }),

  http.get(`${API}/restaurants/:id/menu`, async ({ request, params }) => {
    const sp = new URL(request.url).searchParams;
    const invalid = validateQuery(sp, 'items');
    if (invalid) return invalid;
    const r = venueOf(String(params.id));
    if (!r) return fail(404, 'NOT_FOUND');
    const gate = await catalogGate(sp);
    if (gate) return gate;
    const { items, strictEmpty } = filterOffers(
      sp,
      allOffers().filter((o) => o.restaurantId === params.id),
    );
    const list = forcedEmpty() ? [] : items;
    const page = paginate(list, sp, (i) => i.priceId.replace(/[^\w-]/g, '_'), MENU_PAGE);
    return ok({
      ...page,
      emptyReason: page.items.length ? null : emptyFor(sp, strictEmpty, list.length),
    });
  }),

  http.get(`${API}/menu-items/search`, async ({ request }) => {
    const sp = new URL(request.url).searchParams;
    const invalid = validateQuery(sp, 'items');
    if (invalid) return invalid;
    const gate = await catalogGate(sp);
    if (gate) return gate;
    const { items, strictEmpty } = filterOffers(sp);
    const sorted = forcedEmpty()
      ? []
      : items
          .filter((i) => i.dishType !== 'ADDON_SIDE')
          .sort((a, b) => Number(a.price?.amount ?? 999) - Number(b.price?.amount ?? 999));
    const page = paginate(sorted, sp, (i) => i.priceId.replace(/[^\w-]/g, '_'));
    return ok({
      ...page,
      emptyReason: page.items.length ? null : emptyFor(sp, strictEmpty, sorted.length),
    });
  }),

  http.get(`${API}/menu-items/:id`, async ({ params, request }) => {
    const sp = new URL(request.url).searchParams;
    const invalid = validateQuery(sp, 'items');
    if (invalid) return invalid;
    const s = getScenario().catalog;
    if (s === 'loading') await delay('infinite');
    if (s === 'notfound') return fail(404, 'NOT_FOUND');
    if (s === 'error') return fail(503, 'SERVICE_UNAVAILABLE', { retryable: true });
    const items = allOffers().filter((o) => o.dishId === params.id);
    if (!items.length) return fail(404, 'NOT_FOUND');
    const gate = await catalogGate(sp);
    if (gate) return gate;
    const page = paginate(items, sp, (i) => i.priceId.replace(/[^\w-]/g, '_'), MENU_PAGE);
    return ok({ ...page, emptyReason: null });
  }),
];

/* ---------------- 认证 ---------------- */

function authScenario() {
  return getScenario().auth;
}

/** mock Turnstile token：mock:<action>:<uuid>，一次性（Java 校验 action 与是否已用过） */
function turnstileOk(token: string | undefined, action: string): boolean {
  if (!token || !token.startsWith(`mock:${action}:`) || mockDb.usedTurnstile.has(token))
    return false;
  mockDb.usedTurnstile.add(token);
  return true;
}

/** 与 Java Credentials.strong 一致 */
function strongPassword(pw: string): boolean {
  return (
    Array.from(pw).length >= 8 &&
    new TextEncoder().encode(pw).length <= 72 &&
    /\p{L}/u.test(pw) &&
    /\p{Nd}/u.test(pw) &&
    !pw.includes('\u0000')
  );
}

type Authed = { email: string; user: { id: number; verified: boolean } };

/** 私人接口鉴权：没有或无效 token → AUTH_REQUIRED；被轮换 / 退出吊销 → SESSION_REVOKED */
function requireUser(request: Request): Authed | Response {
  const a = mockDb.auth(request.headers.get('Authorization'));
  if (a === 'revoked') return fail(401, 'SESSION_REVOKED');
  if (!a) return fail(401, 'AUTH_REQUIRED');
  return a;
}

export const authHandlers = [
  http.post(`${API}/auth/email-codes`, async ({ request }) => {
    const body = (await request.json()) as {
      email: string;
      purpose: string;
      turnstileToken?: string;
    };
    const s = authScenario();
    if (s === 'authlimit') return fail(429, 'AUTH_RATE_LIMITED', { retryAfter: 58 });
    if (s === 'botfail' || !turnstileOk(body.turnstileToken, 'auth_email_code'))
      return fail(403, 'BOT_VERIFICATION_FAILED');
    if (s === 'mailfail') return fail(503, 'EMAIL_DELIVERY_UNAVAILABLE', { retryable: true });
    if (s === 'botunavailable')
      return fail(503, 'BOT_VERIFICATION_UNAVAILABLE', { retryable: true });
    mockDb.codes.set(`${body.purpose}:${body.email.trim().toLowerCase()}`, '123456');
    return ok(null);
  }),

  http.post(`${API}/auth/register`, async ({ request }) => {
    const body = (await request.json()) as {
      email: string;
      password: string;
      code: string;
      turnstileToken?: string;
    };
    const s = authScenario();
    const email = body.email.trim().toLowerCase();
    if (!turnstileOk(body.turnstileToken, 'auth_register'))
      return fail(403, 'BOT_VERIFICATION_FAILED');
    if (s === 'badcode' || body.code !== (mockDb.codes.get(`REGISTER:${email}`) ?? '123456'))
      return fail(400, 'INVALID_VERIFICATION_CODE');
    if (s === 'expired') return fail(400, 'VERIFICATION_CODE_EXPIRED');
    if (s === 'registered' || mockDb.users.has(email)) return fail(409, 'EMAIL_ALREADY_REGISTERED');
    if (s === 'weak' || !strongPassword(body.password)) return fail(400, 'WEAK_PASSWORD');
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
    if (s === 'botfail' && !turnstileOk(body.turnstileToken, 'auth_login'))
      return fail(403, 'BOT_VERIFICATION_FAILED');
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
    // 没有 Cookie 或会话已吊销：Java 返回 SESSION_REVOKED
    if (!email) return fail(401, 'SESSION_REVOKED');
    return ok(mockDb.rotate(email));
  }),

  http.post(`${API}/auth/logout`, async () => {
    mockDb.logout();
    return ok(null);
  }),

  http.post(`${API}/auth/password/reset`, async ({ request }) => {
    const body = (await request.json()) as {
      email: string;
      password: string;
      code: string;
      turnstileToken?: string;
    };
    const s = authScenario();
    if (!turnstileOk(body.turnstileToken, 'auth_password_reset'))
      return fail(403, 'BOT_VERIFICATION_FAILED');
    if (s === 'badcode' || body.code !== '123456') return fail(400, 'INVALID_VERIFICATION_CODE');
    if (s === 'expired') return fail(400, 'VERIFICATION_CODE_EXPIRED');
    if (s === 'weak' || !strongPassword(body.password)) return fail(400, 'WEAK_PASSWORD');
    const email = body.email.trim().toLowerCase();
    const u = mockDb.users.get(email);
    if (u) u.password = body.password;
    // 该账号所有会话失效
    mockDb.revokeTokens(email);
    if (mockDb.cookieEmail() === email) mockDb.logout();
    return ok(null);
  }),

  http.post(`${API}/auth/email/verify`, async ({ request }) => {
    const a = requireUser(request);
    if (a instanceof Response) return a;
    const body = (await request.json()) as { code: string };
    if (body.code !== '123456') return fail(400, 'INVALID_VERIFICATION_CODE');
    a.user.verified = true;
    return ok(null);
  }),

  http.get(`${API}/me`, ({ request }) => {
    const a = requireUser(request);
    if (a instanceof Response) return a;
    return ok(mockDb.profile(a.email));
  }),

  http.get(`${API}/me/ai-usage`, ({ request }) => {
    const a = requireUser(request);
    if (a instanceof Response) return a;
    return ok(mockDb.usage(a.user.id));
  }),
];

/* ---------------- 会话与推荐 ---------------- */

export const STREAM_STEP_MS = 30;

interface Step {
  event: string;
  data: unknown;
  wait?: number;
  /** 发出这一条之前更新账本（让状态 GET 与流一致） */
  apply?: () => void;
}

/**
 * SSE 响应：envelope {request_id, seq, data}，开头一条心跳注释。
 * hang：不结束（模拟模型还在生成）；drop：发完就断，不发 done（模拟断线 / 提前 EOF）。
 * 客户端中止连接时按 Java 的做法取消请求（onCancel）。
 */
function sse(
  requestId: string,
  steps: Step[],
  opts: { hang?: boolean; onCancel?: () => void; onClose?: () => void } = {},
) {
  const enc = new TextEncoder();
  let seq = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let cancelled = false;
  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      controller.enqueue(enc.encode(': heartbeat\n\n'));
      for (const e of steps) {
        if (e.wait) await new Promise<void>((r) => (timer = setTimeout(r, e.wait)));
        if (cancelled) return;
        e.apply?.();
        seq += 1;
        controller.enqueue(
          enc.encode(
            `event: ${e.event}\ndata: ${JSON.stringify({ request_id: requestId, seq, data: e.data })}\n\n`,
          ),
        );
      }
      if (!opts.hang) {
        controller.close();
        opts.onClose?.();
      }
    },
    cancel() {
      cancelled = true;
      if (timer) clearTimeout(timer);
      opts.onCancel?.();
    },
  });
  return new HttpResponse(stream, {
    headers: { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-store' },
  });
}

/** 同键同内容：Java 不再调用模型，只回放原请求的状态与结果（状态可能还没结束） */
function replay(entry: LedgerEntry) {
  const steps: Step[] = [{ event: 'status', data: { state: entry.state, replay: true } }];
  if (entry.state === 'COMPLETED' && entry.result)
    steps.push({ event: 'result', data: entry.result });
  if (entry.errorCode) steps.push({ event: 'error', data: { code: entry.errorCode } });
  steps.push({ event: 'done', data: { state: entry.state } });
  return sse(entry.requestId, steps);
}

const BUDGET_RE = /^[0-9]{1,7}(\.[0-9]{1,2})?$/;
const FORBIDDEN_FILTERS = ['cursor', 'limit', 'maxPrice', 'portion'];

/** Java RecommendationService.execute 组装的 result（没有 variantLabel / observedAt / distanceMeters） */
function resultFor(pick: ItemVO, mode: string): RecommendationResult & { model: string } {
  return {
    priceId: pick.priceId,
    dishId: pick.dishId,
    variantKey: pick.variantKey,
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
  };
}

export const chatHandlers = [
  http.get(`${API}/conversations`, ({ request }) => {
    const a = requireUser(request);
    if (a instanceof Response) return a;
    return ok(mockDb.conversationsFor(a.user.id).map((c) => c.conversation));
  }),

  http.post(`${API}/conversations`, async ({ request }) => {
    const a = requireUser(request);
    if (a instanceof Response) return a;
    const body = (await request.json()) as { title?: string };
    return ok(mockDb.createConversation(a.user.id, body.title ?? '今天午餐'));
  }),

  http.get(`${API}/conversations/:id`, ({ request, params }) => {
    const a = requireUser(request);
    if (a instanceof Response) return a;
    const c = mockDb.conversation(a.user.id, String(params.id));
    if (!c) return fail(404, 'NOT_FOUND');
    return ok({ conversation: c.conversation, turns: c.turns });
  }),

  http.get(`${API}/recommendations/:id`, ({ request, params }) => {
    const a = requireUser(request);
    if (a instanceof Response) return a;
    const e = mockDb.request(a.user.id, String(params.id));
    if (!e) return fail(404, 'NOT_FOUND');
    return ok(mockDb.status(e));
  }),

  http.post(`${API}/recommendations/:id/cancel`, ({ request, params }) => {
    const a = requireUser(request);
    if (a instanceof Response) return a;
    const e = mockDb.request(a.user.id, String(params.id));
    if (!e) return fail(404, 'NOT_FOUND');
    // 已经结束的请求返回当前状态（可能已完成并带结果）
    mockDb.update(e, { state: 'CANCELLED' });
    return ok(mockDb.status(e));
  }),

  http.post(`${API}/recommendations/stream`, async ({ request }) => {
    const s = getScenario().chat;
    const a = requireUser(request);
    if (a instanceof Response) return a;
    if (s === 'revoked') return fail(401, 'SESSION_REVOKED');
    const uid = a.user.id;
    const key = request.headers.get('Idempotency-Key') ?? '';
    if (!/^[A-Za-z0-9._:-]{1,128}$/.test(key)) return fail(400, 'VALIDATION_ERROR');
    const body = (await request.json()) as {
      conversationId: string;
      expectedConversationVersion: number;
      message: string;
      filters: Record<string, string>;
      budget: { amount: string; currency: string; scope: string };
      turnstileToken?: string;
    };
    // 校验（Java Turn）：消息 ≤ 2000 code point 且 ≤ 4000 字节；预算格式；filters 不得含分页与服务端补的键
    const codePoints = Array.from(body.message ?? '').length;
    const bytes = new TextEncoder().encode(JSON.stringify(body.message ?? '')).length;
    if (s === 'toolong' || !codePoints || codePoints > 2000 || bytes > 4000)
      return fail(400, 'VALIDATION_ERROR');
    if (s === 'toolarge') return fail(413, 'REQUEST_TOO_LARGE');
    if (
      !BUDGET_RE.test(body.budget?.amount ?? '') ||
      !(Number(body.budget.amount) > 0) ||
      body.budget.currency !== 'AUD' ||
      body.budget.scope !== 'MENU_SUBTOTAL' ||
      Object.entries(body.filters ?? {}).some(
        ([k, v]) => FORBIDDEN_FILTERS.includes(k) || v == null || !String(v).trim(),
      )
    )
      return fail(400, 'VALIDATION_ERROR');
    const conv = mockDb.conversation(uid, body.conversationId);
    if (!conv) return fail(404, 'NOT_FOUND');

    // 幂等（AdmissionLedger.begin，先于 Turnstile）
    const hash = JSON.stringify([
      body.conversationId,
      body.expectedConversationVersion,
      body.message,
      body.budget,
      body.filters,
    ]);
    const begun = mockDb.begin(uid, key, hash);
    if (begun.kind === 'replay') return replay(begun.entry);
    if (begun.kind === 'conflict' || s === 'idempotency') return fail(409, 'IDEMPOTENCY_CONFLICT');

    // 准入前的失败：不占幂等键、不扣额度
    if (s === 'challenge' || !turnstileOk(body.turnstileToken, 'ai_chat'))
      return fail(403, 'BOT_VERIFICATION_FAILED');
    if (s === 'botunavailable')
      return fail(503, 'BOT_VERIFICATION_UNAVAILABLE', { retryable: true });
    if (s === 'emailverify' || !a.user.verified) return fail(403, 'EMAIL_VERIFICATION_REQUIRED');
    if (s === 'disabled') return fail(403, 'ACCOUNT_DISABLED');
    if (s === 'ratelimit')
      return fail(429, 'USER_RATE_LIMITED', { retryAfter: 60, retryable: true });
    if (s === 'concurrency' || mockDb.active(uid) > 0) return fail(429, 'USER_CONCURRENCY_LIMITED');
    if (s === 'quota')
      return fail(429, 'USER_DAILY_QUOTA_EXCEEDED', { retryAfter: mockDb.secondsToUtcMidnight() });
    if (s === 'busy') return fail(503, 'AI_CAPACITY_EXHAUSTED', { retryable: true });
    if (s === 'unavailable') return fail(503, 'AI_TEMPORARILY_UNAVAILABLE', { retryable: true });
    if (s === 'convbusy' || mockDb.conversationBusy(uid, conv.conversation.id))
      return fail(409, 'CONVERSATION_BUSY');
    if (body.expectedConversationVersion !== conv.conversation.version)
      return fail(409, 'VERSION_CONFLICT');

    // 候选池：同条件 + 预算 + 单人份；空池直接完成，不调用模型、不扣额度
    const mode = body.filters.mode ?? 'DINE_IN';
    const sp = new URLSearchParams({ ...body.filters, maxPrice: body.budget.amount });
    const { items, strictEmpty } = filterOffers(sp);
    const pool = items.filter((i) => budgetEligible(i) && i.portion === 'SINGLE');
    const forcedEmpty = s === 'empty' || s === 'strict';
    if (forcedEmpty || !pool.length) {
      const emptyReason =
        s === 'strict' || (s !== 'empty' && strictEmpty)
          ? 'STRICT_NO_VERIFIED_DATA'
          : 'NO_CANDIDATES';
      const entry = mockDb.admit(uid, conv, key, hash, body.message, false);
      const result = { items: [], emptyReason };
      mockDb.update(entry, { state: 'COMPLETED', result });
      return sse(entry.requestId, [
        { event: 'status', data: { state: 'COMPLETED' } },
        { event: 'result', data: result },
        { event: 'done', data: { state: 'COMPLETED' } },
      ]);
    }

    const entry = mockDb.admit(uid, conv, key, hash, body.message, true);
    const running = () => mockDb.update(entry, { state: 'RUNNING' });
    const onCancel = () => mockDb.update(entry, { state: 'CANCELLED' });
    const result = resultFor(pool[0] as ItemVO, mode);
    const admitted: Step = { event: 'status', data: { state: 'ADMITTED' }, apply: running };

    if (s === 'thinking') return sse(entry.requestId, [admitted], { hang: true, onCancel });
    if (s === 'speaking')
      return sse(
        entry.requestId,
        [
          admitted,
          { event: 'delta', data: { text: '我先按菜品小计筛了一遍，' }, wait: STREAM_STEP_MS },
        ],
        { hang: true, onCancel },
      );
    if (s === 'changed' || s === 'timeout' || s === 'invalid') {
      const code =
        s === 'changed'
          ? 'DATA_CHANGED'
          : s === 'timeout'
            ? 'PROVIDER_TIMEOUT'
            : 'INVALID_MODEL_OUTPUT';
      return sse(
        entry.requestId,
        [
          admitted,
          { event: 'delta', data: { text: '在核对价格……' }, wait: STREAM_STEP_MS },
          {
            event: 'error',
            data: { code },
            wait: STREAM_STEP_MS,
            apply: () => mockDb.update(entry, { state: 'FAILED', errorCode: code }),
          },
          { event: 'done', data: { state: 'FAILED' } },
        ],
        { onCancel },
      );
    }
    if (s === 'dropped' || s === 'lost') {
      // 连接在中途断开、没有 done：dropped 的请求在后台照常完成；lost 一直没有终态
      return sse(
        entry.requestId,
        [
          admitted,
          { event: 'delta', data: { text: '我先按菜品小计筛了一遍，' }, wait: STREAM_STEP_MS },
        ],
        {
          onClose: () => {
            if (s === 'dropped')
              setTimeout(
                () => mockDb.update(entry, { state: 'COMPLETED', result }),
                STREAM_STEP_MS * 2,
              );
          },
        },
      );
    }
    return sse(
      entry.requestId,
      [
        admitted,
        { event: 'delta', data: { text: '我先按菜品小计筛了一遍，' }, wait: STREAM_STEP_MS },
        { event: 'delta', data: { text: '再核对了价格和来源。' }, wait: STREAM_STEP_MS },
        {
          event: 'result',
          data: result,
          wait: STREAM_STEP_MS,
          apply: () => mockDb.update(entry, { state: 'COMPLETED', result }),
        },
        { event: 'done', data: { state: 'COMPLETED' } },
      ],
      { onCancel },
    );
  }),
];

export const handlers = [...catalogHandlers, ...authHandlers, ...chatHandlers];
