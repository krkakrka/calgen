"""Layout eval: collage geometry over many random photo sets, plus golden-image regression of 3 pages.

    python evals/layout_eval.py                 # geometry + compare 3 rendered pages to evals/golden/
    python evals/layout_eval.py --update        # re-render and overwrite the goldens
    python evals/layout_eval.py --noise 3       # render 3 times and report run-to-run pixel noise
    python evals/layout_eval.py --no-render     # geometry only (no browser)

Geometry: `calgen.layout.build_grid` on seeded random photo sets sized like a month collage.
Golden: a fixed synthetic project (invented people, generated placeholder images, a fixed photo
allocation) goes through `calgen build --from <allocation>`; the build's print HTML is then rasterised
by headless Chromium (print media, same sketch step as the PDF) and compared to evals/golden/*.png.
Writes evals/results/layout.md and layout.json.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import random
import statistics
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# common must come first: it puts this checkout's src/ on sys.path.
from common import EVALS, RESULTS, check_calgen_source, config_dict, write_config

# isort: split
from calgen import cli
from calgen.layout import build_grid

GOLDEN = EVALS / "golden"
FAILURES = RESULTS / "layout_failures"   # diff images of a failed comparison (gitignored)

# Month collage box, as the renderer computes it from config.example.yaml geometry (spec §5):
# usable width 420 − 2·14 = 392 mm; collage height ≤ 49% of the usable 594 − 32 − 14 = 548 mm.
BOX_W = 392.0
BOX_H = 0.49 * 548.0
BORDER, GAP = 3.0, 6.0   # renderer.py CARD_BORDER_MM, COLLAGE_GAP_MM
# Aspect ratios people actually have: phone 4:3 both ways, 16:9 both ways, square, 3:2, panorama.
ARS = [4 / 3, 3 / 4, 4 / 3, 3 / 4, 16 / 9, 9 / 16, 1.0, 3 / 2, 2 / 3, 2.4]

# Golden pages: index in the built document -> name. March has two birthdays (sidebar + arrows),
# July has a public holiday but no family days (full-width grid).
GOLDEN_PAGES = {0: "cover", 3: "march", 7: "july"}
RASTER_W = 360                 # golden width in px (A2 aspect → 509 px tall)
PIXEL_THRESHOLD = 40           # a pixel "differs" if any channel moved by more than this (0..255)
OUTSIDE_TOL_MM = 0.1           # build_grid's padding loop converges to within 0.05 mm
DEFAULT_TOLERANCE = 0.002      # fail if more than this share of pixels differ (see evals/README.md)


# ----------------------------------------------------------------------------- geometry

def _span(ar: float) -> int:
    return 2 if ar > 1.0 else 1


def random_set(rng: random.Random) -> list[float]:
    """4..8 photos with random aspect ratios, redrawn until they fit 8 cells."""
    while True:
        ars = [rng.choice(ARS) for _ in range(rng.randint(4, 8))]
        if sum(_span(a) for a in ars) <= 8:
            return ars


def check_inside(grid, box_w: float) -> float:
    """Largest distance (mm) any tilted card sticks out of the collage box (0 = all inside).
    Mirrors the HTML: rows are centred, each card centred in its slot, then rotated."""
    worst = 0.0
    for r, row in enumerate(grid.rows):
        units = sum(c.span for c in row)
        row_w = units * grid.col_w + (units - 1) * grid.gap
        x = (box_w - row_w) / 2
        cy = grid.pad_y + r * (grid.row_h + grid.gap) + grid.row_h / 2
        for c in row:
            slot_w = c.span * grid.col_w + (c.span - 1) * grid.gap
            cx = x + slot_w / 2
            x += slot_w + grid.gap
            w, h = c.photo_w + 2 * BORDER, c.photo_h + 2 * BORDER
            t = math.radians(abs(c.tilt_deg))
            hw = (w * math.cos(t) + h * math.sin(t)) / 2
            hh = (h * math.cos(t) + w * math.sin(t)) / 2
            worst = max(worst, -(cx - hw), cx + hw - box_w, -(cy - hh), cy + hh - grid.height)
    return max(0.0, worst)


def geometry(n_sets: int, seed: int) -> dict:
    rng = random.Random(seed)
    fills, fills_used, rows, sticks, per_photo = [], [], [], [], []
    failures = 0
    for k in range(n_sets):
        ars = random_set(rng)
        try:
            g = build_grid(ars, BOX_W, BOX_H, border=BORDER, gap=GAP, max_tilt=5.0, max_grow=0.10,
                           seed=k, max_rows=2)
        except Exception:  # noqa: BLE001 - any exception on a valid set is a failure
            failures += 1
            continue
        area = sum(c.photo_w * c.photo_h for row in g.rows for c in row)
        over_h = g.height - BOX_H
        if over_h > 1e-6:
            failures += 1
        fills.append(area / (BOX_W * BOX_H))
        fills_used.append(area / (BOX_W * g.height))
        rows.append(len(g.rows))
        sticks.append(check_inside(g, BOX_W))
        per_photo.append(area / len(ars))
    # Too many cells must be refused, not silently squeezed.
    refused = 0
    for _ in range(200):
        ars = [rng.choice(ARS) for _ in range(rng.randint(5, 10))]
        while sum(_span(a) for a in ars) <= 8:
            ars.append(rng.choice([4 / 3, 16 / 9]))
        try:
            build_grid(ars, BOX_W, BOX_H, border=BORDER, gap=GAP, seed=0)
        except ValueError:
            refused += 1

    def q(v: list[float], p: float) -> float:
        return float(np.percentile(v, p))

    return {
        "sets": n_sets, "seed": seed, "failures": failures,
        "fill_mean": statistics.fmean(fills), "fill_p5": q(fills, 5), "fill_min": min(fills),
        "fill_max": max(fills),
        "fill_used_mean": statistics.fmean(fills_used), "fill_used_min": min(fills_used),
        "rows_1": rows.count(1), "rows_2": rows.count(2),
        "cards_outside_box": sum(1 for s in sticks if s > OUTSIDE_TOL_MM), "worst_outside_mm": max(sticks),
        "photo_area_mean_cm2": statistics.fmean(per_photo) / 100,
        "oversized_sets_refused": refused, "oversized_sets": 200,
    }


# ----------------------------------------------------------------------------- golden project

def placeholder(path: Path, size: tuple[int, int], seed: int) -> None:
    """A deterministic 'photo': soft two-colour gradient, a few blobs, a horizon line."""
    rng = random.Random(seed)
    w, h = size
    a = np.array([rng.randrange(60, 220) for _ in range(3)], dtype=float)
    b = np.array([rng.randrange(60, 220) for _ in range(3)], dtype=float)
    t = np.linspace(0, 1, h)[:, None, None]
    img = Image.fromarray(np.broadcast_to(a * (1 - t) + b * t, (h, w, 3)).astype(np.uint8))
    d = ImageDraw.Draw(img)
    y = rng.randrange(h // 3, 2 * h // 3)
    d.rectangle([0, y, w, h], fill=tuple(rng.randrange(40, 160) for _ in range(3)))
    for _ in range(4):
        r = rng.randrange(min(w, h) // 10, min(w, h) // 4)
        x0, y0 = rng.randrange(0, w), rng.randrange(0, h)
        d.ellipse([x0 - r, y0 - r, x0 + r, y0 + r], fill=tuple(rng.randrange(256) for _ in range(3)))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, quality=90)


def make_project(root: Path, seed: int = 42) -> Path:
    """Synthetic project: config, portraits, anniversary photo, 70 pool photos, manifest.json and a
    fixed allocation file. Returns the allocation path."""
    cfg = write_config(root, config_dict("Our family 2027"))
    people = [p["id"] for p in yaml_people(cfg)]
    for n, pid in enumerate(people):
        placeholder(root / "photos/people" / pid / "portrait.jpg", (400, 400), 500 + n)
    placeholder(root / "photos/anniversaries/aldona-bronius/portrait.jpg", (400, 400), 600)
    manifest, keys = {}, []
    for i in range(70):
        horizontal = i % 5 in (1, 3)   # 2 of every 5
        size = (480, 360) if horizontal else (360, 480)
        key = f"photos/pool/img_{i:03d}.jpg"
        placeholder(root / key, size, 1000 + i)
        manifest[key] = {"width": size[0], "height": size[1], "taken_month": None, "taken_date": None,
                         "people": [people[i % 4]], "needs_review": False, "priority": "normal",
                         "exclude": False}
        keys.append(key)
    (root / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    alloc: dict = {"0": keys[:10]}
    for m in range(1, 13):
        alloc[str(m)] = keys[10 + 5 * (m - 1): 15 + 5 * (m - 1)]
    alloc |= {"cover_fallbacks": ["gene"], "seed": seed}  # seed = card tilts and sizes
    path = root / "fixed_allocation.json"
    path.write_text(json.dumps(alloc, indent=1), encoding="utf-8")
    return path


def yaml_people(cfg_path: Path) -> list[dict]:
    import yaml

    return yaml.safe_load(cfg_path.read_text(encoding="utf-8"))["people"]


def render_pages(workdir: Path, seed: int = 42) -> tuple[dict[str, Image.Image], float]:
    """Build the synthetic project and rasterise the golden pages. Returns images and seconds."""
    from playwright.sync_api import sync_playwright

    root = workdir / "proj"
    alloc = make_project(root, seed)
    t0 = time.perf_counter()
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = cli.main(["build", "--config", str(root / "config.yaml"), "--from", str(alloc),
                         "--out", "golden"])
    if code != 0:
        raise RuntimeError(f"calgen build failed ({code}):\n{out.getvalue()}")
    html = next((root / "output").rglob("golden.html"), None)
    if html is None:
        raise RuntimeError("build wrote no golden.html (has the work folder moved?)")
    images: dict[str, Image.Image] = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(device_scale_factor=0.5, viewport={"width": 1700, "height": 2300})
        page.emulate_media(media="print")
        page.goto(html.as_uri(), wait_until="load")
        page.evaluate("document.fonts.ready")
        page.evaluate("window.__sketch()")
        page.wait_for_function("window.__sketched === true")
        sections = page.query_selector_all("section.page")
        for idx, name in GOLDEN_PAGES.items():
            png = sections[idx].screenshot(animations="disabled")
            im = Image.open(io.BytesIO(png)).convert("RGB")
            images[name] = im.resize((RASTER_W, round(RASTER_W * im.height / im.width)),
                                     Image.Resampling.LANCZOS)
        browser.close()
    return images, time.perf_counter() - t0


def compare(a: Image.Image, b: Image.Image) -> dict:
    if a.size != b.size:
        return {"same_size": False, "changed_share": 1.0, "max_diff": 255, "mean_diff": 255.0}
    d = np.abs(np.asarray(a, dtype=np.int16) - np.asarray(b, dtype=np.int16)).max(axis=2)
    return {"same_size": True, "changed_share": float((d > PIXEL_THRESHOLD).mean()),
            "max_diff": int(d.max()), "mean_diff": float(d.mean())}


def diff_image(a: Image.Image, b: Image.Image) -> Image.Image:
    d = np.abs(np.asarray(a, dtype=np.int16) - np.asarray(b, dtype=np.int16)).max(axis=2)
    base = np.asarray(a.convert("L"), dtype=np.uint8) // 3 + 170
    out = np.stack([base] * 3, axis=2)
    out[d > PIXEL_THRESHOLD] = (230, 30, 30)
    return Image.fromarray(out)


# ----------------------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sets", type=int, default=2000, help="random photo sets for geometry (default 2000)")
    ap.add_argument("--update", action="store_true", help="overwrite evals/golden/*.png")
    ap.add_argument("--no-render", action="store_true", help="geometry only, no browser")
    ap.add_argument("--noise", type=int, default=0, metavar="N",
                    help="render N times and report run-to-run differences (no golden compare)")
    ap.add_argument("--perturb", action="store_true",
                    help="sensitivity check: render with tilt seed 43 instead of 42 and report how much "
                         "differs from the goldens (should fail by a wide margin)")
    ap.add_argument("--tolerance", type=float, default=DEFAULT_TOLERANCE,
                    help=f"max share of differing pixels per page (default {DEFAULT_TOLERANCE})")
    args = ap.parse_args(argv)
    print(f"calgen from {check_calgen_source()}/")

    t0 = time.perf_counter()
    geo = geometry(args.sets, seed=7)
    geo_s = time.perf_counter() - t0
    print(f"geometry: {args.sets} sets in {geo_s:.1f} s, fill {geo['fill_mean']:.3f}, "
          f"failures {geo['failures']}, outside {geo['cards_outside_box']}")
    report: dict = {"geometry": geo, "geometry_seconds": geo_s}
    ok = geo["failures"] == 0 and geo["cards_outside_box"] == 0

    if not args.no_render:
        with tempfile.TemporaryDirectory(prefix="calgen-layout-") as tmp:
            if args.noise:
                runs = []
                for k in range(args.noise):
                    imgs, sec = render_pages(Path(tmp) / f"run{k}")
                    runs.append(imgs)
                    print(f"render {k + 1}/{args.noise}: {sec:.1f} s")
                noise = {name: [compare(runs[0][name], r[name]) for r in runs[1:]]
                         for name in GOLDEN_PAGES.values()}
                report["noise"] = noise
                for name, cmp in noise.items():
                    print(f"  {name}: " + ", ".join(f"changed {c['changed_share']:.5f} max {c['max_diff']}"
                                                     for c in cmp))
            elif args.perturb:
                imgs, _ = render_pages(Path(tmp), seed=43)
                report["perturb"] = {name: compare(Image.open(GOLDEN / f"{name}.png").convert("RGB"), im)
                                     for name, im in imgs.items()}
                for name, c in report["perturb"].items():
                    print(f"  {name} with seed 43: changed {c['changed_share']:.4f}")
            else:
                imgs, sec = render_pages(Path(tmp))
                report["render_seconds"] = sec
                print(f"render: {sec:.1f} s")
                GOLDEN.mkdir(parents=True, exist_ok=True)
                results = {}
                for name, im in imgs.items():
                    path = GOLDEN / f"{name}.png"
                    if args.update or not path.exists():
                        im.save(path, optimize=True)
                        results[name] = {"updated": True, "bytes": path.stat().st_size}
                        continue
                    cmp = compare(Image.open(path).convert("RGB"), im)
                    cmp["passed"] = cmp["same_size"] and cmp["changed_share"] <= args.tolerance
                    cmp["bytes"] = path.stat().st_size
                    results[name] = cmp
                    if not cmp["passed"]:
                        ok = False
                        FAILURES.mkdir(parents=True, exist_ok=True)
                        im.save(FAILURES / f"{name}_new.png")
                        if cmp["same_size"]:
                            old = Image.open(path).convert("RGB")
                            diff_image(old, im).save(FAILURES / f"{name}_diff.png")
                    print(f"  {name}: " + ("updated" if cmp.get("updated") else
                                           f"changed {cmp['changed_share']:.5f} (tol {args.tolerance}) "
                                           f"max {cmp['max_diff']} → {'PASS' if cmp['passed'] else 'FAIL'}"))
                report["golden"] = results
                report["tolerance"] = args.tolerance

    RESULTS.mkdir(parents=True, exist_ok=True)
    name = "layout_noise.json" if args.noise else "layout_perturb.json" if args.perturb else "layout.json"
    (RESULTS / name).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    if not args.noise and not args.perturb:
        (RESULTS / "layout.md").write_text(markdown(report, args), encoding="utf-8")
    print("OK" if ok else "FAILED")
    return 0 if ok else 1


def markdown(r: dict, args: argparse.Namespace) -> str:
    g = r["geometry"]
    n = g["sets"]
    L = ["# Layout eval results", "",
         f"Generated by `python evals/layout_eval.py` ({n} random photo sets, seed {g['seed']}).", "",
         "## Collage geometry (month page box: 392 × 268.5 mm, ≤ 2 rows, ±5° tilt, 0–10% grow)", "",
         "| Metric | Value |", "|---|---:|",
         f"| Sets (4–8 photos, ≤ 8 cells) | {n} |",
         f"| Failures (exception, or grid taller than the box) | {g['failures']} |",
         f"| Sets with a tilted card more than {OUTSIDE_TOL_MM} mm outside the box | "
         f"{g['cards_outside_box']} (worst overshoot {g['worst_outside_mm']:.3f} mm) |",
         f"| Fill: photo area / box area, mean | {g['fill_mean']:.3f} |",
         f"| Fill, 5th percentile / min / max | {g['fill_p5']:.3f} / {g['fill_min']:.3f} / "
         f"{g['fill_max']:.3f} |",
         f"| Fill of the height actually used, mean / min | {g['fill_used_mean']:.3f} / "
         f"{g['fill_used_min']:.3f} |",
         f"| Rows used: 1 / 2 | {g['rows_1']} / {g['rows_2']} |",
         f"| Mean photo area | {g['photo_area_mean_cm2']:.0f} cm² |",
         f"| Over-full sets (> 8 cells) refused with ValueError | {g['oversized_sets_refused']} of "
         f"{g['oversized_sets']} |",
         "", f"Geometry time: {r['geometry_seconds']:.1f} s.", ""]
    if "golden" in r:
        L += ["## Golden pages", "",
              f"Rendered at {RASTER_W} px wide; a pixel differs if a channel moved by > {PIXEL_THRESHOLD}; "
              f"a page passes if ≤ {r['tolerance']:.2%} of its pixels differ.", "",
              "| Page | Result | Differing pixels | Max channel diff | Golden size |",
              "|---|---|---:|---:|---:|"]
        for name, c in r["golden"].items():
            if c.get("updated"):
                L.append(f"| {name} | golden written | — | — | {c['bytes'] / 1024:.0f} KB |")
            else:
                L.append(f"| {name} | {'pass' if c['passed'] else 'FAIL'} | {c['changed_share']:.4%} | "
                         f"{c['max_diff']} | {c['bytes'] / 1024:.0f} KB |")
        L += ["", f"Build + rasterise time: {r['render_seconds']:.1f} s.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    sys.exit(main())
