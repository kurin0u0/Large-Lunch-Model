import { useCountdown } from '@/lib/useCountdown';
import type { AuthErrorView } from './authErrors';

/** 限流倒计时中：提交和重发按钮一律禁用（P2-08） */
export function useRateLimited(view: AuthErrorView | null): boolean {
  return useCountdown(view?.retryUntil ?? null) > 0;
}
