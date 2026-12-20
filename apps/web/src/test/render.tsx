import { render } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { Providers } from '@/app/Providers';
import { createQueryClient } from '@/app/queryClient';
import { routes } from '@/app/routes';
import { mockDb } from '@/mocks/db';
import { useSession } from '@/stores/session';

/** 用真实路由表 + Providers 渲染某个地址；接口全部走 MSW mock。 */
export function renderRoute(path: string, opts: { loggedIn?: boolean } = {}) {
  if (opts.loggedIn) {
    const tok = mockDb.issue('demo@example.com');
    useSession.getState().setSession(tok.accessToken, tok.user);
  } else {
    useSession.getState().clear();
  }
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const client = createQueryClient({ retry: false });
  const user = userEvent.setup();
  const utils = render(
    <Providers client={client}>
      <RouterProvider router={router} />
    </Providers>,
  );
  return { ...utils, router, client, user };
}
