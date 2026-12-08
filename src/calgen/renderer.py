"""HTML/CSS page generation and PDF export via Playwright (Chromium).

Everything is positioned in millimetres on a fixed A2 page.
"""
from __future__ import annotations

import html
import math
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from . import calendar_lt
from .config import Config
from .holidays_lt import holidays
from .images import oriented_size, prepare_photo, prepare_portrait
from .layout import COLS, build_grid, cells_needed
from .paths import FONTS_DIR, STATIC_DIR, THEMES_DIR, VENDOR_DIR

CARD_BORDER_MM = 3.0
COLLAGE_GAP_MM = 6.0
PORTRAIT_MIN_MM = 28.0
PORTRAIT_MAX_MM = 60.0
SIDEBAR_SHARE = 0.22       # of usable width, when a month has birthdays/anniversaries
SECTION_GAP_MM = 10.0      # between collage and calendar
LOW_DPI = 180
TITLE_TILT_DEG = 3         # cover title sticker


@dataclass
class Geometry:
    page_w: float
    page_h: float
    top: float
    margin: float

    @classmethod
    def from_config(cls, cfg: Config) -> Geometry:
        c = cfg.cal
        return cls(float(c["page_width_mm"]), float(c["page_height_mm"]),
                   float(c["top_binding_margin_mm"]), float(c["margin_mm"]))

    @property
    def usable_w(self) -> float:
        return self.page_w - 2 * self.margin

    @property
    def usable_h(self) -> float:
        return self.page_h - self.top - self.margin


@dataclass
class RenderResult:
    html: str
    warnings: list[str] = field(default_factory=list)
    height: float = 0.0


def _mm(v: float) -> str:
    return f"{v:.2f}mm"


def _collage(cfg: Config, photos: list[Path], x0: float, bottom: float, w: float, max_h: float,
             seed: int, prefix: str, work: Path, max_rows: int = 2,
             center: bool = False) -> RenderResult:
    """Photo grid anchored `bottom` mm above the page's bottom edge (or centred vertically in the
    max_h box above `bottom` if center=True). res.height = height actually used (≤ max_h)."""
    res = RenderResult("")
    ars = [sw / sh for sw, sh in (oriented_size(p) for p in photos)]
    grid = build_grid(ars, w, max_h, border=CARD_BORDER_MM, gap=COLLAGE_GAP_MM,
                      max_tilt=float(cfg.cal.get("max_tilt_deg", 5)),
                      max_grow=float(cfg.cal.get("max_grow", 0.10)), seed=seed, max_rows=max_rows)
    if center:
        bottom += (max_h - grid.height) / 2
    dpi, q = int(cfg.cal["print_dpi"]), int(cfg.cal["jpeg_quality"])
    rows_html = []
    for row in grid.rows:
        cells = []
        for c in row:
            src = photos[c.index]
            out = work / f"{prefix}_{c.index}.jpg"
            eff = prepare_photo(src, c.photo_w, c.photo_h, dpi, q, out)
            if eff < LOW_DPI:
                res.warnings.append(f"low resolution: {src.name} prints at {eff:.0f} DPI (< {LOW_DPI})")
            cells.append(
                f'<div class="cell-slot" style="grid-column:span {c.span}">'
                f'<div class="card" data-sketch="box" data-width="0.8" '
                f'style="transform:rotate({c.tilt_deg}deg)">'
                f'<img src="{out.name}" style="width:{_mm(c.photo_w)};height:{_mm(c.photo_h)}">'
                f"</div></div>"
            )
        units = sum(c.span for c in row)
        rows_html.append(
            f'<div class="photo-row" style="grid-template-columns:repeat({units}, {_mm(grid.col_w)});'
            f'grid-template-rows:{_mm(grid.row_h)};column-gap:{_mm(grid.gap)}">'
            + "".join(cells) + "</div>"
        )
    res.height = grid.height
    res.html = (
        f'<div class="collage" style="left:{_mm(x0)};bottom:{_mm(bottom)};width:{_mm(w)};'
        f'height:{_mm(grid.height)};padding:{_mm(grid.pad_y)} {_mm(grid.pad_x)};row-gap:{_mm(grid.gap)}">'
        + "".join(rows_html) + "</div>"
    )
    return res


