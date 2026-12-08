"""spec §4: one MILP over cover + 12 months. Tests use small invented pools and short time limits."""
from __future__ import annotations

import json
from collections import Counter

import pytest

import helpers
from calgen.config import load_config
from calgen.layout import span_for
from calgen.solver import Photo, load_allocation, priority_of, rule_points, solve

TL = 20.0
W = helpers.WEIGHTS
KNOWN = {"mila", "tomas", "ruta", "pukis"}
VERT, HORIZ = (3000, 4000), (4000, 3000)


def _cfg(tmp_path, people=None, **cal):
    d = helpers.config_dict()
    if people is not None:
        d["people"] = people
        d["anniversaries"] = []
    d["calendar"].update(cal)
    return load_config(helpers.write_config(tmp_path / "cal", d))


def _check_alloc(alloc, manifest, cfg):
    cal = cfg.cal
    m_min, m_max = cal["photos_per_month"]["min"], cal["photos_per_month"]["max"]
    c_min, c_max = cal["cover_photos"]["min"], cal["cover_photos"]["max"]
    assert set(alloc.pages) == set(range(13))
    used = [k for ks in alloc.pages.values() for k in ks]
    assert len(used) == len(set(used)), "a photo is used twice"
    for k in used:
        assert k in manifest
    def cells(ks):
        return sum(span_for(manifest[k]["width"] / manifest[k]["height"]) for k in ks)
    for m in range(1, 13):
        assert m_min <= len(alloc.pages[m]) <= m_max
        assert cells(alloc.pages[m]) <= 8
    assert c_min <= len(alloc.pages[0]) <= c_max
    assert cells(alloc.pages[0]) <= 16
    assert set(alloc.scores) == set(used)
    return used


# ---------------------------------------------------------------- rule_points / priority_of

def _ph(month=None, people=(), priority=0, ar=0.75):
    return Photo(key="photos/pool/x.jpg", ar=ar, month=month, people=list(people),
                 priority=priority, needs_review=False)


def test_rule_points_month():
    assert rule_points(_ph(month=4), 4, KNOWN, W)["month"] == 3.0
    assert rule_points(_ph(month=4), 3, KNOWN, W)["month"] == 1.0
    assert rule_points(_ph(month=4), 5, KNOWN, W)["month"] == 1.0
    assert rule_points(_ph(month=4), 6, KNOWN, W)["month"] == 0.0
    assert rule_points(_ph(month=12), 1, KNOWN, W)["month"] == 1.0     # Dec↔Jan wraps
    assert rule_points(_ph(month=1), 12, KNOWN, W)["month"] == 1.0
    assert rule_points(_ph(month=4), 0, KNOWN, W)["month"] == 0.0      # never on the cover
    for p in range(13):
        assert rule_points(_ph(month=None), p, KNOWN, W)["month"] == 0.0


def test_rule_points_people():
    assert rule_points(_ph(people=[]), 1, KNOWN, W)["people"] == -5.0
    assert rule_points(_ph(people=["mila"]), 1, KNOWN, W)["people"] == -3.0
    assert rule_points(_ph(people=["mila", "tomas"]), 1, KNOWN, W)["people"] == 2.0
    assert rule_points(_ph(people=["mila", "tomas", "ruta"]), 1, KNOWN, W)["people"] == 4.0
    assert rule_points(_ph(people=["mila", "tomas", "ruta", "pukis"]), 1, KNOWN, W)["people"] == 6.0
    # an id that is not a family member does not count
    assert rule_points(_ph(people=["stranger"]), 1, KNOWN, W)["people"] == -5.0


def test_rule_points_priority_and_per_photo():
    assert rule_points(_ph(priority=1), 1, KNOWN, W)["priority"] == 5.0
    assert rule_points(_ph(priority=-1), 1, KNOWN, W)["priority"] == -6.0
    assert rule_points(_ph(priority=0), 1, KNOWN, W)["priority"] == 0.0
    assert rule_points(_ph(), 1, KNOWN, W)["per_photo"] == 2.0


def test_rule_points_follow_weights():
    w = dict(W, month_match_bonus=10.0, per_photo_bonus=0.5, solo_penalty=1.0)
    pts = rule_points(_ph(month=2, people=["mila"]), 2, KNOWN, w)
    assert pts["month"] == 10.0 and pts["per_photo"] == 0.5 and pts["people"] == -1.0


