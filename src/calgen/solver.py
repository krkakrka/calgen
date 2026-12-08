"""Photo allocation: one MILP over 13 pages (cover = page 0, months 1..12).

See spec.md §4. Maximises per-photo scores (month match, people count, favourite, per-photo
bonus) minus a penalty for deviating from each person's weighted share, subject to: each photo
at most once, photo count and cell limits per page, and everyone with weight > 0 on the cover.

If a person can't be on the cover with a pool photo (no photos, or not enough room), their
portrait is shown in a strip of round photos on the cover instead ("fallback"), with a large
penalty so it's a last resort.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from .config import Config
from .layout import span_for
from .manifest import Entry, Manifest, is_excluded

COVER = 0
PAGES = list(range(13))          # 0 = cover, 1..12 = months
MONTH_CELLS = 8
COVER_CELLS = 16                 # 4 rows × 4 columns
FALLBACK_PENALTY = 50.0          # per person shown via portrait instead of a pool photo


@dataclass
class Photo:
    key: str
    ar: float
    month: int | None
    people: list[str]
    priority: int                # +1 high, 0 normal, -1 low (fallback only)
    needs_review: bool

    @property
    def span(self) -> int:
        return span_for(self.ar)


@dataclass
class Allocation:
    pages: dict[int, list[str]]                     # page -> photo keys
    fallbacks: list[str]                            # person ids shown on the cover via portrait
    scores: dict[str, dict[str, float]]             # photo key -> rule -> points (chosen photos)
    targets: dict[str, float]                       # person -> target appearances
    warnings: list[str] = field(default_factory=list)


PRIORITIES = {"high": 1, "normal": 0, "low": -1}


def priority_of(e: Entry) -> int:
    """manifest "priority": "high" | "normal" | "low" (older manifests: "favorite": true = high)."""
    p = PRIORITIES.get(str(e.get("priority", "normal")).lower(), 0)
    return 1 if (p == 0 and e.get("favorite")) else p


def load_photos(manifest: Manifest) -> list[Photo]:
    out = []
    for key, e in manifest.items():
        if is_excluded(e):
            continue
        out.append(Photo(key, e["width"] / e["height"], e.get("taken_month"),
                         list(e.get("people") or []), priority_of(e),
                         bool(e.get("needs_review"))))
    return out


def _month_score(ph: Photo, page: int, w: dict) -> float:
    if page == COVER or ph.month is None:
        return 0.0
    dist = abs(ph.month - page)
    dist = min(dist, 12 - dist)
    if dist == 0:
        return float(w.get("month_match_bonus", 3.0))
    if dist == 1:
        return float(w.get("adjacent_month_bonus", 1.0))
    return 0.0


def _people_score(ph: Photo, known: set[str], w: dict) -> float:
    n = sum(1 for p in ph.people if p in known)
    if n >= 2:
        return float(w.get("per_extra_person_bonus", 2.0)) * (n - 1)
    if n == 1:
        return -float(w.get("solo_penalty", 3.0))
    return -float(w.get("no_people_penalty", 5.0))  # nobody recognised: scenery or untagged faces


def rule_points(ph: Photo, page: int, known: set[str], w: dict) -> dict[str, float]:
    pts = {
        "month": _month_score(ph, page, w),
        "people": _people_score(ph, known, w),
        "priority": (float(w.get("high_priority_bonus", w.get("favorite_bonus", 5.0))) if ph.priority > 0
                     else -float(w.get("low_priority_penalty", 6.0)) if ph.priority < 0 else 0.0),
        "per_photo": float(w.get("per_photo_bonus", 2.0)),
    }
    return pts


def load_allocation(cfg: Config, manifest: Manifest, path: Path) -> Allocation:
    """Reuse the photo choice of an earlier build (`<name>_allocation.json`) instead of solving.
    Photos whose file is gone are dropped; photos excluded since then are kept, with a warning."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    w = cfg.raw.get("solver_weights", {})
    known = {p.id for p in cfg.people}
    qset = {p.id for p in cfg.people if p.weight > 0}
    weights = {p.id: p.weight for p in cfg.people}
    W = sum(weights[u] for u in qset) or 1.0
    pages: dict[int, list[str]] = {}
    scores: dict[str, dict[str, float]] = {}
    warnings: list[str] = []
    total = 0
    for p in PAGES:
        pages[p] = []
        for key in raw.get(str(p), []):
            e = manifest.get(key)
            if e is None:
                warnings.append(f"{Path(key).name}: file no longer in the pool → dropped from page {p}")
                continue
            if is_excluded(e):
                warnings.append(f"{Path(key).name}: excluded since the earlier build, but kept (--from)")
            ph = Photo(key, e["width"] / e["height"], e.get("taken_month"), list(e.get("people") or []),
                       priority_of(e), bool(e.get("needs_review")))
            pages[p].append(key)
            scores[key] = rule_points(ph, p, known, w)
            total += sum(1 for u in ph.people if u in qset)
    fallbacks = [u for u in raw.get("cover_fallbacks", []) if u in known]
    targets = {u: total * weights[u] / W for u in qset}
    return Allocation(pages, fallbacks, scores, targets, warnings)


