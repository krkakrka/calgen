"""Solver eval: does the MILP do what the README says, and by how much over simple baselines?

    python evals/solver_eval.py                 # all scenarios, 5 seeds, 30 s solver limit
    python evals/solver_eval.py --seeds 5 --time-limit 30 --scenario realistic

For each named scenario and seed it generates a synthetic photo pool (invented people, no images:
only manifest entries), runs `calgen.solver.solve` and two baselines on the same pool, and scores all
three with the same metric code. Writes evals/results/solver.md (tables) and solver.json (raw numbers).
"""
from __future__ import annotations

import argparse
import json
import platform
import random
import statistics
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import scipy

# common must come first: it puts this checkout's src/ on sys.path.
from common import FAMILY, RARE, RESULTS, check_calgen_source, write_config

# isort: split
from calgen.config import Config, load_config
from calgen.solver import Photo, load_photos, rule_points, solve

COVER = 0
MONTHS = list(range(1, 13))
MONTH_CELLS, COVER_CELLS = 8, 16  # spec §4 / solver.py: grid cells per page
FALLBACK_PENALTY = 50.0           # solver.py: per person shown on the cover by portrait


# ----------------------------------------------------------------------------- scenarios

EVEN = (1.0,) * 12
# Summer holidays and December heavy, late winter thin: how phone photo libraries usually look.
SEASONAL = (0.5, 0.4, 0.5, 0.7, 1.0, 1.3, 2.0, 1.8, 1.0, 0.7, 0.5, 1.5)
GAPS = (0.5, 0.0, 0.0, 0.7, 1.0, 1.3, 2.0, 1.8, 1.0, 0.7, 0.0, 1.5)  # no dated photos in Feb, Mar, Nov
GROUPY = (0.05, 0.15, 0.35, 0.30, 0.15)   # P(0, 1, 2, 3, 4 family members in a photo)
MIXED = (0.10, 0.30, 0.30, 0.20, 0.10)
SOLO = (0.15, 0.50, 0.20, 0.10, 0.05)


@dataclass(frozen=True)
class Scenario:
    name: str
    about: str
    n_photos: int
    undated: float                      # share of photos with no date
    people_k: tuple[float, ...]         # P(k family members), k = 0..4
    landscape: float                    # share of horizontal photos (2 grid cells)
    months: tuple[float, ...]           # relative frequency of each month among dated photos
    rare_photos: int                    # photos showing the rare person (Genė)
    high: float = 0.05                  # share marked priority high
    low: float = 0.03                   # share marked priority low
    popularity: dict[str, float] = field(default_factory=dict)  # overrides of FAMILY popularity


SCENARIOS = [
    Scenario("easy", "big pool, mostly dated, mostly group photos, even months",
             300, 0.20, GROUPY, 0.40, EVEN, 12, 0.05, 0.03),
    Scenario("realistic", "~58% undated (like the real first set), mixed group sizes, seasonal months",
             300, 0.58, MIXED, 0.50, SEASONAL, 6),
    Scenario("tight", "70 photos for 56-160 slots, so almost everything must be used",
             70, 0.58, MIXED, 0.50, SEASONAL, 2),
    Scenario("solo-heavy", "half the photos show one person; one child is in most photos",
             300, 0.58, SOLO, 0.50, SEASONAL, 4, popularity={"dovile": 3.5}),
    Scenario("month-gaps", "70% undated and no dated photos at all for Feb, Mar, Nov",
             250, 0.70, MIXED, 0.50, GAPS, 4),
    Scenario("landscape-heavy", "85% horizontal photos, so a month page holds at most 4-5 photos",
             300, 0.58, MIXED, 0.85, SEASONAL, 5),
    Scenario("large", "600 photos, realistic mix (solver size / time stress)",
             600, 0.58, MIXED, 0.50, SEASONAL, 10),
]


