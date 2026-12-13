"""Regression tests covering >= 5 fixed cases for EACH of the 8 semantic traps (Opus §4.6 / Neon §2.3)."""

from __future__ import annotations

import pytest

from services.enrichment.tier1 import parse_day_intervals, parse_opening_hours_profile
from services.enrichment.tier2 import RuleEngine

ENGINE = RuleEngine()


def _run(name: str, desc: str = "", variant: str = "REGULAR", cuisine: str = "CHINESE", dish_type: str = "STIR_FRY_MAIN", veg_lbl: bool = False):
    evs = ENGINE.extract_variant_evidence(
        dish_id="d_test",
        variant_key=variant,
        variant_label=None if variant == "REGULAR" else variant.replace("_", " ").title(),
        canonical_ref=None,
        name_original=name,
        name_zh=None,
        name_en=None,
        description=desc or None,
        original_category=None,
        dish_type=dish_type,
        cuisine_group=cuisine,
        has_explicit_vegan_or_veg_label=veg_lbl,
    )
    return {(e["attr_key"], e["attr_value"]) for e in evs}


# Trap 1: Eggplant != egg (5+ cases)
@pytest.mark.parametrize(
    "name,desc",
    [
        ("Terong Balado (V)", "Fried eggplant with spicy chilli sambal"),
        ("Medium Baba Ghanouj", "Smoky roasted eggplant dip with tahini"),
        ("Braised Eggplant with Garlic Sauce", "Soft eggplant stir-fried with soy and garlic"),
        ("Grilled Eggplant Skewers", "Chargrilled sliced eggplants with cumin"),
        ("Eggplant Parmigiana", "Baked eggplant with tomato sauce and mozzarella"),
    ],
)
def test_trap1_eggplant_not_egg(name: str, desc: str) -> None:
    res = _run(name, desc)
    assert ("allergen_egg", "CONFIRMED_PRESENT") not in res


# Trap 2: Coconut milk / cream / soy milk / almond milk / peanut butter / butternut != milk (5+ cases)
@pytest.mark.parametrize(
    "name,desc",
    [
        ("Gang Dang Chicken Curry", "Red curry cooked in rich coconut milk and Thai basil"),
        ("Lontong Sayur", "Vegetable curry soup with coconut cream and rice cakes"),
        ("Roasted Butternut Pumpkin Soup", "Blended butternut squash with herbs"),
        ("Soya Milk Cold", "Freshly made cold soy milk"),
        ("Peanut Butter Smoothie", "Blended with oat milk and banana"),
        ("Vegan Cheese Pizza", "Topped with vegan mozzarella and vegan butter crust"),
    ],
)
def test_trap2_plant_milk_not_dairy(name: str, desc: str) -> None:
    res = _run(name, desc)
    assert ("allergen_milk", "CONFIRMED_PRESENT") not in res


# Trap 3: 鱼香 (Yu Xiang / fish-flavoured sauce) != fish (5+ cases)
@pytest.mark.parametrize(
    "name,desc",
    [
        ("鱼香茄子煲", "Braised eggplant with minced pork"),
        ("鱼香肉丝", "Shredded pork in Yu Xiang sauce"),
        ("907 鱼香茄子煲 Braised eggplant with fish flavor sauce", ""),
        ("Braised eggplant with fish flavour sauce 鱼香茄子", "Rich fish-flavoured sauce with spring onion"),
        ("Fish Fragrant Eggplant", "Classic Sichuan eggplant stir fry"),
    ],
)
def test_trap3_yuxiang_not_fish(name: str, desc: str) -> None:
    res = _run(name, desc)
    assert ("allergen_fish", "CONFIRMED_PRESENT") not in res
    assert ("protein_seafood", "PRESENT") not in res


