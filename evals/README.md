# Evals

Two scripts that put numbers behind what the main README claims. Both use invented people and
generated data only; neither reads a real `config.yaml`, `manifest.json` or photo.

| Script | Measures | Time on the arm64 Mac used for the committed run |
|---|---|---|
| `solver_eval.py` | Photo allocation quality: month match, fairness, group photos, objective; solver vs two baselines | ~1.5 min (35 solves) |
| `layout_eval.py` | Collage geometry over 2000 random photo sets; pixel regression of 3 rendered pages | ~3 s |

Results of the last run are committed in [`results/`](results/): `solver.md` and `layout.md` are the
tables, the `.json` files hold the raw numbers.

## Running

From the repo root, with the project's venv (no extra dependencies; Chromium from
`playwright install chromium` is needed only for the golden pages):

```sh
python evals/solver_eval.py                  # 7 scenarios × 5 seeds, 30 s solver limit → results/solver.{md,json}
python evals/solver_eval.py --scenario tight --seeds 10 --time-limit 120
python evals/layout_eval.py                  # geometry + golden compare → results/layout.{md,json}; exit 1 on failure
python evals/layout_eval.py --update         # accept the current rendering as the new goldens
python evals/layout_eval.py --noise 5        # render 5 times, report run-to-run pixel differences
python evals/layout_eval.py --perturb        # sensitivity: render with another tilt seed, report how much differs
python evals/layout_eval.py --no-render      # geometry only, no browser
```

The scripts put this checkout's `src/` first on `sys.path` and stop if `calgen` is imported from
anywhere else (a venv may have another checkout installed in editable mode). They use only
`calgen.config.load_config`, `calgen.solver.solve` / `rule_points` / `load_photos` / `Photo`,
`calgen.layout.build_grid` and `calgen.cli.main`.

## Solver eval

### Synthetic pools

`generate_pool(scenario, seed)` writes manifest entries only (no images): size, date, people, priority.
The invented family has five people with weight > 0 and a cat:

| id | weight | how often the camera catches them |
|---|---:|---|
| aldona | 1.0 | often |
| bronius | 1.0 | less often (takes the photos) |
| dovile | 1.5 | most often |
| eimantas | 1.0 | often |
| gene | 0.5 | only in a handful of photos (the "rare person") |
| murkis | 0 (cat) | sometimes; counts as a family member for the people score, has no target |

Each scenario sets the pool size, the share of undated photos (the real first set was ~58% undated),
the distribution of family members per photo (0 to 4), the share of horizontal photos, how dated
photos spread over the months, and how many photos show the rare person. 5% of photos are marked
`priority: high` and 3% `low`. The scenarios, from easy to hard, are listed at the top of
[`results/solver.md`](results/solver.md).

Seeds are `1000 × scenario index + seed`, so every pool is the same on every run.

### Methods

- **solver**: `calgen.solver.solve(cfg, manifest, time_limit=30)` with the weights of
  `config.example.yaml`.
- **greedy**: months 1 to 12, then the cover. Each page takes the remaining photos with the highest
  `rule_points` for that page (month match + people + priority + per-photo bonus), as long as they fit,
  and stops once it has its minimum and the next photo would score ≤ 0. No look-ahead, no quota term,
  no planning for the cover.
- **random**: random page order, random photo order, a random photo count in [min, max] per page.

Both baselines honour the solver's hard constraints: each photo at most once; 4–8 photos and ≤ 8 cells
per month page; 8–16 photos and ≤ 16 cells on the cover (horizontal = 2 cells); and they always leave
enough photos for the later pages' minimums. The "everyone with weight > 0 on the cover" constraint is
met the way the solver's last resort meets it: anyone missing from the cover photos gets a fallback
portrait, which costs 50 points in the objective (as in `solver.py`). Every result of every method is
checked against these constraints before it is scored.

### Metrics

All three methods are scored by the same code (`metrics()`), not by numbers the solver reports.