def generate_pool(sc: Scenario, seed: int) -> dict[str, dict]:
    """Manifest entries (the fields the solver reads) for a synthetic pool. Deterministic per seed."""
    rng = np.random.default_rng(seed)
    pop = {p["id"]: sc.popularity.get(p["id"], p["popularity"]) for p in FAMILY}
    ids = [u for u in pop if u != RARE and pop[u] > 0]
    probs = np.array([pop[u] for u in ids]) / sum(pop[u] for u in ids)
    mprobs = np.array(sc.months) / sum(sc.months)
    manifest: dict[str, dict] = {}
    for i in range(sc.n_photos):
        k = int(rng.choice(len(sc.people_k), p=sc.people_k))
        people = [str(u) for u in rng.choice(ids, size=min(k, len(ids)), replace=False, p=probs)]
        month = None if rng.random() < sc.undated else int(rng.choice(12, p=mprobs)) + 1
        w, h = (4032, 3024) if rng.random() < sc.landscape else (3024, 4032)
        r = rng.random()
        prio = "high" if r < sc.high else "low" if r < sc.high + sc.low else "normal"
        manifest[f"photos/pool/p{i:04d}.jpg"] = {
            "width": w, "height": h, "taken_month": month,
            "taken_date": f"2026-{month:02d}-15" if month else None,
            "people": people, "needs_review": False, "priority": prio, "exclude": False,
        }
    # The rare person shows up in a handful of photos that already have someone in them.
    with_people = [key for key, e in manifest.items() if e["people"]]
    for key in rng.choice(with_people, size=min(sc.rare_photos, len(with_people)), replace=False):
        manifest[str(key)]["people"].append(RARE)
    return manifest


# ----------------------------------------------------------------------------- allocators

@dataclass
class Result:
    pages: dict[int, list[str]]
    fallbacks: list[str]
    targets: dict[str, float] | None = None
    seconds: float = 0.0
    warnings: list[str] = field(default_factory=list)


def _limits(cfg: Config, page: int) -> tuple[int, int, int]:
    cal = cfg.cal
    if page == COVER:
        return int(cal["cover_photos"]["min"]), int(cal["cover_photos"]["max"]), COVER_CELLS
    return int(cal["photos_per_month"]["min"]), int(cal["photos_per_month"]["max"]), MONTH_CELLS


def _cover_fallbacks(cfg: Config, photos: dict[str, Photo], cover: list[str]) -> list[str]:
    """Same rule as the solver's last resort: anyone with weight > 0 in no cover photo gets their
    portrait on the cover. Baselines don't plan for the cover, so they get this after the fact."""
    on_cover = {u for k in cover for u in photos[k].people}
    return [p.id for p in cfg.people if p.weight > 0 and p.id not in on_cover]


def _fill(cfg: Config, photos: list[Photo], order: list[int],
          pick: Callable[[int, list[Photo]], list[Photo]],
          done: Callable[[int, Photo, int], bool] | None = None) -> dict[int, list[str]]:
    """Visit pages in `order`; `pick(page, available)` proposes photos in preference order. Takes
    them while the page has photo and cell room, never reuses a photo, and always leaves enough
    photos for the later pages' minimums (so every page reaches its min). `done(page, photo, n)`
    may stop a page early once it holds n >= min photos."""
    avail = list(photos)
    pages: dict[int, list[str]] = {}
    for n, p in enumerate(order):
        lo, hi, cells = _limits(cfg, p)
        reserve = sum(_limits(cfg, q)[0] for q in order[n + 1:])
        chosen: list[Photo] = []
        free = cells
        for ph in pick(p, avail):
            if len(chosen) >= hi or len(avail) - len(chosen) - 1 < reserve:
                break
            if done and len(chosen) >= lo and done(p, ph, len(chosen)):
                break
            if ph.span <= free:
                chosen.append(ph)
                free -= ph.span
        if len(chosen) < lo:
            raise RuntimeError(f"baseline could not fill page {p}")
        taken = {ph.key for ph in chosen}
        avail = [ph for ph in avail if ph.key not in taken]
        pages[p] = [ph.key for ph in chosen]
    return pages


