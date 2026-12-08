"""scripts/make_demo.py: a demo project with invented people that `calgen build` can use as is."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest
from PIL import Image

from calgen import cli
from calgen.config import load_config

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "make_demo.py"


def _make_demo():
    spec = importlib.util.spec_from_file_location("make_demo", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.make_demo


def test_demo_project_is_complete(tmp_path):
    cfg_path = _make_demo()(tmp_path, n_photos=60, photo_size=(160, 120))
    cfg = load_config(cfg_path)
    assert all(p.portrait.exists() for p in cfg.people)
    assert all(a.photo.exists() for a in cfg.anniversaries)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest) == 60
    known = {p.id for p in cfg.people}
    for key, e in manifest.items():
        with Image.open(tmp_path / key) as im:
            assert im.size == (e["width"], e["height"])
        assert set(e["people"]) <= known


def test_demo_refuses_existing_project(tmp_path):
    (tmp_path / "config.yaml").write_text("keep me", encoding="utf-8")
    with pytest.raises(FileExistsError):
        _make_demo()(tmp_path, n_photos=60, photo_size=(160, 120))
    assert (tmp_path / "config.yaml").read_text(encoding="utf-8") == "keep me"


@pytest.mark.slow
def test_demo_builds_13_pages(tmp_path):
    cfg_path = _make_demo()(tmp_path, n_photos=60, photo_size=(160, 120))
    assert cli.main(["build", "--config", str(cfg_path)]) == 0
    pdf = (tmp_path / "output" / "calendar_2027_A2_print.pdf").read_bytes()
    assert len(re.findall(rb"/Type\s*/Page\b", pdf)) == 13
