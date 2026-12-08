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
| `cli.py` | argparse entry point (`calgen`): subcommands `scan`, `build`, `page`, `dates`, `themes`, `tag`, `priority`. Only argument checks, printing and exit codes. |
| `config.py` | Loads `config.yaml` into `Config`, `Person`, `FamilyDay`. |
| `paths.py` | Repo folders (`data/`, `fonts/`, `themes/`, `static/`, `vendor/`) and picking an image from a folder (`portrait.*` first). |
| `manifest.py` | `manifest.json` load/save (atomic, sorted) and entry helpers (`usable`, `people_of`, `width_to_height`). |
| `scanner.py` | `calgen scan`: photo dates, sizes, face matching, duplicates; writes `manifest.json` and `needs_tagging.txt`. |
| `tagger.py` | `calgen tag`: interactive loop that writes people into the manifest for photos in `needs_tagging.txt`. |
| `priority.py` | Priority levels and `calgen priority` name/path matching. |
| `solver.py` | Photo allocation: one MILP over 13 pages (SciPy / HiGHS); per-rule points; loading a saved allocation. |
| `build.py` | `calgen build`: output paths, `--from` / `--redo`, runs the solver (or reuses an allocation), renders all pages, writes the PDF, allocation file and report. |
| `report.py` | The `<name>_report.txt` written next to each PDF. |
| `layout.py` | Collage grid: row packing of horizontal and vertical photos, card sizes, seeded tilt. |
| `renderer.py` | HTML/CSS for the cover and month pages, PDF export via Playwright, and the `calgen page` path. |
| `images.py` | EXIF rotation, sRGB conversion, resize and JPEG save at print size. |
| `calendar_lt.py` | Lithuanian month and weekday names; Monday-first month grids. |
| `holidays_lt.py` | Loads public holidays from `data/holidays_<year>.yaml`. |
| `dates.py` | `calgen dates`: text listing of every month with holidays and family days. |
| `themes.py` | `calgen themes`: renders `themes/months.js` doodle scenes into `themes/NN.svg`. |

Moved in the refactor (old import paths still work): `priority_of` from `solver` to `priority`
(re-exported); `images_in` / `pick_image` from `config` to `paths` (`config.images_in` re-exported);
the report from `build` to `report` (`build.report_path` and `build._report` still importable);
manifest reads and writes from `scanner`, `tagger`, `build` and `cli` to `manifest`; the
`calgen page` rendering from `cli` to `renderer.month_page_pdf`.

Static assets: `src/calgen/static/sketch.js`, `src/calgen/vendor/rough.js`, `fonts/`, `themes/`.
`paths.py` finds `data/`, `fonts/` and `themes/` relative to the checkout, so install with `-e`.

Light commands (`page`, `dates`, `priority`, `tag`, `themes`) must not import `solver`, numpy or
scipy; a test checks this.

## Commands

```sh
python3 -m venv .venv
.venv/bin/pip install -e ".[scan,dev]"     # numpy/scipy are core; `scan` adds the face model stack
.venv/bin/playwright install chromium

pytest                          # fast tests
pytest -m slow                  # Chromium end-to-end tests
ruff check .                    # lint
mypy src                        # types
python evals/solver_eval.py     # solver vs baselines on synthetic pools (~1.5 min)
python evals/layout_eval.py     # layout geometry + golden pages; exit 1 on a regression
python scripts/make_demo.py demo  # demo project with invented people (see README)
```

Run `pytest`, `ruff check .` and `mypy src` before reporting a change as done. Run `pytest -m slow`
and `layout_eval.py` when rendering changes, and `solver_eval.py` when the solver changes.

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
   signatures. They live in `heldout/`, which implementers must not read (see below).
3. **Implementer** (`implementer`). Makes the change on a branch, against the visible `tests/`.
4. **Held-out run.** `scripts/heldout.sh` runs the held-out suite against the branch. It prints only
   pass/fail counts and the names of failing tests, never the test code.
5. **Reviewer** (`reviewer`). Reads the diff independently, with read-only tools, and reports findings.
6. **Human.** Reads the PR and merges, or not.

Why held-out tests: if the implementer can read the tests it is checked against, it can fit the code
to those tests instead of to the spec. Hidden tests measure whether the change does what the spec says.

### `heldout/` is off limits

Unless your brief says you are the test-writer, do not open, search, list, copy or quote anything in
`heldout/`, by any tool, including shell commands and `git show`. The one exception is
`heldout/FROZEN_API.txt`, the list of names that must stay importable. You may run
`scripts/heldout.sh` and use its output. Never change the script to show more.

This is a rule, backed by `.claude/settings.json` (denies reading and editing the folder in Claude
Code), `.ignore` and `.cursorignore`. Those files stop accidental reads; they are not a sandbox.

Each step's results (visible tests, held-out pass/total, reviewer findings) are logged in
`docs/agent-log.md`.
