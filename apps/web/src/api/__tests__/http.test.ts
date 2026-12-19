import { http as mswHttp, HttpResponse, delay } from 'msw';
import { server } from '@/mocks/node';
import { useSession } from '@/stores/session';
import { REFRESH_RETRY_DELAY_MS, get, refreshSession } from '../http';

const user = { id: 'u1', email: 'a@example.com', emailVerified: true };
const ok = (data: unknown) =>
  HttpResponse.json({ code: 'OK', data, message: 'ok', request_id: 'x' });

describe('refreshSession', () => {
  beforeEach(() => useSession.getState().clear());

  it('并发调用只发一次刷新请求，token 只在内存', async () => {
    let calls = 0;
    server.use(
      mswHttp.post('*/api/v1/auth/refresh', async () => {
        calls += 1;
        await delay(20);
        return ok({ accessToken: 'tok-1', user });
      }),
    );
    const results = await Promise.all([refreshSession(), refreshSession(), refreshSession()]);
    expect(results).toEqual([true, true, true]);
    expect(calls).toBe(1);
    expect(useSession.getState().accessToken).toBe('tok-1');
    const stored = JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage });
    expect(stored).not.toContain('tok-1');
  });

  it('REFRESH_RETRY 等待后再试一次', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let calls = 0;
    server.use(
      mswHttp.post('*/api/v1/auth/refresh', () => {
        calls += 1;
        if (calls === 1)
          return HttpResponse.json({ code: 'REFRESH_RETRY', retryable: true }, { status: 409 });
        return ok({ accessToken: 'tok-2', user });
      }),
    );
    const p = refreshSession();
    await vi.advanceTimersByTimeAsync(REFRESH_RETRY_DELAY_MS + 50);
    expect(await p).toBe(true);
    expect(calls).toBe(2);
    vi.useRealTimers();
  });

  it('刷新失败清空会话', async () => {
    useSession.getState().setSession('old', user as never);
    server.use(
      mswHttp.post('*/api/v1/auth/refresh', () =>
        HttpResponse.json({ code: 'AUTH_REQUIRED' }, { status: 401 }),
      ),
    );
    expect(await refreshSession()).toBe(false);
    expect(useSession.getState().accessToken).toBeNull();
  });
});

describe('401 拦截', () => {
  it('带 token 的请求 401 后刷新并重放一次', async () => {
    useSession.getState().setSession('expired', user as never);
    const seen: (string | null)[] = [];
    server.use(
      mswHttp.get('*/api/v1/me', ({ request }) => {
        const auth = request.headers.get('authorization');
        seen.push(auth);
        if (auth === 'Bearer fresh') return ok(user);
        return HttpResponse.json({ code: 'AUTH_REQUIRED' }, { status: 401 });
      }),
      mswHttp.post('*/api/v1/auth/refresh', () => ok({ accessToken: 'fresh', user })),
    );
    await expect(get('/me')).resolves.toEqual(user);
    expect(seen).toEqual(['Bearer expired', 'Bearer fresh']);
  });

  it('重放后仍 401 不再循环', async () => {
    useSession.getState().setSession('expired', user as never);
    let n = 0;
    server.use(
      mswHttp.get('*/api/v1/me', () => {
        n += 1;
        return HttpResponse.json({ code: 'AUTH_REQUIRED' }, { status: 401 });
      }),
      mswHttp.post('*/api/v1/auth/refresh', () => ok({ accessToken: 'fresh', user })),
    );
    await expect(get('/me')).rejects.toMatchObject({ code: 'AUTH_REQUIRED' });
    expect(n).toBe(2);
  });

  it('网络错误转成 NETWORK_ERROR', async () => {
    server.use(mswHttp.get('*/api/v1/me', () => HttpResponse.error()));
    await expect(get('/me')).rejects.toMatchObject({ code: 'NETWORK_ERROR', retryable: true });
  });
});
