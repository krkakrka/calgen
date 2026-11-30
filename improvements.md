# Improvements (after v1)

Deferred from the v1 spec. Roughly by value.

- **SVG arrows** from sidebar portraits to their date cells (hand-drawn style).
- **Face-centred cropping** (`max_crop` > 0): crop photos a little to fill rows better, centred on face boxes.
- **Dates for undated photos** (~58% of the pool): v1 lets them go in any month. Fix: export the album
  via Google Takeout (sidecar `.json` dates are already read by `scan`) or set `taken_month` by hand.
- **Review web page** (`calgen review`): thumbnails of flagged photos, a checkbox per person, and
  buttons for favourite / exclude, saving to `manifest.json`. Replaces hand-editing JSON.
- **Must-include / pin to month**: guarantee a photo, optionally on a chosen month.
- **Portrait/landscape mix bonus** per page (if grid pages look monotonous).
- **Near-duplicate filter**: avoid two burst shots of the same moment on one page.
- **Card styling**: slight corner overlap (2–4 mm), comic/hand-crafted borders, drop shadows.
- **`UŽRAŠAI` notes column** on months with no birthdays instead of a full-width grid.
- **Commemorative days** (atmintinos dienos) as grey labels.
- **Face clustering**: group unknown faces so a whole cluster is labelled at once.
- **Rescan detection by file hash** instead of path, so renamed/edited files are handled.
- **Freeze pages**: `build` saves its allocation (`output/allocation.json`); a later build can lock
  chosen pages ("keep these months, redo this one") so new photos only change unlocked pages.
- **`scan --rematch`**: re-run face matching on existing photos after adding new reference photos,
  without losing manual edits (today only `--force` does that, and it wipes edits).
