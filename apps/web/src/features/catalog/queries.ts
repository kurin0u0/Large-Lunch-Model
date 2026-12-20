import { useQuery, type QueryClient } from '@tanstack/react-query';
import { catalogApi, type QueryParams } from '@/api/catalog';
import { areaLabel } from '@/lib/labels';
import { formatDate } from '@/lib/time';
import { usePrefs } from '@/stores/prefs';

/** 目录 query key 统一挂在 'catalog' 下，目录发布新版本时可以一次清掉（P2-06） */
export const catalogKeys = {
  all: ['catalog'] as const,
  list: (kind: string, params: QueryParams) => ['catalog', 'list', kind, params] as const,
  restaurant: (id: string) => ['catalog', 'restaurant', id] as const,
  menu: (id: string, params: QueryParams) => ['catalog', 'menu', id, params] as const,
  item: (id: string) => ['catalog', 'item', id] as const,
  coverage: (mode: string) => ['catalog', 'coverage', mode] as const,
};

/**
 * 收到 DATA_CHANGED：目录或核实结果已更新。清空所有目录缓存（无限列表从第一页重来），
 * 并让历史会话重新取，服务端会把失效的历史推荐置空。
 */
export async function onCatalogChanged(qc: QueryClient) {
  await Promise.all([
    qc.resetQueries({ queryKey: catalogKeys.all }),
    qc.invalidateQueries({ queryKey: ['conversation'] }),
  ]);
}

export function useTaxonomy() {
  return useQuery({ queryKey: ['taxonomy'], queryFn: catalogApi.taxonomy, staleTime: 60_000 });
}

/** 首页覆盖范围：区域来自 /taxonomy，收录数与最近更新日期来自门店列表（后端暂无专门接口） */
export function useCoverage() {
  const mode = usePrefs((s) => s.mode);
  const tax = useTaxonomy();
  const list = useQuery({
    queryKey: catalogKeys.coverage(mode),
    queryFn: () => catalogApi.restaurants({ mode, limit: '50' }),
    staleTime: 60_000,
  });
  const areas = (tax.data?.areas ?? ['sydney_kingsford', 'sydney_kensington'])
    .map(areaLabel)
    .join(' · ');
  const items = list.data?.items ?? [];
  const latest = items
    .map((r) => r.profile.observedAt)
    .filter((x): x is string => Boolean(x))
    .sort()
    .pop();
  return {
    areas,
    count: list.data ? (list.data.total ?? (list.data.cursor ? null : items.length)) : null,
    updated: formatDate(latest),
  };
}
