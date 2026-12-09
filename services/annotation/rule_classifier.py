"""High-precision rule-based dish_type classifier + ambiguity detector for Uber Eats & Google Maps Highlights.

Returns (dish_type, confidence) where confidence < 0.85 flags the item for LLM verification/classification.
"""

from __future__ import annotations

import re


# Order matters: more specific patterns first
CATEGORY_RULES: list[tuple[str, str]] = [
    (r"\b(drink|drinks|beverage|beverages|soft drink|cold drink|hot drink|tea|coffee|juice|soda|beer|wine|alcohol|shake|smoothie|bubble tea|milk tea)\b|饮品|饮料|茶饮|酒水", "BEVERAGE"),
    (r"\b(dessert|desserts|sweet|sweets|ice cream|cake|mochi|gelato|pastry|pastries)\b|甜品|甜点|冰品", "DESSERT"),
    (r"\b(set menu|combo|combos|meal deal|meal deals|value meal|box meal|family meal|feast|bento|lunch special|lunch box|platter|platters|banquet|pack for)\b|套餐|拼盘|便当|组合", "SET_COMBO"),
    (r"\b(sushi|sashimi|nigiri|maki|hand roll|handroll|inara|inari|salmon roll|california roll)\b|寿司|刺身|手卷", "SUSHI_SASHIMI"),
    (r"\b(pizza|pizzas|pasta|pastas|spaghetti|lasagne|lasagna|risotto|gnocchi|calzone|manoush|manoushe)\b|披萨|比萨|意面|意大利面", "PIZZA_PASTA"),
    (r"\b(burger|burgers|sandwich|sandwiches|sub|subs|banh mi|kebab|kebabs|shawarma|pita|wrap|wraps|burrito|burritos|taco|tacos|quesadilla|nachos|hsp|snack pack|roll|rolls|panini|toastie|focaccia|baguette|sliders)\b|汉堡|三明治|卷饼|烤肉卷|法棍", "BURGER_SANDWICH_WRAP"),
    (r"\b(curry|curries|currys|massaman|panang|butter chicken|tikka masala|vindaloo|korma|laksa curry)\b|咖喱", "CURRY"),
    (r"\b(noodle|noodles|ramen|pho|laksa|udon|soba|pad thai|pad see ew|chow mein|lo mein|vermicelli|bun bo|hor fun|kwetiau|bakmie|mie goreng|bihun|dry noodle|soup noodle|stir fried noodle)\b|面食|面类|拉面|汤面|拌面|炒面|炒粉|米粉|河粉|米线|乌冬", "NOODLES"),
    (r"\b(rice|fried rice|donburi|don|bibimbap|biryani|nasi|claypot rice|congee|porridge)\b|米饭|盖饭|盖浇饭|炒饭|拌饭|煲仔饭", "RICE_BOWL"),
    (r"\b(soup|soups|congee|porridge|stew|broth|soto|sop|tom yum|tom kha)\b|汤类|炖汤|靓汤|例汤|粥品|砂锅粥", "SOUP_STEW"),
    (r"\b(hot ?pot|malatang|ma la tang|oden|dry pot|xiang guo|clay ?pot|casserole)\b|火锅|麻辣烫|冒菜|关东煮|干锅|香锅|砂锅煲", "HOTPOT_MALATANG_ODEN"),
    (r"\b(bbq|barbecue|grill|grilled|skewer|skewers|satay|yakitori|chargrill|roast|roasted|rotisserie|ribs|kushiyaki)\b|烧烤|烤串|烤肉|炭烤|铁板|烤鸡|烤鸭", "BBQ_GRILL_SKEWER"),
    (r"\b(dumpling|dumplings|gyoza|dim sum|dimsim|yum cha|bao|buns|wonton|xiao long bao|baozi|cheung fun|pancake)\b|饺子|水饺|煎饺|点心|早茶|包点|包子|馄饨|小笼包|肠粉", "DIM_SUM_DUMPLING"),
    (r"\b(salad|salads|poke|poke bowl|grain bowl|som tum|papaya salad)\b|沙拉|轻食|沙律", "SALAD_LIGHT"),
    (r"\b(entree|entrees|entrée|entrées|starter|starters|appetiser|appetisers|appetizer|appetizers|snack|snacks|finger food|small plate|small plates|tapas|fried chicken|wings|nuggets|chips|fries|spring roll|cold dish|cold dishes|braised|takoyaki|karaage|pempek|martabak)\b|小吃|前菜|头盘|炸物|凉菜|卤味|冷菜|下酒菜", "APPETIZER_SNACK"),
    (r"\b(extra|extras|add[- ]?on|add[- ]?ons|side|sides|condiment|condiments|sauce|sauces|dip|dips|topping|toppings|utensil|cutlery|container|bag|bread|naan|roti)\b|加料|配菜|蘸料|酱料|单点主食|打包", "ADDON_SIDE"),
    (r"\b(stir[- ]?fry|stir[- ]?fries|main|mains|chef special|chef's special|seafood|beef|pork|chicken|lamb|duck|tofu|vegetable|vegetables|vegetarian|fish|prawn|prawns|wok|grill & fish)\b|热菜|炒菜|主菜|小炒|招牌菜|海鲜|素菜|蔬菜|荤菜|家常菜|川菜|湘菜|粤菜", "STIR_FRY_MAIN"),
]