# Trap 4: Mock / Vegan / Vegetarian meat != real meat (5+ cases)
@pytest.mark.parametrize(
    "name,desc,forbidden_protein",
    [
        ("Vegan Beef Deluxe Pizza (VG)", "Plant based beef, spinach, vegan cheese", "protein_beef"),
        ("VEGAN BEEF DELUXE 纯素豪华牛肉披萨", "Plant Based Beef & Vegan Garlic Aioli", "protein_beef"),
        ("ROTI VEGETARIAN CURRY MUTTON", "Served with veg. curry mutton mock meat", "protein_lamb_goat"),
        ("XV01 NASI LEMAK WITH VEG. CURRY MUTTON 素咖喱羊肉", "Vegetarian curry mutton with rice", "protein_lamb_goat"),
        ("Mock Duck Stir Fry 素鸭炒时蔬", "Plant-based duck with seasonal greens", "protein_other_poultry"),
        ("Vegetarian BBQ Pork Buns 素叉烧包", "Steamed buns with soy pork filling", "protein_pork"),
    ],
)
def test_trap4_mock_meat_not_real_meat(name: str, desc: str, forbidden_protein: str) -> None:
    res = _run(name, desc, veg_lbl=True)
    assert (forbidden_protein, "PRESENT") not in res


# Trap 5: Hot drink / Hot dog / Hotpot / Hot chips != spicy (5+ cases)
@pytest.mark.parametrize(
    "name,desc,dtype",
    [
        ("Hot Chocolate", "Rich Belgian cocoa served hot", "BEVERAGE"),
        ("Hot Jasmine Tea", "Freshly brewed hot tea", "BEVERAGE"),
        ("Classic Hot Dog", "Grilled frankfurt in a soft bun", "BURGER_SANDWICH_WRAP"),
        ("Hot Chips", "Crispy golden potato fries", "APPETIZER_SNACK"),
        ("Beef Brisket Hot Pot", "Slow braised beef brisket in clear broth", "HOTPOT_MALATANG_ODEN"),
        ("Non-spicy Clear Noodle 清汤不辣面", "Mild clear broth noodles", "NOODLES"),
    ],
)
def test_trap5_hot_temperature_not_spicy(name: str, desc: str, dtype: str) -> None:
    res = _run(name, desc, dish_type=dtype)
    assert ("spice_level", "HOT") not in res
    assert ("spice_level", "MEDIUM") not in res


# Trap 6: Negation prefixes (gluten-free / peanut-free / dairy-free / soy-free / alcohol-free) (5+ cases)
@pytest.mark.parametrize(
    "name,desc,forbidden_attr",
    [
        ("Steamed Chicken with Gluten Free Soy Sauce", "Prepared with gluten-free sauce", "allergen_gluten"),
        ("Peanut-Free Pad See Ew", "Stir fried flat noodles, no peanuts", "allergen_peanut"),
        ("Dairy-Free Green Smoothie", "Spinach, mango, coconut water, dairy free", "allergen_milk"),
        ("Nut-Free Chocolate Slice", "Rich cocoa slice, completely nut free", "allergen_tree_nut"),
        ("Bundaberg Ginger Beer", "Craft brewed non-alcoholic ginger beer", "has_alcohol"),
        ("Soy-Free Vegetable Stir Fry", "Fresh greens, no soy sauce", "allergen_soy"),
    ],
)
def test_trap6_negation_prefixes(name: str, desc: str, forbidden_attr: str) -> None:
    res = _run(name, desc)
    assert (forbidden_attr, "CONFIRMED_PRESENT") not in res
    assert (forbidden_attr, "PRESENT") not in res


# Trap 7: Glued / split / midnight-crossing opening hours formats (5+ cases)
@pytest.mark.parametrize(
    "raw_str,expect_intervals",
    [
        ("11:30 am–3 pm5–8:30 pm", 2),
        ("11 am–3 pm5:30–9:30 pm", 2),
        ("11 am–1:30 am", 1),
        ("Open 24 hours", 1),
        ("Closed", 0),
        ("12–9:30 pm", 1),
    ],
)
def test_trap7_opening_hours_glued_and_edge_formats(raw_str: str, expect_intervals: int) -> None:
    iv = parse_day_intervals(raw_str)
    assert iv is not None
    assert len(iv) == expect_intervals
    if raw_str == "11 am–1:30 am":
        assert iv[0][1] > 24 * 60  # Crosses midnight


