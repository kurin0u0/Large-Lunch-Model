import { useEffect, useState } from 'react';

/** 当前时间（毫秒）。active 时每 intervalMs 刷新一次；不活跃时停在最近一次取值。 */
export function useNow(active: boolean, intervalMs = 1000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const first = setTimeout(() => setNow(Date.now()), 0);
    const id = setInterval(() => setNow(Date.now()), intervalMs);
    return () => {
      clearTimeout(first);
      clearInterval(id);
    };
  }, [active, intervalMs]);
  return now;
}

/** 距离 until（毫秒时间戳）还剩多少秒，到 0 为止。 */
export function useCountdown(until: number | null): number {
  const now = useNow(until != null);
  if (!until) return 0;
  return Math.max(0, Math.ceil((until - now) / 1000));
}
