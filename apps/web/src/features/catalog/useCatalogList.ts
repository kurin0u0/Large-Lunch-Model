import { useState } from 'react';
import { useInfiniteQuery, useQueryClient, type InfiniteData } from '@tanstack/react-query';
import { catalogApi, type QueryParams } from '@/api/catalog';
import { isApiError } from '@/api/errors';
import type { ItemVO, Page, RestaurantVO } from '@/api/types';
import { catalogKeys, onCatalogChanged } from './queries';

export type Kind = 'restaurants' | 'dishes';

/** Java 目录接口单页上限 50；搜索列表用 20，菜单和菜品详情一次取满 50 */
export const PAGE_SIZE = { list: '20', full: '50' } as const;

/**
 * 游标分页（搜索、门店菜单、菜品详情共用）：
 * - “加载更多”沿用原条件和上一页 cursor；
 * - 翻页遇到 409 DATA_CHANGED：目录已发布新版本，清掉所有目录缓存、从第一页按原条件重载，并显示提示
 *   （规范 §5.2、§6.2；P1-11、P2-06）。
 */
export function useCursorPages<T>(
  key: readonly unknown[],
  fetchPage: (cursor: string | undefined) => Promise<Page<T>>,
  enabled = true,
) {
  const qc = useQueryClient();
  const keyStr = JSON.stringify(key);
  // 记下是哪组条件触发了重载：条件一变，提示自动消失
  const [changedFor, setChangedFor] = useState<string | null>(null);
  const changed = changedFor === keyStr;
  const query = useInfiniteQuery({
    queryKey: key,
    enabled,
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => fetchPage(pageParam),
    getNextPageParam: (last) => last.cursor ?? undefined,
  });
  const loadMore = async () => {
    const res = await query.fetchNextPage();
    if (res.error && isApiError(res.error) && res.error.code === 'DATA_CHANGED') {
      setChangedFor(keyStr);
      await onCatalogChanged(qc);
    }
  };
  const pages = (query.data as InfiniteData<Page<T>> | undefined)?.pages ?? [];
  const items = pages.flatMap((p) => p.items);
  const first = pages[0];
  const total = first?.total ?? null;
  return { query, items, first, total, changed, loadMore };
}

export function useCatalogList(kind: Kind, params: QueryParams, enabled = true) {
  return useCursorPages<RestaurantVO | ItemVO>(
    catalogKeys.list(kind, params),
    (cursor) =>
      (kind === 'restaurants'
        ? catalogApi.restaurants({ ...params, limit: PAGE_SIZE.list, cursor })
        : catalogApi.searchItems({ ...params, limit: PAGE_SIZE.list, cursor })) as Promise<
        Page<RestaurantVO | ItemVO>
      >,
    enabled,
  );
}
