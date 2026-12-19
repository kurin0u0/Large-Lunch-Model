import type { ItemVO, RestaurantVO } from '@/api/types';

/**
 * Mock 目录：门店、菜品、价格全部虚构，只用于演示和测试（不是真实菜单，不得外发）。
 * 时间相对“现在”生成，保证价格新鲜度与营业时间时效可测。
 */
const DAY = 86_400_000;
export const now = () => Date.now();
const ago = (days: number) => new Date(now() - days * DAY).toISOString();

interface DishSeed {
  dishId: string;
  restaurantId: string;
  dishName: string;
  nameZh: string;
  dishType: string;
  facets: Record<string, string>;
  verified?: string[];
  variants: {
    key: string;
    label: string;
    dine?: string | null;
    delivery?: string | null;
    condition?: string;
    evidence?: string;
    priceStatus?: string;
  }[];
}

export const restaurantsSeed: RestaurantVO[] = [
  {
    profile: {
      restaurantId: 'menya-kaze',
      name: 'Menya Kaze',
      nameZh: '風麺屋',
      address: 'Anzac Pde, Kingsford NSW（示例地址）',
      area: 'sydney_kingsford',
      cuisine: 'JAPANESE',
      venueType: 'restaurant',
      dineIn: true,
      delivery: true,
      deliveryUrl: 'https://www.ubereats.com/au/store/example-menya-kaze',
      mapsUrl: 'https://maps.google.com/?q=Menya+Kaze+Kingsford',
      deliveryFee: null,
      observedAt: ago(21),
    },
    distanceMeters: 400,
    openingStatus: 'OPEN',
    hoursObservedAt: ago(21),
    overviewStatus: 'READY',
    overview: {
      text: [
        '以拉面为主，酱油和豚骨两种汤底都有大份可选。本店菜单里 AUD 18 以内的主食有 3 道。',
        '可以看看：Shoyu Ramen（常规 AUD 16.90）',
        '素食选项只有 1 道，过敏原资料未知',
        '口味、服务和环境：资料里没有，我不评价',
      ],
      generatedAt: ago(1),
      catalogRevision: 1218,
      sources: [
        { label: '门店菜单照片' },
        { label: 'Uber Eats 门店页' },
        { label: '营业时间观测' },
      ],
    },
    excludedFees: [{ type: 'DELIVERY_FEE', amount: null }],
    catalogRevision: 1218,
  },
  {
    profile: {
      restaurantId: 'donburi-ya',
      name: 'Donburi Ya',
      area: 'sydney_kingsford',
      address: 'Anzac Pde, Kingsford NSW（示例地址）',
      cuisine: 'JAPANESE',
      venueType: 'restaurant',
      dineIn: true,
      delivery: null,
      mapsUrl: 'https://maps.google.com/?q=Donburi+Ya',
      observedAt: ago(9),
    },
    distanceMeters: 700,
    openingStatus: 'HOURS_UNKNOWN',
    hoursObservedAt: ago(120),
    overviewStatus: 'NOT_READY',
    excludedFees: [],
    catalogRevision: 1218,
  },
  {
    profile: {
      restaurantId: 'little-sushi',
      name: 'Little Sushi Bar',
      area: 'sydney_kingsford',
      address: 'Gardeners Rd, Kingsford NSW（示例地址）',
      cuisine: 'JAPANESE',
      venueType: 'restaurant',
      dineIn: true,
      delivery: true,
      deliveryUrl: 'https://www.ubereats.com/au/store/example-little-sushi',
      mapsUrl: 'https://maps.google.com/?q=Little+Sushi+Bar',
      deliveryFee: '4.99',
      feeObservedAt: ago(0.2),
      observedAt: ago(17),
    },
    distanceMeters: null,
    openingStatus: 'OPEN',
    hoursObservedAt: ago(17),
    overviewStatus: 'NOT_READY',
    excludedFees: [
      { type: 'DELIVERY_FEE', amount: { amount: '4.99', currency: 'AUD' }, observedAt: ago(0.2) },
    ],
    catalogRevision: 1218,
  },
  {
    profile: {
      restaurantId: 'lanzhou-house',
      name: 'Lan Zhou Noodle House',
      nameZh: '兰州拉面馆',
      area: 'sydney_kingsford',
      address: 'Anzac Pde, Kingsford NSW（示例地址）',
      cuisine: 'CHINESE',
      subCuisine: 'NORTHWEST_XINJIANG',
      venueType: 'restaurant',
      dineIn: true,
      delivery: true,
      deliveryUrl: 'https://www.ubereats.com/au/store/example-lanzhou',
      mapsUrl: 'https://maps.google.com/?q=Lan+Zhou+Noodle+House',
      observedAt: ago(9),
    },
    distanceMeters: 900,
    openingStatus: 'OPEN',
    hoursObservedAt: ago(9),
    overviewStatus: 'NOT_READY',
    excludedFees: [{ type: 'DELIVERY_FEE', amount: null }],
    catalogRevision: 1218,
  },
  {
    profile: {
      restaurantId: 'pho-kensington',
      name: 'Phở Kensington',
      area: 'sydney_kensington',
      address: 'Anzac Pde, Kensington NSW（示例地址）',
      cuisine: 'VIETNAMESE',
      venueType: 'restaurant',
      dineIn: true,
      delivery: false,
      mapsUrl: 'https://maps.google.com/?q=Pho+Kensington',
      observedAt: ago(5),
    },
    distanceMeters: 1300,
    openingStatus: 'CLOSED',
    hoursObservedAt: ago(5),
    overviewStatus: 'NOT_READY',
    excludedFees: [],
    catalogRevision: 1218,
  },
];

