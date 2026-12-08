"""manifest.json: one entry per pool photo, written by `scan`, edited by hand, `tag` and `priority`.

Entries stay plain dicts (so hand edits and unknown keys round-trip untouched); `Entry` only
describes the fields the code reads. See spec.md §3.2.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypedDict

FILENAME = "manifest.json"


class Entry(TypedDict, total=False):
    width: int                  # after EXIF rotation
    height: int
    aspect_ratio: float
    taken_date: str | None      # ISO date
    taken_month: int | None
    people: list[str]           # person ids
    face_boxes: list[dict[str, Any]]
    needs_review: bool
    review_reasons: list[str]
    priority: str               # "high" | "normal" | "low"
    favorite: bool              # older manifests: true = high priority
    exclude: bool
    exclude_reason: str | None
    sha256: str
    phash: str


Manifest = dict[str, Entry]    # project-relative photo path -> entry


def manifest_path(root: Path) -> Path:
    """The project's manifest file."""
    return root / FILENAME


def load_manifest(path: Path) -> Manifest:
    manifest: Manifest = json.loads(path.read_text(encoding="utf-8"))
    return manifest


def save_manifest(manifest: Manifest, path: Path) -> None:
    """Write sorted by key, via a temp file so an interrupted write never leaves a broken manifest."""
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(dict(sorted(manifest.items())), indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    tmp.replace(path)


def is_excluded(e: Entry) -> bool:
    return bool(e.get("exclude"))


def usable(manifest: Manifest) -> Manifest:
    """Entries not excluded (duplicates and manual excludes are left out)."""
    return {k: e for k, e in manifest.items() if not is_excluded(e)}


def people_of(e: Entry) -> list[str]:
    return list(e.get("people") or [])


def width_to_height(e: Entry) -> float:
    """Computed from width/height (not the rounded "aspect_ratio" field, which older entries lack)."""
    return e["width"] / e["height"]
