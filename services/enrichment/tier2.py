"""Tier 2: Variant-aware deterministic rule engine with 8 semantic-trap masks & cuisine priors.

Operates on `(dish_id, variant_key)` granularity (Opus §2.3 / §4.2):
- Dish base text (`name_original`, `name_zh`, `name_en`, `description`, `original_category`)
- Variant override text (`variant_label`, `variant_key`) so multi-protein dishes like
  `Yellow curry` (Chicken / Beef / Crispy Pork Belly / Prawn / Tofu) produce exact per-variant facets!
- Applies anti-pattern masks BEFORE matching (Eggplant, Coconut Milk, 鱼香, Mock Meat, Hot Drink, Negations).
- Never emits `allergen_* = CONFIRMED_ABSENT` or `cert_{halal,vegan,gluten_free} = CONFIRMED_PRESENT`.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from pathlib import Path
import re
import sqlite3
import yaml

RULES_DIR = Path(__file__).resolve().parent / "rules"

PEAL_ALLERGENS: tuple[str, ...] = (
    "allergen_peanut",
    "allergen_tree_nut",
    "allergen_milk",
    "allergen_egg",
    "allergen_sesame",
    "allergen_fish",
    "allergen_crustacea",
    "allergen_mollusc",
    "allergen_soy",
    "allergen_lupin",
    "allergen_wheat",
    "allergen_gluten",
)

PROTEIN_KEYS: tuple[str, ...] = (
    "protein_pork",
    "protein_beef",
    "protein_chicken",
    "protein_lamb_goat",
    "protein_seafood",
    "protein_other_poultry",
)

CERT_KEYS: tuple[str, ...] = (
    "cert_vegetarian",
    "cert_vegan",
    "cert_halal",
    "cert_gluten_free",
)


def load_allergen_rules() -> dict:
    return yaml.safe_load((RULES_DIR / "allergens_and_proteins.yaml").read_text(encoding="utf-8"))


class RuleEngine:
    """Compiled regex engine for fast, deterministic variant-level attribute extraction."""

    def __init__(self, rules: dict | None = None) -> None:
        self.rules = rules or load_allergen_rules()
        self.version = str(self.rules.get("version", "1.0.0"))

        self.masks: dict[str, list[re.Pattern]] = {
            k: [re.compile(p, re.IGNORECASE) for p in pats]
            for k, pats in (self.rules.get("masks") or {}).items()
        }
        self.proteins: dict[str, dict[str, list[re.Pattern]]] = {
            pk: {
                "present": [re.compile(p, re.IGNORECASE) for p in cfg.get("present") or []],
                "likely": [re.compile(p, re.IGNORECASE) for p in cfg.get("likely") or []],
            }
            for pk, cfg in (self.rules.get("proteins") or {}).items()
        }
        self.allergens: dict[str, dict[str, list[re.Pattern]]] = {
            ak: {
                "confirmed": [re.compile(p, re.IGNORECASE) for p in cfg.get("confirmed") or []],
                "likely": [re.compile(p, re.IGNORECASE) for p in cfg.get("likely") or []],
            }
            for ak, cfg in (self.rules.get("allergens") or {}).items()
        }
        self.avoidances: dict[str, dict[str, list[re.Pattern]]] = {
            ak: {
                "present": [re.compile(p, re.IGNORECASE) for p in cfg.get("present") or []],
                "likely": [re.compile(p, re.IGNORECASE) for p in cfg.get("likely") or []],
            }
            for ak, cfg in (self.rules.get("avoidances") or {}).items()
        }
        sp = self.rules.get("spice") or {}
        self.spice_adj = [re.compile(p, re.IGNORECASE) for p in sp.get("adjustable") or []]
        self.spice_hot = [re.compile(p, re.IGNORECASE) for p in sp.get("hot") or []]
        self.spice_med = [re.compile(p, re.IGNORECASE) for p in sp.get("medium") or []]
        self.spice_mild = [re.compile(p, re.IGNORECASE) for p in sp.get("mild") or []]
        self.spice_none = [re.compile(p, re.IGNORECASE) for p in sp.get("none_explicit") or []]

        pt = self.rules.get("portion") or {}
        self.portion_catering = [re.compile(p, re.IGNORECASE) for p in pt.get("catering") or []]
        self.portion_shared = [re.compile(p, re.IGNORECASE) for p in pt.get("shared_multi") or []]
        self.single_dish_types = set(pt.get("single_dish_types") or [])

        self.priors = [
            {
                "pattern": re.compile(pr["dish_pattern"], re.IGNORECASE),
                "cuisines": set(pr.get("cuisines") or []),
                "dish_types": set(pr.get("dish_types") or []),
                "exclude": re.compile(pr["exclude_pattern"], re.IGNORECASE)
                if pr.get("exclude_pattern")
                else None,
                "attrs": pr.get("attrs") or {},
            }
            for pr in (self.rules.get("cuisine_priors") or [])
        ]

    def _apply_masks(self, text: str, mask_names: list[str]) -> str:
        out = text
        for mn in mask_names:
            for pat in self.masks.get(mn, []):
                out = pat.sub(" ", out)
        return out

    @staticmethod
    def _any_match(patterns: list[re.Pattern], text: str) -> bool:
        return any(p.search(text) for p in patterns)

    def extract_variant_evidence(
        self,
        *,
        dish_id: str,
        variant_key: str,
        variant_label: str | None,
        canonical_ref: str | None,
        name_original: str,
        name_zh: str | None,
        name_en: str | None,
        description: str | None,
        original_category: str | None,
        dish_type: str,
        cuisine_group: str,
        base_price_cents: int | None = None,
        rest_type_median_cents: int | None = None,
        has_explicit_vegan_or_veg_label: bool = False,
        has_explicit_vegan_label: bool = False,
        has_explicit_gf_label: bool = False,
    ) -> list[dict]:
        """Extract all Tier 2 evidence items for a single `(dish_id, variant_key)`."""
        target_id = f"{dish_id}:{variant_key}"
        ev: list[dict] = []

        name_text = " ".join(x for x in (name_original, name_zh, name_en) if x)
        if variant_key == "REGULAR":
            v_lbl = (variant_label or "").strip()
            var_text = v_lbl if v_lbl and v_lbl.lower() not in ("regular", "standard", "default") else ""
        else:
            var_text = f"{variant_label or ''} {variant_key.replace('_', ' ')}"
        desc_text = description or ""
        cat_text = original_category or ""

        def emit(attr_key: str, attr_value: str, ev_type: str, rule_id: str, conf: float) -> None:
            ev.append(
                {
                    "target_type": "VARIANT",
                    "target_id": target_id,
                    "canonical_ref": canonical_ref,
                    "attr_key": attr_key,
                    "attr_value": attr_value,
                    "evidence_type": ev_type,
                    "evidence_ref": f"{rule_id}@v{self.version}",
                    "confidence": conf,
                }
            )

        # ----- 1. Proteins (with mock/vegan meat + fish + shellfish_negation masks!) -----
        # Explicit "Not Vegetarian" / "Non-Veg" negates any vegetarian variant assumption (Opus P0-3).
        has_non_veg_marker = bool(
            re.search(
                r"\b(?:not\s+veg(?:etarian|an)?|non[- ]?veg(?:etarian|an)?)\b|非素",
                f"{name_text} {var_text}",
                re.I,
            )
        )
        is_veg_variant = (not has_non_veg_marker) and bool(
            re.search(r"\b(veg|veggie|vegetable|vegetables|vegetarian|vegan|tofu)\b|素|豆腐|蔬菜", var_text, re.I)
        )
        # Check whether variant explicitly chooses a specific meat/seafood (e.g. Yellow curry -> Chicken)
        var_masked_meat = self._apply_masks(var_text, ["meat_mock", "fish", "shellfish_negation"])
        name_masked_meat = self._apply_masks(name_text, ["meat_mock", "fish", "shellfish_negation"])
        orig_name_masked_meat = self._apply_masks(name_original or "", ["meat_mock", "fish", "shellfish_negation"])
        # Strip sibling-dish side notes in description (e.g. "Extra add-on for Loaded Chicken Chips",
        # "Available with ... Bihun Ayam/Baso") so sibling proteins never bleed onto this variant.
        desc_protein_source = re.sub(
            r"\b(?:available\s+with|(?:extra\s+)?add[- ]?on\s+for|served\s+alongside)\b[^.;\n()]*",
            " ",
            desc_text,
            flags=re.I,
        )
        desc_masked_meat = self._apply_masks(desc_protein_source, ["meat_mock", "fish", "shellfish_negation"])
        # Note: fish mask masks "鱼香"/"魚香" so "鱼香茄子" doesn't trigger fish/seafood!

        variant_hits_any_protein = False
        for pk in PROTEIN_KEYS:
            p_pats = self.proteins[pk]["present"]
            if var_masked_meat and self._any_match(p_pats, var_masked_meat):
                emit(pk, "PRESENT", "VARIANT_KEYWORD", f"t2_{pk}_var", 0.96)
                variant_hits_any_protein = True

        # On multi-option choice dishes ("Choice of Protein/Vegetables") or explicit protein variants,
        # scan ONLY name_original (not translated name_zh/name_en) so translation drift (e.g. Curry [PRAWN]
        # with name_zh="咖喱鸡") never injects a foreign protein onto another variant.
        is_choice_desc = bool(
            re.search(r"\b(choice\s+of|choose\s+from|select\s+from|option\s+of)\b", desc_text, re.I)
        )
        protein_name_text = orig_name_masked_meat if (variant_hits_any_protein or is_choice_desc) else name_masked_meat

        for pk in PROTEIN_KEYS:
            p_pats = self.proteins[pk]["present"]
            l_pats = self.proteins[pk]["likely"]
            # If variant explicitly specifies Vegetarian/Tofu, skip base description protein noise (e.g. "choice of chicken/beef")
            if self._any_match(p_pats, protein_name_text):
                emit(pk, "PRESENT", "NAME_KEYWORD", f"t2_{pk}_name", 0.94)
            elif not is_veg_variant and not variant_hits_any_protein and desc_masked_meat and self._any_match(p_pats, desc_masked_meat):
                if not is_choice_desc:
                    emit(pk, "PRESENT", "DESC_KEYWORD", f"t2_{pk}_desc", 0.88)
            elif not is_veg_variant and not has_explicit_vegan_or_veg_label:
                if self._any_match(l_pats, protein_name_text):
                    emit(pk, "LIKELY_PRESENT", "NAME_KEYWORD", f"t2_{pk}_likely_name", 0.78)
                elif not variant_hits_any_protein and desc_masked_meat and self._any_match(l_pats, desc_masked_meat):
                    emit(pk, "LIKELY_PRESENT", "DESC_KEYWORD", f"t2_{pk}_likely_desc", 0.72)

        # ----- 2. FSANZ PEAL 12 Allergens (with per-allergen anti-pattern masks!) -----
        # Track whether this variant already has an explicit meat hit (so a conflicting OCR "(V)" label
        # does not suppress marine allergen likely-priors on meat dishes like Chicken Curry Laksa).
        variant_has_confirmed_meat = any(
            e["attr_key"] in PROTEIN_KEYS and e["attr_value"] == "PRESENT" for e in ev
        )
        suppress_animal_likely = is_veg_variant or (
            has_explicit_vegan_or_veg_label and not variant_has_confirmed_meat
        )

        mask_map = {
            "allergen_egg": ["egg"],
            "allergen_milk": ["milk"],
            "allergen_fish": ["fish", "meat_mock"],
            "allergen_crustacea": ["meat_mock", "shellfish_negation"],
            "allergen_mollusc": ["meat_mock", "mollusc_negation", "shellfish_negation"],
            "allergen_peanut": ["peanut_negation"],
            "allergen_tree_nut": ["tree_nut_negation"],
            "allergen_gluten": ["gluten_negation"],
            "allergen_wheat": ["gluten_negation"],
            "allergen_soy": ["soy_negation"],
            "allergen_sesame": ["sesame_negation"],
            "allergen_lupin": [],
        }

        full_title = f"{name_text} {var_text}"
        full_text_for_neg = f"{full_title} {desc_text}"
        has_soy_neg = any(p.search(full_text_for_neg) for p in self.masks.get("soy_negation", []))
        has_gf_neg = has_explicit_gf_label or bool(
            re.search(r"\b(?:gluten[- ]?free|no\s+gluten)\b|无麸质", full_text_for_neg, re.I)
        )
        has_explicit_dairy_free = bool(
            re.search(r"\b(?:dairy[- ]?free|milk[- ]?free|non[- ]?dairy)\b|无乳|不含奶", full_text_for_neg, re.I)
        )
        has_dairy_neg = has_explicit_vegan_label or has_explicit_dairy_free or bool(
            re.search(r"\bvegan\b|纯素", full_text_for_neg, re.I)
        )
        has_peanut_neg = any(p.search(full_text_for_neg) for p in self.masks.get("peanut_negation", []))
        has_sesame_neg = any(p.search(full_text_for_neg) for p in self.masks.get("sesame_negation", []))

        for ak in PEAL_ALLERGENS:
            # When MENU_LABEL explicitly marks Gluten Free (e.g. "Banana Bread (GF)", "Brownie gf"),
            # do not falsely flag baked-good dish names as wheat/gluten unless description states wheat flour
            if has_explicit_gf_label and ak in ("allergen_gluten", "allergen_wheat"):
                if not re.search(r"\b(wheat\s+flour|contains\s+gluten|contains\s+wheat)\b", desc_text, re.I):
                    continue

            m_names = mask_map[ak]
            v_clean = self._apply_masks(var_text, m_names)
            n_clean = self._apply_masks(name_text, m_names)
            d_clean = self._apply_masks(desc_text, m_names)
            # On explicitly Vegan pizzas/burgers, mask generic "pizza" word from milk heuristic
            # (real dairy words like mozzarella/butter/cheese in description still trigger conflict!)
            is_vegan_titled = has_explicit_vegan_label or bool(
                re.search(r"\bvegan\b|\(\s*vg\s*\)|\(\s*vgn\s*\)|纯素", name_text, re.I)
            )
            if is_vegan_titled and ak == "allergen_milk":
                n_clean = re.sub(r"\bpizza\b|披萨|比萨", " ", n_clean, flags=re.I)
                d_clean = re.sub(r"\bpizza\b|披萨|比萨", " ", d_clean, flags=re.I)
            c_pats = self.allergens[ak]["confirmed"]
            l_pats = self.allergens[ak]["likely"]

            is_non_seafood_variant = variant_hits_any_protein and not any(
                e["attr_key"] == "protein_seafood" and e["evidence_type"] == "VARIANT_KEYWORD" for e in ev
            )
            is_seafood_option_note = bool(re.search(r"\bseafood\s*\(", desc_text, re.I))
            desc_confirmed_blocked = ak in ("allergen_fish", "allergen_crustacea", "allergen_mollusc") and (
                is_veg_variant or (is_non_seafood_variant and is_seafood_option_note)
            )

            likely_negated = (
                (ak == "allergen_soy" and has_soy_neg)
                or (ak in ("allergen_wheat", "allergen_gluten") and has_gf_neg)
                or (ak == "allergen_milk" and has_explicit_dairy_free)
                or (ak == "allergen_peanut" and has_peanut_neg)
                or (ak == "allergen_sesame" and has_sesame_neg)
            )

            if v_clean and self._any_match(c_pats, v_clean):
                emit(ak, "CONFIRMED_PRESENT", "VARIANT_KEYWORD", f"t2_{ak}_var", 0.95)
            elif self._any_match(c_pats, n_clean):
                emit(ak, "CONFIRMED_PRESENT", "NAME_KEYWORD", f"t2_{ak}_name", 0.93)
            elif d_clean and not desc_confirmed_blocked and self._any_match(c_pats, d_clean):
                emit(ak, "CONFIRMED_PRESENT", "DESC_KEYWORD", f"t2_{ak}_desc", 0.88)
            elif not likely_negated:
                # Variant-only seafood/sashimi options must not disappear into the base dish.
                # Note: When desc_confirmed_blocked is True (e.g. Tom Yum Fried Rice [BEEF] with
                # "Seafood (prawns, squid)" option note), control cleanly falls through here so
                # dish-level likely rules like "tom yum" still emit LIKELY_PRESENT (Opus P0-2)!
                if ak in ("allergen_fish", "allergen_crustacea", "allergen_mollusc") and self._any_match(l_pats, v_clean):
                    emit(ak, "LIKELY_PRESENT", "VARIANT_KEYWORD", f"t2_{ak}_likely_var", 0.78)
                elif self._any_match(l_pats, n_clean):
                    # Skip animal allergen likely-priors only on genuinely vegetarian/vegan variants
                    if not (
                        ak in ("allergen_fish", "allergen_crustacea", "allergen_mollusc")
                        and suppress_animal_likely
                    ):
                        emit(ak, "LIKELY_PRESENT", "NAME_KEYWORD", f"t2_{ak}_likely_name", 0.76)
                elif d_clean and self._any_match(l_pats, d_clean):
                    if not (
                        ak in ("allergen_fish", "allergen_crustacea", "allergen_mollusc")
                        and suppress_animal_likely
                    ):
                        emit(ak, "LIKELY_PRESENT", "DESC_KEYWORD", f"t2_{ak}_likely_desc", 0.70)

        # Cuisine priors (STRICTLY LIKELY_PRESENT only)

        for pr in self.priors:
            if pr["cuisines"] and cuisine_group not in pr["cuisines"]:
                continue
            if pr["dish_types"] and dish_type not in pr["dish_types"]:
                continue
            if pr["exclude"] and pr["exclude"].search(full_text_for_neg):
                continue
            if pr["pattern"].search(full_title):
                for ak, av in pr["attrs"].items():
                    if av != "LIKELY_PRESENT":
                        continue
                    if ak == "allergen_soy" and has_soy_neg:
                        continue
                    if ak in ("allergen_wheat", "allergen_gluten") and has_gf_neg:
                        continue
                    if ak == "allergen_milk" and has_dairy_neg:
                        continue
                    if ak == "allergen_peanut" and has_peanut_neg:
                        continue
                    if (
                        ak in ("allergen_fish", "allergen_crustacea", "allergen_mollusc", "allergen_egg", "allergen_milk")
                        and suppress_animal_likely
                    ):
                        continue
                    emit(ak, "LIKELY_PRESENT", "CUISINE_PRIOR", f"t2_prior_{ak}", 0.72)

        # Food-safety propagation: regular soy sauce in savory cooking is brewed with wheat (~40-50%),
        # so positive savory allergen_soy implies LIKELY_PRESENT wheat & gluten unless explicitly gluten-free
        # or a pure non-sauce soy item (soy milk, edamame, sweet tofu pudding).
        has_soy_pos = any(
            e["attr_key"] == "allergen_soy" and e["attr_value"] in ("CONFIRMED_PRESENT", "LIKELY_PRESENT")
            for e in ev
        )
        is_pure_non_sauce_soy = dish_type in ("BEVERAGE", "DESSERT") or bool(
            re.search(r"\b(?:soy(?:a)?\s+milk|edamame|tofu\s+pudding)\b|豆浆|豆奶|豆花|毛豆", full_title, re.I)
            and not re.search(r"\b(?:sauce|stir[- ]?fr|braised|noodle|fried\s+rice|ramen|udon|soup|hot\s*pot)\b|炒|煮|炖|卤|面|饭|汤", full_text_for_neg, re.I)
        )
        if has_soy_pos and not has_gf_neg and not is_pure_non_sauce_soy:
            emitted_keys = {e["attr_key"] for e in ev}
            if "allergen_wheat" not in emitted_keys:
                emit("allergen_wheat", "LIKELY_PRESENT", "DETERMINISTIC_CALC", "t2_soy_sauce_wheat", 0.72)
            if "allergen_gluten" not in emitted_keys:
                emit("allergen_gluten", "LIKELY_PRESENT", "DETERMINISTIC_CALC", "t2_soy_sauce_gluten", 0.72)

        # ----- 3. Light Avoidances: has_offal & has_alcohol -----
        for avk, mask_list in (("has_offal", ["meat_mock"]), ("has_alcohol", ["alcohol_negation"])):
            v_c = self._apply_masks(var_text, mask_list)
            n_c = self._apply_masks(name_text, mask_list)
            d_c = self._apply_masks(desc_text, mask_list)
            p_pats = self.avoidances[avk]["present"]
            l_pats = self.avoidances[avk]["likely"]
            if v_c and self._any_match(p_pats, v_c):
                emit(avk, "PRESENT", "VARIANT_KEYWORD", f"t2_{avk}_var", 0.95)
            elif self._any_match(p_pats, n_c):
                emit(avk, "PRESENT", "NAME_KEYWORD", f"t2_{avk}_name", 0.94)
            elif d_c and self._any_match(p_pats, d_c):
                emit(avk, "PRESENT", "DESC_KEYWORD", f"t2_{avk}_desc", 0.88)
            elif self._any_match(l_pats, n_c):
                emit(avk, "LIKELY_PRESENT", "NAME_KEYWORD", f"t2_{avk}_likely", 0.75)

        # ----- 4. Spice level + adjustability (with Hot Drink / Hot Dog / Hotpot mask!) -----
        raw_all = f"{name_text} {var_text} {desc_text} {cat_text}"
        if self._any_match(self.spice_adj, raw_all):
            emit("is_spice_adjustable", "1", "DESC_KEYWORD", "t2_spice_adj", 0.92)

        sp_name = self._apply_masks(f"{name_text} {var_text}", ["spice_non_spicy"])
        sp_desc = self._apply_masks(desc_text, ["spice_non_spicy"])
        if self._any_match(self.spice_none, f"{name_text} {var_text}"):
            emit("spice_level", "NONE", "NAME_KEYWORD", "t2_spice_none_explicit", 0.92)
        elif self._any_match(self.spice_hot, sp_name):
            emit("spice_level", "HOT", "NAME_KEYWORD", "t2_spice_hot_name", 0.90)
        elif self._any_match(self.spice_med, sp_name):
            emit("spice_level", "MEDIUM", "NAME_KEYWORD", "t2_spice_med_name", 0.88)
        elif self._any_match(self.spice_mild, sp_name):
            emit("spice_level", "MILD", "NAME_KEYWORD", "t2_spice_mild_name", 0.85)
        elif sp_desc and self._any_match(self.spice_hot, sp_desc):
            emit("spice_level", "HOT", "DESC_KEYWORD", "t2_spice_hot_desc", 0.84)
        elif sp_desc and self._any_match(self.spice_med, sp_desc):
            emit("spice_level", "MEDIUM", "DESC_KEYWORD", "t2_spice_med_desc", 0.82)
        elif sp_desc and self._any_match(self.spice_mild, sp_desc):
            emit("spice_level", "MILD", "DESC_KEYWORD", "t2_spice_mild_desc", 0.80)
        elif dish_type in ("BEVERAGE", "DESSERT"):
            emit("spice_level", "NONE", "DETERMINISTIC_CALC", "t2_spice_none_drink_dessert", 0.92)

        # ----- 5. Portion class (SINGLE / SHARED_MULTI / CATERING / UNKNOWN) -----
        pt_text = f"{name_text} {var_text} {cat_text}"
        if self._any_match(self.portion_catering, pt_text) or self._any_match(self.portion_catering, desc_text):
            emit("portion_class", "CATERING", "NAME_KEYWORD", "t2_portion_catering", 0.95)
        elif self._any_match(self.portion_shared, pt_text) or self._any_match(self.portion_shared, desc_text):
            emit("portion_class", "SHARED_MULTI", "NAME_KEYWORD", "t2_portion_shared", 0.92)
        elif (
            base_price_cents is not None
            and base_price_cents >= 4500
            and dish_type not in ("BEVERAGE",)
            and (
                base_price_cents >= 6500
                or (rest_type_median_cents is not None and base_price_cents >= int(rest_type_median_cents * 2.4))
            )
        ):
            emit("portion_class", "SHARED_MULTI", "DETERMINISTIC_CALC", "t2_portion_price_outlier", 0.82)
        elif dish_type in self.single_dish_types:
            emit("portion_class", "SINGLE", "DETERMINISTIC_CALC", "t2_portion_single_type", 0.85)

        return ev


def compute_restaurant_type_medians(conn: sqlite3.Connection) -> dict[tuple[str, str], int]:
    """Compute intra-restaurant median base_price_cents per dish_type for outlier portion detection."""
    by_rt: dict[tuple[str, str], list[int]] = defaultdict(list)
    for r in conn.execute(
        """
        SELECT p.restaurant_id, d.dish_type, p.base_price_cents
        FROM prices p JOIN dishes d ON d.dish_id = p.dish_id
        WHERE p.price_status = 'VALID' AND p.price_condition IN ('STANDARD', 'GUEST')
          AND p.is_placeholder = 0 AND p.base_price_cents IS NOT NULL AND p.base_price_cents > 0
        """
    ):
        by_rt[(r["restaurant_id"], r["dish_type"])].append(int(r["base_price_cents"]))
    meds: dict[tuple[str, str], int] = {}
    for k, vals in by_rt.items():
        if len(vals) >= 4:
            vals.sort()
            meds[k] = vals[len(vals) // 2]
    return meds
