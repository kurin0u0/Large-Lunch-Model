import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterAll, afterEach, beforeAll, vi } from 'vitest';
import '@/i18n';
import { server } from '@/mocks/node';
import { mockDb } from '@/mocks/db';
import { resetScenario } from '@/mocks/scenario';
import { useSession } from '@/stores/session';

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
  useSession.setState({ status: 'unknown', accessToken: null, user: null });
});
afterAll(() => server.close());
