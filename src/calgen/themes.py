"""`calgen themes`: render themes/months.js scenes (doodles.js shapes) into themes/NN.svg."""
from __future__ import annotations

import json

from .renderer import ROOT_DIR, THEMES_DIR, VENDOR_DIR


def make_themes() -> list[str]:
    from playwright.sync_api import sync_playwright

    html = (f'<!doctype html><meta charset="utf-8">'
            f'<script src="{(VENDOR_DIR / "rough.js").as_uri()}"></script>'
            f'<script src="{(THEMES_DIR / "doodles.js").as_uri()}"></script>'
            f'<script src="{(THEMES_DIR / "months.js").as_uri()}"></script>')
    page_path = ROOT_DIR / "output" / ".work" / "themes.html"
    page_path.parent.mkdir(parents=True, exist_ok=True)
    page_path.write_text(html, encoding="utf-8")
    written = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(page_path.as_uri(), wait_until="load")
        names = page.evaluate("Object.keys(MONTHS)")
        for i, name in enumerate(sorted(names)):
            svg = page.evaluate(f"make(MONTHS[{json.dumps(name)}], {1000 * (i + 1)})")
            out = THEMES_DIR / f"{name}.svg"
            out.write_text(svg + "\n", encoding="utf-8")
            written.append(out.name)
        browser.close()
    return written
