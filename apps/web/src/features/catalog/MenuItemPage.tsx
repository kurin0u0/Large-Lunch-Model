import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';
import { catalogApi } from '@/api/catalog';
import { isApiError } from '@/api/errors';
import type { ItemVO } from '@/api/types';
import { Icon } from '@/components/Icon';
import { EmptyBlock, LoadingCards } from '@/components/StateBlocks';
import { classifyFacets, isPriceKnown, type FacetEntry } from '@/lib/facets';
import { allergenLabel, channelLabel, priceConditionLabel } from '@/lib/labels';
import { formatMoney } from '@/lib/money';
import { formatDate } from '@/lib/time';
import { menuState } from '@/stores/nav';
import { usePrefs } from '@/stores/prefs';
import { ModeActions } from './RestaurantPage';

function conditionTone(item: ItemVO): string {
  if (item.evidence !== 'OBSERVED' || item.priceStatus === 'UNKNOWN') return 'st unk';
  if (item.priceCondition === 'STANDARD') return 'st ok';
  if (item.priceCondition === 'GUEST') return 'st maybe';
  return 'st unk';
}

function PriceRow({ item }: { item: ItemVO }) {
  const { t } = useTranslation();
  const known = isPriceKnown(item);
  const addon = item.priceCondition === 'ADDON_SIDE';
  const money = formatMoney(item.price);
  return (
    <tr>
      <td>{item.variantLabel ?? item.variantKey}</td>
      <td>{channelLabel(item.channel)}</td>
      <td className={known ? 'price' : 'price-unknown'}>
        {known ? (addon ? t('dish.addon', { price: money }) : money) : t('common.priceUnknown')}
      </td>
      <td>
        <span className={conditionTone(item)}>
          {priceConditionLabel(item.priceCondition, item.evidence)}
        </span>{' '}
        {item.priceCondition === 'GUEST' && <span className="src">{t('dish.guestNote')}</span>}
        {!known && <span className="src">{t('dish.notBudget')}</span>}
        {known && item.mode === 'DELIVERY' && <span className="src">{t('dish.deliveryFee')}</span>}
      </td>
      <td className="num">{formatDate(item.observedAt)}</td>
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

/** 菜品详情（规范 §5.4） */
export function MenuItemPage() {
  const { id = '' } = useParams();
  const { t } = useTranslation();
  const mode = usePrefs((s) => s.mode);
  const q = useQuery({ queryKey: ['menu-item', id], queryFn: () => catalogApi.item(id, {}) });
  const first = q.data?.items[0];
  const rest = useQuery({
    queryKey: ['restaurant', first?.restaurantId, mode],
    queryFn: () => catalogApi.restaurant(first!.restaurantId, { mode }),
    enabled: Boolean(first),
  });

  if (q.isPending)
    return (
      <div className="wrap">
        <LoadingCards text={t('dish.loading')} />
      </div>
    );
  if (q.isError || !first) {
    const notFound = !first || (isApiError(q.error) && q.error.status === 404);
    return (
      <div className="wrap">
        <EmptyBlock
          error={!notFound}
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

  const items = q.data.items;
  const saved = menuState(first.restaurantId);
  const orderable = items.some((i) => i.mode === mode && i.priceCondition !== 'ADDON_SIDE');
  // 过敏原取同一道菜的第一条报价（规格之间相同；差异由后端警告标出）
  const facets = classifyFacets(first);
  const by = (b: FacetEntry['bucket']) => facets.filter((f) => f.bucket === b);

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
      {first.nameZh && (
        <div className="muted" style={{ margin: '2px 0 10px' }}>
          {t('dish.zhNote', { zh: first.nameZh })}
        </div>
      )}
      <div className="meta">
        {first.dishType && (
          <span className="tag">
            {t(`dishType.${first.dishType}`, { defaultValue: first.dishType })}
          </span>
        )}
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
              <PriceRow key={i.priceId} item={i} />
            ))}
          </tbody>
        </table>
      </div>
      <p className="src">{t('dish.budgetNote')}</p>
      <h2 className="h-serif" style={{ fontSize: 20, margin: '22px 0 8px' }}>
        {t('dish.allergenTitle')}
      </h2>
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
      <div className="row-wrap" style={{ gap: 12, marginTop: 22 }}>
        <Link className="btn" to={`/restaurants/${encodeURIComponent(first.restaurantId)}`}>
          {t('dish.backStore')}
        </Link>
        {rest.data && <ModeActions r={rest.data} compact />}
      </div>
    </div>
  );
}