def test_rule_points_total_example():
    # 2 family members, month match, high priority: 3 + 2 + 5 + 2
    pts = rule_points(_ph(month=9, people=["mila", "tomas"], priority=1), 9, KNOWN, W)
    assert sum(pts.values()) == 12.0


@pytest.mark.parametrize("e,p", [({}, 0), ({"priority": "high"}, 1), ({"priority": "low"}, -1),
                                 ({"priority": "normal"}, 0), ({"priority": "HIGH"}, 1),
                                 ({"favorite": True}, 1), ({"priority": "normal", "favorite": False}, 0)])
def test_priority_of(e, p):
    assert priority_of(e) == p


# ---------------------------------------------------------------- solve

def _group_pool(n, size=VERT, people=("mila", "tomas", "ruta"), prefix="g", **kw):
    return {f"photos/pool/{prefix}{i:03d}.jpg": helpers.entry(*size, people=people, **kw) for i in range(n)}


def test_solve_basic_invariants(tmp_path):
    cfg = _cfg(tmp_path)
    man = {}
    for i in range(60):
        size = HORIZ if i % 3 == 0 else VERT
        ppl = [["mila", "tomas"], ["ruta"], ["mila", "ruta", "tomas"], ["tomas"], []][i % 5]
        man[f"photos/pool/p{i:03d}.jpg"] = helpers.entry(*size, month=(i % 12) + 1 if i % 4 else None,
                                                          people=ppl)
    alloc = solve(cfg, man, time_limit=TL)
    used = _check_alloc(alloc, man, cfg)
    assert alloc.fallbacks == []
    for u in ("mila", "tomas", "ruta"):
        assert any(u in man[k]["people"] for k in alloc.pages[0]), f"{u} not on cover"
    for k in used:
        page = next(p for p, ks in alloc.pages.items() if k in ks)
        ph = Photo(key=k, ar=man[k]["width"] / man[k]["height"], month=man[k]["taken_month"],
                   people=man[k]["people"], priority=0, needs_review=False)
        assert alloc.scores[k] == pytest.approx(rule_points(ph, page, KNOWN, cfg.raw["solver_weights"]))


def test_solve_is_deterministic(tmp_path):
    cfg = _cfg(tmp_path)
    man = _group_pool(30) | _group_pool(30, people=("mila",), prefix="s", month=5)
    a = solve(cfg, man, time_limit=TL)
    b = solve(cfg, man, time_limit=TL)
    assert {p: sorted(k) for p, k in a.pages.items()} == {p: sorted(k) for p, k in b.pages.items()}


def test_excluded_photos_never_used(tmp_path):
    cfg = _cfg(tmp_path)
    man = _group_pool(56, people=("mila", "tomas", "ruta"))
    # excluded photos would be the best ones by far
    man |= _group_pool(20, prefix="x", priority="high", exclude=True)
    alloc = solve(cfg, man, time_limit=TL)
    used = _check_alloc(alloc, man, cfg)
    assert not any(man[k]["exclude"] for k in used)
    assert len(used) == 56


def test_too_few_usable_photos_raises(tmp_path):
    cfg = _cfg(tmp_path)
    need = 12 * 4 + 8
    man = _group_pool(need - 1) | _group_pool(10, prefix="x", exclude=True)
    with pytest.raises(ValueError):
        solve(cfg, man, time_limit=TL)


def test_minimum_pool_is_enough(tmp_path):
    cfg = _cfg(tmp_path)
    man = _group_pool(56)
    alloc = solve(cfg, man, time_limit=TL)
    assert len(_check_alloc(alloc, man, cfg)) == 56


def test_month_matching_photos_go_to_their_month(tmp_path):
    cfg = _cfg(tmp_path)
    man = {}
    for m in range(1, 13):
        for j in range(5):
            man[f"photos/pool/m{m:02d}_{j}.jpg"] = helpers.entry(*VERT, month=m, people=("mila", "tomas", "ruta"))
    man |= _group_pool(20, prefix="u")         # undated, same people
    alloc = solve(cfg, man, time_limit=TL)
    _check_alloc(alloc, man, cfg)
    for k, e in man.items():
        if e["taken_month"]:
            assert k in alloc.pages[e["taken_month"]], f"{k} not on its month page"
    for m in range(1, 13):
        for k in alloc.pages[m]:
            assert man[k]["taken_month"] in (None, m)