| Column | Meaning |
|---|---|
| Month match, of dated used | Month-page photos taken in that month ÷ month-page photos that have a date. |
| Month match, of all month slots | Same hits ÷ all month-page photos (undated ones count as misses). Bounded by how many dated photos exist. |
| Month match, of achievable | Hits ÷ the most hits possible for that pool: per month, as many photos taken in that month as fit one page. |
| Fairness: max / mean abs(C−T) | Per person with weight > 0: appearances C (cover + months) minus target T = (total family appearances on used photos) × weight ÷ Σ weights, the solver's own target formula. In photos. |
| Fairness: share error | Σ abs(C−T) ÷ (2 × Σ C): the share of all appearances that sit with the "wrong" person. Unlike the absolute numbers it doesn't grow with the number of photos used. |
| People / photo | Mean number of recognised family members (cat included) per used photo. |
| Solo or nobody share | Used photos with 0 or 1 family member. |
| Cover fallbacks | People shown on the cover by portrait instead of a pool photo. "Everyone on the cover or a fallback" holds for every run of every method (it is asserted). |
| Objective | The solver's objective for that allocation: Σ rule points − quota_weight × Σ abs(C−T) − 50 × fallbacks. |
| Time (s) | Wall time of the allocation, including model building. |

### Reading the table

Cells are mean ± sample standard deviation over the 5 seeds. Higher is better for month match, people
per photo and objective; lower is better for the fairness columns. The per-person table shows where the
deviation sits, and the last table counts per (scenario, seed) whether the solver beat greedy.

## Layout eval

### Geometry

