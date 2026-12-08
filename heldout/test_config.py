"""spec §2, §3.1 and config.example.yaml: config loading, people/anniversaries, portrait choice."""
from __future__ import annotations

from pathlib import Path

import pytest

import helpers
from calgen.config import images_in, load_config, pick_image


def test_load_config_happy_path(cfg_path):
    cfg = load_config(cfg_path)
    assert cfg.root == cfg_path.parent.resolve()
    assert cfg.year == 2027
    assert cfg.seed == 42
    assert cfg.cal["photos_per_month"] == {"min": 4, "max": 8}
    assert [p.id for p in cfg.people] == ["mila", "tomas", "ruta", "pukis"]
    mila = cfg.people[0]
    assert (mila.name, mila.month, mila.day, mila.weight) == ("Mila", 3, 7, 1.0)
    assert cfg.people[3].weight == 0.0
    assert cfg.raw["solver_weights"]["quota_weight"] == 2.0


def test_example_config_loads():
    example = (Path(__file__).resolve().parents[1] / "config.example.yaml")
    cfg = load_config(example)
    assert cfg.year == 2027
    assert {p.id for p in cfg.people} >= {"jonas", "ona", "rex"}
    assert cfg.anniversaries[0].month == 6 and cfg.anniversaries[0].day == 18


def test_weight_defaults_to_one(tmp_path):
    d = helpers.config_dict(people=[{"id": "ada", "name": "Ada", "birthday": "01-02"}], anniversaries=[])
    cfg = load_config(helpers.write_config(tmp_path, d))
    assert cfg.people[0].weight == 1.0


def test_anniversary_label_defaults_to_names_joined(cfg):
    (a,) = cfg.anniversaries
    assert a.kind == "anniversary"
    assert a.key == "mila-tomas"
    assert (a.month, a.day) == (6, 18)
    assert a.label == "Mila ir Tomas"
    assert a.people == ["mila", "tomas"]


def test_anniversary_explicit_label(tmp_path):
    d = helpers.config_dict()
    d["anniversaries"][0]["label"] = "Vestuvių metinės"
    cfg = load_config(helpers.write_config(tmp_path, d))
    assert cfg.anniversaries[0].label == "Vestuvių metinės"


def test_no_anniversaries_section(tmp_path):
    d = helpers.config_dict()
    del d["anniversaries"]
    cfg = load_config(helpers.write_config(tmp_path, d))
    assert cfg.anniversaries == []


def test_family_days_by_month_sorted_by_day(tmp_path):
    d = helpers.config_dict()
    d["people"].append({"id": "ona", "name": "Ona", "birthday": "06-03", "weight": 1})
    d["anniversaries"].append({"id": "late", "date": "06-30", "label": "Late"})
    cfg = load_config(helpers.write_config(tmp_path, d))
    june = cfg.family_days(6)
    assert [(f.day, f.label) for f in june] == [(3, "Ona"), (18, "Mila ir Tomas"), (30, "Late")]
    assert june[0].kind == "birthday" and june[0].people == ["ona"]
    assert cfg.family_days(1) == []
    assert [f.label for f in cfg.family_days(5)] == ["Pukis"]   # weight-0 still gets a sidebar


def test_duplicate_person_ids_rejected(tmp_path):
    d = helpers.config_dict()
    d["people"].append({"id": "mila", "name": "Mila 2", "birthday": "01-01", "weight": 1})
    with pytest.raises(ValueError, match="mila"):
        load_config(helpers.write_config(tmp_path, d))


def test_duplicate_anniversary_ids_rejected(tmp_path):
    d = helpers.config_dict()
    d["anniversaries"].append({"id": "mila-tomas", "date": "02-02"})
    with pytest.raises(ValueError, match="mila-tomas"):
        load_config(helpers.write_config(tmp_path, d))