def test_month_preference_beats_wrong_month(tmp_path):
    # Exactly enough photos: each month has 4 matching + 4 from 6 months away available.
    cfg = _cfg(tmp_path, photos_per_month={"min": 4, "max": 4}, cover_photos={"min": 8, "max": 8})
    man = {}
    for m in range(1, 13):
        for j in range(6):
            man[f"photos/pool/m{m:02d}_{j}.jpg"] = helpers.entry(*VERT, month=m, people=("mila", "tomas", "ruta"))
    alloc = solve(cfg, man, time_limit=TL)
    _check_alloc(alloc, man, cfg)
    for m in range(1, 13):
        assert all(man[k]["taken_month"] == m for k in alloc.pages[m])


def test_high_priority_preferred_low_avoided(tmp_path):
    cfg = _cfg(tmp_path)
    # all horizontal: capacity = 12*4 + 8 = 56 photos
    man = _group_pool(60, size=HORIZ)
    man |= _group_pool(5, size=HORIZ, prefix="hi", priority="high")
    man |= _group_pool(5, size=HORIZ, prefix="lo", priority="low")
    alloc = solve(cfg, man, time_limit=TL)
    used = set(_check_alloc(alloc, man, cfg))
    assert len(used) == 56
    assert all(k in used for k in man if k.startswith("photos/pool/hi"))
    assert not any(k.startswith("photos/pool/lo") for k in used)


def test_low_priority_used_as_fallback_when_needed(tmp_path):
    cfg = _cfg(tmp_path)
    man = _group_pool(50) | _group_pool(6, prefix="lo", priority="low")
    alloc = solve(cfg, man, time_limit=TL)
    assert len(_check_alloc(alloc, man, cfg)) == 56


def test_favorite_counts_as_high(tmp_path):
    cfg = _cfg(tmp_path)
    man = _group_pool(60, size=HORIZ)
    for i in range(5):
        e = helpers.entry(*HORIZ, people=("mila", "tomas", "ruta"))
        del e["priority"]
        e["favorite"] = True
        man[f"photos/pool/fav{i}.jpg"] = e
    used = set(_check_alloc(solve(cfg, man, time_limit=TL), man, cfg))
    assert all(f"photos/pool/fav{i}.jpg" in used for i in range(5))


def test_group_photos_preferred_over_solo_and_empty(tmp_path):
    cfg = _cfg(tmp_path)
    man = (_group_pool(56, size=HORIZ, people=("mila", "tomas")) | _group_pool(56, size=HORIZ, people=("ruta",), prefix="s")
           | _group_pool(30, size=HORIZ, people=(), prefix="n"))
    # ruta needs cover presence, so a few solo ruta photos may be used; nobody-photos never
    used = _check_alloc(solve(cfg, man, time_limit=TL), man, cfg)
    assert not any(k.startswith("photos/pool/n") for k in used)


def test_people_spread_by_weight(tmp_path):
    people = [{"id": "mila", "name": "Mila", "birthday": "03-07", "weight": 1.0},
              {"id": "tomas", "name": "Tomas", "birthday": "07-21", "weight": 1.0},
              {"id": "ruta", "name": "Ruta", "birthday": "11-02", "weight": 2.0}]
    cfg = _cfg(tmp_path, people=people)
    man = {}
    for u in ("mila", "tomas", "ruta"):
        man |= _group_pool(30, people=(u,), prefix=u)
    alloc = solve(cfg, man, time_limit=TL)
    used = _check_alloc(alloc, man, cfg)
    c = Counter(u for k in used for u in man[k]["people"])
    total = sum(c.values())
    for p in people:
        target = total * p["weight"] / 4.0
        assert abs(c[p["id"]] - target) <= 2, (c, total)
        assert alloc.targets[p["id"]] == pytest.approx(target)
    assert sum(alloc.targets.values()) == pytest.approx(total)


def test_cover_has_every_weighted_person(tmp_path):
    cfg = _cfg(tmp_path)
    man = (_group_pool(50, people=("mila", "tomas")) | _group_pool(5, people=("ruta",), prefix="r")
           | _group_pool(5, people=(), prefix="n"))
    alloc = solve(cfg, man, time_limit=TL)
    _check_alloc(alloc, man, cfg)
    on_cover = {u for k in alloc.pages[0] for u in man[k]["people"]}
    assert {"mila", "tomas", "ruta"} <= on_cover
    assert alloc.fallbacks == []
    assert "pukis" not in alloc.targets            # weight 0: no target share


