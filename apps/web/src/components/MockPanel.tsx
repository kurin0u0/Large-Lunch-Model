import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  AUTH_SCENARIOS,
  CATALOG_SCENARIOS,
  CHAT_SCENARIOS,
  getScenario,
  setScenario,
  type MockScenario,
} from '@/mocks/scenario';

/** 仅 PUBLIC_API_MOCK=true 时渲染：切换 mock 场景，逐一复现规范里的状态。不属于产品界面。 */
export function MockPanel() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [s, setS] = useState<MockScenario>(getScenario);
  const change = (patch: Partial<MockScenario>) => {
    setScenario(patch);
    setS(getScenario());
    void qc.resetQueries();
  };
  const sel = (label: string, key: keyof MockScenario, list: readonly string[]) => (
    <label>
      {label}{' '}
      <select
        value={s[key]}
        onChange={(e) => change({ [key]: e.target.value } as Partial<MockScenario>)}
      >
        {list.map((v) => (
          <option key={v} value={v}>
            {v}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <details className="mock-panel" data-testid="mock-panel">
      <summary>{t('mock.panel')}</summary>
      {sel(t('mock.catalog'), 'catalog', CATALOG_SCENARIOS)}
      {sel(t('mock.chat'), 'chat', CHAT_SCENARIOS)}
      {sel(t('mock.auth'), 'auth', AUTH_SCENARIOS)}
    </details>
  );
}
