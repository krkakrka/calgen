from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from conftest import make_image

from calgen.config import FamilyDay, images_in, load_config, pick_image


def test_load_config_happy_path(project: Path):
    cfg = load_config(project / "config.yaml")
    assert cfg.root == project.resolve()
    assert cfg.year == 2027
    assert cfg.seed == 42
    assert cfg.cal["title"] == "Test family 2027"
    assert [(p.id, p.name, p.month, p.day, p.weight) for p in cfg.people] == [
        ("aldona", "Aldona", 3, 7, 1.0),
        ("bronius", "Bronius", 11, 21, 1.0),
        ("murkis", "Murkis", 3, 2, 0.0),
    ]
    portraits = {p.id: p.portrait.relative_to(cfg.root).as_posix() for p in cfg.people}
    assert portraits == {
        "aldona": "photos/people/aldona/portrait.jpg",     # portrait.* wins over older.jpg
        "bronius": "photos/people/bronius/portrait.png",   # any image extension
        "murkis": "photos/people/murkis/a_cat.jpg",        # no portrait.*: first by name
    }
    (ann,) = cfg.anniversaries
    assert ann == FamilyDay("anniversary", "aldona-bronius", 8, 9, "Aldona ir Bronius",
                            cfg.root / "photos/anniversaries/aldona-bronius/wedding.jpg",
                            ["aldona", "bronius"])


def test_load_config_relative_path_and_defaults(project: Path, config_data: dict, monkeypatch):
    del config_data["calendar"]["seed"]
    for p in config_data["people"]:
        p.pop("weight")
    config_data.pop("anniversaries")
    (project / "config.yaml").write_text(yaml.safe_dump(config_data), encoding="utf-8")
    monkeypatch.chdir(project)
    cfg = load_config("config.yaml")
    assert cfg.root == project.resolve()
    assert cfg.seed == 42
    assert all(p.weight == 1.0 for p in cfg.people)
    assert cfg.anniversaries == []


def test_family_days_sorted_by_day(cfg):
    march = cfg.family_days(3)
    assert [(d.kind, d.key, d.day, d.label) for d in march] == [
        ("birthday", "murkis", 2, "Murkis"),
        ("birthday", "aldona", 7, "Aldona"),
    ]
    assert march[1].people == ["aldona"]
    assert [d.key for d in cfg.family_days(8)] == ["aldona-bronius"]
    assert cfg.family_days(1) == []


def test_anniversary_label_and_missing_photo(write_config, config_data):
    config_data["anniversaries"] = [
        {"id": "named", "date": "01-05", "label": "Namų įkurtuvės"},
        {"id": "nobody", "date": "02-05"},
        {"id": "empty-people", "date": "02-06", "people": []},
    ]
    cfg = write_config(config_data)
    labels = {a.key: a.label for a in cfg.anniversaries}
    assert labels == {"named": "Namų įkurtuvės", "nobody": "nobody", "empty-people": "empty-people"}
    for a in cfg.anniversaries:
        assert a.people == []
        assert a.photo == cfg.root / "photos/anniversaries" / a.key / "(no photo)"
        assert not a.photo.exists()


def test_duplicate_person_id(write_config, config_data):
    config_data["people"].append(dict(config_data["people"][0]))
    with pytest.raises(ValueError, match=r"duplicate id\(s\) in people: aldona"):
        write_config(config_data)


def test_duplicate_anniversary_id(write_config, config_data):
    config_data["anniversaries"] *= 2
    with pytest.raises(ValueError, match=r"duplicate id\(s\) in anniversaries: aldona-bronius"):
        write_config(config_data)


def test_anniversary_unknown_people(write_config, config_data):
    config_data["anniversaries"][0]["people"] = ["aldona", "zigmas"]
    with pytest.raises(ValueError, match=r"anniversary 'aldona-bronius': unknown people \['zigmas'\]"):
        write_config(config_data)


def test_bad_birthday_format(write_config, config_data):
    config_data["people"][0]["birthday"] = "2027-03-07"
    with pytest.raises(ValueError):
        write_config(config_data)


def test_missing_required_key(write_config, config_data):
    del config_data["people"][0]["name"]
    with pytest.raises(KeyError):
        write_config(config_data)


def test_images_in(tmp_path: Path):
    assert images_in(tmp_path / "missing") == []
    folder = tmp_path / "f"
    for name in ["b.JPG", "A.png", "c.heic", "d.jpeg", ".hidden.jpg", "notes.txt", "e.gif"]:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(b"x")
    (folder / "sub.jpg").mkdir()  # a directory with an image-like name
    assert [f.name for f in images_in(folder)] == ["A.png", "b.JPG", "c.heic", "d.jpeg"]


def test_pick_image(tmp_path: Path):
    folder = tmp_path / "p"
    assert pick_image(folder) == folder / "(no photo)"
    make_image(folder / "zeta.jpg")
    make_image(folder / "alpha.jpg")
    assert pick_image(folder).name == "alpha.jpg"
    assert pick_image(folder, prefer="portrait").name == "alpha.jpg"
    make_image(folder / "Portrait.PNG")
    assert pick_image(folder, prefer="portrait").name == "Portrait.PNG"
    assert pick_image(folder).name == "alpha.jpg"
