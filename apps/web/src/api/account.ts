import { get, post } from './http';
import type { AiUsage, Profile, TokenVO } from './types';

export type CodePurpose = 'REGISTER' | 'RESET_PASSWORD' | 'VERIFY_EMAIL';

/** Java `ApiResult<Void>` 的 data 恒为 null；成功与否只看 HTTP 状态与 code */
type Void = null;

export const authApi = {
  sendCode: (email: string, purpose: CodePurpose, turnstileToken: string) =>
    post<Void>(
      '/auth/email-codes',
      { email, purpose, turnstileToken },
      { skipAuth: purpose !== 'VERIFY_EMAIL' },
    ),
  register: (body: { email: string; password: string; code: string; turnstileToken: string }) =>
    post<TokenVO>('/auth/register', body, { skipAuth: true }),
  login: (body: { email: string; password: string; turnstileToken?: string }) =>
    post<TokenVO>('/auth/login', body, { skipAuth: true }),
  resetPassword: (body: {
    email: string;
    password: string;
    code: string;
    turnstileToken: string;
  }) => post<Void>('/auth/password/reset', body, { skipAuth: true }),
  verifyEmail: (code: string) => post<Void>('/auth/email/verify', { code }),
  logout: () => post<Void>('/auth/logout', undefined, { skipAuth: true }),
  me: () => get<Profile>('/me'),
  usage: () => get<AiUsage>('/me/ai-usage'),
};
