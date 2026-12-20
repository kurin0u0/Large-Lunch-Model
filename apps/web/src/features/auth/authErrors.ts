import i18n from '@/i18n';
import { isApiError } from '@/api/errors';

export interface AuthErrorView {
  code: string;
  /** 表单顶部提示条文案；行内错误时为 null */
  banner: string | null;
  /** 行内错误所在字段 */
  field?: 'code' | 'password';
  inline?: string;
  retryAfter?: number | null;
  /** 可再次提交的时间点（毫秒），在事件处理时算好；提示条与提交按钮都按它倒计时（P2-08） */
  retryUntil?: number | null;
}

/** 账号错误 → 界面（规范 §6.3） */
export function authErrorView(err: unknown, context: 'login' | 'code' | 'submit'): AuthErrorView {
  if (!isApiError(err)) return { code: 'UNKNOWN', banner: i18n.t('auth.errors.generic') };
  const t = (k: string, o: Record<string, unknown> = {}) => i18n.t(`auth.errors.${k}`, o);
  switch (err.code) {
    case 'AUTH_RATE_LIMITED': {
      // 等待时间不写进固定文案，由提示条按 retryUntil 实时倒计时，到点后改成“现在可以再试”
      const wait = err.retryAfter ?? 60;
      return {
        code: err.code,
        banner: context === 'code' ? t('AUTH_RATE_LIMITED_CODE') : t('AUTH_RATE_LIMITED'),
        retryAfter: wait,
        retryUntil: Date.now() + wait * 1000,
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

/**
 * 与 Java Credentials.strong 一致（P3-01）：至少 8 个 Unicode code point、UTF-8 不超过 72 字节、
 * 至少一个字母（Character.isLetter = \p{L}）和一个十进制数字（Character.isDigit = \p{Nd}），不含 NUL。
 */
export function passwordOk(pw: string): boolean {
  return (
    Array.from(pw).length >= 8 &&
    new TextEncoder().encode(pw).length <= 72 &&
    /\p{L}/u.test(pw) &&
    /\p{Nd}/u.test(pw) &&
    !pw.includes('\u0000')
  );
}
