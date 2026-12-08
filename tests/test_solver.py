from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from conftest import entry

from calgen.solver import (
    COVER,
    FALLBACK_PENALTY,
    PAGES,
    Photo,
    load_allocation,
    load_photos,
    priority_of,
    rule_points,
    solve,
)

TL = 20.0  # solver time limit for tests; these models solve in well under a second
W = {"month_match_bonus": 3.0, "adjacent_month_bonus": 1.0, "per_extra_person_bonus": 2.0,
     "solo_penalty": 3.0, "no_people_penalty": 5.0, "per_photo_bonus": 2.0,
     "high_priority_bonus": 5.0, "low_priority_penalty": 6.0, "quota_weight": 2.0}
KNOWN = {"aldona", "bronius", "murkis"}


@pytest.fixture
def small_cfg(write_config, config_data):
    """Same family, but 1..8 photos per month and 2..16 on the cover, so a pool of 14+ is enough."""
    config_data["calendar"]["photos_per_month"] = {"min": 1, "max": 8}
    config_data["calendar"]["cover_photos"] = {"min": 2, "max": 16}
    return write_config(config_data)


def pool(n_dated_per_month: int = 2, n_undated: int = 4, people=("aldona", "bronius")) -> dict:
    """Vertical photos of the couple: n per month taken in that month, plus some undated."""
    m = {}
    for month in range(1, 13):
        for k in range(n_dated_per_month):
            m[f"photos/pool/m{month:02d}_{k}.jpg"] = entry(month=month, people=list(people))
    for k in range(n_undated):
        m[f"photos/pool/undated_{k}.jpg"] = entry(people=list(people))
    return m


def check_rules(alloc, manifest, cfg) -> None:
    """Hard constraints of spec §4."""
    cal = cfg.cal
    used = [k for ks in alloc.pages.values() for k in ks]
    assert len(used) == len(set(used)), "a photo is used twice"
    assert set(alloc.pages) == set(PAGES)
    for p, keys in alloc.pages.items():
        lo, hi, cells = ((cal["cover_photos"]["min"], cal["cover_photos"]["max"], 16) if p == COVER
                         else (cal["photos_per_month"]["min"], cal["photos_per_month"]["max"], 8))
        assert lo <= len(keys) <= hi
        assert sum(2 if manifest[k]["width"] > manifest[k]["height"] else 1 for k in keys) <= cells
    on_cover = {u for k in alloc.pages[COVER] for u in manifest[k]["people"]}
    for p in cfg.people:
        if p.weight > 0:
            assert p.id in on_cover or p.id in alloc.fallbacks


# ---------------------------------------------------------------- scoring rules

@pytest.mark.parametrize(("e", "expected"), [
    ({}, 0),
    ({"priority": "high"}, 1),
    ({"priority": "HIGH"}, 1),
    ({"priority": "normal"}, 0),
    ({"priority": "low"}, -1),
    ({"priority": "bogus"}, 0),
    ({"favorite": True}, 1),
    ({"priority": "normal", "favorite": True}, 1),
    ({"priority": "low", "favorite": True}, -1),
    ({"priority": "high", "favorite": False}, 1),
])
def test_priority_of(e, expected):
    assert priority_of(e) == expected


def ph(month=None, people=(), priority=0, ar=0.75):
    return Photo("k", ar, month, list(people), priority, False)


@pytest.mark.parametrize(("month", "page", "points"), [
    (5, 5, 3.0), (5, 4, 1.0), (5, 6, 1.0), (5, 7, 0.0), (5, 11, 0.0),
    (12, 1, 1.0), (1, 12, 1.0),          # December and January are neighbours
    (1, 7, 0.0),
    (None, 3, 0.0),
    (5, COVER, 0.0),                      # the cover never gets month points
])
def test_rule_points_month(month, page, points):
    assert rule_points(ph(month=month), page, KNOWN, W)["month"] == points


@pytest.mark.parametrize(("people", "points"), [
    ([], -5.0),
    (["stranger"], -5.0),                 # only people from the config count
    (["aldona"], -3.0),
    (["aldona", "stranger"], -3.0),
    (["aldona", "bronius"], 2.0),
    (["aldona", "bronius", "murkis"], 4.0),  # a weight-0 pet still counts as a person here
])
def test_rule_points_people(people, points):
    assert rule_points(ph(people=people), 1, KNOWN, W)["people"] == points


