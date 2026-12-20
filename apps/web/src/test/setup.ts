import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterAll, afterEach, beforeAll, vi } from 'vitest';
import '@/i18n';
import { server } from '@/mocks/node';
import { resetChatConditions } from '@/features/chat/conditions';
import { mockDb } from '@/mocks/db';
import { resetScenario } from '@/mocks/scenario';
import { useSession } from '@/stores/session';

// Node 25 起默认开启实验性 Web Storage：全局 localStorage / sessionStorage 会变成 Node 自己的实现
// （没有 --localstorage-file 时不可用），这里显式换回 jsdom 的实现（P2-6）
const dom = (globalThis as { jsdom?: { window: Window } }).jsdom;
if (dom) {
  for (const name of ['localStorage', 'sessionStorage'] as const) {
    Object.defineProperty(globalThis, name, {
      configurable: true,
      enumerable: true,
      get: () => dom.window[name],
    });
  }
}

// jsdom 缺少的浏览器 API
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: vi.fn().mockImplementation((query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })),
});
window.scrollTo = vi.fn() as unknown as typeof window.scrollTo;
class RO {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= RO as unknown as typeof ResizeObserver;

// jsdom 的相对 URL 需要 origin
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => {
  cleanup();
  server.resetHandlers();
  resetScenario();
  mockDb.reset();
  localStorage.clear();
  sessionStorage.clear();
  resetChatConditions();
  useSession.setState({
    status: 'unknown',
    accessToken: null,
    user: null,
    lastUserId: null,
    epoch: 0,
  });
});
afterAll(() => server.close());
