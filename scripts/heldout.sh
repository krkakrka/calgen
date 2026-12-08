#!/bin/sh
# Run the held-out tests. Prints counts and failing test names only, never test code or tracebacks,
# so implementing agents can run it without seeing the tests.
cd "$(dirname "$0")/../heldout" || exit 2
PY="${PYTHON:-../.venv/bin/python}"
[ -x "$PY" ] || PY=python3
exec "$PY" -m pytest -q --tb=no --no-header -p no:cacheprovider -rfE "$@"
