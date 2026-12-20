import { uuid } from '@/lib/id';

export type TurnstileAction =
  'ai_chat' | 'auth_login' | 'auth_register' | 'auth_email_code' | 'auth_password_reset';

/** 后端 local profile 约定的 mock token：mock:<action>:<新 UUID>，每次操作一个 */
export function mockToken(action: TurnstileAction): string {
  return `mock:${action}:${uuid()}`;
}

declare global {
  interface Window {
    turnstile?: {
      render: (el: HTMLElement, opts: Record<string, unknown>) => string;
      reset: (id?: string) => void;
      remove: (id: string) => void;
    };
  }
}

let scriptPromise: Promise<void> | null = null;
/** 加载 Cloudflare 脚本；失败时清掉缓存的 Promise 并移除脚本标签，下次可以重新加载（P2-3） */
export function loadTurnstileScript(): Promise<void> {
  if (window.turnstile) return Promise.resolve();
  scriptPromise ??= new Promise<void>((resolve, reject) => {
    const s = document.createElement('script');
    s.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';
    s.async = true;
    s.onload = () => resolve();
    s.onerror = () => {
      s.remove();
      scriptPromise = null;
      reject(new Error('turnstile'));
    };
    document.head.appendChild(s);
  });
  return scriptPromise;
}
