import axios, {
  type AxiosError,
  type AxiosRequestConfig,
  type InternalAxiosRequestConfig,
} from 'axios';
import { config } from '@/lib/env';
import { isLogoutPending } from '@/stores/logoutPending';
import { currentUserId, useSession } from '@/stores/session';
import { broadcastSession } from './authChannel';
import { ApiError, NETWORK_ERROR, toApiError } from './errors';
import type { ApiResult, TokenVO } from './types';

/**
 * 统一 HTTP 客户端（Axios）：
 * - 浏览器只调同源 /api/v1；Refresh Cookie 由浏览器自动携带（withCredentials）。
 * - 私人接口带内存里的 Bearer Token；公开目录接口不带（Java 对任何带 Authorization 的请求都会校验，
 *   旧 token 会让公开接口也 401）。
 * - 401（AUTH_REQUIRED / SESSION_REVOKED）先单飞刷新再重放一次；刷新后换了账号则不重放。
 * - 收费 AI 请求不走这里（见 api/chat.ts），永不自动重发。
 */
export const http = axios.create({
  baseURL: config.apiBase,
  withCredentials: true,
  timeout: 20_000,
  headers: { Accept: 'application/json' },
});

declare module 'axios' {
  interface AxiosRequestConfig {
    /** 不附带 token、不做 401 刷新（认证接口和公开目录接口） */
    skipAuth?: boolean;
    /** 已经刷新重放过一次 */
    _retried?: boolean;
    /** 发出请求时用的 token 与账号：401 时判断 token 是否已被别的 tab 换新、账号是否变化 */
    _token?: string | null;
    _uid?: number | null;
  }
}

/** 刷新后发现已经换成另一个账号：原请求属于旧账号，不重放 */
export const IDENTITY_CHANGED = 'IDENTITY_CHANGED';

http.interceptors.request.use((req: InternalAxiosRequestConfig) => {
  const s = useSession.getState();
  if (!req.skipAuth && s.accessToken) {
    req.headers.set('Authorization', `Bearer ${s.accessToken}`);
    req._token = s.accessToken;
    req._uid = s.user?.id ?? null;
  } else {
    req.headers.delete('Authorization');
    req._token = null;
  }
  return req;
});

http.interceptors.response.use(
  (res) => res,
  async (err: AxiosError) => {
    // 调用方主动中止（路由切换、停止轮询）：原样抛出，不当成网络错误
    if (axios.isCancel(err)) throw err;
    const req = err.config as AxiosRequestConfig | undefined;
    if (!err.response) {
      throw new ApiError({ code: NETWORK_ERROR, status: 0, retryable: true });
    }
    const apiErr = toApiError(
      err.response.status,
      err.response.data,
      (err.response.headers?.['retry-after'] as string | undefined) ?? null,
    );
    if (
      req &&
      !req.skipAuth &&
      !req._retried &&
      req._token &&
      apiErr.status === 401 &&
      (apiErr.code === 'AUTH_REQUIRED' || apiErr.code === 'SESSION_REVOKED')
    ) {
      const ok = await refreshSession({ staleToken: req._token });
      if (ok) {
        if (currentUserId() !== req._uid) {
          throw new ApiError({ code: IDENTITY_CHANGED, status: 401 });
        }
        return http.request({ ...req, _retried: true });
      }
    }
    throw apiErr;
  },
);

/** 解包 ApiResult.data */
export async function get<T>(
  url: string,
  params?: Record<string, unknown>,
  cfg?: AxiosRequestConfig,
) {
  const res = await http.get<ApiResult<T>>(url, { params, ...cfg });
  return res.data.data;
}

export async function post<T>(url: string, body?: unknown, cfg?: AxiosRequestConfig) {
  const res = await http.post<ApiResult<T>>(url, body, cfg);
  return res.data.data;
}

/* ---------------- 刷新：tab 内单飞 + 跨 tab Web Locks + 新 token 广播 ---------------- */

let inflight: Promise<boolean> | null = null;
export const REFRESH_RETRY_DELAY_MS = 800;

function sleep(ms: number) {
  return new Promise((r) => setTimeout(r, ms));
}

async function callRefresh(): Promise<TokenVO> {
  return post<TokenVO>('/auth/refresh', undefined, { skipAuth: true });
}

/** 别的 tab 已经换过 token 并广播过来：不必再轮换一次 */
function replacedSince(token: string | null): boolean {
  const cur = useSession.getState().accessToken;
  return Boolean(cur && cur !== token);
}

async function refreshOnce(epoch: number, stale: string | null): Promise<boolean> {
  if (replacedSince(stale)) return true;
  const apply = (tok: TokenVO) => {
    // 刷新途中用户已经退出：丢掉迟到的结果，不得恢复登录
    if (useSession.getState().epoch !== epoch || isLogoutPending()) return false;
    useSession.getState().setSession(tok.accessToken, tok.user);
    broadcastSession(tok);
    return true;
  };
  try {
    return apply(await callRefresh());
  } catch (e) {
    // REFRESH_RETRY：别的 tab 刚轮换过 Cookie。等它写回后用新 Cookie 最多再试一次（auth-api §Refresh 并发）。
    if (e instanceof ApiError && e.code === 'REFRESH_RETRY') {
      await sleep(REFRESH_RETRY_DELAY_MS);
      if (replacedSince(stale)) return true;
      try {
        return apply(await callRefresh());
      } catch {
        /* 仍失败：按未登录处理 */
      }
    }
    if (replacedSince(stale)) return true;
    if (useSession.getState().epoch === epoch) useSession.getState().clear();
    return false;
  }
}

/**
 * 页面加载、新开 tab 或 401 时调用。并发调用只发一次请求；跨 tab 用 Web Locks 排队，
 * 排到时如果别的 tab 已经广播了新 token（staleToken 已被替换），直接用新的，不再轮换。
 * 退出未送达（logout pending）时不刷新。
 */
export function refreshSession(opts: { staleToken?: string | null } = {}): Promise<boolean> {
  if (inflight) return inflight;
  if (isLogoutPending()) {
    if (useSession.getState().status === 'unknown') useSession.getState().clear();
    return Promise.resolve(false);
  }
  const state = useSession.getState();
  const epoch = state.epoch;
  const stale = opts.staleToken ?? state.accessToken;
  const run = () => refreshOnce(epoch, stale);
  const locks = typeof navigator !== 'undefined' ? navigator.locks : undefined;
  inflight = (locks ? locks.request('llm-auth-refresh', run) : run()).finally(() => {
    inflight = null;
  });
  return inflight;
}
