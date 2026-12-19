import i18n from '@/i18n';

/** 枚举值 → 中文标签。没有翻译时原样显示（不用空白冒充）。 */
function label(ns: string, key: string | null | undefined): string {
  if (!key) return i18n.t('common.unknown');
  const k = `${ns}.${key}`;
  return i18n.exists(k) ? i18n.t(k) : key;
}

export const areaLabel = (k?: string | null) => label('area', k);
export const cuisineLabel = (k?: string | null) => label('cuisine', k);
export const venueTypeLabel = (k?: string | null) => label('venueType', k);
export const allergenLabel = (k?: string | null) => label('allergen', k);
export const channelLabel = (k?: string | null) => label('channel', k);
export const sourceLabel = (k?: string | null) => label('source', k);
export const modeLabel = (k?: string | null) => label('mode', k);

export function priceConditionLabel(cond: string, evidence?: string): string {
  if (evidence && evidence !== 'OBSERVED') return label('priceCondition', 'PHOTO');
  return label('priceCondition', cond);
}
