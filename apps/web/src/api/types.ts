/**
 * 与 contracts/openapi/business-api.json 对齐的前端类型（只取前端用到的字段）。
 * 对 OpenAPI 只写成 Map 的响应（会话详情、额度、SSE result），按 Java 实现补全字段，见 docs/frontend-web/api-opus.md。
 */
export interface ApiResult<T> {
  code: string;
  biz_code?: string;
  message?: string;
  data: T;
  request_id?: string;
  retryable: boolean;
  timestamp?: string;
}

export interface Money {
  amount: string | null;
  currency: string;
}

/** Java CatalogService.fees：配送费可能已知；服务费、小额订单费目前恒为未知（amount=null） */
export type FeeType = 'DELIVERY_FEE' | 'SERVICE_FEE' | 'SMALL_ORDER_FEE';

export interface Fee {
  type: FeeType | string;
  amount: Money | null;
  observedAt?: string | null;
}

export type Mode = 'DINE_IN' | 'DELIVERY';
export type AllergenMode = 'EXCLUDE_PRESENT' | 'STRICT';
export type EmptyReason = 'NO_MATCH' | 'STRICT_NO_VERIFIED_DATA' | 'REQUIRED_OPTIONS_UNKNOWN';

export interface Window {
  day: number;
  start: number;
  end: number;
}

export interface Venue {
  restaurantId: string;
  name: string;
  nameEn?: string | null;
  nameZh?: string | null;
  address?: string | null;
  area?: string | null;
  cuisine?: string | null;
  subCuisine?: string | null;
  venueType?: string | null;
  budgetTier?: string | null;
  dineIn?: boolean | null;
  delivery?: boolean | null;
  deliveryUrl?: string | null;
  mapsUrl?: string | null;
  deliveryFee?: string | null;
  feeObservedAt?: string | null;
  dineInMedian?: string | null;
  deliveryMedian?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  rating?: number | null;
  observedAt?: string | null;
  servesLunch?: boolean | null;
  windows?: Window[];
}

export type OpeningStatus = 'OPEN' | 'CLOSED' | 'HOURS_UNKNOWN';

export interface AiOverview {
  text: string[];
  generatedAt: string;
  catalogRevision: number;
  sources: { label: string; url?: string }[];
}

export interface RestaurantVO {
  profile: Venue;
  distanceMeters?: number | null;
  openingStatus: OpeningStatus | string;
  hoursObservedAt?: string | null;
  overviewStatus: 'READY' | 'NOT_READY' | string;
  /** 概览正文；OpenAPI 尚无此字段，后端加上前为可选，见 API 说明 */
  overview?: AiOverview | null;
  excludedFees?: Fee[];
  catalogRevision?: number;
  /** 前端搜索结果展示用：符合条件的菜品数与示例（来自同条件的菜品查询） */
  matchCount?: number;
  sample?: ItemVO | null;
}

/**
 * CatalogValidation：allergen_* 取 CONFIRMED_PRESENT / LIKELY_PRESENT / UNKNOWN / CONFIRMED_ABSENT；
 * protein_* 取 PRESENT / LIKELY_PRESENT / UNKNOWN（人工核实可为 CONFIRMED_ABSENT）；
 * cert_* 另有 OPTION_AVAILABLE。是否人工核实只看 verifiedAttributes。
 */
export type FacetValue =
  | 'CONFIRMED_PRESENT'
  | 'PRESENT'
  | 'LIKELY_PRESENT'
  | 'CONFIRMED_ABSENT'
  | 'OPTION_AVAILABLE'
  | 'UNKNOWN'
  | string;

/** CatalogValidation：价格状态、价格条件、证据来源 */
export type PriceStatus = 'VALID' | 'ZERO_REQUIRES_OPTIONS' | 'UNPRICED' | 'OBSCURED_IN_IMAGE';
export type PriceCondition =
  'STANDARD' | 'BEFORE_4PM' | 'AFTER_4PM' | 'GUEST' | 'MEMBER_ONLY' | 'PROMO' | 'UNKNOWN';

