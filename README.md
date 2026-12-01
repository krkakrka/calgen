# family-calendar (`calgen`)

Generator for a 13-page A2 family wall calendar for 2027. Spec: `spec.md`.

## Setup (once)
```sh
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/playwright install chromium
```
Copy `config.example.yaml` to `config.yaml` and edit it (people, birthdays; it is gitignored). Put photos of each person in `photos/people/<id>/` (the sidebar uses
`portrait.*` if present, else the first image by name) and one photo per anniversary in `photos/anniversaries/<id>/`.

## Render one month page (milestone 1)
```sh
.venv/bin/calgen page --month 4 path/to/a.jpg path/to/b.heic path/to/c.jpg
```
Writes `output/page_04.pdf`. The HTML used to make it is in `output/.work/page_04.html`
(open it in a browser for a quick look). Photos are shown whole (never cropped), 1–9 per page.

Font: Shantell Sans (SIL Open Font License, see `fonts/`), static instances made from the
Google Fonts variable font (Chromium turns variable fonts into Type3 outlines in PDFs).
Hand-drawn lines: rough.js (MIT, `src/calgen/vendor/`).

## Scan the photo pool (milestone 2)
```sh
.venv/bin/pip install -e ".[scan]"      # once
.venv/bin/calgen scan                   # incremental; --force rebuilds and drops manual edits
```
Reads `photos/pool/`, matches faces against every image in `photos/people/<id>/`, writes
`manifest.json` and `needs_tagging.txt`. First run downloads the face model (~280 MB) to `~/.insightface/`.

## Build the whole calendar (milestone 3)
```sh
.venv/bin/pip install -e ".[solve]"     # once
.venv/bin/calgen build                  # → output/calendar_2027_A2_print.pdf + ..._report.txt
.venv/bin/calgen build --out v2          # → output/v2.pdf + output/v2_report.txt (keeps older versions)
```
Picks photos for the cover + 12 months, renders all 13 pages and prints warnings (people with few
photos, cover fallbacks, low resolution, missing sidebar photos). Tagging all photos is not required.

## Check dates & holidays
```sh
.venv/bin/calgen dates                  # all 12 month grids + holidays + family days → output/dates_2027.txt
```
Holidays live in `data/holidays_2027.yaml` (edit names/dates there).

## Backgrounds (month doodles)
Scenes are defined in `themes/months.js` using shapes from `themes/doodles.js`. After editing:
```sh
.venv/bin/calgen themes                 # → themes/00.svg (cover), themes/01.svg … 12.svg
```
Any `themes/NN.svg` can also be replaced by your own drawing (420 × 594 mm page).

## Photo priority
```sh
.venv/bin/calgen priority high IMG_1234.JPG IMG_2000.HEIC   # cool photos: strongly preferred
.venv/bin/calgen priority low  IMG_0042.JPG                 # outdated: only used if needed
.venv/bin/calgen priority normal IMG_0042.JPG               # back to normal
```
