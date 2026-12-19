import { formatDistance, formatMoney, normaliseBudget } from '../money';

describe('formatMoney', () => {
  it('补齐两位小数，不做浮点运算', () => {
    expect(formatMoney({ amount: '16.9', currency: 'AUD' })).toBe('AUD 16.90');
    expect(formatMoney({ amount: '18', currency: 'AUD' })).toBe('AUD 18.00');
    expect(formatMoney({ amount: '0.10', currency: 'AUD' })).toBe('AUD 0.10');
  });
  it('缺价格返回 null', () => {
    expect(formatMoney(null)).toBeNull();
    expect(formatMoney({ amount: '', currency: 'AUD' })).toBeNull();
  });
});

describe('normaliseBudget', () => {
  it.each([
    ['18', '18.00'],
    ['18.5', '18.50'],
    [' 007.25 ', '7.25'],
  ])('%s → %s', (input, out) => {
    expect(normaliseBudget(input)).toBe(out);
  });
  it.each(['', 'abc', '-1', '0', '0.00', '1.234', '12345'])('拒绝 %s', (input) => {
    expect(normaliseBudget(input)).toBeNull();
  });
});

describe('formatDistance', () => {
  it('米和公里', () => {
    expect(formatDistance(396)).toBe('400 m');
    expect(formatDistance(1530)).toBe('1.5 km');
    expect(formatDistance(null)).toBeNull();
  });
});