def test_anniversary_unknown_person_rejected(tmp_path):
    d = helpers.config_dict()
    d["anniversaries"][0]["people"] = ["mila", "nobody"]
    with pytest.raises(ValueError, match="nobody"):
        load_config(helpers.write_config(tmp_path, d))


@pytest.mark.parametrize("bad", ["April 14", "0414", "04/14"])
def test_birthday_not_mm_dd_rejected(tmp_path, bad):
    d = helpers.config_dict()
    d["people"][0]["birthday"] = bad
    with pytest.raises(ValueError):
        load_config(helpers.write_config(tmp_path, d))


@pytest.mark.xfail(strict=True, reason="spec divergence: spec §3.1 birthday/date is MM-DD, but an "
                   "impossible date like 13-40 / 02-30 is accepted by load_config without error")
@pytest.mark.parametrize("bad", ["13-01", "02-30", "00-10", "04-32"])
def test_impossible_birthday_rejected(tmp_path, bad):
    d = helpers.config_dict()
    d["people"][0]["birthday"] = bad
    with pytest.raises(ValueError):
        load_config(helpers.write_config(tmp_path, d))


@pytest.mark.xfail(strict=True, reason="spec divergence: spec §3.1 anniversary date is MM-DD, but "
                   "an impossible date like 13-40 is accepted by load_config without error")
def test_impossible_anniversary_date_rejected(tmp_path):
    d = helpers.config_dict()
    d["anniversaries"][0]["date"] = "13-40"
    with pytest.raises(ValueError):
        load_config(helpers.write_config(tmp_path, d))


# ---------------------------------------------------------------- images_in / pick_image

def _touch(p: Path) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x")
    return p


def test_images_in_filters_and_sorts(tmp_path):
    f = tmp_path / "f"
    for n in ["b.JPG", "a.png", "C.heic", "d.jpeg", "notes.txt", ".hidden.jpg", "e.gif"]:
        _touch(f / n)
    (f / "sub.jpg").mkdir()
    assert [p.name for p in images_in(f)] == ["a.png", "b.JPG", "C.heic", "d.jpeg"]


def test_images_in_missing_folder(tmp_path):
    assert images_in(tmp_path / "nope") == []


def test_pick_image_prefers_portrait(tmp_path):
    f = tmp_path / "p"
    _touch(f / "aaa.jpg")
    _touch(f / "Portrait.PNG")
    _touch(f / "zzz.jpg")
    assert pick_image(f, prefer="portrait").name == "Portrait.PNG"


def test_pick_image_first_by_name_without_portrait(tmp_path):
    f = tmp_path / "p"
    _touch(f / "beta.jpg")
    _touch(f / "Alpha.jpg")
    assert pick_image(f, prefer="portrait").name == "Alpha.jpg"
    assert pick_image(f).name == "Alpha.jpg"


def test_pick_image_empty_folder_gives_nonexistent_path(tmp_path):
    p = pick_image(tmp_path / "empty", prefer="portrait")
    assert not p.exists()


def test_config_portrait_paths(tmp_path):
    root = tmp_path / "cal"
    _touch(root / "photos/people/mila/a_ref.jpg")
    _touch(root / "photos/people/mila/portrait.jpeg")
    _touch(root / "photos/people/tomas/z.jpg")
    _touch(root / "photos/people/tomas/b.jpg")
    _touch(root / "photos/anniversaries/mila-tomas/first.jpg")
    _touch(root / "photos/anniversaries/mila-tomas/portrait.png")
    cfg = load_config(helpers.write_config(root))
    by = {p.id: p for p in cfg.people}
    assert by["mila"].portrait.name == "portrait.jpeg"
    assert by["tomas"].portrait.name == "b.jpg"
    assert not by["ruta"].portrait.exists()
    assert cfg.anniversaries[0].photo.name == "portrait.png"
    # birthday family day uses the person's portrait
    (fd,) = cfg.family_days(3)
    assert fd.photo.name == "portrait.jpeg"
