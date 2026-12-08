"""Scanner logic that needs no face engine: dates, hashes, face matching on given embeddings,
duplicate marking, incremental re-scan and the needs_tagging / summary output."""
from __future__ import annotations

import hashlib
import json
import shutil
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from conftest import make_image
from PIL import Image

from calgen import scanner
from calgen.images import load_srgb
from calgen.scanner import (
    _mark_duplicates,
    _phash_dist,
    glob_escape,
    match_faces,
    phash,
    sha256,
    summary,
    taken_date,
    write_needs_tagging,
)

# ---------------------------------------------------------------- dates


def test_taken_date_exif_original(tmp_path):
    p = make_image(tmp_path / "IMG_1.jpg",
                   exif={0x9003: "2026:05:17 10:00:00", 0x9004: "2025:01:01 00:00:00"})
    assert taken_date(p) == date(2026, 5, 17)


def test_taken_date_exif_digitized_only(tmp_path):
    p = make_image(tmp_path / "IMG_2.jpg", exif={0x9004: "2026:07:03 08:00:00"})
    assert taken_date(p) == date(2026, 7, 3)


def test_taken_date_exif_blank_falls_through_to_filename(tmp_path):
    p = make_image(tmp_path / "PXL_20260214_101010.jpg", exif={0x9003: "    :  :     :  :  "})
    assert taken_date(p) == date(2026, 2, 14)


def test_taken_date_bad_exif_date_falls_through(tmp_path):
    """An impossible EXIF date raises ValueError inside the try, so the other sources are used."""
    p = make_image(tmp_path / "2026-03-09 party.jpg", exif={0x9003: "2026:02:30 10:00:00"})
    assert taken_date(p) == date(2026, 3, 9)


@pytest.mark.parametrize("sidecar", ["IMG_3.jpg.json", "IMG_3.jpg.supplemental-metadata.json",
                                     "IMG_3.jpg.supplemental-metad.json"])
def test_taken_date_takeout_sidecar(tmp_path, sidecar):
    p = make_image(tmp_path / "IMG_3.jpg")
    # 2026-09-14 23:30 UTC (the date is taken in UTC)
    (tmp_path / sidecar).write_text(json.dumps({"photoTakenTime": {"timestamp": "1789428600"}}))
    assert taken_date(p) == date(2026, 9, 14)


def test_taken_date_bad_sidecar_is_skipped(tmp_path):
    p = make_image(tmp_path / "IMG_20240102.jpg")
    (tmp_path / "IMG_20240102.jpg.json").write_text("{not json")
    (tmp_path / "IMG_20240102.jpg.supplemental-metadata.json").write_text(json.dumps({"title": "x"}))
    assert taken_date(p) == date(2024, 1, 2)


def test_taken_date_sidecar_with_glob_chars(tmp_path):
    p = make_image(tmp_path / "IMG [1].jpg")
    (tmp_path / "IMG [1].jpg.json").write_text(json.dumps({"photoTakenTime": {"timestamp": 1789428600}}))
    assert taken_date(p) == date(2026, 9, 14)


@pytest.mark.parametrize(("name", "expected"), [
    ("IMG_20250914_153022.jpg", date(2025, 9, 14)),
    ("2025-09-14.png", date(2025, 9, 14)),
    ("Screenshot_2025_09_14.png", date(2025, 9, 14)),
    ("20250914.jpg", date(2025, 9, 14)),
    ("IMG_120250914.jpg", None),          # preceded by a digit: not a date
    ("IMG_20251314.jpg", None),           # month 13
    ("IMG_20250231.jpg", None),           # matches the pattern but is not a real day
    ("IMG_19990914.jpg", None),           # only 20xx years
    ("holiday.jpg", None),
])
def test_taken_date_from_filename(tmp_path, name, expected):
    p = make_image(tmp_path / name)
    assert taken_date(p) == expected


def test_taken_date_unreadable_file(tmp_path):
    p = tmp_path / "IMG_20250101.jpg"
    p.write_bytes(b"not an image")
    assert taken_date(p) == date(2025, 1, 1)


def test_glob_escape():
    assert glob_escape("a[1]*?.jpg") == "a[[]1[]][*][?].jpg"
    assert glob_escape("plain.jpg") == "plain.jpg"


# ---------------------------------------------------------------- hashes

def test_sha256(tmp_path):
    p = tmp_path / "f.bin"
    data = bytes(range(256)) * 9000  # > 1 MB: several chunks
    p.write_bytes(data)
    assert sha256(p) == hashlib.sha256(data).hexdigest()


def test_phash_and_distance(tmp_path):
    a = load_srgb(make_image(tmp_path / "a.jpg", (400, 300), seed=1))
    a_small = a.resize((200, 150))
    b = load_srgb(make_image(tmp_path / "b.jpg", (400, 300), seed=2))
    assert len(phash(a)) == 16
    assert _phash_dist(phash(a), phash(a)) == 0
    assert _phash_dist(phash(a), phash(a_small)) <= scanner.PHASH_MAX_DIST
    assert _phash_dist(phash(a), phash(b)) > scanner.PHASH_MAX_DIST
    assert _phash_dist("0", "f") == 4
    assert _phash_dist("ffffffffffffffff", "0000000000000000") == 64


