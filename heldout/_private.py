"""The ONLY place the held-out suite touches private calgen names.

If a refactor renames one of these, update it here (and in FROZEN_API.txt) and nowhere else.
"""
from __future__ import annotations


def report_writer():
    """build._report(cfg, manifest, alloc, warnings, size_mb, path) -> None"""
    from calgen.build import _report
    return _report
