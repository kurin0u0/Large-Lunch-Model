import { useTranslation } from 'react-i18next';

/** 胶囊 chip。可移除时带有 aria-label 的 × 按钮（规范 §2.3）。 */
export function Chip({
  label,
  on = true,
  onRemove,
}: {
  label: string;
  on?: boolean;
  onRemove?: () => void;
}) {
  const { t } = useTranslation();
  return (
    <span className={on ? 'chip on' : 'chip'}>
      {label}
      {onRemove && (
        <button
          type="button"
          className="chip-x"
          aria-label={t('common.remove', { label })}
          onClick={onRemove}
        >
          ×
        </button>
      )}
    </span>
  );
}