def test_trap7_opening_hours_profile_lunch_and_dinner() -> None:
    oh_json = '{"Monday":"11:30 am–3 pm5–8:30 pm","Tuesday":"11:30 am–3 pm5–8:30 pm","Saturday":"11:30 am–9 pm","Sunday":"Closed"}'
    prof = parse_opening_hours_profile(oh_json)
    assert prof["hours_parse_status"] == "PARSED"
    assert prof["serves_lunch"] == 1
    assert prof["serves_dinner"] == 1
    assert prof["open_weekends"] == 1


# Trap 8: Cuisine priors emit ONLY LIKELY_PRESENT (never CONFIRMED_ABSENT or CONFIRMED_PRESENT) (5+ cases)
@pytest.mark.parametrize(
    "name,cuisine,expected_likely",
    [
        ("Pad Thai", "THAI", "allergen_peanut"),
        ("Pad Thai", "THAI", "allergen_fish"),
        ("Green Curry", "THAI", "allergen_fish"),
        ("Chicken Laksa", "MALAYSIAN", "allergen_crustacea"),
        ("Beef Pho", "VIETNAMESE", "allergen_fish"),
        ("Tonkotsu Ramen", "JAPANESE", "allergen_soy"),
    ],
)
def test_trap8_cuisine_priors_only_likely_present(name: str, cuisine: str, expected_likely: str) -> None:
    evs = ENGINE.extract_variant_evidence(
        dish_id="d_prior",
        variant_key="REGULAR",
        variant_label=None,
        canonical_ref=None,
        name_original=name,
        name_zh=None,
        name_en=None,
        description=None,
        original_category=None,
        dish_type="NOODLES",
        cuisine_group=cuisine,
    )
    prior_evs = [e for e in evs if e["evidence_type"] == "CUISINE_PRIOR"]
    assert all(e["attr_value"] == "LIKELY_PRESENT" for e in prior_evs)
    assert any(e["attr_key"] == expected_likely and e["attr_value"] == "LIKELY_PRESENT" for e in prior_evs)


@pytest.mark.parametrize("name", ["Sashimi Twelve", "Chirashi Bowl", "Assorted Nigiri", "Salmone Pasta", "三文鱼刺身", "刺身拼盘"])
def test_fish_terms_are_not_unknown(name: str) -> None:
    res = _run(name)
    assert any(k == "allergen_fish" and v in ("LIKELY_PRESENT", "CONFIRMED_PRESENT") for k, v in res)


@pytest.mark.parametrize("name", ["Avocado Nigiri", "Kappa roll", "Inari nigiri"])
def test_no_blanket_fish_rule_for_sushi(name: str) -> None:
    assert not any(k == "allergen_fish" for k, _ in _run(name))


def test_mixed_seafood_option_covers_all_three_risks_without_contaminating_siblings() -> None:
    risks = {"allergen_fish", "allergen_crustacea", "allergen_mollusc"}
    mixed = _run("Basil stir fry", variant="MIXED_SEAFOOD")
    assert {k for k, v in mixed if v == "LIKELY_PRESENT"} >= risks
    assert not any(k in risks for k, _ in _run("Basil stir fry", variant="CHICKEN"))


@pytest.mark.parametrize("name, key", [
    ("Vegan Peri Beef Pizza (VG)", "protein_beef"),
    ("VEGAN SCHNITZEL BURGER", "protein_chicken"),
    ("Vegan Cheese", "allergen_milk"),
    ("Plant-based mozzarella", "allergen_milk"),
    ("植物基芝士", "allergen_milk"),
])
def test_plant_alternative_masks_only_the_modified_ingredient(name: str, key: str) -> None:
    assert not any(k == key for k, _ in _run(name, veg_lbl=True))
    # A separate, explicit ingredient must still win over a vegan label.
    with_dairy = _run(name, "with extra mozzarella", veg_lbl=True)
    assert ("allergen_milk", "CONFIRMED_PRESENT") in with_dairy
