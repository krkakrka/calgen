"""spec §5.3: 4 columns × up to 2 rows, horizontal = 2 cells, vertical/square = 1, first-fit in input
order, whole photos (no crop), seeded tilt within ±max_tilt that never pushes a card outside the box."""
from __future__ import annotations

import math
import random

import pytest

from calgen.layout import assign_rows, build_grid, cells_needed, span_for

H, V, SQ = 1.5, 0.75, 1.0


@pytest.mark.parametrize("ar,span", [(4 / 3, 2), (1.0001, 2), (16 / 9, 2), (1.0, 1), (0.75, 1), (0.5, 1)])
def test_span_for(ar, span):
    assert span_for(ar) == span


def test_cells_needed():
    assert cells_needed([]) == 0
    assert cells_needed([H, H, V, SQ]) == 6


@pytest.mark.parametrize("ars", [[H] * 4, [V] * 8, [H, H, H, V, V], [H, H, V, V, V, V],
                                 [V, H, V, H, V, V], [SQ] * 8, [H, V, V, H, V, V]])
def test_spec_mixes_fit_two_rows(ars):
    rows = assign_rows(ars)
    assert 1 <= len(rows) <= 2
    flat = [i for r in rows for i in r]
    assert sorted(flat) == list(range(len(ars)))           # each photo exactly once
    for r in rows:
        assert sum(span_for(ars[i]) for i in r) <= 4       # row capacity


def test_first_fit_in_input_order():
    # H,H fill row 0; H goes to row 1; V,V fill row 1.
    assert assign_rows([H, H, H, V, V]) == [[0, 1], [2, 3, 4]]
    # V,H,V fit row 0 (4 cells); H, V go to row 1
    assert assign_rows([V, H, V, H, V]) == [[0, 1, 2], [3, 4]]
    # a later small photo still goes into the FIRST row with room
    assert assign_rows([H, V, H, V]) == [[0, 1, 3], [2]]


def test_single_row_when_it_fits():
    assert assign_rows([V, V, H]) == [[0, 1, 2]]
    assert assign_rows([H, H]) == [[0, 1]]


def test_empty_rows_dropped():
    assert assign_rows([V]) == [[0]]


@pytest.mark.parametrize("ars", [[H] * 5, [V] * 9, [H, H, H, H, V]])
def test_too_many_cells_raises(ars):
    with pytest.raises(ValueError):
        assign_rows(ars)


def test_more_rows_allowed_when_asked():
    rows = assign_rows([H] * 8, max_rows=4)
    assert len(rows) == 4
    with pytest.raises(ValueError):
        assign_rows([H] * 9, max_rows=4)


def _random_mix(rng, max_cells=8):
    ars, cells = [], 0
    while True:
        ar = rng.choice([H, V, SQ, 4 / 3, 3 / 4, 16 / 9, 9 / 16, 2.0])
        if cells + span_for(ar) > max_cells:
            break
        ars.append(ar)
        cells += span_for(ar)
        if rng.random() < 0.15:
            break
    return ars


def _check_grid(g, ars, box_w, max_h, border, max_tilt, max_grow, max_rows=2, tol=0.15):
    placed = [c.index for row in g.rows for c in row]
    assert sorted(placed) == list(range(len(ars)))
    assert 1 <= len(g.rows) <= max_rows
    for r, row in enumerate(g.rows):
        assert sum(c.span for c in row) <= 4
        for c in row:
            assert c.row == r
    # grid inside the box
    assert 4 * g.col_w + 3 * g.gap + 2 * g.pad_x <= box_w + tol
    assert g.height <= max_h + tol
    for row in g.rows:
        for c in row:
            ar = ars[c.index]
            assert c.span == span_for(ar)
            assert c.photo_w > 0 and c.photo_h > 0
            assert math.isclose(c.photo_w / c.photo_h, ar, rel_tol=1e-6)    # never cropped / distorted
            assert -max_tilt - 1e-9 <= c.tilt_deg <= max_tilt + 1e-9
            slot_w = c.span * g.col_w + (c.span - 1) * g.gap
            # unenlarged photo + border fits its slot; growth is at most max_grow
            assert c.photo_w + 2 * border <= slot_w * (1 + max_grow) + tol
            assert c.photo_h + 2 * border <= g.row_h * (1 + max_grow) + tol
            # tilted card (with border), centred in its slot, stays inside slot + padding
            t = math.radians(abs(c.tilt_deg))
            cw, ch = c.photo_w + 2 * border, c.photo_h + 2 * border
            rot_w = cw * math.cos(t) + ch * math.sin(t)
            rot_h = ch * math.cos(t) + cw * math.sin(t)
            assert (rot_w - slot_w) / 2 <= g.pad_x + tol
            assert (rot_h - g.row_h) / 2 <= g.pad_y + tol


@pytest.mark.parametrize("seed", range(40))
def test_build_grid_invariants_random(seed):
    rng = random.Random(seed)
    ars = _random_mix(rng)
    box_w, max_h = 392.0, rng.choice([150.0, 268.0, 300.0])
    max_tilt = rng.choice([0.0, 2.0, 5.0, 10.0])
    max_grow = rng.choice([0.0, 0.1])
    g = build_grid(ars, box_w, max_h, border=3.0, gap=6.0, max_tilt=max_tilt,
                   max_grow=max_grow, seed=seed)
    _check_grid(g, ars, box_w, max_h, 3.0, max_tilt, max_grow)


def test_build_grid_four_rows_for_cover():
    ars = [H, V, V, H, H, V, V, H, V, V, V]
    assert cells_needed(ars) <= 16
    g = build_grid(ars, 392.0, 260.0, seed=7, max_rows=4)
    _check_grid(g, ars, 392.0, 260.0, 3.0, 5.0, 0.10, max_rows=4)


def test_build_grid_is_deterministic_for_seed():
    ars = [H, V, V, H, V]
    a = build_grid(ars, 392.0, 268.0, seed=42)
    b = build_grid(ars, 392.0, 268.0, seed=42)
    assert a == b
    c = build_grid(ars, 392.0, 268.0, seed=43)
    assert [x.tilt_deg for r in a.rows for x in r] != [x.tilt_deg for r in c.rows for x in r]


def test_no_tilt_needs_no_padding():
    g = build_grid([H, V, V], 392.0, 268.0, max_tilt=0.0, max_grow=0.0, seed=1)
    assert all(c.tilt_deg == 0 for r in g.rows for c in r)
    assert g.pad_x == pytest.approx(0.0, abs=1e-9) and g.pad_y == pytest.approx(0.0, abs=1e-9)


def test_single_row_grid_is_shorter_than_two_rows():
    one = build_grid([H, H], 392.0, 268.0, max_tilt=0, max_grow=0, seed=0)
    two = build_grid([H, H, H], 392.0, 268.0, max_tilt=0, max_grow=0, seed=0)
    assert len(one.rows) == 1 and len(two.rows) == 2
    assert one.height < two.height


def test_build_grid_too_many_cells_raises():
    with pytest.raises(ValueError):
        build_grid([H] * 5, 392.0, 268.0)
