import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link, useParams, useSearchParams } from 'react-router';
import { catalogApi } from '@/api/catalog';
import { isApiError } from '@/api/errors';
import type { ItemVO } from '@/api/types';
import { Icon } from '@/components/Icon';
import { EmptyBlock, LoadingCards } from '@/components/StateBlocks';
import {
  classifyFacets,
  facetSignature,
  isOrdinaryOffer,
  isPriceKnown,
  type FacetEntry,
} from '@/lib/facets';
import {
  allergenLabel,
  channelLabel,
  dishTypeLabel,
  modeLabel,
  priceConditionLabel,
} from '@/lib/labels';
import { formatMoney } from '@/lib/money';
import { formatDate } from '@/lib/time';
import { menuState } from '@/stores/nav';
import { usePrefs } from '@/stores/prefs';
import { REFERENCE_POINT } from './filters';
import { catalogKeys } from './queries';
import { ModeActions } from './RestaurantPage';
import { PAGE_SIZE, useCursorPages } from './useCatalogList';

function conditionTone(item: ItemVO): string {
  if (!isPriceKnown(item)) return 'st unk';
  if (item.priceCondition === 'STANDARD') return 'st ok';
  if (['GUEST', 'BEFORE_4PM', 'AFTER_4PM'].includes(item.priceCondition)) return 'st maybe';
  return 'st unk';
}

function variantName(i: ItemVO) {
  return i.variantLabel ?? i.variantKey;
}

function PriceRow({ item, selected }: { item: ItemVO; selected: boolean }) {
  const { t } = useTranslation();
  const known = isPriceKnown(item);
  const addon = item.dishType === 'ADDON_SIDE';
  const money = formatMoney(item.price);
  // 预算口径（Java CatalogMapper）：VALID、新鲜、普通条件才进预算筛选
  const inBudget = isOrdinaryOffer(item) && item.freshness === 'FRESH';
  return (
    <tr
      className={selected ? 'sel' : undefined}
      data-testid={selected ? 'selected-row' : undefined}
    >
      <td>
        {variantName(item)}
        {selected && <span className="st ai"> {t('dish.selectedVariant')}</span>}
      </td>
      <td>{channelLabel(item.channel)}</td>
      <td className={known ? 'price' : 'price-unknown'}>
        {known ? (addon ? t('dish.addon', { price: money }) : money) : t('common.priceUnknown')}
      </td>
      <td>
        <span className={conditionTone(item)}>
          {priceConditionLabel(item.priceCondition, item.evidence, item.priceStatus)}
        </span>{' '}
        {item.priceCondition === 'GUEST' && <span className="src">{t('dish.guestNote')}</span>}
        {(item.priceCondition === 'BEFORE_4PM' || item.priceCondition === 'AFTER_4PM') && (
          <span className="src">{t('dish.timedNote')}</span>
        )}
        {!inBudget && <span className="src">{t('dish.notBudget')}</span>}
        {known && item.mode === 'DELIVERY' && <span className="src">{t('dish.deliveryFee')}</span>}
      </td>
      <td className="num">
        {formatDate(item.observedAt)}
        {item.freshness === 'STALE' && <span className="src"> {t('dish.stale')}</span>}
      </td>
    </tr>
  );
}

function FacetColumn({
  title,
  tone,
  entries,
  note,
}: {
  title: string;
  tone: string;
  entries: FacetEntry[];
  note: string;
}) {
  const { t } = useTranslation();
  const text = (e: FacetEntry) => {
    const name = allergenLabel(e.key);
    if (e.bucket === 'unknown' && e.present === false) return t('dish.absentUnverified', { name });
    if (e.bucket === 'unknown') return name;
    if (e.bucket === 'maybe') return t('dish.maybe', { name });
    return e.present === false ? t('dish.absent', { name }) : t('dish.contains', { name });
  };
  return (
    <div>
      <h3>
        <span className={tone}>{title}</span>
      </h3>
      {entries.length ? (
        <ul>
          {entries.map((e) => (
            <li key={e.attr}>{text(e)}</li>
          ))}
        </ul>
      ) : (
        <p className="src" style={{ margin: 0 }}>
          {t('dish.none')}
        </p>
      )}
      <div className="src">{note}</div>
    </div>
  );
}

