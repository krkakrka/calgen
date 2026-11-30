"""Collage packing: place photos whole (no cropping) in justified rows inside a box.

All units are millimetres. Each card = photo + white border on every side.
"""
from __future__ import annotations

import itertools
import random
from dataclasses import dataclass


@dataclass
class Card:
    index: int          # index into the input list of aspect ratios
    x: float            # card top-left, relative to the box
    y: float
    w: float            # card size including border
    h: float
    photo_w: float      # photo size inside the border
    photo_h: float
    tilt_deg: float = 0.0


def _layout(order, split, ars, box_w, box_h, border, gap):
    """Lay out one arrangement. Returns (cards, used_photo_area)."""
    rows = [[order[k] for k in run] for run in split]
    # Natural photo height per row so the row fills box_w exactly.
    heights = []
    for row in rows:
        free_w = box_w - len(row) * 2 * border - gap * (len(row) - 1)
        heights.append(free_w / sum(ars[i] for i in row))
    total_h = sum(h + 2 * border for h in heights) + gap * (len(rows) - 1)
    # Too tall: shrink all rows by the same factor (rows get narrower, centred).
    if total_h > box_h:
        avail = box_h - len(rows) * 2 * border - gap * (len(rows) - 1)
        k = avail / sum(heights)
        heights = [h * k for h in heights]
        total_h = box_h
    cards, area = [], 0.0
    y = (box_h - total_h) / 2
    for row, ph in zip(rows, heights):
        row_w = sum(ars[i] * ph + 2 * border for i in row) + gap * (len(row) - 1)
        x = (box_w - row_w) / 2
        for i in row:
            pw = ars[i] * ph
            cards.append(Card(i, x, y, pw + 2 * border, ph + 2 * border, pw, ph))
            area += pw * ph
            x += pw + 2 * border + gap
        y += ph + 2 * border + gap
    return cards, area


def pack(ars: list[float], box_w: float, box_h: float, *, border: float = 3.0,
         gap: float = 7.0, max_rows: int = 3) -> list[Card]:
    """Try every way to group the photos into 1..max_rows rows; keep the one that
    shows the most photo area. Order within a row and the order of rows don't change
    the area, so photos keep their input order inside a row.
    """
    n = len(ars)
    if n == 0:
        return []
    best, best_area = None, -1.0
    for labels in itertools.product(range(max_rows), repeat=n):
        # Canonical form only: row labels appear in order 0, 1, 2 (skips relabelled duplicates).
        seen_max = -1
        ok = True
        for lab in labels:
            if lab > seen_max + 1:
                ok = False
                break
            seen_max = max(seen_max, lab)
        if not ok:
            continue
        rows = [[i for i in range(n) if labels[i] == r] for r in range(seen_max + 1)]
        order = [i for row in rows for i in row]
        split, k = [], 0
        for row in rows:
            split.append(list(range(k, k + len(row))))
            k += len(row)
        cards, area = _layout(order, split, ars, box_w, box_h, border, gap)
        if area > best_area + 1e-6:
            best, best_area = cards, area
    return best


def apply_tilt(cards: list[Card], seed: int, max_deg: float) -> None:
    rng = random.Random(seed)
    for c in cards:
        c.tilt_deg = round(rng.uniform(-max_deg, max_deg), 2)
