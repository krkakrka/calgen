from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import make_image

from calgen import build as build_mod
from calgen import cli
from calgen import scanner as scanner_mod


def run(*argv: str) -> int:
    return cli.main(list(argv))


# ---------------------------------------------------------------- parser

def test_no_command_is_usage_error(capsys):
    with pytest.raises(SystemExit) as exc:
        run()
    assert exc.value.code == 2
    assert "required" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [
    ["page", "--month", "4"],                  # photos are required
    ["page", "x.jpg"],                         # --month is required
    ["page", "--month", "four", "x.jpg"],
    ["priority", "top", "x.jpg"],              # level must be high/normal/low
    ["build", "--seed", "abc"],
    ["bogus"],
])
def test_bad_arguments(argv, capsys):
    with pytest.raises(SystemExit) as exc:
        run(*argv)
    assert exc.value.code == 2


@pytest.mark.parametrize(("argv", "func", "expected"), [
    (["page", "--month", "4", "a.jpg", "b.jpg"], "cmd_page",
     {"config": "config.yaml", "month": 4, "out": None, "photos": ["a.jpg", "b.jpg"]}),
    (["scan"], "cmd_scan", {"config": "config.yaml", "force": False}),
    (["scan", "--force", "--config", "c.yaml"], "cmd_scan", {"config": "c.yaml", "force": True}),
    (["build"], "cmd_build",
     {"config": "config.yaml", "out": None, "seed": None, "from_build": None, "redo": None}),
    (["build", "--out", "v2", "--seed", "7", "--from", "v1", "--redo", "3,cover"], "cmd_build",
     {"config": "config.yaml", "out": "v2", "seed": 7, "from_build": "v1", "redo": "3,cover"}),
    (["dates"], "cmd_dates", {"config": "config.yaml"}),
    (["tag"], "cmd_tag", {"config": "config.yaml"}),
    (["themes"], "cmd_themes", {}),
    (["priority", "low", "IMG_1.JPG", "pool/IMG_2.JPG"], "cmd_priority",
     {"config": "config.yaml", "level": "low", "photos": ["IMG_1.JPG", "pool/IMG_2.JPG"]}),
])
def test_dispatch(monkeypatch, argv, func, expected):
    seen = {}

    def fake(args):
        seen.update(vars(args))
        return 5
    monkeypatch.setattr(cli, func, fake)
    assert run(*argv) == 5
    seen.pop("func")
    assert seen.pop("cmd") == argv[0]
    assert seen == expected


# ---------------------------------------------------------------- build

@pytest.fixture
def fake_build(monkeypatch):
    """Capture what cmd_build hands to build(); write a tiny PDF so the summary can stat it."""
    calls = []

    def build(cfg, out, reuse, redo):
        calls.append({"out": out, "reuse": reuse, "redo": redo, "seed": cfg.seed})
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"%PDF")
        return out, ["a warning"]
    monkeypatch.setattr(build_mod, "build", build)
    return calls


def test_build_default_out(project, fake_build, capsys):
    assert run("build", "--config", str(project / "config.yaml")) == 0
    (call,) = fake_build
    assert call == {"out": project / "output/calendar_2027_A2_print.pdf", "reuse": None, "redo": None,
                    "seed": 42}
    out = capsys.readouterr().out
    assert f"report: {project / 'output/calendar_2027_A2_print_report.txt'}" in out
    assert "1 warning(s):\n  - a warning" in out


@pytest.mark.parametrize(("arg", "expected"), [
    ("v2", "output/v2.pdf"),               # bare name → output/
    ("v2.PDF", "output/v2.PDF"),
    ("v2.1", "output/v2.1.pdf"),           # any other suffix gets .pdf appended
])
def test_build_out_bare_name(project, fake_build, arg, expected):
    assert run("build", "--config", str(project / "config.yaml"), "--out", arg) == 0
    assert fake_build[0]["out"] == project / expected


