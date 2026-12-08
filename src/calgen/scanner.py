"""`calgen scan`: index photos/pool into manifest.json.

Per photo: size (after EXIF rotation), date taken, faces matched against each person's
reference photos (photos/people/<id>/*), duplicate detection. Photos the software is unsure
about are flagged `needs_review` and listed in needs_tagging.txt.

Re-scans are incremental: existing entries (and the user's edits to them) are kept.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import re
import warnings
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
from PIL import Image

from .config import Config
from .images import load_srgb, oriented_size
from .paths import IMAGE_EXTS, images_in

DETECT_MAX_SIDE = 1600      # photos are downscaled to this before face detection
PHASH_MAX_DIST = 4          # perceptual-hash distance that still counts as "same picture"
_FNAME_DATE = re.compile(r"(?<!\d)(20\d{2})[-_]?(0[1-9]|1[0-2])[-_]?(0[1-9]|[12]\d|3[01])(?!\d)")


# ---------------------------------------------------------------- metadata

def _takeout_date(path: Path) -> date | None:
    """Google Takeout sidecar next to the photo: IMG_1.JPG.json, IMG_1.JPG.supplemental-metadata.json
    (Takeout may truncate the suffix, e.g. .supplemental-metad.json)."""
    for side in sorted(path.parent.glob(glob_escape(path.name) + ".*json")):
        try:
            ts = json.loads(side.read_text(encoding="utf-8"))["photoTakenTime"]["timestamp"]
            return datetime.fromtimestamp(int(ts), tz=UTC).date()
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


def glob_escape(name: str) -> str:
    return "".join(f"[{c}]" if c in "[]*?" else c for c in name)


def taken_date(path: Path) -> date | None:
    """EXIF DateTimeOriginal / DateTimeDigitized → Google Takeout .json sidecar → date in file name."""
    try:
        with Image.open(path) as im:
            exif = im.getexif().get_ifd(0x8769)
            for tag in (0x9003, 0x9004):
                v = exif.get(tag)
                if v and str(v)[:4].isdigit():
                    yy, mm, dd = (int(x) for x in str(v)[:10].split(":"))
                    return date(yy, mm, dd)
    except (ValueError, OSError):
        pass
    d = _takeout_date(path)
    if d:
        return d
    m = _FNAME_DATE.search(path.name)
    if m:
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
    return None


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def phash(im: Image.Image) -> str:
    import imagehash
    return str(imagehash.phash(im))


def _phash_dist(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


# ---------------------------------------------------------------- faces

class FaceEngine:
    def __init__(self) -> None:
        warnings.filterwarnings("ignore", category=FutureWarning)
        from insightface.app import FaceAnalysis
        with contextlib.redirect_stdout(io.StringIO()):  # insightface prints a lot on load
            self.app = FaceAnalysis(name="buffalo_l", allowed_modules=["detection", "recognition"],
                                    providers=["CPUExecutionProvider"])
            self.app.prepare(ctx_id=-1, det_size=(640, 640))

    def faces(self, im: Image.Image) -> list[tuple[list[float], np.ndarray, float]]:
        """[(bbox as fractions [x0,y0,x1,y1], normed embedding, area fraction)]."""
        small = im.copy()
        small.thumbnail((DETECT_MAX_SIDE, DETECT_MAX_SIDE))
        w, h = small.size
        out = []
        for f in self.app.get(np.asarray(small)[:, :, ::-1]):
            x0, y0, x1, y1 = (float(v) for v in f.bbox)
            box = [max(0.0, x0 / w), max(0.0, y0 / h), min(1.0, x1 / w), min(1.0, y1 / h)]
            area = (box[2] - box[0]) * (box[3] - box[1])
            out.append(([round(v, 4) for v in box], f.normed_embedding, area))
        return out


def reference_embeddings(cfg: Config, engine: FaceEngine) -> tuple[dict[str, list[np.ndarray]], list[str]]:
    """Largest face of every image in photos/people/<id>/."""
    refs: dict[str, list[np.ndarray]] = {}
    problems = []
    for p in cfg.people:
        folder = cfg.root / "photos" / "people" / p.id
        files = images_in(folder)
        if not files:
            problems.append(f"{p.id}: no reference photos in {folder.relative_to(cfg.root)}/")
            continue
        for f in files:
            faces = engine.faces(load_srgb(f))
            if not faces:
                problems.append(f"{p.id}: no face found in {f.relative_to(cfg.root)}")
                continue
            refs.setdefault(p.id, []).append(max(faces, key=lambda x: x[2])[1])
    return refs, problems


def match_faces(faces, refs, cfg: Config) -> tuple[list[dict], list[str], list[str]]:
    """Assign people to faces. Returns (face_boxes, people, review reasons)."""
    fm = cfg.raw.get("face_matching", {})
    t_match = float(fm.get("match_threshold", 0.45))
    t_unsure = float(fm.get("uncertain_threshold", 0.30))
    min_area = float(fm.get("min_face_area", 0.005))
    big = [f for f in faces if f[2] >= min_area]  # ignore small background faces
    # Similarity of every face to every person (best over that person's references).
    cands = []
    for fi, (_, emb, _) in enumerate(big):
        for pid, embs in refs.items():
            cands.append((max(float(emb @ e) for e in embs), fi, pid))
    cands.sort(reverse=True)
    assigned: dict[int, tuple[str, float]] = {}
    used: set[str] = set()
    for sim, fi, pid in cands:  # greedy: best pairs first, each face and person once
        if sim < t_unsure or fi in assigned or pid in used:
            continue
        assigned[fi] = (pid, sim)
        used.add(pid)
    boxes, people, reasons = [], [], []
    for fi, (box, _, _) in enumerate(big):
        pid, sim = assigned.get(fi, (None, None))  # type: ignore[assignment]
        entry = {"person": pid, "bbox": box}
        if sim is not None:
            entry["similarity"] = round(sim, 3)
            people.append(pid)
            if sim < t_match:
                reasons.append(f"uncertain: {pid}? ({sim:.2f})")
        else:
            reasons.append("unknown face")
        boxes.append(entry)
    return boxes, sorted(set(people)), sorted(set(reasons))  # type: ignore[arg-type]


# ---------------------------------------------------------------- scan

def _rel(cfg: Config, p: Path) -> str:
    return p.resolve().relative_to(cfg.root).as_posix()


def scan(cfg: Config, manifest_path: Path, force: bool = False) -> dict:
    pool = cfg.root / "photos" / "pool"
    files = sorted(f for f in pool.rglob("*") if f.is_file() and f.suffix.lower() in IMAGE_EXTS)
    old = {}
    if manifest_path.exists() and not force:
        old = json.loads(manifest_path.read_text(encoding="utf-8"))
    current = {_rel(cfg, f) for f in files}
    manifest = {k: v for k, v in old.items() if k in current}
    dropped = len(old) - len(manifest)
    new_files = [f for f in files if _rel(cfg, f) not in manifest]

    print(f"{len(files)} photos in pool: {len(manifest)} already scanned, {len(new_files)} new"
          + (f", {dropped} removed" if dropped else ""))
    engine = FaceEngine() if new_files else None
    refs, ref_problems = reference_embeddings(cfg, engine) if engine else ({}, [])
    for msg in ref_problems:
        print(f"warning: {msg}")

    skipped = []
    for n, f in enumerate(new_files, 1):
        key = _rel(cfg, f)
        try:
            im = load_srgb(f)
            w, h = oriented_size(f)
            file_hash = sha256(f)
        except FileNotFoundError:  # moved/deleted while scanning
            skipped.append(key)
            continue
        except OSError as exc:  # unreadable / corrupt image
            print(f"\nwarning: cannot read {key}: {exc}")
            skipped.append(key)
            continue
        d = taken_date(f)
        boxes, people, reasons = match_faces(engine.faces(im), refs, cfg)  # type: ignore[union-attr]
        # No date is fine: the photo just has no month preference (see improvements.md).
        manifest[key] = {
            "width": w, "height": h, "aspect_ratio": round(w / h, 3),
            "taken_date": d.isoformat() if d else None,
            "taken_month": d.month if d else None,
            "people": people,
            "face_boxes": boxes,
            "needs_review": bool(reasons),
            "review_reasons": reasons,
            "priority": "normal",
            "exclude": False,
            "exclude_reason": None,
            "sha256": file_hash,
            "phash": phash(im),
        }
        print(f"\r  scanned {n}/{len(new_files)}", end="", flush=True)
        if n % 25 == 0:  # save progress so an interrupted scan can resume
            _save(manifest, manifest_path)
    if new_files:
        print()
    if skipped:
        print(f"skipped {len(skipped)} file(s) that disappeared or could not be read")

    _mark_duplicates(cfg, manifest)
    manifest = dict(sorted(manifest.items()))
    _save(manifest, manifest_path)
    return manifest


def _save(manifest: dict, path: Path) -> None:
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(dict(sorted(manifest.items())), indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    tmp.replace(path)


def _mark_duplicates(cfg: Config, manifest: dict) -> None:
    """Exclude pool photos that are the same picture as a portrait/anniversary photo, or as an
    earlier (alphabetically) pool photo. Entries that already have an exclude_reason are left
    alone, so a user who sets exclude back to false keeps it that way."""
    specials = []  # (label, sha, phash)
    for folder, label in ((cfg.root / "photos" / "people", "portrait of"),
                          (cfg.root / "photos" / "anniversaries", "anniversary photo")):
        if not folder.exists():
            continue
        for f in sorted(folder.rglob("*")):
            if f.is_file() and f.suffix.lower() in IMAGE_EXTS:
                specials.append((f"{label} {f.parent.name}", sha256(f), phash(load_srgb(f))))

    def same(a_sha, a_ph, b_sha, b_ph) -> bool:
        return a_sha == b_sha or _phash_dist(a_ph, b_ph) <= PHASH_MAX_DIST

    kept: list[tuple[str, str, str]] = []
    for key, e in sorted(manifest.items()):
        if e.get("exclude_reason") is not None or e.get("exclude"):
            kept_ok = not e.get("exclude")
        else:
            reason = next((lbl for lbl, s, p in specials if same(e["sha256"], e["phash"], s, p)), None)
            if reason:
                reason = f"same picture as {reason}"
            else:
                dup = next((k for k, s, p in kept if same(e["sha256"], e["phash"], s, p)), None)
                if dup:
                    reason = f"duplicate of {dup}"
            if reason:
                e["exclude"], e["exclude_reason"] = True, reason
            kept_ok = not reason
        if kept_ok:
            kept.append((key, e["sha256"], e["phash"]))


def write_needs_tagging(manifest: dict, path: Path) -> int:
    rows = [(k, e.get("review_reasons") or []) for k, e in manifest.items()
            if e.get("needs_review") and not e.get("exclude")]
    lines = ["# Photos to check. Fix `people` / `taken_month` in manifest.json,",
             "# then set \"needs_review\": false. Re-run `calgen scan` to refresh this list.", ""]
    lines += [f"{k}\t{'; '.join(r)}" for k, r in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(rows)


def summary(manifest: dict, cfg: Config) -> str:
    n = len(manifest)
    excluded = [e for e in manifest.values() if e.get("exclude")]
    active = [e for e in manifest.values() if not e.get("exclude")]
    review = sum(1 for e in active if e.get("needs_review"))
    no_date = sum(1 for e in active if e.get("taken_month") is None)
    counts = {p.id: 0 for p in cfg.people}
    for e in active:
        for pid in e.get("people", []):
            counts[pid] = counts.get(pid, 0) + 1
    lines = [f"{n} photos: {len(active)} usable, {len(excluded)} excluded (duplicates/manual)",
             f"{review} need review (see needs_tagging.txt), {no_date} without a date",
             "photos per person: " + ", ".join(f"{k} {v}"
                                               for k, v in sorted(counts.items(), key=lambda x: -x[1]))]
    return "\n".join(lines)
