"""`build` with the renderer replaced by fakes: allocation, warnings, allocation file and report."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import entry

from calgen import build as build_mod
from calgen.build import _order, _report, build, find_allocation, report_path
from calgen.renderer import RenderResult
from calgen.solver import Allocation


@pytest.fixture
def small_cfg(write_config, config_data):
    config_data["calendar"]["photos_per_month"] = {"min": 1, "max": 8}
    config_data["calendar"]["cover_photos"] = {"min": 2, "max": 16}
    return write_config(config_data)


@pytest.fixture
def fake_render(monkeypatch):
    """Replace page rendering and PDF writing; record what each page got."""
    calls: dict = {"cover": None, "months": {}, "pdf": None}

    def cover_page(cfg, photos, fallback_ids, work):
        calls["cover"] = ([p.name for p in photos], list(fallback_ids))
        return RenderResult("<cover>", ["cover warning"])

    def month_page(cfg, month, photos, work):
        calls["months"][month] = [p.name for p in photos]
        return RenderResult(f"<m{month}>")

    def write_pdf(cfg, pages, work, out_pdf):
        calls["pdf"] = (len(pages), work)
        out_pdf.write_bytes(b"%PDF-fake")
        return work / "x.html"

    monkeypatch.setattr(build_mod, "cover_page", cover_page)
    monkeypatch.setattr(build_mod, "month_page", month_page)
    monkeypatch.setattr(build_mod, "write_pdf", write_pdf)
    return calls


def write_pool(cfg, manifest: dict, missing: tuple[str, ...] = ()) -> None:
    for k in manifest:
        if k not in missing:
            (cfg.root / k).parent.mkdir(parents=True, exist_ok=True)
            (cfg.root / k).write_bytes(b"")
    (cfg.root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def couple_pool() -> dict:
    m = {f"photos/pool/m{mo:02d}_{k}.jpg": entry(month=mo, people=["aldona", "bronius"])
         for mo in range(1, 13) for k in range(2)}
    m |= {f"photos/pool/u{k}.jpg": entry(people=["aldona", "bronius"]) for k in range(4)}
    return m


def test_report_path():
    assert report_path(Path("/x/out/v2.pdf")) == Path("/x/out/v2_report.txt")


def test_allocation_file(tmp_path, monkeypatch):
    root = tmp_path / "root"
    (root / "output").mkdir(parents=True)
    in_output = root / "output" / "v4_allocation.json"
    in_output.write_text("{}")
    elsewhere = tmp_path / "else"
    elsewhere.mkdir()
    (elsewhere / "v5_allocation.json").write_text("{}")
    (elsewhere / "custom.json").write_text("{}")
    monkeypatch.chdir(tmp_path)
    assert find_allocation(root, "v4") == in_output.resolve()
    assert find_allocation(root, "v4.pdf") == in_output.resolve()
    assert find_allocation(root, "v4_allocation.json") == in_output.resolve()
    v5 = (elsewhere / "v5_allocation.json").resolve()
    assert find_allocation(root, str(elsewhere / "v5.pdf")) == v5
    assert find_allocation(root, "else/custom.json") == (elsewhere / "custom.json").resolve()
    assert find_allocation(root, "v6") is None


def test_order_chronological_undated_last():
    manifest = {"b": {"taken_date": "2026-05-01"}, "a": {"taken_date": None}, "c": {},
                "d": {"taken_date": "2026-01-31"}, "e": {"taken_date": "2026-05-01"}}
    assert _order(["a", "b", "c", "d", "e"], manifest) == ["d", "b", "e", "a", "c"]


def test_build_missing_manifest(small_cfg, tmp_path):
    with pytest.raises(FileNotFoundError, match="run `calgen scan` first"):
        build(small_cfg, tmp_path / "out.pdf")


def test_build_fresh(small_cfg, fake_render):
    manifest = couple_pool()
    manifest["photos/pool/gone_from_disk.jpg"] = entry(month=1, people=["aldona", "bronius"])
    write_pool(small_cfg, manifest, missing=("photos/pool/gone_from_disk.jpg",))
    out = small_cfg.root / "output" / "v1.pdf"
    stale = small_cfg.root / "output" / ".work" / "v1" / "stale.jpg"
    stale.parent.mkdir(parents=True)
    stale.write_text("old")

    pdf, warnings = build(small_cfg, out)

    assert pdf == out and out.read_bytes() == b"%PDF-fake"
    assert not stale.exists()                       # the work folder is recreated
    assert fake_render["pdf"] == (13, small_cfg.root / "output" / ".work" / "v1")
    assert warnings == ["cover warning"]
    assert set(fake_render["months"]) == set(range(1, 13))
    for m in range(1, 13):
        assert {f"m{m:02d}_0.jpg", f"m{m:02d}_1.jpg"} <= set(fake_render["months"][m])
    used = fake_render["cover"][0] + [n for ns in fake_render["months"].values() for n in ns]
    assert "gone_from_disk.jpg" not in used
    assert fake_render["cover"][1] == []

    alloc = json.loads((out.parent / "v1_allocation.json").read_text(encoding="utf-8"))
    assert list(alloc) == [str(p) for p in range(13)] + ["cover_fallbacks", "seed"]
    assert alloc["seed"] == 42 and alloc["cover_fallbacks"] == []
    assert sorted(k for p in range(13) for k in alloc[str(p)]) == sorted(couple_pool())

    report = report_path(out).read_text(encoding="utf-8")
    assert report.startswith("Calendar 2027 — allocation report\n\nPDF size: 0.0 MB\n"
                             "Photos used: 28 of 28 usable (0 unused, 0 excluded)\n")
    assert "MONTH MATCH: 24 of " in report


def test_build_warnings_few_photos_and_fallback(small_cfg, fake_render):
    manifest = {f"photos/pool/p{i:02d}.jpg": entry(people=["aldona"]) for i in range(16)}
    manifest["photos/pool/x.jpg"] = entry(people=["bronius"], exclude=True)
    write_pool(small_cfg, manifest)
    _, warnings = build(small_cfg, small_cfg.root / "output" / "w.pdf")
    assert warnings == [
        "Bronius: only 0 photo(s) in the pool — not tagged in any photo; using what there is",
        "Bronius: not in any cover photo → portrait shown on the cover instead",
        "cover warning",
    ]
    assert fake_render["cover"][1] == ["bronius"]


def test_build_reuse_without_solving(small_cfg, fake_render, monkeypatch):
    manifest = couple_pool()
    manifest["photos/pool/m03_0.jpg"]["taken_date"] = "2026-03-20"
    manifest["photos/pool/m03_1.jpg"]["taken_date"] = "2026-03-02"
    write_pool(small_cfg, manifest)
    prev = {str(p): [] for p in range(13)}
    prev["0"] = ["photos/pool/u0.jpg", "photos/pool/u1.jpg"]
    prev["3"] = ["photos/pool/u2.jpg", "photos/pool/m03_0.jpg", "photos/pool/m03_1.jpg"]
    prev |= {"cover_fallbacks": [], "seed": 7}
    path = small_cfg.root / "output" / "v1_allocation.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(prev), encoding="utf-8")
    monkeypatch.setattr(build_mod, "solve", lambda *a, **k: pytest.fail("must not solve"))

    build(small_cfg, small_cfg.root / "output" / "v2.pdf", reuse=path)

    assert fake_render["cover"] == (["u0.jpg", "u1.jpg"], [])
    assert fake_render["months"][3] == ["m03_1.jpg", "m03_0.jpg", "u2.jpg"]  # by date, undated last
    assert fake_render["months"][4] == []
    # build() records cfg.seed; copying the earlier build's seed into cfg is cli.cmd_build's job
    assert json.loads((small_cfg.root / "output" / "v2_allocation.json").read_text())["seed"] == 42


def test_build_reuse_with_redo(small_cfg, fake_render):
    manifest = couple_pool()
    write_pool(small_cfg, manifest)
    prev = {str(p): [f"photos/pool/m{p:02d}_0.jpg", f"photos/pool/m{p:02d}_1.jpg"] for p in range(1, 13)}
    prev["0"] = ["photos/pool/u0.jpg", "photos/pool/u1.jpg"]
    prev["5"] = prev["5"] + ["photos/pool/deleted5.jpg"]
    prev["6"] = prev["6"] + ["photos/pool/deleted6.jpg"]
    path = small_cfg.root / "prev_allocation.json"
    path.write_text(json.dumps(prev | {"cover_fallbacks": []}), encoding="utf-8")

    _, warnings = build(small_cfg, small_cfg.root / "output" / "v3.pdf", reuse=path, redo=[5, 0])

    # the "dropped" warning of a redone page is removed, the one of a kept page stays
    assert warnings == ["deleted6.jpg: file no longer in the pool → dropped from page 6", "cover warning"]
    for m in range(1, 13):
        if m != 5:
            assert fake_render["months"][m] == [f"m{m:02d}_0.jpg", f"m{m:02d}_1.jpg"]
    # the redone pages are picked from what the kept pages leave free (their own photos are free again)
    redone = set(fake_render["cover"][0]) | set(fake_render["months"][5])
    assert redone <= {"u0.jpg", "u1.jpg", "u2.jpg", "u3.jpg", "m05_0.jpg", "m05_1.jpg"}
    assert len(fake_render["cover"][0]) >= 2 and len(fake_render["months"][5]) >= 1


def test_build_redo_warns_kept_for_excluded_photo_it_drops(small_cfg, fake_render):
    manifest = couple_pool()
    manifest["photos/pool/m05_1.jpg"]["exclude"] = True
    write_pool(small_cfg, manifest)
    prev = {str(p): [f"photos/pool/m{p:02d}_0.jpg", f"photos/pool/m{p:02d}_1.jpg"] for p in range(1, 13)}
    prev["0"] = ["photos/pool/u0.jpg", "photos/pool/u1.jpg"]
    path = small_cfg.root / "prev_allocation.json"
    path.write_text(json.dumps(prev), encoding="utf-8")
    _, warnings = build(small_cfg, small_cfg.root / "output" / "v4.pdf", reuse=path, redo=[5])
    # NOTE: possible bug: page 5 is re-solved, so the excluded photo is no longer used,
    # yet the warning from load_allocation still says it is kept.
    assert "m05_1.jpg: excluded since the earlier build, but kept (--from)" in warnings
    assert "m05_1.jpg" not in fake_render["months"][5]


def test_report_text(small_cfg, tmp_path):
    manifest = {
        "photos/pool/a.jpg": entry(month=1, people=["aldona", "bronius"], needs_review=True),
        "photos/pool/b.jpg": entry(month=3, people=["aldona"], priority="high"),
        "photos/pool/c.jpg": entry(people=["murkis", "zigmas"]),
        "photos/pool/d.jpg": entry(month=2, people=[]),
        "photos/pool/e.jpg": entry(people=["bronius"], exclude=True),
    }
    pages = {p: [] for p in range(13)}
    pages[0] = ["photos/pool/a.jpg"]
    pages[3] = ["photos/pool/b.jpg", "photos/pool/c.jpg"]
    scores = {
        "photos/pool/a.jpg": {"month": 0.0, "people": 2.0, "priority": 0.0, "per_photo": 2.0},
        "photos/pool/b.jpg": {"month": 3.0, "people": -3.0, "priority": 5.0, "per_photo": 2.0},
        "photos/pool/c.jpg": {"month": 0.0, "people": -3.0, "priority": 0.0, "per_photo": 2.0},
    }
    alloc = Allocation(pages, ["bronius"], scores, {"aldona": 1.5, "bronius": 1.5})
    path = tmp_path / "r.txt"
    _report(small_cfg, manifest, alloc, ["first warning", "second"], 12.345, path)
    assert path.read_text(encoding="utf-8") == """\
Calendar 2027 — allocation report

PDF size: 12.3 MB
Photos used: 3 of 4 usable (1 unused, 1 excluded)

WARNINGS
  - first warning
  - second

APPEARANCES PER PERSON (months / cover / total vs target)
  Aldona         1 /  1 /   2  target   1.5
  Bronius        0 /  1 /   1  target   1.5 + portrait on cover
  Murkis         1 /  0 /   1  target   — (weight 0)

MONTH MATCH: 1 of 2 month photos were taken in that month (1 have a date at all)

Used photos still flagged needs_review: 1

PAGES (photo: points per rule)
  Cover:
    a.jpg                                    [Aldona, Bronius]  people=+2 per_photo=+2  = +4
  Month 01:
  Month 02:
  Month 03:
    b.jpg                                    [Aldona]  month=+3 people=-3 priority=+5 per_photo=+2  = +7
    c.jpg                                    [Murkis, zigmas]  people=-3 per_photo=+2  = -1
  Month 04:
  Month 05:
  Month 06:
  Month 07:
  Month 08:
  Month 09:
  Month 10:
  Month 11:
  Month 12:
"""
