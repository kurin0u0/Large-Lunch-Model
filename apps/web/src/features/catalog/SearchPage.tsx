import { useEffect, useMemo, useState, type KeyboardEvent } from 'react';
import { Drawer } from 'antd';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router';
import type { ItemVO, RestaurantVO } from '@/api/types';
import { Chip } from '@/components/Chip';
import { EmptyBlock, LoadingCards } from '@/components/StateBlocks';
import { allergenLabel, areaLabel, cuisineLabel, modeLabel, venueTypeLabel } from '@/lib/labels';
import { rememberSearch } from '@/stores/nav';
import { usePrefs } from '@/stores/prefs';
import { DishCard, RestaurantCard } from './Cards';
import { FilterPanel } from './FilterPanel';
import { useCatalogList, type Kind } from './useCatalogList';
import {
  activeFilterCount,
  EMPTY_FILTERS,
  filtersFromSearch,
  filtersToSearch,
  toQueryParams,
  type SearchFilters,
} from './filters';

function countLabel(total: number | null, loaded: number, hasMore: boolean) {
  if (total != null) return String(total);
  return hasMore ? `${loaded}+` : String(loaded);
}

export function SearchPage() {
  const { t } = useTranslation();
  const [sp, setSp] = useSearchParams();
  const mode = usePrefs((s) => s.mode);
  const filters = useMemo(() => filtersFromSearch(sp), [sp]);
  const [drawer, setDrawer] = useState(false);
  const [draft, setDraft] = useState<SearchFilters>(filters);

  const apply = (next: SearchFilters) => setSp(filtersToSearch(next), { replace: true });
  useEffect(() => rememberSearch(sp.toString()), [sp]);

  const rParams = useMemo(
    () => toQueryParams({ ...filters, tab: 'restaurants' }, mode),
    [filters, mode],
  );
  const dParams = useMemo(
    () => toQueryParams({ ...filters, tab: 'dishes' }, mode),
    [filters, mode],
  );
  const restaurants = useCatalogList('restaurants', rParams);
  const dishes = useCatalogList('dishes', dParams);
  const active = filters.tab === 'restaurants' ? restaurants : dishes;
  const draftParams = useMemo(() => toQueryParams(draft, mode), [draft, mode]);
  const draftList = useCatalogList(filters.tab, draftParams, drawer);
  const draftCount = countLabel(
    draftList.total,
    draftList.items.length,
    Boolean(draftList.query.hasNextPage),
  );

  const modeShort =
    filters.allergenMode === 'STRICT' ? t('search.modeStrictShort') : t('search.modeNormalShort');
  type Applied = { key: string; label: string; remove: () => void };
  const applied: Applied[] = [
    ...(filters.q
      ? [
          {
            key: 'q',
            label: t('search.chipKeyword', { q: filters.q }),
            remove: () => apply({ ...filters, q: '' }),
          },
        ]
      : []),
    ...filters.areas.map((a) => ({
      key: `a-${a}`,
      label: areaLabel(a),
      remove: () => apply({ ...filters, areas: filters.areas.filter((x) => x !== a) }),
    })),
    ...filters.venueTypes.map((v) => ({
      key: `v-${v}`,
      label: venueTypeLabel(v),
      remove: () => apply({ ...filters, venueTypes: filters.venueTypes.filter((x) => x !== v) }),
    })),
    ...filters.cuisines.map((c) => ({
      key: `c-${c}`,
      label: cuisineLabel(c),
      remove: () => apply({ ...filters, cuisines: filters.cuisines.filter((x) => x !== c) }),
    })),
    ...(filters.maxPrice
      ? [
          {
            key: 'p',
            label: t('search.chipBudget', { amount: filters.maxPrice }),
            remove: () => apply({ ...filters, maxPrice: null }),
          },
        ]
      : []),
    ...filters.allergens.map((a) => ({
      key: `x-${a}`,
      label: t('search.chipExclude', { name: allergenLabel(a), mode: modeShort }),
      remove: () => apply({ ...filters, allergens: filters.allergens.filter((x) => x !== a) }),
    })),
    ...filters.proteins.map((a) => ({
      key: `p-${a}`,
      label: t('search.chipExcludeProtein', { name: allergenLabel(a), mode: modeShort }),
      remove: () => apply({ ...filters, proteins: filters.proteins.filter((x) => x !== a) }),
    })),
    ...(filters.openOnly
      ? [
          {
            key: 'o',
            label: t('search.chipOpen'),
            remove: () => apply({ ...filters, openOnly: false }),
          },
        ]
      : []),
  ];
  const condText = [modeLabel(mode), ...applied.map((a) => a.label)].join(' · ');

  const setTab = (tab: Kind) => apply({ ...filters, tab });
  const exclude = { allergens: filters.allergens, proteins: filters.proteins };
  // tablist 键盘交互：左右方向键切换并聚焦，Home / End 到首尾（WAI-ARIA Tabs，P2-10）
  const onTabKey = (e: KeyboardEvent<HTMLButtonElement>) => {
    const order: Kind[] = ['restaurants', 'dishes'];
    const i = order.indexOf(filters.tab);
    let next: Kind | null = null;
    if (e.key === 'ArrowRight') next = order[(i + 1) % order.length] ?? null;
    else if (e.key === 'ArrowLeft') next = order[(i + order.length - 1) % order.length] ?? null;
    else if (e.key === 'Home') next = order[0] ?? null;
    else if (e.key === 'End') next = order[order.length - 1] ?? null;
    if (!next) return;
    e.preventDefault();
    setTab(next);
    document.getElementById(`tab-${next}`)?.focus();
  };
  const rCount = countLabel(
    restaurants.total,
    restaurants.items.length,
    Boolean(restaurants.query.hasNextPage),
  );
  const dCount = countLabel(dishes.total, dishes.items.length, Boolean(dishes.query.hasNextPage));

  const openDrawer = () => {
    setDraft(filters);
    setDrawer(true);
  };

  const body = () => {
    const { query, items, first, changed } = active;
    const banner = changed ? (
      <div className="banner" role="status">
        {t('search.dataChanged')}
      </div>
    ) : null;
    if (query.isPending) {
      return (
        <LoadingCards
          text={
            filters.tab === 'restaurants'
              ? t('search.loadingRestaurants')
              : t('search.loadingDishes')
          }
        />
      );
    }
    if (query.isError && items.length === 0) {
      return (
        <EmptyBlock
          error
          title={t('search.errorTitle')}
          actions={
            <button className="btn sm primary" type="button" onClick={() => void query.refetch()}>
              {t('common.retry')}
            </button>
          }
        >
          <p>{t('search.errorBody')}</p>
        </EmptyBlock>
      );
    }
    if (items.length === 0) {
      const reason = first?.emptyReason;
      if (reason === 'STRICT_NO_VERIFIED_DATA') {
        return (
          <EmptyBlock
            testId="empty-strict"
            title={t('search.strictTitle')}
            actions={
              <button className="btn sm" type="button" onClick={openDrawer}>
                {t('search.strictAction')}
              </button>
            }
          >
            <p>{t('search.strictBody')}</p>
            <p className="src">{t('search.strictHint')}</p>
          </EmptyBlock>
        );
      }
      if (reason === 'REQUIRED_OPTIONS_UNKNOWN') {
        return (
          <EmptyBlock
            testId="empty-options"
            title={t('search.optionsTitle')}
            actions={
              <button
                className="btn sm"
                type="button"
                onClick={() => apply({ ...filters, maxPrice: null })}
              >
                {t('search.optionsAction')}
              </button>
            }
          >
            <p>{t('search.optionsBody')}</p>
          </EmptyBlock>
        );
      }
      const last = applied[applied.length - 1];
      return (
        <EmptyBlock
          testId="empty-nomatch"
          title={
            filters.tab === 'restaurants' ? t('search.emptyTitle') : t('search.emptyDishTitle')
          }
          actions={
            <>
              {last && (
                <button className="btn sm" type="button" onClick={last.remove}>
                  {t('search.removeOne', { label: last.label })}
                </button>
              )}
              <button
                className="btn sm"
                type="button"
                onClick={() => apply({ ...EMPTY_FILTERS, tab: filters.tab })}
              >
                {t('search.clearAll')}
              </button>
            </>
          }
        >
          <p>{t('search.emptyBody', { conds: condText })}</p>
          <p className="src">{t('search.emptyCoverage')}</p>
        </EmptyBlock>
      );
    }
    const list =
      filters.tab === 'restaurants' ? (
        (items as RestaurantVO[]).map((r) => (
          <RestaurantCard key={r.profile.restaurantId} r={r} mode={mode} exclude={exclude} />
        ))
      ) : (
        <div className="dish-grid">
          {(items as ItemVO[]).map((i) => (
            <DishCard key={i.priceId} item={i} exclude={exclude} />
          ))}
        </div>
      );
    return (
      <div>
        {banner}
        {list}
        <div className="pager">
          {query.hasNextPage && (
            <button
              className="btn sm"
              type="button"
              onClick={() => void active.loadMore()}
              disabled={query.isFetchingNextPage}
            >
              {t('search.loadMore')}
            </button>
          )}
          <span className="src" role="status">
            {active.total != null
              ? t('search.shown', { shown: items.length, total: active.total })
              : t('search.shownNoTotal', { shown: items.length })}
          </span>
        </div>
        {query.isError && !changed && (
          <div className="banner err" role="alert">
            {t('search.errorBody')}{' '}
            <button className="btn sm" type="button" onClick={() => void active.loadMore()}>
              {t('common.retry')}
            </button>
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="wrap">
      <h1 className="vh">{t('search.title')}</h1>
      <div className="tabs" role="tablist" aria-label={t('search.tabs')}>
        <button
          type="button"
          role="tab"
          id="tab-restaurants"
          aria-selected={filters.tab === 'restaurants'}
          aria-controls="search-panel"
          tabIndex={filters.tab === 'restaurants' ? 0 : -1}
          onKeyDown={onTabKey}
          onClick={() => setTab('restaurants')}
        >
          {t('search.tabCount', { label: t('search.tabRestaurants'), count: rCount })}
        </button>
        <button
          type="button"
          role="tab"
          id="tab-dishes"
          aria-selected={filters.tab === 'dishes'}
          aria-controls="search-panel"
          tabIndex={filters.tab === 'dishes' ? 0 : -1}
          onKeyDown={onTabKey}
          onClick={() => setTab('dishes')}
        >
          {t('search.tabCount', { label: t('search.tabDishes'), count: dCount })}
        </button>
      </div>
      <div className="mobile-filter">
        <button className="chip" type="button" onClick={openDrawer}>
          {t('search.filtersCount', { count: activeFilterCount(filters) })}
        </button>
        {applied.map((a) => (
          <Chip key={a.key} label={a.label} />
        ))}
      </div>
      <div className="search-layout">
        <aside className="card filters" aria-label={t('search.filters')}>
          <FilterPanel value={filters} onChange={apply} />
        </aside>
        <div id="search-panel" role="tabpanel" aria-labelledby={`tab-${filters.tab}`}>
          <div className="row-wrap applied">
            {applied.map((a) => (
              <Chip key={a.key} label={a.label} onRemove={a.remove} />
            ))}
            <span className="src sort">
              {filters.tab === 'restaurants' ? t('search.sortDistance') : t('search.sortPrice')}
            </span>
          </div>
          {body()}
        </div>
      </div>
      <Drawer
        open={drawer}
        placement="bottom"
        title={t('search.filters')}
        onClose={() => setDrawer(false)}
        styles={{ body: { padding: '12px 16px' } }}
        size="large"
        closeIcon={<span aria-label={t('common.close')}>×</span>}
        footer={
          <div className="kv">
            <button
              className="btn sm"
              type="button"
              onClick={() => setDraft({ ...EMPTY_FILTERS, tab: filters.tab })}
            >
              {t('search.drawerClear')}
            </button>
            <button
              className="btn sm primary"
              type="button"
              onClick={() => {
                apply(draft);
                setDrawer(false);
              }}
            >
              {draftList.query.isPending
                ? t('search.drawerApply')
                : filters.tab === 'restaurants'
                  ? t('search.drawerApplyRestaurants', { count: draftCount })
                  : t('search.drawerApplyDishes', { count: draftCount })}
            </button>
          </div>
        }
      >
        {/* 与桌面侧栏共用 .filters 样式（点击目标 ≥ 44px） */}
        <div className="filters drawer-filters">
          <FilterPanel value={draft} onChange={setDraft} />
        </div>
      </Drawer>
    </div>
  );
}
