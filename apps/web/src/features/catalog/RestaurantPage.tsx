import type { TFunction } from 'i18next';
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
import { cheapestOrdinary, facetSignature, isPriceKnown } from '@/lib/facets';
import {
  areaLabel,
  cuisineLabel,
  dishTypeLabel,
  feeLabel,
  priceConditionLabel,
  venueTypeLabel,
} from '@/lib/labels';
import { formatDistance, formatMoney } from '@/lib/money';
import { addDays, formatDate, formatDateTime } from '@/lib/time';
import { safeExternalUrl } from '@/lib/url';
import { lastSearch, menuState, rememberMenu } from '@/stores/nav';
import { usePrefs } from '@/stores/prefs';
import { AllergenChips } from './Cards';
import { dishLink, hasExclusions, type Exclusions } from './links';
import { feeLines, type FeeLine } from './fees';
import { dishConditionParams, filtersFromSearch, REFERENCE_POINT } from './filters';
import { catalogKeys } from './queries';
import { PAGE_SIZE, useCursorPages } from './useCatalogList';

/** 另计费用逐项：“配送费 AUD 4.99 · 服务费 未知 · 小额订单费 未知” */
function feeText(lines: FeeLine[], t: TFunction) {
  return lines
    .map((f) =>
      f.known
        ? t('restaurant.feeKnown', { name: feeLabel(f.type), amount: f.text })
        : t('restaurant.feeUnknown', { name: feeLabel(f.type) }),
    )
    .join(' · ');
}

