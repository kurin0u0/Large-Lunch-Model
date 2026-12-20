/** 用户选的排除项：过敏原（allergens）与肉类 / 海鲜（excludeProteins） */
export interface Exclusions {
  allergens: string[];
  proteins: string[];
}

export function hasExclusions(x?: Exclusions | null): x is Exclusions {
  return Boolean(x && (x.allergens.length || x.proteins.length));
}

/** 指定规格的菜品详情链接：带 priceId，详情页高亮该规格并显示它自己的过敏原（P0-04） */
export function dishLink(dishId: string, priceId?: string | null): string {
  const base = `/menu-items/${encodeURIComponent(dishId)}`;
  return priceId ? `${base}?price=${encodeURIComponent(priceId)}` : base;
}
