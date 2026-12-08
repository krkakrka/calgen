"""`<name>_report.txt`: the text report written next to each built PDF (spec.md §5.5)."""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from .config import Config
from .manifest import Manifest, usable

if TYPE_CHECKING:  # solver pulls in scipy; the report only needs the type
    from .solver import Allocation


def report_path(out_pdf: Path) -> Path:
    """Report sits next to the PDF and shares its name, so every version keeps its own report."""
    return out_pdf.with_name(f"{out_pdf.stem}_report.txt")


def write_report(cfg: Config, manifest: Manifest, alloc: Allocation, warnings: list[str],
                 size_mb: float, path: Path) -> None:
    """Per-person appearances vs target, month-match rate, review flags and every chosen
    photo's points per rule, so the choices can be explained and the weights tuned."""
    names = {p.id: p.name for p in cfg.people}
    used = {k for ks in alloc.pages.values() for k in ks}
    usable_keys = list(usable(manifest))
    L = [f"Calendar {cfg.year} — allocation report", "",
         f"PDF size: {size_mb:.1f} MB", f"Photos used: {len(used)} of {len(usable_keys)} usable "
         f"({len(usable_keys) - len(used)} unused, {len(manifest) - len(usable_keys)} excluded)", ""]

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
