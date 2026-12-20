import type { ItemVO } from '@/api/types';

/**
 * 过敏原 / 蛋白属性的三栏归类（规范 §5.4）。
 *
 * Java 契约（CatalogService.item）：人工核实结果已合并进 facets，`verifiedAttributes` 列出有人工
 * 核实结论（非 UNKNOWN）的属性。导入数据本身也可能写着 CONFIRMED_ABSENT（菜单写明不含），
 * 这只是资料说法，不是人工核实。所以：
 * - 只有 verifiedAttributes 含该属性、且值为 CONFIRMED_ABSENT / CONFIRMED_PRESENT / PRESENT，才进“✓ 已核实”；
 * - 含或可能含（含人工核实为 LIKELY_PRESENT）一律进“! 可能含”，保持风险提示；
 * - 资料写不含但没人工核实 → “? 未知”栏，注明“资料写不含，未核实”；
 * - 其他（UNKNOWN、缺失、未识别的值）→ “? 未知”。
 */
export type FacetBucket = 'verified' | 'maybe' | 'unknown';

export interface FacetEntry {
  key: string; // peanut / pork …
  attr: string; // allergen_peanut …
  value: string;
  bucket: FacetBucket;
  present: boolean | null; // true 含，false 不含，null 未知
  humanVerified: boolean;
}

export type FacetKind = 'allergen' | 'protein';

const PRESENTISH = new Set(['CONFIRMED_PRESENT', 'PRESENT', 'LIKELY_PRESENT', 'OPTION_AVAILABLE']);

export function classifyValue(
  value: string | undefined,
  humanVerified: boolean,
): Pick<FacetEntry, 'bucket' | 'present'> {
  const v = value ?? 'UNKNOWN';
  if (humanVerified && v === 'CONFIRMED_ABSENT') return { bucket: 'verified', present: false };
  if (humanVerified && (v === 'CONFIRMED_PRESENT' || v === 'PRESENT'))
    return { bucket: 'verified', present: true };
  if (PRESENTISH.has(v)) return { bucket: 'maybe', present: true };
  if (v === 'CONFIRMED_ABSENT') return { bucket: 'unknown', present: false };
  return { bucket: 'unknown', present: null };
}

type FacetSource = Pick<ItemVO, 'facets' | 'verifiedAttributes'>;

export function classifyFacets(item: FacetSource): FacetEntry[] {
  const verified = new Set(item.verifiedAttributes ?? []);
  const out: FacetEntry[] = [];
  for (const [attr, value] of Object.entries(item.facets ?? {})) {
    const m = /^(allergen|protein)_(.+)$/.exec(attr);
    if (!m) continue;
    const humanVerified = verified.has(attr);
    out.push({
      key: m[2] as string,
      attr,
      value,
      humanVerified,
      ...classifyValue(value, humanVerified),
    });
  }
  return out;
}

/** 某个已选排除项在这条报价上的状态（没有该属性时按未知处理） */
export function facetStatus(item: FacetSource, kind: FacetKind, key: string): FacetEntry {
  const attr = `${kind}_${key}`;
  const value = item.facets?.[attr] ?? 'UNKNOWN';
  const humanVerified = (item.verifiedAttributes ?? []).includes(attr);
  return { key, attr, value, humanVerified, ...classifyValue(value, humanVerified) };
}

/** 规格之间过敏原展示是否相同：按每个属性的“栏 + 含否”比较 */
export function facetSignature(item: FacetSource): string {
  return classifyFacets(item)
    .map((e) => `${e.attr}=${e.bucket}:${String(e.present)}`)
    .sort()
    .join('|');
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

/* ---------------- 价格（Java CatalogData.Offer / CatalogValidation） ---------------- */

type PriceSource = Pick<ItemVO, 'price' | 'priceStatus' | 'evidence'>;

/** 价格是否可显示：只有 priceStatus=VALID 且来自实际观测（照片推断、未标价、必选项不明一律“价格未知”） */
export function isPriceKnown(item: PriceSource): boolean {
  return item.priceStatus === 'VALID' && item.evidence === 'OBSERVED' && item.price?.amount != null;
}

/** 普通就餐可用的价格条件（会员价、优惠价、条件未知不算；时段价按 Java 的时间窗口参与预算） */
const ORDINARY_CONDITIONS = new Set(['STANDARD', 'GUEST', 'BEFORE_4PM', 'AFTER_4PM']);

/** 能作为“起价”展示的报价：价格已知、普通条件、不是加料 */
export function isOrdinaryOffer(
  item: PriceSource & Pick<ItemVO, 'priceCondition' | 'dishType'>,
): boolean {
  return (
    isPriceKnown(item) &&
    ORDINARY_CONDITIONS.has(item.priceCondition) &&
    item.dishType !== 'ADDON_SIDE'
  );
}

/** 起价：普通报价里最低的一条（金额是十进制字符串，按分比较，不做浮点加减） */
export function cheapestOrdinary<T extends Parameters<typeof isOrdinaryOffer>[0]>(
  items: T[],
): T | null {
  const cents = (i: T) => {
    const [int = '0', frac = ''] = (i.price?.amount ?? '0').split('.');
    return Number(int) * 100 + Number((frac + '00').slice(0, 2));
  };
  return items.filter(isOrdinaryOffer).sort((a, b) => cents(a) - cents(b))[0] ?? null;
}
