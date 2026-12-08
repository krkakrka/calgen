from __future__ import annotations

import json

import pytest

from calgen import tagger

HEADER = "# Photos to check.\n# second comment\n\n"


@pytest.fixture
def tag_project(cfg):
    manifest = {
        "photos/pool/a.jpg": {"people": ["aldona"], "needs_review": True, "review_reasons": ["unknown face"]},
        "photos/pool/b.jpg": {"people": [], "needs_review": True, "review_reasons": ["unknown face"]},
        "photos/pool/c.jpg": {"people": ["bronius"], "needs_review": True,
                              "review_reasons": ["uncertain: bronius? (0.40)"]},
    }
    (cfg.root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (cfg.root / "needs_tagging.txt").write_text(
        HEADER
        + "photos/pool/a.jpg\tunknown face\n"
        + "photos/pool/missing.jpg\tunknown face\n"
        + "photos/pool/b.jpg\tunknown face\n"
        + "photos/pool/c.jpg\tuncertain: bronius? (0.40)\n",
        encoding="utf-8")
    return cfg


def run_tag(cfg, monkeypatch, answers):
    """Run `tag` with scripted answers; returns the list of files it tried to open."""
    it = iter(answers)

    def fake_input(prompt=""):
        try:
            return next(it)
        except StopIteration:
            raise EOFError from None

    opened = []
    monkeypatch.setattr("builtins.input", fake_input)
    monkeypatch.setattr(tagger.subprocess, "run", lambda cmd, check: opened.append(cmd))
    assert tagger.tag(cfg) == 0
    return opened


def read(cfg):
    return (json.loads((cfg.root / "manifest.json").read_text(encoding="utf-8")),
            (cfg.root / "needs_tagging.txt").read_text(encoding="utf-8"))


def test_entries():
    lines = ["# c\n", "\n", "  \n", "p/a.jpg\tr1; r2\n", "p/b.jpg\n", "  # indented comment\n"]
    assert tagger._entries(lines) == [(3, "p/a.jpg", "r1; r2"), (4, "p/b.jpg", "")]


def test_tag_flow(tag_project, monkeypatch, capsys):
    cfg = tag_project
    opened = run_tag(cfg, monkeypatch, [
        "Aldona, BRONIUS, aldona",   # a: case-folded, de-duplicated, order kept
        "",                          # b: skipped
        "zigmas",                    # c: unknown id → asked again
        "-",                         # c: nobody
    ])
    assert opened == [["open", str(cfg.root / "photos/pool/a.jpg")],
                      ["open", str(cfg.root / "photos/pool/b.jpg")],
                      ["open", str(cfg.root / "photos/pool/c.jpg")]]
    manifest, tagging = read(cfg)
    assert manifest["photos/pool/a.jpg"] == {"people": ["aldona", "bronius"], "needs_review": False,
                                             "review_reasons": []}
    assert manifest["photos/pool/b.jpg"]["needs_review"] is True
    assert manifest["photos/pool/c.jpg"] == {"people": [], "needs_review": False, "review_reasons": []}
    assert tagging == (HEADER + "photos/pool/missing.jpg\tunknown face\n"
                       + "photos/pool/b.jpg\tunknown face\n")
    out = capsys.readouterr().out
    assert "known ids: aldona, bronius, murkis" in out
    assert "4 photo(s) to tag" in out
    assert "[2/4] photos/pool/missing.jpg: not in manifest.json, skipping" in out
    assert "unknown id(s): zigmas; try again" in out
    # "left" = entries not tagged: the one missing from the manifest and the skipped one
    assert out.rstrip().endswith("tagged 2, 2 left in needs_tagging.txt")


@pytest.mark.parametrize("answers", [["q"], ["QUIT"], []])
def test_tag_quit(tag_project, monkeypatch, capsys, answers):
    cfg = tag_project
    before = read(cfg)
    opened = run_tag(cfg, monkeypatch, answers)   # [] = EOF (Ctrl-D) on the first prompt
    assert len(opened) == 1
    assert read(cfg) == before
    assert capsys.readouterr().out.rstrip().endswith("tagged 0, 4 left in needs_tagging.txt")


def test_tag_saves_after_each_photo(tag_project, monkeypatch):
    cfg = tag_project
    run_tag(cfg, monkeypatch, ["aldona", "q"])
    manifest, tagging = read(cfg)
    assert manifest["photos/pool/a.jpg"]["needs_review"] is False
    assert manifest["photos/pool/c.jpg"]["needs_review"] is True
    assert "photos/pool/a.jpg" not in tagging
    assert "photos/pool/c.jpg" in tagging
    # the manifest is written sorted, with a trailing newline (manifest.save_manifest)
    assert (cfg.root / "manifest.json").read_text(encoding="utf-8").endswith("}\n")
