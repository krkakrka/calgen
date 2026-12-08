"""Write a demo project with invented people and placeholder photos, so `calgen build` can run
without any personal photos and without the face model.

    python scripts/make_demo.py demo            # writes demo/ and prints the build command

The project holds a config.yaml (the invented family from evals/common.py), one portrait per person,
an anniversary photo, a pool of generated placeholder images (gradients and blobs, no faces) and a
manifest.json that already says who is in each photo and when it was taken. `calgen scan` is not
needed. The pool is synthetic: people and dates come from the solver eval's pool generator.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PHOTO_SIZE = (1600, 1200)   # px, horizontal; prints at > 180 DPI in the largest month slot


def make_demo(root: Path, n_photos: int = 120, seed: int = 7,
              photo_size: tuple[int, int] = PHOTO_SIZE) -> Path:
    """Write the demo project into `root` (must not hold a config.yaml or manifest.json yet).
    `photo_size` is the (width, height) of a horizontal pool photo. Returns the config path."""
    if str(REPO / "evals") not in sys.path:
        sys.path.insert(0, str(REPO / "evals"))
    # Imported here: `common` puts this checkout's src/ on sys.path for the two eval modules.
    from common import config_dict, write_config
    from layout_eval import placeholder
    from solver_eval import MIXED, SEASONAL, Scenario, generate_pool

    for name in ("config.yaml", "manifest.json"):
        if (root / name).exists():
            raise FileExistsError(f"{root / name} already exists; pick an empty folder")
    cfg = config_dict("Demo family 2027")
    cfg_path = write_config(root, cfg)
    for n, person in enumerate(cfg["people"]):
        placeholder(root / "photos/people" / person["id"] / "portrait.jpg", (600, 600), 500 + n)
    for n, ann in enumerate(cfg["anniversaries"]):
        placeholder(root / "photos/anniversaries" / ann["id"] / "portrait.jpg", (600, 600), 600 + n)

    scenario = Scenario("demo", "demo pool", n_photos, undated=0.4, people_k=MIXED, landscape=0.4,
                        months=SEASONAL, rare_photos=6)
    manifest = generate_pool(scenario, seed)
    for i, (key, entry) in enumerate(manifest.items()):
        w, h = photo_size if entry["width"] > entry["height"] else photo_size[::-1]
        entry["width"], entry["height"] = w, h
        placeholder(root / key, (w, h), 1000 + i)
    (root / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    return cfg_path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("target", type=Path, help="folder to write the demo project into")
    ap.add_argument("--photos", type=int, default=120, help="pool size (at least 56; default 120)")
    args = ap.parse_args(argv)
    try:
        cfg_path = make_demo(args.target.resolve(), args.photos)
    except FileExistsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote a demo project with {args.photos} placeholder photos to {cfg_path.parent}")
    print("build it with:")
    print(f"  calgen build --config {cfg_path}")
    print(f"the PDF goes to {cfg_path.parent / 'output' / 'calendar_2027_A2_print.pdf'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
