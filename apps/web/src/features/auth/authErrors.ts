import i18n from '@/i18n';
import { isApiError } from '@/api/errors';
import { formatWait } from '@/lib/time';

export interface AuthErrorView {
  code: string;
  /** 表单顶部提示条文案；行内错误时为 null */
  banner: string | null;
  /** 行内错误所在字段 */
  field?: 'code' | 'password';
  inline?: string;
  retryAfter?: number | null;
  /** 可再次提交的时间点（毫秒），在事件处理时算好 */
  retryUntil?: number | null;
}

/** 账号错误 → 界面（规范 §6.3） */
export function authErrorView(err: unknown, context: 'login' | 'code' | 'submit'): AuthErrorView {
  if (!isApiError(err)) return { code: 'UNKNOWN', banner: i18n.t('auth.errors.generic') };
  const t = (k: string, o: Record<string, unknown> = {}) => i18n.t(`auth.errors.${k}`, o);
  switch (err.code) {
    case 'AUTH_RATE_LIMITED': {
      const wait = formatWait(err.retryAfter ?? 60);
      return {
        code: err.code,
        banner:
          context === 'code'
            ? t('AUTH_RATE_LIMITED_CODE', { wait })
            : t('AUTH_RATE_LIMITED', { wait }),
        retryAfter: err.retryAfter ?? 60,
        retryUntil: Date.now() + (err.retryAfter ?? 60) * 1000,
      };
    }
    case 'INVALID_VERIFICATION_CODE':
    case 'VERIFICATION_CODE_EXPIRED':
      return { code: err.code, banner: null, field: 'code', inline: t(err.code) };
    case 'WEAK_PASSWORD':
      return { code: err.code, banner: null, field: 'password', inline: t(err.code) };
    case 'EMAIL_DELIVERY_UNAVAILABLE':
    case 'BOT_VERIFICATION_FAILED':
    case 'INVALID_CREDENTIALS':
    case 'EMAIL_ALREADY_REGISTERED':
    case 'BOT_VERIFICATION_UNAVAILABLE':
      return { code: err.code, banner: t(err.code) };
    default:
      return { code: err.code, banner: t('generic') };
  }
}

export const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** 后端规则：至少 8 个字符，同时有字母与数字，UTF-8 ≤ 72 字节 */
export function passwordOk(pw: string): boolean {
  return (
    pw.length >= 8 &&
    /[A-Za-z]/.test(pw) &&
    /\d/.test(pw) &&
    new TextEncoder().encode(pw).length <= 72
  );
}
