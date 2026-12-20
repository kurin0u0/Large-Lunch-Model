import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { formatWait } from '@/lib/time';
import { useCountdown } from '@/lib/useCountdown';
import type { AuthErrorView } from './authErrors';

/** 账号表单的错误提示条。限流时等待时间实时倒计时，到点后改成“现在可以再试了”（P2-08） */
export function Banner({ view, extra }: { view: AuthErrorView | null; extra?: ReactNode }) {
  const { t } = useTranslation();
  const left = useCountdown(view?.retryUntil ?? null);
  if (!view?.banner) return null;
  return (
    <div className="banner err" role="alert">
      {view.banner}
      {view.retryUntil != null && (
        <span className="num" data-testid="rate-wait">
          {' '}
          {left > 0 ? t('auth.rateWait', { wait: formatWait(left) }) : t('auth.rateReady')}
        </span>
      )}
      {extra}
    </div>
  );
}