def test_rule_points_priority_and_defaults():
    assert rule_points(ph(priority=1), 1, KNOWN, W)["priority"] == 5.0
    assert rule_points(ph(priority=-1), 1, KNOWN, W)["priority"] == -6.0
    assert rule_points(ph(priority=0), 1, KNOWN, W)["priority"] == 0.0
    # empty weights: built-in defaults; legacy favorite_bonus is the fallback for high_priority_bonus
    assert rule_points(ph(month=2, people=["aldona"], priority=1), 2, KNOWN, {}) == {
        "month": 3.0, "people": -3.0, "priority": 5.0, "per_photo": 2.0}
    assert rule_points(ph(priority=1), 1, KNOWN, {"favorite_bonus": 7.0})["priority"] == 7.0
    assert list(rule_points(ph(), 1, KNOWN, W)) == ["month", "people", "priority", "per_photo"]


def test_load_photos():
    manifest = {
        "a.jpg": entry(800, 600, month=4, people=["aldona"], priority="high", needs_review=True),
        "b.jpg": entry(600, 800, exclude=True),
        "c.jpg": {"width": 100, "height": 100},
    }
    photos = load_photos(manifest)
    assert [p.key for p in photos] == ["a.jpg", "c.jpg"]
    a, c = photos
    fields = ("ar", "month", "people", "priority", "needs_review", "span")
    assert [getattr(a, f) for f in fields] == [800 / 600, 4, ["aldona"], 1, True, 2]
    assert [getattr(c, f) for f in fields] == [1.0, None, [], 0, False, 1]


# ---------------------------------------------------------------- solve

def test_solve_month_match_and_rules(small_cfg):
    manifest = pool()
    alloc = solve(small_cfg, manifest, time_limit=TL)
    check_rules(alloc, manifest, small_cfg)
    assert alloc.fallbacks == []
    assert alloc.warnings == []
    # every photo scores > 0 and there is room, so all are used
    assert sorted(k for ks in alloc.pages.values() for k in ks) == sorted(manifest)
    for m in range(1, 13):
        assert {f"photos/pool/m{m:02d}_0.jpg", f"photos/pool/m{m:02d}_1.jpg"} <= set(alloc.pages[m])
    assert len(alloc.pages[COVER]) >= 2
    # scores are the rule points on the chosen page
    assert alloc.scores["photos/pool/m03_0.jpg"] == {"month": 3.0, "people": 2.0, "priority": 0.0,
                                                     "per_photo": 2.0}
    # targets: total appearances of weight>0 people, split by weight; the pet has none
    assert alloc.targets == {"aldona": pytest.approx(28.0), "bronius": pytest.approx(28.0)}


def test_solve_skips_low_priority_and_excluded(small_cfg):
    manifest = pool()
    manifest["photos/pool/low.jpg"] = entry(people=["aldona", "bronius"], priority="low")
    manifest["photos/pool/gone.jpg"] = entry(month=1, people=["aldona", "bronius"], exclude=True)
    manifest["photos/pool/high.jpg"] = entry(people=["aldona", "bronius"], priority="high")
    alloc = solve(small_cfg, manifest, time_limit=TL)
    used = {k for ks in alloc.pages.values() for k in ks}
    assert "photos/pool/low.jpg" not in used     # 2 − 6 + 2 < 0: only a fallback
    assert "photos/pool/gone.jpg" not in used
    assert "photos/pool/high.jpg" in used


def test_solve_respects_cells(small_cfg):
    """Horizontal photos take 2 cells: at most 4 per month page."""
    manifest = {f"photos/pool/h{m:02d}_{k}.jpg": entry(800, 600, month=m, people=["aldona", "bronius"])
                for m in range(1, 13) for k in range(6)}
    alloc = solve(small_cfg, manifest, time_limit=TL)
    check_rules(alloc, manifest, small_cfg)
    for m in range(1, 13):
        assert len(alloc.pages[m]) == 4
    assert len(alloc.pages[COVER]) == 8              # 16 cells on the cover


def test_solve_fallback_for_person_without_photos(small_cfg):
    manifest = pool(people=("aldona",))
    alloc = solve(small_cfg, manifest, time_limit=TL)
    check_rules(alloc, manifest, small_cfg)
    assert alloc.fallbacks == ["bronius"]            # the pet (weight 0) is never required on the cover
    assert FALLBACK_PENALTY == 50.0


