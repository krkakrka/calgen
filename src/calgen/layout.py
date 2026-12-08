"""Collage grid: 4 columns × up to 2 rows (8 cells) on month pages; on the cover 4 rows (16 cells),
more only if fallback portraits need room (split above and below the title).

A horizontal photo takes 2 cells of a row, a vertical (or square) photo takes 1 cell.
Each photo is shown whole (no crop), as large as fits its slot, centred in it.
Each card gets a random tilt (up to ±max_tilt°, default 5) and is enlarged by a random 0..max_grow
(default 10%) beyond its slot, so neighbours may overlap. Neither changes the grid itself.

All units are millimetres.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

COLS = 4
MAX_ROWS = 2
CELLS = COLS * MAX_ROWS
CELL_AR = 3 / 4  # one cell is shaped for a standard vertical phone photo


@dataclass
class Card:
    index: int          # index into the input photo list
    row: int
    span: int           # 1 (vertical) or 2 (horizontal) cells
    photo_w: float      # photo size inside the white border
    photo_h: float
    tilt_deg: float = 0.0


@dataclass
class Grid:
    rows: list[list[Card]]
    col_w: float
    row_h: float
    gap: float
    pad_x: float        # space left at the sides/top/bottom so tilted cards stay inside
    pad_y: float

    @property
    def height(self) -> float:
        n = len(self.rows)
        return n * self.row_h + (n - 1) * self.gap + 2 * self.pad_y


def span_for(ar: float) -> int:
    return 2 if ar > 1.0 else 1


def cells_needed(ars: list[float]) -> int:
    return sum(span_for(a) for a in ars)


def assign_rows(ars: list[float], max_rows: int = MAX_ROWS) -> list[list[int]]:
    """Place photos (in input order) into rows of 4 cells, first row with room.
    First-fit always succeeds when the photos need ≤ max_rows × 4 cells."""
    rows: list[list[int]] = [[] for _ in range(max_rows)]
    free = [COLS] * max_rows
    for i, ar in enumerate(ars):
        need = span_for(ar)
        for r in range(max_rows):
            if free[r] >= need:
                rows[r].append(i)
                free[r] -= need
                break
        else:
            raise ValueError(
                f"Photos need {cells_needed(ars)} cells but this grid has {max_rows * COLS} "
                "(horizontal = 2 cells, vertical = 1)."
            )
    return [r for r in rows if r]


def _overflow(w: float, h: float, deg: float) -> tuple[float, float]:
    """How far a w×h card rotated by deg sticks out of its unrotated box, per side."""
    t = math.radians(abs(deg))
    return ((w * math.cos(t) + h * math.sin(t) - w) / 2,
            (h * math.cos(t) + w * math.sin(t) - h) / 2)


def build_grid(ars: list[float], box_w: float, max_h: float, *, border: float = 3.0,
               gap: float = 6.0, max_tilt: float = 5.0, max_grow: float = 0.10, seed: int = 0,
               max_rows: int = MAX_ROWS) -> Grid:
    rows_idx = assign_rows(ars, max_rows)
    rng = random.Random(seed)
    tilts = [round(rng.uniform(-max_tilt, max_tilt), 1) for _ in ars]
    grows = [1.0 + rng.uniform(0.0, max_grow) for _ in ars]
    n_rows = len(rows_idx)

    # Cell size depends on the padding needed for tilted cards, and vice versa: iterate.
    pad_x = pad_y = 0.0
    for _ in range(6):
        col_w = (box_w - 2 * pad_x - (COLS - 1) * gap) / COLS
        row_h = col_w / CELL_AR
        max_row_h = (max_h - 2 * pad_y - (n_rows - 1) * gap) / n_rows
        if row_h > max_row_h:
            row_h = max_row_h
        rows: list[list[Card]] = []
        ox = oy = 0.0
        for r, idx in enumerate(rows_idx):
            row = []
            for i in idx:
                span = span_for(ars[i])
                slot_w = span * col_w + (span - 1) * gap - 2 * border
                slot_h = row_h - 2 * border
                pw = min(slot_w, slot_h * ars[i]) * grows[i]
                ph = pw / ars[i]
                card = Card(i, r, span, pw, ph, tilts[i])
                row.append(card)
                dx, dy = _overflow(pw + 2 * border, ph + 2 * border, card.tilt_deg)
                # Only what sticks out beyond the slot itself needs padding.
                ox = max(ox, dx - (span * col_w + (span - 1) * gap - pw - 2 * border) / 2)
                oy = max(oy, dy - (row_h - ph - 2 * border) / 2)
            rows.append(row)
        new_px, new_py = max(0.0, ox), max(0.0, oy)
        if abs(new_px - pad_x) < 0.05 and abs(new_py - pad_y) < 0.05:
            break
        pad_x, pad_y = new_px, new_py
    return Grid(rows, col_w, row_h, gap, pad_x, pad_y)
