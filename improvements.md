# Improvements (after v1)

Deferred from the v1 spec. Roughly by value. (Freezing pages is done: `build --from … --redo`.)

- **Smarter arrow routing**: avoid arrows crossing each other on months with several far-apart family days.
- **Face-centred cropping** (`max_crop` > 0): crop photos a little to fill rows better, centred on face boxes.
- **Dates for undated photos** (~58% of the pool): v1 lets them go in any month. Fix: export the album
  via Google Takeout (sidecar `.json` dates are already read by `scan`) or set `taken_month` by hand.
- **Review web page** (`calgen review`): thumbnails of flagged photos, a checkbox per person, and
  buttons for favourite / exclude, saving to `manifest.json`. Replaces hand-editing JSON.
- **Must-include / pin to month**: guarantee a photo, optionally on a chosen month.
- **Portrait/landscape mix bonus** per page (if grid pages look monotonous).
- **Near-duplicate filter**: avoid two burst shots of the same moment on one page.
- **`UŽRAŠAI` notes column** on months with no birthdays instead of a full-width grid.
- **Commemorative days** (atmintinos dienos) as grey labels.
- **Face clustering**: group unknown faces so a whole cluster is labelled at once.
- **Rescan detection by file hash** instead of path, so renamed/edited files are handled.
- **`scan --rematch`**: re-run face matching on existing photos after adding new reference photos,
  without losing manual edits (today only `--force` does that, and it wipes edits).

## Known issues

Checked against the code on the `docs` branch.

- `load_config` accepts impossible dates such as `13-01` or `02-30` for birthdays and anniversaries.
- The spec says `build` prints how many photos are still flagged for review; it only writes a count to the report, and only for used photos.
- `load_allocation` accepts a hand-edited allocation file that lists the same photo on two pages.
- `build --from … --redo N` can warn that an excluded photo was "kept" on a page that was in fact re-picked.
- A manifest entry with `"people": null` crashes `build`.
- Solver: the fairness term does not share unavoidable surplus between people, and it can leave unused photos of a person who is far below target (see [`evals/README.md`](evals/README.md)).