def run_greedy(cfg: Config, manifest: dict) -> Result:
    """Months 1..12, then the cover: each page takes the remaining photos with the highest
    `rule_points` for that page that still fit, and stops adding once it has its minimum and the
    next photo would score ≤ 0. No look-ahead, no quota, no cover planning."""
    t0 = time.perf_counter()
    w = cfg.raw.get("solver_weights", {})
    known = {p.id for p in cfg.people}
    photos = load_photos(manifest)

    def pts(ph: Photo, p: int) -> float:
        return sum(rule_points(ph, p, known, w).values())

    def pick(p: int, avail: list[Photo]) -> list[Photo]:
        return sorted(avail, key=lambda ph: (-pts(ph, p), ph.key))

    pages = _fill(cfg, photos, MONTHS + [COVER], pick, done=lambda p, ph, n: pts(ph, p) <= 0)
    by_key = {ph.key: ph for ph in photos}
    res = Result(pages, _cover_fallbacks(cfg, by_key, pages[COVER]))
    res.seconds = time.perf_counter() - t0
    return res


def run_random(cfg: Config, manifest: dict, seed: int) -> Result:
    """Random page order, random photo order, a random photo count in [min, max] per page."""
    t0 = time.perf_counter()
    rng = random.Random(seed)
    photos = load_photos(manifest)
    rng.shuffle(photos)
    order = [COVER, *MONTHS]
    rng.shuffle(order)
    counts = {p: rng.randint(*_limits(cfg, p)[:2]) for p in order}

    def pick(p: int, avail: list[Photo]) -> list[Photo]:
        out, free = [], _limits(cfg, p)[2]
        for ph in avail:
            if len(out) >= counts[p]:
                break
            if ph.span <= free:
                out.append(ph)
                free -= ph.span
        return out

    pages = _fill(cfg, photos, order, pick)
    by_key = {ph.key: ph for ph in photos}
    res = Result(pages, _cover_fallbacks(cfg, by_key, pages[COVER]))
    res.seconds = time.perf_counter() - t0
    return res


def run_solver(cfg: Config, manifest: dict, time_limit: float) -> Result:
    t0 = time.perf_counter()
    alloc = solve(cfg, manifest, time_limit=time_limit)
    sec = time.perf_counter() - t0
    return Result(alloc.pages, alloc.fallbacks, alloc.targets, sec, list(alloc.warnings))


# ----------------------------------------------------------------------------- metrics

def check_hard_constraints(cfg: Config, photos: dict[str, Photo], res: Result) -> None:
    """The solver's hard constraints (spec §4), checked for every method."""
    used = [k for ks in res.pages.values() for k in ks]
    assert len(used) == len(set(used)), "photo used twice"
    assert sorted(res.pages) == [COVER, *MONTHS]
    for p, keys in res.pages.items():
        lo, hi, cells = _limits(cfg, p)
        assert lo <= len(keys) <= hi, f"page {p}: {len(keys)} photos"
        assert sum(photos[k].span for k in keys) <= cells, f"page {p}: too many cells"
    on_cover = {u for k in res.pages[COVER] for u in photos[k].people}
    for p in cfg.people:
        if p.weight > 0:
            assert p.id in on_cover or p.id in res.fallbacks, f"{p.id} not on the cover"


def month_match_ceiling(photos: dict[str, Photo]) -> int:
    """Most month-page photos that could possibly match their month: per month, as many photos taken
    in that month as fit one page (verticals first: 1 cell each, horizontals 2, at most 8 photos)."""
    total = 0
    for m in MONTHS:
        spans = sorted(ph.span for ph in photos.values() if ph.month == m)
        free = n = 0
        for sp in spans:
            if n < 8 and free + sp <= MONTH_CELLS:
                free += sp
                n += 1
        total += n
    return total


