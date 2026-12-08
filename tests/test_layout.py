from __future__ import annotations

import pytest

from calgen.layout import CELL_AR, CELLS, COLS, assign_rows, build_grid, cells_needed, span_for

H, V, SQ = 4 / 3, 3 / 4, 1.0


@pytest.mark.parametrize(("ar", "span"), [(0.5, 1), (V, 1), (SQ, 1), (1.0001, 2), (H, 2), (3.0, 2)])
def test_span_for(ar, span):
    assert span_for(ar) == span


def test_cells_needed():
    assert cells_needed([]) == 0
    assert cells_needed([H, V, SQ, H]) == 6
    assert cells_needed([H] * 4) == CELLS == 8


@pytest.mark.parametrize(("ars", "rows"), [
    ([V], [[0]]),
    ([H, H], [[0, 1]]),
    ([H] * 4, [[0, 1], [2, 3]]),
    ([V] * 8, [[0, 1, 2, 3], [4, 5, 6, 7]]),
    ([V, H, V, H, V], [[0, 1, 2], [3, 4]]),        # first row with room, in input order
    ([V, V, V, H, V, H], [[0, 1, 2, 4], [3, 5]]),  # a later vertical back-fills row 0
])
def test_assign_rows_first_fit(ars, rows):
    assert assign_rows(ars) == rows


def test_assign_rows_drops_empty_rows_and_honours_max_rows():
    assert assign_rows([V], max_rows=4) == [[0]]
    assert assign_rows([H] * 7, max_rows=4) == [[0, 1], [2, 3], [4, 5], [6]]


def test_assign_rows_too_many_cells():
    with pytest.raises(ValueError, match=r"Photos need 9 cells but this grid has 8"):
        assign_rows([H] * 4 + [V])


def test_build_grid_no_tilt_width_bound():
    g = build_grid([V], 392, 268.52, max_tilt=0, max_grow=0)
    assert g.pad_x == g.pad_y == 0.0
    assert g.col_w == pytest.approx((392 - 3 * 6) / 4)
    assert g.row_h == pytest.approx(g.col_w / CELL_AR)
    (card,) = g.rows[0]
    assert (card.index, card.row, card.span, card.tilt_deg) == (0, 0, 1, 0.0)
    assert card.photo_w == pytest.approx(g.col_w - 6)          # slot minus 2 × 3 mm border
    assert card.photo_h == pytest.approx(card.photo_w / V)
    assert g.height == pytest.approx(g.row_h)


def test_build_grid_no_tilt_height_bound():
    g = build_grid([V] * 8, 392, 200, max_tilt=0, max_grow=0)
    assert len(g.rows) == 2
    assert g.col_w == pytest.approx(93.5)
    assert g.row_h == pytest.approx((200 - 6) / 2)  # capped by max_h, wider cells are not used
    assert g.height == pytest.approx(200)


def test_build_grid_pinned_snapshot():
    """Exact numbers for a typical month collage (seed fixed): guards the refactor."""
    g = build_grid([H, V, V, H, H], 392, 268.52, seed=4242)
    assert g.col_w == pytest.approx(89.31302194057938)
    assert g.row_h == pytest.approx(119.08402925410583)
    assert g.pad_x == pytest.approx(8.373956118841242)
    assert g.pad_y == pytest.approx(7.223348738717746)
    assert g.height == pytest.approx(258.61475598564715)
    got = [(c.index, c.row, c.span, round(c.photo_w, 4), round(c.photo_h, 4), c.tilt_deg)
           for row in g.rows for c in row]
    assert got == [
        (0, 0, 2, 153.5668, 115.1751, 3.6),
        (1, 0, 1, 87.4258, 116.5677, -0.8),
        (2, 0, 1, 90.092, 120.1226, -4.7),
        (3, 1, 2, 153.1517, 114.8638, -1.1),
        (4, 1, 2, 159.4303, 119.5727, -1.8),
    ]


@pytest.mark.parametrize("seed", range(5))
def test_build_grid_invariants(seed):
    ars = [H, V, SQ, V, H]
    box_w, max_h, max_tilt, max_grow = 392.0, 268.0, 5.0, 0.10
    g = build_grid(ars, box_w, max_h, max_tilt=max_tilt, max_grow=max_grow, seed=seed)
    cards = [c for row in g.rows for c in row]
    assert sorted(c.index for c in cards) == list(range(len(ars)))
    assert COLS * g.col_w + (COLS - 1) * g.gap + 2 * g.pad_x == pytest.approx(box_w)
    assert g.height <= max_h + 1e-6
    for c in cards:
        assert abs(c.tilt_deg) <= max_tilt
        assert c.photo_w / c.photo_h == pytest.approx(ars[c.index])
        slot_w = c.span * g.col_w + (c.span - 1) * g.gap - 6
        # the photo fits its slot, enlarged by at most max_grow
        assert c.photo_w <= slot_w * (1 + max_grow) + 1e-6
        assert c.photo_h <= (g.row_h - 6) * (1 + max_grow) + 1e-6
    # same seed, same grid
    assert build_grid(ars, box_w, max_h, max_tilt=max_tilt, max_grow=max_grow, seed=seed) == g


def test_build_grid_cover_rows():
    g = build_grid([H] * 6 + [V] * 4, 392, 500, max_rows=4, seed=1)
    assert [len(r) for r in g.rows] == [2, 2, 2, 4]
