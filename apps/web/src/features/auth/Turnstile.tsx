import { useEffect, useId, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { loadTurnstileScript, type TurnstileAction } from './turnstileCore';

interface LiveProps {
  action: TurnstileAction;
  onToken: (token: string | null) => void;
  /** 变化时重置 widget，取新 token */
  nonce: number;
  siteKey: string;
}

/** 线上：Cloudflare Turnstile managed 模式，需要交互时内联显示，不弹窗 */
export function LiveTurnstile({ action, onToken, nonce, siteKey }: LiveProps) {
  const ref = useRef<HTMLDivElement>(null);
  const cb = useRef(onToken);
  useEffect(() => {
    cb.current = onToken;
  });
  useEffect(() => {
    let widget: string | undefined;
    let cancelled = false;
    void loadTurnstileScript()
      .then(() => {
        if (cancelled || !ref.current || !window.turnstile) return;
        widget = window.turnstile.render(ref.current, {
          sitekey: siteKey,
          action,
          appearance: 'interaction-only',
          callback: (tok: string) => cb.current(tok),
          'expired-callback': () => cb.current(null),
          'error-callback': () => cb.current(null),
        });
      })
      .catch(() => cb.current(null));
    return () => {
      cancelled = true;
      if (widget && window.turnstile) window.turnstile.remove(widget);
    };
  }, [action, nonce, siteKey]);
  return <div className="turnstile" ref={ref} aria-label="Cloudflare Turnstile" />;
}

/** 本地 mock：自动通过时显示“已完成”；需要交互时显示一个勾选框 */
export function MockTurnstile({
  interactive,
  checked,
  onCheck,
}: {
  interactive: boolean;
  checked: boolean;
  onCheck: () => void;
}) {
  const { t } = useTranslation();
  const id = useId();
  if (!interactive) {
    return (
      <div className="turnstile" role="status">
        <span className="st ok">✓</span> {t('chat.turnstileDone')}
      </div>
    );
  }
  return (
    <div className="turnstile">
      <input
        id={id}
        type="checkbox"
        checked={checked}
        onChange={(e) => e.target.checked && onCheck()}
      />
      <label htmlFor={id}>
        {checked ? t('chat.turnstileDone') : `${t('chat.turnstileCheck')} · Cloudflare Turnstile`}
      </label>
    </div>
  );
}
