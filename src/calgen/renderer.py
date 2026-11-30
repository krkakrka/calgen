"""HTML/CSS page generation and PDF export via Playwright (Chromium).

Everything is positioned in millimetres on a fixed A2 page.
"""
from __future__ import annotations

import html
from dataclasses import dataclass, field
from pathlib import Path

from . import calendar_lt
from .config import Config
from .holidays_lt import holidays
from .images import oriented_size, prepare_photo, prepare_portrait
from .layout import build_grid

FONTS_DIR = Path(__file__).resolve().parents[2] / "fonts"

CARD_BORDER_MM = 3.0
COLLAGE_GAP_MM = 6.0
PORTRAIT_MIN_MM = 34.0
PORTRAIT_MAX_MM = 60.0
SIDEBAR_SHARE = 0.22       # of usable width, when a month has birthdays/anniversaries
SECTION_GAP_MM = 10.0      # between collage and calendar
LOW_DPI = 180


@dataclass
class Geometry:
    page_w: float
    page_h: float
    top: float
    margin: float

    @classmethod
    def from_config(cls, cfg: Config) -> "Geometry":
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
                      max_tilt=float(cfg.cal.get("max_tilt_deg", 5)), seed=seed, max_rows=max_rows)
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
                f'<div class="card" style="transform:rotate({c.tilt_deg}deg)">'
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
                inner.append(f'<div class="num badge">{d.day}</div>')
            else:
                inner.append(f'<div class="num">{d.day}</div>')
            inner.append('<div class="spacer"></div>')
            for fd in fdays.get(d.day, []):
                inner.append(f'<div class="bday {fd.kind}">{html.escape(fd.label)}</div>')
            if d in hol:
                inner.append(f'<div class="hol">{html.escape(hol[d])}</div>')
            cells.append(f'<div class="{" ".join(cls)}">{"".join(inner)}</div>')
    return (
        f'<div class="grid-wrap" style="left:{_mm(x0)};top:{_mm(y0)};width:{_mm(w)};height:{_mm(h)}">'
        f'<div class="mhead" style="height:{_mm(header_h)}">'
        f'<span class="mname">{calendar_lt.MONTHS[month - 1]}</span>'
        f'<span class="year">{year}</span></div>'
        f'<div class="grid" style="grid-template-rows:{_mm(wd_h)} repeat({len(weeks)}, {_mm(row_h)})">'
        + "".join(cells) + "</div></div>"
    )