def _grid(cfg: Config, month: int, x0: float, y0: float, w: float, h: float) -> str:
    year = cfg.year
    hol = holidays(year)
    fdays: dict[int, list] = {}
    for fd in cfg.family_days(month):
        fdays.setdefault(fd.day, []).append(fd)
    weeks = calendar_lt.weeks(year, month)
    header_h, wd_h = 30.0, 9.0
    row_h = (h - header_h - wd_h) / len(weeks)
    cells = []
    for name in calendar_lt.WEEKDAYS:
        weekend = " weekend" if name in ("Št", "Sk") else ""
        cells.append(f'<div class="wd{weekend}">{name}</div>')
    for week in weeks:
        for col, d in enumerate(week):
            if d is None:
                cells.append('<div class="cell empty"></div>')
                continue
            cls = ["cell"]
            if col >= 5:
                cls.append("weekend")
            inner = []
            if d in hol:
                cls.append("holiday")
                inner.append(f'<div class="num badge" data-sketch="badge" data-fill="#e63946">{d.day}</div>')
            else:
                inner.append(f'<div class="num">{d.day}</div>')
            inner.append('<div class="spacer"></div>')
            for fd in fdays.get(d.day, []):
                fill = "#ffc8dd" if fd.kind == "anniversary" else "#ffd166"
                inner.append(f'<div class="bday {fd.kind}" id="{_tag_id(month, fd)}" data-sketch="tag" '
                             f'data-fill="{fill}">{html.escape(fd.label)}</div>')
            if d in hol:
                inner.append(f'<div class="hol">{html.escape(hol[d])}</div>')
            cells.append(f'<div class="{" ".join(cls)}">{"".join(inner)}</div>')
    return (
        f'<div class="grid-wrap" style="left:{_mm(x0)};top:{_mm(y0)};width:{_mm(w)};height:{_mm(h)}">'
        f'<div class="mhead" style="height:{_mm(header_h)}">'
        f'<span class="mname">{calendar_lt.MONTHS[month - 1]}</span>'
        f'<span class="year" data-sketch="tag" data-fill="#ff7a59">{year}</span></div>'
        f'<div class="grid" data-sketch="grid" data-width="0.8" '
        f'style="grid-template-rows:{_mm(wd_h)} repeat({len(weeks)}, {_mm(row_h)})">'
        + "".join(cells) + "</div></div>"
    )


def _tag_id(month: int, fd) -> str:
    """Element id of a family day's tag in the grid (target of the sidebar arrow)."""
    return f"t{month:02d}-{fd.kind}-{fd.key}"


def _sidebar(cfg: Config, month: int, x0: float, y0: float, w: float, h: float,
             work: Path) -> RenderResult:
    res = RenderResult("")
    dpi, q = int(cfg.cal["print_dpi"]), int(cfg.cal["jpeg_quality"])
    days = cfg.family_days(month)
    # Each entry = circle + ~24 mm (pill, gaps, wobble of the sketch outline).
    d_mm = min(PORTRAIT_MAX_MM, w - 10, (h - 6) / len(days) - 24)
    d_mm = max(PORTRAIT_MIN_MM, d_mm)
    entries = []
    for fd in days:
        if fd.photo.exists():
            out = work / f"circle_{fd.kind}_{fd.key}.jpg"
            eff = prepare_portrait(fd.photo, d_mm, dpi, q, out)
            if eff < LOW_DPI:
                res.warnings.append(f"low resolution: photo for {fd.label} prints at {eff:.0f} DPI")
            face = (f'<div class="ring" data-sketch="circle" data-width="0.9" '
                    f'data-arrow-to="{_tag_id(month, fd)}" '
                    f'style="width:{_mm(d_mm)};height:{_mm(d_mm)}"><img src="{out.name}"></div>')
        else:
            res.warnings.append(f"missing photo for {fd.label}: no image in "
                                f"{fd.photo.parent.relative_to(cfg.root)}/")
            face = (f'<div class="ring placeholder" data-sketch="circle" '
                    f'data-arrow-to="{_tag_id(month, fd)}" style="width:{_mm(d_mm)};height:{_mm(d_mm)}">'
                    f'{html.escape(fd.label[:1])}</div>')
        entries.append(
            f'<div class="person">{face}'
            f'<div class="pill {fd.kind}" data-sketch="tag" '
            f'data-fill="{"#ffc8dd" if fd.kind == "anniversary" else "#ffd166"}">'
            f'{fd.day} · {html.escape(fd.label)}</div></div>'
        )
    res.html = (
        f'<div class="sidebar" style="left:{_mm(x0)};top:{_mm(y0)};width:{_mm(w)};height:{_mm(h)}">'
        f'{"".join(entries)}</div>'
    )
    return res


