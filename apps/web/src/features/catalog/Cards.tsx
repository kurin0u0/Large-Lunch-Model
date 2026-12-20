import type { TFunction } from 'i18next';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import type { ItemVO, Mode, RestaurantVO } from '@/api/types';
import { classifyFacets, facetStatus, isPriceKnown, type FacetEntry } from '@/lib/facets';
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
import { dishLink, hasExclusions, type Exclusions } from './links';

/** 价格：已知用主色，未知用 ink-2 粗体“价格未知”，不显示 0（规范 P2、§5.3） */
export function Price({ item, suffix }: { item: ItemVO; suffix?: string }) {
  const { t } = useTranslation();
  if (!isPriceKnown(item)) return <span className="price-unknown">{t('common.priceUnknown')}</span>;
  const text = formatMoney(item.price);
  return <span className="price">{suffix ? `${text} ${suffix}` : text}</span>;
}

interface Chip {
  cls: 'ok' | 'maybe' | 'unk';
  text: string;
  key: string;
}

function chipFor(e: FacetEntry, t: TFunction): Chip {
  const name = allergenLabel(e.key);
  if (e.bucket === 'verified' && e.present === false)
    return { cls: 'ok', text: t('status.absentVerified', { name }), key: e.attr };
  if (e.bucket === 'verified')
    return { cls: 'maybe', text: t('status.containsVerified', { name }), key: e.attr };
  if (e.bucket === 'maybe') return { cls: 'maybe', text: t('status.maybe', { name }), key: e.attr };
  if (e.present === false)
    return { cls: 'unk', text: t('status.absentUnverified', { name }), key: e.attr };
  return { cls: 'unk', text: t('status.unknownItem', { name }), key: e.attr };
}

/**
 * 该规格上的过敏原 / 肉类状态 chip。
 * - 选了排除项：每一项都显示（含“未知”），不截断（规范 §5.2、P2-01）；
 * - 没选：只提示含 / 可能含 / 已核实不含，最多 4 个。
 */
export function AllergenChips({ item, exclude }: { item: ItemVO; exclude?: Exclusions }) {
  const { t } = useTranslation();
  let chips: Chip[];
  if (hasExclusions(exclude)) {
    chips = [
      ...exclude.allergens.map((k) => chipFor(facetStatus(item, 'allergen', k), t)),
      ...exclude.proteins.map((k) => chipFor(facetStatus(item, 'protein', k), t)),
    ];
  } else {
    chips = classifyFacets(item)
      .filter((e) => e.bucket !== 'unknown')
      .map((e) => chipFor(e, t))
      .slice(0, 4);
  }
  if (!chips.length) return null;
  return (
    <>
      {chips.map((c) => (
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
  exclude,
}: {
  r: RestaurantVO;
  mode: Mode;
  exclude: Exclusions;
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
          {p.nameZh && p.nameZh !== p.name && (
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
            <AllergenChips item={sample} exclude={exclude} />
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

export function DishCard({ item, exclude }: { item: ItemVO; exclude: Exclusions }) {
  const { t } = useTranslation();
  const dist = formatDistance(item.distanceMeters);
  const meta = [
    item.nameZh && item.nameZh !== item.dishName ? item.nameZh : null,
    item.variantLabel ?? item.variantKey,
    modeLabel(item.mode),
  ].filter(Boolean);
  return (
    <article className="card dcard" aria-labelledby={`d-${item.priceId}`}>
      <div className="top">
        <h3 id={`d-${item.priceId}`}>{item.dishName}</h3>
        <Price item={item} />
      </div>
      <div className="muted">{meta.join(' · ')}</div>
      <div className="meta">
        <AllergenChips item={item} exclude={exclude} />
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
          to={dishLink(item.dishId, item.priceId)}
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
