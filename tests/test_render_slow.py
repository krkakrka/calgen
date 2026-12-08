"""End-to-end smoke test: one month page through headless Chromium to a PDF. Run with `pytest -m slow`."""
from __future__ import annotations

import re

import pytest
from conftest import make_image

from calgen import cli

pytestmark = pytest.mark.slow


def test_month_page_pdf(project, capsys):
    photos = [make_image(project / "picked" / f"v{i}.jpg", (600, 800), seed=200 + i) for i in range(3)]
    photos += [make_image(project / "picked" / f"h{i}.png", (800, 600), seed=300 + i) for i in range(2)]
    out = project / "output" / "march.pdf"
    # March has two birthdays, so the sidebar with portraits is rendered too
    assert cli.main(["page", "--config", str(project / "config.yaml"), "--month", "3", "--out", str(out),
                     *map(str, photos)]) == 0

    data = out.read_bytes()
    assert data.startswith(b"%PDF-")
    assert len(re.findall(rb"/Type\s*/Page\b", data)) == 1
    # A2 portrait: 420 × 594 mm = 1190.55 × 1683.78 pt
    box = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", data)
    assert box is not None
    assert float(box[1]) == pytest.approx(1190.55, abs=1.5)
    assert float(box[2]) == pytest.approx(1683.78, abs=1.5)

    work = project / "output" / ".work" / "march"
    html = (work / "march.html").read_text(encoding="utf-8")
    assert "KOVAS" in html and "Aldona" in html and "Murkis" in html
    assert html.count('class="card"') == 5
    assert sorted(p.name for p in work.glob("*.jpg")) == [
        "circle_birthday_aldona.jpg", "circle_birthday_murkis.jpg",
        "m03_0.jpg", "m03_1.jpg", "m03_2.jpg", "m03_3.jpg", "m03_4.jpg"]
    stdout = capsys.readouterr().out
    assert "low resolution" in stdout          # placeholders are tiny for A2
    assert f"wrote {out}" in stdout
