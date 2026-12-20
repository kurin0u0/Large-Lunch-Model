import { useId } from 'react';
import { useTranslation } from 'react-i18next';
import { usePrefs } from '@/stores/prefs';
import { AGENT_KEYS, mascotSrc } from './agents';

/** AI 娘头像组：radio group，选择存本机 llm-agent，不上传（规范 §3.5）。 */
export function AgentPicker({ labelledBy, label }: { labelledBy?: string; label?: string }) {
  const { t } = useTranslation();
  const agent = usePrefs((s) => s.agent);
  const setAgent = usePrefs((s) => s.setAgent);
  const name = useId();
  return (
    <span
      className="agent-pick"
      role="radiogroup"
      aria-labelledby={labelledBy}
      aria-label={labelledBy ? undefined : (label ?? t('persona.pick'))}
    >
      {AGENT_KEYS.map((key) => (
        <label key={key} title={t(`persona.agents.${key}.name`)}>
          <input
            type="radio"
            name={name}
            value={key}
            checked={agent === key}
            onChange={() => setAgent(key)}
            aria-label={t(`persona.agents.${key}.name`)}
          />
          <img
            src={mascotSrc(key, 'idle', 'avatar')}
            alt=""
            aria-hidden="true"
            width={40}
            height={40}
            loading="lazy"
            decoding="async"
          />
        </label>
      ))}
    </span>
  );
}
