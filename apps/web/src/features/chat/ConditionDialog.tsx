import { useId, useRef, useState } from 'react';
import { Modal } from 'antd';
import { useTranslation } from 'react-i18next';
import type { ChatConditions, Mode } from '@/api/types';
import { useTaxonomy } from '@/features/catalog/queries';
import { allergenLabel, areaLabel } from '@/lib/labels';
import { normaliseBudget } from '@/lib/money';
import { usePrefs } from '@/stores/prefs';

interface Props {
  open: boolean;
  value: ChatConditions;
  onCancel: () => void;
  onConfirm: (c: ChatConditions) => void;
}

/**
 * 每次打开由父组件用 key 重新挂载，草稿从当前条件开始。
 * 修改条件对话框（规范 §5.5）：Esc 与遮罩点击关闭；打开时聚焦第一个控件（A-7）；
 * 确认后只更新条件，不会自动发送消息。
 */
export function ConditionDialog({ open, value, onCancel, onConfirm }: Props) {
  const { t } = useTranslation();
  const agent = usePrefs((s) => s.agent);
  const tax = useTaxonomy();
  const [draft, setDraft] = useState(value);
  const [budget, setBudget] = useState(value.budget);
  const [budgetErr, setBudgetErr] = useState(false);
  const firstRef = useRef<HTMLInputElement>(null);
  const uid = useId();

  const confirm = () => {
    const b = normaliseBudget(budget);
    if (!b) {
      setBudgetErr(true);
      return;
    }
    onConfirm({ ...draft, budget: b });
  };

  const allergens = tax.data?.allergens ?? ['peanut', 'crustacea', 'fish', 'gluten'];
  const proteins = tax.data?.proteins ?? ['pork', 'beef', 'chicken', 'lamb_goat', 'seafood'];
  const toggle = (list: string[], k: string) =>
    list.includes(k) ? list.filter((x) => x !== k) : [...list, k];

  return (
    <Modal
      open={open}
      title={<span id={`${uid}-title`}>{t('chat.dialog.title')}</span>}
      onCancel={onCancel}
      mask={{ closable: true }}
      keyboard
      destroyOnHidden
      afterOpenChange={(o) => {
        if (o) firstRef.current?.focus();
      }}
      footer={
        <div className="kv" style={{ justifyContent: 'flex-end' }}>
          <button className="btn sm" type="button" onClick={onCancel}>
            {t('common.cancel')}
          </button>
          <button className="btn sm primary" type="button" onClick={confirm}>
            {t('chat.dialog.confirm')}
          </button>
        </div>
      }
    >
      <form
        className="form-grid"
        onSubmit={(e) => {
          e.preventDefault();
          confirm();
        }}
      >
        <fieldset>
          <legend>{t('chat.dialog.mode')}</legend>
          {(['DINE_IN', 'DELIVERY'] as Mode[]).map((m, i) => (
            <label key={m}>
              <input
                ref={i === 0 ? firstRef : undefined}
                type="radio"
                name={`${uid}-mode`}
                checked={draft.mode === m}
                onChange={() => setDraft({ ...draft, mode: m })}
              />
              {t(`mode.${m}`)}
            </label>
          ))}
        </fieldset>
        <div className="field">
          <label htmlFor={`${uid}-area`}>{t('chat.dialog.area')}</label>
          <select
            id={`${uid}-area`}
            value={draft.area ?? ''}
            onChange={(e) => setDraft({ ...draft, area: e.target.value || null })}
          >
            {(tax.data?.areas ?? ['sydney_kingsford', 'sydney_kensington']).map((a) => (
              <option key={a} value={a}>
                {areaLabel(a)}
              </option>
            ))}
            <option value="">{t('chat.allAreas')}</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${uid}-budget`}>{t('chat.dialog.budget')}</label>
          <input
            id={`${uid}-budget`}
            inputMode="decimal"
            value={budget}
            aria-invalid={budgetErr || undefined}
            aria-describedby={budgetErr ? `${uid}-budget-err` : undefined}
            onChange={(e) => {
              setBudget(e.target.value);
              setBudgetErr(false);
            }}
          />
          {budgetErr && (
            <div className="err-text" id={`${uid}-budget-err`}>
              {t('chat.dialog.budgetInvalid')}
            </div>
          )}
        </div>
        <fieldset>
          <legend>{t('chat.dialog.exclude')}</legend>
          {allergens.map((a) => (
            <label key={a}>
              <input
                type="checkbox"
                checked={draft.allergens.includes(a)}
                onChange={() => setDraft({ ...draft, allergens: toggle(draft.allergens, a) })}
              />
              {allergenLabel(a)}
            </label>
          ))}
        </fieldset>
        <fieldset>
          <legend>{t('chat.dialog.excludeProteins')}</legend>
          {proteins.map((p) => (
            <label key={p}>
              <input
                type="checkbox"
                checked={draft.excludeProteins.includes(p)}
                onChange={() =>
                  setDraft({ ...draft, excludeProteins: toggle(draft.excludeProteins, p) })
                }
              />
              {allergenLabel(p)}
            </label>
          ))}
        </fieldset>
        <fieldset>
          <legend>{t('chat.dialog.allergenMode')}</legend>
          <label>
            <input
              type="radio"
              name={`${uid}-am`}
              checked={draft.allergenMode === 'EXCLUDE_PRESENT'}
              onChange={() => setDraft({ ...draft, allergenMode: 'EXCLUDE_PRESENT' })}
            />
            {t('chat.dialog.normal')}
          </label>
          <label>
            <input
              type="radio"
              name={`${uid}-am`}
              checked={draft.allergenMode === 'STRICT'}
              onChange={() => setDraft({ ...draft, allergenMode: 'STRICT' })}
            />
            {t('chat.dialog.strict')}
          </label>
        </fieldset>
        <p className="src" style={{ margin: 0 }}>
          {t('chat.dialog.note', { name: t(`persona.agents.${agent}.name`) })}
        </p>
      </form>
    </Modal>
  );
}