const dishSeeds: DishSeed[] = [
  {
    dishId: 'shoyu-ramen',
    restaurantId: 'menya-kaze',
    dishName: 'Shoyu Ramen',
    nameZh: '酱油拉面',
    dishType: 'NOODLES',
    facets: {
      allergen_wheat: 'PRESENT',
      allergen_gluten: 'LIKELY_PRESENT',
      allergen_soy: 'CONFIRMED_PRESENT',
      allergen_peanut: 'CONFIRMED_ABSENT',
      allergen_egg: 'LIKELY_PRESENT',
      allergen_fish: 'LIKELY_PRESENT',
      allergen_tree_nut: 'UNKNOWN',
      allergen_sesame: 'UNKNOWN',
      protein_pork: 'PRESENT',
    },
    verified: ['allergen_peanut', 'allergen_soy'],
    variants: [
      { key: 'regular', label: '常规 Regular', dine: '16.90', delivery: '19.40' },
      {
        key: 'large',
        label: '大份 Large',
        dine: '19.90',
        delivery: null,
        evidence: 'PHOTO_INFERRED',
      },
    ],
  },
  {
    dishId: 'tonkotsu-ramen',
    restaurantId: 'menya-kaze',
    dishName: 'Tonkotsu Ramen',
    nameZh: '豚骨拉面',
    dishType: 'NOODLES',
    facets: {
      allergen_gluten: 'LIKELY_PRESENT',
      allergen_peanut: 'UNKNOWN',
      protein_pork: 'PRESENT',
    },
    variants: [
      { key: 'regular', label: '常规 Regular', dine: '17.90', delivery: '20.40' },
      { key: 'large', label: '大份 Large', dine: '20.90', delivery: '23.40' },
    ],
  },
  {
    dishId: 'spicy-miso',
    restaurantId: 'menya-kaze',
    dishName: 'Spicy Miso Ramen',
    nameZh: '辣味噌拉面',
    dishType: 'NOODLES',
    facets: {
      allergen_sesame: 'CONFIRMED_PRESENT',
      allergen_peanut: 'CONFIRMED_ABSENT',
      allergen_gluten: 'PRESENT',
    },
    verified: ['allergen_sesame', 'allergen_peanut'],
    variants: [{ key: 'regular', label: '常规 Regular', dine: '18.50', delivery: '21.00' }],
  },
  {
    dishId: 'veg-ramen',
    restaurantId: 'menya-kaze',
    dishName: 'Vegetable Ramen',
    nameZh: '蔬菜拉面',
    dishType: 'NOODLES',
    facets: { allergen_peanut: 'UNKNOWN', allergen_gluten: 'UNKNOWN' },
    variants: [
      { key: 'regular', label: '常规 Regular', dine: null, delivery: null, priceStatus: 'UNKNOWN' },
    ],
  },
  {
    dishId: 'karaage-don',
    restaurantId: 'donburi-ya',
    dishName: 'Chicken Karaage Don',
    nameZh: '唐扬鸡肉盖饭',
    dishType: 'RICE_BOWL',
    facets: {
      allergen_peanut: 'UNKNOWN',
      allergen_egg: 'LIKELY_PRESENT',
      protein_chicken: 'PRESENT',
    },
    variants: [{ key: 'regular', label: '常规 Regular', dine: '15.50' }],
  },
  {
    dishId: 'salmon-don',
    restaurantId: 'donburi-ya',
    dishName: 'Salmon Don',
    nameZh: '三文鱼盖饭',
    dishType: 'RICE_BOWL',
    facets: { allergen_fish: 'PRESENT', allergen_peanut: 'UNKNOWN', protein_seafood: 'PRESENT' },
    variants: [{ key: 'regular', label: '常规 Regular', dine: '17.50', condition: 'MEMBER' }],
  },
  {
    dishId: 'avocado-roll',
    restaurantId: 'little-sushi',
    dishName: 'Avocado Roll (6 pcs)',
    nameZh: '牛油果卷（6 件）',
    dishType: 'SUSHI_SASHIMI',
    facets: {
      allergen_peanut: 'CONFIRMED_ABSENT',
      allergen_sesame: 'LIKELY_PRESENT',
      allergen_soy: 'UNKNOWN',
    },
    verified: ['allergen_peanut'],
    variants: [{ key: 'six', label: '6 件', dine: '9.80', delivery: '11.80' }],
  },
  {
    dishId: 'beef-noodle',
    restaurantId: 'lanzhou-house',
    dishName: 'Beef Brisket Noodle Soup',
    nameZh: '牛腩面',
    dishType: 'NOODLES',
    facets: { allergen_peanut: 'UNKNOWN', allergen_gluten: 'PRESENT', protein_beef: 'PRESENT' },
    variants: [
      { key: 'regular', label: '常规 Regular', dine: '15.80', delivery: '18.30' },
      { key: 'egg', label: '加溏心蛋', dine: '2.50', condition: 'ADDON_SIDE' },
    ],
  },
  {
    dishId: 'hand-pulled',
    restaurantId: 'lanzhou-house',
    dishName: 'Hand-pulled Beef Noodles',
    nameZh: '兰州牛肉拉面',
    dishType: 'NOODLES',
    facets: { allergen_peanut: 'UNKNOWN', allergen_gluten: 'PRESENT', protein_beef: 'PRESENT' },
    variants: [
      {
        key: 'regular',
        label: '常规 Regular',
        dine: '14.90',
        delivery: '17.40',
        condition: 'GUEST',
      },
    ],
  },
  {
    dishId: 'pho-bo',
    restaurantId: 'pho-kensington',
    dishName: 'Phở Bò Tái',
    nameZh: '生牛肉河粉',
    dishType: 'NOODLES',
    facets: {
      allergen_fish: 'LIKELY_PRESENT',
      allergen_peanut: 'CONFIRMED_ABSENT',
      protein_beef: 'PRESENT',
    },
    verified: ['allergen_peanut'],
    variants: [
      { key: 'small', label: '小份 Small', dine: '14.50' },
      { key: 'large', label: '大份 Large', dine: '17.00', condition: 'PROMO' },
    ],
  },
];