def month_page(cfg: Config, month: int, photos: list[Path], work: Path) -> RenderResult:
    g = Geometry.from_config(cfg)
    res = RenderResult("")
    collage_max_h = 0.49 * g.usable_h
    # Photo grid at the bottom of the page; the calendar + sidebar take everything above it.
    col = _collage(cfg, photos, g.margin, g.margin, g.usable_w, collage_max_h,
                   cfg.seed * 100 + month, f"m{month:02d}", work)
    res.warnings += col.warnings
    lower_y = g.top
    lower_h = g.usable_h - col.height - SECTION_GAP_MM

    has_days = bool(cfg.family_days(month))
    grid_w = g.usable_w * ((1 - SIDEBAR_SHARE) if has_days else 1.0)
    parts = [_background(f"{month:02d}"), col.html,
             _grid(cfg, month, g.margin, lower_y, grid_w, lower_h),
             # dashed line between calendar and photos
             f'<div data-sketch="dash-h" style="position:absolute;left:{_mm(g.margin)};'
             f'top:{_mm(lower_y + lower_h)};width:{_mm(g.usable_w)};height:{_mm(SECTION_GAP_MM)}"></div>']
    if has_days:
        gap = 8.0
        sb = _sidebar(cfg, month, g.margin + grid_w + gap, lower_y,
                      g.usable_w - grid_w - gap, lower_h, work)
        res.warnings += sb.warnings
        parts.append(sb.html)
        parts.append(f'<div data-sketch="dash-v" style="position:absolute;left:{_mm(g.margin + grid_w)};'
                     f'top:{_mm(lower_y)};width:{_mm(gap)};height:{_mm(lower_h)}"></div>')
    res.html = f'<section class="page">{"".join(parts)}</section>'
    return res


def _background(name: str) -> str:
    """Full-page decorative layer from themes/<name>.svg (inlined so it stays vector)."""
    path = THEMES_DIR / f"{name}.svg"
    if not path.exists():
        return ""
    svg = path.read_text(encoding="utf-8")
    svg = svg[svg.find("<svg"):]  # drop any XML prolog
    return f'<div class="bg">{svg}</div>'