def test_solve_brings_person_to_cover(small_cfg):
    manifest = pool()
    manifest["photos/pool/solo_murkis.jpg"] = entry(people=["murkis"])
    manifest["photos/pool/m06_0.jpg"]["people"] = ["bronius"]   # Bronius-only photo, month-matched
    for k in manifest:
        if k != "photos/pool/m06_0.jpg":
            manifest[k]["people"] = [u for u in manifest[k]["people"] if u != "bronius"]
    alloc = solve(small_cfg, manifest, time_limit=TL)
    check_rules(alloc, manifest, small_cfg)
    assert alloc.fallbacks == []
    assert "photos/pool/m06_0.jpg" in alloc.pages[COVER]


def test_solve_too_few_photos(small_cfg):
    manifest = {f"photos/pool/{i}.jpg": entry(people=["aldona"]) for i in range(13)}
    with pytest.raises(ValueError, match=r"Only 13 usable photos; at least 14 are needed "
                                         r"\(12 × 1 per month \+ 2 on the cover\)"):
        solve(small_cfg, manifest, time_limit=TL)


def test_solve_with_fixed_pages(small_cfg):
    manifest = pool()
    manifest["photos/pool/excluded_since.jpg"] = entry(people=["aldona"], exclude=True)
    fixed = {5: ["photos/pool/undated_0.jpg", "photos/pool/excluded_since.jpg"],
             COVER: ["photos/pool/m05_0.jpg", "photos/pool/m05_1.jpg"]}
    alloc = solve(small_cfg, manifest, time_limit=TL, fixed=fixed)
    check_rules(alloc, manifest, small_cfg)
    # kept pages hold exactly their photos, in pool order (excluded-since photos are appended last)
    assert alloc.pages[5] == ["photos/pool/undated_0.jpg", "photos/pool/excluded_since.jpg"]
    assert alloc.pages[COVER] == ["photos/pool/m05_0.jpg", "photos/pool/m05_1.jpg"]
    others = [k for p, ks in alloc.pages.items() if p not in fixed for k in ks]
    assert not set(others) & {k for ks in fixed.values() for k in ks}


def test_solve_fixed_infeasible(small_cfg):
    with pytest.raises(RuntimeError, match=r"Solver found no allocation: .*try without --redo"):
        solve(small_cfg, pool(), time_limit=TL, fixed={1: []})


# ---------------------------------------------------------------- load_allocation

def test_load_allocation(small_cfg, tmp_path: Path):
    manifest = pool()
    manifest["photos/pool/m01_1.jpg"]["exclude"] = True
    raw: dict[str, Any] = {str(p): [] for p in PAGES}
    raw["0"] = ["photos/pool/undated_0.jpg", "photos/pool/undated_1.jpg"]
    raw["1"] = ["photos/pool/m01_0.jpg", "photos/pool/m01_1.jpg", "photos/pool/deleted.jpg"]
    raw["2"] = ["photos/pool/m01_0.jpg"]  # NOTE: possible bug: a photo listed twice is not rejected
    raw.pop("12")
    raw["cover_fallbacks"] = ["bronius", "zigmas"]
    raw["seed"] = 7
    path = tmp_path / "v1_allocation.json"
    path.write_text(json.dumps(raw), encoding="utf-8")

    alloc = load_allocation(small_cfg, manifest, path)
    assert alloc.pages[0] == ["photos/pool/undated_0.jpg", "photos/pool/undated_1.jpg"]
    assert alloc.pages[1] == ["photos/pool/m01_0.jpg", "photos/pool/m01_1.jpg"]
    assert alloc.pages[2] == ["photos/pool/m01_0.jpg"]
    assert alloc.pages[12] == []
    assert alloc.fallbacks == ["bronius"]          # unknown ids are dropped
    assert alloc.warnings == [
        "m01_1.jpg: excluded since the earlier build, but kept (--from)",
        "deleted.jpg: file no longer in the pool → dropped from page 1",
    ]
    # the score of a photo listed twice is the one from its last page
    assert alloc.scores["photos/pool/m01_0.jpg"]["month"] == 1.0
    assert alloc.scores["photos/pool/undated_0.jpg"] == {"month": 0.0, "people": 2.0, "priority": 0.0,
                                                         "per_photo": 2.0}
    # 5 photo slots × 2 people = 10 appearances, split evenly
    assert alloc.targets == {"aldona": 5.0, "bronius": 5.0}