function FacetColumns({ item }: { item: ItemVO }) {
  const { t } = useTranslation();
  const facets = classifyFacets(item);
  const by = (b: FacetEntry['bucket']) => facets.filter((f) => f.bucket === b);
  return (
    <div className="allergen">
      <FacetColumn
        title={t('dish.colVerified')}
        tone="st ok"
        entries={by('verified')}
        note={t('dish.verifiedSrc')}
      />
      <FacetColumn
        title={t('dish.colMaybe')}
        tone="st maybe"
        entries={by('maybe')}
        note={t('dish.maybeSrc')}
      />
      <FacetColumn
        title={t('dish.colUnknown')}
        tone="st unk"
        entries={by('unknown')}
        note={t('dish.unknownSrc')}
      />
    </div>
  );
}

/** 按过敏原展示结果给规格分组；所选规格所在的组排第一 */
function groupBySignature(items: ItemVO[], selected: ItemVO): ItemVO[][] {
  const map = new Map<string, ItemVO[]>();
  for (const i of items) {
    const sig = facetSignature(i);
    map.set(sig, [...(map.get(sig) ?? []), i]);
  }
  const groups = [...map.values()];
  const sel = facetSignature(selected);
  return groups.sort(
    (a, b) => Number(facetSignature(b[0]!) === sel) - Number(facetSignature(a[0]!) === sel),
  );
}

/** 菜品详情（规范 §5.4） */
export function MenuItemPage() {
  const { id = '' } = useParams();
  return <MenuItemView key={id} id={id} />;
}

