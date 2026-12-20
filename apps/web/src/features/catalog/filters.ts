import type { AllergenMode, Mode } from '@/api/types';
import type { QueryParams } from '@/api/catalog';

/** 搜索条件：两个 tab 共用，写入 URL query（坐标除外，规范 §5.2）。 */
export interface SearchFilters {
  tab: 'restaurants' | 'dishes';
  q: string;
  areas: string[];
  venueTypes: string[];
  cuisines: string[];
  maxPrice: string | null;
  allergens: string[];
  /** 不吃的肉类 / 海鲜（Java excludeProteins） */
  proteins: string[];
  allergenMode: AllergenMode;
  openOnly: boolean;
}

export const EMPTY_FILTERS: SearchFilters = {
  tab: 'restaurants',
  q: '',
  areas: [],
  venueTypes: [],
  cuisines: [],
  maxPrice: null,
  allergens: [],
  proteins: [],
  allergenMode: 'EXCLUDE_PRESENT',
  openOnly: false,
};

/**
 * 距离排序的参考点：UNSW Main Walkway（collected-data-spec.md 记录的参考坐标），界面写“UNSW 正门，直线”。
 * Java 规定 sort=distance 必须同时带 near=lat,lng，否则 400（CatalogQuery.parse）。坐标不写进 URL。
 */
export const REFERENCE_POINT = '-33.9173,151.2313';

const csv = (v: string | null) => (v ? v.split(',').filter(Boolean) : []);

export function filtersFromSearch(sp: URLSearchParams): SearchFilters {
  const price = sp.get('maxPrice');
  return {
    tab: sp.get('tab') === 'dishes' ? 'dishes' : 'restaurants',
    q: sp.get('q') ?? '',
    areas: csv(sp.get('area')),
    venueTypes: csv(sp.get('venueType')),
    cuisines: csv(sp.get('cuisine')),
    maxPrice: price && /^\d+(\.\d{1,2})?$/.test(price) ? price : null,
    allergens: csv(sp.get('allergens')),
    proteins: csv(sp.get('excludeProteins')),
    allergenMode: sp.get('allergenMode') === 'STRICT' ? 'STRICT' : 'EXCLUDE_PRESENT',
    openOnly: sp.get('openOnly') === 'true',
  };
}

export function filtersToSearch(f: SearchFilters): URLSearchParams {
  const sp = new URLSearchParams();
  sp.set('tab', f.tab === 'dishes' ? 'dishes' : 'restaurants');
  if (f.q) sp.set('q', f.q);
  if (f.areas.length) sp.set('area', f.areas.join(','));
  if (f.venueTypes.length) sp.set('venueType', f.venueTypes.join(','));
  if (f.cuisines.length) sp.set('cuisine', f.cuisines.join(','));
  if (f.maxPrice) sp.set('maxPrice', f.maxPrice);
  if (f.allergens.length) sp.set('allergens', f.allergens.join(','));
  if (f.proteins.length) sp.set('excludeProteins', f.proteins.join(','));
  if (f.allergenMode === 'STRICT') sp.set('allergenMode', 'STRICT');
  if (f.openOnly) sp.set('openOnly', 'true');
  return sp;
}

/** 门店 / 菜单 / 菜品查询共用的“菜品条件”部分 */
export function dishConditionParams(
  f: Pick<SearchFilters, 'allergens' | 'proteins' | 'allergenMode'>,
): QueryParams {
  return {
    allergens: f.allergens.join(',') || undefined,
    excludeProteins: f.proteins.join(',') || undefined,
    // 严格模式只在确实选了排除项时才有意义；普通模式不传（缺省即 EXCLUDE_PRESENT）
    allergenMode: f.allergenMode === 'STRICT' ? 'STRICT' : undefined,
  };
}

/** 转成 Java 目录查询参数。门店按距离排（带参考点），菜品按价格排。 */
export function toQueryParams(f: SearchFilters, mode: Mode): QueryParams {
  const restaurants = f.tab !== 'dishes';
  return {
    mode,
    q: f.q || undefined,
    area: f.areas.join(',') || undefined,
    venueType: f.venueTypes.join(',') || undefined,
    cuisine: f.cuisines.join(',') || undefined,
    maxPrice: f.maxPrice ?? undefined,
    ...dishConditionParams(f),
    openOnly: f.openOnly ? 'true' : undefined,
    sort: restaurants ? 'distance' : 'price',
    near: restaurants ? REFERENCE_POINT : undefined,
  };
}

/** 已选条件数（手机“筛选 · N”） */
export function activeFilterCount(f: SearchFilters): number {
  return (
    f.areas.length +
    f.venueTypes.length +
    f.cuisines.length +
    (f.maxPrice ? 1 : 0) +
    f.allergens.length +
    f.proteins.length +
    (f.openOnly ? 1 : 0)
  );
}

export function toggle(list: string[], v: string): string[] {
  return list.includes(v) ? list.filter((x) => x !== v) : [...list, v];
}
