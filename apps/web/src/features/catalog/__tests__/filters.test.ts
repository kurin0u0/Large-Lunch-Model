import {
  EMPTY_FILTERS,
  activeFilterCount,
  filtersFromSearch,
  filtersToSearch,
  toQueryParams,
  toggle,
} from '../filters';

describe('搜索条件 ↔ URL', () => {
  it('往返一致', () => {
    const f = {
      ...EMPTY_FILTERS,
      tab: 'dishes' as const,
      q: '拉面',
      areas: ['sydney_kingsford'],
      cuisines: ['japanese', 'chinese'],
      maxPrice: '18.00',
      allergens: ['peanut'],
      allergenMode: 'STRICT' as const,
      openOnly: true,
    };
    expect(filtersFromSearch(filtersToSearch(f))).toEqual(f);
  });
  it('非法价格和未知 tab 回落默认', () => {
    const f = filtersFromSearch(new URLSearchParams('tab=x&maxPrice=abc&allergenMode=WHAT'));
    expect(f.tab).toBe('restaurants');
    expect(f.maxPrice).toBeNull();
    expect(f.allergenMode).toBe('EXCLUDE_PRESENT');
  });
  it('URL 不含坐标', () => {
    expect(filtersToSearch(EMPTY_FILTERS).has('lat')).toBe(false);
  });
});

describe('toQueryParams', () => {
  it('普通模式不传 allergenMode，菜品按价格排序', () => {
    const q = toQueryParams({ ...EMPTY_FILTERS, tab: 'dishes', allergens: ['peanut'] }, 'DINE_IN');
    expect(q).toMatchObject({
      mode: 'DINE_IN',
      allergens: 'peanut',
      allergenMode: undefined,
      sort: 'price',
    });
  });
  it('严格模式传 STRICT，门店按距离排序', () => {
    const q = toQueryParams({ ...EMPTY_FILTERS, allergenMode: 'STRICT' }, 'DELIVERY');
    expect(q).toMatchObject({
      mode: 'DELIVERY',
      allergenMode: 'STRICT',
      sort: 'distance',
      q: undefined,
    });
  });
});

it('activeFilterCount / toggle', () => {
  expect(
    activeFilterCount({ ...EMPTY_FILTERS, areas: ['a'], maxPrice: '10.00', openOnly: true }),
  ).toBe(3);
  expect(toggle(['a'], 'b')).toEqual(['a', 'b']);
  expect(toggle(['a', 'b'], 'a')).toEqual(['b']);
});
