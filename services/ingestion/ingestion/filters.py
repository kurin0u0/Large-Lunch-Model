from __future__ import annotations

import re
from dataclasses import dataclass

from .config import ScraperConfig

# Categories to EXCLUDE per user requirement A3:
# Exclude cafes, bubble tea/milk tea shops, dessert shops, bakeries, and non-restaurant retail.
EXCLUDED_CATEGORY_KEYWORDS = (
    # Cafes & coffee
    "cafe",
    "café",
    "coffee shop",
    "coffee store",
    "coffee roaster",
    "coffee stand",
    "espresso bar",
    "tea house",
    "tea store",
    "tea shop",
    "tea room",
    # Bubble tea / drinks / juice
    "bubble tea",
    "milk tea",
    "boba",
    "juice shop",
    "juice bar",
    "smoothie",
    "acai",
    "açaí",
    "beverage",
    # Desserts / sweets / ice cream
    "dessert",
    "ice cream",
    "gelato",
    "frozen yogurt",
    "yogurt shop",
    "sweet shop",
    "sweets",
    "confectionery",
    "chocolate",
    "chocolatier",
    "creperie",
    "crêperie",
    "waffle",
    "pudding",
    # Bakeries / pastry / cake / donut
    "bakery",
    "cake shop",
    "pastry shop",
    "patisserie",
    "pâtisserie",
    "donut",
    "doughnut",
    "bagel shop",
    "pie shop",
    "cookie shop",
    "cupcake",
    # Non-restaurant retail / venues that leak into Google Maps restaurant queries
    "supermarket",
    "grocery",
    "convenience store",
    "liquor store",
    "bottle shop",
    "butcher",
    "fish market",
    "fruit and vegetable",
    "produce market",
    "night club",
    "nightclub",
    "gas station",
    "petrol station",
    "pharmacy",
    "chemist",
    "tobacco",
    "newsstand",
    "shopping mall",
    "shopping center",
    "shopping centre",
    "department store",
    "asian grocery",
    "caterer",
    "catering",
    "food producer",
    "wholesaler",
    "event venue",
    "function room",
    "cooking class",
    "hotel",
    "motel",
    "hostel",
    "bowling",
    "karaoke",
)

# Name-level patterns for cafes / bubble tea / desserts / bakeries even when Google Maps tags them "Takeout" or "Restaurant"
EXCLUDED_NAME_PATTERNS = (
    r"\bcafe\b",
    r"\bcafé\b",
    r"\bcoffee\b",
    r"\bespresso\b",
    r"\broasters?\b",
    r"\bbarista\b",
    r"\bbubble\s*tea\b",
    r"\bmilk\s*tea\b",
    r"\bboba\b",
    r"\bgong\s*cha\b",
    r"\bchatime\b",
    r"\bsharetea\b",
    r"\bcoco\s*fresh\b",
    r"\bheytea\b",
    r"\bmachi\s*machi\b",
    r"\bxing\s*fu\s*tang\b",
    r"\btiger\s*sugar\b",
    r"\bgotcha\b",
    r"\bmilksha\b",
    r"\bmixue\b",
    r"\bchagee\b",
    r"\bmolly\s*tea\b",
    r"\btop\s*tea\b",
    r"\beasyway\b",
    r"\byifang\b",
    r"\btea\s*plus\b",
    r"\btea\s*bar\b",
    r"\bboost\s*juice\b",
    r"\bjuice\b",
    r"\bacai\b",
    r"\baçaí\b",
    r"\bdessert\b",
    r"\bice\s*cream\b",
    r"\bgelato\b",
    r"\bgelateria\b",
    r"\byo-?chi\b",
    r"\bmeet\s*fresh\b",
    r"\bbakery\b",
    r"\bbakers?\s*delight\b",
    r"\bbreadtop\b",
    r"\bpatisserie\b",
    r"\bpâtisserie\b",
    r"\bcake\s*shop\b",
    r"\bcakes?\b",
    r"\bpastry\b",
    r"\bdonut\b",
    r"\bdoughnut\b",
    r"\bkrispy\s*kreme\b",
    r"\bstarbucks\b",
    r"\bgloria\s*jean",
    r"\bthe\s*coffee\s*club\b",
    r"\bcotti\s*coffee\b",
    r"\bluckin\b",
    r"\bhokkaido\s*baked\b",
    r"\bchurros\b",
    r"\bchocolat",
    r"^bp$",
    r"\b7-?eleven\b",
    r"\bampol\b",
    r"\bcaltex\b",
    r"\bcoles\s+express\b",
    r"奶茶",
    r"茶饮",
    r"甜品",
    r"糖水",
    r"蛋糕",
    r"烘焙",
    r"面包",
    r"咖啡",
    r"冰淇淋",
    r"鲜芋仙",
    r"蜜雪冰城",
    r"喜茶",
    r"霸王茶姬",
)