/** 门店主行动：堂食打开地图、外卖前往平台；外链只放行 Java 白名单内的 https 地址 */
export function ModeActions({ r, compact = false }: { r: RestaurantVO; compact?: boolean }) {
  const { t } = useTranslation();
  const mode = usePrefs((s) => s.mode);
  if (mode === 'DINE_IN') {
    const maps = safeExternalUrl(r.profile.mapsUrl, 'maps');
    return maps ? (
      <a className="btn primary" href={maps} target="_blank" rel="noreferrer noopener">
        <Icon name="pin" />
        {t('restaurant.navigate')}
      </a>
    ) : (
      <span className="src">{t('restaurant.noMaps')}</span>
    );
  }
  const delivery = safeExternalUrl(r.profile.deliveryUrl, 'delivery');
  const lines = feeLines(r);
  return (
    <>
      {delivery ? (
        <a className="btn primary" href={delivery} target="_blank" rel="noreferrer noopener">
          <Icon name="external" />
          {t('restaurant.goPlatform', { platform: 'Uber Eats' })}
        </a>
      ) : (
        <span className="src">{t('restaurant.noPlatform')}</span>
      )}
      {!compact && (
        <span className="src">
          {lines.length
            ? t('restaurant.feesLine', { list: feeText(lines, t) })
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
    const g = map.get(i.dishId);
    if (g) g.variants.push(i);
    else map.set(i.dishId, { dishId: i.dishId, first: i, variants: [i] });
  }
  return [...map.values()];
}

/** 起价只用普通报价（标准价、访客价、分时价，不含会员价、优惠价、加料、未知价）（P2-03） */
function GroupPrice({ g }: { g: DishGroup }) {
  const { t } = useTranslation();
  const addon = g.first.dishType === 'ADDON_SIDE';
  const ordinary = cheapestOrdinary(g.variants);
  if (ordinary && !addon) {
    const money = formatMoney(ordinary.price);
    return (
      <div className="price">
        {g.variants.length > 1 ? t('restaurant.from', { price: money }) : money}
        {ordinary.freshness === 'STALE' && (
          <span className="src"> {t('restaurant.priceStale')}</span>
        )}
      </div>
    );
  }
  const known = g.variants.find(isPriceKnown);
  if (known && addon)
    return <div className="price">{t('dish.addon', { price: formatMoney(known.price) })}</div>;
  if (known)
    return (
      <div className="price-cond">
        {priceConditionLabel(known.priceCondition, known.evidence, known.priceStatus)}{' '}
        {formatMoney(known.price)}
      </div>
    );
  return <div className="price-unknown">{t('common.priceUnknown')}</div>;
}

/** 菜单来源行的观测时间：所有已加载报价的最早—最晚日期（不同报价日期可能不同，P2-04） */
function observedRange(items: ItemVO[]): { from: string; to: string } | null {
  const dates = items
    .map((i) => i.observedAt)
    .filter((x): x is string => Boolean(x))
    .map((x) => formatDate(x))
    .sort();
  if (!dates.length) return null;
  return { from: dates[0] as string, to: dates[dates.length - 1] as string };
}

export function RestaurantPage() {
  const { id = '' } = useParams();
  // 换门店时整页重新挂载，店内搜索词、分类不会带到另一家店（Antigravity P2-2）
  return <RestaurantView key={id} id={id} />;
}

function RestaurantView({ id }: { id: string }) {
  const { t } = useTranslation();
  const mode = usePrefs((s) => s.mode);
  const agent = usePrefs((s) => s.agent);
  const saved = menuState(id);
  const [qInput, setQInput] = useState(saved.q);
  const [q, setQ] = useState(saved.q);
  const [cat, setCat] = useState<string | null>(null);
  const search = useMemo(() => filtersFromSearch(new URLSearchParams(lastSearch())), []);
  const exclude: Exclusions = { allergens: search.allergens, proteins: search.proteins };

  // 门店资料不带 mode：门店不支持当前 mode 时 Java 会按筛选返回 404，不能当成“已下架”（P1-04）。
  // 带参考点以拿到直线距离。
  const rest = useQuery({
    queryKey: catalogKeys.restaurant(id),
    queryFn: () => catalogApi.restaurant(id, { near: REFERENCE_POINT }),
  });
  const menuParams = useMemo(
    () => ({ mode, q: q || undefined, ...dishConditionParams(search) }),
    [mode, q, search],
  );
  const menu = useCursorPages<ItemVO>(
    catalogKeys.menu(id, menuParams),
    (cursor) => catalogApi.menu(id, { ...menuParams, limit: PAGE_SIZE.full, cursor }),
    rest.isSuccess,
  );

  // 记住店内搜索词与滚动位置，从菜品详情返回时恢复
  useEffect(() => {
    const onScroll = () => rememberMenu(id, q, window.scrollY);
    rememberMenu(id, q, window.scrollY);
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, [id, q]);
  const menuReady = menu.query.isSuccess;
  useLayoutEffect(() => {
    if (menuReady && saved.scrollY > 0) window.scrollTo(0, saved.scrollY);
    // 只在首次拿到菜单时恢复一次
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [menuReady]);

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
          testId={notFound ? 'restaurant-notfound' : 'restaurant-error'}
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
  const supported = mode === 'DINE_IN' ? p.dineIn === true : p.delivery === true;
  const groups = groupByDish(menu.items);
  const cats = new Map<string, number>();
  for (const g of groups)
    cats.set(g.first.dishType ?? 'OTHER', (cats.get(g.first.dishType ?? 'OTHER') ?? 0) + 1);
  const activeCat = cat && cats.has(cat) ? cat : null;
  const shown = activeCat
    ? groups.filter((g) => (g.first.dishType ?? 'OTHER') === activeCat)
    : groups;
  const lines = feeLines(r);
  const rev = r.catalogRevision ?? '—';
  const range = observedRange(menu.items);
  const menuDate = range
    ? range.from === range.to
      ? range.from
      : t('restaurant.dateRange', range)
    : formatDate(p.observedAt);

  const submitQ = (e: FormEvent) => {
    e.preventDefault();
    setQ(qInput.trim());
  };

  const menuBody = () => {
    const mq = menu.query;
    if (!supported)
      return (
        <EmptyBlock testId="menu-unsupported" title={t('restaurant.modeUnsupportedTitle')}>
          <p>{t('restaurant.modeUnsupportedBody')}</p>
        </EmptyBlock>
      );
    if (mq.isPending)
      return (
        <p className="src" role="status">
          {t('restaurant.loadingMenu')}
        </p>
      );
    if (mq.isError && !groups.length)
      return (
        <EmptyBlock
          error
          title={t('restaurant.menuErrorTitle')}
          actions={
            <button className="btn sm primary" type="button" onClick={() => void mq.refetch()}>
              {t('common.retry')}
            </button>
          }
        >
          <p>{t('search.errorBody')}</p>
        </EmptyBlock>
      );
    if (!groups.length) {
      const reason = menu.first?.emptyReason;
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
      <>
        {menu.changed && (
          <div className="banner" role="status">
            {t('search.dataChanged')}
          </div>
        )}
        <div className="card" style={{ padding: '4px 16px' }}>
          {shown.map((g) => {
            // 人工核实按规格记录：规格之间过敏原不同就不拿第一条代表全部（P0-04）
            const differ = new Set(g.variants.map(facetSignature)).size > 1;
            return (
              <Link
                key={g.dishId}
                className="menu-item"
                to={dishLink(g.dishId, g.variants.length === 1 ? g.first.priceId : null)}
              >
                <div>
                  <b>{g.first.dishName}</b>
                  <div className="src">
                    {[
                      g.first.nameZh && g.first.nameZh !== g.first.dishName ? g.first.nameZh : null,
                      g.variants.map((v) => v.variantLabel ?? v.variantKey).join(' / '),
                    ]
                      .filter(Boolean)
                      .join(' · ')}{' '}
                    {differ ? (
                      <span className="st unk">{t('restaurant.variantsDiffer')}</span>
                    ) : (
                      <AllergenChips
                        item={g.first}
                        exclude={hasExclusions(exclude) ? exclude : undefined}
                      />
                    )}
                  </div>
                </div>
                <GroupPrice g={g} />
              </Link>
            );
          })}
        </div>
        <div className="pager">
          {mq.hasNextPage && (
            <button
              className="btn sm"
              type="button"
              onClick={() => void menu.loadMore()}
              disabled={mq.isFetchingNextPage}
            >
              {t('search.loadMore')}
            </button>
          )}
          <span className="src" role="status">
            {t('restaurant.menuShown', { count: groups.length })}
          </span>
        </div>
        {mq.isError && !menu.changed && (
          <div className="banner err" role="alert">
            {t('search.errorBody')}{' '}
            <button className="btn sm" type="button" onClick={() => void menu.loadMore()}>
              {t('common.retry')}
            </button>
          </div>
        )}
      </>
    );
  };

  const overview = r.overviewStatus === 'READY' ? r.overview : null;
  const sources = (overview?.sources ?? []).map((s) => ({
    label: s.label,
    url: safeExternalUrl(s.url, 'source'),
  }));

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
            {p.nameZh && p.nameZh !== p.name && (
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
                ? t('restaurant.menuSrcDineIn', { date: menuDate, rev })
                : t('restaurant.menuSrcDelivery', { date: menuDate })}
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
                className={activeCat == null ? 'chip on' : 'chip'}
                aria-pressed={activeCat == null}
                onClick={() => setCat(null)}
              >
                {t('restaurant.allCats', { count: groups.length })}
              </button>
              {[...cats.entries()].map(([k, n]) => (
                <button
                  key={k}
                  type="button"
                  className={activeCat === k ? 'chip on' : 'chip'}
                  aria-pressed={activeCat === k}
                  onClick={() => setCat(k)}
                >
                  {dishTypeLabel(k)} · {n}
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
            {overview ? (
              <div>
                <p style={{ margin: '12px 0 8px' }}>{overview.text[0]}</p>
                {overview.text.length > 1 && (
                  <ul style={{ margin: '0 0 10px', paddingLeft: 18, fontSize: 14 }}>
                    {overview.text.slice(1, 4).map((x) => (
                      <li key={x}>{x}</li>
                    ))}
                  </ul>
                )}
                <div className="src">
                  {t('restaurant.aiMeta', {
                    at: formatDateTime(overview.generatedAt),
                    rev: overview.catalogRevision,
                  })}
                </div>
                {sources.length > 0 && (
                  <div className="src" data-testid="ai-sources">
                    {t('restaurant.aiSourcesLabel')}
                    {sources.map((s, i) => (
                      <span key={`${s.label}-${i}`}>
                        {i > 0 && '、'}
                        {s.url ? (
                          <a href={s.url} target="_blank" rel="noreferrer noopener">
                            {s.label}
                          </a>
                        ) : (
                          s.label
                        )}
                      </span>
                    ))}
                  </div>
                )}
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
              <dd>
                {safeExternalUrl(p.deliveryUrl, 'delivery')
                  ? t('restaurant.factPlatformOk')
                  : t('common.unknown')}
              </dd>
              <dt>{t('restaurant.factFees')}</dt>
              <dd data-testid="fees">
                {lines.length ? (
                  <ul className="fee-list">
                    {lines.map((f) => (
                      <li key={f.type}>
                        {f.known
                          ? t('restaurant.factFeeKnown', {
                              name: feeLabel(f.type),
                              amount: f.text,
                              date: formatDate(f.at),
                            })
                          : t('restaurant.feeUnknown', { name: feeLabel(f.type) })}
                      </li>
                    ))}
                  </ul>
                ) : (
                  t('restaurant.factFeesNone')
                )}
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
