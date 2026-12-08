# calgen — family wall calendar generator

`calgen` turns a folder of family photos into a print-ready, 13-page **A2 wall calendar** (cover + 12
months) with a hand-drawn look.

- **Face recognition** works out who is in each photo, using a few reference photos per person.
- **A single optimisation (MILP)** picks photos for all 13 pages at once. It prefers photos taken in that
  month and photos with several family members, and it spreads people fairly across the year.
- **Birthdays and anniversaries** appear in each month's sidebar as portraits, with hand-drawn arrows to
  their date.
- **Hand-drawn style:** Shantell Sans font, rough.js outlines, tilted photo "cards" and a doodle
  background for each month.
- **Print-ready PDF** at 300 dpi, A2 (420 × 594 mm), with a clear zone at the top for binding screws.
  It is RGB by default and can be converted to CMYK.

<p align="center">
  <img src="docs/demo-march.jpg" width="32%" alt="March page">
  <img src="docs/demo-july.jpg" width="32%" alt="July page">
  <img src="docs/demo-october.jpg" width="32%" alt="October page">
</p>
<p align="center"><sub>Demo pages built from random placeholder images and invented people, shown with English labels.</sub></p>

The calendar text is in Lithuanian (month and weekday names, weeks starting on Monday, Lithuanian public
holidays for 2027). The holidays are a data file, and the language strings live in
`src/calgen/calendar_lt.py`.

The full design is in [`spec.md`](spec.md), and ideas for later are in [`improvements.md`](improvements.md).

## How it works

```
photos/pool/ ──scan──▶ manifest.json ──(tag / priority / hand edits)──▶ build ──▶ output/calendar.pdf
                 ▲                                                        ▲
   photos/people/<id>/ (face references)                     config.yaml, data/holidays_2027.yaml, themes/
```

1. **`scan`** reads every photo in `photos/pool/` and records its date (EXIF, Google Takeout sidecar or
   file name), size and orientation. It also records who is in it (face matching) and flags duplicates.
   Everything goes into `manifest.json`. Photos it isn't sure about are listed in `needs_tagging.txt`.
2. **You** can fix tags (`calgen tag`), mark favourite or outdated photos (`calgen priority`), or edit
   `manifest.json` by hand. This step is optional.
3. **`build`** solves the photo allocation, renders every page as HTML and prints it to PDF with headless
   Chromium. It also writes a report explaining the points each page earned and any warnings.

## Requirements

- Python ≥ 3.11
- Chromium, installed through Playwright (used to render the PDF)
- Optional: Ghostscript and your print shop's ICC profile, only for CMYK output

## Setup

```sh
python3 -m venv .venv
.venv/bin/pip install -e ".[scan]"
.venv/bin/playwright install chromium
cp config.example.yaml config.yaml
```

The first `scan` downloads the insightface face model (~280 MB) to `~/.insightface/`.

## Prepare your data

```
config.yaml                      # your family: names, birthdays, anniversaries (gitignored)
photos/
├── people/<id>/                 # 1+ reference photos per person; portrait.* is used in the sidebar
├── anniversaries/<id>/          # photo per anniversary: portrait.* if present, else the first image by name
└── pool/                        # all candidate photos: JPG, PNG, HEIC (iPhone), EXIF rotation is handled
```

Your config, photos, `manifest.json` and `output/` are all gitignored, so personal data stays on your
machine.

### `config.yaml`

```yaml
calendar:
  year: 2027
  title: "Our family 2027"           # shown on the cover
  photos_per_month: {min: 4, max: 8}
  max_tilt_deg: 5                    # random card tilt, ± degrees
  color_mode: rgb                    # rgb | cmyk (needs cmyk_icc_profile)
  seed: 42                           # same seed → same layout

people:
  - id: "jonas"                      # must match photos/people/jonas/
    name: "Jonas"                    # label shown in the calendar
    birthday: "04-14"                # MM-DD
    weight: 1.0                      # share of photos: 1 normal, 0.5 half, 0 = sidebar only

anniversaries:
  - id: "jonas-ona-vestuves"         # photo in photos/anniversaries/jonas-ona-vestuves/
    date: "06-18"
    people: ["jonas", "ona"]
    # label: "Vestuvių metinės"      # optional; defaults to the people's names
```

[`config.example.yaml`](config.example.yaml) lists every option, including face-matching thresholds and
solver weights.

## Usage

```sh
calgen scan                         # index photos/pool → manifest.json + needs_tagging.txt (incremental)
calgen tag                          # step through needs_tagging.txt and type who is in each photo
calgen priority high IMG_1234.JPG   # strongly prefer a photo (also: low = fallback only, normal)
calgen dates                        # print all month grids + holidays + family days → output/dates_2027.txt
calgen build                        # → output/calendar_2027_A2_print.pdf + _report.txt + _allocation.json
calgen build --out v2               # → output/v2.pdf (keeps earlier versions)
calgen build --from v2 --out v3     # same photos as v2; re-renders portraits, anniversaries, labels, backgrounds
calgen build --from v3 --redo 11 --out v4   # new photos for November only; all other pages stay as in v3
```

