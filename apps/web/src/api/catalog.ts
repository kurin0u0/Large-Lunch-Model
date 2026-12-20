import { get } from './http';
import type { ItemVO, Page, RestaurantVO, Taxonomy } from './types';

export type QueryParams = Record<string, string | undefined>;

/** Java 对空值、空分段（如 allergens=""）一律 400，所以空值整项不传 */
function clean(params: QueryParams) {
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(params)) if (v != null && v !== '') out[k] = v;
  return out;
}

/**
 * 公开目录接口：不带 Authorization。Java 只要看到 Bearer 就会校验，
 * 已被别的 tab 轮换掉的旧 token 会让公开接口也返回 401（P1-02）。
 */
const PUBLIC = { skipAuth: true } as const;

export const catalogApi = {
  taxonomy: () => get<Taxonomy>('/taxonomy', undefined, PUBLIC),
  restaurants: (p: QueryParams) => get<Page<RestaurantVO>>('/restaurants', clean(p), PUBLIC),
  restaurant: (id: string, p: QueryParams = {}) =>
    get<RestaurantVO>(`/restaurants/${encodeURIComponent(id)}`, clean(p), PUBLIC),
  menu: (id: string, p: QueryParams) =>
    get<Page<ItemVO>>(`/restaurants/${encodeURIComponent(id)}/menu`, clean(p), PUBLIC),
  searchItems: (p: QueryParams) => get<Page<ItemVO>>('/menu-items/search', clean(p), PUBLIC),
  item: (id: string, p: QueryParams) =>
    get<Page<ItemVO>>(`/menu-items/${encodeURIComponent(id)}`, clean(p), PUBLIC),
};
