import { classifyFacets, isPriceKnown, parseWarning, unknownKeys } from '../facets';

describe('classifyFacets（§5.4 三栏）', () => {
  it('人工确认的进“已核实”，推断的进“可能含”，未知和菜单写不含但未核实的进“未知”', () => {
    const out = classifyFacets({
      facets: {
        allergen_peanut: 'CONFIRMED_ABSENT',
        allergen_sesame: 'LIKELY_PRESENT',
        allergen_milk: 'UNKNOWN',
        allergen_egg: 'ABSENT',
        protein_pork: 'PRESENT',
        spice_level: 'MILD',
      },
      verifiedAttributes: [],
    });
    const by = Object.fromEntries(out.map((e) => [e.key, e]));
    expect(by.peanut).toMatchObject({ bucket: 'verified', present: false });
    expect(by.sesame).toMatchObject({ bucket: 'maybe', present: true });
    expect(by.milk).toMatchObject({ bucket: 'unknown', present: null });
    expect(by.egg).toMatchObject({ bucket: 'unknown', present: false });
    expect(by.pork).toMatchObject({ bucket: 'maybe' });
    expect(by.level).toBeUndefined();
  });

  it('verifiedAttributes 里的属性按已核实', () => {
    const [e] = classifyFacets({
      facets: { allergen_fish: 'PRESENT' },
      verifiedAttributes: ['allergen_fish'],
    });
    expect(e).toMatchObject({ bucket: 'verified', present: true });
  });
});

describe('parseWarning', () => {
  it.each([
    ['ALLERGEN_UNKNOWN:peanut', 'allergen', 'peanut'],
    ['PROTEIN_UNKNOWN:pork', 'protein', 'pork'],
    ['GUEST_ENTRY_CONDITIONS', 'guest', undefined],
    ['SPICE_UNKNOWN', 'spice', undefined],
    ['FACET_CONFLICT', 'conflict', undefined],
    ['REQUIRED_OPTIONS_UNKNOWN', 'options', undefined],
    ['SOMETHING_NEW', 'other', undefined],
  ])('%s', (raw, kind, key) => {
    expect(parseWarning(raw)).toEqual({ kind, key, raw });
  });

  it('unknownKeys 只取过敏原和蛋白', () => {
    expect(
      unknownKeys(['ALLERGEN_UNKNOWN:peanut', 'SPICE_UNKNOWN', 'PROTEIN_UNKNOWN:beef']),
    ).toEqual(['peanut', 'beef']);
    expect(unknownKeys(undefined)).toEqual([]);
  });
});

describe('isPriceKnown', () => {
  const price = { amount: '12.00', currency: 'AUD' };
  it('只有观测到的价格可显示', () => {
    expect(isPriceKnown({ price, priceStatus: 'KNOWN', evidence: 'OBSERVED' })).toBe(true);
    expect(isPriceKnown({ price, priceStatus: 'KNOWN', evidence: 'INFERRED' })).toBe(false);
    expect(isPriceKnown({ price, priceStatus: 'UNKNOWN', evidence: 'OBSERVED' })).toBe(false);
    expect(
      isPriceKnown({ price, priceStatus: 'ZERO_REQUIRES_OPTIONS', evidence: 'OBSERVED' }),
    ).toBe(false);
    expect(isPriceKnown({ price: null, priceStatus: 'KNOWN', evidence: 'OBSERVED' })).toBe(false);
  });
});
