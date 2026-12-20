import { useId } from 'react';
import { Slider } from 'antd';
import { useTranslation } from 'react-i18next';
import { allergenLabel, areaLabel, cuisineLabel, venueTypeLabel } from '@/lib/labels';
import { toggle, type SearchFilters } from './filters';
import { useTaxonomy } from './queries';

interface Props {
  value: SearchFilters;
  onChange: (next: SearchFilters) => void;
}

const BUDGET_MIN = 8;
const BUDGET_MAX = 40;

/**
 * 搜索筛选（规范 §5.2）：区域、门店类型、菜系、菜品小计上限、排除食材、不吃的肉类 / 海鲜、
 * 忌口模式、只看营业。可选项只列 /taxonomy 返回的值。
 */
export function FilterPanel({ value, onChange }: Props) {
  const { t } = useTranslation();
  const tax = useTaxonomy();
  const uid = useId();
  const set = (patch: Partial<SearchFilters>) => onChange({ ...value, ...patch });

  const group = (
    title: string,
    items: string[],
    selected: string[],
    key: keyof SearchFilters,
    label: (k: string) => string,
  ) => (
    <fieldset style={{ border: 0, margin: 0, padding: 0 }}>
      <legend>
        <h4 style={{ margin: '16px 0 8px' }}>{title}</h4>
      </legend>
      {items.map((k) => (
        <label key={k} className="check">
          <input
            type="checkbox"
            checked={selected.includes(k)}
            onChange={() => set({ [key]: toggle(selected, k) } as Partial<SearchFilters>)}
          />
          {label(k)}
        </label>
      ))}
    </fieldset>
  );

  const budgetNum = value.maxPrice ? Number(value.maxPrice) : BUDGET_MAX;

  return (
    <div>
      {group(t('search.area'), tax.data?.areas ?? [], value.areas, 'areas', areaLabel)}
      {group(
        t('search.venueType'),
        tax.data?.venueTypes ?? [],
        value.venueTypes,
        'venueTypes',
        venueTypeLabel,
      )}
      {group(
        t('search.cuisine'),
        tax.data?.cuisines ?? [],
        value.cuisines,
        'cuisines',
        cuisineLabel,
      )}
      <h4 id={`${uid}-budget`}>{t('search.budget')}</h4>
      <Slider
        min={BUDGET_MIN}
        max={BUDGET_MAX}
        step={1}
        value={budgetNum}
        ariaLabelledByForHandle={`${uid}-budget`}
        tooltip={{ formatter: (v) => `AUD ${v}` }}
        onChange={(v: number) => set({ maxPrice: v >= BUDGET_MAX ? null : `${v}.00` })}
      />
      <div className="num range-value">
        {value.maxPrice
          ? t('search.budgetValue', { amount: value.maxPrice })
          : t('search.budgetNone')}
      </div>
      {group(
        t('search.exclude'),
        tax.data?.allergens ?? [],
        value.allergens,
        'allergens',
        allergenLabel,
      )}
      {group(
        t('search.excludeProteins'),
        tax.data?.proteins ?? [],
        value.proteins,
        'proteins',
        allergenLabel,
      )}
      <h4 id={`${uid}-am`}>{t('search.allergenMode')}</h4>
      <div className="seg" role="radiogroup" aria-labelledby={`${uid}-am`}>
        <label>
          <input
            type="radio"
            name={`${uid}-am`}
            checked={value.allergenMode === 'EXCLUDE_PRESENT'}
            onChange={() => set({ allergenMode: 'EXCLUDE_PRESENT' })}
          />
          <span>
            <b>{t('search.modeNormalTitle')}</b>
            {t('search.modeNormalDesc')}
          </span>
        </label>
        <label>
          <input
            type="radio"
            name={`${uid}-am`}
            checked={value.allergenMode === 'STRICT'}
            onChange={() => set({ allergenMode: 'STRICT' })}
          />
          <span>
            <b>{t('search.modeStrictTitle')}</b>
            {t('search.modeStrictDesc')}
          </span>
        </label>
      </div>
      <h4>{t('search.open')}</h4>
      <label className="check">
        <input
          type="checkbox"
          checked={value.openOnly}
          onChange={() => set({ openOnly: !value.openOnly })}
        />
        {t('search.openOnly')}
      </label>
      <div className="src">{t('search.openNote')}</div>
    </div>
  );
}
