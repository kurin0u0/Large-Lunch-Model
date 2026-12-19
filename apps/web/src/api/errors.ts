/** 统一的接口错误：业务错误码 + HTTP 状态 + 是否可重试 + Retry-After 秒数 */
export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly retryable: boolean;
  readonly retryAfter: number | null;
  readonly data: unknown;

  constructor(opts: {
    code: string;
    status: number;
    message?: string;
    retryable?: boolean;
    retryAfter?: number | null;
    data?: unknown;
  }) {
    super(opts.message ?? opts.code);
    this.name = 'ApiError';
    this.code = opts.code;
    this.status = opts.status;
    this.retryable = opts.retryable ?? false;
    this.retryAfter = opts.retryAfter ?? null;
    this.data = opts.data;
  }
}

export const NETWORK_ERROR = 'NETWORK_ERROR';

export function isApiError(e: unknown): e is ApiError {
  return e instanceof ApiError;
}

export function parseRetryAfter(value: string | null | undefined, now = Date.now()): number | null {
  if (value == null || value === '') return null;
  const secs = Number(value);
  if (Number.isFinite(secs)) return Math.max(0, secs);
  const date = Date.parse(value);
  if (Number.isNaN(date)) return null;
  return Math.max(0, Math.round((date - now) / 1000));
}

/** 从任意响应体中解析错误；body 缺失时按 HTTP 状态兜底。 */
export function toApiError(status: number, body: unknown, retryAfter: string | null): ApiError {
  const b = (body ?? {}) as {
    code?: string;
    message?: string;
    retryable?: boolean;
    data?: unknown;
  };
  const fallback =
    status === 401
      ? 'AUTH_REQUIRED'
      : status === 404
        ? 'NOT_FOUND'
        : status === 413
          ? 'REQUEST_TOO_LARGE'
          : status >= 500
            ? 'SERVER_ERROR'
            : 'HTTP_' + status;
  return new ApiError({
    code: b.code && b.code !== 'OK' ? b.code : fallback,
    status,
    message: b.message,
    retryable: b.retryable ?? status >= 500,
    retryAfter: parseRetryAfter(retryAfter),
    data: b.data,
  });
}