export interface ItemVO {
  priceId: string;
  dishId: string;
  restaurantId: string;
  restaurantName: string;
  dishName: string;
  nameZh?: string | null;
  nameEn?: string | null;
  description?: string | null;
  dishType?: string | null;
  variantKey: string;
  variantLabel?: string | null;
  portion?: string | null;
  spiceLevel?: string | null;
  mode: Mode | string;
  channel: string;
  price: Money | null;
  priceStatus: PriceStatus | string;
  priceCondition: PriceCondition | string;
  /** OBSERVED 实际观测；INFERRED 照片推断（不显示价格、不进预算） */
  evidence: 'OBSERVED' | 'INFERRED' | string;
  /** FRESH / STALE / UNKNOWN（堂食 7 天、外卖 24 小时内为 FRESH） */
  freshness: string;
  observedAt?: string | null;
  budgetScope?: string;
  excludedFees?: Fee[];
  facets: Record<string, FacetValue>;
  verifiedAttributes?: string[];
  warnings: string[];
  catalogRevision?: number;
  /** 菜品所在门店距离（搜索结果带出） */
  distanceMeters?: number | null;
}

export interface Page<T> {
  items: T[];
  cursor?: string | null;
  emptyReason?: EmptyReason | string | null;
  /** Java 目前不返回总数（见 API 说明缺口）；缺省时界面只显示已加载数量 */
  total?: number | null;
}

export type Taxonomy = Record<string, string[]>;

export interface Profile {
  id: number;
  email: string;
  emailVerified: boolean;
  roles: string[];
}

export interface TokenVO {
  accessToken: string;
  expiresIn: number;
  user: Profile;
}

export interface AiUsage {
  requests: number;
  limit: number;
  reset_at: string;
  active: number;
}

export interface Conversation {
  id: string;
  title: string;
  version: number;
  createdAt: string;
  expiresAt: string;
}

/**
 * Java RecommendationService.execute 组装的 result。variantLabel / observedAt / distanceMeters
 * Java 目前不返回（API 说明 §3 缺口），前端按可选处理：缺失时显示规格 key 与“观测时间未知”。
 * `model` 字段即使存在也不展示（ADR 0014）。
 */
export interface RecommendationResult {
  priceId?: string;
  dishId?: string;
  variantKey?: string;
  variantLabel?: string | null;
  restaurantId?: string;
  restaurantName?: string;
  dishName?: string;
  mode?: string;
  channel?: string;
  catalogRevision?: number;
  quantity?: number;
  warnings?: string[];
  verificationRevision?: number;
  subtotal?: { amount: string; currency: string; scope: string };
  notice?: string;
  reason?: string;
  distanceMeters?: number | null;
  observedAt?: string | null;
  truncated?: boolean;
  items?: unknown[];
  emptyReason?: 'NO_CANDIDATES' | 'STRICT_NO_VERIFIED_DATA' | string;
}

export interface ConversationTurn {
  requestId: string;
  version: number;
  message: string;
  state: string;
  /** 结果被服务端隐藏（数据已变更）时为 null */
  result: RecommendationResult | null;
}

export interface ConversationDetail {
  conversation: Conversation;
  turns: ConversationTurn[];
}

export interface RequestStatus {
  requestId: string;
  state: string;
  conversationVersion?: number | null;
  errorCode?: string | null;
  reconciliationRequired?: boolean;
  result?: RecommendationResult | null;
}

/** 推荐请求的已确认条件（§5.5 条件栏） */
export interface ChatConditions {
  mode: Mode;
  area: string | null;
  /** 菜品小计上限（AUD，两位小数字符串）。推荐接口必须带 budget */
  budget: string;
  allergens: string[];
  /** 不吃的肉类 / 海鲜（Java excludeProteins：pork、beef、chicken、lamb_goat、seafood、other_poultry） */
  excludeProteins: string[];
  allergenMode: AllergenMode;
}
