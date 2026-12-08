"""Where things live on disk: the repo's bundled folders, and image files in a photo folder."""
from __future__ import annotations

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
ROOT_DIR = PACKAGE_DIR.parents[1]        # the repo checkout (src/calgen → ../..)
DATA_DIR = ROOT_DIR / "data"              # holidays_<year>.yaml
FONTS_DIR = ROOT_DIR / "fonts"
THEMES_DIR = ROOT_DIR / "themes"          # NN.svg page backgrounds + the scripts that make them
STATIC_DIR = PACKAGE_DIR / "static"
VENDOR_DIR = PACKAGE_DIR / "vendor"

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".heic")


def images_in(folder: Path) -> list[Path]:
    """Image files directly in `folder`, sorted by name (empty if the folder doesn't exist)."""
    if not folder.is_dir():
        return []
    return sorted((f for f in folder.iterdir()
                   if f.is_file() and not f.name.startswith(".") and f.suffix.lower() in IMAGE_EXTS),
                  key=lambda f: f.name.lower())


def pick_image(folder: Path, prefer: str | None = None) -> Path:
    """The folder's photo: a file named `prefer` (any image extension) if present, else the
    first image by name. If the folder has no image, returns a placeholder path that doesn't exist."""
    files = images_in(folder)
    if prefer:
        for f in files:
            if f.stem.lower() == prefer:
                return f
    return files[0] if files else folder / "(no photo)"
