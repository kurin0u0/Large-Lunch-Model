import { useTranslation } from 'react-i18next';
import type { Mode } from '@/api/types';
import { usePrefs } from '@/stores/prefs';

/** 堂食 / 外卖切换：原生 radio group，键盘可用（规范 G-2）。 */
export function ModeSwitch() {
  const { t } = useTranslation();
  const mode = usePrefs((s) => s.mode);
  const setMode = usePrefs((s) => s.setMode);
  const change = (m: Mode) => {
    if (m === mode) return;
    setMode(m, t('mode.switched', { mode: t(`mode.${m}`) }));
  };
  return (
    <div className="mode" role="radiogroup" aria-label={t('mode.group')}>
      {(['DINE_IN', 'DELIVERY'] as const).map((m) => (
        <label key={m}>
          <input
            type="radio"
            name="llm-mode"
            value={m}
            checked={mode === m}
            onChange={() => change(m)}
          />
          <span>{t(`mode.${m}`)}</span>
        </label>
      ))}
    </div>
  );
}
