import type { Fee, RestaurantVO } from '@/api/types';
import { formatMoney } from '@/lib/money';

export interface FeeLine {
  type: string;
  known: boolean;
  text: string | null;
  at: string | null;
}

/**
 * 外卖另计费用逐项列出（Java CatalogService.fees：配送费、服务费、小额订单费）。
 * 未知写“未知”，不得显示为 0；已知的配送费不代表服务费也已知（规范 §5.3、P2-04）。
 * 堂食或门店不支持外卖时 Java 返回空列表。
 */
export function feeLines(r: RestaurantVO): FeeLine[] {
  const fees: Fee[] = r.excludedFees ?? [];
  return fees.map((f) => {
    const text = formatMoney(f.amount);
    return { type: f.type, known: text != null, text, at: f.observedAt ?? null };
  });
}