# Exceptions: real meal restaurants whose name happens to contain "cafe" (e.g. Hong Kong Cafe / Cha Chaan Teng, Kopitiam)
MEAL_RESTAURANT_NAME_WHITELIST = (
    r"hong\s*kong\s*cafe",
    r"hk\s*cafe",
    r"cha\s*chaan\s*teng",
    r"茶餐厅",
    r"茶餐廳",
    r"大排档",
    r"冰室",
    r"kopitiam",
)

MEAL_CATEGORY_KEYWORDS = (
    "restaurant",
    "bistro",
    "diner",
    "eatery",
    "grill",
    "bbq",
    "barbecue",
    "noodle",
    "ramen",
    "dumpling",
    "hot pot",
    "hotpot",
    "sushi",
    "izakaya",
    "curry",
    "kebab",
    "pizza",
    "burger",
    "chicken",
    "seafood",
    "steak",
    "thai",
    "chinese",
    "indonesian",
    "malaysian",
    "vietnamese",
    "japanese",
    "korean",
    "indian",
    "italian",
    "mexican",
    "lebanese",
    "greek",
    "turkish",
    "taiwanese",
    "cantonese",
    "sichuan",
    "hunan",
    "shanghai",
    "malatang",
    "pho",
    "laksa",
    "poke",
    "fast food",
    "takeout",
    "takeaway",
    "food court",
    "brasserie",
    "pub",
    "gastropub",
    "tavern",
    "cha chaan teng",
    "sandwich shop",
    "salad shop",
    "oden",
)


@dataclass(frozen=True)
class FilterDecision:
    keep: bool
    reason: str
    venue_type: str = "restaurant"
    cuisine_tags: tuple[str, ...] = ()


def is_in_target_suburb(
    address: str | None,
    lat: float | None,
    lng: float | None,
    cfg: ScraperConfig | None = None,
) -> tuple[bool, str]:
    """Verify the restaurant is actually in the configured target suburb (e.g. Kingsford 2032 or Kensington 2033/2052)."""
    cfg = cfg or ScraperConfig()
    addr_lower = (address or "").lower()
    target_suburb = cfg.suburb.lower()
    target_postcodes = (cfg.postcode, *cfg.extra_postcodes)

    all_sydney_suburbs = (
        "kingsford",
        "kensington",
        "randwick",
        "maroubra",
        "daceyville",
        "eastlakes",
        "pagewood",
        "coogee",
        "zetland",
        "mascot",
        "rosebery",
        "matraville",
        "botany",
        "hillsdale",
        "surry hills",
        "haymarket",
        "waterloo",
        "moore park",
        "centennial park",
        "redfern",
        "alexandria",
        "sydney nsw 2000",
    )
    other_suburbs = tuple(s for s in all_sydney_suburbs if s != target_suburb)

    has_target_name = target_suburb in addr_lower
    has_target_pc = any(re.search(rf"\b{re.escape(pc)}\b", addr_lower) is not None for pc in target_postcodes)

    # Check if address explicitly names a DIFFERENT suburb without naming the target suburb
    if not has_target_name:
        for other in other_suburbs:
            if other in addr_lower:
                # Special case: UNSW addresses like "Gate 2 High St, Kensington NSW 2052" have has_target_name=True;
                # if an address says "Kingsford NSW 2033" while targeting Kensington, only accept if postcode matches target
                if not has_target_pc:
                    return False, f"address_in_other_suburb:{other}"

    if has_target_name or has_target_pc:
        return True, f"address_matches_{target_suburb}"

    # Fallback to tight core bounding box if address is missing suburb text
    if lat is not None and lng is not None:
        if cfg.core_min_lat <= lat <= cfg.core_max_lat and cfg.core_min_lng <= lng <= cfg.core_max_lng:
            return True, f"within_{target_suburb}_core_bbox"
        return False, f"outside_{target_suburb}_bbox:({lat:.5f},{lng:.5f})"

    return False, f"missing_{target_suburb}_address_and_coords"


