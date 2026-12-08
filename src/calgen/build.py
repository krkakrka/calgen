"""`calgen build`: solve the allocation, render 13 pages, write the allocation file and report."""
from __future__ import annotations

import json
import shutil
from collections import Counter
from pathlib import Path

from .config import Config
from .manifest import Manifest, load_manifest, manifest_path, usable
from .renderer import cover_page, month_page, write_pdf
from .report import report_path
from .report import write_report as _report  # build._report: older name
from .solver import load_allocation, solve

FEW_PHOTOS = 3   # warn when a person (weight > 0) has fewer usable pool photos than this


def _order(keys: list[str], manifest: Manifest) -> list[str]:
    """Chronological on the page; undated photos last."""
    return sorted(keys, key=lambda k: (manifest[k].get("taken_date") or "9999", k))


def build(cfg: Config, out_pdf: Path, reuse: Path | None = None,
          redo: list[int] | None = None) -> tuple[Path, list[str]]:
    """reuse: an earlier `<name>_allocation.json` → same photos on the same pages, no solving.
    redo: with reuse, pages (0 = cover, 1–12) that get freshly picked photos; the rest stay as they were."""
    path = manifest_path(cfg.root)
    if not path.exists():
        raise FileNotFoundError("manifest.json not found: run `calgen scan` first.")
    manifest = load_manifest(path)
    # Files deleted since the last scan can't be used.
    manifest = {k: v for k, v in manifest.items() if (cfg.root / k).exists()}

    warnings: list[str] = []
    per_person = Counter(u for e in usable(manifest).values() for u in e.get("people", []))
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

