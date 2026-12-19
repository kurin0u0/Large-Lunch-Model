import { useMemo, useState } from 'react';
import { useInfiniteQuery, useQueryClient, type InfiniteData } from '@tanstack/react-query';
import { catalogApi, type QueryParams } from '@/api/catalog';
import { isApiError } from '@/api/errors';
import type { ItemVO, Page, RestaurantVO } from '@/api/types';

export type Kind = 'restaurants' | 'dishes';

function fetcher(kind: Kind) {
  return kind === 'restaurants'
    ? (p: QueryParams) => catalogApi.restaurants(p) as Promise<Page<RestaurantVO | ItemVO>>
    : (p: QueryParams) => catalogApi.searchItems(p) as Promise<Page<RestaurantVO | ItemVO>>;
}

/**
 * 目录分页：游标翻页；翻页遇到 409 DATA_CHANGED 时从第一页按原条件重载并提示（规范 §5.2、§6.2）。
 */
export function useCatalogList(kind: Kind, params: QueryParams, enabled = true) {
  const qc = useQueryClient();
  const key = useMemo(() => ['catalog', kind, params] as const, [kind, params]);
  const keyStr = JSON.stringify(key);
  // 记下是哪组条件触发了重载：条件一变，提示自动消失
  const [changedFor, setChangedFor] = useState<string | null>(null);
  const changed = changedFor === keyStr;
  const query = useInfiniteQuery({
    queryKey: key,
    enabled,
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => fetcher(kind)({ ...params, limit: '20', cursor: pageParam }),
    getNextPageParam: (last) => last.cursor ?? undefined,
  });
  const loadMore = async () => {
    const res = await query.fetchNextPage();
    if (res.error && isApiError(res.error) && res.error.code === 'DATA_CHANGED') {
      setChangedFor(keyStr);
      await qc.resetQueries({ queryKey: key, exact: true });
    }
  };
  const pages = (query.data as InfiniteData<Page<RestaurantVO | ItemVO>> | undefined)?.pages ?? [];
  const items = pages.flatMap((p) => p.items);
  const first = pages[0];
  const total = first?.total ?? null;
  return { query, items, first, total, changed, loadMore };
}