def test_person_without_photos_gets_cover_fallback(tmp_path):
    cfg = _cfg(tmp_path)
    man = _group_pool(60, people=("mila", "tomas"))
    alloc = solve(cfg, man, time_limit=TL)
    _check_alloc(alloc, man, cfg)
    assert alloc.fallbacks == ["ruta"]             # pukis has weight 0: no cover requirement


def test_fixed_pages_kept_exactly(tmp_path):
    cfg = _cfg(tmp_path)
    man = {}
    for m in range(1, 13):
        for j in range(5):
            man[f"photos/pool/m{m:02d}_{j}.jpg"] = helpers.entry(*VERT, month=m, people=("mila", "tomas", "ruta"))
    man |= _group_pool(20, prefix="u")
    # pin month 5 to photos from other months (the solver would never choose these itself)
    pinned = [f"photos/pool/m11_{j}.jpg" for j in range(4)]
    alloc = solve(cfg, man, time_limit=TL, fixed={5: pinned})
    _check_alloc(alloc, man, cfg)
    assert sorted(alloc.pages[5]) == sorted(pinned)
    for p, ks in alloc.pages.items():
        if p != 5:
            assert not set(ks) & set(pinned)


def test_fixed_excluded_photo_is_kept(tmp_path):
    cfg = _cfg(tmp_path)
    man = _group_pool(60)
    man["photos/pool/g000.jpg"]["exclude"] = True
    pinned = [f"photos/pool/g00{j}.jpg" for j in range(4)]
    alloc = solve(cfg, man, time_limit=TL, fixed={2: pinned})
    assert sorted(alloc.pages[2]) == sorted(pinned)
    others = [k for p, ks in alloc.pages.items() if p != 2 for k in ks]
    assert not any(man[k]["exclude"] for k in others)


def test_fixed_round_trip_whole_allocation(tmp_path):
    cfg = _cfg(tmp_path)
    man = _group_pool(40) | _group_pool(30, people=("mila",), prefix="s", month=3)
    a = solve(cfg, man, time_limit=TL)
    keep = {p: ks for p, ks in a.pages.items() if p != 7}
    b = solve(cfg, man, time_limit=TL, fixed=keep)
    _check_alloc(b, man, cfg)
    for p, ks in keep.items():
        assert sorted(b.pages[p]) == sorted(ks)


# ---------------------------------------------------------------- load_allocation

def _write_alloc(path, pages, fallbacks=(), seed=42):
    data = {str(p): ks for p, ks in pages.items()} | {"cover_fallbacks": list(fallbacks), "seed": seed}
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_load_allocation_round_trip(tmp_path):
    cfg = _cfg(tmp_path)
    man = _group_pool(40) | _group_pool(30, people=("mila",), prefix="s", month=3)
    a = solve(cfg, man, time_limit=TL)
    path = _write_alloc(tmp_path / "v1_allocation.json", a.pages, a.fallbacks)
    b = load_allocation(cfg, man, path)
    assert b.pages == a.pages
    assert b.fallbacks == a.fallbacks
    assert b.warnings == []
    for k, pts in a.scores.items():
        assert b.scores[k] == pytest.approx(pts)
    for u, t in a.targets.items():
        assert b.targets[u] == pytest.approx(t)


def test_load_allocation_drops_missing_keeps_excluded(tmp_path):
    cfg = _cfg(tmp_path)
    man = _group_pool(10)
    pages = {p: [] for p in range(13)}
    pages[1] = ["photos/pool/g000.jpg", "photos/pool/gone.jpg"]
    pages[0] = ["photos/pool/g001.jpg"]
    man["photos/pool/g001.jpg"]["exclude"] = True
    alloc = load_allocation(cfg, man, _write_alloc(tmp_path / "a.json", pages, ["ruta", "ghost"]))
    assert alloc.pages[1] == ["photos/pool/g000.jpg"]
    assert alloc.pages[0] == ["photos/pool/g001.jpg"]
    assert len(alloc.warnings) == 2
    assert any("gone.jpg" in w for w in alloc.warnings)
    assert any("g001.jpg" in w for w in alloc.warnings)
    assert alloc.fallbacks == ["ruta"]             # unknown ids dropped
