# Held-out tests

A pytest suite for `calgen`, written by the test-writer agent from `spec.md`, the README and public
signatures. It checks changes made by implementing agents.

**Agents that implement changes must not read this folder.** If an implementer can read the tests it
is checked against, it can fit the code to them instead of to the spec. See `AGENTS.md`.

Run it from the repo root. The script prints only counts and the names of failing tests, so an
implementing agent can run it too:

```sh
scripts/heldout.sh            # everything, about 10 s (includes Chromium builds)
scripts/heldout.sh -m "not slow"
```

Expected today: 202 passed, 6 xfailed. The 6 expected failures are known gaps between spec and code
(see "Known issues" in `improvements.md`).

`FROZEN_API.txt` lists the names the suite imports. Implementers may read that one file: those names
must stay importable.
