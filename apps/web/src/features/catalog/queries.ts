import { useQuery } from '@tanstack/react-query';
import { catalogApi } from '@/api/catalog';
import { areaLabel } from '@/lib/labels';
import { formatDate } from '@/lib/time';
import { usePrefs } from '@/stores/prefs';

export function useTaxonomy() {
  return useQuery({ queryKey: ['taxonomy'], queryFn: catalogApi.taxonomy, staleTime: 60_000 });
}

/** 首页覆盖范围：区域来自 /taxonomy，收录数与最近更新日期来自门店列表（后端暂无专门接口） */
export function useCoverage() {
  const mode = usePrefs((s) => s.mode);
  const tax = useTaxonomy();
  const list = useQuery({
    queryKey: ['coverage', mode],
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