def test_build_out_relative_path_is_cwd_relative(project, fake_build, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert run("build", "--config", str(project / "config.yaml"), "--out", "sub/x") == 0
    assert fake_build[0]["out"] == (tmp_path / "sub/x.pdf").resolve()


def test_build_seed_override(project, fake_build):
    assert run("build", "--config", str(project / "config.yaml"), "--seed", "9") == 0
    assert fake_build[0]["seed"] == 9


def test_build_redo_needs_from(project, fake_build, capsys):
    assert run("build", "--config", str(project / "config.yaml"), "--redo", "3") == 2
    assert "--redo needs --from" in capsys.readouterr().err
    assert fake_build == []


@pytest.mark.parametrize("redo", ["13", "x", "3,,4", "-1"])
def test_build_redo_invalid(project, fake_build, capsys, redo):
    assert run("build", "--config", str(project / "config.yaml"), "--from", "v1", "--redo", redo) == 2
    assert "--redo takes months 1–12" in capsys.readouterr().err


def test_build_from_missing(project, fake_build, capsys):
    assert run("build", "--config", str(project / "config.yaml"), "--from", "v9") == 1
    assert "no allocation file for 'v9' (expected output/v9_allocation.json)" in capsys.readouterr().err


def test_build_from_reuses_seed_and_redo(project, fake_build, capsys):
    alloc = project / "output" / "v1_allocation.json"
    alloc.parent.mkdir()
    alloc.write_text(json.dumps({"seed": 77}), encoding="utf-8")
    assert run("build", "--config", str(project / "config.yaml"), "--from", "v1",
               "--redo", " Cover ,11,3,11") == 0
    assert fake_build[0]["reuse"] == alloc
    assert fake_build[0]["redo"] == [0, 3, 11]
    assert fake_build[0]["seed"] == 77
    assert "photos reused from v1_allocation.json for all pages except cover, 3, 11 (seed 77)" in \
        capsys.readouterr().out
    # an explicit --seed wins over the earlier build's seed
    assert run("build", "--config", str(project / "config.yaml"), "--from", "v1", "--seed", "5") == 0
    assert fake_build[1]["seed"] == 5
    assert fake_build[1]["redo"] is None


def test_build_error_is_reported(project, monkeypatch, capsys):
    def boom(*a):
        raise ValueError("Only 3 usable photos")
    monkeypatch.setattr(build_mod, "build", boom)
    assert run("build", "--config", str(project / "config.yaml")) == 1
    assert capsys.readouterr().err == "error: Only 3 usable photos\n"


# ---------------------------------------------------------------- page (argument checks only)

def test_page_bad_month(project, capsys):
    assert run("page", "--config", str(project / "config.yaml"), "--month", "13", "x.jpg") == 2
    assert "--month must be 1..12" in capsys.readouterr().err


def test_page_missing_photo(project, capsys):
    assert run("page", "--config", str(project / "config.yaml"), "--month", "4",
               str(project / "nope.jpg")) == 2
    assert "Photo(s) not found" in capsys.readouterr().err


def test_page_too_many_cells(project, capsys):
    photos = [str(make_image(project / f"h{i}.jpg", (80, 60), seed=i)) for i in range(5)]
    assert run("page", "--config", str(project / "config.yaml"), "--month", "4", *photos) == 2
    assert "Photos need 10 cells, a page has 8" in capsys.readouterr().err


# ---------------------------------------------------------------- scan, dates, priority

def test_scan_writes_outputs(project, monkeypatch, capsys):
    manifest = {"photos/pool/a.jpg": {"needs_review": True, "review_reasons": ["unknown face"], "people": []}}
    seen = {}

    def fake_scan(cfg, path, force=False):
        seen["args"] = (path, force)
        return manifest
    monkeypatch.setattr(scanner_mod, "scan", fake_scan)
    (project / "manifest.json").write_text("{}")
    assert run("scan", "--config", str(project / "config.yaml"), "--force") == 0
    assert seen["args"] == (project / "manifest.json", True)
    assert "photos/pool/a.jpg\tunknown face" in (project / "needs_tagging.txt").read_text()
    out = capsys.readouterr().out
    assert out.startswith("--force: rebuilding manifest.json from scratch")
    assert out.rstrip().endswith("wrote manifest.json and needs_tagging.txt (1 to check)")


def test_dates(project, capsys):
    assert run("dates", "--config", str(project / "config.yaml")) == 0
    text = (project / "output" / "dates_2027.txt").read_text(encoding="utf-8")
    assert capsys.readouterr().out.startswith(text)
    lines = text.splitlines()
    assert lines[:3] == ["SAUSIS 2027", "  Pr  An  Tr  Kt  Pn  Št  Sk", "                   1   2   3"]
    assert "  *  1 Pn  Naujieji metai" in lines
    march = lines[lines.index("KOVAS 2027"):lines.index("BALANDIS 2027")]
    assert march[-3:] == ["  ♥  2 An  Murkis (gimtadienis)", "  ♥  7 Sk  Aldona (gimtadienis)", ""]
    assert "  ♥  9 Pr  Aldona ir Bronius (metinės)" in lines
    assert len(text.split("\n\n")) == 13


def test_priority(project, capsys):
    manifest = {
        "photos/pool/2026/IMG_1.JPG": {"priority": "normal", "favorite": True},
        "photos/pool/2025/IMG_1.JPG": {"priority": "normal"},
        "photos/pool/IMG_2.jpg": {"priority": "high"},
    }
    path = project / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert run("priority", "--config", str(project / "config.yaml"), "high", "img_1.jpg") == 0
    got = json.loads(path.read_text(encoding="utf-8"))
    assert got["photos/pool/2026/IMG_1.JPG"] == {"priority": "high"}       # legacy flag removed
    assert got["photos/pool/2025/IMG_1.JPG"] == {"priority": "high"}       # every photo with that name
    assert run("priority", "--config", str(project / "config.yaml"), "low", "./2025/IMG_1.JPG",
               "nope.jpg") == 1
    got = json.loads(path.read_text(encoding="utf-8"))
    assert got["photos/pool/2025/IMG_1.JPG"] == {"priority": "low"}        # a path picks one
    assert got["photos/pool/2026/IMG_1.JPG"] == {"priority": "high"}
    assert "not in manifest.json (run `calgen scan` first?): nope.jpg" in capsys.readouterr().err


def test_tag_delegates(project, monkeypatch):
    from calgen import tagger
    seen = []
    monkeypatch.setattr(tagger, "tag", lambda cfg: seen.append(cfg.root) or 0)
    assert run("tag", "--config", str(project / "config.yaml")) == 0
    assert seen == [Path(project).resolve()]


# ---------------------------------------------------------------- import cost

def test_light_commands_do_not_import_scipy(project):
    """Only `build` (the MILP) needs scipy/numpy; the other commands must stay quick to start.
    Runs in a fresh interpreter, since this test process has imported the solver already."""
    (project / "manifest.json").write_text(json.dumps({"photos/pool/a.jpg": {"priority": "normal"}}))
    (project / "needs_tagging.txt").write_text("# nothing to tag\n")
    conf = str(project / "config.yaml")
    code = f"""
import contextlib, io, sys
from calgen import cli
runs = [["page", "--config", {conf!r}, "--month", "13", "x.jpg"], ["dates", "--config", {conf!r}],
        ["priority", "--config", {conf!r}, "high", "a.jpg"], ["tag", "--config", {conf!r}], ["--help"]]
for argv in runs:
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        try:
            cli.main(argv)
        except SystemExit:
            pass
import calgen.themes
print(sorted(m for m in ("scipy", "numpy", "calgen.solver") if m in sys.modules))
"""
    src = str(Path(cli.__file__).resolve().parents[1])
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                         env={**os.environ, "PYTHONPATH": src})
    assert res.stdout.strip() == "[]"
