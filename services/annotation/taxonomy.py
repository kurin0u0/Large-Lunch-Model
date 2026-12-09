"""Standardized dish type taxonomy, cuisine normalization, and deterministic helpers."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re
import uuid


@dataclass(frozen=True)
class DishTypeInfo:
    code: str
    zh: str
    en: str
    description: str


DISH_TYPES: tuple[DishTypeInfo, ...] = (
    DishTypeInfo("NOODLES", "面食/粉类", "Noodles & Rice Noodles", "拉面/牛肉面/炒面/炒粉/米线/河粉/Pho/Laksa/Pad Thai/乌冬面/新疆炒米粉"),
    DishTypeInfo("RICE_BOWL", "米饭/盖饭/炒饭", "Rice Dishes & Donburi", "盖浇饭/炒饭/Nasi Goreng/Nasi Uduk/Donburi/卤肉饭/石锅拌饭/煲仔饭/Biryani"),
    DishTypeInfo("STIR_FRY_MAIN", "热菜/炒菜/主菜", "Stir-Fry & Main Dishes", "中式热菜炒菜/炖菜/烤鱼/牛排/鸡排Schnitzel/Rendang/泰式主菜/炒青菜"),
    DishTypeInfo("SOUP_STEW", "汤类/炖品/粥", "Soups, Stews & Congee", "汤/炖汤/味增汤/Soto/Sop Buntut/冬阴功汤/白粥/皮蛋瘦肉粥/Congee"),
    DishTypeInfo("HOTPOT_MALATANG_ODEN", "火锅/麻辣烫/关东煮", "Hotpot, Malatang & Oden", "火锅/麻辣烫/冒菜/干锅/砂锅煲/关东煮及关东煮单串"),
    DishTypeInfo("BBQ_GRILL_SKEWER", "烧烤/烤肉/烤串", "BBQ, Grill & Skewers", "烤串/羊肉串/铁板烧烤/Satay/Ayam Bakar/烤鸡/炭烤排骨/Pork Ribs"),
    DishTypeInfo("CURRY", "咖喱", "Curry", "泰式咖喱/日式咖喱饭/印度咖喱/Butter Chicken/Massaman/Green Curry"),
    DishTypeInfo("SUSHI_SASHIMI", "寿司/刺身", "Sushi & Sashimi", "寿司卷/握寿司/手卷/刺身/Nigiri/Maki/Sashimi/Sushi Platter"),
    DishTypeInfo("BURGER_SANDWICH_WRAP", "汉堡/三明治/卷饼", "Burgers, Sandwiches & Wraps", "汉堡/Subway三明治/Banh Mi/Kebab/Shawarma/HSP/Burrito/Taco/Wrap/卷饼"),
    DishTypeInfo("PIZZA_PASTA", "披萨/意面", "Pizza & Pasta", "披萨/意大利面/千层面/烩饭Risotto/Gnocchi/Calzone"),
    DishTypeInfo("DIM_SUM_DUMPLING", "饺子/点心/包点", "Dumplings & Dim Sum", "水饺/煎饺/Gyoza/小笼包/包子/馄饨/肠粉/葱油饼/煎饼/早茶点心"),
    DishTypeInfo("APPETIZER_SNACK", "小吃/炸物/前菜", "Appetizers, Snacks & Fried Food", "炸鸡/薯条/春卷/鸡翅/凉菜/卤味/烤冷面/章鱼小丸子/Pempek/咸味Martabak/蒜蓉面包"),
    DishTypeInfo("SALAD_LIGHT", "沙拉/轻食", "Salads & Light Meals", "沙拉/青木瓜沙拉Som Tum/健康谷物碗/Poke Bowl"),
    DishTypeInfo("SET_COMBO", "套餐/拼盘", "Set Menus & Combos", "单人套餐/双人多人套餐/便当Bento/超值组合/Meal Deal/家庭桶/拼盘"),
    DishTypeInfo("DESSERT", "甜品", "Desserts", "甜点/Mochi/冰淇淋/刨冰Es Cendol/Es Campur/芒果糯米饭/甜味Martabak/蛋糕/糖水"),
    DishTypeInfo("BEVERAGE", "饮品", "Beverages & Drinks", "汽水/可乐/茶饮/果汁/奶茶/咖啡/啤酒/饮用水/椰子水/酸梅汤"),
    DishTypeInfo("ADDON_SIDE", "加料/配菜/主食单点", "Add-ons, Sides & Extras", "白米饭/加蛋/加肉/酱料蘸料/Naan/Roti/打包盒/小配菜"),
    DishTypeInfo("OTHER", "其他", "Other", "无法归类或非标准菜品"),
)

DISH_TYPE_MAP: dict[str, DishTypeInfo] = {d.code: d for d in DISH_TYPES}
VALID_DISH_TYPE_CODES: tuple[str, ...] = tuple(d.code for d in DISH_TYPES)

IMAGE_CATEGORIES: tuple[str, ...] = (
    "MENU_PRICE_LIST",   # Clear menu / price board / menu page showing dish names & prices
    "MENU_NO_PRICE",     # Menu page / signage listing dish names without prices
    "DISH_PHOTO",        # Photo of plated dish(es) / food item(s)
    "DRINK_PHOTO",       # Photo of drink / bottle / beverage item
    "STOREFRONT",        # Exterior storefront, interior dining area, counter, or non-food venue shot
    "OTHER",             # Receipt, QR code only, blurry unusable shot, promo poster without dishes
)

ANNOTATION_UUID_NAMESPACE = uuid.UUID("a4b9e6c1-8d2f-4e7a-9c53-1b0e4f82d7a9")


def stable_id(kind: str, *parts: str) -> str:
    """Deterministic UUIDv5 ID for idempotent database builds."""
    key = "|".join([kind, *(p.strip().lower() for p in parts)])
    return str(uuid.uuid5(ANNOTATION_UUID_NAMESPACE, key))


def normalize_dish_type(code: str | None) -> str:
    if not code:
        return "OTHER"
    c = code.strip().upper()
    if c in DISH_TYPE_MAP:
        return c
    aliases = {
        "NOODLE": "NOODLES",
        "RICE": "RICE_BOWL",
        "DONBURI": "RICE_BOWL",
        "MAIN": "STIR_FRY_MAIN",
        "STIR_FRY": "STIR_FRY_MAIN",
        "SOUP": "SOUP_STEW",
        "CONGEE": "SOUP_STEW",
        "HOTPOT": "HOTPOT_MALATANG_ODEN",
        "ODEN": "HOTPOT_MALATANG_ODEN",
        "MALATANG": "HOTPOT_MALATANG_ODEN",
        "BBQ": "BBQ_GRILL_SKEWER",
        "GRILL": "BBQ_GRILL_SKEWER",
        "SKEWER": "BBQ_GRILL_SKEWER",
        "SUSHI": "SUSHI_SASHIMI",
        "BURGER": "BURGER_SANDWICH_WRAP",
        "SANDWICH": "BURGER_SANDWICH_WRAP",
        "KEBAB": "BURGER_SANDWICH_WRAP",
        "WRAP": "BURGER_SANDWICH_WRAP",
        "PIZZA": "PIZZA_PASTA",
        "PASTA": "PIZZA_PASTA",
        "DUMPLING": "DIM_SUM_DUMPLING",
        "DIM_SUM": "DIM_SUM_DUMPLING",
        "SNACK": "APPETIZER_SNACK",
        "APPETIZER": "APPETIZER_SNACK",
        "ENTREE": "APPETIZER_SNACK",
        "SALAD": "SALAD_LIGHT",
        "COMBO": "SET_COMBO",
        "SET_MENU": "SET_COMBO",
        "DRINK": "BEVERAGE",
        "DRINKS": "BEVERAGE",
        "ADDON": "ADDON_SIDE",
        "SIDE": "ADDON_SIDE",
        "EXTRA": "ADDON_SIDE",
    }
    return aliases.get(c, "OTHER")


def parse_clean_price(raw: str | int | float | Decimal | None) -> str | None:
    """Parse AUD price to exact 2-decimal string using Decimal, or None if invalid/missing."""
    if raw is None:
        return None
    if isinstance(raw, Decimal):
        if raw < 0 or raw > Decimal("2000.00"):
            return None
        return f"{raw.quantize(Decimal('0.01')):.2f}"
    text = str(raw).strip()
    if not text or text.lower() in {"null", "none", "n/a", "na", "unknown", "tbc", "mp", "market price"}:
        return None
    # Strip currency prefixes like A$, AU$, AUD, $, and trailing words like /each, 刀
    m = re.search(r"(?:A\$|AU\$|AUD|\$)?\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)", text)
    if not m:
        return None
    num_str = m.group(1).replace(",", "")
    try:
        val = Decimal(num_str).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None
    if val < Decimal("0.00") or val > Decimal("2000.00"):
        return None
    return f"{val:.2f}"


def clean_text(s: str | None) -> str | None:
    if s is None:
        return None
    # Normalize narrow no-break space U+202F and non-breaking space U+00A0
    out = s.replace("\u202f", " ").replace("\u00a0", " ").strip()
    return out if out else None


def clean_price_level(s: str | None) -> str | None:
    if not s:
        return None
    out = s.strip().lstrip("·•- ").strip()
    return out if out else None


def normalize_name_key(name: str) -> str:
    """Normalize dish name for intra-restaurant fuzzy/exact matching."""
    s = (name or "").lower().strip()
    # Remove numbering prefixes like "A.", "12.", "#3 ", "B1."
    s = re.sub(r"^(?:[a-z]?\d{1,3}|[a-z])[\.\)\-:\s]+", "", s)
    # Collapse punctuation/whitespace while preserving CJK + alphanumeric
    s = re.sub(r"[^\w\u4e00-\u9fff]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def split_bilingual_name(name_original: str) -> tuple[str | None, str | None]:
    """Heuristically extract (name_zh, name_en) from a mixed-language string."""
    s = clean_text(name_original) or ""
    has_cjk = bool(re.search(r"[\u4e00-\u9fff]", s))
    has_latin = bool(re.search(r"[A-Za-z]", s))
    if has_cjk and not has_latin:
        return (s, None)
    if has_latin and not has_cjk:
        return (None, s)
    if has_cjk and has_latin:
        zh_parts = re.findall(r"[\u4e00-\u9fff][\u4e00-\u9fff0-9（）()·\-\s]*[\u4e00-\u9fff）)]|[\u4e00-\u9fff]+", s)
        en_parts = re.findall(r"[A-Za-z][A-Za-z0-9&'\-\s/\(\),]*[A-Za-z0-9)]|[A-Za-z]+", s)
        zh = " ".join(p.strip() for p in zh_parts if p.strip()).strip() or None
        en = " ".join(p.strip() for p in en_parts if p.strip()).strip() or None
        return (zh, en)
    return (None, None)
