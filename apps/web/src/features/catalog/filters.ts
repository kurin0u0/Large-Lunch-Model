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
  allergenMode: 'EXCLUDE_PRESENT',
  openOnly: false,
};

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
    allergenMode: sp.get('allergenMode') === 'STRICT' ? 'STRICT' : 'EXCLUDE_PRESENT',
    openOnly: sp.get('openOnly') === 'true',
  };
}

export function filtersToSearch(f: SearchFilters): URLSearchParams {
  const sp = new URLSearchParams();
  if (f.tab === 'dishes') sp.set('tab', 'dishes');
  else sp.set('tab', 'restaurants');
  if (f.q) sp.set('q', f.q);
  if (f.areas.length) sp.set('area', f.areas.join(','));
  if (f.venueTypes.length) sp.set('venueType', f.venueTypes.join(','));
  if (f.cuisines.length) sp.set('cuisine', f.cuisines.join(','));
  if (f.maxPrice) sp.set('maxPrice', f.maxPrice);
  if (f.allergens.length) sp.set('allergens', f.allergens.join(','));
  if (f.allergenMode === 'STRICT') sp.set('allergenMode', 'STRICT');
  if (f.openOnly) sp.set('openOnly', 'true');
  return sp;
}

/** 转成 Java 目录查询参数。普通模式不传 allergenMode（缺省即 EXCLUDE_PRESENT）。 */
export function toQueryParams(f: SearchFilters, mode: Mode): QueryParams {
  return {
    mode,
    q: f.q || undefined,
    area: f.areas.join(',') || undefined,
    venueType: f.venueTypes.join(',') || undefined,
    cuisine: f.cuisines.join(',') || undefined,
    maxPrice: f.maxPrice ?? undefined,
    allergens: f.allergens.join(',') || undefined,
    allergenMode: f.allergenMode === 'STRICT' ? 'STRICT' : undefined,
    openOnly: f.openOnly ? 'true' : undefined,
    sort: f.tab === 'dishes' ? 'price' : 'distance',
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
    (f.openOnly ? 1 : 0)
  );
}

export function toggle(list: string[], v: string): string[] {
  return list.includes(v) ? list.filter((x) => x !== v) : [...list, v];
}
