import { useEffect, useLayoutEffect, useMemo, useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';
import { catalogApi } from '@/api/catalog';
import { isApiError } from '@/api/errors';
import type { ItemVO, RestaurantVO } from '@/api/types';
import { Icon } from '@/components/Icon';
import { EmptyBlock, LoadingCards } from '@/components/StateBlocks';
import { Mascot } from '@/features/persona/Mascot';
import { isPriceKnown } from '@/lib/facets';
import { areaLabel, cuisineLabel, venueTypeLabel } from '@/lib/labels';
import { formatDistance, formatMoney } from '@/lib/money';
import { addDays, formatDate, formatDateTime } from '@/lib/time';
import { lastSearch, menuState, rememberMenu } from '@/stores/nav';
import { usePrefs } from '@/stores/prefs';
import { AllergenChips } from './Cards';
import { deliveryFee } from './fees';
import { filtersFromSearch } from './filters';

export function ModeActions({ r, compact = false }: { r: RestaurantVO; compact?: boolean }) {
  const { t } = useTranslation();
  const mode = usePrefs((s) => s.mode);
  const fee = deliveryFee(r);
  if (mode === 'DINE_IN') {
    return r.profile.mapsUrl ? (
      <a className="btn primary" href={r.profile.mapsUrl} target="_blank" rel="noreferrer noopener">
        <Icon name="pin" />
        {t('restaurant.navigate')}
      </a>
    ) : null;
  }
  return (
    <>
      {r.profile.deliveryUrl ? (
        <a
          className="btn primary"
          href={r.profile.deliveryUrl}
          target="_blank"
          rel="noreferrer noopener"
        >
          <Icon name="external" />
          {t('restaurant.goPlatform', { platform: 'Uber Eats' })}
        </a>
      ) : (
        <span className="src">{t('restaurant.noPlatform')}</span>
      )}
      {!compact && (
        <span className="src">
          {fee.known
            ? t('restaurant.feesKnown', { amount: fee.text })
            : t('restaurant.feesUnknown')}
        </span>
      )}
    </>
  );
}

interface DishGroup {
  dishId: string;
  first: ItemVO;
  variants: ItemVO[];
}

function groupByDish(items: ItemVO[]): DishGroup[] {
  const map = new Map<string, DishGroup>();
  for (const i of items) {
    if (i.priceCondition === 'ADDON_SIDE') continue;
    const g = map.get(i.dishId);
    if (g) g.variants.push(i);
    else map.set(i.dishId, { dishId: i.dishId, first: i, variants: [i] });
  }
  return [...map.values()];
}

function GroupPrice({ g }: { g: DishGroup }) {
  const { t } = useTranslation();
  const known = g.variants
    .filter(isPriceKnown)
    .sort((a, b) => Number(a.price?.amount) - Number(b.price?.amount));
  if (!known.length) return <div className="price-unknown">{t('common.priceUnknown')}</div>;
  const min = formatMoney(known[0]?.price);
  return (
    <div className="price">
      {g.variants.length > 1 ? t('restaurant.from', { price: min }) : min}
    </div>
  );
}

export function RestaurantPage() {
  const { id = '' } = useParams();
  const { t } = useTranslation();
  const mode = usePrefs((s) => s.mode);
  const agent = usePrefs((s) => s.agent);
  const saved = menuState(id);
  const [qInput, setQInput] = useState(saved.q);
  const [q, setQ] = useState(saved.q);
  const [cat, setCat] = useState<string | null>(null);
  const search = useMemo(() => filtersFromSearch(new URLSearchParams(lastSearch())), []);

  const rest = useQuery({
    queryKey: ['restaurant', id, mode],
    queryFn: () => catalogApi.restaurant(id, { mode }),
  });
  const menuParams = {
    mode,
    q: q || undefined,
    allergens: search.allergens.join(',') || undefined,
    allergenMode: search.allergenMode === 'STRICT' ? 'STRICT' : undefined,
  };
  const menu = useQuery({
    queryKey: ['menu', id, menuParams],
    queryFn: () => catalogApi.menu(id, menuParams),
    enabled: rest.isSuccess,
  });

  // 记住店内搜索词与滚动位置，从菜品详情返回时恢复
  useEffect(() => {
    const onScroll = () => rememberMenu(id, q, window.scrollY);
    rememberMenu(id, q, window.scrollY);
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, [id, q]);
  useLayoutEffect(() => {
    if (menu.isSuccess && saved.scrollY > 0) window.scrollTo(0, saved.scrollY);
    // 只在首次拿到菜单时恢复一次
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [menu.isSuccess]);

  if (rest.isPending)
    return (
      <div className="wrap">
        <LoadingCards text={t('restaurant.loading')} />
      </div>
    );
  if (rest.isError) {
    const notFound = isApiError(rest.error) && rest.error.status === 404;
    return (
      <div className="wrap">
        <EmptyBlock
          error={!notFound}
          title={notFound ? t('restaurant.notFoundTitle') : t('search.errorTitle')}
          actions={
            notFound ? (
              <Link className="btn sm" to={`/search?${lastSearch()}`}>
                {t('common.backToSearch')}
              </Link>
            ) : (
              <button className="btn sm primary" type="button" onClick={() => void rest.refetch()}>
                {t('common.retry')}
              </button>
            )
          }
        >
          {!notFound && <p>{t('search.errorBody')}</p>}
        </EmptyBlock>
      </div>
    );
  }

  const r = rest.data;
  const p = r.profile;
  const groups = groupByDish(menu.data?.items ?? []);
  const cats = new Map<string, number>();
  for (const g of groups)
    cats.set(g.first.dishType ?? 'OTHER', (cats.get(g.first.dishType ?? 'OTHER') ?? 0) + 1);
  const shown = cat ? groups.filter((g) => (g.first.dishType ?? 'OTHER') === cat) : groups;
  const fee = deliveryFee(r);
  const rev = r.catalogRevision ?? '—';
  const menuObserved = menu.data?.items.find((i) => i.observedAt)?.observedAt ?? p.observedAt;

  const submitQ = (e: FormEvent) => {
    e.preventDefault();
    setQ(qInput.trim());
  };

  const menuBody = () => {
    if (menu.isPending)
      return (
        <p className="src" role="status">
          {t('restaurant.loadingMenu')}
        </p>
      );
    if (menu.isError)
      return (
        <EmptyBlock
          error
          title={t('restaurant.menuErrorTitle')}
          actions={
            <button className="btn sm primary" type="button" onClick={() => void menu.refetch()}>
              {t('common.retry')}
            </button>
          }
        >
          <p>{t('search.errorBody')}</p>
        </EmptyBlock>
      );
    if (!groups.length) {
      const reason = menu.data.emptyReason;
      if (reason === 'STRICT_NO_VERIFIED_DATA')
        return (
          <EmptyBlock title={t('restaurant.menuStrictTitle')}>
            <p>{t('restaurant.menuStrictBody')}</p>
          </EmptyBlock>
        );
      if (reason === 'REQUIRED_OPTIONS_UNKNOWN')
        return (
          <EmptyBlock title={t('restaurant.menuOptionsTitle')}>
            <p>{t('restaurant.menuOptionsBody')}</p>
          </EmptyBlock>
        );
      return (
        <EmptyBlock title={t('restaurant.menuEmptyTitle')}>
          <p>{t('restaurant.menuEmptyBody')}</p>
        </EmptyBlock>
      );
    }
    return (
      <div className="card" style={{ padding: '4px 16px' }}>
        {shown.map((g) => (
          <Link
            key={g.dishId}
            className="menu-item"
            to={`/menu-items/${encodeURIComponent(g.dishId)}`}
          >
            <div>
              <b>{g.first.dishName}</b>
              <div className="src">
                {[g.first.nameZh, g.variants.map((v) => v.variantLabel ?? v.variantKey).join(' / ')]
                  .filter(Boolean)
                  .join(' · ')}{' '}
                <AllergenChips
                  item={g.first}
                  selected={search.allergens.length ? search.allergens : undefined}
                />
              </div>
            </div>
            <GroupPrice g={g} />
          </Link>
        ))}
      </div>
    );
  };

  return (
    <div className="wrap">
      <div className="crumb">
        <Link to={`/search?${lastSearch()}`}>{t('restaurant.back')}</Link>
        {t('restaurant.backNote')}
      </div>
      <div className="store-head">
        <div>
          <h1 className="h-serif">
            {p.name}{' '}
            {p.nameZh && (
              <span className="muted" style={{ fontWeight: 600, fontSize: 22 }}>
                {p.nameZh}
              </span>
            )}
          </h1>
          <div className="meta" style={{ marginTop: 8 }}>
            {p.address && <span>{p.address}</span>}
            {p.area && <span className="tag">{areaLabel(p.area)}</span>}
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
          <div className="src" style={{ marginTop: 4 }}>
            {r.hoursObservedAt
              ? t('restaurant.hoursValid', {
                  observed: formatDate(r.hoursObservedAt),
                  until: formatDate(addDays(r.hoursObservedAt, 90)),
                })
              : t('restaurant.hoursNone')}
          </div>
        </div>
        <div className="head-act">
          <ModeActions r={r} />
        </div>
      </div>
      <div className="two">
        <div>
          <div className="row-wrap">
            <h2 className="h-serif" style={{ margin: 0, fontSize: 22 }}>
              {mode === 'DINE_IN' ? t('restaurant.menuDineIn') : t('restaurant.menuDelivery')}
            </h2>
            <span className="src">
              {mode === 'DINE_IN'
                ? t('restaurant.menuSrcDineIn', { date: formatDate(menuObserved), rev })
                : t('restaurant.menuSrcDelivery', { date: formatDate(menuObserved) })}
            </span>
          </div>
          <form
            className="search"
            role="search"
            style={{ marginTop: 12, boxShadow: 'none' }}
            onSubmit={submitQ}
          >
            <label className="vh" htmlFor="menu-q">
              {t('restaurant.menuSearch')}
            </label>
            <input
              id="menu-q"
              value={qInput}
              placeholder={t('restaurant.menuSearch')}
              onChange={(e) => setQInput(e.target.value)}
            />
            <button type="submit">{t('restaurant.menuSearchBtn')}</button>
          </form>
          {cats.size > 1 && (
            <div className="cats">
              <button
                type="button"
                className={cat == null ? 'chip on' : 'chip'}
                aria-pressed={cat == null}
                onClick={() => setCat(null)}
              >
                {t('restaurant.allCats', { count: groups.length })}
              </button>
              {[...cats.entries()].map(([k, n]) => (
                <button
                  key={k}
                  type="button"
                  className={cat === k ? 'chip on' : 'chip'}
                  aria-pressed={cat === k}
                  onClick={() => setCat(k)}
                >
                  {t(`dishType.${k}`, { defaultValue: k })} · {n}
                </button>
              ))}
            </div>
          )}
          {menuBody()}
        </div>
        <aside style={{ display: 'flex', flexDirection: 'column', gap: 22, paddingTop: 22 }}>
          <section
            className="card ai-card"
            aria-label={t('restaurant.aiTag')}
            data-testid="ai-overview"
          >
            <div className="avatar">
              <Mascot agent={agent} kind="avatar" />
            </div>
            <div className="row-wrap">
              <span className="st ai">{t('restaurant.aiTag')}</span>
              <span className="src">
                {t('restaurant.aiBy', { name: t(`persona.agents.${agent}.name`) })}
              </span>
            </div>
            {r.overviewStatus === 'READY' && r.overview ? (
              <div>
                <p style={{ margin: '12px 0 8px' }}>{r.overview.text[0]}</p>
                {r.overview.text.length > 1 && (
                  <ul style={{ margin: '0 0 10px', paddingLeft: 18, fontSize: 14 }}>
                    {r.overview.text.slice(1, 4).map((x) => (
                      <li key={x}>{x}</li>
                    ))}
                  </ul>
                )}
                <div className="src">
                  {t('restaurant.aiMeta', {
                    at: formatDateTime(r.overview.generatedAt),
                    rev: r.overview.catalogRevision,
                  })}
                  {' · '}
                  {t('restaurant.aiSources', { count: r.overview.sources.length })}
                </div>
              </div>
            ) : (
              <div>
                <p style={{ margin: '12px 0 6px' }}>{t('restaurant.notReady1')}</p>
                <p className="src" style={{ margin: 0 }}>
                  {t('restaurant.notReady2')}
                </p>
              </div>
            )}
          </section>
          <div className="card" style={{ padding: 16 }}>
            <dl className="facts" style={{ margin: 0 }}>
              <dt>{t('restaurant.factDineIn')}</dt>
              <dd>
                {p.dineIn ? (
                  <span className="st ok">{t('restaurant.factDineInOk')}</span>
                ) : (
                  <span className="st unk">{t('status.dineInUnknown')}</span>
                )}{' '}
                {t('restaurant.factDineInNote')}
              </dd>
              <dt>{t('restaurant.factPlatform')}</dt>
              <dd>{p.deliveryUrl ? t('restaurant.factPlatformOk') : t('common.unknown')}</dd>
              <dt>{t('restaurant.factFees')}</dt>
              <dd>
                {fee.known
                  ? t('restaurant.factFeesKnown', { amount: fee.text, date: formatDate(fee.at) })
                  : t('restaurant.factFeesUnknown')}
              </dd>
              <dt>{t('restaurant.factDistance')}</dt>
              <dd className="num">
                {formatDistance(r.distanceMeters)
                  ? t('restaurant.factDistanceVal', { distance: formatDistance(r.distanceMeters) })
                  : t('common.distanceUnknown')}
              </dd>
              <dt>{t('restaurant.factSource')}</dt>
              <dd>{formatDate(p.observedAt)}</dd>
            </dl>
          </div>
        </aside>
      </div>
    </div>
  );
}
