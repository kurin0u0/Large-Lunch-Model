import i18n from '@/i18n';

/** 规范 C-3：时间一律换算为用户时区显示，不直接显示服务端 UTC。文案走 i18n（C-1）。 */
const unknown = () => i18n.t('common.unknown');

export function userTimeZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'Australia/Sydney';
  } catch {
    return 'Australia/Sydney';
  }
}

function parts(iso: string, tz: string, opts: Intl.DateTimeFormatOptions) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return new Intl.DateTimeFormat('en-CA', { timeZone: tz, hour12: false, ...opts }).formatToParts(
    d,
  );
}

function pick(p: Intl.DateTimeFormatPart[], type: string) {
  return p.find((x) => x.type === type)?.value ?? '';
}

/** 2026-12-18 */
export function formatDate(iso: string | null | undefined, tz = userTimeZone()): string {
  if (!iso) return unknown();
  const p = parts(iso, tz, { year: 'numeric', month: '2-digit', day: '2-digit' });
  if (!p) return unknown();
  return `${pick(p, 'year')}-${pick(p, 'month')}-${pick(p, 'day')}`;
}

/** 2026-12-18 14:02 */
export function formatDateTime(iso: string | null | undefined, tz = userTimeZone()): string {
  if (!iso) return unknown();
  const p = parts(iso, tz, {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
  if (!p) return unknown();
  const hour = pick(p, 'hour') === '24' ? '00' : pick(p, 'hour');
  return `${pick(p, 'year')}-${pick(p, 'month')}-${pick(p, 'day')} ${hour}:${pick(p, 'minute')}`;
}

/** 11:00 */
export function formatClock(iso: string | null | undefined, tz = userTimeZone()): string {
  if (!iso) return unknown();
  const p = parts(iso, tz, { hour: '2-digit', minute: '2-digit' });
  if (!p) return unknown();
  const hour = pick(p, 'hour') === '24' ? '00' : pick(p, 'hour');
  return `${hour}:${pick(p, 'minute')}`;
}

/** 时区的中文简称，只覆盖常见值，其余直接显示 IANA 名称。 */
export function timeZoneLabel(tz = userTimeZone()): string {
  const k = `time.zone.${tz.replaceAll('/', '_')}`;
  return i18n.exists(k) ? i18n.t(k) : tz;
}

export function addDays(iso: string, days: number): string {
  const d = new Date(iso);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString();
}

/** “4 分 12 秒” / “58 秒” */
export function formatWait(seconds: number): string {
  const s = Math.max(0, Math.ceil(seconds));
  if (s < 60) return i18n.t('time.seconds', { s });
  return i18n.t('time.minutesSeconds', { m: Math.floor(s / 60), s: s % 60 });
}