def _sidebar(cfg: Config, month: int, x0: float, y0: float, w: float, h: float,
             work: Path) -> RenderResult:
    res = RenderResult("")
    dpi, q = int(cfg.cal["print_dpi"]), int(cfg.cal["jpeg_quality"])
    days = cfg.family_days(month)
    # Circles as large as the column allows: title ~20 mm, each entry = circle + ~16 mm for pill/gaps.
    d_mm = min(PORTRAIT_MAX_MM, w - 6, (h - 20) / len(days) - 16)
    d_mm = max(PORTRAIT_MIN_MM, d_mm)
    entries = []
    for fd in days:
        if fd.photo.exists():
            out = work / f"circle_{fd.kind}_{fd.key}.jpg"
            eff = prepare_portrait(fd.photo, d_mm, dpi, q, out)
            if eff < LOW_DPI:
                res.warnings.append(f"low resolution: photo for {fd.label} prints at {eff:.0f} DPI")
            face = f'<img class="portrait" src="{out.name}" style="width:{_mm(d_mm)};height:{_mm(d_mm)}">'
        else:
            res.warnings.append(f"missing photo for {fd.label}: no image in "
                                f"{fd.photo.parent.relative_to(cfg.root)}/")
            face = (f'<div class="portrait placeholder" style="width:{_mm(d_mm)};height:{_mm(d_mm)}">'
                    f'{html.escape(fd.label[:1])}</div>')
        entries.append(
            f'<div class="person">{face}'
            f'<div class="pill {fd.kind}">{fd.day} · {html.escape(fd.label)}</div></div>'
        )
    res.html = (
        f'<div class="sidebar" style="left:{_mm(x0)};top:{_mm(y0)};width:{_mm(w)};height:{_mm(h)}">'
        f'<div class="stitle">ŠEIMOS DIENOS</div>{"".join(entries)}</div>'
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
    parts = [col.html, _grid(cfg, month, g.margin, lower_y, grid_w, lower_h)]
    if has_days:
        gap = 8.0
        sb = _sidebar(cfg, month, g.margin + grid_w + gap, lower_y,
                      g.usable_w - grid_w - gap, lower_h, work)
        res.warnings += sb.warnings
        parts.append(sb.html)
    res.html = f'<section class="page">{"".join(parts)}</section>'
    return res


def _circle(fd_photo: Path | None, label: str, d_mm: float, out: Path, cfg: Config,
            res: RenderResult) -> str:
    dpi, q = int(cfg.cal["print_dpi"]), int(cfg.cal["jpeg_quality"])
    if fd_photo is not None and fd_photo.exists():
        eff = prepare_portrait(fd_photo, d_mm, dpi, q, out)
        if eff < LOW_DPI:
            res.warnings.append(f"low resolution: photo for {label} prints at {eff:.0f} DPI")
        return f'<img class="portrait" src="{out.name}" style="width:{_mm(d_mm)};height:{_mm(d_mm)}">'
    return (f'<div class="portrait placeholder" style="width:{_mm(d_mm)};height:{_mm(d_mm)}">'
            f'{html.escape(label[:1])}</div>')


def cover_page(cfg: Config, photos: list[Path], fallback_ids: list[str], work: Path) -> RenderResult:
    """Title, photo grid (up to 3 rows / 12 cells) and, if needed, a strip of round portraits for
    people who are in none of the cover photos."""
    g = Geometry.from_config(cfg)
    res = RenderResult("")
    title = str(cfg.cal.get("title", f"{cfg.year}"))
    header_h = 0.12 * g.usable_h
    title_mm = min(40.0, g.usable_w / (0.62 * max(len(title), 1)))
    parts = [f'<div class="ctitle" style="left:{_mm(g.margin)};top:{_mm(g.top)};width:{_mm(g.usable_w)};'
             f'height:{_mm(header_h)};font-size:{_mm(title_mm)}">{html.escape(title)}</div>']

    strip_h = 0.0
    people = {p.id: p for p in cfg.people}
    fallbacks = [people[u] for u in fallback_ids if u in people]
    if fallbacks:
        d_mm = 40.0
        strip_h = d_mm + 16.0
        items = []
        for p in fallbacks:
            face = _circle(p.portrait, p.name, d_mm, work / f"cover_portrait_{p.id}.jpg", cfg, res)
            items.append(f'<div class="person">{face}<div class="pill">{html.escape(p.name)}</div></div>')
        parts.append(f'<div class="cstrip" style="left:{_mm(g.margin)};bottom:{_mm(g.margin)};'
                     f'width:{_mm(g.usable_w)};height:{_mm(strip_h)}">{"".join(items)}</div>')

    body_bottom = g.margin + (strip_h + SECTION_GAP_MM if strip_h else 0.0)
    body_h = g.page_h - g.top - header_h - SECTION_GAP_MM - body_bottom
    if photos:
        col = _collage(cfg, photos, g.margin, body_bottom, g.usable_w, body_h, cfg.seed * 100,
                       "cover", work, max_rows=3, center=True)
        res.warnings += col.warnings
        parts.append(col.html)
    res.html = f'<section class="page">{"".join(parts)}</section>'
    return res


CSS = """
/* Static (non-variable) fonts: Chromium turns variable fonts into Type3 outlines in PDFs. */
@font-face { font-family: "Baloo 2"; src: url("{fonts}/Baloo2-ExtraBold.ttf"); font-weight: 800; }
@font-face { font-family: "Nunito"; src: url("{fonts}/Nunito-Regular.ttf"); font-weight: 400; }
@font-face { font-family: "Nunito"; src: url("{fonts}/Nunito-ExtraBold.ttf"); font-weight: 800; }
@page { size: {pw}mm {ph}mm; margin: 0; }
:root {
  --ink: #2b2d42; --muted: #8d8f9e; --line: #d9d9e0; --red: #d62839;
  --weekend-bg: #fbf6ef; --pill: #ffd166; --anniv: #ffc8dd; --accent: #ff7a59;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { background: #fff; color: var(--ink); font-family: "Nunito", sans-serif; }
.page { position: relative; width: {pw}mm; height: {ph}mm; overflow: hidden;
        page-break-after: always; background: #fff; }
.collage { position: absolute; display: flex; flex-direction: column; }
.photo-row { display: grid; justify-content: center; }
.cell-slot { display: flex; align-items: center; justify-content: center; }
.card { background: #fff; padding: 3mm; border: 0.25mm solid #cfcfd6;
        transform-origin: center; box-shadow: none; }
.card img { display: block; }
.grid-wrap { position: absolute; display: flex; flex-direction: column; }
.mhead { display: flex; align-items: center; gap: 5mm; }
.mname { font-family: "Baloo 2"; font-weight: 800; font-size: 22mm; line-height: 1;
         letter-spacing: 0.5mm; color: var(--ink); }
.year { font-family: "Baloo 2"; font-weight: 800; font-size: 7mm; color: #fff;
        background: var(--accent); border-radius: 4mm; padding: 0.6mm 3.5mm 0 3.5mm; }
.grid { display: grid; grid-template-columns: repeat(7, 1fr);
        border-top: 0.3mm solid var(--line); border-left: 0.3mm solid var(--line); }
.grid > div { border-right: 0.3mm solid var(--line); border-bottom: 0.3mm solid var(--line); }
.wd { font-weight: 800; font-size: 5mm; display: flex; align-items: center;
      justify-content: center; color: var(--muted); text-transform: uppercase; }
.wd.weekend { color: var(--red); }
.cell { padding: 1.8mm 2mm; display: flex; flex-direction: column; overflow: hidden; }
.cell.weekend { background: var(--weekend-bg); }
.num { font-weight: 800; font-size: 8.5mm; line-height: 1; }
.cell.weekend .num { color: var(--red); }
.num.badge { align-self: flex-start; background: var(--red); color: #fff !important;
             border-radius: 50%; width: 11mm; height: 11mm; display: flex;
             align-items: center; justify-content: center; font-size: 6.5mm; }
.spacer { flex: 1; }
.hol { font-weight: 800; font-size: 3.8mm; line-height: 1.15; color: var(--red); }
.bday { align-self: flex-start; font-weight: 800; font-size: 4.6mm; background: var(--pill);
        border-radius: 2mm; padding: 0.4mm 1.8mm; margin-bottom: 0.8mm; }
.sidebar { position: absolute; display: flex; flex-direction: column; align-items: center;
           gap: 6mm; padding-top: 8mm; }
.stitle { font-family: "Baloo 2"; font-weight: 800; font-size: 8mm; line-height: 1;
          color: var(--accent); text-align: center; margin-bottom: 2mm; }
.person { display: flex; flex-direction: column; align-items: center; gap: 3mm; }
.portrait { border-radius: 50%; object-fit: cover;
            border: 1.5mm solid #fff; outline: 0.25mm solid #cfcfd6; }
.portrait.placeholder { background: #eee; display: flex; align-items: center;
                        justify-content: center; font-family: "Baloo 2"; font-weight: 800;
                        font-size: 14mm; color: var(--muted); }
.ctitle { position: absolute; display: flex; align-items: center; justify-content: center;
          font-family: "Baloo 2"; font-weight: 800; line-height: 1; color: var(--ink);
          text-align: center; letter-spacing: 0.5mm; }
.cstrip { position: absolute; display: flex; justify-content: center; align-items: flex-start;
          gap: 8mm; flex-wrap: wrap; }
.pill { font-weight: 800; font-size: 5mm; background: var(--pill); border-radius: 4mm;
        padding: 0.6mm 4mm; text-align: center; max-width: 100%; }
.bday.anniversary, .pill.anniversary { background: var(--anniv); }
"""


def write_pdf(cfg: Config, pages: list[str], work: Path, out_pdf: Path) -> Path:
    from playwright.sync_api import sync_playwright

    g = Geometry.from_config(cfg)
    css = (CSS.replace("{fonts}", FONTS_DIR.as_uri())
              .replace("{pw}", f"{g.page_w:g}").replace("{ph}", f"{g.page_h:g}"))
    doc = (f'<!doctype html><html lang="lt"><head><meta charset="utf-8">'
           f"<style>{css}</style></head><body>{''.join(pages)}</body></html>")
    html_path = work / (out_pdf.stem + ".html")
    html_path.write_text(doc, encoding="utf-8")
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(html_path.as_uri(), wait_until="load")
        page.evaluate("document.fonts.ready")
        page.pdf(path=str(out_pdf), width=f"{g.page_w}mm", height=f"{g.page_h}mm",
                 print_background=True, prefer_css_page_size=True)
        browser.close()
    return html_path
