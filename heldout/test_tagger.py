"""README `calgen tag`: step through needs_tagging.txt, type ids (`jonas, ona`), `-` for nobody,
Enter to skip, `q` to quit. Tagged photos get `people`, lose the review flag and leave the list."""
from __future__ import annotations

from pathlib import Path

import pytest

import helpers
from calgen.scanner import write_needs_tagging
from calgen.tagger import tag

KEYS = ["photos/pool/a.jpg", "photos/pool/b.jpg", "photos/pool/c.jpg", "photos/pool/d.jpg"]


@pytest.fixture
def setup(cfg, monkeypatch):
    man = {k: helpers.entry(people=["mila"], needs_review=True) | {"review_reasons": ["unknown face"]}
           for k in KEYS}
    man["photos/pool/z_ok.jpg"] = helpers.entry(people=["tomas"])
    helpers.save_manifest(cfg.root, man)
    write_needs_tagging(man, cfg.root / "needs_tagging.txt")
    opened = []
    monkeypatch.setattr("subprocess.run", lambda args, *a, **k: opened.append(list(map(str, args))))

    def feed(*answers):
        it = iter(answers)

        def fake_input(prompt=""):
            try:
                return next(it)
            except StopIteration:
                raise EOFError
        monkeypatch.setattr("builtins.input", fake_input)
    return cfg, feed, opened


def _listed(cfg):
    lines = (cfg.root / "needs_tagging.txt").read_text(encoding="utf-8").splitlines()
    return [l.split("\t")[0].strip() for l in lines if l.strip() and not l.lstrip().startswith("#")]


def test_tag_all_answer_kinds(setup):
    cfg, feed, opened = setup
    feed("tomas, Ruta", "-", "", "q")
    assert tag(cfg) == 0
    man = helpers.load_json(cfg.root / "manifest.json")
    a, b, c, d = (man[k] for k in KEYS)
    assert sorted(a["people"]) == ["ruta", "tomas"] and a["needs_review"] is False
    assert b["people"] == [] and b["needs_review"] is False
    assert c["people"] == ["mila"] and c["needs_review"] is True        # skipped
    assert d["people"] == ["mila"] and d["needs_review"] is True        # quit before it
    assert man["photos/pool/z_ok.jpg"]["people"] == ["tomas"]
    assert _listed(cfg) == ["photos/pool/c.jpg", "photos/pool/d.jpg"]
    # each photo shown is opened for viewing
    shown = [Path(x[-1]).name for x in opened]          # basenames only: tmp dirs vary per run
    assert shown[:3] == ["a.jpg", "b.jpg", "c.jpg"]


def test_unknown_id_asks_again(setup):
    cfg, feed, _ = setup
    feed("nobody", "mila,tomas", "q")
    tag(cfg)
    man = helpers.load_json(cfg.root / "manifest.json")
    assert sorted(man[KEYS[0]]["people"]) == ["mila", "tomas"]
    assert _listed(cfg) == KEYS[1:]


def test_duplicate_ids_collapsed(setup):
    cfg, feed, _ = setup
    feed("mila, mila ,tomas", "q")
    tag(cfg)
    man = helpers.load_json(cfg.root / "manifest.json")
    assert sorted(man[KEYS[0]]["people"]) == ["mila", "tomas"]


def test_eof_quits_and_keeps_progress(setup):
    cfg, feed, _ = setup
    feed("ruta")
    assert tag(cfg) == 0
    man = helpers.load_json(cfg.root / "manifest.json")
    assert man[KEYS[0]]["people"] == ["ruta"]
    assert _listed(cfg) == KEYS[1:]


def test_tag_everything_empties_list(setup):
    cfg, feed, _ = setup
    feed("mila", "tomas", "ruta", "-")
    tag(cfg)
    assert _listed(cfg) == []
    man = helpers.load_json(cfg.root / "manifest.json")
    assert not any(e["needs_review"] for e in man.values())


def test_path_missing_from_manifest_skipped(setup):
    cfg, feed, _ = setup
    p = cfg.root / "needs_tagging.txt"
    p.write_text("photos/pool/ghost.jpg\tunknown face\n" + p.read_text(encoding="utf-8"), encoding="utf-8")
    feed("tomas", "q")
    tag(cfg)
    man = helpers.load_json(cfg.root / "manifest.json")
    assert "photos/pool/ghost.jpg" not in man
    assert man[KEYS[0]]["people"] == ["tomas"]