Every command except `themes` takes `--config path/to/config.yaml` (default: `./config.yaml`). Run them as
`.venv/bin/calgen …` or activate the venv first.

| Command | What it does |
|---|---|
| `scan [--force]` | Index `photos/pool/`: dates, faces, duplicates. Incremental; `--force` rebuilds from scratch and discards hand edits. |
| `tag` | Open each photo listed in `needs_tagging.txt` and type person ids (`jonas, ona`), `-` for nobody, Enter to skip, `q` to quit. |
| `priority {high,normal,low} FILES…` | Set a photo's priority in the manifest. `high` = cool photos, `low` = outdated, used only when needed. |
| `build [--out NAME] [--seed N]` | Pick photos for the cover and 12 months and render the full PDF and report. Takes ~40 s for 300 photos. |
| `build --from BUILD [--redo PAGES]` | Start from an earlier build: keep its photos and tilt seed and re-render everything else. `--redo 11` (or `3,11`, `cover`) picks new photos only for those pages, around the kept ones. |
| `page --month N FILES…` | Render a single month page from photos you choose (quick layout test). |
| `dates` | Print the month grids with holidays, birthdays and anniversaries, so you can check them before printing. |
| `themes` | Re-render the month doodle backgrounds from `themes/months.js` into `themes/NN.svg`. |

### Fixing tags by hand

Each photo in `manifest.json` can be edited directly:

```json
"photos/pool/IMG_20250914_153022.jpg": {
  "people": ["jonas", "ona"],
  "needs_review": false,
  "priority": "normal",
  "exclude": false
}
```

Re-running `scan` without `--force` keeps these edits.

## Customising

- **Holidays:** `data/holidays_2027.yaml`.
- **Backgrounds:** each month's doodle scene is defined in `themes/months.js` using shapes from
  `themes/doodles.js`. After editing, run `calgen themes`. Any `themes/NN.svg` (`00` = cover) can also be
  replaced by your own 420 × 594 mm drawing.
- **Solver behaviour:** the `solver_weights` in `config.yaml`. Only their ratios matter, and the build
  report shows how many points each rule contributed.

## Evals

[`evals/`](evals/README.md) measures the solver on synthetic photo pools (invented people, 7 scenarios ×
5 seeds) against a greedy and a random baseline that honour the same hard constraints, and checks the
layout with geometry metrics and golden images of three rendered pages. Last run, means over seeds:

| Scenario | Month match¹ solver / greedy / random | Fairness share error² solver / greedy / random | People per photo solver / greedy / random | Solve time |
|---|---|---|---|---:|
| easy (300 photos, 20% undated) | 0.97 / 0.65 / 0.06 | 0.070 / 0.116 / 0.124 | 3.02 / 3.53 / 2.45 | 2.22 s |
| realistic (300, 58% undated) | 0.63 / 0.36 / 0.04 | 0.075 / 0.109 / 0.138 | 2.86 / 3.27 / 1.88 | 2.22 s |
| tight (70 photos) | 0.53 / 0.06 / 0.02 | 0.109 / 0.120 / 0.123 | 2.24 / 2.06 / 1.97 | 0.08 s |
| solo-heavy | 0.61 / 0.36 / 0.03 | 0.080 / 0.106 / 0.173 | 2.62 / 2.80 / 1.42 | 1.78 s |
| month-gaps (70% undated) | 0.46 / 0.27 / 0.03 | 0.083 / 0.116 / 0.131 | 2.88 / 3.21 / 1.94 | 2.06 s |
| landscape-heavy | 0.65 / 0.43 / 0.05 | 0.073 / 0.117 / 0.132 | 3.01 / 3.28 / 1.89 | 2.74 s |
| large (600 photos) | 0.68 / 0.49 / 0.04 | 0.075 / 0.107 / 0.141 | 2.93 / 3.42 / 2.00 | 5.17 s |

¹ Share of month-page photos taken in that month (undated photos count as misses).
² Share of all appearances that sit with the wrong person, against the weighted targets (lower is better).

The solver beats greedy on month match in all 35 runs and on fairness in 34, but greedy picks photos with more people in them: the
per-photo and month bonuses make the solver fill pages with more photos, some of them smaller groups.
Details, the full tables and the limits (synthetic data; face matching is not evaluated) are in
[`evals/README.md`](evals/README.md) and [`evals/results/`](evals/results/).

## Credits

- Font: [Shantell Sans](https://github.com/arrowtype/shantell-sans), SIL Open Font License (`fonts/`).
- Hand-drawn lines: [rough.js](https://roughjs.com), MIT (`src/calgen/vendor/`).
- Face recognition: [insightface](https://github.com/deepinsight/insightface). PDF rendering:
  [Playwright](https://playwright.dev). Solver: SciPy / HiGHS.
