import {
  addDays,
  formatClock,
  formatDate,
  formatDateTime,
  formatWait,
  timeZoneLabel,
} from '../time';

describe('时间按用户时区显示（C-3）', () => {
  const iso = '2026-12-18T23:30:00Z';
  it('悉尼时区已是第二天', () => {
    expect(formatDate(iso, 'Australia/Sydney')).toBe('2026-12-19');
    expect(formatDateTime(iso, 'Australia/Sydney')).toBe('2026-12-19 10:30');
    expect(formatClock(iso, 'Australia/Sydney')).toBe('10:30');
  });
  it('上海时区', () => {
    expect(formatDateTime(iso, 'Asia/Shanghai')).toBe('2026-12-19 07:30');
  });
  it('午夜显示 00 而不是 24', () => {
    expect(formatClock('2026-12-18T13:00:00Z', 'Australia/Sydney')).toBe('00:00');
  });
  it('空值和非法值显示“未知”', () => {
    expect(formatDate(null)).toBe('未知');
    expect(formatDateTime('nope', 'UTC')).toBe('未知');
  });
  it('时区标签', () => {
    expect(timeZoneLabel('Australia/Sydney')).toBe('悉尼时间');
    expect(timeZoneLabel('Europe/Paris')).toBe('Europe/Paris');
  });
  it('addDays', () => {
    expect(addDays('2026-12-01T00:00:00.000Z', 30)).toBe('2026-12-31T00:00:00.000Z');
  });
  it('formatWait', () => {
    expect(formatWait(58)).toBe('58 秒');
    expect(formatWait(252)).toBe('4 分 12 秒');
    expect(formatWait(-3)).toBe('0 秒');
  });
});
