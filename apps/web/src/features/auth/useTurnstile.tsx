import { useState } from 'react';
import { config } from '@/lib/env';
import { LiveTurnstile, MockTurnstile } from './Turnstile';
import { mockToken, type TurnstileAction } from './turnstileCore';

/**
 * 每个新操作取一个新 Turnstile token，提交时 consume()，之后自动换新（auth-api / recommendation-api）。
 * - mock 自动通过：token 在 consume 时现生成。
 * - mock 需要交互：用户勾选后才有 token。
 * - live：Cloudflare 回调给 token。
 */
export function useTurnstile(action: TurnstileAction, interactive = false) {
  const [token, setToken] = useState<string | null>(null);
  const [nonce, setNonce] = useState(0);
  const auto = config.turnstileMode === 'mock' && !interactive;

  const element =
    config.turnstileMode === 'live' ? (
      <LiveTurnstile
        action={action}
        onToken={setToken}
        nonce={nonce}
        siteKey={config.turnstileSiteKey}
      />
    ) : (
      <MockTurnstile
        interactive={interactive}
        checked={token != null}
        onCheck={() => setToken(mockToken(action))}
      />
    );

  const consume = (): string | null => {
    if (auto) return mockToken(action);
    const tk = token;
    setToken(null);
    setNonce((n) => n + 1);
    return tk;
  };

  return { element, ready: auto || token != null, consume };
}
