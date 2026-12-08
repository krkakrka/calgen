"""Image loading and print preparation (EXIF rotation, sRGB, resize to print size)."""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageCms, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()

MM_PER_INCH = 25.4
_SRGB = ImageCms.createProfile("sRGB")


def oriented_size(path: Path) -> tuple[int, int]:
    """Pixel size as displayed (after EXIF rotation), without decoding the image."""
    with Image.open(path) as im:
        w, h = im.size
        if im.getexif().get(0x0112) in (5, 6, 7, 8):
            w, h = h, w
    return w, h


def load_srgb(path: Path) -> Image.Image:
    """Open, apply EXIF rotation, convert to sRGB (iPhone photos are often Display P3)."""
    im: Image.Image = Image.open(path)
    im = ImageOps.exif_transpose(im)
    icc = im.info.get("icc_profile")
    if icc:
        try:
            src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            if im.mode not in ("RGB", "CMYK"):
                im = im.convert("RGB")
            im = ImageCms.profileToProfile(im, src, _SRGB, outputMode="RGB")  # type: ignore[assignment]  # None only with inPlace=True
        except (ImageCms.PyCMSError, OSError):
            im = im.convert("RGB")
    else:
        im = im.convert("RGB")
    return im


def _save(im: Image.Image, out: Path, quality: int) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=quality, optimize=True, subsampling=0)


def prepare_photo(src: Path, w_mm: float, h_mm: float, dpi: int, quality: int,
                  out: Path) -> float:
    """Resize to the printed size at `dpi` (never upscale). Returns the effective DPI."""
    im = load_srgb(src)
    target_w = round(w_mm / MM_PER_INCH * dpi)
    target_h = round(h_mm / MM_PER_INCH * dpi)
    if im.width > target_w:
        im = im.resize((target_w, target_h), Image.Resampling.LANCZOS)
    _save(im, out, quality)
    return im.width / (w_mm / MM_PER_INCH)


def prepare_portrait(src: Path, d_mm: float, dpi: int, quality: int, out: Path) -> float:
    """Centre square crop, resized to a d_mm circle at `dpi`. Returns the effective DPI."""
    im = load_srgb(src)
    side = min(im.size)
    im = ImageOps.fit(im, (side, side), Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    target = round(d_mm / MM_PER_INCH * dpi)
    if side > target:
        im = im.resize((target, target), Image.Resampling.LANCZOS)
    _save(im, out, quality)
    return im.width / (d_mm / MM_PER_INCH)
