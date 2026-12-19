import { ApiError, parseRetryAfter, toApiError } from '../errors';

describe('parseRetryAfter', () => {
  it('秒数', () => expect(parseRetryAfter('30')).toBe(30));
  it('HTTP 日期', () => {
    const now = Date.parse('2026-12-19T00:00:00Z');
    expect(parseRetryAfter('Sat, 19 Dec 2026 00:01:00 GMT', now)).toBe(60);
  });
  it('空和非法', () => {
    expect(parseRetryAfter(null)).toBeNull();
    expect(parseRetryAfter('soon')).toBeNull();
  });
});

describe('toApiError', () => {
  it('优先用业务码', () => {
    const e = toApiError(429, { code: 'USER_RATE_LIMITED', retryable: true }, '12');
    expect(e).toBeInstanceOf(ApiError);
    expect(e).toMatchObject({
      code: 'USER_RATE_LIMITED',
      status: 429,
      retryable: true,
      retryAfter: 12,
    });
  });
  it.each([
    [401, 'AUTH_REQUIRED', false],
    [404, 'NOT_FOUND', false],
    [413, 'REQUEST_TOO_LARGE', false],
    [502, 'SERVER_ERROR', true],
    [418, 'HTTP_418', false],
  ])('无响应体时按 %s 兜底', (status, code, retryable) => {
    expect(toApiError(status, undefined, null)).toMatchObject({ code, retryable });
  });
});
