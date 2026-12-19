import { get } from './http';
import type { ItemVO, Page, RestaurantVO, Taxonomy } from './types';

export type QueryParams = Record<string, string | undefined>;

function clean(params: QueryParams) {
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(params)) if (v != null && v !== '') out[k] = v;
  return out;
}

export const catalogApi = {
  taxonomy: () => get<Taxonomy>('/taxonomy'),
  restaurants: (p: QueryParams) => get<Page<RestaurantVO>>('/restaurants', clean(p)),
  restaurant: (id: string, p: QueryParams) =>
    get<RestaurantVO>(`/restaurants/${encodeURIComponent(id)}`, clean(p)),
  menu: (id: string, p: QueryParams) =>
    get<Page<ItemVO>>(`/restaurants/${encodeURIComponent(id)}/menu`, clean(p)),
  searchItems: (p: QueryParams) => get<Page<ItemVO>>('/menu-items/search', clean(p)),
  item: (id: string, p: QueryParams) =>
    get<Page<ItemVO>>(`/menu-items/${encodeURIComponent(id)}`, clean(p)),
};