function restaurantName(id: string) {
  return restaurantsSeed.find((r) => r.profile.restaurantId === id)?.profile.name ?? id;
}

function distance(id: string) {
  return restaurantsSeed.find((r) => r.profile.restaurantId === id)?.distanceMeters ?? null;
}

/** 展开成“每个渠道每个规格一条报价” */
export function allOffers(): ItemVO[] {
  const out: ItemVO[] = [];
  for (const d of dishSeeds) {
    for (const v of d.variants) {
      const channels: [string, string, string | null | undefined][] = [
        ['DINE_IN', 'GOOGLE_MAPS', v.dine],
        ['DELIVERY', 'UBER_EATS', v.delivery],
      ];
      for (const [mode, channel, amount] of channels) {
        if (amount === undefined) continue;
        const evidence = v.evidence ?? 'OBSERVED';
        const known = amount !== null && evidence === 'OBSERVED' && v.priceStatus !== 'UNKNOWN';
        out.push({
          priceId: `${d.dishId}:${v.key}:${mode}`,
          dishId: d.dishId,
          restaurantId: d.restaurantId,
          restaurantName: restaurantName(d.restaurantId),
          dishName: d.dishName,
          nameZh: d.nameZh,
          dishType: d.dishType,
          variantKey: v.key,
          variantLabel: v.label,
          mode,
          channel,
          price: known ? { amount, currency: 'AUD' } : { amount: null, currency: 'AUD' },
          priceStatus: known ? 'KNOWN' : 'UNKNOWN',
          priceCondition: v.condition ?? 'STANDARD',
          evidence,
          freshness: known ? 'FRESH' : 'UNKNOWN',
          observedAt: mode === 'DINE_IN' ? ago(21) : ago(0.3),
          budgetScope: 'MENU_SUBTOTAL',
          excludedFees: mode === 'DELIVERY' ? [{ type: 'DELIVERY_FEE', amount: null }] : [],
          facets: d.facets,
          verifiedAttributes: d.verified ?? [],
          warnings: v.condition === 'GUEST' ? ['GUEST_ENTRY_CONDITIONS'] : [],
          catalogRevision: 1218,
          distanceMeters: distance(d.restaurantId),
        });
      }
    }
  }
  return out;
}

export const taxonomy = {
  areas: ['sydney_kingsford', 'sydney_kensington'],
  cuisines: ['CHINESE', 'JAPANESE', 'VIETNAMESE', 'KOREAN', 'THAI'],
  venueTypes: ['restaurant', 'pub_bistro', 'food_court', 'fast_food'],
  allergens: [
    'peanut',
    'tree_nut',
    'milk',
    'egg',
    'sesame',
    'fish',
    'crustacea',
    'mollusc',
    'soy',
    'wheat',
    'gluten',
  ],
  proteins: ['pork', 'beef', 'chicken', 'lamb_goat', 'seafood', 'other_poultry'],
  diet: ['vegetarian', 'vegan', 'halal', 'gluten_free'],
};
