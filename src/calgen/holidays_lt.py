"""Public holidays, loaded from data/holidays_<year>.yaml (editable)."""
from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@lru_cache(maxsize=None)
def holidays(year: int) -> dict[date, str]:
    path = DATA_DIR / f"holidays_{year}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"No holiday file for {year}: create {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out = {}
    for key, name in raw.items():
        mm, dd = (int(x) for x in str(key).split("-"))
        out[date(year, mm, dd)] = str(name)
    return out