# ---------------------------------------------------------------- face matching (given embeddings)

def unit(*v) -> np.ndarray:
    a = np.array(v, dtype=float)
    return a / np.linalg.norm(a)


def test_match_faces(cfg):
    refs = {"aldona": [unit(1, 0, 0), unit(0.9, 0.1, 0)], "bronius": [unit(0, 1, 0)]}
    faces = [
        ([0.1, 0.1, 0.2, 0.2], unit(1, 0.05, 0), 0.01),     # clearly Aldona
        ([0.5, 0.1, 0.6, 0.2], unit(0.4, 1, 0.6), 0.01),    # Bronius (0.81); also 0.32 to Aldona
        ([0.7, 0.1, 0.8, 0.2], unit(0, 0, 1), 0.02),        # nobody
        ([0.9, 0.9, 0.91, 0.91], unit(1, 0, 0), 0.0001),    # too small: ignored
    ]
    boxes, people, reasons = match_faces(faces, refs, cfg)
    sim_b = float(unit(0.4, 1, 0.6) @ unit(0, 1, 0))
    assert sim_b >= 0.45  # Bronius is a confident match here
    assert people == ["aldona", "bronius"]
    assert reasons == ["unknown face"]
    assert [b["person"] for b in boxes] == ["aldona", "bronius", None]
    assert boxes[0]["bbox"] == [0.1, 0.1, 0.2, 0.2]
    assert boxes[1]["similarity"] == round(sim_b, 3)
    assert "similarity" not in boxes[2]


def test_match_faces_uncertain_and_one_face_per_person(cfg):
    refs = {"aldona": [unit(1, 0, 0)]}
    faces = [
        ([0, 0, 0.1, 0.1], unit(1, 1.5, 0), 0.01),   # sim ≈ 0.55: matched
        ([0, 0, 0.1, 0.1], unit(1, 2.5, 0), 0.01),   # sim ≈ 0.37: would be "uncertain", but Aldona is taken
    ]
    boxes, people, reasons = match_faces(faces, refs, cfg)
    assert people == ["aldona"]
    assert reasons == ["unknown face"]
    faces = [([0, 0, 0.1, 0.1], unit(1, 2.5, 0), 0.01)]
    boxes, people, reasons = match_faces(faces, refs, cfg)
    assert people == ["aldona"]
    assert reasons == ["uncertain: aldona? (0.37)"]


def test_match_faces_no_faces(cfg):
    assert match_faces([], {"aldona": [unit(1, 0)]}, cfg) == ([], [], [])


# ---------------------------------------------------------------- duplicates

def pool_entry(root: Path, key: str) -> dict:
    f = root / key
    return {"sha256": sha256(f), "phash": phash(load_srgb(f)), "exclude": False, "exclude_reason": None,
            "needs_review": False, "people": []}


def test_mark_duplicates(cfg):
    root = cfg.root
    pool = root / "photos/pool"
    make_image(pool / "a.jpg", (400, 300), seed=1)
    shutil.copy(pool / "a.jpg", pool / "z_copy_of_a.jpg")                    # identical bytes
    Image.open(pool / "a.jpg").resize((200, 150)).save(pool / "m_small_a.jpg")  # re-exported copy
    shutil.copy(root / "photos/people/aldona/older.jpg", pool / "b_portrait.jpg")
    shutil.copy(root / "photos/anniversaries/aldona-bronius/wedding.jpg", pool / "c_wedding.jpg")
    make_image(pool / "d.jpg", (400, 300), seed=2)
    make_image(pool / "e_manual.jpg", (400, 300), seed=3)
    keys = ["a.jpg", "b_portrait.jpg", "c_wedding.jpg", "d.jpg", "e_manual.jpg", "m_small_a.jpg",
            "z_copy_of_a.jpg"]
    manifest = {f"photos/pool/{k}": pool_entry(root, f"photos/pool/{k}") for k in keys}
    manifest["photos/pool/e_manual.jpg"]["exclude"] = True  # excluded by hand, no reason

    _mark_duplicates(cfg, manifest)
    got = {k.removeprefix("photos/pool/"): (e["exclude"], e["exclude_reason"]) for k, e in manifest.items()}
    assert got == {
        "a.jpg": (False, None),
        "b_portrait.jpg": (True, "same picture as portrait of aldona"),
        "c_wedding.jpg": (True, "same picture as anniversary photo aldona-bronius"),
        "d.jpg": (False, None),
        "e_manual.jpg": (True, None),
        "m_small_a.jpg": (True, "duplicate of photos/pool/a.jpg"),
        "z_copy_of_a.jpg": (True, "duplicate of photos/pool/a.jpg"),
    }


