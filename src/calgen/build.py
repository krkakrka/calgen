"""`calgen build`: solve the allocation, render 13 pages, write the report."""
from __future__ import annotations

import json
import shutil
from collections import Counter
from pathlib import Path

from .config import Config
from .renderer import cover_page, month_page, write_pdf
from .solver import Allocation, load_allocation, solve

FEW_PHOTOS = 3   # warn when a person (weight > 0) has fewer usable pool photos than this


def report_path(out_pdf: Path) -> Path:
    """Report sits next to the PDF and shares its name, so every version keeps its own report."""
    return out_pdf.with_name(f"{out_pdf.stem}_report.txt")


def _order(keys: list[str], manifest: dict) -> list[str]:
    """Chronological on the page; undated photos last."""
    return sorted(keys, key=lambda k: (manifest[k].get("taken_date") or "9999", k))


def build(cfg: Config, out_pdf: Path, reuse: Path | None = None,
          redo: list[int] | None = None) -> tuple[Path, list[str]]:
    """reuse: an earlier `<name>_allocation.json` → same photos on the same pages, no solving.
    redo: with reuse, pages (0 = cover, 1–12) that get freshly picked photos; the rest stay as they were."""
    manifest_path = cfg.root / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError("manifest.json not found: run `calgen scan` first.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    # Files deleted since the last scan can't be used.
    manifest = {k: v for k, v in manifest.items() if (cfg.root / k).exists()}

    warnings: list[str] = []
    usable = {k: e for k, e in manifest.items() if not e.get("exclude")}
    per_person = Counter(u for e in usable.values() for u in e.get("people", []))
    for p in cfg.people:
        n = per_person.get(p.id, 0)
        if p.weight > 0 and n < FEW_PHOTOS:
            warnings.append(f"{p.name}: only {n} photo(s) in the pool" +
                            (" — not tagged in any photo" if n == 0 else "") + "; using what there is")

    if reuse and redo:
        prev = load_allocation(cfg, manifest, reuse)
        alloc = solve(cfg, manifest, fixed={p: ks for p, ks in prev.pages.items() if p not in redo})
        alloc.warnings = [w for w in prev.warnings if "dropped" not in w or
                          not any(w.endswith(f"page {p}") for p in redo)] + alloc.warnings
    elif reuse:
        alloc = load_allocation(cfg, manifest, reuse)
    else:
        alloc = solve(cfg, manifest)
    warnings += alloc.warnings
    for u in alloc.fallbacks:
        name = next(p.name for p in cfg.people if p.id == u)
        warnings.append(f"{name}: not in any cover photo → portrait shown on the cover instead")

    out_dir = out_pdf.parent
    work = out_dir / ".work" / out_pdf.stem
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    pages = []
    cov = cover_page(cfg, [cfg.root / k for k in _order(alloc.pages[0], manifest)], alloc.fallbacks, work)
    warnings += cov.warnings
    pages.append(cov.html)
    for m in range(1, 13):
        res = month_page(cfg, m, [cfg.root / k for k in _order(alloc.pages[m], manifest)], work)
        warnings += res.warnings
        pages.append(res.html)
    write_pdf(cfg, pages, work, out_pdf)

    size_mb = out_pdf.stat().st_size / 1e6
    if size_mb > 50:
        warnings.append(f"PDF is {size_mb:.1f} MB (> 50 MB upload limit): lower print_dpi or jpeg_quality")
    (out_dir / f"{out_pdf.stem}_allocation.json").write_text(
        json.dumps({str(p): ks for p, ks in alloc.pages.items()}
                   | {"cover_fallbacks": alloc.fallbacks, "seed": cfg.seed},
                   indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _report(cfg, manifest, alloc, warnings, size_mb, report_path(out_pdf))
    return out_pdf, warnings


def _report(cfg: Config, manifest: dict, alloc: Allocation, warnings: list[str], size_mb: float,
            path: Path) -> None:
    names = {p.id: p.name for p in cfg.people}
    used = {k for ks in alloc.pages.values() for k in ks}
    usable = [k for k, e in manifest.items() if not e.get("exclude")]
    L = [f"Calendar {cfg.year} — allocation report", "",
         f"PDF size: {size_mb:.1f} MB", f"Photos used: {len(used)} of {len(usable)} usable "
         f"({len(usable) - len(used)} unused, {len(manifest) - len(usable)} excluded)", ""]

    if warnings:
        L += ["WARNINGS"] + [f"  - {w}" for w in warnings] + [""]

    L += ["APPEARANCES PER PERSON (months / cover / total vs target)"]
    for p in cfg.people:
        months = sum(1 for m in range(1, 13) for k in alloc.pages[m] if p.id in manifest[k]["people"])
        cover = sum(1 for k in alloc.pages[0] if p.id in manifest[k]["people"])
        extra = " + portrait on cover" if p.id in alloc.fallbacks else ""
        tgt = alloc.targets.get(p.id)
        tgt_s = f"{tgt:5.1f}" if tgt is not None else "  — (weight 0)"
        L.append(f"  {p.name:12} {months:3d} / {cover:2d} / {months + cover:3d}  target {tgt_s}{extra}")
    L.append("")

    dated = [k for m in range(1, 13) for k in alloc.pages[m] if manifest[k].get("taken_month")]
    hits = [k for m in range(1, 13) for k in alloc.pages[m] if manifest[k].get("taken_month") == m]
    month_total = sum(len(alloc.pages[m]) for m in range(1, 13))
    L += [f"MONTH MATCH: {len(hits)} of {month_total} month photos were taken in that month "
          f"({len(dated)} have a date at all)", ""]
    review = [k for k in used if manifest[k].get("needs_review")]
    L += [f"Used photos still flagged needs_review: {len(review)}", ""]

    L += ["PAGES (photo: points per rule)"]
    for page in range(13):
        title = "Cover" if page == 0 else f"Month {page:02d}"
        L.append(f"  {title}:")
        for k in alloc.pages[page]:
            pts = alloc.scores[k]
            who = ", ".join(names.get(u, u) for u in manifest[k]["people"]) or "—"
            detail = " ".join(f"{r}={v:+g}" for r, v in pts.items() if v)
            L.append(f"    {Path(k).name:40} [{who}]  {detail}  = {sum(pts.values()):+g}")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
