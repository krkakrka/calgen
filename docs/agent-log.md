# Agent log

One row per step of the agent workflow described in [`AGENTS.md`](../AGENTS.md).

Each step was done by a Claude Opus subagent with a narrow brief. An orchestrator session ran the
held-out suite and passed back only counts, and a human reviews and merges the PRs.

- **Visible tests**: result of `pytest` on the branch's own `tests/`.
- **Held-out tests**: pass/total from the suite written by the test-writer, which the implementer never saw.
- **Reviewer findings**: count by severity, or "none".

| Step | Branch | Visible tests | Held-out tests (pass/total) | Reviewer findings | Notes |
|---|---|---|---|---|---|
| 1 | `agent-setup` | Docs only; no tests apply | n/a | Not reviewed by the reviewer agent | |
| 2 | `tests-and-tooling` | 177 passed + 1 slow | 202 / 208; 6 expected failures (two spec divergences: impossible dates accepted, flagged count not printed); same before and after the lint fixes | Not reviewed by the reviewer agent | One held-out test was flaky (its pattern matched the temp folder path). The test-writer fixed it and four similar loose checks; then 5 runs in a row gave the same counts. |
| 3 | `refactor` | 178 passed + 1 slow | 202 / 208; 6 expected failures, unchanged | 1 behaviour regression (`calgen page` imported scipy at startup, about 0.4 s slower) and 4 readability nits, all fixed | 0 output differences found by the reviewer or by the implementer's before/after capture (64 files and 120 cover pages byte-identical). |
| 4 | `evals` | No source changes; 178 passed, unchanged | n/a | Not reviewed by the reviewer agent | Solver beat greedy and random on month match in all 7 scenarios; rendering is pixel-deterministic. |
| 5 | `docs` | 180 passed + 2 slow | 202 of 208 passed, 6 expected failures, unchanged | not reviewed by the reviewer agent | Docs, licence, demo script. No source changes. |

The held-out suite was kept outside the repo while steps 2 to 5 ran. It was published afterwards in
`heldout/`, with absolute paths made relative and no other change to the tests.
