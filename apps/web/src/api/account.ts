import { get, post } from './http';
import type { AiUsage, Profile, TokenVO } from './types';

export type CodePurpose = 'REGISTER' | 'RESET_PASSWORD' | 'VERIFY_EMAIL';

export const authApi = {
  sendCode: (email: string, purpose: CodePurpose, turnstileToken: string) =>
    post<boolean>(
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
  }) => post<boolean>('/auth/password/reset', body, { skipAuth: true }),
  verifyEmail: (code: string) => post<boolean>('/auth/email/verify', { code }),
  logout: () => post<boolean>('/auth/logout', undefined, { skipAuth: true }),
  me: () => get<Profile>('/me'),
  usage: () => get<AiUsage>('/me/ai-usage'),
};
