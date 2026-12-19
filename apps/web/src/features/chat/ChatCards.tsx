import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import type { RecommendationResult } from '@/api/types';
import { parseWarning } from '@/lib/facets';
import { allergenLabel, modeLabel, sourceLabel } from '@/lib/labels';
import { formatDistance, formatMoney } from '@/lib/money';
import { formatDate } from '@/lib/time';

/** 提示卡（白底）/ 错误卡（pink-soft 底），14px 圆角（规范 §6.1） */
export function NoticeCard({
  title,
  children,
  actions,
  error = false,
  testId,
}: {
  title: string;
  children?: ReactNode;
  actions?: ReactNode;
  error?: boolean;
  testId?: string;
}) {
  return (
    <div
      className={error ? 'notice err' : 'notice'}
      role={error ? 'alert' : 'status'}
      data-testid={testId}
    >
      <div>
        <h4>{title}</h4>
        {children}
        {actions && <div className="acts">{actions}</div>}
      </div>
    </div>
  );
}

/** 推荐卡片：只有 Java 复核后的 result 才渲染；模型字段即使存在也不显示（ADR 0014） */
export function RecommendationCard({ r }: { r: RecommendationResult }) {
  const { t } = useTranslation();
  const subtotal = r.subtotal
    ? formatMoney({ amount: r.subtotal.amount, currency: r.subtotal.currency })
    : null;
  const dist = formatDistance(r.distanceMeters);
  const warnings = (r.warnings ?? []).map(parseWarning);
  return (
    <article className="card rec" aria-labelledby={`rec-${r.priceId}`} data-testid="rec-card">
      <div className="top">
        <h4 id={`rec-${r.priceId}`}>{r.dishName}</h4>
        {subtotal ? (
          <span className="price">{subtotal}</span>
        ) : (
          <span className="price-unknown">{t('common.priceUnknown')}</span>
        )}
      </div>
      <div className="src">
        {t('chat.rec.meta', {
          store: r.restaurantName,
          variant: r.variantLabel ?? r.variantKey ?? '',
          mode: modeLabel(r.mode),
        })}
        {dist && ` · ${dist}`}
      </div>
      {r.reason && <div className="why">{r.reason}</div>}
      {warnings.map((w) => {
        if ((w.kind === 'allergen' || w.kind === 'protein') && w.key)
          return (
            <div className="warnline" key={w.raw}>
              {t('chat.rec.unknownWarn', { name: allergenLabel(w.key) })}
            </div>
          );
        if (w.kind === 'guest')
          return (
            <div className="warnline" key={w.raw}>
              {t('chat.rec.guestWarn')}
            </div>
          );
        if (w.kind === 'spice')
          return (
            <div className="warnline" key={w.raw}>
              {t('chat.rec.spiceWarn')}
            </div>
          );
        if (w.kind === 'conflict')
          return (
            <div className="warnline" key={w.raw}>
              {t('chat.rec.conflictWarn')}
            </div>
          );
        return null;
      })}
      <div className="src">
        {t('chat.rec.source', { source: sourceLabel(r.channel), date: formatDate(r.observedAt) })}
      </div>
      <div className="acts">
        {r.dishId && (
          <Link className="btn sm primary" to={`/menu-items/${encodeURIComponent(r.dishId)}`}>
            {t('chat.rec.viewDish')}
          </Link>
        )}
        {r.restaurantId && (
          <Link className="btn sm" to={`/restaurants/${encodeURIComponent(r.restaurantId)}`}>
            {t('chat.rec.viewStore')}
          </Link>
        )}
      </div>
    </article>
  );
}

export function ResultBlock({ r }: { r: RecommendationResult }) {
  const { t } = useTranslation();
  return (
    <>
      {r.notice && (
        <p className="src" style={{ margin: 0 }} data-testid="rec-notice">
          {r.notice}
        </p>
      )}
      <p className="src" style={{ margin: 0 }}>
        {t('chat.verifiedCards')}
      </p>
      <div className="recs">
        <RecommendationCard r={r} />
      </div>
    </>
  );
}
