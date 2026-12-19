import type { ItemVO } from '@/api/types';

/** 过敏原 / 蛋白属性的三栏归类（规范 §5.4）。 */
export type FacetBucket = 'verified' | 'maybe' | 'unknown';

export interface FacetEntry {
  key: string; // peanut / pork …
  attr: string; // allergen_peanut …
  value: string;
  bucket: FacetBucket;
  present: boolean | null; // true 含，false 不含，null 未知
}

export function classifyFacets(item: Pick<ItemVO, 'facets' | 'verifiedAttributes'>): FacetEntry[] {
  const verified = new Set(item.verifiedAttributes ?? []);
  const out: FacetEntry[] = [];
  for (const [attr, value] of Object.entries(item.facets ?? {})) {
    const m = /^(allergen|protein)_(.+)$/.exec(attr);
    if (!m) continue;
    const key = m[2] as string;
    let bucket: FacetBucket;
    let present: boolean | null;
    if (value === 'CONFIRMED_PRESENT' || value === 'CONFIRMED_ABSENT' || verified.has(attr)) {
      bucket = value === 'UNKNOWN' ? 'unknown' : 'verified';
      present = value.endsWith('ABSENT') ? false : value === 'UNKNOWN' ? null : true;
    } else if (value === 'PRESENT' || value === 'LIKELY_PRESENT' || value === 'OPTION_AVAILABLE') {
      bucket = 'maybe';
      present = true;
    } else if (value === 'ABSENT') {
      // 菜单写了不含但没人工核实：不算“已核实”，放在未知栏并注明
      bucket = 'unknown';
      present = false;
    } else {
      bucket = 'unknown';
      present = null;
    }
    out.push({ key, attr, value, bucket, present });
  }
  return out;
}

export interface ParsedWarning {
  kind: 'allergen' | 'protein' | 'guest' | 'spice' | 'conflict' | 'options' | 'other';
  key?: string;
  raw: string;
}

/** 解析 `ALLERGEN_UNKNOWN:peanut` / `PROTEIN_UNKNOWN:pork` 等警告码 */
export function parseWarning(raw: string): ParsedWarning {
  const [code, key] = raw.split(':');
  switch (code) {
    case 'ALLERGEN_UNKNOWN':
      return { kind: 'allergen', key, raw };
    case 'PROTEIN_UNKNOWN':
      return { kind: 'protein', key, raw };
    case 'GUEST_ENTRY_CONDITIONS':
      return { kind: 'guest', raw };
    case 'SPICE_UNKNOWN':
      return { kind: 'spice', raw };
    case 'FACET_CONFLICT':
      return { kind: 'conflict', raw };
    case 'REQUIRED_OPTIONS_UNKNOWN':
      return { kind: 'options', raw };
    default:
      return { kind: 'other', raw };
  }
}

export function unknownKeys(warnings: string[] | undefined): string[] {
  return (warnings ?? [])
    .map(parseWarning)
    .filter((w) => (w.kind === 'allergen' || w.kind === 'protein') && w.key)
    .map((w) => w.key as string);
}

/** 价格是否可显示（照片推断、未知、必选项不明一律显示“价格未知”） */
export function isPriceKnown(item: Pick<ItemVO, 'price' | 'priceStatus' | 'evidence'>): boolean {
  return (
    item.evidence === 'OBSERVED' &&
    item.priceStatus !== 'UNKNOWN' &&
    item.priceStatus !== 'ZERO_REQUIRES_OPTIONS' &&
    item.price?.amount != null
  );
}
