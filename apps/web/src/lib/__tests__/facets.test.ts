import {
  cheapestOrdinary,
  classifyFacets,
  facetSignature,
  facetStatus,
  isOrdinaryOffer,
  isPriceKnown,
  parseWarning,
  unknownKeys,
} from '../facets';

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
    // 资料写 CONFIRMED_ABSENT 但没人工核实：只能算“未知（资料写不含）”，不得显示为已核实（P0-03）
    expect(by.peanut).toMatchObject({ bucket: 'unknown', present: false, humanVerified: false });
    expect(by.sesame).toMatchObject({ bucket: 'maybe', present: true });
    expect(by.milk).toMatchObject({ bucket: 'unknown', present: null });
    // Java 没有 ABSENT 这个取值：按未知处理
    expect(by.egg).toMatchObject({ bucket: 'unknown', present: null });
    expect(by.pork).toMatchObject({ bucket: 'maybe' });
    expect(by.level).toBeUndefined();
  });

  it('人工核实为不含才进“已核实不含”；人工核实为可能含仍是“可能含”', () => {
    const out = classifyFacets({
      facets: { allergen_peanut: 'CONFIRMED_ABSENT', allergen_egg: 'LIKELY_PRESENT' },
      verifiedAttributes: ['allergen_peanut', 'allergen_egg'],
    });
    const by = Object.fromEntries(out.map((e) => [e.key, e]));
    expect(by.peanut).toMatchObject({ bucket: 'verified', present: false, humanVerified: true });
    expect(by.egg).toMatchObject({ bucket: 'maybe', present: true });
  });

  it('facetStatus：没有该属性按未知；facetSignature 区分规格之间的不同结论（P0-04）', () => {
    const a = {
      facets: { allergen_peanut: 'CONFIRMED_ABSENT' },
      verifiedAttributes: ['allergen_peanut'],
    };
    const b = {
      facets: { allergen_peanut: 'CONFIRMED_PRESENT' },
      verifiedAttributes: ['allergen_peanut'],
    };
    expect(facetStatus(a, 'allergen', 'peanut')).toMatchObject({
      bucket: 'verified',
      present: false,
    });
    expect(facetStatus(a, 'protein', 'pork')).toMatchObject({ bucket: 'unknown', present: null });
    expect(facetSignature(a)).not.toBe(facetSignature(b));
    expect(facetSignature(a)).toBe(facetSignature({ ...a }));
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
  it('只有 VALID 且观测到的价格可显示（Java CatalogValidation 枚举）', () => {
    expect(isPriceKnown({ price, priceStatus: 'VALID', evidence: 'OBSERVED' })).toBe(true);
    expect(isPriceKnown({ price, priceStatus: 'VALID', evidence: 'INFERRED' })).toBe(false);
    expect(isPriceKnown({ price, priceStatus: 'UNPRICED', evidence: 'OBSERVED' })).toBe(false);
    expect(isPriceKnown({ price, priceStatus: 'OBSCURED_IN_IMAGE', evidence: 'OBSERVED' })).toBe(
      false,
    );
    expect(
      isPriceKnown({ price, priceStatus: 'ZERO_REQUIRES_OPTIONS', evidence: 'OBSERVED' }),
    ).toBe(false);
    expect(isPriceKnown({ price: null, priceStatus: 'VALID', evidence: 'OBSERVED' })).toBe(false);
  });
});

describe('起价只看普通报价（P2-03）', () => {
  const offer = (amount: string, priceCondition: string, dishType = 'NOODLES') => ({
    price: { amount, currency: 'AUD' },
    priceStatus: 'VALID',
    evidence: 'OBSERVED',
    priceCondition,
    dishType,
  });
  it.each([
    ['STANDARD', true],
    ['GUEST', true],
    ['BEFORE_4PM', true],
    ['AFTER_4PM', true],
    ['MEMBER_ONLY', false],
    ['PROMO', false],
    ['UNKNOWN', false],
  ])('%s → %s', (cond, ok) => {
    expect(isOrdinaryOffer(offer('10.00', cond))).toBe(ok);
  });
  it('加料不当起价；按分比较取最低', () => {
    expect(isOrdinaryOffer(offer('2.50', 'STANDARD', 'ADDON_SIDE'))).toBe(false);
    const list = [
      offer('16.9', 'STANDARD'),
      offer('9.50', 'MEMBER_ONLY'),
      offer('16.10', 'GUEST'),
      offer('2.50', 'STANDARD', 'ADDON_SIDE'),
    ];
    expect(cheapestOrdinary(list)?.price.amount).toBe('16.10');
    expect(cheapestOrdinary([offer('9.50', 'PROMO')])).toBeNull();
  });
});
