"""Tier 3: Compliance-gated LLM enrichment stub (Opus §2.4 / §4.4).

Hard rule: Reads `source.llm_processing_allowed` from the canonical DB.
By default (when sources are `UNKNOWN` or `DENIED`), Tier 3 is strictly DISABLED
and performs ZERO external LLM calls.
"""

from __future__ import annotations

import sqlite3


def check_llm_compliance_gate(canonical_conn: sqlite3.Connection) -> dict:
    """Inspect source registry permissions and return allowed vs blocked providers."""
    rows = canonical_conn.execute(
        "SELECT source_id, provider, llm_processing_allowed, display_allowed, status FROM source ORDER BY provider"
    ).fetchall()
    allowed = []
    blocked = []
    for r in rows:
        info = {
            "source_id": r["source_id"],
            "provider": r["provider"],
            "llm_processing_allowed": r["llm_processing_allowed"],
            "display_allowed": r["display_allowed"],
            "status": r["status"],
        }
        if r["status"] == "ACTIVE" and r["llm_processing_allowed"] == "ALLOWED":
            allowed.append(info)
        else:
            blocked.append(info)

    return {
        "tier3_enabled": len(allowed) > 0,
        "allowed_sources": allowed,
        "blocked_sources": blocked,
        "llm_calls_made": 0,
        "llm_model": None,
        "reason": (
            "All sources have llm_processing_allowed != 'ALLOWED'; Tier 3 skipped per compliance gate."
            if not allowed
            else f"{len(allowed)} source(s) permitted for LLM processing."
        ),
    }


def run_tier3_if_allowed(canonical_conn: sqlite3.Connection) -> tuple[list[dict], dict]:
    """Run Tier 3 ONLY for providers explicitly granted llm_processing_allowed = 'ALLOWED'."""
    gate = check_llm_compliance_gate(canonical_conn)
    if not gate["tier3_enabled"]:
        return ([], gate)
    # When sources are later approved, Tier 3 may ONLY emit LIKELY_PRESENT / portion / sub_cuisine
    # and is still unconditionally filtered by guard.py (which strips any ABSENT-class LLM outputs).
    return ([], gate)
