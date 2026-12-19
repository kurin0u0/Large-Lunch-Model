"""Thin CLI wrapper under tools/ingestion/ per docs/05-delivery/local-development.md §4."""
from __future__ import annotations

from pathlib import Path
import sys

INGESTION_SRC = Path(__file__).resolve().parents[2] / "services" / "ingestion"
if str(INGESTION_SRC) not in sys.path:
    sys.path.insert(0, str(INGESTION_SRC))

from ingestion.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
