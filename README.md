# family-calendar (`calgen`)

Generator for a 13-page A2 family wall calendar for 2027. Spec: `spec.md`. Status: `STATUS.md`.

## Setup (once)
```sh
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/playwright install chromium
```
Edit `config.yaml` (people, birthdays). Put one `portrait.jpg` per person in `photos/people/<id>/`.

## Render one month page (milestone 1)
```sh
.venv/bin/calgen page --month 4 path/to/a.jpg path/to/b.heic path/to/c.jpg
```
Writes `output/page_04.pdf`. The HTML used to make it is in `output/.work/page_04.html`
(open it in a browser for a quick look). Photos are shown whole (never cropped), 1–9 per page.

Fonts: Baloo 2 and Nunito (SIL Open Font License, see `fonts/`), static instances made from
the Google Fonts variable fonts. Static instances are required: Chromium turns variable
fonts into Type3 outlines in PDFs.
