import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import type { ItemVO, Mode, RestaurantVO } from '@/api/types';
import { classifyFacets, isPriceKnown, unknownKeys } from '@/lib/facets';
import {
  allergenLabel,
  areaLabel,
  cuisineLabel,
  modeLabel,
  sourceLabel,
  venueTypeLabel,
} from '@/lib/labels';
import { formatDistance, formatMoney } from '@/lib/money';
import { formatDate } from '@/lib/time';
import { useNow } from '@/lib/useCountdown';

/** 价格：已知用主色，未知用 ink-2 粗体“价格未知”，不显示 0（规范 P2、§5.3） */
export function Price({ item, suffix }: { item: ItemVO; suffix?: string }) {
  const { t } = useTranslation();
  if (!isPriceKnown(item)) return <span className="price-unknown">{t('common.priceUnknown')}</span>;
  const text = formatMoney(item.price);
  return <span className="price">{suffix ? `${text} ${suffix}` : text}</span>;
}

/** 已选排除项在该规格上的状态 chip */
export function AllergenChips({ item, selected }: { item: ItemVO; selected?: string[] }) {
  const { t } = useTranslation();
  const entries = classifyFacets(item);
  const unknown = new Set(unknownKeys(item.warnings));
  const chips: { cls: string; text: string; key: string }[] = [];
  for (const e of entries) {
    if (selected && selected.length && !selected.includes(e.key)) continue;
    const name = allergenLabel(e.key);
    if (e.bucket === 'verified' && e.present === false)
      chips.push({ cls: 'ok', text: t('status.absentVerified', { name }), key: e.attr });
    else if (e.bucket === 'verified' && e.present)
      chips.push({ cls: 'ok', text: t('status.containsVerified', { name }), key: e.attr });
    else if (e.bucket === 'maybe')
      chips.push({ cls: 'maybe', text: t('status.maybe', { name }), key: e.attr });
  }
  for (const k of unknown)
    chips.push({
      cls: 'unk',
      text: t('status.unknownItem', { name: allergenLabel(k) }),
      key: `u-${k}`,
    });
  if (!chips.length) return null;
  return (
    <>
      {chips.slice(0, 4).map((c) => (
        <span key={c.key} className={`st ${c.cls}`}>
          {c.text}
        </span>
      ))}
    </>
  );
}

function thumbChar(name: string, zh?: string | null) {
  return (zh || name).trim().slice(0, 1).toUpperCase();
}

export function RestaurantCard({
  r,
  mode,
  selected,
}: {
  r: RestaurantVO;
  mode: Mode;
  selected: string[];
}) {
  const { t } = useTranslation();
  const p = r.profile;
  const dist = formatDistance(r.distanceMeters);
  const now = useNow(false);
  const hoursOld = r.hoursObservedAt ? now - Date.parse(r.hoursObservedAt) > 90 * 86_400_000 : true;
  const sample = r.sample;
  return (
    <article className="card result" aria-labelledby={`r-${p.restaurantId}`}>
      <div className="thumb" aria-hidden="true">
        {thumbChar(p.name, p.nameZh)}
      </div>
      <div>
        <h3 id={`r-${p.restaurantId}`}>
          {p.name}{' '}
          {p.nameZh && (
            <span className="muted" style={{ fontWeight: 400 }}>
              {p.nameZh}
            </span>
          )}
        </h3>
        <div className="meta">
          <span>
            {areaLabel(p.area)} · {dist ?? t('common.distanceUnknown')}
          </span>
          {p.venueType && <span className="tag">{venueTypeLabel(p.venueType)}</span>}
          {p.cuisine && <span className="tag">{cuisineLabel(p.cuisine)}</span>}
          <span className={p.dineIn ? 'st ok' : 'st unk'}>
            {p.dineIn ? t('status.dineIn') : t('status.dineInUnknown')}
          </span>
          <span className={p.delivery ? 'st ok' : 'st unk'}>
            {p.delivery ? t('status.delivery') : t('status.deliveryUnknown')}
          </span>
          {r.openingStatus === 'OPEN' && <span className="st ok">{t('status.open')}</span>}
          {r.openingStatus === 'HOURS_UNKNOWN' && (
            <span className="st unk">{t('status.hoursUnknown')}</span>
          )}
          {r.openingStatus === 'CLOSED' && <span className="tag">{t('status.closed')}</span>}
        </div>
        {sample && r.matchCount != null && r.matchCount > 0 && (
          <div className="match">
            {t('search.matchCount', { count: r.matchCount })} <b>{sample.dishName}</b>{' '}
            {sample.variantLabel} <Price item={sample} />{' '}
            <AllergenChips item={sample} selected={selected} />
          </div>
        )}
        <div className="src" style={{ marginTop: 6 }}>
          {t('search.sourceLine', {
            source: mode === 'DELIVERY' ? sourceLabel('UBER_EATS') : sourceLabel('GOOGLE_MAPS'),
            date: formatDate(p.observedAt),
          })}
          {' · '}
          {hoursOld
            ? t('search.hoursStale')
            : t('search.hoursObserved', { date: formatDate(r.hoursObservedAt) })}
          {r.distanceMeters == null && ` · ${t('search.noCoords')}`}
        </div>
      </div>
      <Link
        className="btn sm go"
        to={`/restaurants/${encodeURIComponent(p.restaurantId)}`}
        aria-label={`${t('common.view')} ${p.name}`}
      >
        {t('common.view')}
      </Link>
    </article>
  );
}

export function DishCard({ item, selected }: { item: ItemVO; selected: string[] }) {
  const { t } = useTranslation();
  const dist = formatDistance(item.distanceMeters);
  return (
    <article className="card dcard" aria-labelledby={`d-${item.priceId}`}>
      <div className="top">
        <h3 id={`d-${item.priceId}`}>{item.dishName}</h3>
        <Price item={item} />
      </div>
      <div className="muted">
        {t('search.dishMeta', {
          zh: item.nameZh ?? item.dishName,
          variant: item.variantLabel ?? item.variantKey,
          channel: modeLabel(item.mode),
        })}
      </div>
      <div className="meta">
        <AllergenChips item={item} selected={selected} />
      </div>
      <div className="src">
        {t('search.dishSrc', {
          store: item.restaurantName,
          distance: dist ?? t('common.distanceUnknown'),
          source: sourceLabel(item.channel),
          date: formatDate(item.observedAt),
        })}
      </div>
      <div className="acts">
        <Link
          className="btn sm primary"
          to={`/menu-items/${encodeURIComponent(item.dishId)}`}
          aria-label={`${t('search.viewDish')} ${item.dishName}`}
        >
          {t('search.viewDish')}
        </Link>
        <Link
          className="btn sm"
          to={`/restaurants/${encodeURIComponent(item.restaurantId)}`}
          aria-label={`${t('search.viewStore')} ${item.restaurantName}`}
        >
          {t('search.viewStore')}
        </Link>
      </div>
    </article>
  );
}
