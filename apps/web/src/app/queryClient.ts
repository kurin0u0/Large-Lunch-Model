import { QueryClient } from '@tanstack/react-query';
import { isApiError } from '@/api/errors';

export function createQueryClient(opts: { retry?: boolean } = {}) {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: false,
        // 只对可重试的 GET 自动重试一次；404、409、4xx 不重试
        retry:
          opts.retry === false
            ? false
            : (count, err) => count < 1 && isApiError(err) && err.retryable && err.status >= 500,
      },
      mutations: { retry: false },
    },
  });
}
