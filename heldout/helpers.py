"""Shared helpers for the held-out suite: invented people, placeholder images, synthetic manifests."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import yaml
from PIL import Image, ImageDraw

# Mirrors config.example.yaml, with invented people.
BASE_CONFIG = {
    "calendar": {
        "year": 2027, "title": "Test family 2027",
        "page_width_mm": 420, "page_height_mm": 594,
        "top_binding_margin_mm": 32, "margin_mm": 14,
        "photos_per_month": {"min": 4, "max": 8},
        "cover_photos": {"min": 8, "max": 16},
        "print_dpi": 300, "jpeg_quality": 90,
        "color_mode": "rgb", "cmyk_icc_profile": None,
        "max_crop": 0, "max_tilt_deg": 5, "seed": 42,
    },
    "people": [
        {"id": "mila", "name": "Mila", "birthday": "03-07", "weight": 1.0},
        {"id": "tomas", "name": "Tomas", "birthday": "07-21", "weight": 1.0},
        {"id": "ruta", "name": "Ruta", "birthday": "11-02", "weight": 1.0},
        {"id": "pukis", "name": "Pukis", "birthday": "05-15", "weight": 0.0},
    ],
    "anniversaries": [
        {"id": "mila-tomas", "date": "06-18", "people": ["mila", "tomas"]},
    ],
    "face_matching": {"match_threshold": 0.45, "uncertain_threshold": 0.30, "min_face_area": 0.005},
    "solver_weights": {
        "month_match_bonus": 3.0, "adjacent_month_bonus": 1.0, "per_extra_person_bonus": 2.0,
        "solo_penalty": 3.0, "no_people_penalty": 5.0, "per_photo_bonus": 2.0,
        "high_priority_bonus": 5.0, "low_priority_penalty": 6.0, "quota_weight": 2.0,
    },
}

WEIGHTS = BASE_CONFIG["solver_weights"]


def config_dict(**overrides) -> dict:
    d = copy.deepcopy(BASE_CONFIG)
    for k, v in overrides.items():
        d[k] = v
    return d


def write_config(root: Path, data: dict | None = None) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    path = root / "config.yaml"
    path.write_text(yaml.safe_dump(data if data is not None else config_dict(), allow_unicode=True),
                    encoding="utf-8")
    return path


def smooth_image(size: tuple[int, int], seed: int) -> Image.Image:
    """A photo-like placeholder (overlapping coloured discs): distinct seeds give clearly different
    perceptual hashes, and resized / re-encoded copies keep theirs."""
    rng = np.random.default_rng(seed)
    w, h = size
    im = Image.new("RGB", size, tuple(int(x) for x in rng.integers(0, 255, 3)))
    dr = ImageDraw.Draw(im)
    for _ in range(25):
        x0, y0 = rng.random() * w, rng.random() * h
        r = rng.random() * w / 4 + w / 20
        dr.ellipse([x0 - r, y0 - r, x0 + r, y0 + r], fill=tuple(int(x) for x in rng.integers(0, 255, 3)))
    return im


def make_photo(path: Path, size=(400, 300), seed: int = 0, exif_date: str | None = None,
               orientation: int | None = None) -> Path:
    """exif_date: 'YYYY:MM:DD HH:MM:SS' written as DateTimeOriginal."""
    path.parent.mkdir(parents=True, exist_ok=True)
    im = smooth_image(size, seed)
    ex = Image.Exif()
    if exif_date:
        ex.get_ifd(0x8769)[0x9003] = exif_date
    if orientation:
        ex[0x0112] = orientation
    fmt = "PNG" if path.suffix.lower() == ".png" else "JPEG"
    if fmt == "JPEG":
        im.save(path, fmt, exif=ex, quality=92)
    else:
        im.save(path, fmt)
    return path


def entry(w=3000, h=4000, month=None, people=(), priority="normal", exclude=False,
          needs_review=False, date=None) -> dict:
    """A manifest entry with the fields from spec §3.2."""
    if month is not None and date is None:
        date = f"2025-{month:02d}-10"
    return {
        "width": w, "height": h, "taken_date": date, "taken_month": month,
        "people": list(people), "face_boxes": [], "needs_review": needs_review,
        "review_reasons": [], "priority": priority, "exclude": exclude, "exclude_reason": None,
    }


def save_manifest(root: Path, manifest: dict) -> Path:
    p = root / "manifest.json"
    p.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return p


def load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))
