"""Tier 1: Pure deterministic extraction (zero LLM, zero external calls).

Produces:
1. Opening hours meal-window flags (`serves_lunch`, `serves_dinner`, `open_weekends`, `hours_parse_status`)
2. Curated 13-group `cuisine_group` + Chinese-only 7 `sub_cuisine` + normalized `venue_type`
3. Wilson score lower bound (z=1.96) for Uber Eats items with `rating_count > 0`
4. Explicit `MENU_LABEL` dietary & allergen evidence (respecting `ocr_quality != 'LOW'`)
5. Per-channel single-person standard main-dish median price (`sample_size < 5 -> NULL`) & `budget_tier`
6. Deterministic time-decayed (18-month half-life) internal review ranking features (ZERO PII)
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import json
import math
from pathlib import Path
import re
import sqlite3
import yaml

RULES_DIR = Path(__file__).resolve().parent / "rules"

# ==============================================================================
# 1. Opening hours parser (handles glued ranges like "11:30 am–3 pm5–8:30 pm")
# ==============================================================================
TIME_RANGE_RE = re.compile(
    r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*[–\-—to]+\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)",
    re.IGNORECASE,
)


def _to_minutes(hour: int, minute: int, meridiem: str | None) -> int | None:
    if hour < 0 or hour > 24 or minute < 0 or minute > 59:
        return None
    if meridiem:
        m = meridiem.lower()
        if hour == 12:
            h24 = 0 if m == "am" else 12
        elif m == "pm":
            h24 = hour + 12
        else:
            h24 = hour
    else:
        h24 = hour
    return h24 * 60 + minute


def parse_day_intervals(text: str) -> list[tuple[int, int]] | None:
    """Parse a single day's opening hours text into list of (start_min, end_min) intervals.
    Returns [] for Closed, None if unparseable.
    """
    if not text:
        return None
    t = text.replace("\u202f", " ").replace("\u00a0", " ").strip()
    tl = t.lower()
    if tl == "closed" or tl.startswith("closed"):
        return []
    if "24 hours" in tl or "open 24" in tl:
        return [(0, 24 * 60)]

    intervals: list[tuple[int, int]] = []
    for m in TIME_RANGE_RE.finditer(t):
        sh, sm, sam = int(m.group(1)), int(m.group(2) or 0), m.group(3)
        eh, em, eam = int(m.group(4)), int(m.group(5) or 0), m.group(6)
        # If start meridiem omitted (e.g., "5–8:30 pm" or "11–3 pm"), infer from end meridiem
        if not sam:
            if eam.lower() == "pm" and sh < 12 and (sh < eh or eh == 12):
                sam = "pm"
            elif eam.lower() == "pm" and sh >= 7 and sh <= 11:
                sam = "am"
            else:
                sam = eam
        smin = _to_minutes(sh, sm, sam)
        emin = _to_minutes(eh, em, eam)
        if smin is None or emin is None:
            continue
        if emin <= smin:
            # Crosses midnight (e.g. 11 am–1:30 am)
            emin += 24 * 60
        intervals.append((smin, emin))
    return intervals if intervals else None


def _interval_overlaps(intervals: list[tuple[int, int]], w_start: int, w_end: int) -> bool:
    for s, e in intervals:
        if max(s, w_start) < min(e, w_end):
            return True
    return False


def parse_opening_hours_profile(opening_hours_json: str | None) -> dict:
    """Parse opening_hours_json -> serves_lunch, serves_dinner, open_weekends, hours_parse_status."""
    if not opening_hours_json:
        return {
            "serves_lunch": None,
            "serves_dinner": None,
            "open_weekends": None,
            "hours_parse_status": "MISSING",
        }
    try:
        obj = json.loads(opening_hours_json)
    except Exception:
        return {
            "serves_lunch": None,
            "serves_dinner": None,
            "open_weekends": None,
            "hours_parse_status": "MISSING",
        }
    if not isinstance(obj, dict) or not obj:
        return {
            "serves_lunch": None,
            "serves_dinner": None,
            "open_weekends": None,
            "hours_parse_status": "MISSING",
        }

    lunch_days = 0
    dinner_days = 0
    weekend_open = False
    parsed_days = 0
    total_days = len(obj)

    # Lunch window: 11:30 (690) - 14:30 (870); Dinner window: 17:30 (1050) - 20:30 (1230)
    for day, val in obj.items():
        intervals = parse_day_intervals(str(val or ""))
        if intervals is None:
            continue
        parsed_days += 1
        if intervals:
            if _interval_overlaps(intervals, 11 * 60 + 30, 14 * 60 + 30):
                lunch_days += 1
            if _interval_overlaps(intervals, 17 * 60 + 30, 20 * 60 + 30):
                dinner_days += 1
            if day.strip().lower() in ("saturday", "sunday"):
                weekend_open = True

    if parsed_days == 0:
        return {
            "serves_lunch": None,
            "serves_dinner": None,
            "open_weekends": None,
            "hours_parse_status": "MISSING",
        }
    status = "PARSED" if parsed_days == total_days else "PARTIAL"
    return {
        "serves_lunch": 1 if lunch_days >= 2 else 0,
        "serves_dinner": 1 if dinner_days >= 2 else 0,
        "open_weekends": 1 if weekend_open else 0,
        "hours_parse_status": status,
    }


# ==============================================================================
# 2. Wilson Score Lower Bound (z = 1.96)
# ==============================================================================
def wilson_lower_bound(thumbs_up_pct: float | str | None, rating_count: int | None, z: float = 1.96) -> str | None:
    if thumbs_up_pct is None or rating_count is None:
        return None
    try:
        n = int(rating_count)
        p = float(thumbs_up_pct) / 100.0
    except (ValueError, TypeError):
        return None
    if n <= 0:
        return None
    p = max(0.0, min(1.0, p))
    z2 = z * z
    denom = 1.0 + z2 / n
    center = p + z2 / (2.0 * n)
    margin = z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * n)) / n)
    score = max(0.0, min(1.0, (center - margin) / denom))
    return f"{score:.4f}"


# ==============================================================================
# 3. Curated 13-group cuisine + Chinese-only 7 sub-cuisines
# ==============================================================================
def load_cuisine_rules() -> dict:
    return yaml.safe_load((RULES_DIR / "cuisines.yaml").read_text(encoding="utf-8"))


def resolve_restaurant_cuisine(name_original: str, venue_type: str, cuisine_rules: dict) -> tuple[str, str | None, str]:
    """Return (cuisine_group, sub_cuisine, venue_type_normalized)."""
    overrides = cuisine_rules.get("restaurant_overrides") or {}
    ov = overrides.get(name_original)
    if ov:
        cg = ov.get("cuisine_group", "UNKNOWN")
        sc = ov.get("sub_cuisine") if cg == "CHINESE" else None
        vt = ov.get("venue_type", venue_type or "restaurant")
        return (cg, sc, vt)
    return ("UNKNOWN", None, venue_type or "restaurant")


# ==============================================================================
# 4. Explicit MENU_LABEL extraction (dietary certs & explicit allergen labels)
# ==============================================================================
MENU_LABEL_PATTERNS: list[tuple[str, str, str, str]] = [
    # (regex, attr_key, attr_value, rule_id)
    (r"(?:\(\s*vgo\s*\)|\[\s*vgo\s*\]|\bvegan\s+option\b)", "cert_vegan", "OPTION_AVAILABLE", "lbl_vgo"),
    (r"(?:\(\s*vo\s*\)|\[\s*vo\s*\]|\bveg(?:etarian)?\s+option\b)", "cert_vegetarian", "OPTION_AVAILABLE", "lbl_vo"),
    (r"(?:\(\s*gfo\s*\)|\[\s*gfo\s*\]|\bgluten[- ]?free\s+option\b|\bgf\s+available\b)", "cert_gluten_free", "OPTION_AVAILABLE", "lbl_gfo"),
    (r"(?:\(\s*vg\s*\)|\[\s*vg\s*\]|\(\s*vgn\s*\)|\[\s*vgn\s*\]|\bvegan\b)", "cert_vegan", "CONFIRMED_PRESENT", "lbl_vegan"),
    (r"(?:\(\s*v\s*\)|\[\s*v\s*\]|\bvegetarian\b)", "cert_vegetarian", "CONFIRMED_PRESENT", "lbl_veg"),
    (r"(?:\(\s*gf\s*\)|\[\s*gf\s*\]|\bgluten[- ]?free\b)", "cert_gluten_free", "CONFIRMED_PRESENT", "lbl_gf"),
    (r"(?:\(\s*h\s*\)|\[\s*h\s*\]|\bhalal\b)", "cert_halal", "CONFIRMED_PRESENT", "lbl_halal"),
    (r"(?:\(\s*df\s*\)|\[\s*df\s*\]|\bdairy[- ]?free\b|\bmilk[- ]?free\b)", "allergen_milk", "CONFIRMED_ABSENT", "lbl_df"),
    (r"(?:\(\s*nf\s*\)|\[\s*nf\s*\]|\bnut[- ]?free\b)", "allergen_tree_nut", "CONFIRMED_ABSENT", "lbl_nf_tree"),
    (r"(?:\(\s*nf\s*\)|\[\s*nf\s*\]|\bnut[- ]?free\b|\bpeanut[- ]?free\b)", "allergen_peanut", "CONFIRMED_ABSENT", "lbl_nf_peanut"),
    (r"\begg[- ]?free\b", "allergen_egg", "CONFIRMED_ABSENT", "lbl_egg_free"),
    (r"\bsoy[- ]?free\b", "allergen_soy", "CONFIRMED_ABSENT", "lbl_soy_free"),
]

# Explicit allergen declaration clauses such as "Contains: Shellfish", "Contains milk and shellfish",
# "Contains fish sauce" (ignoring negated "does not contain ..." / "not contain ...").
CONTAINS_CLAUSE_RE = re.compile(
    r"(?<!\bnot\s)\bcontains\s*[:\-]?\s*([^.;\n()]{1,120})",
    re.IGNORECASE,
)

CONTAINS_ITEM_MAP: list[tuple[re.Pattern, list[tuple[str, str, str]]]] = [
    (
        re.compile(r"\bshellfish\b", re.I),
        [
            ("allergen_crustacea", "CONFIRMED_PRESENT", "lbl_contains_shellfish_crust"),
            ("allergen_mollusc", "LIKELY_PRESENT", "lbl_contains_shellfish_moll"),
        ],
    ),
    (
        re.compile(r"\b(?:crustacea(?:ns?)?|prawns?|shrimps?|crab|lobster)\b", re.I),
        [("allergen_crustacea", "CONFIRMED_PRESENT", "lbl_contains_crustacea")],
    ),
    (
        re.compile(r"\b(?:molluscs?|squid|octopus|oyster|scallop|mussel|clam)\b", re.I),
        [("allergen_mollusc", "CONFIRMED_PRESENT", "lbl_contains_mollusc")],
    ),
    (
        re.compile(r"\b(?:fish(?:\s+sauce)?|salmon|tuna|anchov(?:y|ies)|bonito|dashi)\b", re.I),
        [("allergen_fish", "CONFIRMED_PRESENT", "lbl_contains_fish")],
    ),
    (
        re.compile(r"\b(?:peanuts?)\b", re.I),
        [("allergen_peanut", "CONFIRMED_PRESENT", "lbl_contains_peanut")],
    ),
    (
        re.compile(r"\b(?:tree\s+nuts?|nuts?|almonds?|cashews?|walnuts?|hazelnuts?|pistachios?|macadamia|pecans?)\b", re.I),
        [("allergen_tree_nut", "CONFIRMED_PRESENT", "lbl_contains_tree_nut")],
    ),
    (
        re.compile(r"\b(?:milk|dairy|cheese|butter|cream)\b", re.I),
        [("allergen_milk", "CONFIRMED_PRESENT", "lbl_contains_milk")],
    ),
    (
        re.compile(r"\b(?:eggs?)\b", re.I),
        [("allergen_egg", "CONFIRMED_PRESENT", "lbl_contains_egg")],
    ),
    (
        re.compile(r"\b(?:soy|soya|soybeans?)\b", re.I),
        [("allergen_soy", "CONFIRMED_PRESENT", "lbl_contains_soy")],
    ),
    (
        re.compile(r"\b(?:sesame)\b", re.I),
        [("allergen_sesame", "CONFIRMED_PRESENT", "lbl_contains_sesame")],
    ),
    (
        re.compile(r"\b(?:wheat)\b", re.I),
        [
            ("allergen_wheat", "CONFIRMED_PRESENT", "lbl_contains_wheat"),
            ("allergen_gluten", "CONFIRMED_PRESENT", "lbl_contains_wheat_gluten"),
        ],
    ),
    (
        re.compile(r"\b(?:gluten)\b", re.I),
        [("allergen_gluten", "CONFIRMED_PRESENT", "lbl_contains_gluten")],
    ),
    (
        re.compile(r"\b(?:lupin)\b", re.I),
        [("allergen_lupin", "CONFIRMED_PRESENT", "lbl_contains_lupin")],
    ),
]

# Trailing compact menu legend codes like The Lounge UNSW ("... h gf v", "... h vgn gf", "... v h df")
TRAILING_LEGEND_RE = re.compile(r"(?:\s+(?:h|gf|gfo|v|vg|vgn|df|nf)){2,5}\s*$", re.IGNORECASE)


def extract_menu_label_evidence(
    *,
    dish_id: str,
    variant_key: str,
    canonical_ref: str | None,
    name_original: str,
    description: str | None,
    variant_label: str | None,
    menu_label_raw_json: str | None,
    ocr_quality: str | None,
    source_menu_image_id: str | None,
) -> list[dict]:
    """Extract explicit MENU_LABEL evidence for a (dish_id, variant_key).
    Stores ocr_quality in evidence_ref metadata so guard.py can downgrade LOW OCR quality!
    """
    target_id = f"{dish_id}:{variant_key}"
    ev_list: list[dict] = []
    seen: set[tuple[str, str]] = set()
    ocr_tag = f"ocr:{ocr_quality or 'N_A'}"
    img_ref = source_menu_image_id[:8] if source_menu_image_id else "text"

    def add(attr_key: str, attr_value: str, rule_id: str, conf: float = 0.96) -> None:
        if (attr_key, attr_value) in seen:
            return
        seen.add((attr_key, attr_value))
        ev_list.append(
            {
                "target_type": "VARIANT",
                "target_id": target_id,
                "canonical_ref": canonical_ref,
                "attr_key": attr_key,
                "attr_value": attr_value,
                "evidence_type": "MENU_LABEL",
                "evidence_ref": f"{rule_id}|{img_ref}|{ocr_tag}",
                "confidence": conf,
                "ocr_quality": ocr_quality,
            }
        )

    # 1. From preserved Phase 0 menu_label_raw_json (normalize whitespace/hyphens -> underscores)
    raw_tags: list[str] = []
    if menu_label_raw_json:
        try:
            raw_tags = [
                re.sub(r"[\s\-]+", "_", str(x).strip().lower()).strip("_")
                for x in json.loads(menu_label_raw_json)
                if str(x).strip()
            ]
        except Exception:
            raw_tags = []

    raw_map = {
        "vegetarian": [("cert_vegetarian", "CONFIRMED_PRESENT")],
        "vegan": [("cert_vegan", "CONFIRMED_PRESENT"), ("cert_vegetarian", "CONFIRMED_PRESENT")],
        "vegan_option": [("cert_vegan", "OPTION_AVAILABLE")],
        "vegetarian_option": [("cert_vegetarian", "OPTION_AVAILABLE")],
        "halal": [("cert_halal", "CONFIRMED_PRESENT")],
        "gluten_free": [("cert_gluten_free", "CONFIRMED_PRESENT"), ("allergen_gluten", "CONFIRMED_ABSENT")],
        "gluten_free_option": [("cert_gluten_free", "OPTION_AVAILABLE")],
        "dairy_free": [("allergen_milk", "CONFIRMED_ABSENT")],
        "nut_free": [("allergen_peanut", "CONFIRMED_ABSENT"), ("allergen_tree_nut", "CONFIRMED_ABSENT")],
        "contains_dairy": [("allergen_milk", "CONFIRMED_PRESENT")],
        "contains_nuts": [("allergen_tree_nut", "CONFIRMED_PRESENT")],
        "contains_peanuts": [("allergen_peanut", "CONFIRMED_PRESENT")],
        "contains_shellfish": [
            ("allergen_crustacea", "CONFIRMED_PRESENT"),
            ("allergen_mollusc", "LIKELY_PRESENT"),
        ],
        "spicy": [("spice_level", "MEDIUM")],
    }
    # Check whether this specific non-REGULAR variant explicitly selects a meat/seafood protein
    # (so dish-level vegetarian/vegan tags from a sibling VEGETARIAN variant do not bleed onto BEEF/CHICKEN variants)
    variant_is_explicit_meat = bool(
        variant_key != "REGULAR"
        and re.search(
            r"\b(pork|beef|chicken|duck|lamb|mutton|goat|prawn|prawns|shrimp|seafood|fish|salmon|tuna|crab|squid|calamari|meat|bacon|ham)\b|猪|牛|鸡|鸭|羊|虾|鱼|海鲜",
            f"{variant_key.replace('_', ' ')} {variant_label or ''}",
            re.IGNORECASE,
        )
    )

    for t in raw_tags:
        if variant_is_explicit_meat and t in ("vegetarian", "vegan", "vegetarian_option", "vegan_option"):
            continue
        for ak, av in raw_map.get(t, []):
            add(ak, av, f"raw_lbl:{t}", 0.95)

    # 2. Explicit text labels in name / description / variant_label
    combined = " ".join(x for x in (name_original, variant_label, description) if x)
    for pat, ak, av, rid in MENU_LABEL_PATTERNS:
        if variant_is_explicit_meat and ak in ("cert_vegetarian", "cert_vegan"):
            continue
        if re.search(pat, combined, re.IGNORECASE):
            add(ak, av, rid, 0.95)
            # Implied explicit certs: gluten_free -> allergen_gluten CONFIRMED_ABSENT; vegan -> vegetarian CONFIRMED_PRESENT
            if ak == "cert_gluten_free" and av == "CONFIRMED_PRESENT":
                add("allergen_gluten", "CONFIRMED_ABSENT", f"{rid}_implies_gf", 0.95)
            if ak == "cert_vegan" and av == "CONFIRMED_PRESENT":
                add("cert_vegetarian", "CONFIRMED_PRESENT", f"{rid}_implies_veg", 0.95)

    # 2b. Explicit "Contains[: ] <allergen list>" declarations (never suppressed by VEGETABLE/TOFU variants)
    for m_c in CONTAINS_CLAUSE_RE.finditer(combined):
        # Guard against "does not contain" / "may not contain" / "doesn't contain"
        prefix = combined[max(0, m_c.start() - 16) : m_c.start()].lower()
        if re.search(r"\b(?:not|no|doesn't|does\s+not|cannot|never)\s*$", prefix):
            continue
        clause = m_c.group(1)
        # Mask negated terms inside the clause (e.g. "contains soy, no shellfish")
        clause_clean = re.sub(
            r"\b(?:no|without|free\s+of)\s+[a-z\s]{1,20}",
            " ",
            clause,
            flags=re.IGNORECASE,
        )
        for item_pat, outputs in CONTAINS_ITEM_MAP:
            if item_pat.search(clause_clean):
                for ak, av, rid in outputs:
                    add(ak, av, rid, 0.95)

    # 3. Trailing compact legend cluster (e.g. "Banana bread ... h gf v")
    m = TRAILING_LEGEND_RE.search(name_original or "")
    if m:
        tokens = [tok.lower() for tok in m.group(0).split()]
        tok_map = {
            "h": [("cert_halal", "CONFIRMED_PRESENT")],
            "gf": [("cert_gluten_free", "CONFIRMED_PRESENT"), ("allergen_gluten", "CONFIRMED_ABSENT")],
            "gfo": [("cert_gluten_free", "OPTION_AVAILABLE")],
            "v": [("cert_vegetarian", "CONFIRMED_PRESENT")],
            "vg": [("cert_vegan", "CONFIRMED_PRESENT"), ("cert_vegetarian", "CONFIRMED_PRESENT")],
            "vgn": [("cert_vegan", "CONFIRMED_PRESENT"), ("cert_vegetarian", "CONFIRMED_PRESENT")],
            "df": [("allergen_milk", "CONFIRMED_ABSENT")],
            "nf": [("allergen_peanut", "CONFIRMED_ABSENT"), ("allergen_tree_nut", "CONFIRMED_ABSENT")],
        }
        for tok in tokens:
            for ak, av in tok_map.get(tok, []):
                add(ak, av, f"legend:{tok}", 0.94)

    return ev_list


# ==============================================================================
# 5. Per-channel standard single-person main-dish median price & budget_tier
# ==============================================================================
NON_MAIN_DISH_TYPES = {"BEVERAGE", "ADDON_SIDE", "DESSERT", "OTHER"}


def compute_budget_tier(median_price: Decimal | None) -> str:
    if median_price is None:
        return "UNKNOWN"
    if median_price < Decimal("15.00"):
        return "UNDER_15"
    if median_price <= Decimal("22.00"):
        return "15_TO_22"
    if median_price <= Decimal("30.00"):
        return "22_TO_30"
    return "OVER_30"


def compute_median_decimal(values: list[Decimal]) -> Decimal | None:
    if not values:
        return None
    s = sorted(values)
    n = len(s)
    mid = n // 2
    if n % 2 == 1:
        return s[mid].quantize(Decimal("0.01"))
    return ((s[mid - 1] + s[mid]) / Decimal("2")).quantize(Decimal("0.01"))


def compute_restaurant_price_profiles(
    conn: sqlite3.Connection,
    portion_by_variant: dict[tuple[str, str], str],
) -> dict[str, dict]:
    """Compute per-channel single-person public (STANDARD/GUEST) main-dish median price (sample_size < 5 -> NULL)."""
    rows = conn.execute(
        """
        SELECT p.restaurant_id, p.dish_id, p.variant_key, p.source_channel,
               p.base_price, d.dish_type
        FROM prices p
        JOIN dishes d ON d.dish_id = p.dish_id
        WHERE p.price_status = 'VALID'
          AND p.price_condition IN ('STANDARD', 'GUEST')
          AND p.is_placeholder = 0
          AND p.base_price_cents IS NOT NULL
          AND p.base_price_cents > 0
        """
    ).fetchall()

    by_rest_chan: dict[tuple[str, str], list[Decimal]] = defaultdict(list)
    for r in rows:
        if r["dish_type"] in NON_MAIN_DISH_TYPES:
            continue
        pclass = portion_by_variant.get((r["dish_id"], r["variant_key"]), "UNKNOWN")
        if pclass in ("SHARED_MULTI", "CATERING"):
            continue
        val = Decimal(r["base_price"])
        # Additional guard: skip tiny snacks/sides < $6.00 from main-dish typical price
        if val < Decimal("6.00") and r["dish_type"] == "APPETIZER_SNACK":
            continue
        by_rest_chan[(r["restaurant_id"], r["source_channel"])].append(val)

    out: dict[str, dict] = {}
    rest_ids = [r[0] for r in conn.execute("SELECT restaurant_id FROM restaurants").fetchall()]
    for rid in rest_ids:
        deliv_vals = by_rest_chan.get((rid, "UBER_EATS"), [])
        dinein_vals = by_rest_chan.get((rid, "GOOGLE_MAPS"), [])
        n_deliv = len(deliv_vals)
        n_dinein = len(dinein_vals)
        med_deliv = compute_median_decimal(deliv_vals) if n_deliv >= 5 else None
        med_dinein = compute_median_decimal(dinein_vals) if n_dinein >= 5 else None
        # Budget tier prefers dine-in typical main price when available, falling back to delivery
        ref_price = med_dinein if med_dinein is not None else med_deliv
        out[rid] = {
            "typical_main_price_delivery": f"{med_deliv:.2f}" if med_deliv is not None else None,
            "typical_main_price_dinein": f"{med_dinein:.2f}" if med_dinein is not None else None,
            "price_sample_size_delivery": n_deliv,
            "price_sample_size_dinein": n_dinein,
            "budget_tier": compute_budget_tier(ref_price),
        }
    return out


# ==============================================================================
# 6. Deterministic time-decayed review ranking features (ZERO PII, ZERO LLM)
# ==============================================================================
REL_AGE_RE = re.compile(
    r"(?:edited\s+)?(a|an|\d+)\s+(day|week|month|year)s?\s+ago",
    re.IGNORECASE,
)
DMY_DATE_RE = re.compile(r"^(\d{2})/(\d{2})/(\d{2})$")


def parse_review_age_months(published_relative: str | None, ref_year: int = 2026, ref_month: int = 12) -> tuple[float, str]:
    """Parse relative date into (age_months, bucket_label). Defaults to (24.0, 'unknown') if missing."""
    if not published_relative:
        return (24.0, "unknown")
    s = published_relative.strip()
    m = REL_AGE_RE.search(s)
    if m:
        num = 1.0 if m.group(1).lower() in ("a", "an") else float(m.group(1))
        unit = m.group(2).lower()
        if unit == "day":
            months = max(0.1, num / 30.0)
            return (months, "<1m")
        if unit == "week":
            months = max(0.25, num / 4.3)
            return (months, "<1m" if months < 1 else "1-6m")
        if unit == "month":
            bucket = "1-6m" if num <= 6 else "6-12m"
            return (num, bucket)
        if unit == "year":
            months = num * 12.0
            if num <= 1:
                bucket = "1y"
            elif num <= 3:
                bucket = "2-3y"
            else:
                bucket = "4y+"
            return (months, bucket)

    m2 = DMY_DATE_RE.match(s)
    if m2:
        mm, yy = int(m2.group(2)), 2000 + int(m2.group(3))
        months = max(0.5, float((ref_year - yy) * 12 + (ref_month - mm)))
        if months <= 6:
            bucket = "1-6m"
        elif months <= 12:
            bucket = "6-12m"
        elif months <= 36:
            bucket = "2-3y"
        else:
            bucket = "4y+"
        return (months, bucket)

    return (24.0, "unknown")


REVIEW_PATTERNS = {
    "portion_generous": re.compile(r"\b(generous|huge\s+portion|big\s+portion|large\s+portion|massive\s+portion|plenty\s+of\s+food|very\s+filling|good\s+portion|heaps\s+of)\b|份量大|分量大|分量足|管饱|超大份", re.I),
    "portion_small": re.compile(r"\b(small\s+portion|tiny\s+portion|shrinkflation|skimpy|not\s+filling|too\s+small|less\s+meat)\b|分量小|份量少|不够吃", re.I),
    "value_high": re.compile(r"\b(good\s+value|great\s+value|affordable|cheap|budget|reasonable\s+price|reasonably\s+priced|worth\s+the\s+price|student\s+friendly|bang\s+for\s+buck)\b|性价比高|实惠|便宜|划算", re.I),
    "value_low": re.compile(r"\b(overpriced|too\s+expensive|rip\s+off|not\s+worth|pricey|expensive\s+for)\b|太贵|不值|性价比低", re.I),
    "speed_fast": re.compile(r"\b(fast\s+service|quick\s+service|came\s+out\s+fast|quick\s+lunch|served\s+quickly|very\s+fast|super\s+fast|no\s+wait)\b|出餐快|上菜快|很快", re.I),
    "speed_slow": re.compile(r"\b(long\s+wait|slow\s+service|waited\s+(?:30|40|45|50|60|\d+\s+min)|always\s+a\s+queue|long\s+queue|long\s+line|crowded|took\s+forever)\b|排队|等很久|出餐慢|上菜慢", re.I),
    "solo_lunch": re.compile(r"\b(solo|lunch\s+break|quick\s+lunch|between\s+classes|unsw\s+student|lunch\s+spot|by\s+myself|alone|weekday\s+lunch)\b|一人食|一个人吃|午饭|午餐|下课", re.I),
    "group_oriented": re.compile(r"\b(great\s+for\s+groups|family\s+dinner|banquet|sharing\s+with\s+friends|bring\s+a\s+group)\b|适合聚餐|聚会", re.I),
    "halal": re.compile(r"\bhalal\b|清真", re.I),
    "veg": re.compile(r"\b(vegetarian\s+option|vegan\s+option|veg\s+friendly|plenty\s+of\s+vegetarian|good\s+for\s+vegetarians?)\b|素食", re.I),
    "cash_only": re.compile(r"\b(cash\s+only|only\s+takes?\s+cash|no\s+card|bring\s+cash)\b|只收现金", re.I),
    "card_surcharge": re.compile(r"\b(card\s+surcharge|surcharge|eftpos\s+fee|credit\s+card\s+fee|minimum\s+eftpos|sunday\s+surcharge)\b|刷卡手续费", re.I),
}


def compute_restaurant_review_features(
    ann_conn: sqlite3.Connection,
    canonical_conn: sqlite3.Connection,
    half_life_months: float = 18.0,
) -> dict[str, dict]:
    """Deterministic time-decayed review ranking features (internal only, ZERO PII, ZERO LLM).
    Strictly reads ONLY review_text, published_relative, mentioned_dishes_json — NEVER author_* fields.
    """
    # Build per-restaurant dish name index for strict signature_dish matching
    dishes_by_rest: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for r in ann_conn.execute("SELECT dish_id, restaurant_id, name_original, name_zh, name_en FROM dishes"):
        rid = r["restaurant_id"]
        did = r["dish_id"]
        # Store clean match tokens >= 4 chars (or >= 2 CJK chars)
        for cand in (r["name_original"], r["name_en"], r["name_zh"]):
            if not cand:
                continue
            c = cand.strip()
            has_cjk = bool(re.search(r"[\u4e00-\u9fff]", c))
            if (has_cjk and len(c) >= 2) or (not has_cjk and len(c) >= 5):
                dishes_by_rest[rid].append((did, r["name_original"], c.lower()))

    reviews_by_rest: dict[str, list[sqlite3.Row]] = defaultdict(list)
    # Explicitly select ONLY non-PII columns
    for rv in canonical_conn.execute(
        """
        SELECT branch_id, review_text, published_relative, mentioned_dishes_json
        FROM merchant_review
        WHERE review_text IS NOT NULL AND trim(review_text) != ''
        """
    ):
        reviews_by_rest[rv["branch_id"]].append(rv)

    out: dict[str, dict] = {}
    rest_ids = [r[0] for r in ann_conn.execute("SELECT restaurant_id FROM restaurants").fetchall()]

    for rid in rest_ids:
        revs = reviews_by_rest.get(rid, [])
        if not revs:
            out[rid] = {
                "portion_signal": "UNKNOWN",
                "value_for_money": "UNKNOWN",
                "service_speed": "UNKNOWN",
                "solo_lunch_friendly": "UNKNOWN",
                "review_halal_mentioned": 0,
                "review_veg_mentioned": 0,
                "cash_only_mentioned": 0,
                "card_surcharge_mentioned": 0,
                "signature_dishes_json": None,
                "raw_review_count": 0,
                "weighted_sample_size": "0.00",
                "oldest_bucket": None,
                "newest_bucket": None,
                "signal_reliability": "NONE",
            }
            continue

        scores = defaultdict(float)
        weighted_n = 0.0
        min_age = 9999.0
        max_age = -1.0
        newest_bucket = None
        oldest_bucket = None
        dish_mentions: dict[str, dict] = {}
        rest_dishes = dishes_by_rest.get(rid, [])

        for rv in revs:
            text = rv["review_text"] or ""
            age_m, bucket = parse_review_age_months(rv["published_relative"])
            w = math.pow(0.5, age_m / half_life_months)
            weighted_n += w
            if age_m < min_age:
                min_age = age_m
                newest_bucket = bucket
            if age_m > max_age:
                max_age = age_m
                oldest_bucket = bucket

            for key, pat in REVIEW_PATTERNS.items():
                if pat.search(text):
                    scores[key] += w

            # Match signature dishes strictly to dish_ids belonging to this restaurant
            tl = text.lower()
            matched_in_rev: set[str] = set()
            for did, dname, needle in rest_dishes:
                if did in matched_in_rev:
                    continue
                if needle in tl:
                    matched_in_rev.add(did)
                    if did not in dish_mentions:
                        dish_mentions[did] = {"dish_id": did, "dish_name": dname, "mentions": 0, "weighted_score": 0.0}
                    dish_mentions[did]["mentions"] += 1
                    dish_mentions[did]["weighted_score"] += w

        def pick_polarity(pos_k: str, neg_k: str, pos_lbl: str, neg_lbl: str, mid_lbl: str, min_w: float = 0.7) -> str:
            p, n = scores[pos_k], scores[neg_k]
            if p + n < min_w:
                return "UNKNOWN"
            if p >= n * 1.8 and p >= min_w:
                return pos_lbl
            if n >= p * 1.8 and n >= min_w:
                return neg_lbl
            return mid_lbl

        portion_sig = pick_polarity("portion_generous", "portion_small", "GENEROUS", "SMALL", "NORMAL")
        value_sig = pick_polarity("value_high", "value_low", "HIGH", "LOW", "AVERAGE")
        speed_sig = pick_polarity("speed_fast", "speed_slow", "FAST", "SLOW_OR_QUEUE", "NORMAL")
        solo_sig = pick_polarity("solo_lunch", "group_oriented", "YES", "GROUP_ORIENTED", "MIXED", min_w=0.6)

        sig_dishes = sorted(
            [v for v in dish_mentions.values() if v["mentions"] >= 2],
            key=lambda x: (-x["weighted_score"], -x["mentions"]),
        )[:5]
        for sd in sig_dishes:
            sd["weighted_score"] = round(sd["weighted_score"], 2)

        if weighted_n >= 6.0:
            rel = "HIGH"
        elif weighted_n >= 2.0:
            rel = "MEDIUM"
        elif weighted_n > 0:
            rel = "LOW"
        else:
            rel = "NONE"

        out[rid] = {
            "portion_signal": portion_sig,
            "value_for_money": value_sig,
            "service_speed": speed_sig,
            "solo_lunch_friendly": solo_sig,
            "review_halal_mentioned": 1 if scores["halal"] >= 0.4 else 0,
            "review_veg_mentioned": 1 if scores["veg"] >= 0.4 else 0,
            "cash_only_mentioned": 1 if scores["cash_only"] >= 0.4 else 0,
            "card_surcharge_mentioned": 1 if scores["card_surcharge"] >= 0.4 else 0,
            "signature_dishes_json": json.dumps(sig_dishes, ensure_ascii=False) if sig_dishes else None,
            "raw_review_count": len(revs),
            "weighted_sample_size": f"{weighted_n:.2f}",
            "oldest_bucket": oldest_bucket,
            "newest_bucket": newest_bucket,
            "signal_reliability": rel,
        }
    return out
