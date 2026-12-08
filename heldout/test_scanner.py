"""spec §3.2–3.4: dates, hashes, face matching thresholds, incremental scan, duplicates,
needs_tagging.txt. The insightface engine is replaced by a fake that finds no faces."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import helpers
from calgen.config import load_config
from calgen.images import oriented_size
from calgen.scanner import match_faces, phash, scan, sha256, taken_date, write_needs_tagging


# ---------------------------------------------------------------- taken_date

def test_exif_date(tmp_path):
    p = helpers.make_photo(tmp_path / "x.jpg", exif_date="2024:03:05 10:00:00")
    assert taken_date(p) == date(2024, 3, 5)


def test_exif_datetime_digitized(tmp_path):
    from PIL import Image
    p = tmp_path / "dig.jpg"
    ex = Image.Exif()
    ex.get_ifd(0x8769)[0x9004] = "2023:11:30 08:00:00"
    helpers.smooth_image((200, 150), 5).save(p, "JPEG", exif=ex)
    assert taken_date(p) == date(2023, 11, 30)


def test_exif_beats_sidecar_and_filename(tmp_path):
    p = helpers.make_photo(tmp_path / "IMG_20200101_120000.jpg", exif_date="2024:03:05 10:00:00")
    _sidecar(tmp_path / "IMG_20200101_120000.jpg.json", datetime(2022, 7, 7, 12, tzinfo=timezone.utc))
    assert taken_date(p) == date(2024, 3, 5)


def _sidecar(path: Path, when: datetime):
    path.write_text(json.dumps({"title": path.stem,
                                "photoTakenTime": {"timestamp": str(int(when.timestamp())),
                                                   "formatted": "whatever"}}), encoding="utf-8")


@pytest.mark.parametrize("suffix", [".json", ".supplemental-metadata.json"])
def test_takeout_sidecar(tmp_path, suffix):
    p = helpers.make_photo(tmp_path / "IMG_1234.JPG")
    _sidecar(tmp_path / ("IMG_1234.JPG" + suffix), datetime(2023, 8, 19, 12, tzinfo=timezone.utc))
    assert taken_date(p) == date(2023, 8, 19)


def test_sidecar_beats_filename(tmp_path):
    p = helpers.make_photo(tmp_path / "IMG_20200101_120000.jpg")
    _sidecar(tmp_path / "IMG_20200101_120000.jpg.supplemental-metadata.json",
             datetime(2022, 7, 7, 12, tzinfo=timezone.utc))
    assert taken_date(p) == date(2022, 7, 7)


def test_broken_sidecar_falls_back_to_filename(tmp_path):
    p = helpers.make_photo(tmp_path / "IMG_20210203_101010.jpg")
    (tmp_path / "IMG_20210203_101010.jpg.json").write_text("{not json", encoding="utf-8")
    assert taken_date(p) == date(2021, 2, 3)


@pytest.mark.parametrize("name,expected", [
    ("IMG_20250914_153022.jpg", date(2025, 9, 14)),
    ("PXL_20230102_000000.jpg", date(2023, 1, 2)),
    ("2024-12-31 party.jpg", date(2024, 12, 31)),
    ("photo 2022-06-05.png", date(2022, 6, 5)),
    ("IMG_1234.jpg", None),
    ("random.jpg", None),
])
def test_filename_dates(tmp_path, name, expected):
    p = helpers.make_photo(tmp_path / name)
    assert taken_date(p) == expected


def test_no_date_anywhere(tmp_path):
    assert taken_date(helpers.make_photo(tmp_path / "beach.jpg")) is None


# ---------------------------------------------------------------- hashes / images

def test_sha256(tmp_path):
    p = helpers.make_photo(tmp_path / "a.jpg", seed=1)
    assert sha256(p) == hashlib.sha256(p.read_bytes()).hexdigest()
    q = tmp_path / "copy.jpg"
    q.write_bytes(p.read_bytes())
    assert sha256(q) == sha256(p)
    assert sha256(helpers.make_photo(tmp_path / "b.jpg", seed=2)) != sha256(p)


def _dist(a, b):
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def test_phash_resized_copy_close_other_picture_far():
    a = helpers.smooth_image((800, 600), 1)
    a_small = a.resize((400, 300), Image.LANCZOS)
    b = helpers.smooth_image((800, 600), 2)
    ha, hs, hb = phash(a), phash(a_small), phash(b)
    assert isinstance(ha, str) and int(ha, 16) >= 0
    assert phash(a) == ha
    assert _dist(ha, hs) <= 4
    assert _dist(ha, hb) > 10


def test_oriented_size_applies_exif_rotation(tmp_path):
    assert oriented_size(helpers.make_photo(tmp_path / "a.jpg", size=(400, 300))) == (400, 300)
    assert oriented_size(helpers.make_photo(tmp_path / "b.jpg", size=(400, 300), orientation=6)) == (300, 400)


# ---------------------------------------------------------------- match_faces

def _unit(v):
    v = np.asarray(v, dtype=float)
    return v / np.linalg.norm(v)


def _emb_with_sim(ref, sim, other):
    """Unit vector with cosine `sim` to unit `ref` (other ⟂ ref, unit)."""
    return sim * ref + np.sqrt(1 - sim ** 2) * other


E = np.eye(8)
REFS = {"mila": [E[0]], "tomas": [E[1]]}
BOX = [0.1, 0.1, 0.3, 0.4]


def test_match_confident(cfg):
    faces = [(BOX, _emb_with_sim(E[0], 0.8, E[5]), 0.06)]
    boxes, people, reasons = match_faces(faces, REFS, cfg)
    assert people == ["mila"]
    assert reasons == []
    assert boxes[0]["person"] == "mila" and boxes[0]["bbox"] == BOX
    assert boxes[0]["similarity"] == pytest.approx(0.8, abs=1e-3)


def test_match_uncertain_is_tagged_and_flagged(cfg):
    faces = [(BOX, _emb_with_sim(E[1], 0.38, E[5]), 0.06)]
    boxes, people, reasons = match_faces(faces, REFS, cfg)
    assert people == ["tomas"]
    assert len(reasons) == 1 and reasons[0].startswith("uncertain: tomas?")


def test_match_unknown_face(cfg):
    faces = [(BOX, _emb_with_sim(E[0], 0.1, E[5]), 0.06)]
    boxes, people, reasons = match_faces(faces, REFS, cfg)
    assert people == []
    assert reasons == ["unknown face"]
    assert boxes[0]["person"] is None


def test_small_background_face_ignored(cfg):
    faces = [(BOX, _emb_with_sim(E[0], 0.1, E[5]), 0.001),       # tiny stranger: ignored
             ([0.5, 0.5, 0.7, 0.8], _emb_with_sim(E[1], 0.9, E[5]), 0.05)]
    boxes, people, reasons = match_faces(faces, REFS, cfg)
    assert people == ["tomas"] and reasons == []
    assert len(boxes) == 1


def test_best_reference_counts(cfg):
    refs = {"mila": [E[2], E[0]]}
    faces = [(BOX, _emb_with_sim(E[0], 0.9, E[5]), 0.05)]
    _, people, reasons = match_faces(faces, refs, cfg)
    assert people == ["mila"] and reasons == []


def test_two_people_in_one_photo(cfg):
    faces = [(BOX, _emb_with_sim(E[0], 0.7, E[5]), 0.05),
             ([0.5, 0.1, 0.7, 0.4], _emb_with_sim(E[1], 0.75, E[6]), 0.05)]
    _, people, reasons = match_faces(faces, REFS, cfg)
    assert people == ["mila", "tomas"] and reasons == []


def test_thresholds_from_config(tmp_path):
    d = helpers.config_dict()
    d["face_matching"] = {"match_threshold": 0.9, "uncertain_threshold": 0.5, "min_face_area": 0.005}
    cfg = load_config(helpers.write_config(tmp_path, d))
    faces = [(BOX, _emb_with_sim(E[0], 0.7, E[5]), 0.05)]
    _, people, reasons = match_faces(faces, REFS, cfg)
    assert people == ["mila"] and reasons[0].startswith("uncertain: mila?")


# ---------------------------------------------------------------- write_needs_tagging

def test_write_needs_tagging(tmp_path):
    man = {
        "photos/pool/a.jpg": helpers.entry(needs_review=True) | {"review_reasons": ["unknown face"]},
        "photos/pool/b.jpg": helpers.entry(),
        "photos/pool/c.jpg": helpers.entry(needs_review=True) | {"review_reasons": ["uncertain: mila? (0.33)",
                                                                                    "unknown face"]},
    }
    out = tmp_path / "needs_tagging.txt"
    n = write_needs_tagging(man, out)
    assert n == 2
    lines = [l for l in out.read_text(encoding="utf-8").splitlines()
             if l.strip() and not l.lstrip().startswith("#")]
    assert len(lines) == 2
    by = {l.split()[0]: l for l in lines}
    assert set(by) == {"photos/pool/a.jpg", "photos/pool/c.jpg"}
    assert "unknown face" in by["photos/pool/a.jpg"]
    assert "uncertain: mila?" in by["photos/pool/c.jpg"] and "unknown face" in by["photos/pool/c.jpg"]


def test_write_needs_tagging_empty(tmp_path):
    out = tmp_path / "n.txt"
    assert write_needs_tagging({"photos/pool/b.jpg": helpers.entry()}, out) == 0
    assert out.exists()


# ---------------------------------------------------------------- scan (fake face engine)

def _setup_pool(root: Path):
    pool = root / "photos" / "pool"
    helpers.make_photo(pool / "IMG_20250914_153022.jpg", seed=1)
    helpers.make_photo(pool / "b_exif.jpg", seed=2, exif_date="2024:03:05 10:00:00")
    helpers.make_photo(pool / "c_rot.jpg", size=(400, 300), seed=3, orientation=6)
    helpers.make_photo(pool / "d.png", seed=4)
    (pool / "notes.txt").write_text("not a photo")
    return pool


SPEC_FIELDS = {"width", "height", "taken_date", "taken_month", "people", "face_boxes", "needs_review",
               "priority", "exclude", "exclude_reason", "review_reasons", "sha256", "phash"}


def test_scan_writes_manifest(cfg_path, no_face_model):
    cfg = load_config(cfg_path)
    _setup_pool(cfg.root)
    mpath = cfg.root / "manifest.json"
    man = scan(cfg, mpath)
    assert mpath.exists()
    assert helpers.load_json(mpath) == man
    assert set(man) == {"photos/pool/IMG_20250914_153022.jpg", "photos/pool/b_exif.jpg",
                        "photos/pool/c_rot.jpg", "photos/pool/d.png"}
    for e in man.values():
        assert SPEC_FIELDS <= set(e)
        assert e["exclude"] is False and e["priority"] == "normal"
        assert e["people"] == [] and e["needs_review"] is False
    a = man["photos/pool/IMG_20250914_153022.jpg"]
    assert a["taken_date"] == "2025-09-14" and a["taken_month"] == 9
    b = man["photos/pool/b_exif.jpg"]
    assert b["taken_date"] == "2024-03-05" and b["taken_month"] == 3
    c = man["photos/pool/c_rot.jpg"]
    assert (c["width"], c["height"]) == (300, 400)        # after EXIF rotation
    assert c["taken_date"] is None and c["taken_month"] is None
    assert man["photos/pool/d.png"]["sha256"] == hashlib.sha256(
        (cfg.root / "photos/pool/d.png").read_bytes()).hexdigest()


def test_scan_is_incremental_and_keeps_edits(cfg_path, no_face_model):
    cfg = load_config(cfg_path)
    pool = _setup_pool(cfg.root)
    mpath = cfg.root / "manifest.json"
    scan(cfg, mpath)
    man = helpers.load_json(mpath)
    k = "photos/pool/b_exif.jpg"
    man[k].update(people=["mila", "tomas"], taken_month=7, taken_date="2024-07-01", needs_review=False,
                  favorite=True, exclude=True, face_boxes=[{"person": "mila", "bbox": [0, 0, 1, 1]}])
    helpers.save_manifest(cfg.root, man)
    os.remove(pool / "d.png")
    helpers.make_photo(pool / "e_new.jpg", seed=9)
    man2 = scan(cfg, mpath)
    assert "photos/pool/d.png" not in man2
    assert "photos/pool/e_new.jpg" in man2
    e = man2[k]
    assert e["people"] == ["mila", "tomas"] and e["taken_month"] == 7 and e["taken_date"] == "2024-07-01"
    assert e["favorite"] is True and e["exclude"] is True
    assert e["face_boxes"] == [{"person": "mila", "bbox": [0, 0, 1, 1]}]
    # force: rebuilt from scratch, edits gone
    man3 = scan(cfg, mpath, force=True)
    assert man3[k]["people"] == [] and man3[k]["taken_month"] == 3 and man3[k]["exclude"] is False


def test_scan_only_processes_new_files(cfg_path, monkeypatch):
    import calgen.scanner as sc
    calls = []

    class CountingEngine:
        def __init__(self):
            calls.append("init")

        def faces(self, im):
            calls.append(im.size)
            return []

    monkeypatch.setattr(sc, "FaceEngine", CountingEngine)
    cfg = load_config(cfg_path)
    _setup_pool(cfg.root)
    mpath = cfg.root / "manifest.json"
    scan(cfg, mpath)
    assert calls.count("init") == 1
    calls.clear()
    scan(cfg, mpath)                    # nothing new: engine not even loaded
    assert calls == []


def test_scan_duplicates(cfg_path, no_face_model):
    cfg = load_config(cfg_path)
    root = cfg.root
    pool = root / "photos" / "pool"
    orig = helpers.make_photo(pool / "a_orig.jpg", size=(800, 600), seed=11)
    (pool / "b_copy.jpg").write_bytes(orig.read_bytes())                       # identical file
    helpers.smooth_image((800, 600), 11).resize((400, 300), Image.LANCZOS).save(pool / "c_resized.jpg", quality=80)
    helpers.make_photo(pool / "d_other.jpg", size=(800, 600), seed=12)
    port = helpers.make_photo(root / "photos/people/mila/portrait.jpg", size=(600, 600), seed=13)
    (pool / "e_same_as_portrait.jpg").write_bytes(port.read_bytes())
    ann = helpers.make_photo(root / "photos/anniversaries/mila-tomas/x.jpg", size=(600, 400), seed=14)
    helpers.smooth_image((600, 400), 14).resize((300, 200), Image.LANCZOS).save(pool / "f_ann_small.jpg", quality=85)

    man = scan(cfg, root / "manifest.json")
    keep = {"photos/pool/a_orig.jpg", "photos/pool/d_other.jpg"}
    for k, e in man.items():
        if k in keep:
            assert e["exclude"] is False, k
        else:
            assert e["exclude"] is True, k
            assert e["exclude_reason"], k
    # nothing from people/ or anniversaries/ is in the manifest
    assert all(k.startswith("photos/pool/") for k in man)

    # the user un-excludes a duplicate by hand: preserved on re-scan
    man["photos/pool/b_copy.jpg"]["exclude"] = False
    helpers.save_manifest(root, man)
    man2 = scan(cfg, root / "manifest.json")
    assert man2["photos/pool/b_copy.jpg"]["exclude"] is False


def test_scan_then_needs_tagging_with_fake_faces(cfg_path, monkeypatch):
    """A face engine that reports one unknown face per pool photo → every photo flagged."""
    import calgen.scanner as sc

    class OneStranger:
        def __init__(self):
            pass

        def faces(self, im):
            return [([0.1, 0.1, 0.4, 0.5], _unit(np.ones(8)), 0.12)]

    monkeypatch.setattr(sc, "FaceEngine", OneStranger)
    cfg = load_config(cfg_path)
    _setup_pool(cfg.root)
    man = scan(cfg, cfg.root / "manifest.json")
    # no reference photos → nobody can be matched → every photo has an unknown face
    assert all(e["needs_review"] for e in man.values())
    assert all("unknown face" in e["review_reasons"] for e in man.values())
    n = write_needs_tagging(man, cfg.root / "needs_tagging.txt")
    assert n == len(man)
