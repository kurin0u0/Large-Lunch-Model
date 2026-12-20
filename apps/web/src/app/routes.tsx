import { lazy, Suspense, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Outlet, type RouteObject } from 'react-router';
import { AppShell } from '@/components/AppShell';
import { NotFoundPage } from '@/components/NotFoundPage';
import { HomePage } from '@/features/home/HomePage';

// 按路由拆包：公开目录页随首包，私人页与账号页按需加载
const SearchPage = lazy(() =>
  import('@/features/catalog/SearchPage').then((m) => ({ default: m.SearchPage })),
);
const RestaurantPage = lazy(() =>
  import('@/features/catalog/RestaurantPage').then((m) => ({ default: m.RestaurantPage })),
);
const MenuItemPage = lazy(() =>
  import('@/features/catalog/MenuItemPage').then((m) => ({ default: m.MenuItemPage })),
);
const ChatPage = lazy(() =>
  import('@/features/chat/ChatPage').then((m) => ({ default: m.ChatPage })),
);
const AccountPage = lazy(() =>
  import('@/features/account/AccountPage').then((m) => ({ default: m.AccountPage })),
);
// Mock 场景面板只在 mock 构建里存在（构建期常量，真实构建删掉）
const MockPanel =
  import.meta.env.PUBLIC_API_MOCK === 'true'
    ? lazy(() => import('@/components/MockPanel').then((m) => ({ default: m.MockPanel })))
    : null;
const LoginPage = lazy(() =>
  import('@/features/auth/AuthPages').then((m) => ({ default: m.LoginPage })),
);
const RegisterPage = lazy(() =>
  import('@/features/auth/AuthPages').then((m) => ({ default: m.RegisterPage })),
);
const ForgotPasswordPage = lazy(() =>
  import('@/features/auth/AuthPages').then((m) => ({ default: m.ForgotPasswordPage })),
);

function PageFallback() {
  const { t } = useTranslation();
  return (
    <p className="src wrap" role="status">
      {t('common.loading')}
    </p>
  );
}

function Page({ children }: { children: ReactNode }) {
  return <Suspense fallback={<PageFallback />}>{children}</Suspense>;
}

function Layout() {
  return (
    <AppShell>
      <Outlet />
      {MockPanel && (
        <Suspense fallback={null}>
          <MockPanel />
        </Suspense>
      )}
    </AppShell>
  );
}

/** 路由与 Sprint 1 §3.1 一致，另加 /account（规范 §5） */
export const routes: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      { index: true, element: <HomePage /> },
      {
        path: 'search',
        element: (
          <Page>
            <SearchPage />
          </Page>
        ),
      },
      {
        path: 'restaurants/:id',
        element: (
          <Page>
            <RestaurantPage />
          </Page>
        ),
      },
      {
        path: 'menu-items/:id',
        element: (
          <Page>
            <MenuItemPage />
          </Page>
        ),
      },
      {
        path: 'chat/:id?',
        element: (
          <Page>
            <ChatPage />
          </Page>
        ),
      },
      {
        path: 'login',
        element: (
          <Page>
            <LoginPage />
          </Page>
        ),
      },
      {
        path: 'register',
        element: (
          <Page>
            <RegisterPage />
          </Page>
        ),
      },
      {
        path: 'forgot-password',
        element: (
          <Page>
            <ForgotPasswordPage />
          </Page>
        ),
      },
      {
        path: 'account',
        element: (
          <Page>
            <AccountPage />
          </Page>
        ),
      },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
];
