import { http as mswHttp, HttpResponse, delay } from 'msw';
import { server } from '@/mocks/node';
import type { ChatConditions } from '../types';
import {
  isTerminalState,
  pollStatus,
  streamRecommendation,
  toFilters,
  type StreamEvent,
} from '../chat';

const STREAM = '*/api/v1/recommendations/stream';
const cond: ChatConditions = {
  budget: '15.00',
  mode: 'DINE_IN',
  area: null,
  allergens: [],
  excludeProteins: [],
  allergenMode: 'EXCLUDE_PRESENT',
};

const env = (seq: number, data: unknown, requestId = 'r1') =>
  JSON.stringify({ request_id: requestId, seq, data });

/** 逐个 pull 吐出事件；fail=true 时最后一次 pull 让流出错（模拟连接被重置） */
function sseResponse(events: [string, string][], opts: { fail?: boolean } = {}) {
  const enc = new TextEncoder();
  let i = 0;
  const body = new ReadableStream<Uint8Array>({
    async pull(c) {
      const next = events[i];
      if (next) {
        i += 1;
        const [name, data] = next;
        c.enqueue(enc.encode(`event: ${name}\ndata: ${data}\n\n`));
      } else if (opts.fail) {
        // 先让读端把已经到达的事件读走，再断开（和真实网络一样）
        await delay(20);
        c.error(new TypeError('connection reset'));
      } else c.close();
    },
  });
  return new HttpResponse(body, { headers: { 'Content-Type': 'text/event-stream' } });
}

function run(signal?: AbortSignal) {
  const seen: StreamEvent[] = [];
  const p = streamRecommendation(
    {
      conversationId: 'c1',
      expectedConversationVersion: 2,
      message: '午饭',
      conditions: cond,
      turnstileToken: 'ts',
      idempotencyKey: 'key-1',
      accessToken: 'tok-1',
      signal,
    },
    (e) => seen.push(e),
  );
  return { p, seen };
}

const result = { items: [], emptyReason: 'NO_MATCH' };

describe('toFilters', () => {
  it('空值不传，多选逗号分隔', () => {
    expect(toFilters(cond)).toEqual({ mode: 'DINE_IN' });
    expect(
      toFilters({
        ...cond,
        area: 'KINGSFORD',
        allergens: ['peanut', 'sesame'],
        excludeProteins: ['pork'],
        allergenMode: 'STRICT',
      }),
    ).toEqual({
      mode: 'DINE_IN',
      area: 'KINGSFORD',
      allergens: 'peanut,sesame',
      excludeProteins: 'pork',
      allergenMode: 'STRICT',
    });
  });

  it('终态只有 COMPLETED / FAILED / CANCELLED', () => {
    expect(['COMPLETED', 'FAILED', 'CANCELLED'].every(isTerminalState)).toBe(true);
    expect(['ADMITTED', 'RUNNING', '', null].some(isTerminalState)).toBe(false);
  });
});