def metrics(cfg: Config, photos: dict[str, Photo], res: Result, ceiling: int) -> dict:
    w = cfg.raw.get("solver_weights", {})
    known = {p.id for p in cfg.people}
    weights = {p.id: p.weight for p in cfg.people if p.weight > 0}
    W = sum(weights.values())

    month_slots = [(m, photos[k]) for m in MONTHS for k in res.pages[m]]
    dated = [(m, ph) for m, ph in month_slots if ph.month is not None]
    hits = sum(1 for m, ph in dated if ph.month == m)
    used = [photos[k] for ks in res.pages.values() for k in ks]
    n_known = [sum(1 for u in ph.people if u in known) for ph in used]

    appearances = {u: sum(1 for ph in used if u in ph.people) for u in weights}
    total = sum(sum(1 for u in ph.people if u in weights) for ph in used)
    targets = {u: total * weights[u] / W for u in weights}
    if res.targets is not None:  # the solver reports its own targets: they must agree
        assert all(abs(targets[u] - res.targets[u]) < 1e-6 for u in weights), (targets, res.targets)
    dev = {u: appearances[u] - targets[u] for u in weights}

    on_cover = {u for k in res.pages[COVER] for u in photos[k].people}
    photo_points = sum(sum(rule_points(photos[k], p, known, w).values())
                       for p, ks in res.pages.items() for k in ks)
    quota = float(w.get("quota_weight", 2.0)) * sum(abs(d) for d in dev.values())
    return {
        "month_match_dated": hits / len(dated) if dated else float("nan"),
        "month_match_slots": hits / len(month_slots),
        "month_hits": hits,
        "month_hits_ceiling": ceiling,
        "month_match_of_ceiling": hits / ceiling if ceiling else float("nan"),
        "month_slots": len(month_slots),
        "dated_on_month_pages": len(dated),
        "fair_max_abs_dev": max(abs(d) for d in dev.values()),
        "fair_mean_abs_dev": statistics.fmean(abs(d) for d in dev.values()),
        # share of all appearances that sit with the "wrong" person: Σ|C−T| / (2 ΣC), scale-free
        "fair_share_error": sum(abs(d) for d in dev.values()) / (2 * total) if total else 0.0,
        "per_person": {u: {"appearances": appearances[u], "target": round(targets[u], 3),
                           "dev": round(dev[u], 3)} for u in weights},
        "cover_all_present": all(u in on_cover or u in res.fallbacks for u in weights),
        "cover_in_photo": sum(1 for u in weights if u in on_cover),
        "fallbacks": len(res.fallbacks),
        "people_per_photo": statistics.fmean(n_known),
        "solo_or_none_share": sum(1 for n in n_known if n <= 1) / len(n_known),
        "photos_used": len(used),
        "rare_photos_used": sum(1 for ph in used if RARE in ph.people),
        "rare_photos_available": sum(1 for ph in photos.values() if RARE in ph.people),
        "photo_points": photo_points,
        "objective": photo_points - quota - FALLBACK_PENALTY * len(res.fallbacks),
        "seconds": res.seconds,
        "warnings": len(res.warnings),
        "warning_texts": list(res.warnings),
    }


# ----------------------------------------------------------------------------- report

METHODS = ["solver", "greedy", "random"]
COLUMNS = [  # (metric key, header, format)
    ("month_match_dated", "Month match, of dated used", "{:.2f}"),
    ("month_match_slots", "Month match, of all month slots", "{:.2f}"),
    ("month_match_of_ceiling", "Month match, of achievable", "{:.2f}"),
    ("fair_max_abs_dev", "Fairness: max abs(C−T)", "{:.1f}"),
    ("fair_mean_abs_dev", "Fairness: mean abs(C−T)", "{:.1f}"),
    ("fair_share_error", "Fairness: share error", "{:.3f}"),
    ("people_per_photo", "People / photo", "{:.2f}"),
    ("solo_or_none_share", "Solo or nobody share", "{:.2f}"),
    ("photos_used", "Photos used", "{:.0f}"),
    ("fallbacks", "Cover fallbacks", "{:.1f}"),
    ("objective", "Objective", "{:.0f}"),
    ("seconds", "Time (s)", "{:.2f}"),
]


def _agg(values: list[float]) -> tuple[float, float]:
    vals = [v for v in values if v == v]  # drop NaN
    if not vals:
        return float("nan"), 0.0
    return statistics.fmean(vals), (statistics.stdev(vals) if len(vals) > 1 else 0.0)


def _cell(values: list[float], fmt: str) -> str:
    mean, sd = _agg(values)
    return f"{fmt.format(mean)} ± {fmt.format(sd)}"