function MenuItemView({ id }: { id: string }) {
  const { t } = useTranslation();
  const [sp] = useSearchParams();
  const priceId = sp.get('price');
  const mode = usePrefs((s) => s.mode);
  const list = useCursorPages<ItemVO>(catalogKeys.item(id), (cursor) =>
    catalogApi.item(id, { limit: PAGE_SIZE.full, cursor }),
  );
  const items = list.items;
  const first = items[0];
  const rest = useQuery({
    queryKey: catalogKeys.restaurant(first?.restaurantId ?? ''),
    queryFn: () => catalogApi.restaurant(first!.restaurantId, { near: REFERENCE_POINT }),
    enabled: Boolean(first),
  });

  const q = list.query;
  if (q.isPending)
    return (
      <div className="wrap">
        <LoadingCards text={t('dish.loading')} />
      </div>
    );
  if (q.isError && !first) {
    // 只有真正的 404 才说“可能已下架”；网络错误、5xx 显示可重试的错误（规范 §6.2，P2-02）
    const notFound = isApiError(q.error) && q.error.status === 404;
    return (
      <div className="wrap">
        <EmptyBlock
          error={!notFound}
          testId={notFound ? 'dish-notfound' : 'dish-error'}
          title={notFound ? t('dish.notFoundTitle') : t('search.errorTitle')}
          actions={
            notFound ? (
              <Link className="btn sm" to="/search">
                {t('common.backToSearch')}
              </Link>
            ) : (
              <button className="btn sm primary" type="button" onClick={() => void q.refetch()}>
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
  if (!first) {
    return (
      <div className="wrap">
        <EmptyBlock testId="dish-empty" title={t('dish.noOffersTitle')}>
          <p>{t('dish.noOffersBody')}</p>
        </EmptyBlock>
      </div>
    );
  }

  const saved = menuState(first.restaurantId);
  const orderable = items.some((i) => i.mode === mode);
  const selected =
    items.find((i) => i.priceId === priceId) ?? items.find((i) => i.mode === mode) ?? first;
  const groups = groupBySignature(items, selected);
  const groupTitle = (g: ItemVO[]) =>
    g
      .map((i) => t('dish.variantInMode', { variant: variantName(i), mode: modeLabel(i.mode) }))
      .join(t('common.listSep'));

  return (
    <div className="wrap" style={{ maxWidth: 900 }}>
      <div className="crumb">
        <Link to={`/restaurants/${encodeURIComponent(first.restaurantId)}`}>
          {t('dish.back', { store: first.restaurantName })}
        </Link>
        {saved.q && t('dish.backNote', { q: saved.q })}
      </div>
      <h1 className="h-serif" style={{ margin: 0, fontSize: 34 }}>
        {first.dishName}
      </h1>
      {first.nameZh && first.nameZh !== first.dishName && (
        <div className="muted" style={{ margin: '2px 0 10px' }}>
          {t('dish.zhNote', { zh: first.nameZh })}
        </div>
      )}
      <div className="meta">
        {first.dishType && <span className="tag">{dishTypeLabel(first.dishType)}</span>}
        {orderable ? (
          <span className="st ok">
            {mode === 'DINE_IN' ? t('status.orderableDineIn') : t('status.orderableDelivery')}
          </span>
        ) : (
          <span className="st unk">{t('status.notOrderable')}</span>
        )}
        <span>
          {t('dish.store')}
          <Link to={`/restaurants/${encodeURIComponent(first.restaurantId)}`}>
            {first.restaurantName}
          </Link>
        </span>
      </div>
      <div className="warn" role="note">
        <Icon name="warn" />
        <div>{t('dish.warn')}</div>
      </div>
      {list.changed && (
        <div className="banner" role="status">
          {t('search.dataChanged')}
        </div>
      )}
      <h2 className="h-serif" style={{ fontSize: 20, margin: '18px 0 8px' }}>
        {t('dish.pricesTitle')}
      </h2>
      <div
        className="card tbl"
        style={{ padding: 0 }}
        tabIndex={0}
        role="region"
        aria-label={t('dish.pricesTitle')}
      >
        <table>
          <thead>
            <tr>
              <th scope="col">{t('dish.colVariant')}</th>
              <th scope="col">{t('dish.colChannel')}</th>
              <th scope="col">{t('dish.colPrice')}</th>
              <th scope="col">{t('dish.colCondition')}</th>
              <th scope="col">{t('dish.colObserved')}</th>
            </tr>
          </thead>
          <tbody>
            {items.map((i) => (
              <PriceRow
                key={i.priceId}
                item={i}
                selected={Boolean(priceId) && i.priceId === selected.priceId}
              />
            ))}
          </tbody>
        </table>
      </div>
      {q.hasNextPage && (
        <div className="pager">
          <button
            className="btn sm"
            type="button"
            onClick={() => void list.loadMore()}
            disabled={q.isFetchingNextPage}
          >
            {t('dish.loadMoreOffers')}
          </button>
        </div>
      )}
      <p className="src">{t('dish.budgetNote')}</p>
      <h2 className="h-serif" style={{ fontSize: 20, margin: '22px 0 8px' }}>
        {t('dish.allergenTitle')}
      </h2>
      {groups.length === 1 ? (
        <FacetColumns item={selected} />
      ) : (
        <>
          {/* 人工核实按规格记录：规格之间不同就分开列，不用第一条代表全部（P0-04） */}
          <p className="src" data-testid="variants-differ">
            {t('dish.variantsDiffer')}
          </p>
          {groups.map((g) => (
            <section key={g[0]!.priceId} className="facet-group" aria-label={groupTitle(g)}>
              <h3 className="facet-group-title">
                {t('dish.appliesTo', { variants: groupTitle(g) })}
              </h3>
              <FacetColumns item={g[0]!} />
            </section>
          ))}
        </>
      )}
      <div className="row-wrap" style={{ gap: 12, marginTop: 22 }}>
        <Link className="btn" to={`/restaurants/${encodeURIComponent(first.restaurantId)}`}>
          {t('dish.backStore')}
        </Link>
        {rest.data && <ModeActions r={rest.data} compact />}
      </div>
    </div>
  );
}
