# Agent log

One row per step of the agent workflow described in [`AGENTS.md`](../AGENTS.md).

- **Visible tests**: result of `pytest` on the branch's own `tests/`.
- **Held-out tests**: pass/total from the suite written by the test-writer, which the implementer never saw.
- **Reviewer findings**: count by severity, or "none".

| Step | Branch | Visible tests | Held-out tests (pass/total) | Reviewer findings | Notes |
|---|---|---|---|---|---|
