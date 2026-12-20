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
/** 过敏原与蛋白共用 allergen 命名空间（键不重叠：peanut… / pork…） */
export const allergenLabel = (k?: string | null) => label('allergen', k);
export const channelLabel = (k?: string | null) => label('channel', k);
export const sourceLabel = (k?: string | null) => label('source', k);
export const modeLabel = (k?: string | null) => label('mode', k);
export const dishTypeLabel = (k?: string | null) => label('dishType', k ?? 'OTHER');
export const feeLabel = (k?: string | null) => label('fee', k);

/** 价格条件标签：照片推断优先；价格状态不是 VALID 时说明原因（Java CatalogValidation 枚举） */
export function priceConditionLabel(cond: string, evidence?: string, priceStatus?: string): string {
  if (evidence && evidence !== 'OBSERVED') return label('priceCondition', 'PHOTO');
  if (priceStatus && priceStatus !== 'VALID') return label('priceStatus', priceStatus);
  return label('priceCondition', cond);
}