def solve(cfg: Config, manifest: Manifest, time_limit: float = 120.0,
          fixed: dict[int, list[str]] | None = None) -> Allocation:
    """fixed: page -> photo keys that must stay exactly as given (from an earlier build); the other
    pages are solved around them, so quotas and "each photo once" still hold for the whole calendar."""
    w = cfg.raw.get("solver_weights", {})
    cal = cfg.cal
    m_min, m_max = int(cal["photos_per_month"]["min"]), int(cal["photos_per_month"]["max"])
    c_min, c_max = int(cal["cover_photos"]["min"]), int(cal["cover_photos"]["max"])
    photos = load_photos(manifest)
    fixed = fixed or {}
    have = {ph.key for ph in photos}
    for key in sorted({k for ks in fixed.values() for k in ks} - have):  # excluded since: still kept
        e = manifest[key]
        photos.append(Photo(key, e["width"] / e["height"], e.get("taken_month"),
                            list(e.get("people") or []), priority_of(e), bool(e.get("needs_review"))))
    known = {p.id for p in cfg.people}
    weights = {p.id: p.weight for p in cfg.people}
    quota_people = [p.id for p in cfg.people if p.weight > 0]
    cover_people = quota_people  # weight 0 = birthday sidebar only
    W = sum(weights[u] for u in quota_people) or 1.0

    need = 12 * m_min + c_min
    if len(photos) < need:
        raise ValueError(f"Only {len(photos)} usable photos; at least {need} are needed "
                         f"(12 × {m_min} per month + {c_min} on the cover).")

    nP, nG = len(photos), len(PAGES)
    nx = nP * nG
    nU = len(quota_people)
    nC = len(cover_people)
    # Variable layout: x[i,p] | dev[u] (continuous) | miss[u] (binary, cover fallback)
    i_dev = nx
    i_miss = nx + nU
    nvar = nx + nU + nC

    def xi(i: int, p: int) -> int:
        return i * nG + p

    c = np.zeros(nvar)
    for i, ph in enumerate(photos):
        for p in PAGES:
            c[xi(i, p)] = -sum(rule_points(ph, p, known, w).values())
    c[i_dev:i_dev + nU] = float(w.get("quota_weight", 2.0))
    c[i_miss:i_miss + nC] = FALLBACK_PENALTY

    rows, lo, hi = [], [], []

    def add(coefs: dict[int, float], lb: float, ub: float) -> None:
        rows.append(coefs)
        lo.append(lb)
        hi.append(ub)

    # 1. each photo at most once
    for i in range(nP):
        add({xi(i, p): 1.0 for p in PAGES}, 0, 1)
    # 2. counts and cells per month
    for p in range(1, 13):
        add({xi(i, p): 1.0 for i in range(nP)}, m_min, m_max)
        add({xi(i, p): float(photos[i].span) for i in range(nP)}, 0, MONTH_CELLS)
    # 3. cover: counts and cells (fallback portraits go in a separate strip, not the grid)
    add({xi(i, COVER): 1.0 for i in range(nP)}, c_min, c_max)
    add({xi(i, COVER): float(photos[i].span) for i in range(nP)}, 0, COVER_CELLS)
    # 4. everyone on the cover: Σ x[i,cover] + miss_u ≥ 1
    for k, u in enumerate(cover_people):
        coefs = {xi(i, COVER): 1.0 for i, ph in enumerate(photos) if u in ph.people}
        coefs[i_miss + k] = 1.0
        add(coefs, 1, np.inf)
    # 5. quota: |C_u − T_u| ≤ dev_u, with C_u − T_u = Σ x·(1[u∈i] − w_u/W·n_q(i))
    qset = set(quota_people)
    nq = [sum(1 for u in ph.people if u in qset) for ph in photos]
    for k, u in enumerate(quota_people):
        share = weights[u] / W
        diff = {}
        for i, ph in enumerate(photos):
            coef = (1.0 if u in ph.people else 0.0) - share * nq[i]
            if coef:
                for p in PAGES:
                    diff[xi(i, p)] = coef
        pos = dict(diff)
        pos[i_dev + k] = -1.0
        add(pos, -np.inf, 0)                       # C − T − dev ≤ 0
        neg = {j: -v for j, v in diff.items()}
        neg[i_dev + k] = -1.0
        add(neg, -np.inf, 0)                       # T − C − dev ≤ 0

    ri, ci, vals = [], [], []
    for r, coefs in enumerate(rows):
        for j, v in coefs.items():
            ri.append(r)
            ci.append(j)
            vals.append(v)
    A = coo_matrix((vals, (ri, ci)), shape=(len(rows), nvar))
    integrality = np.ones(nvar)
    integrality[i_dev:i_dev + nU] = 0
    lb, ub = np.zeros(nvar), np.ones(nvar)
    ub[i_dev:i_dev + nU] = np.inf
    for p, keys in fixed.items():  # pin kept pages: exactly their photos, nothing else
        for i, ph in enumerate(photos):
            lb[xi(i, p)] = ub[xi(i, p)] = 1.0 if ph.key in keys else 0.0
    res = milp(c, constraints=LinearConstraint(A.tocsr(), lo, hi), integrality=integrality,
               bounds=Bounds(lb, ub),
               options={"time_limit": time_limit, "mip_rel_gap": 0.005, "disp": False})
    if res.x is None:
        raise RuntimeError(f"Solver found no allocation: {res.message}" +
                           (" (the kept pages may no longer fit the rules; try without --redo)"
                            if fixed else ""))

    x = res.x
    pages: dict[int, list[str]] = {p: [] for p in PAGES}
    scores: dict[str, dict[str, float]] = {}
    for i, ph in enumerate(photos):
        for p in PAGES:
            if x[xi(i, p)] > 0.5:
                pages[p].append(ph.key)
                scores[ph.key] = rule_points(ph, p, known, w)
    fallbacks = [u for k, u in enumerate(cover_people) if x[i_miss + k] > 0.5]
    total = sum(nq[i] for i, ph in enumerate(photos) for p in PAGES if x[xi(i, p)] > 0.5)
    targets = {u: total * weights[u] / W for u in quota_people}
    alloc = Allocation(pages, fallbacks, scores, targets)
    if res.status != 0:
        alloc.warnings.append(f"solver stopped early ({res.message.strip()}); "
                              "result is good but may not be optimal")
    return alloc
