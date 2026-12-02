from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import math
import re
from typing import Any

from rapidfuzz import fuzz


def normalize_name(name: str) -> str:
    s = (name or "").lower().strip()
    # Remove common Kingsford / Kensington / Sydney location suffixes delivery platforms append
    s = re.sub(r"\b(kingsford|kensington|nsw|2032|2033|2052|sydney|anzac\s*parade|anzac\s*pde|unsw)\b", " ", s)
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"[\-&'’.,/!|]+", " ", s)
    s = re.sub(r"\b(restaurant|kitchen|eatery|house|express|takeaway|takeout|cafe|bistro)\b", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def extract_street_number(address: str | None) -> str | None:
    if not address:
        return None
    # Match street number like "428 Anzac Parade" or "Shop 2/240 Anzac Pde"
    m = re.search(
        r"(?:shop\s*\d+\s*/\s*)?(\d{1,4}[a-z]?)\s+(?:anzac|meeks|rainbow|gardeners|barker|bunnerong|houston|strachan|borrodale|todman|doncaster|high|alison|duke|bowral|day|goodwood|middle|sturt)",
        address.lower(),
    )
    if m:
        return m.group(1)
    m2 = re.search(r"\b(\d{2,4}[a-z]?)\b", address.lower())
    return m2.group(1) if m2 else None


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


@dataclass
class MatchResult:
    branch_id: str | None
    branch_name: str | None
    confidence: Decimal
    review_status: str  # AUTO_MATCHED, NEEDS_REVIEW, UNRESOLVED
    evidence: dict[str, Any]


def match_store_to_branch(
    ext_name: str,
    ext_address: str | None,
    ext_lat: float | None,
    ext_lng: float | None,
    canonical_branches: list[dict[str, Any]],
) -> MatchResult:
    """Match a delivery platform store to a canonical Google Maps Kingsford branch."""
    norm_ext = normalize_name(ext_name)
    raw_ext = (ext_name or "").lower().strip()
    ext_num = extract_street_number(ext_address)

    best_raw_total = -1.0
    best_branch: dict[str, Any] | None = None
    best_evidence: dict[str, Any] = {}

    for b in canonical_branches:
        b_name = b.get("name_original") or ""
        norm_b = normalize_name(b_name)
        raw_b = b_name.lower().strip()
        if not norm_b and not raw_b:
            continue

        # Name similarity signals (use normalized names so generic words like "restaurant" don't cause false positives)
        s_norm_set = fuzz.token_set_ratio(norm_ext, norm_b) / 100.0 if (norm_ext and norm_b) else 0.0
        s_norm_sort = fuzz.token_sort_ratio(norm_ext, norm_b) / 100.0 if (norm_ext and norm_b) else 0.0
        s_raw_sort = fuzz.token_sort_ratio(raw_ext, raw_b) / 100.0
        # Blend set-ratio with sort-ratio so exact matches strictly outrank partial substring overlaps
        name_score = max(s_raw_sort * 0.95, s_norm_sort, (s_norm_set * 0.7 + s_norm_sort * 0.3))

        # Also check aliases if any
        for alias in b.get("aliases") or []:
            na = normalize_name(str(alias))
            if na and norm_ext:
                name_score = max(name_score, fuzz.token_sort_ratio(norm_ext, na) / 100.0)

        # Address street number bonus/penalty
        b_num = extract_street_number(b.get("address_full"))
        addr_bonus = 0.0
        street_num_match = None
        if ext_num and b_num:
            if ext_num == b_num:
                addr_bonus = 0.18
                street_num_match = True
            else:
                addr_bonus = -0.10
                street_num_match = False

        # Coordinate proximity bonus
        dist_m = None
        coord_bonus = 0.0
        b_lat, b_lng = b.get("latitude"), b.get("longitude")
        if ext_lat is not None and ext_lng is not None and b_lat is not None and b_lng is not None:
            dist_m = round(haversine_meters(float(ext_lat), float(ext_lng), float(b_lat), float(b_lng)), 1)
            if dist_m <= 80:
                coord_bonus = 0.15
            elif dist_m <= 200:
                coord_bonus = 0.08
            elif dist_m > 1200:
                coord_bonus = -0.25

        # Compare uncapped score so exact name+address (e.g. 1.33) beats partial name+same building (e.g. 1.01)
        raw_total = name_score + addr_bonus + coord_bonus
        if raw_total > best_raw_total:
            best_raw_total = raw_total
            best_branch = b
            best_evidence = {
                "ext_name": ext_name,
                "branch_name": b_name,
                "name_score": round(name_score, 3),
                "ext_street_num": ext_num,
                "branch_street_num": b_num,
                "street_num_match": street_num_match,
                "distance_meters": dist_m,
            }

    best_score = max(0.0, min(1.0, best_raw_total))
    conf = Decimal(f"{best_score:.3f}")
    if best_branch and best_score >= 0.82:
        return MatchResult(
            branch_id=best_branch["branch_id"],
            branch_name=best_branch["name_original"],
            confidence=conf,
            review_status="AUTO_MATCHED",
            evidence=best_evidence,
        )
    if best_branch and best_score >= 0.65:
        return MatchResult(
            branch_id=best_branch["branch_id"],
            branch_name=best_branch["name_original"],
            confidence=conf,
            review_status="NEEDS_REVIEW",
            evidence=best_evidence,
        )
    return MatchResult(
        branch_id=None,
        branch_name=None,
        confidence=conf,
        review_status="UNRESOLVED",
        evidence=best_evidence,
    )
