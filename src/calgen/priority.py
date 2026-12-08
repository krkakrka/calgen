"""Photo priority in the manifest: "high" (cool photos), "normal", "low" (outdated; fallback only).

Set with `calgen priority`; the solver turns it into a bonus or penalty (spec.md §4).
"""
from __future__ import annotations

from pathlib import Path

from .manifest import Entry, Manifest

PRIORITIES = {"high": 1, "normal": 0, "low": -1}


def priority_of(e: Entry) -> int:
    """manifest "priority": "high" | "normal" | "low" (older manifests: "favorite": true = high)."""
    p = PRIORITIES.get(str(e.get("priority", "normal")).lower(), 0)
    return 1 if (p == 0 and e.get("favorite")) else p


def set_priority(manifest: Manifest, items: list[str], level: str) -> tuple[list[str], list[str]]:
    """Set "priority" on the photos named by `items`: a file name (IMG_1234.JPG, case-insensitive)
    matches that name in any folder; an item with a "/" only the photo at that path.
    Drops the legacy "favorite" flag. Returns (keys changed, in order; items that matched nothing)."""
    by_name: dict[str, list[str]] = {}
    for key in manifest:
        by_name.setdefault(Path(key).name.lower(), []).append(key)
    changed, missing = [], []
    for item in items:
        keys = by_name.get(Path(item).name.lower(), [])
        if "/" in item:  # a path: only the photo at that path
            keys = [k for k in keys if k.endswith(item.lstrip("./"))]
        if not keys:
            missing.append(item)
            continue
        for k in keys:
            manifest[k]["priority"] = level
            manifest[k].pop("favorite", None)
            changed.append(k)
    return changed, missing