`build_grid` is called on 2000 seeded random photo sets (4–8 photos with aspect ratios 4:3, 3:4,
16:9, 9:16, 1:1, 3:2, 2:3 and 2.4:1, redrawn until they need ≤ 8 cells) in the month collage box,
392 × 268.5 mm (the A2 page's usable width and 49% of its usable height), with ±5° tilt and 0–10%
enlargement as in `config.example.yaml`.

- **Fill**: photo area (inside the white border) ÷ box area. "Fill of the height actually used"
  divides by the grid's own height instead (a one-row grid gives the rest to the calendar).
- **Failures**: an exception on a valid set, or a grid taller than the box.
- **Cards outside the box**: each tilted, enlarged card's bounding box is placed as the HTML places it
  (rows centred, card centred in its slot) and checked against the box, with 0.1 mm tolerance
  (the padding loop in `build_grid` stops when it changes by < 0.05 mm).
- **Over-full sets refused**: 200 sets that need > 8 cells must raise `ValueError`.

### Golden pages

`make_project()` writes a project with the invented family, generated placeholder images (gradients
and blobs, no faces), a 70-photo `manifest.json` and a fixed allocation file (10 cover photos + one
fallback portrait, 5 photos per month, tilt seed 42). `calgen build --from <allocation>` renders it
without running the solver, so a solver change can't move the goldens. The build's print HTML is then
opened in headless Chromium with print media, sketched by `sketch.js` exactly as for the PDF, and the
cover, March (two birthdays: sidebar portraits and arrows) and July (a holiday, no family days:
full-width grid) are screenshotted at half scale and downsized to 360 px wide PNGs in
[`golden/`](golden/).

A pixel "differs" if any channel moved by more than 40 of 255; a page passes if at most 0.2% of its
pixels differ. On failure the new image and a diff (changed pixels in red) go to
`results/layout_failures/` (gitignored).

## Limits

- **Synthetic data.** The pools are generated from a handful of knobs. Real libraries have bursts
  (holidays, birthdays), near-duplicates, and correlations between who is in a photo and when it was
  taken that the generator doesn't model. The numbers say how the solver behaves on these pools, not
  how a particular real calendar will turn out.
- **Face matching is not evaluated.** Every pool here has perfect, complete tags. On real photos,
  missed or wrong faces change the people score and the fairness numbers; `scan` quality would need its
  own eval with labelled photos.
- **Baselines are simple.** A smarter heuristic (e.g. greedy with a quota term and cover planning)
  would close part of the gap; the baselines show what the MILP adds over the obvious approaches, not
  over the best possible heuristic.
- **Weights are fixed** to `config.example.yaml`. The table says nothing about other weightings.
- **Geometry covers the month collage only.** The cover uses the same `build_grid` in two half-height
  boxes; its exact box depends on the title, so it is covered by the golden image instead.
- **Goldens are tied to this Chromium, font hinting and OS.** See below for the measured noise.

## What the last run found

Numbers from the committed [`results/solver.md`](results/solver.md) and
[`results/layout.md`](results/layout.md) (5 seeds, 30 s limit, 82 s wall time for the solver eval).

**The README's claims hold on these pools, with caveats.**

- *Prefers photos taken in that month:* yes. Of the dated photos the solver puts on month pages,
  93–98% (scenario means) were taken in that month; greedy manages 13–68%, random 6–11%. Measured
  against the most month matches each pool allows, the solver reaches 61–96%, greedy 13–47%. The solver
  beats greedy on month match in all 35 (scenario, seed) pairs.
- *Prefers photos with several family members:* relative to random, clearly (2.24–3.02 vs 1.42–2.45 people
  per photo). But **greedy has more people per photo than the solver in 30 of 35 pairs** (e.g. 3.27 vs
  2.86 on `realistic`). This is the weights at work, not a bug: the per-photo bonus (+2) plus a month
  match (+3) make even a dated solo photo worth +2, so the solver fills pages with more photos
  (91 vs 76 on `realistic`) and trades some group size for month match. Greedy stops at the first
  photo that scores ≤ 0 and has no month to aim for once the good dated photos are gone, so it uses
  fewer, bigger group shots.
- *Spreads people fairly:* better than both baselines on the scale-free share error (0.070–0.109 vs
  greedy 0.106–0.120), better than greedy in 34 of 35 pairs. The one loss (`solo-heavy` seed 3,
  0.0804 vs 0.0788) and the absolute max deviation, where greedy and random often look better, have the
  same cause: the rare person (Genė, weight 0.5) has only 2–12 photos while her target grows with
  every photo used, so a method that uses more photos shows a bigger absolute shortfall for her.
  Random looks fair in absolute photos only because it uses fewer, emptier photos.
- **The quota term doesn't spread the unavoidable surplus.** When one person can't reach her target,
  the others must be over theirs (deviations sum to 0). The L1 quota is indifferent to who takes the
  surplus, so it lands on whoever has the best photos: in `realistic` Aldona +6.5 and Eimantas +10.1,
  while Bronius and Dovilė sit at −0.1 and +1.0. A quadratic or max-deviation term would share it out.
- **The solver doesn't always use all of the rare person's photos.** In `easy` and `large` (12 and
  10 photos of her) it uses 8.8 and 6.8 on average while she stays ~20 appearances below target:
  quota_weight 2 per photo of deviation loses to month match and group bonuses.
- **Cover fallbacks:** the solver never needed one; greedy needed 0.4–2.4 per run on average (it fills
  the cover last, from what's left), random 0.6–1.4.
- **Speed:** mean 0.08 s (`tight`, 70 photos) to 5.17 s (`large`, 600 photos) per solve on an arm64 Mac.

**HiGHS under heavy machine load.** All solves in the committed run and in three repeat runs finished
at the 0.5% gap, and the results were identical across those four runs apart from timings. But during
development, while other jobs kept the machine's load average at 20–60 on 10 cores, two of about 290
solves came back with status "stopped early" after only ~1 s and a worse allocation (`easy` seed 4:
objective 211 instead of 884, 60 photos, month match 0.06; `solo-heavy` seed 0: 532 instead of 550),
and one (`large` seed 4, normally ~6 s)
hit the 30 s limit with no solution at all, which makes `solve()` raise. I could not reproduce either
on an idle machine (12 repeats of `easy` seed 4 all optimal in ~1.2 s), and the warning text wasn't
being recorded yet, so the cause of the 1 s early stops is unknown. The eval now records such runs
(warning text, or the exception) instead of crashing, and lists them under the results table.

**Layout.** 2000 random sets: 0 failures, 0 cards outside the box (worst overshoot 0.050 mm, the
padding loop's tolerance), all 200 over-full sets refused. Photos cover 59.9% of the collage box on
average (5th percentile 42.6%, min 31.4%); 1947 of 2000 sets use two rows.

**Rendering is deterministic.** 5 renders (each a fresh build and a fresh Chromium) and the compare
runs against the goldens, in separate processes, were pixel-identical: 0 differing pixels, max channel
difference 0, on all three pages. sketch.js seeds every rough.js shape from a fixed counter and the
tilts come from the config seed, so there is no randomness left. The 0.2% tolerance is therefore not
derived from noise on this machine; it is headroom for anti-aliasing and font-hinting differences on
another machine or Chromium version, and is far below a real change: rendering with tilt seed 43
instead of 42 changes 12.7% (cover), 9.9% (March) and 11.9% (July) of pixels (`--perturb`).
Goldens are 92 KB (cover), 89 KB (March) and 69 KB (July); build + rasterise takes ~2 s.
