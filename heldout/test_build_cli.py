"""spec §5.5 report, README CLI table. Everything here runs without the face model or Chromium,
except tests marked slow (full PDF builds through headless Chromium)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import helpers
from _private import report_writer
from calgen.build import report_path
from calgen.cli import main
from calgen.config import load_config
from calgen.solver import solve

SUBCOMMANDS = ["page", "scan", "build", "dates", "tag", "themes", "priority"]


# ---------------------------------------------------------------- report

def test_report_path_next_to_pdf(tmp_path):
    assert report_path(tmp_path / "output" / "v2.pdf") == tmp_path / "output" / "v2_report.txt"
    assert report_path(Path("output/calendar_2027_A2_print.pdf")) == Path("output/calendar_2027_A2_print_report.txt")


def _small_manifest():
    man = {}
    for i in range(60):
        ppl = [["mila", "tomas"], ["ruta"], ["mila", "tomas", "ruta"]][i % 3]
        man[f"photos/pool/p{i:03d}.jpg"] = helpers.entry(3000, 4000, month=(i % 12) + 1 if i % 2 else None,
                                                          people=ppl, needs_review=(i < 3))
    man["photos/pool/excl.jpg"] = helpers.entry(exclude=True)
    return man


def test_report_contents(cfg, tmp_path):
    man = _small_manifest()
    alloc = solve(cfg, man, time_limit=20)
    path = tmp_path / "out_report.txt"
    report_writer()(cfg, man, alloc, ["something odd happened"], 12.34, path)
    text = path.read_text(encoding="utf-8")
    used = {k for ks in alloc.pages.values() for k in ks}
    usable = 60
    # PDF size and photo counts
    assert re.search(r"(?<![\d.])12\.3(?![\d])", text)
    assert re.search(rf"(?<![\d.]){len(used)}(?![\d.])", text)
    assert re.search(rf"\b{usable - len(used)}\b\s+unused", text)
    # warnings
    assert "something odd happened" in text
    # appearances per person with a target
    for name in ("Mila", "Tomas", "Ruta", "Pukis"):
        assert name in text
    lines = text.splitlines()
    for u, name in (("mila", "Mila"), ("tomas", "Tomas"), ("ruta", "Ruta")):
        row = [l for l in lines if l.strip().startswith(name + " ")]
        assert len(row) == 1, row                        # one appearances row per person
        assert re.search(rf"(?<![\d.]){alloc.targets[u]:.1f}(?![\d])", row[0]), row[0]
    # month-match hit rate
    hits = sum(1 for m in range(1, 13) for k in alloc.pages[m] if man[k]["taken_month"] == m)
    month_total = sum(len(alloc.pages[m]) for m in range(1, 13))
    assert re.search(rf"\b{hits}\b of \b{month_total}\b", text)
    # needs_review still flagged among used photos
    flagged = sum(1 for k in used if man[k]["needs_review"])
    assert re.search(rf"needs_review\D*{flagged}\b", text)
    # every chosen photo is listed with its rule points
    for k in used:
        assert Path(k).name in text
    assert "per_photo=+2" in text


# ---------------------------------------------------------------- CLI parser

def test_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--help"])
    assert e.value.code == 0
    out = capsys.readouterr().out
    for s in SUBCOMMANDS:
        assert s in out


@pytest.mark.parametrize("sub", SUBCOMMANDS)
def test_subcommand_help(sub):
    with pytest.raises(SystemExit) as e:
        main([sub, "--help"])
    assert e.value.code == 0


def test_no_subcommand_is_error():
    with pytest.raises(SystemExit) as e:
        main([])
    assert e.value.code != 0


def test_priority_rejects_unknown_level(cfg_path):
    with pytest.raises(SystemExit) as e:
        main(["priority", "--config", str(cfg_path), "urgent", "x.jpg"])
    assert e.value.code != 0


# ---------------------------------------------------------------- CLI commands without Chromium

def test_dates_command(cfg_path, capsys):
    assert main(["dates", "--config", str(cfg_path)]) == 0
    out = cfg_path.parent / "output" / "dates_2027.txt"
    text = out.read_text(encoding="utf-8")
    for m in ("SAUSIS", "BALANDIS", "GRUODIS"):
        assert m in text
    assert "Pr" in text and "Sk" in text
    assert "Kūčios" in text and "Naujieji metai" in text
    assert "Mila" in text and "Mila ir Tomas" in text
    assert any(l.startswith("SAUSIS") for l in _output_lines(capsys.readouterr().out, cfg_path.parent))


def test_priority_command(cfg_path):
    root = cfg_path.parent
    man = {"photos/pool/IMG_1.JPG": helpers.entry(), "photos/pool/sub/IMG_2.jpg": helpers.entry(),
           "photos/pool/old.jpg": helpers.entry() | {"favorite": True}}
    helpers.save_manifest(root, man)
    assert main(["priority", "--config", str(cfg_path), "high", "img_1.jpg", "IMG_2.jpg"]) == 0
    assert main(["priority", "--config", str(cfg_path), "low", "old.jpg"]) == 0
    m = helpers.load_json(root / "manifest.json")
    assert m["photos/pool/IMG_1.JPG"]["priority"] == "high"
    assert m["photos/pool/sub/IMG_2.jpg"]["priority"] == "high"
    assert m["photos/pool/old.jpg"]["priority"] == "low"
    from calgen.solver import priority_of
    assert priority_of(m["photos/pool/old.jpg"]) == -1      # explicit low wins over old favorite


def test_priority_unknown_file_nonzero(cfg_path):
    helpers.save_manifest(cfg_path.parent, {"photos/pool/a.jpg": helpers.entry()})
    assert main(["priority", "--config", str(cfg_path), "high", "nope.jpg"]) != 0


def test_scan_command_with_fake_engine(cfg_path, no_face_model):
    root = cfg_path.parent
    for i in range(3):
        helpers.make_photo(root / f"photos/pool/IMG_2025010{i + 1}_120000.jpg", seed=i)
    assert main(["scan", "--config", str(cfg_path)]) == 0
    man = helpers.load_json(root / "manifest.json")
    assert len(man) == 3
    assert (root / "needs_tagging.txt").exists()
    assert {e["taken_month"] for e in man.values()} == {1}


def test_tag_command(cfg_path, monkeypatch):
    root = cfg_path.parent
    from calgen.scanner import write_needs_tagging
    man = {"photos/pool/a.jpg": helpers.entry(needs_review=True) | {"review_reasons": ["unknown face"]}}
    helpers.save_manifest(root, man)
    write_needs_tagging(man, root / "needs_tagging.txt")
    monkeypatch.setattr("subprocess.run", lambda *a, **k: None)
    answers = iter(["mila"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert main(["tag", "--config", str(cfg_path)]) == 0
    assert helpers.load_json(root / "manifest.json")["photos/pool/a.jpg"]["people"] == ["mila"]


def test_build_without_manifest_fails(cfg_path):
    assert main(["build", "--config", str(cfg_path)]) == 1


def test_build_redo_needs_from(cfg_path):
    assert main(["build", "--config", str(cfg_path), "--redo", "11"]) == 2


@pytest.mark.parametrize("redo", ["13", "x", "5,13", "-1"])
def test_build_redo_bad_pages(cfg_path, redo):
    helpers.save_manifest(cfg_path.parent, {})
    (cfg_path.parent / "output").mkdir()
    helpers.save_manifest(cfg_path.parent, {})
    (cfg_path.parent / "output" / "v1_allocation.json").write_text("{}")
    rc = main(["build", "--config", str(cfg_path), "--from", "v1", "--redo", redo])
    assert rc == 2


def test_build_from_unknown_fails(cfg_path):
    helpers.save_manifest(cfg_path.parent, {})
    assert main(["build", "--config", str(cfg_path), "--from", "nope"]) == 1


def test_build_too_few_photos_fails_cleanly(cfg_path):
    root = cfg_path.parent
    man = {}
    for i in range(10):
        k = f"photos/pool/p{i}.jpg"
        helpers.make_photo(root / k, seed=i)
        man[k] = helpers.entry(400, 300, people=["mila", "tomas"])
    helpers.save_manifest(root, man)
    assert main(["build", "--config", str(cfg_path)]) == 1


def test_page_month_out_of_range(cfg_path, tmp_path):
    p = helpers.make_photo(tmp_path / "a.jpg")
    assert main(["page", "--config", str(cfg_path), "--month", "13", str(p)]) == 2


def test_page_too_many_cells(cfg_path, tmp_path):
    photos = [str(helpers.make_photo(tmp_path / f"h{i}.jpg", size=(400, 300), seed=i)) for i in range(5)]
    assert main(["page", "--config", str(cfg_path), "--month", "4", *photos]) == 2


def test_page_missing_photo(cfg_path, tmp_path):
    assert main(["page", "--config", str(cfg_path), "--month", "4", str(tmp_path / "nope.jpg")]) == 2


def _output_lines(out: str, root: Path) -> list[str]:
    """CLI output lines with every tmp path removed: tmp dirs are named after the test and a
    run counter (pytest-N), so text and digits inside them must never satisfy an assertion."""
    out = out.replace(str(root.resolve()), "<root>").replace(str(root), "<root>")
    out = re.sub(r"\S*pytest-of-[^\s]*", "<tmp>", out)
    return out.splitlines()


# ---------------------------------------------------------------- slow: real PDF via Chromium

MM_TO_PT = 72 / 25.4


def _pdf_pages(pdf: Path) -> list[tuple[float, float]]:
    data = pdf.read_bytes()
    n = len(re.findall(rb"/Type\s*/Page(?!s)", data))
    boxes = [tuple(float(v) for v in m.groups()[2:])
             for m in re.finditer(rb"/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\]", data)]
    return n, boxes


@pytest.fixture
def built_root(cfg_path):
    root = cfg_path.parent
    man = {}
    for i in range(64):
        size = (480, 360) if i % 3 == 0 else (360, 480)
        k = f"photos/pool/p{i:03d}.jpg"
        helpers.make_photo(root / k, size=size, seed=i)
        ppl = [["mila", "tomas"], ["ruta"], ["mila", "tomas", "ruta"], []][i % 4]
        man[k] = helpers.entry(*size, month=(i % 12) + 1 if i % 2 else None, people=ppl)
    man["photos/pool/p000.jpg"]["exclude"] = True
    helpers.make_photo(root / "photos/people/mila/portrait.jpg", size=(300, 300), seed=200)
    helpers.make_photo(root / "photos/anniversaries/mila-tomas/a.jpg", size=(300, 300), seed=201)
    helpers.save_manifest(root, man)
    return root, man


@pytest.mark.slow
def test_full_build_and_rebuild_from(cfg_path, built_root):
    root, man = built_root
    assert main(["build", "--config", str(cfg_path), "--out", "v2"]) == 0
    out = root / "output"
    pdf = out / "v2.pdf"
    assert pdf.exists() and (out / "v2_report.txt").exists() and (out / "v2_allocation.json").exists()
    n, boxes = _pdf_pages(pdf)
    assert n == 13
    for b in boxes:
        assert b[0] == pytest.approx(420 * MM_TO_PT, abs=2) and b[1] == pytest.approx(594 * MM_TO_PT, abs=2)
    assert pdf.stat().st_size < 50e6
    alloc = helpers.load_json(out / "v2_allocation.json")
    pages = {p: alloc[str(p)] for p in range(13)}
    used = [k for ks in pages.values() for k in ks]
    assert len(used) == len(set(used))
    assert "photos/pool/p000.jpg" not in used
    for m in range(1, 13):
        assert 4 <= len(pages[m]) <= 8

    # --from: same photos, no re-solve
    assert main(["build", "--config", str(cfg_path), "--from", "v2", "--out", "v3"]) == 0
    a3 = helpers.load_json(out / "v3_allocation.json")
    assert {p: sorted(a3[str(p)]) for p in range(13)} == {p: sorted(ks) for p, ks in pages.items()}
    assert a3.get("seed") == alloc.get("seed")

    # --redo 11: every other page unchanged
    assert main(["build", "--config", str(cfg_path), "--from", "v2", "--redo", "11", "--out", "v4"]) == 0
    a4 = helpers.load_json(out / "v4_allocation.json")
    for p in range(13):
        if p != 11:
            assert sorted(a4[str(p)]) == sorted(pages[p])
    used4 = [k for p in range(13) for k in a4[str(p)]]
    assert len(used4) == len(set(used4))
    assert _pdf_pages(out / "v4.pdf")[0] == 13


@pytest.mark.slow
def test_single_page_command(cfg_path, tmp_path):
    photos = [str(helpers.make_photo(tmp_path / f"p{i}.jpg", size=(360, 480), seed=i)) for i in range(4)]
    out = tmp_path / "april.pdf"
    assert main(["page", "--config", str(cfg_path), "--month", "4", "--out", str(out), *photos]) == 0
    n, boxes = _pdf_pages(out)
    assert n == 1


@pytest.mark.slow
def test_build_warnings_for_few_photos_and_cover_fallback(cfg_path, built_root, capsys):
    root, man = built_root
    for e in man.values():                     # Ruta in no photo at all
        e["people"] = [u for u in e["people"] if u != "ruta"]
    helpers.save_manifest(root, man)
    helpers.make_photo(root / "photos/people/ruta/portrait.jpg", size=(300, 300), seed=300)
    assert main(["build", "--config", str(cfg_path), "--out", "w"]) == 0
    lines = _output_lines(capsys.readouterr().out, root)
    report = (root / "output" / "w_report.txt").read_text(encoding="utf-8")
    ruta_lines = [l for l in lines if "Ruta" in l]
    assert len(ruta_lines) >= 2                # < 3 photos warning + cover fallback warning
    assert sum("Ruta" in l for l in report.splitlines() if l.strip().startswith("-")) >= 2
    alloc = helpers.load_json(root / "output" / "w_allocation.json")
    assert alloc["cover_fallbacks"] == ["ruta"]


@pytest.mark.slow
@pytest.mark.xfail(strict=True, reason="spec divergence: spec §3.4 says `build` prints how many photos "
                   "are still flagged needs_review; the CLI prints nothing about it (only the report "
                   "file has a count, and only of used photos)")
def test_build_prints_needs_review_count(cfg_path, built_root, capsys):
    root, man = built_root
    flagged = 17                               # a count that appears nowhere else in the output
    for k in list(man)[1:1 + flagged]:
        man[k]["needs_review"] = True
    helpers.save_manifest(root, man)
    assert main(["build", "--config", str(cfg_path), "--out", "nr"]) == 0
    lines = _output_lines(capsys.readouterr().out, root)
    count = re.compile(rf"(?<![\d.]){flagged}(?![\d.])")
    review = re.compile(r"needs[_ ]?review|flagged|to (check|tag)|review", re.I)
    assert any(count.search(l) and review.search(l) for l in lines), lines