def is_in_kingsford(
    address: str | None,
    lat: float | None,
    lng: float | None,
    cfg: ScraperConfig | None = None,
) -> tuple[bool, str]:
    """Backwards-compatible alias delegating to is_in_target_suburb."""
    return is_in_target_suburb(address, lat, lng, cfg)


def extract_cuisine_tags(primary_category: str | None, categories: list[str] | None = None) -> list[str]:
    """Extract clean cuisine tags from Google Maps / delivery platform categories."""
    known_cuisines = {
        "chinese": "Chinese",
        "cantonese": "Cantonese",
        "sichuan": "Sichuan",
        "szechuan": "Sichuan",
        "hunan": "Hunan",
        "shanghai": "Shanghainese",
        "taiwanese": "Taiwanese",
        "hong kong": "Hong Kong",
        "dim sum": "Dim Sum",
        "dumpling": "Dumplings",
        "hot pot": "Hot Pot",
        "hotpot": "Hot Pot",
        "malatang": "Malatang",
        "noodle": "Noodles",
        "indonesian": "Indonesian",
        "malaysian": "Malaysian",
        "singaporean": "Singaporean",
        "japanese": "Japanese",
        "ramen": "Ramen",
        "sushi": "Sushi",
        "izakaya": "Japanese",
        "korean": "Korean",
        "thai": "Thai",
        "vietnamese": "Vietnamese",
        "pho": "Vietnamese",
        "indian": "Indian",
        "nepalese": "Nepalese",
        "italian": "Italian",
        "pizza": "Pizza",
        "burger": "Burgers",
        "kebab": "Kebab",
        "turkish": "Turkish",
        "lebanese": "Lebanese",
        "middle eastern": "Middle Eastern",
        "greek": "Greek",
        "mexican": "Mexican",
        "american": "American",
        "australian": "Australian",
        "seafood": "Seafood",
        "chicken": "Chicken",
        "bbq": "BBQ",
        "barbecue": "BBQ",
        "fast food": "Fast Food",
        "asian": "Asian",
        "halal": "Halal",
        "vegetarian": "Vegetarian",
        "vegan": "Vegan",
    }
    raw_texts = []
    if primary_category:
        raw_texts.append(primary_category.lower())
    for c in categories or []:
        if c:
            raw_texts.append(c.lower())
    joined = " | ".join(raw_texts)
    tags: list[str] = []
    for kw, label in known_cuisines.items():
        if kw in joined and label not in tags:
            tags.append(label)
    return tags


