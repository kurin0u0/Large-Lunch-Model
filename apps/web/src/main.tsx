import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { createBrowserRouter, RouterProvider } from 'react-router';
import '@/i18n';
import './styles/tokens.css';
import './styles/app.css';
import { Providers } from '@/app/Providers';
import { routes } from '@/app/routes';

async function enableMocking() {
  // 直接比较构建期常量，真实构建会把 mock 代码整块删掉
  if (import.meta.env.PUBLIC_API_MOCK !== 'true') return;
  const { worker } = await import('@/mocks/browser');
  await worker.start({ onUnhandledRequest: 'bypass', quiet: true });
}

const router = createBrowserRouter(routes);

void enableMocking().then(() => {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <Providers>
        <RouterProvider router={router} />
      </Providers>
    </StrictMode>,
  );
});