def test_mark_duplicates_respects_user_override(cfg):
    """An entry with an exclude_reason is never re-judged; if the user set exclude back to false
    it is kept, and later copies count as its duplicates."""
    pool = cfg.root / "photos/pool"
    make_image(pool / "a.jpg", (400, 300), seed=1)
    shutil.copy(pool / "a.jpg", pool / "b.jpg")
    shutil.copy(pool / "a.jpg", pool / "c.jpg")
    manifest = {f"photos/pool/{k}": pool_entry(cfg.root, f"photos/pool/{k}")
                for k in ("a.jpg", "b.jpg", "c.jpg")}
    manifest["photos/pool/a.jpg"].update(exclude=True, exclude_reason="blurry")
    manifest["photos/pool/b.jpg"].update(exclude=False, exclude_reason="duplicate of photos/pool/a.jpg")
    _mark_duplicates(cfg, manifest)
    assert manifest["photos/pool/a.jpg"]["exclude_reason"] == "blurry"
    assert manifest["photos/pool/b.jpg"]["exclude"] is False
    assert manifest["photos/pool/c.jpg"]["exclude_reason"] == "duplicate of photos/pool/b.jpg"


# ---------------------------------------------------------------- scan without new files

def test_scan_incremental_keeps_edits_and_drops_removed(cfg, monkeypatch, capsys):
    pool = cfg.root / "photos/pool"
    make_image(pool / "x.jpg", (400, 300), seed=11)
    make_image(pool / "sub/y.PNG", (300, 400), seed=12)
    (pool / "notes.txt").write_text("ignored")
    manifest_path = cfg.root / "manifest.json"
    old = {
        "photos/pool/x.jpg": pool_entry(cfg.root, "photos/pool/x.jpg")
        | {"people": ["aldona"], "priority": "high"},
        "photos/pool/sub/y.PNG": pool_entry(cfg.root, "photos/pool/sub/y.PNG"),
        "photos/pool/deleted.jpg": {"sha256": "0", "phash": "0"},
    }
    manifest_path.write_text(json.dumps(old), encoding="utf-8")

    def no_engine():
        raise AssertionError("face engine must not load when there are no new photos")
    monkeypatch.setattr(scanner, "FaceEngine", no_engine)

    manifest = scanner.scan(cfg, manifest_path)
    out = capsys.readouterr().out
    assert out.splitlines()[0] == "2 photos in pool: 2 already scanned, 0 new, 1 removed"
    assert list(manifest) == ["photos/pool/sub/y.PNG", "photos/pool/x.jpg"]
    assert manifest["photos/pool/x.jpg"]["people"] == ["aldona"]
    assert manifest["photos/pool/x.jpg"]["priority"] == "high"
    assert json.loads(manifest_path.read_text(encoding="utf-8")) == manifest
    assert manifest_path.read_text(encoding="utf-8").endswith("}\n")
    assert not manifest_path.with_suffix(".json.tmp").exists()


def test_scan_force_ignores_old_manifest(cfg, monkeypatch):
    manifest_path = cfg.root / "manifest.json"
    manifest_path.write_text(json.dumps({"photos/pool/x.jpg": {}}), encoding="utf-8")
    monkeypatch.setattr(scanner, "FaceEngine", lambda: pytest.fail("no engine expected"))
    assert scanner.scan(cfg, manifest_path, force=True) == {}


# ---------------------------------------------------------------- outputs

MANIFEST = {
    "photos/pool/a.jpg": {"needs_review": True,
                          "review_reasons": ["unknown face", "uncertain: aldona? (0.40)"],
                          "people": ["aldona"], "taken_month": 3},
    "photos/pool/b.jpg": {"needs_review": True, "review_reasons": [], "people": [], "taken_month": None},
    "photos/pool/c.jpg": {"needs_review": True, "review_reasons": ["unknown face"], "exclude": True,
                          "people": ["bronius"], "taken_month": 4},
    "photos/pool/d.jpg": {"needs_review": False, "people": ["aldona", "bronius", "zigmas"], "taken_month": 5},
}


def test_write_needs_tagging(tmp_path):
    path = tmp_path / "needs_tagging.txt"
    assert write_needs_tagging(MANIFEST, path) == 2
    assert path.read_text(encoding="utf-8") == (
        "# Photos to check. Fix `people` / `taken_month` in manifest.json,\n"
        "# then set \"needs_review\": false. Re-run `calgen scan` to refresh this list.\n"
        "\n"
        "photos/pool/a.jpg\tunknown face; uncertain: aldona? (0.40)\n"
        "photos/pool/b.jpg\t\n"
    )


def test_write_needs_tagging_empty(tmp_path):
    path = tmp_path / "needs_tagging.txt"
    assert write_needs_tagging({}, path) == 0
    assert path.read_text(encoding="utf-8").endswith("refresh this list.\n\n")


def test_summary(cfg):
    assert summary(MANIFEST, cfg) == (
        "4 photos: 3 usable, 1 excluded (duplicates/manual)\n"
        "2 need review (see needs_tagging.txt), 1 without a date\n"
        "photos per person: aldona 2, bronius 1, zigmas 1, murkis 0"
    )