def classify_venue(
    name: str,
    primary_category: str | None,
    categories: list[str] | None = None,
) -> FilterDecision:
    """Apply user A3 rule: exclude cafes, bubble tea, dessert shops, bakeries; keep meal restaurants."""
    name_clean = (name or "").strip()
    name_lower = name_clean.lower()
    prim_lower = (primary_category or "").strip().lower()
    all_cats = [c.strip().lower() for c in (categories or []) if c and c.strip()]
    if prim_lower and prim_lower not in all_cats:
        all_cats.insert(0, prim_lower)

    # Check meal-restaurant whitelist for Cha Chaan Teng / Hong Kong Cafe
    is_whitelisted_meal = any(re.search(pat, name_lower) for pat in MEAL_RESTAURANT_NAME_WHITELIST)

    # 1. Check primary category exclusions first
    is_cha_chaan_teng = "cha chaan teng" in prim_lower or "hong kong-style" in prim_lower
    if prim_lower:
        for kw in EXCLUDED_CATEGORY_KEYWORDS:
            if kw in prim_lower:
                if (is_whitelisted_meal or is_cha_chaan_teng) and kw in ("cafe", "café", "tea house", "tea room"):
                    continue
                return FilterDecision(keep=False, reason=f"excluded_primary_category:{prim_lower}")

    # 2. Check if ALL categories are excluded or non-meal
    if all_cats and not is_whitelisted_meal and not is_cha_chaan_teng:
        for cat in all_cats:
            for kw in ("bubble tea", "milk tea", "ice cream", "gelato", "dessert", "bakery", "cake shop", "patisserie", "coffee shop", "cafe", "café", "supermarket", "grocery", "liquor"):
                if kw in cat:
                    # Only keep if primary category is clearly a full restaurant (e.g. "Indonesian restaurant")
                    if not any(mk in prim_lower for mk in ("restaurant", "bistro", "noodle", "dumpling", "hot pot", "sushi", "ramen", "bbq", "grill", "pizza", "burger", "kebab", "chicken")):
                        return FilterDecision(keep=False, reason=f"excluded_secondary_category:{cat}")

    # 3. Check name patterns (catches Gong Cha, Mixue, Yo-Chi, Breadtop, etc. even if tagged Takeout)
    # Note: If primary_category is an explicit cuisine restaurant (e.g. "Chinese restaurant", "Malaysian restaurant"),
    # do NOT exclude solely because the English name contains "cafe" (e.g., "Zhou Mum Cafe", Cha Chaan Teng style).
    explicit_cuisine_restaurant = is_cha_chaan_teng or any(
        k in prim_lower
        for k in (
            "chinese", "cantonese", "sichuan", "hunan", "mandarin", "uyghur", "taiwanese",
            "indonesian", "malaysian", "thai", "vietnamese", "japanese", "korean", "indian",
            "italian", "mexican", "lebanese", "turkish", "greek", "ramen", "noodle", "dumpling",
            "hot pot", "sushi", "kebab", "pizza", "burger", "bbq", "seafood", "steak", "hong kong",
        )
    )
    if not is_whitelisted_meal:
        for pat in EXCLUDED_NAME_PATTERNS:
            if explicit_cuisine_restaurant and pat in (r"\bcafe\b", r"\bcafé\b"):
                continue
            if re.search(pat, name_lower):
                return FilterDecision(keep=False, reason=f"excluded_name_pattern:{pat}")

    # 4. If primary category is present, ensure it looks like a food/meal venue (not a random shop)
    if prim_lower:
        has_meal_kw = any(mk in prim_lower for mk in MEAL_CATEGORY_KEYWORDS)
        if not has_meal_kw and not is_whitelisted_meal:
            # Allow generic food-sounding categories that weren't explicitly excluded only if secondary categories have meal kw
            if not any(any(mk in c for mk in MEAL_CATEGORY_KEYWORDS) for c in all_cats):
                return FilterDecision(keep=False, reason=f"non_meal_primary_category:{prim_lower}")

    venue_type = "fast_food" if "fast food" in prim_lower else (
        "pub_bistro" if any(k in prim_lower for k in ("pub", "bistro", "tavern")) else "restaurant"
    )
    cuisine_tags = tuple(extract_cuisine_tags(primary_category, categories))
    return FilterDecision(keep=True, reason="meal_restaurant", venue_type=venue_type, cuisine_tags=cuisine_tags)
