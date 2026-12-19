import type { RestaurantVO } from '@/api/types';
import { formatMoney } from '@/lib/money';

/** 外卖另计费用：未知显示“未知”，不得显示为 0（规范 §5.3） */
export function deliveryFee(r: RestaurantVO): {
  known: boolean;
  text: string | null;
  at?: string | null;
} {
  const fee = r.excludedFees?.find((f) => f.type === 'DELIVERY_FEE');
  const money = fee?.amount
    ? formatMoney(fee.amount)
    : r.profile.deliveryFee
      ? formatMoney({ amount: r.profile.deliveryFee, currency: 'AUD' })
      : null;
  return { known: money != null, text: money, at: fee?.observedAt ?? r.profile.feeObservedAt };
}
