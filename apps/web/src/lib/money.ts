import type { Money } from '@/api/types';

/** 价格只用后端返回的十进制字符串，前端不做浮点运算。 */
export function formatMoney(m: Money | null | undefined): string | null {
  if (!m || m.amount == null || m.amount === '') return null;
  const cur = m.currency || 'AUD';
  const [int = '0', frac = ''] = m.amount.split('.');
  return `${cur} ${int}.${(frac + '00').slice(0, 2)}`;
}

/** 把用户输入的预算（AUD）规范成两位小数字符串；非法时返回 null。 */
export function normaliseBudget(input: string): string | null {
  const t = input.trim();
  if (!/^\d{1,4}(\.\d{1,2})?$/.test(t)) return null;
  const [int = '0', frac = ''] = t.split('.');
  const amount = `${Number(int)}.${(frac + '00').slice(0, 2)}`;
  return Number(amount) > 0 ? amount : null;
}

export function formatDistance(meters: number | null | undefined): string | null {
  if (meters == null) return null;
  if (meters < 1000) return `${Math.round(meters / 10) * 10} m`;
  return `${(meters / 1000).toFixed(1)} km`;
}
