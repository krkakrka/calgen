# AGENTS.md

Rules and map for coding agents working in this repo.

## What this is

`calgen` is a Python CLI that turns a folder of family photos into a 13-page A2 wall calendar PDF
(cover + 12 months). It recognises faces, picks photos for all pages with one MILP, renders each page
as HTML and prints it to PDF with headless Chromium. The full design is in `spec.md`.

Pipeline:

```
scan ──▶ manifest.json ──(tag / priority / hand edits)──▶ build ──▶ output/<name>.pdf
```

## Module map (`src/calgen/`)

| File | Owns |
|---|---|
| `cli.py` | argparse entry point (`calgen`); subcommands `page`, `scan`, `build`, `dates`, `themes`, `tag`, `priority`. |
| `config.py` | Loads `config.yaml` into `Config`, `Person`, `FamilyDay`; resolves portrait and anniversary images. |
| `scanner.py` | `calgen scan`: photo dates, sizes, face matching, duplicates; writes `manifest.json` and `needs_tagging.txt`. |
| `tagger.py` | `calgen tag`: interactive loop that writes people into the manifest for photos in `needs_tagging.txt`. |
| `solver.py` | Photo allocation: one MILP over 13 pages (SciPy / HiGHS); per-rule points; loading a saved allocation. |
| `build.py` | `calgen build`: runs the solver (or reuses an earlier allocation), renders all pages, writes the PDF and report. |
| `layout.py` | Collage grid: row packing of horizontal and vertical photos, card sizes, seeded tilt. |
| `renderer.py` | HTML/CSS for the cover and month pages (grid, sidebar, collage) and PDF export via Playwright. |
| `images.py` | EXIF rotation, sRGB conversion, resize and JPEG save at print size. |
| `calendar_lt.py` | Lithuanian month and weekday names; Monday-first month grids. |
| `holidays_lt.py` | Loads public holidays from `data/holidays_<year>.yaml`. |
| `themes.py` | `calgen themes`: renders `themes/months.js` doodle scenes into `themes/NN.svg`. |

Static assets: `src/calgen/static/sketch.js`, `src/calgen/vendor/rough.js`, `fonts/`, `themes/`.

## Commands

```sh
python3 -m venv .venv
.venv/bin/pip install -e ".[scan,solve,dev]"
.venv/bin/playwright install chromium

pytest          # tests
ruff check      # lint
mypy src        # types
```

Run all three before reporting a change as done.

## Conventions

- Python >= 3.11.
- Every non-empty module starts with `from __future__ import annotations`.
- Keep modules small and single-purpose. Add a new module rather than growing an unrelated one.
- A refactor that claims "no behaviour change" needs the test suite green before and after it.
- No new dependencies without a stated reason in the PR. Heavy ones go in an optional extra.
- Follow the existing style: plain functions, dataclasses, millimetres for page geometry.

## Personal data

These paths are gitignored and hold real family data:

`config.yaml`, `photos/`, `manifest.json`, `needs_tagging.txt`, `output/`, `STATUS.md`, `todos.md`

- Never commit them.
- Never quote their contents in commits, PRs, issues, logs or tests.
- Never copy them into `tests/` or fixtures.
- Tests and demos use invented people and generated placeholder images only.

## Git

- Work on a branch. Open a PR.
- Never merge to `main`. A human merges.
- No CI config in this repo.

## Agent workflow

Changes are made by a small set of agents with separate roles. Definitions are in `.claude/agents/`.

1. **Spec.** The change is described in `spec.md` (or a short brief that points to it).
2. **Test-writer** (`test-writer`). Writes held-out tests from the spec, the README and public
   signatures. They are stored outside the repo, so implementers never see them.
3. **Implementer** (`implementer`). Makes the change on a branch, against the visible `tests/`.
4. **Held-out run.** The orchestrator runs the held-out suite against the branch. It passes back only
   pass/fail counts and the names of failing tests, never the test code.
5. **Reviewer** (`reviewer`). Reads the diff independently, with read-only tools, and reports findings.
6. **Human.** Reads the PR and merges, or not.

Why held-out tests: if the implementer can read the tests it is checked against, it can fit the code
to those tests instead of to the spec. Hidden tests measure whether the change does what the spec says.

Each step's results (visible tests, held-out pass/total, reviewer findings) are logged in
`docs/agent-log.md`.
