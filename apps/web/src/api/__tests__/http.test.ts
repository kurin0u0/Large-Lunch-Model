import axios from 'axios';
import { http as mswHttp, HttpResponse, delay } from 'msw';
import { server } from '@/mocks/node';
import { setLogoutPending } from '@/stores/logoutPending';
import { useSession } from '@/stores/session';
import { catalogApi } from '../catalog';
import { IDENTITY_CHANGED, REFRESH_RETRY_DELAY_MS, get, refreshSession } from '../http';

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
          // Java 的 REFRESH_RETRY 是 401（auth-api §Refresh 并发），不能被当成“已退出”
          return HttpResponse.json({ code: 'REFRESH_RETRY', retryable: true }, { status: 401 });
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

  it('别的 tab 已经换了新 token：不再轮换', async () => {
    let calls = 0;
    server.use(
      mswHttp.post('*/api/v1/auth/refresh', () => {
        calls += 1;
        return ok({ accessToken: 'tok-x', user });
      }),
    );
    useSession.getState().setSession('tok-new', user as never);
    expect(await refreshSession({ staleToken: 'tok-old' })).toBe(true);
    expect(calls).toBe(0);
    expect(useSession.getState().accessToken).toBe('tok-new');
  });

  it('刷新途中用户退出：迟到的结果不恢复登录', async () => {
    useSession.getState().setSession('old', user as never);
    server.use(
      mswHttp.post('*/api/v1/auth/refresh', async () => {
        await delay(30);
        return ok({ accessToken: 'late', user });
      }),
    );
    const p = refreshSession();
    useSession.getState().signOut();
    expect(await p).toBe(false);
    expect(useSession.getState()).toMatchObject({ accessToken: null, status: 'anonymous' });
  });

  it('退出未送达时不静默刷新', async () => {
    let calls = 0;
    server.use(
      mswHttp.post('*/api/v1/auth/refresh', () => {
        calls += 1;
        return ok({ accessToken: 'tok-y', user });
      }),
    );
    setLogoutPending(true);
    expect(await refreshSession()).toBe(false);
    expect(calls).toBe(0);
    expect(useSession.getState().status).toBe('anonymous');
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

  it('刷新后换成了另一个账号：不重放旧请求', async () => {
    const a = { id: 1, email: 'a@example.com', emailVerified: true };
    const b = { id: 2, email: 'b@example.com', emailVerified: true };
    useSession.getState().setSession('tok-a', a as never);
    let n = 0;
    server.use(
      mswHttp.get('*/api/v1/me', () => {
        n += 1;
        return HttpResponse.json({ code: 'SESSION_REVOKED' }, { status: 401 });
      }),
      mswHttp.post('*/api/v1/auth/refresh', () => ok({ accessToken: 'tok-b', user: b })),
    );
    await expect(get('/me')).rejects.toMatchObject({ code: IDENTITY_CHANGED });
    expect(n).toBe(1);
    expect(useSession.getState().user).toEqual(b);
  });

  it('主动中止不是网络错误', async () => {
    server.use(
      mswHttp.get('*/api/v1/me', async () => {
        await delay(200);
        return ok(user);
      }),
    );
    const ctl = new AbortController();
    const p = get('/me', undefined, { signal: ctl.signal });
    ctl.abort();
    const err = await p.catch((e: unknown) => e);
    expect(axios.isCancel(err)).toBe(true);
    expect(err).not.toMatchObject({ code: 'NETWORK_ERROR' });
  });
});

describe('公开目录接口', () => {
  it('登录后也不带 Authorization，旧 token 不会让目录 401', async () => {
    useSession.getState().setSession('tok-a', user as never);
    const seen: (string | null)[] = [];
    server.use(
      mswHttp.get('*/api/v1/taxonomy', ({ request }) => {
        seen.push(request.headers.get('authorization'));
        return ok({});
      }),
      mswHttp.get('*/api/v1/me', ({ request }) => {
        seen.push(request.headers.get('authorization'));
        return ok(user);
      }),
    );
    await catalogApi.taxonomy();
    await get('/me');
    expect(seen).toEqual([null, 'Bearer tok-a']);
  });
});