def cover_page(cfg: Config, photos: list[Path], fallback_ids: list[str], work: Path) -> RenderResult:
    """Title sticker in a band across the vertical middle; the photos are split into a grid above
    and a grid below it (both hugging the title), so the title never covers a photo.
    People who are in no cover photo get their portrait added as a normal photo card."""
    g = Geometry.from_config(cfg)
    res = RenderResult("")
    portraits, res.warnings = _fallback_portraits(cfg, fallback_ids)
    cards = list(photos) + portraits
    ars = [w / h for w, h in (oriented_size(c) for c in cards)]
    rows = max(4, -(-cells_needed(ars) // COLS))  # 4 rows fill the A2 page; more only if needed
    k = _split_above_title([cells_needed([a]) for a in ars], rows)

    title = str(cfg.cal.get("title", f"{cfg.year}"))
    title_mm, title_h = _title_size(title, g.usable_w)
    half = (g.usable_h - title_h - 2 * COLLAGE_GAP_MM) / 2  # height of each photo part
    parts = [_background("00")]
    if cards[:k]:  # top part: anchored just above the title
        col = _collage(cfg, cards[:k], g.margin, g.margin + half + title_h + 2 * COLLAGE_GAP_MM,
                       g.usable_w, half, cfg.seed * 100, "cover", work, max_rows=rows)
        res.warnings += col.warnings
        parts.append(col.html)
    if cards[k:]:  # bottom part: anchored just below the title
        col = _photos_below_title(cfg, cards[k:], g, half, rows, work)
        res.warnings += col.warnings
        parts.append(col.html)
    parts.append(_title_sticker(title, title_mm, g.top + half + COLLAGE_GAP_MM, title_h, g.margin))
    res.html = f'<section class="page">{"".join(parts)}</section>'
    return res


def _fallback_portraits(cfg: Config, fallback_ids: list[str]) -> tuple[list[Path], list[str]]:
    """Portrait files of the people the solver could not put on the cover with a pool photo."""
    people = {p.id: p for p in cfg.people}
    cards, warnings = [], []
    for u in fallback_ids:
        p = people.get(u)
        if p and p.portrait.exists():
            cards.append(p.portrait)
        elif p:
            warnings.append(f"{p.name}: no portrait to show on the cover either")
    return cards, warnings


def _split_above_title(spans: list[int], rows: int) -> int:
    """How many cards (in order) go above the title. The top part gets rows // 2 rows: both parts
    must fit their rows; otherwise keep the two parts as even as possible (in cells)."""
    top_rows = rows // 2
    return min(range(len(spans) + 1),
               key=lambda i: (sum(spans[:i]) > top_rows * COLS or sum(spans[i:]) > (rows - top_rows) * COLS,
                              abs(sum(spans[:i]) - sum(spans[i:]))))


def _title_size(title: str, usable_w: float) -> tuple[float, float]:
    """(font size, band height) in mm: as large as fits 80% of the width, at most 34 mm; the band
    also leaves room for the sticker padding and its tilt."""
    title_mm = min(34.0, (usable_w * 0.8) / (0.6 * max(len(title), 1)))
    text_w = min(usable_w * 0.8, 0.6 * len(title) * title_mm + 24)  # + sticker padding
    title_h = title_mm * 1.05 + 10 + text_w * math.sin(math.radians(TITLE_TILT_DEG))
    return title_mm, title_h


def _photos_below_title(cfg: Config, cards: list[Path], g: Geometry, half: float, rows: int,
                        work: Path) -> RenderResult:
    """The grid is anchored at its bottom edge, so measure it first, then lift it to touch the title."""
    def place(bottom: float) -> RenderResult:
        return _collage(cfg, cards, g.margin, bottom, g.usable_w, half, cfg.seed * 100 + 50, "cover_b", work,
                        max_rows=rows)

    col = place(g.margin)
    if col.height < half - 0.5:
        col = place(g.margin + half - col.height)
    return col


def _title_sticker(title: str, title_mm: float, top: float, height: float, margin: float) -> str:
    return (f'<div class="ctitle-wrap" style="top:{_mm(top)};'
            f'height:{_mm(height)};left:{_mm(margin)};right:{_mm(margin)}">'
            f'<div class="ctitle" data-sketch="tag" data-fill="#ffffff" '
            f'style="font-size:{_mm(title_mm)};transform:rotate(-{TITLE_TILT_DEG}deg)">'
            f'{html.escape(title)}</div></div>')


CSS = """
/* Static (non-variable) fonts: Chromium turns variable fonts into Type3 outlines in PDFs. */
@font-face { font-family: "Display"; src: url("{fonts}/{display}"); }
@font-face { font-family: "Body"; src: url("{fonts}/{body}"); font-weight: 400; }
@font-face { font-family: "Body"; src: url("{fonts}/{body_bold}"); font-weight: 800; }
@page { size: {pw}mm {ph}mm; margin: 0; }
:root { --ink: #1b1b1b; --muted: #555; --red: #d62839; --weekend-bg: rgba(255, 244, 230, 0.85); }
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { background: #fff; color: var(--ink); font-family: "Body", sans-serif; }
.page { position: relative; width: {pw}mm; height: {ph}mm; overflow: hidden;
        page-break-after: always; background: #fff; }
.bg { position: absolute; inset: 0; z-index: 0; }
.bg svg { width: 100%; height: 100%; display: block; }
.collage, .grid-wrap, .sidebar { z-index: 1; }
.collage { position: absolute; display: flex; flex-direction: column; }
.photo-row { display: grid; justify-content: center; }
.cell-slot { display: flex; align-items: center; justify-content: center; }
.card { background: #fff; padding: 3mm; transform-origin: center; flex: none; }
.card img { display: block; }
.grid-wrap { position: absolute; display: flex; flex-direction: column; }
.mhead { display: flex; align-items: center; gap: 6mm; }
.mname { font-family: "Display"; font-size: 24mm; line-height: 1; letter-spacing: 0.4mm; }
.year { font-family: "Display"; font-size: 8mm; padding: 1mm 4mm 0.4mm; color: var(--ink); }
.grid { display: grid; grid-template-columns: repeat(7, 1fr); position: relative; }
.wd { font-weight: 800; font-size: 5.5mm; display: flex; align-items: center;
      justify-content: center; text-transform: uppercase; background: rgba(255,255,255,0.85); }
.wd.weekend { color: var(--red); }
.cell { padding: 1.8mm 2.2mm; display: flex; flex-direction: column; overflow: hidden;
        background: rgba(255, 255, 255, 0.82); }
.cell.empty { background: transparent; }
.cell.weekend { background: var(--weekend-bg); }
.num { font-family: "Display"; font-size: 9mm; line-height: 1; }
.cell.weekend .num { color: var(--red); }
.num.badge { align-self: flex-start; color: #fff !important; width: 12mm; height: 12mm;
             display: flex; align-items: center; justify-content: center; font-size: 7mm; }
.spacer { flex: 1; }
.hol { font-weight: 800; font-size: 3.9mm; line-height: 1.1; color: var(--red); }
.bday { align-self: flex-start; font-weight: 800; font-size: 4.6mm; padding: 0.5mm 1.8mm;
        margin-bottom: 0.8mm; }
.sidebar { position: absolute; display: flex; flex-direction: column; align-items: center;
           gap: 6mm; padding-top: 6mm; }
.stitle { font-family: "Display"; font-size: 8.5mm; line-height: 1; text-align: center;
          margin-bottom: 2mm; }
.person { display: flex; flex-direction: column; align-items: center; gap: 3.5mm; }
.ring { border-radius: 50%; position: relative; flex: none; }
.ring img { width: 100%; height: 100%; border-radius: 50%; object-fit: cover; display: block; }
.ring.placeholder { background: #eee; display: flex; align-items: center; justify-content: center;
                    font-family: "Display"; font-size: 14mm; color: var(--muted); }
.pill { font-weight: 800; font-size: 5.2mm; padding: 0.8mm 4mm; text-align: center; max-width: 100%; }
.ctitle-wrap { position: absolute; z-index: 3; display: flex; align-items: center;
               justify-content: center; pointer-events: none; }
.ctitle { font-family: "Display"; line-height: 1.05; text-align: center; padding: 6mm 12mm 4mm; white-space: nowrap;
          max-width: 80%; }
"""  # noqa: E501  (CSS text: one long declaration line, kept as is)


def fresh_work_dir(out_dir: Path, name: str) -> Path:
    """Empty out_dir/.work/<name>/ for the prepared images and HTML. One work folder per output,
    so runs never overwrite each other's images."""
    work = out_dir / ".work" / name
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    return work


def month_page_pdf(cfg: Config, month: int, photos: list[Path], out_pdf: Path) -> tuple[Path, list[str]]:
    """`calgen page`: one month page from photos picked by hand, straight to PDF (no solving).
    The work folder is always under the project's output/. Returns (preview HTML, warnings)."""
    work = fresh_work_dir(cfg.root / "output", out_pdf.stem)
    res = month_page(cfg, month, photos, work)
    html_path = write_pdf(cfg, [res.html], work, out_pdf)
    return html_path, res.warnings


def write_pdf(cfg: Config, pages: list[str], work: Path, out_pdf: Path) -> Path:
    from playwright.sync_api import sync_playwright

    g = Geometry.from_config(cfg)
    fonts = {"display": "ShantellSans-Display.ttf", "body": "ShantellSans-Body.ttf",
             "body_bold": "ShantellSans-BodyBold.ttf"} | dict(cfg.raw.get("fonts") or {})
    css = (CSS.replace("{fonts}", FONTS_DIR.as_uri())
              .replace("{display}", fonts["display"]).replace("{body}", fonts["body"])
              .replace("{body_bold}", fonts["body_bold"])
              .replace("{pw}", f"{g.page_w:g}").replace("{ph}", f"{g.page_h:g}"))
    scripts = (f'<script src="{(VENDOR_DIR / "rough.js").as_uri()}"></script>'
               f'<script src="{(STATIC_DIR / "sketch.js").as_uri()}"></script>')
    doc = (f'<!doctype html><html lang="lt"><head><meta charset="utf-8">'
           f"<style>{css}</style>{scripts}</head><body>{''.join(pages)}</body></html>")
    html_path = work / (out_pdf.stem + ".html")
    html_path.write_text(doc, encoding="utf-8")
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(html_path.as_uri(), wait_until="load")
        page.evaluate("document.fonts.ready")
        page.evaluate("window.__sketch()")  # hand-drawn outlines need final layout + fonts
        page.wait_for_function("window.__sketched === true")
        page.pdf(path=str(out_pdf), width=f"{g.page_w}mm", height=f"{g.page_h}mm",
                 print_background=True, prefer_css_page_size=True)
        browser.close()
    return html_path