def summarise(runs: list[dict]) -> dict:
    out: dict = {}
    for r in runs:
        if "metrics" in r:
            out.setdefault(r["scenario"], {}).setdefault(r["method"], []).append(r["metrics"])
    return out


def markdown(runs: list[dict], args: argparse.Namespace, wall: float) -> str:
    by = summarise(runs)
    scen = {s.name: s for s in SCENARIOS}
    L = ["# Solver eval results", "",
         f"Generated by `python evals/solver_eval.py --seeds {args.seeds} --time-limit {args.time_limit:g}`"
         f" ({len(by)} scenarios × {args.seeds} seeds × 3 methods). Cells are mean ± sample standard "
         "deviation over seeds. Timings vary run to run; everything else is deterministic for fixed seeds.",
         "", f"Total wall time of this run: {wall:.0f} s. Python {platform.python_version()}, "
         f"SciPy {scipy.__version__} (HiGHS), {platform.machine()}.", "",
         "## Scenarios", "",
         "| Scenario | Photos | Undated | P(0/1/2/3/4 people) | Horizontal | Months | Photos of Genė"
         " | About |",
         "|---|---:|---:|---|---:|---|---:|---|"]
    for name in by:
        s = scen[name]
        prof = "even" if s.months == EVEN else "seasonal" if s.months == SEASONAL else "seasonal, gaps"
        L.append(f"| {s.name} | {s.n_photos} | {s.undated:.0%} | {'/'.join(f'{p:.2f}' for p in s.people_k)}"
                 f" | {s.landscape:.0%} | {prof} | {s.rare_photos} | {s.about} |")
    L += ["", "## Results", "",
          "| Scenario | Method | " + " | ".join(h for _, h, _ in COLUMNS) + " |",
          "|---|---|" + "---:|" * len(COLUMNS)]
    for name, methods in by.items():
        for m in METHODS:
            rows = methods.get(m, [])
            if not rows:
                continue
            cells = [_cell([r[key] for r in rows], fmt) for key, _, fmt in COLUMNS]
            L.append(f"| {name} | {'**solver**' if m == 'solver' else m} | " + " | ".join(cells) + " |")
    # Per-person deviation for each scenario (solver vs greedy), averaged over seeds.
    people = [p["id"] for p in FAMILY if p["weight"] > 0]
    L += ["", "## Per-person appearances minus target (mean over seeds)", "",
          "Positive = more appearances than the weighted share, negative = fewer. "
          "Target T = (total family appearances on used photos) × weight / Σ weights, as in the solver.",
          "", "| Scenario | Method | " + " | ".join(people) + " |", "|---|---|" + "---:|" * len(people)]
    for name, methods in by.items():
        for m in METHODS:
            rows = methods.get(m, [])
            vals = [statistics.fmean(r["per_person"][u]["dev"] for r in rows) for u in people]
            L.append(f"| {name} | {m} | " + " | ".join(f"{v:+.1f}" for v in vals) + " |")
    L += ["", f"## The rare person ({RARE}, weight 0.5): her photos used, of those in the pool", "",
          "| Scenario | Available | solver | greedy | random |", "|---|---:|---:|---:|---:|"]
    for name, methods in by.items():
        avail = statistics.fmean(r["rare_photos_available"] for r in methods["solver"])
        used = [statistics.fmean(r["rare_photos_used"] for r in methods[m]) for m in METHODS]
        L.append(f"| {name} | {avail:.1f} | " + " | ".join(f"{u:.1f}" for u in used) + " |")
    L += ["", "## Solver vs greedy, per seed", "",
          "Number of (scenario, seed) pairs where the solver is better / tied / worse than greedy.", "",
          "| Metric | Better | Tied | Worse |", "|---|---:|---:|---:|"]
    pairs = {}
    for r in runs:
        if "metrics" in r:
            pairs.setdefault((r["scenario"], r["seed"]), {})[r["method"]] = r["metrics"]
    for key, header, higher in [("month_match_slots", "Month match, of all month slots", True),
                                ("fair_mean_abs_dev", "Fairness: mean abs(C−T)", False),
                                ("fair_share_error", "Fairness: share error", False),
                                ("people_per_photo", "People / photo", True),
                                ("objective", "Objective", True)]:
        b = t = wr = 0
        for d in pairs.values():
            if "solver" not in d:
                continue
            s, g = d["solver"][key], d["greedy"][key]
            if abs(s - g) < 1e-9:
                t += 1
            elif (s > g) == higher:
                b += 1
            else:
                wr += 1
        L.append(f"| {header} | {b} | {t} | {wr} |")
    solver_runs = [r for r in runs if r["method"] == "solver"]
    stopped = [r for r in solver_runs if "metrics" in r and r["metrics"]["warnings"]]
    early = len(stopped)
    failed = [r for r in solver_runs if "error" in r]
    L += ["", f"Solver runs that stopped at the {args.time_limit:g} s limit with a solution short of the "
          f"0.5% gap: {early} of {len(solver_runs)}. Runs with no solution at all: {len(failed)}"
          + (" (" + "; ".join(f"{r['scenario']} seed {r['seed']}: {r['error']}" for r in failed) + ")"
             if failed else "") + ".", ""]
    for r in stopped:
        m = r["metrics"]
        L.append(f"- {r['scenario']} seed {r['seed']}: after {m['seconds']:.1f} s: "
                 f"{'; '.join(m['warning_texts'])} (objective {m['objective']:.0f})")
    if stopped:
        L.append("")
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seeds", type=int, default=5, help="seeds per scenario (default 5)")
    ap.add_argument("--time-limit", type=float, default=30.0, help="solver time limit, s (default 30)")
    ap.add_argument("--scenario", action="append", choices=[s.name for s in SCENARIOS],
                    help="run only this scenario (repeatable)")
    ap.add_argument("--out", type=Path, default=RESULTS, help="output folder (default evals/results)")
    args = ap.parse_args(argv)

    print(f"calgen from {check_calgen_source()}/")
    t_start = time.perf_counter()
    runs: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="calgen-eval-") as tmp:
        cfg = load_config(write_config(Path(tmp)))
        for sc in SCENARIOS:
            if args.scenario and sc.name not in args.scenario:
                continue
            for seed in range(args.seeds):
                manifest = generate_pool(sc, 1000 * SCENARIOS.index(sc) + seed)
                photos = {ph.key: ph for ph in load_photos(manifest)}
                ceiling = month_match_ceiling(photos)
                results = {"greedy": run_greedy(cfg, manifest), "random": run_random(cfg, manifest, seed)}
                try:
                    results = {"solver": run_solver(cfg, manifest, args.time_limit)} | results
                except RuntimeError as exc:  # HiGHS hit the time limit before finding any allocation
                    runs.append({"scenario": sc.name, "seed": seed, "method": "solver", "error": str(exc)})
                    print(f"{sc.name:16} seed {seed}: SOLVER FAILED: {exc}", flush=True)
                for method, res in results.items():
                    check_hard_constraints(cfg, photos, res)
                    runs.append({"scenario": sc.name, "seed": seed, "method": method,
                                 "metrics": metrics(cfg, photos, res, ceiling)})
                if "solver" in results:
                    s, g = runs[-3]["metrics"], runs[-2]["metrics"]
                    print(f"{sc.name:16} seed {seed}: solver {s['seconds']:5.1f}s "
                          f"match {s['month_match_slots']:.2f} meandev {s['fair_mean_abs_dev']:.1f}"
                          f" | greedy match {g['month_match_slots']:.2f}"
                          f" meandev {g['fair_mean_abs_dev']:.1f}", flush=True)
    wall = time.perf_counter() - t_start

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "solver.md").write_text(markdown(runs, args, wall), encoding="utf-8")
    raw = {"seeds": args.seeds, "time_limit": args.time_limit, "wall_seconds": wall,
           "scenarios": [asdict(s) for s in SCENARIOS if not args.scenario or s.name in args.scenario],
           "runs": runs}
    (args.out / "solver.json").write_text(json.dumps(raw, indent=1, ensure_ascii=False) + "\n",
                                          encoding="utf-8")
    print(f"wrote {args.out / 'solver.md'} and solver.json in {wall:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
