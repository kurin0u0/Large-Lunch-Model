"""Per-attribute STRICT allergy/dietary filtering against `facet_verification` (P0-C).

Offline SQLite reference helper (MySQL + Java `CatalogMapper.xml` is authoritative for online API).

Safety contract:
- `dish_filter_facets.has_human_verified` is strictly DISPLAY-ONLY ("at least one
  attribute on this variant has been human-verified") and MUST NEVER authorize
  STRICT allergy or dietary filtering.
- In STRICT mode, an allergen exclusion (`allergens`) requires an exact row in
  `facet_verification(release_id, dish_id, variant_key, attr_key)` where
  `attr_key = 'allergen_<name>'` AND `verified_value = 'CONFIRMED_ABSENT'`.
- In STRICT mode, a dietary requirement (`diets`) requires an exact row in
  `facet_verification` where `attr_key = 'cert_<name>'` AND
  `verified_value = 'CONFIRMED_PRESENT'`.
- AUTO facets in `dish_filter_facets` (including `MENU_LABEL` `CONFIRMED_ABSENT`)
  are NEVER sufficient for STRICT mode without per-attribute verification.
- Empty filters require a valid bound `release_id` (matching `mining_run.mining_run_id`
  when `snapshot_release_id` is enforced), preventing stale release verifications from
  blindly matching a newer snapshot.
"""

from __future__ import annotations

import sqlite3
from typing import Iterable

from .tier2 import CERT_KEYS, PEAL_ALLERGENS

VALID_ALLERGEN_KEYS = frozenset(PEAL_ALLERGENS)
VALID_CERT_KEYS = frozenset(CERT_KEYS)


def _normalize_key(raw: str, prefix: str, allowed: frozenset[str]) -> str:
    key = raw if raw.startswith(prefix) else f"{prefix}{raw}"
    if key not in allowed:
        raise ValueError(f"Unsupported attribute key: {raw!r}")
    return key


def strict_filter_variants(
    conn: sqlite3.Connection,
    *,
    release_id: str,
    allergens: Iterable[str] = (),
    diets: Iterable[str] = (),
    enforce_snapshot_binding: bool = False,
) -> list[dict]:
    """Return `(dish_id, variant_key, restaurant_id)` rows passing STRICT per-attribute verification.

    Never reads `dish_filter_facets.has_human_verified` and never trusts unverified AUTO
    `CONFIRMED_ABSENT` / `CONFIRMED_PRESENT` values.
    """
    if not isinstance(release_id, str) or not release_id.strip():
        raise ValueError("release_id must be a non-empty string")
    allergen_keys = [_normalize_key(a, "allergen_", VALID_ALLERGEN_KEYS) for a in allergens]
    diet_keys = [_normalize_key(d, "cert_", VALID_CERT_KEYS) for d in diets]
    if not allergen_keys and not diet_keys:
        raise ValueError("STRICT filter requires at least one allergen or diet constraint")

    clauses = ["1 = 1"]
    params: list[object] = []
    if enforce_snapshot_binding:
        clauses.append("dff.mining_run_id = ?")
        params.append(release_id)

    for ak in allergen_keys:
        clauses.append(
            """
            EXISTS (
                SELECT 1 FROM facet_verification fv
                WHERE fv.release_id = ?
                  AND fv.dish_id = dff.dish_id
                  AND fv.variant_key = dff.variant_key
                  AND fv.attr_key = ?
                  AND fv.verified_value = 'CONFIRMED_ABSENT'
            )
            """
        )
        params.extend([release_id, ak])

    for ck in diet_keys:
        clauses.append(
            """
            EXISTS (
                SELECT 1 FROM facet_verification fv
                WHERE fv.release_id = ?
                  AND fv.dish_id = dff.dish_id
                  AND fv.variant_key = dff.variant_key
                  AND fv.attr_key = ?
                  AND fv.verified_value = 'CONFIRMED_PRESENT'
            )
            """
        )
        params.extend([release_id, ck])

    sql = f"""
        SELECT dff.dish_id, dff.variant_key, dff.restaurant_id
        FROM dish_filter_facets dff
        WHERE {' AND '.join(clauses)}
        ORDER BY dff.dish_id, dff.variant_key
    """
    conn.row_factory = sqlite3.Row
    return [dict(r) for r in conn.execute(sql, params).fetchall()]
