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
    /** OBSERVED（默认）或 INFERRED（照片推断） */
    evidence?: string;
    /** 默认 VALID；也可以是 UNPRICED / OBSCURED_IN_IMAGE / ZERO_REQUIRES_OPTIONS */
    priceStatus?: string;
    /** 该规格自己的过敏原结论（人工核实按规格记录，P0-04） */
    facets?: Record<string, string>;
    verified?: string[];
  }[];
}

/** 每家店菜单的观测天数：堂食 7 天内算新鲜（Java CatalogMapper），Phở Kensington 故意超期 */
const MENU_DAYS: Record<string, number> = {
  'menya-kaze': 3,
  'donburi-ya': 5,
  'little-sushi': 2,
  'lanzhou-house': 4,
  'pho-kensington': 10,
};
const DELIVERY_DAYS = 0.3;
const maps = (q: string) =>
  `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(q)}`;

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
      mapsUrl: maps('Menya Kaze Kingsford'),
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
      delivery: false,
      mapsUrl: maps('Donburi Ya Kingsford'),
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
      mapsUrl: maps('Little Sushi Bar Kingsford'),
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
      mapsUrl: maps('Lan Zhou Noodle House Kingsford'),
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
      mapsUrl: maps('Pho Kensington'),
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
        evidence: 'INFERRED',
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
      { key: 'lunch', label: '午市 Lunch', dine: '15.90', condition: 'BEFORE_4PM' },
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
    variants: [
      { key: 'regular', label: '常规 Regular', dine: '18.50', delivery: '21.00' },
      {
        // 同一道菜的沙爹汤底规格：人工核实含花生，和常规规格结论相反
        key: 'satay',
        label: '沙爹汤底 Satay',
        dine: '19.50',
        facets: {
          allergen_sesame: 'CONFIRMED_PRESENT',
          allergen_peanut: 'CONFIRMED_PRESENT',
          allergen_gluten: 'PRESENT',
        },
        verified: ['allergen_sesame', 'allergen_peanut'],
      },
    ],
  },
  {
    dishId: 'veg-ramen',
    restaurantId: 'menya-kaze',
    dishName: 'Vegetable Ramen',
    nameZh: '蔬菜拉面',
    dishType: 'NOODLES',
    facets: { allergen_peanut: 'UNKNOWN', allergen_gluten: 'UNKNOWN' },
    variants: [
      {
        key: 'regular',
        label: '常规 Regular',
        dine: null,
        delivery: null,
        priceStatus: 'UNPRICED',
      },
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
    variants: [{ key: 'regular', label: '常规 Regular', dine: '17.50', condition: 'MEMBER_ONLY' }],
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
    variants: [{ key: 'regular', label: '常规 Regular', dine: '15.80', delivery: '18.30' }],
  },
  {
    // 加料是单独的一道菜（Java dishType = ADDON_SIDE），不进预算、不当起价
    dishId: 'soft-egg',
    restaurantId: 'lanzhou-house',
    dishName: 'Soft-boiled Egg (add-on)',
    nameZh: '加溏心蛋',
    dishType: 'ADDON_SIDE',
    facets: { allergen_egg: 'PRESENT' },
    variants: [{ key: 'one', label: '1 个', dine: '2.50' }],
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

/** Java 的新鲜度：堂食 7 天、外卖 24 小时内为 FRESH */
function freshness(mode: string, observedAt: string, known: boolean) {
  if (!known) return 'UNKNOWN';
  const age = now() - Date.parse(observedAt);
  return age <= (mode === 'DINE_IN' ? 7 * DAY : DAY) ? 'FRESH' : 'STALE';
}

/** 展开成“每个渠道每个规格一条报价”（字段与 Java CatalogMapper 一致；没有距离） */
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
        const priceStatus = v.priceStatus ?? (amount === null ? 'UNPRICED' : 'VALID');
        const known = amount !== null && priceStatus === 'VALID';
        const observedAt = ago(
          mode === 'DINE_IN' ? (MENU_DAYS[d.restaurantId] ?? 3) : DELIVERY_DAYS,
        );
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
          portion: 'SINGLE',
          mode,
          channel,
          price: known ? { amount, currency: 'AUD' } : null,
          priceStatus,
          priceCondition: v.condition ?? 'STANDARD',
          evidence,
          freshness: freshness(mode, observedAt, known && evidence === 'OBSERVED'),
          observedAt,
          budgetScope: 'MENU_SUBTOTAL',
          excludedFees: mode === 'DELIVERY' ? [{ type: 'DELIVERY_FEE', amount: null }] : [],
          facets: v.facets ?? d.facets,
          verifiedAttributes: v.verified ?? d.verified ?? [],
          warnings: v.condition === 'GUEST' ? ['GUEST_ENTRY_CONDITIONS'] : [],
          catalogRevision: 1218,
        });
      }
    }
  }
  return out;
}

/** Java CatalogData 的取值（只列 mock 用到的区域与菜系） */
export const taxonomy = {
  areas: ['sydney_kingsford', 'sydney_kensington'],
  cuisines: ['CHINESE', 'JAPANESE', 'VIETNAMESE', 'KOREAN', 'THAI'],
  subCuisines: ['NORTHWEST_XINJIANG'],
  venueTypes: ['restaurant', 'pub_bistro', 'food_court', 'fast_food'],
  dishTypes: [
    'NOODLES',
    'RICE_BOWL',
    'STIR_FRY_MAIN',
    'SOUP_STEW',
    'HOTPOT_MALATANG_ODEN',
    'BBQ_GRILL_SKEWER',
    'CURRY',
    'SUSHI_SASHIMI',
    'BURGER_SANDWICH_WRAP',
    'PIZZA_PASTA',
    'DIM_SUM_DUMPLING',
    'APPETIZER_SNACK',
    'SALAD_LIGHT',
    'SET_COMBO',
    'DESSERT',
    'BEVERAGE',
    'ADDON_SIDE',
    'OTHER',
  ],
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
    'lupin',
    'wheat',
    'gluten',
  ],
  proteins: ['pork', 'beef', 'chicken', 'lamb_goat', 'seafood', 'other_poultry'],
  diet: ['vegetarian', 'vegan', 'halal', 'gluten_free'],
  spice: ['NONE', 'MILD', 'MEDIUM', 'HOT'],
  portion: ['SINGLE', 'SHARED'],
};