# Ambiguous categories that tell us nothing about dish type -> classify by item name/description instead
GENERIC_CATEGORIES = {
    "picked for you", "featured items", "popular", "popular items", "most liked",
    "highlights", "specials", "specials of the month", "chef's recommendation",
    "recommended", "new", "new items", "best sellers", "bestsellers", "favourites",
    "favorites", "all day", "menu", "mix 'n' match", "build your own", "create your own",
    "limited time", "lunch", "dinner", "breakfast", "promotions", "deals", "",
}


NAME_RULES: list[tuple[str, str]] = [
    # Beverages first (very clear keywords)
    (r"\b(coke|coca[- ]?cola|pepsi|sprite|fanta|sunkist|solo|lift|lemonade|ginger beer|red bull|mountain dew|schweppes|kirks|bundaberg|lipton|ice tea|iced tea|green tea|oolong|jasmine tea|milk tea|thai tea|teh tarik|milo|coffee|latte|cappuccino|espresso|mocha|water|sparkling|san pellegrino|juice|smoothie|milkshake|thickshake|calpis|milkis|ramune|yakult|soya milk|soy milk|coconut water|aloe vera|beer|asahi|tsingtao|singha|chang|bintang|wine|sake|soju|soda|soft drink|can of|bottle of|es kelapa|soda susu|es alpukat|avocado juice|lemon tea|chrysanthemum|wanglaoji|herbal tea|sour plum)\b|可乐|雪碧|芬达|矿泉水|苏打水|柠檬茶|王老吉|加多宝|酸梅汤|豆浆|奶茶|果汁|咖啡|啤酒|汽水|椰汁|椰子水|冬瓜茶|绿茶|红茶|乌龙茶|饮料|饮品", "BEVERAGE"),
    # Desserts
    (r"\b(mochi|ice cream|gelato|cheesecake|tiramisu|brownie|cookie|cookies|churro|churros|waffle|pancake dessert|crepe|pudding|jelly|mango sticky rice|sticky rice with mango|banana fritter|deep fried ice cream|es cendol|es campur|es teler|es duren|cendol|martabak manis|sweet martabak|kue|chwee kueh|red bean|matcha cake|egg tart|sesame ball|tangyuan|bingsu|shaved ice|dorayaki|taiyaki|panna cotta|cannoli|baklava|gulab jamun|kulfi|dessert)\b|甜品|甜点|冰淇淋|雪糕|蛋糕|布丁|冰粉|凉粉|红糖糍粑|蛋挞|汤圆|糖水|双皮奶|杨枝甘露|芒果糯米饭|麻薯|芝麻球|绿豆糕|刨冰|龟苓膏", "DESSERT"),
    # Add-ons / Extras / Plain rice / Containers / Sauces
    (r"^(steamed rice|plain rice|white rice|jasmine rice|brown rice|coconut rice|nasi putih|nasi uduk|extra |add |side of |sauce|chilli oil|chili oil|soy sauce|mayo|aioli|gravy|chutney|raita|papadum|pappadum|naan|garlic naan|cheese naan|roti|roti canai|paratha|takeaway container|cutlery|chopsticks|napkin|paper bag|plastic bag|boiled egg|fried egg|poached egg|soy egg|marinated egg)\b|\b(takeaway container|extra sauce|extra egg|extra meat|extra noodle|extra rice|plastic bag)\b|^(白米饭|米饭|白饭|加饭|加面|加蛋|卤蛋|煎蛋|荷包蛋|打包盒|餐具|筷子|纸巾|酱料|辣椒油|蒜泥|加料)", "ADDON_SIDE"),
    # Set / Combo
    (r"\b(combo|meal deal|set menu|set [a-z0-9]|bento|lunch special|lunch box|box meal|value meal|family pack|family meal|party pack|banquet|for two|for four|for six|for 2|for 4|platter|feast|tasting menu|happy meal|mcvalue|small meal|medium meal|large meal)\b|套餐|二人餐|双人餐|四人餐|家庭餐|拼盘|便当|盖饭配|特惠餐", "SET_COMBO"),
    # Sushi / Sashimi
    (r"\b(sushi|sashimi|nigiri|maki|hosomaki|uramaki|futomaki|hand roll|handroll|temaki|inari|california roll|salmon roll|tuna roll|avocado roll|dragon roll|rainbow roll|spider roll|spicy tuna|salmon belly|aburi|chirashi|ship)\b|寿司|刺身|手卷|三文鱼腩|炙烤", "SUSHI_SASHIMI"),
    # Pizza & Pasta
    (r"\b(pizza|margherita|pepperoni|hawaiian|supreme|meat lovers|capricciosa|diavola|quattro|calzone|manoush|manoushe|pasta|spaghetti|fettuccine|penne|rigatoni|linguine|tagliatelle|ravioli|gnocchi|lasagne|lasagna|carbonara|bolognese|bolognaise|alfredo|arrabbiata|pesto pasta|amatriciana|risotto|aglio e olio)\b|披萨|比萨|意面|意大利面|千层面|焗饭|烩饭", "PIZZA_PASTA"),
    # Burger / Sandwich / Kebab / Wrap / Mexican / Banh Mi
    (r"\b(burger|cheeseburger|big mac|mcchicken|filet-o-fish|quarter pounder|mcspicy|angus|smash burger|slider|sliders|sandwich|sub\b|footlong|6-inch|6 inch|banh mi|bánh mì|kebab|doner|shawarma|falafel wrap|pita|hsp|halal snack pack|snack pack|wrap|burrito|taco|tacos|quesadilla|enchilada|nachos|fajita|panini|toastie|focaccia|baguette|ciabatta|hot dog|roll with|pork roll|chicken roll|beef roll)\b|汉堡|三明治|潜艇堡|烤肉卷|卷饼|肉夹馍|法棍|墨西哥卷|塔可|披塔", "BURGER_SANDWICH_WRAP"),
    # Curry
    (r"\b(curry|green curry|red curry|yellow curry|massaman|panang|jungle curry|katsu curry|karaage curry|japanese curry|butter chicken|tikka masala|rogan josh|vindaloo|korma|madras|palak paneer|saag|dal makhani|chana masala|rendang curry)\b|咖喱", "CURRY"),
    # Hotpot / Malatang / Oden
    (r"\b(hot ?pot|hotpot|malatang|ma la tang|mala tang|maocai|dry pot|mala xiang guo|oden|fish ball skewer|skewer pot|steamboat|sukiyaki|shabu)\b|火锅|麻辣烫|冒菜|麻辣香锅|干锅|关东煮|砂锅煲|豆腐煲|牛腩煲|茄子煲", "HOTPOT_MALATANG_ODEN"),
    # Noodles
    (r"\b(noodle|noodles|ramen|tonkotsu|shoyu|miso ramen|tsukemen|udon|soba|yakisoba|pho|phở|bun bo|bún bò|bun cha|laksa|pad thai|pad see ew|pad kee mao|drunken noodle|hokkien|char kway teow|kwetiau|kwetiauw|bakmie|bakmi|mie goreng|mi goreng|bihun|vermicelli|chow mein|lo mein|dan dan|beef noodle|lanzhou|hand pulled|knife cut|rice noodle|glass noodle|ho fun|hor fun|wat tan hor|ee fu|wonton noodle|zhajiang|biang biang|cold noodle|naengmyeon|japchae|jjajangmyeon|jjamppong)\b|拉面|牛肉面|小面|拌面|汤面|炒面|刀削面|烩面|炸酱面|担担面|乌冬|荞麦面|炒粉|河粉|米粉|米线|螺蛳粉|酸辣粉|烤冷面|粉丝|面条|粗面|细面|油泼面|燃面|热干面", "NOODLES"),
    # Congee / Soup / Stew (before rice so rice porridge/congee goes to SOUP_STEW)
    (r"\b(soup|congee|porridge|soto|sop buntut|bakso|baso|tom yum|tom kha|miso soup|wonton soup|hot and sour soup|corn soup|bone broth|herbal soup|oxtail soup|sayur asem|lontong sayur|stew|jjigae|kimchi stew|sundubu|gamjatang|seolleongtang)\b|汤|炖品|炖汤|老火汤|排骨汤|蹄花|牛肉汤|羊肉汤|酸辣汤|蛋花汤|紫菜汤|味增汤|味噌汤|冬阴功|白粥|皮蛋瘦肉粥|艇仔粥|海鲜粥|砂锅粥|粥", "SOUP_STEW"),
    # Rice Bowl / Fried Rice
    (r"\b(fried rice|nasi goreng|nasi uduk|nasi lemak|nasi padang|nasi campur|nasi ayam|donburi|katsu don|oyakodon|gyudon|unadon|teriyaki chicken on rice|on rice|with rice|over rice|rice bowl|bibimbap|dolsot|biryani|pilaf|pulao|hainanese chicken rice|roast duck rice|bbq pork rice|claypot rice|baked rice|omurice|kimbap|gimbap|rice plate)\b|炒饭|盖饭|盖浇饭|拌饭|石锅拌饭|卤肉饭|煲仔饭|焗饭|焖饭|黄焖鸡米饭|烤肉饭|鸡排饭|猪扒饭|叉烧饭|烧鸭饭|饭盒|饭套餐", "RICE_BOWL"),
    # Dumplings / Dim Sum / Buns
    (r"\b(dumpling|dumplings|gyoza|xiao long bao|xlb|sheng jian|potsticker|wonton|wanton|siu mai|shumai|har gow|char siu bao|pork bun|steamed bun|baozi|mantou|cheung fun|rice noodle roll|dim sim|dim sum|scallion pancake|roti prata|jianbing|bing\b|turnip cake|taro puff)\b|水饺|煎饺|蒸饺|锅贴|饺子|小笼包|生煎|包子|馒头|花卷|馄饨|云吞|抄手|烧麦|虾饺|叉烧包|肠粉|葱油饼|手抓饼|煎饼|馅饼|韭菜盒子|点心", "DIM_SUM_DUMPLING"),
    # BBQ / Grill / Skewers
    (r"\b(skewer|skewers|satay|sate|yakitori|kushiyaki|bbq|barbecue|charcoal grill|chargrill|ayam bakar|ikan bakar|pork ribs|beef ribs|lamb ribs|lamb chop|lamb chops|t-bone|rib eye|sirloin|scotch fillet|wagyu grill|grilled chicken|roast duck|roast pork|char siu|siu yuk|peking duck|tandoori|tikka\b|seekh|kebab skewer|bulgogi|galbi|samgyeopsal|teriyaki grill)\b|烤串|羊肉串|牛肉串|鸡肉串|烤翅|烤鸡翅|烤鱿鱼|烤茄子|烤韭菜|烤生蚝|烤羊排|烤猪蹄|烧烤|炭烤|烤肉|烤鸭|叉烧|烧肉|烧鹅|烤鸡|沙嗲|牛排|羊排|猪肋排", "BBQ_GRILL_SKEWER"),
    # Salad / Light
    (r"\b(salad|som tum|papaya salad|larb|laab|nam tok|poke bowl|poke|caesar|greek salad|garden salad|coleslaw|slaw|grain bowl|buddha bowl|green bowl)\b|沙拉|沙律|青木瓜|凉拌木瓜|轻食碗", "SALAD_LIGHT"),
    # Appetizers / Snacks / Fried food / Cold dishes
    (r"\b(spring roll|egg roll|curry puff|samosa|pakora|onion bhaji|dim sim|karaage|fried chicken|popcorn chicken|chicken wing|chicken wings|nugget|nuggets|tender|tenders|strip|strips|chips|fries|french fries|wedges|hash brown|hashbrown|onion ring|onion rings|garlic bread|herb bread|cheesy bread|bruschetta|arancini|calamari|salt and pepper squid|prawn cracker|prawn toast|money bag|fish cake|takoyaki|edamame|agedashi tofu|tempura|croquette|korokke|pempek|martabak telur|bakwan|tahu goreng|tempe|emping|kerupuk|petai|pepes|chicken feet|duck tongue|smashed cucumber|wood ear|seaweed salad|kimchi\b|tteokbokki|corn dog|pancake|jeong|jeon|katsu sando|entree|starter|snack)\b|春卷|炸鸡|鸡米花|鸡翅|鸡块|薯条|薯角|洋葱圈|蒜蓉面包|章鱼小丸子|天妇罗|毛豆|可乐饼|凉菜|拍黄瓜|凉拌|口水鸡|夫妻肺片|卤味|卤鸡爪|鸭脖|鸭舌|花生米|皮蛋豆腐|炸豆腐|椒盐|脆皮肠|台湾烤肠|肉串小吃|烤冷面|煎蛋卷|盐酥鸡|年糕|泡菜", "APPETIZER_SNACK"),
    # Stir-fry / Main dishes
    (r"\b(stir[- ]?fry|stir fried|sweet and sour|kung pao|mapo tofu|szechuan|sichuan|mongolian|black bean|black pepper|satay beef|satay chicken|cashew|honey chicken|lemon chicken|orange chicken|ginger and shallot|garlic butter|oyster sauce|teriyaki|pad kra pao|pad grapao|basil|chili jam|chilli jam|rendang|ayam goreng|ayam penyet|balado|rica|schnitzel|parmigiana|parma|steak|fish and chips|barramundi|salmon fillet|grilled fish|boiled fish|braised|stewed|steamed fish|tofu|eggplant|green beans|bok choy|choy sum|kangkung|broccoli|mixed vegetables|omelette)\b|炒肉|小炒|炒菜|回锅肉|鱼香肉丝|宫保鸡丁|麻婆豆腐|水煮鱼|水煮牛肉|酸菜鱼|毛血旺|烤鱼|口水|红烧肉|红烧|梅菜扣肉|糖醋|锅包肉|溜肉段|地三鲜|京酱肉丝|木须肉|青椒|辣椒炒|爆炒|干煸|铁板|剁椒鱼头|大盘鸡|椒麻鸡|白切鸡|脆皮鸡|咕噜肉|古老肉|椒盐排骨|滑蛋|时蔬|清炒|蒜蓉|空心菜|豆角|茄子|豆腐|牛腩|羊蝎子|烤鱼", "STIR_FRY_MAIN"),
]


def classify_dish_rule(
    name: str,
    category: str | None = None,
    description: str | None = None,
) -> tuple[str, float]:
    """Return (dish_type, confidence). Confidence < 0.85 means LLM verification recommended."""
    name_l = (name or "").strip().lower()
    cat_l = (category or "").strip().lower()
    desc_l = (description or "").strip().lower()

    # 1. Check item name first for very strong explicit matches (e.g. Coke inside a "Combo" or "Popular" category)
    for pat, dtype in NAME_RULES:
        if re.search(pat, name_l, re.IGNORECASE):
            # Guard: if name says "with rice" and also mentions curry -> CURRY wins (already ordered before RICE_BOWL)
            return (dtype, 0.92)

    # 2. Check category if non-generic
    if cat_l and cat_l not in GENERIC_CATEGORIES:
        for pat, dtype in CATEGORY_RULES:
            if re.search(pat, cat_l, re.IGNORECASE):
                return (dtype, 0.88)

    # 3. Check description
    if desc_l:
        for pat, dtype in NAME_RULES:
            if re.search(pat, desc_l, re.IGNORECASE):
                return (dtype, 0.78)

    # 4. Fallback
    return ("OTHER", 0.30)
