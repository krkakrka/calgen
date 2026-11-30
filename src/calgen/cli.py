"""Command line entry point: `calgen page` (scan/build come in later milestones)."""
from __future__ import annotations

import argparse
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
    if not 1 <= len(photos) <= 9:
        print("Give 1 to 9 photos.", file=sys.stderr)
        return 2

    out_dir = cfg.root / "output"
    work = out_dir / ".work"
    work.mkdir(parents=True, exist_ok=True)
    res = month_page(cfg, args.month, photos, work)
    out_pdf = Path(args.out) if args.out else out_dir / f"page_{args.month:02d}.pdf"
    html_path = write_pdf(cfg, [res.html], work, out_pdf)
    for w in res.warnings:
        print(f"warning: {w}")
    size_mb = out_pdf.stat().st_size / 1e6
    print(f"wrote {out_pdf} ({size_mb:.1f} MB); preview HTML: {html_path}")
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

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