describe('streamRecommendation', () => {
  it('正常流：按顺序回调，带显式 token 与幂等键', async () => {
    let headers: Headers | null = null;
    server.use(
      mswHttp.post(STREAM, ({ request }) => {
        headers = request.headers;
        return sseResponse([
          ['status', env(1, { state: 'ADMITTED' })],
          ['delta', env(2, { text: '好' })],
          ['result', env(3, result)],
          ['done', env(4, { state: 'COMPLETED' })],
        ]);
      }),
    );
    const { p, seen } = run();
    const out = await p;
    expect(out).toMatchObject({
      requestId: 'r1',
      state: 'COMPLETED',
      done: true,
      broken: false,
      replay: false,
      result,
    });
    expect(seen.map((e) => e.type)).toEqual(['status', 'delta', 'result', 'done']);
    expect(headers!.get('authorization')).toBe('Bearer tok-1');
    expect(headers!.get('idempotency-key')).toBe('key-1');
  });

  it('没有 done 就 EOF：标记断流，保留 requestId 供查询', async () => {
    server.use(
      mswHttp.post(STREAM, () =>
        sseResponse([
          ['status', env(1, { state: 'ADMITTED' })],
          ['delta', env(2, { text: '好' })],
        ]),
      ),
    );
    const out = await run().p;
    expect(out).toMatchObject({ requestId: 'r1', done: false, broken: true });
  });

  it('request_id 前后不一致：停止相信这条流', async () => {
    server.use(
      mswHttp.post(STREAM, () =>
        sseResponse([
          ['status', env(1, { state: 'ADMITTED' })],
          ['result', env(2, result, 'r2')],
          ['done', env(3, { state: 'COMPLETED' })],
        ]),
      ),
    );
    const { p, seen } = run();
    const out = await p;
    expect(out).toMatchObject({ requestId: 'r1', broken: true, done: false, result: null });
    expect(seen.map((e) => e.type)).toEqual(['status']);
  });

  it('seq 不递增：标记断流', async () => {
    server.use(
      mswHttp.post(STREAM, () =>
        sseResponse([
          ['status', env(2, { state: 'ADMITTED' })],
          ['delta', env(2, { text: '重复' })],
          ['done', env(3, { state: 'COMPLETED' })],
        ]),
      ),
    );
    const out = await run().p;
    expect(out).toMatchObject({ broken: true, done: false });
  });

  it('envelope 不是 JSON：标记断流', async () => {
    server.use(mswHttp.post(STREAM, () => sseResponse([['status', '{oops']])));
    const out = await run().p;
    expect(out).toMatchObject({ requestId: null, broken: true });
  });

  it('读流时连接被重置：标记断流而不是抛错', async () => {
    server.use(
      mswHttp.post(STREAM, () =>
        sseResponse([['status', env(1, { state: 'ADMITTED' })]], { fail: true }),
      ),
    );
    const out = await run().p;
    expect(out).toMatchObject({ requestId: 'r1', broken: true, done: false });
  });

  it('重放：done 可以是非终态', async () => {
    server.use(
      mswHttp.post(STREAM, () =>
        sseResponse([
          ['status', env(1, { state: 'RUNNING', replay: true })],
          ['done', env(2, { state: 'RUNNING' })],
        ]),
      ),
    );
    const out = await run().p;
    expect(out).toMatchObject({ replay: true, done: true, broken: false, state: 'RUNNING' });
  });

  it('建流前的业务错误抛 ApiError，带 Retry-After', async () => {
    server.use(
      mswHttp.post(STREAM, () =>
        HttpResponse.json(
          { code: 'USER_RATE_LIMITED', retryable: true },
          { status: 429, headers: { 'Retry-After': '60' } },
        ),
      ),
    );
    await expect(run().p).rejects.toMatchObject({
      code: 'USER_RATE_LIMITED',
      status: 429,
      retryAfter: 60,
    });
  });

  it('连不上服务器：NETWORK_ERROR', async () => {
    server.use(mswHttp.post(STREAM, () => HttpResponse.error()));
    await expect(run().p).rejects.toMatchObject({ code: 'NETWORK_ERROR', status: 0 });
  });

  it('主动中止：原样抛出，不当成网络错误', async () => {
    server.use(
      mswHttp.post(STREAM, async () => {
        await delay(200);
        return sseResponse([]);
      }),
    );
    const ctl = new AbortController();
    const { p } = run(ctl.signal);
    ctl.abort();
    const err = await p.catch((e: unknown) => e);
    expect(err).toBeInstanceOf(Error);
    expect(err).not.toMatchObject({ code: 'NETWORK_ERROR' });
  });
});

describe('pollStatus', () => {
  const STATUS = '*/api/v1/recommendations/:id';
  const noSleep = () => Promise.resolve();

  it('只用 GET 轮询到终态', async () => {
    const states = ['RUNNING', 'COMPLETED'];
    let posts = 0;
    server.use(
      mswHttp.get(STATUS, ({ params }) =>
        HttpResponse.json({
          code: 'OK',
          data: { requestId: params.id, state: states.shift() ?? 'COMPLETED', result },
        }),
      ),
      mswHttp.post('*/api/v1/recommendations/*', () => {
        posts += 1;
        return HttpResponse.json({}, { status: 500 });
      }),
    );
    const got = await pollStatus('r1', { sleep: noSleep });
    expect(got).toMatchObject({ requestId: 'r1', state: 'COMPLETED', result });
    expect(states).toEqual([]);
    expect(posts).toBe(0);
  });

  it('超时返回最后一次状态', async () => {
    let t = 0;
    let calls = 0;
    server.use(
      mswHttp.get(STATUS, () => {
        calls += 1;
        return HttpResponse.json({ code: 'OK', data: { requestId: 'r1', state: 'RUNNING' } });
      }),
    );
    const got = await pollStatus('r1', {
      intervalMs: 10,
      timeoutMs: 35,
      now: () => t,
      sleep: (ms) => {
        t += ms;
        return Promise.resolve();
      },
    });
    expect(got).toMatchObject({ state: 'RUNNING' });
    expect(calls).toBe(4);
  });

  it('网络错误继续查，404 直接抛出', async () => {
    let calls = 0;
    server.use(
      mswHttp.get(STATUS, () => {
        calls += 1;
        if (calls === 1) return HttpResponse.error();
        return HttpResponse.json({ code: 'OK', data: { requestId: 'r1', state: 'FAILED' } });
      }),
    );
    await expect(pollStatus('r1', { sleep: noSleep })).resolves.toMatchObject({ state: 'FAILED' });

    server.use(
      mswHttp.get(STATUS, () => HttpResponse.json({ code: 'NOT_FOUND' }, { status: 404 })),
    );
    await expect(pollStatus('r9', { sleep: noSleep })).rejects.toMatchObject({ status: 404 });
  });
});
