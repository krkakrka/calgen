"""Shared bits for the evals: import path, an invented family and a throwaway project folder.

Everything here is made up: names, birthdays and images. Nothing reads a real config or photo.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
EVALS = REPO / "evals"
RESULTS = EVALS / "results"
if str(REPO / "src") not in sys.path:  # run from a checkout without `pip install -e .`
    sys.path.insert(0, str(REPO / "src"))

# Invented family. `weight` is the config weight (share of appearances the solver aims for);
# `popularity` is only used by the synthetic pool generator (how often the camera catches them).
FAMILY = [
    {"id": "aldona", "name": "Aldona", "birthday": "03-07", "weight": 1.0, "popularity": 1.0},
    {"id": "bronius", "name": "Bronius", "birthday": "11-21", "weight": 1.0, "popularity": 0.6},
    {"id": "dovile", "name": "Dovilė", "birthday": "06-02", "weight": 1.5, "popularity": 1.6},
    {"id": "eimantas", "name": "Eimantas", "birthday": "09-15", "weight": 1.0, "popularity": 1.2},
    {"id": "gene", "name": "Genė", "birthday": "01-28", "weight": 0.5, "popularity": 0.0},  # rare
    {"id": "murkis", "name": "Murkis", "birthday": "03-02", "weight": 0.0, "popularity": 0.3},  # cat
]
RARE = "gene"

SOLVER_WEIGHTS = {
    "month_match_bonus": 3.0,
    "adjacent_month_bonus": 1.0,
    "per_extra_person_bonus": 2.0,
    "solo_penalty": 3.0,
    "no_people_penalty": 5.0,
    "per_photo_bonus": 2.0,
    "high_priority_bonus": 5.0,
    "low_priority_penalty": 6.0,
    "quota_weight": 2.0,
}


def config_dict(title: str = "Eval family 2027") -> dict:
    """Same shape and defaults as config.example.yaml, with the invented family."""
    return {
        "calendar": {
            "year": 2027, "title": title, "page_width_mm": 420, "page_height_mm": 594,
            "top_binding_margin_mm": 32, "margin_mm": 14,
            "photos_per_month": {"min": 4, "max": 8}, "cover_photos": {"min": 8, "max": 16},
            "print_dpi": 300, "jpeg_quality": 90, "color_mode": "rgb", "cmyk_icc_profile": None,
            "max_crop": 0, "max_tilt_deg": 5, "seed": 42,
        },
        "people": [{k: p[k] for k in ("id", "name", "birthday", "weight")} for p in FAMILY],
        "anniversaries": [{"id": "aldona-bronius", "date": "08-09", "people": ["aldona", "bronius"]}],
        "face_matching": {"match_threshold": 0.45, "uncertain_threshold": 0.30, "min_face_area": 0.005},
        "solver_weights": dict(SOLVER_WEIGHTS),
    }


def write_config(root: Path, data: dict | None = None) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    path = root / "config.yaml"
    path.write_text(yaml.safe_dump(data or config_dict(), allow_unicode=True), encoding="utf-8")
    return path


def check_calgen_source() -> str:
    """The venv may have another checkout installed: make sure we evaluate this one's src/."""
    import calgen

    path = Path(calgen.__file__).resolve()
    if REPO / "src" not in path.parents:
        raise RuntimeError(f"calgen imported from {path}, not from {REPO / 'src'}")
    return str(path.parent.relative_to(REPO))
