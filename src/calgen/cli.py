"""Command line entry point: `calgen page`, `calgen scan`, `calgen build`, `calgen dates`, `calgen tag`."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from .config import load_config


def cmd_page(args: argparse.Namespace) -> int:
    from .renderer import month_page, write_pdf

    cfg = load_config(args.config)
    if not 1 <= args.month <= 12:
        print("--month must be 1..12", file=sys.stderr)
        return 2
    photos = [Path(p).expanduser().resolve() for p in args.photos]
    missing = [p for p in photos if not p.exists()]
    if missing:
        print("Photo(s) not found:\n  " + "\n  ".join(map(str, missing)), file=sys.stderr)
        return 2
    from .images import oriented_size
    from .layout import CELLS, cells_needed

    need = cells_needed([w / h for w, h in (oriented_size(p) for p in photos)])
    if need > CELLS:
        print(f"Photos need {need} cells, a page has {CELLS} "
              "(horizontal photo = 2 cells, vertical = 1).", file=sys.stderr)
        return 2

    out_dir = cfg.root / "output"
    out_pdf = Path(args.out).resolve() if args.out else out_dir / f"page_{args.month:02d}.pdf"
    # One work folder per output, so runs never overwrite each other's images.
    work = out_dir / ".work" / out_pdf.stem
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    res = month_page(cfg, args.month, photos, work)
    html_path = write_pdf(cfg, [res.html], work, out_pdf)
    for w in res.warnings:
        print(f"warning: {w}")
    size_mb = out_pdf.stat().st_size / 1e6
    print(f"wrote {out_pdf} ({size_mb:.1f} MB); preview HTML: {html_path}")
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    from .manifest import manifest_path
    from .scanner import scan, summary, write_needs_tagging

    cfg = load_config(args.config)
    path = manifest_path(cfg.root)
    if args.force and path.exists():
        print("--force: rebuilding manifest.json from scratch (manual edits are discarded)")
    manifest = scan(cfg, path, force=args.force)
    n = write_needs_tagging(manifest, cfg.root / "needs_tagging.txt")
    print(summary(manifest, cfg))
    print(f"wrote manifest.json and needs_tagging.txt ({n} to check)")
    return 0


def _allocation_file(root: Path, name: str) -> Path | None:
    """`--from` accepts a bare build name (v4), a PDF path, or the _allocation.json itself."""
    p = Path(name)
    stem = p.stem.removesuffix("_allocation")
    for c in (p if p.suffix == ".json" else None, p.with_name(f"{stem}_allocation.json"),
              root / "output" / f"{stem}_allocation.json"):
        if c is not None and c.is_file():
            return c.resolve()
    return None


def cmd_build(args: argparse.Namespace) -> int:
    from .build import build, report_path

    cfg = load_config(args.config)
    redo = None
    if args.redo:
        if not args.from_build:
            print("error: --redo needs --from (the build whose other pages to keep)", file=sys.stderr)
            return 2
        try:
            redo = sorted({0 if t.strip().lower() == "cover" else int(t) for t in args.redo.split(",")})
        except ValueError:
            redo = [-1]
        if not all(0 <= p <= 12 for p in redo):
            print("error: --redo takes months 1–12 and/or 'cover', comma-separated (e.g. 11 or 3,11)",
                  file=sys.stderr)
            return 2
    reuse = None
    if args.from_build:
        reuse = _allocation_file(cfg.root, args.from_build)
        if reuse is None:
            print(f"error: no allocation file for {args.from_build!r} "
                  f"(expected output/{Path(args.from_build).stem}_allocation.json)", file=sys.stderr)
            return 1
        prev_seed = json.loads(reuse.read_text(encoding="utf-8")).get("seed")
        if args.seed is None and prev_seed is not None:
            cfg.raw["calendar"]["seed"] = prev_seed
    if args.seed is not None:
        cfg.raw["calendar"]["seed"] = args.seed
    if args.out:
        out = Path(args.out)
        if out.suffix.lower() != ".pdf":
            out = out.with_name(out.name + ".pdf")
        if not out.is_absolute() and out.parent == Path("."):
            out = cfg.root / "output" / out  # a bare name goes into output/
        out = out.resolve()
    else:
        out = cfg.root / "output" / f"calendar_{cfg.year}_A2_print.pdf"
    try:
        pdf, warnings = build(cfg, out, reuse, redo)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {pdf} ({pdf.stat().st_size / 1e6:.1f} MB)")
    print(f"report: {report_path(pdf)}")
    if reuse:
        kept = "all pages" if not redo else "all pages except " + ", ".join(
            "cover" if p == 0 else str(p) for p in redo)
        print(f"photos reused from {reuse.name} for {kept} (seed {cfg.seed})")
    if warnings:
        print(f"\n{len(warnings)} warning(s):")
        for w in warnings:
            print(f"  - {w}")
    return 0


def cmd_dates(args: argparse.Namespace) -> int:
    """Print every month grid with weekdays, holidays and family days, for checking."""
    from datetime import date

    from . import calendar_lt
    from .holidays_lt import holidays

    cfg = load_config(args.config)
    hol = holidays(cfg.year)
    lines = []
    for m in range(1, 13):
        lines.append(f"{calendar_lt.MONTHS[m - 1]} {cfg.year}")
        lines.append("  " + "  ".join(f"{d:>2}" for d in calendar_lt.WEEKDAYS))
        for week in calendar_lt.weeks(cfg.year, m):
            lines.append("  " + "  ".join(f"{d.day:>2}" if d else "  " for d in week))
        for d, name in sorted(hol.items()):
            if d.month == m:
                lines.append(f"  * {d.day:>2} {calendar_lt.WEEKDAYS[d.weekday()]}  {name}")
        for fd in cfg.family_days(m):
            wd = calendar_lt.WEEKDAYS[date(cfg.year, m, fd.day).weekday()]
            kind = "gimtadienis" if fd.kind == "birthday" else "metinės"
            lines.append(f"  ♥ {fd.day:>2} {wd}  {fd.label} ({kind})")
        lines.append("")
    text = "\n".join(lines)
    out = cfg.root / "output" / f"dates_{cfg.year}.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"(also written to {out})")
    return 0


def cmd_themes(args: argparse.Namespace) -> int:
    from .themes import make_themes

    written = make_themes()
    print(f"wrote {len(written)} background(s) to themes/: {', '.join(written)}")
    return 0


def cmd_tag(args: argparse.Namespace) -> int:
    from .tagger import tag

    return tag(load_config(args.config))


def cmd_priority(args: argparse.Namespace) -> int:
    """Set "priority" on photos, matched by file name (IMG_1234.JPG) or path."""
    from .manifest import load_manifest, manifest_path, save_manifest

    cfg = load_config(args.config)
    path = manifest_path(cfg.root)
    manifest = load_manifest(path)
    by_name: dict[str, list[str]] = {}
    for key in manifest:
        by_name.setdefault(Path(key).name.lower(), []).append(key)
    missing = []
    for item in args.photos:
        keys = by_name.get(Path(item).name.lower(), [])
        if "/" in item:  # a path: only the photo at that path
            keys = [k for k in keys if k.endswith(item.lstrip("./"))]
        if not keys:
            missing.append(item)
            continue
        for k in keys:
            manifest[k]["priority"] = args.level
            manifest[k].pop("favorite", None)
            print(f"{args.level:6}  {k}")
    save_manifest(manifest, path)
    if missing:
        print("not in manifest.json (run `calgen scan` first?): " + ", ".join(missing), file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="calgen", description="A2 family wall calendar generator")
    sub = ap.add_subparsers(dest="cmd", required=True)

    pg = sub.add_parser("page", help="render one month page from photos you pick")
    pg.add_argument("--config", default="config.yaml")
    pg.add_argument("--month", type=int, required=True)
    pg.add_argument("--out", help="output PDF (default: output/page_MM.pdf)")
    pg.add_argument("photos", nargs="+", help="photo files (JPG/PNG/HEIC)")
    pg.set_defaults(func=cmd_page)

    sc = sub.add_parser("scan", help="index photos/pool into manifest.json")
    sc.add_argument("--config", default="config.yaml")
    sc.add_argument("--force", action="store_true", help="rebuild from scratch, discarding manual edits")
    sc.set_defaults(func=cmd_scan)

    bd = sub.add_parser("build", help="pick photos for all 13 pages and write the calendar PDF")
    bd.add_argument("--config", default="config.yaml")
    bd.add_argument("--out", help="output PDF name or path; a bare name like 'v2' → output/v2.pdf "
                                  "(default: output/calendar_<year>_A2_print.pdf)")
    bd.add_argument("--seed", type=int, help="override the tilt seed")
    bd.add_argument("--from", dest="from_build", metavar="BUILD",
                    help="reuse the photo choice (and seed) of an earlier build, e.g. 'v4'; "
                         "portraits, anniversaries, labels and backgrounds are re-rendered")
    bd.add_argument("--redo", metavar="PAGES",
                    help="with --from: pick new photos only for these pages, e.g. '11', '3,11' or 'cover'")
    bd.set_defaults(func=cmd_build)

    dt = sub.add_parser("dates", help="print all month grids + holidays + family days to check them")
    dt.add_argument("--config", default="config.yaml")
    dt.set_defaults(func=cmd_dates)

    tg = sub.add_parser("tag", help="open each photo in needs_tagging.txt and type who is in it")
    tg.add_argument("--config", default="config.yaml")
    tg.set_defaults(func=cmd_tag)

    th = sub.add_parser("themes", help="render themes/months.js doodles into themes/NN.svg")
    th.set_defaults(func=cmd_themes)

    pr = sub.add_parser("priority", help="mark photos high (cool), low (outdated, fallback only) or normal")
    pr.add_argument("--config", default="config.yaml")
    pr.add_argument("level", choices=["high", "normal", "low"])
    pr.add_argument("photos", nargs="+", help="file names (IMG_1234.JPG) or paths")
    pr.set_defaults(func=cmd_priority)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
