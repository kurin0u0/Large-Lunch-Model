import axios, {
  type AxiosError,
  type AxiosRequestConfig,
  type InternalAxiosRequestConfig,
} from 'axios';
import { config } from '@/lib/env';
import { useSession } from '@/stores/session';
import { ApiError, NETWORK_ERROR, toApiError } from './errors';
import type { ApiResult, TokenVO } from './types';

/**
 * 统一 HTTP 客户端（Axios）：
 * - 浏览器只调同源 /api/v1；Refresh Cookie 由浏览器自动携带（withCredentials）。
 * - 私人接口带内存里的 Bearer Token。
 * - 单次 401 先单飞刷新再重放一次；收费 AI 请求不走这里（见 api/chat.ts），永不自动重发。
 */
export const http = axios.create({
  baseURL: config.apiBase,
  withCredentials: true,
  timeout: 20_000,
  headers: { Accept: 'application/json' },
});

declare module 'axios' {
  interface AxiosRequestConfig {
    /** 不附带 token、不做 401 刷新（认证接口自身） */
    skipAuth?: boolean;
    /** 已经刷新重放过一次 */
    _retried?: boolean;
  }
}

http.interceptors.request.use((req: InternalAxiosRequestConfig) => {
  const token = useSession.getState().accessToken;
  if (token && !req.skipAuth) req.headers.set('Authorization', `Bearer ${token}`);
  return req;
});

http.interceptors.response.use(
  (res) => res,
  async (err: AxiosError) => {
    const req = err.config as AxiosRequestConfig | undefined;
    if (!err.response) {
      throw new ApiError({ code: NETWORK_ERROR, status: 0, retryable: true });
    }
    const apiErr = toApiError(
      err.response.status,
      err.response.data,
      (err.response.headers?.['retry-after'] as string | undefined) ?? null,
    );
    const hadToken = Boolean(useSession.getState().accessToken);
    if (
      req &&
      !req.skipAuth &&
      !req._retried &&
      apiErr.status === 401 &&
      apiErr.code !== 'SESSION_REVOKED' &&
      hadToken
    ) {
      const ok = await refreshSession();
      if (ok) {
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

/* ---------------- 刷新：tab 内单飞 + 跨 tab Web Locks ---------------- */

let inflight: Promise<boolean> | null = null;
export const REFRESH_RETRY_DELAY_MS = 800;

function sleep(ms: number) {
  return new Promise((r) => setTimeout(r, ms));
}

async function callRefresh(): Promise<TokenVO> {
  return post<TokenVO>('/auth/refresh', undefined, { skipAuth: true });
}

async function refreshOnce(): Promise<boolean> {
  try {
    const tok = await callRefresh();
    useSession.getState().setSession(tok.accessToken, tok.user);
    return true;
  } catch (e) {
    // REFRESH_RETRY：别的 tab 刚轮换过 Cookie。等它写回后用新 Cookie 最多再试一次（auth-api §Refresh 并发）。
    if (e instanceof ApiError && e.code === 'REFRESH_RETRY') {
      await sleep(REFRESH_RETRY_DELAY_MS);
      try {
        const tok = await callRefresh();
        useSession.getState().setSession(tok.accessToken, tok.user);
        return true;
      } catch {
        /* 仍失败：按未登录处理 */
      }
    }
    useSession.getState().clear();
    return false;
  }
}

/** 页面加载、新开 tab 或 401 时调用。并发调用只发一次请求。 */
export function refreshSession(): Promise<boolean> {
  if (inflight) return inflight;
  const run = () => refreshOnce();
  const locks = typeof navigator !== 'undefined' ? navigator.locks : undefined;
  inflight = (locks ? locks.request('llm-auth-refresh', run) : run()).finally(() => {
    inflight = null;
  });
  return inflight;
}
