"""Shared fixtures: a throwaway project root with an invented family and generated placeholder photos.

Nothing here reads real photos or a real config: every name, date and image is made up.
"""
from __future__ import annotations

import json
import random
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from PIL import Image

from calgen.config import Config, load_config

CONFIG = {
    "calendar": {
        "year": 2027,
        "title": "Test family 2027",
        "page_width_mm": 420,
        "page_height_mm": 594,
        "top_binding_margin_mm": 32,
        "margin_mm": 14,
        "photos_per_month": {"min": 4, "max": 8},
        "cover_photos": {"min": 8, "max": 16},
        "print_dpi": 300,
        "jpeg_quality": 90,
        "color_mode": "rgb",
        "cmyk_icc_profile": None,
        "max_crop": 0,
        "max_tilt_deg": 5,
        "seed": 42,
    },
    "people": [
        {"id": "aldona", "name": "Aldona", "birthday": "03-07", "weight": 1.0},
        {"id": "bronius", "name": "Bronius", "birthday": "11-21", "weight": 1.0},
        {"id": "murkis", "name": "Murkis", "birthday": "03-02", "weight": 0.0},
    ],
    "anniversaries": [
        {"id": "aldona-bronius", "date": "08-09", "people": ["aldona", "bronius"]},
    ],
    "face_matching": {"match_threshold": 0.45, "uncertain_threshold": 0.30, "min_face_area": 0.005},
    "solver_weights": {
        "month_match_bonus": 3.0,
        "adjacent_month_bonus": 1.0,
        "per_extra_person_bonus": 2.0,
        "solo_penalty": 3.0,
        "no_people_penalty": 5.0,
        "per_photo_bonus": 2.0,
        "high_priority_bonus": 5.0,
        "low_priority_penalty": 6.0,
        "quota_weight": 2.0,
    },
}


def make_image(path: Path, size: tuple[int, int] = (60, 80), seed: int = 0, exif: dict | None = None) -> Path:
    """Write a placeholder JPEG/PNG of random blocks (distinct seeds give distinct perceptual hashes).
    exif: {tag: value} written into the Exif sub-IFD (e.g. {0x9003: "2026:05:17 10:00:00"})."""
    rng = random.Random(seed)
    w, h = size
    small = Image.new("RGB", (8, 8))
    small.putdata([(rng.randrange(256), rng.randrange(256), rng.randrange(256)) for _ in range(64)])
    im = small.resize((w, h), Image.Resampling.NEAREST)
    path.parent.mkdir(parents=True, exist_ok=True)
    kwargs: dict[str, Any] = {}
    if exif:
        ex = Image.Exif()
        ifd = ex.get_ifd(0x8769)
        ifd.update(exif)
        kwargs["exif"] = ex
    im.save(path, **kwargs)
    return path


@pytest.fixture
def image_factory() -> Callable[..., Path]:
    return make_image


@pytest.fixture
def config_data() -> dict:
    """A fresh deep copy of the config dict, so tests can tweak it before writing."""
    return json.loads(json.dumps(CONFIG))


@pytest.fixture
def project(tmp_path: Path, config_data: dict) -> Path:
    """Project root with config.yaml, a portrait per person (Murkis has two images, no portrait.*),
    an anniversary photo, and an empty photos/pool/."""
    root = tmp_path / "proj"
    root.mkdir()
    (root / "config.yaml").write_text(yaml.safe_dump(config_data, allow_unicode=True), encoding="utf-8")
    make_image(root / "photos/people/aldona/portrait.jpg", (90, 90), seed=101)
    make_image(root / "photos/people/aldona/older.jpg", (90, 90), seed=102)
    make_image(root / "photos/people/bronius/portrait.png", (90, 90), seed=103)
    make_image(root / "photos/people/murkis/b_cat.jpg", (90, 90), seed=104)
    make_image(root / "photos/people/murkis/a_cat.jpg", (90, 90), seed=105)
    make_image(root / "photos/anniversaries/aldona-bronius/wedding.jpg", (90, 90), seed=106)
    (root / "photos/pool").mkdir(parents=True)
    return root


@pytest.fixture
def write_config(project: Path) -> Callable[[dict], Config]:
    """Rewrite the project's config.yaml from a dict and load it."""
    def _write(data: dict) -> Config:
        path = project / "config.yaml"
        path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
        return load_config(path)
    return _write


@pytest.fixture
def cfg(project: Path) -> Config:
    return load_config(project / "config.yaml")


def entry(width: int = 600, height: int = 800, month: int | None = None, people: list[str] | None = None,
          **extra) -> dict:
    """A manifest entry with the fields the solver and build read."""
    e = {"width": width, "height": height, "taken_month": month,
         "taken_date": f"2026-{month:02d}-10" if month else None,
         "people": list(people or []), "needs_review": False, "priority": "normal", "exclude": False}
    e.update(extra)
    return e
