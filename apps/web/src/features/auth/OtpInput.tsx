import {
  forwardRef,
  useImperativeHandle,
  useRef,
  type ClipboardEvent,
  type KeyboardEvent,
} from 'react';
import { useTranslation } from 'react-i18next';

export interface OtpHandle {
  focusFirst: () => void;
}

interface Props {
  value: string;
  onChange: (v: string) => void;
  labelId: string;
  invalid?: boolean;
  describedBy?: string;
}

/** 6 格验证码，支持整段粘贴、自动跳格、退格回退（规范 §5.6、§6.3）。 */
export const OtpInput = forwardRef<OtpHandle, Props>(function OtpInput(
  { value, onChange, labelId, invalid, describedBy },
  ref,
) {
  const { t } = useTranslation();
  const inputs = useRef<(HTMLInputElement | null)[]>([]);
  useImperativeHandle(ref, () => ({ focusFirst: () => inputs.current[0]?.focus() }));
  const digits = Array.from({ length: 6 }, (_, i) => value[i] ?? '');

  const setAt = (i: number, d: string) => {
    const arr = [...digits];
    arr[i] = d;
    onChange(arr.join('').replace(/\s/g, ''));
  };

  const onInput = (i: number, raw: string) => {
    const only = raw.replace(/\D/g, '');
    if (only.length > 1) {
      const merged = (digits.slice(0, i).join('') + only).slice(0, 6);
      onChange(merged);
      inputs.current[Math.min(merged.length, 5)]?.focus();
      return;
    }
    setAt(i, only);
    if (only && i < 5) inputs.current[i + 1]?.focus();
  };

  const onKey = (i: number, e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Backspace' && !digits[i] && i > 0) {
      e.preventDefault();
      setAt(i - 1, '');
      inputs.current[i - 1]?.focus();
    }
    if (e.key === 'ArrowLeft' && i > 0) inputs.current[i - 1]?.focus();
    if (e.key === 'ArrowRight' && i < 5) inputs.current[i + 1]?.focus();
  };

  const onPaste = (e: ClipboardEvent<HTMLInputElement>) => {
    const text = e.clipboardData.getData('text').replace(/\D/g, '').slice(0, 6);
    if (!text) return;
    e.preventDefault();
    onChange(text);
    inputs.current[Math.min(text.length, 5)]?.focus();
  };

  return (
    <div className="otp" role="group" aria-labelledby={labelId}>
      {digits.map((d, i) => (
        <input
          key={i}
          ref={(el) => {
            inputs.current[i] = el;
          }}
          inputMode="numeric"
          autoComplete={i === 0 ? 'one-time-code' : 'off'}
          maxLength={6}
          value={d}
          aria-label={t('auth.codeDigit', { n: i + 1 })}
          aria-invalid={invalid || undefined}
          aria-describedby={describedBy}
          onChange={(e) => onInput(i, e.target.value)}
          onKeyDown={(e) => onKey(i, e)}
          onPaste={onPaste}
        />
      ))}
    </div>
  );
});
