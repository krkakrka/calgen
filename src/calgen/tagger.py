"""`calgen tag`: go through needs_tagging.txt one photo at a time, open each one, ask who is in it,
then write `people` into manifest.json, clear the review flag and drop the line from
needs_tagging.txt. Both files are saved after every photo, so you can quit at any point."""
from __future__ import annotations

import subprocess
from typing import Literal

from .config import Config
from .manifest import load_manifest, manifest_path, save_manifest

HELP = ("Type person ids separated by commas (e.g. jonas, ona), then press Enter.\n"
        "  -        nobody from the family is in it\n"
        "  Enter    (empty) skip this photo and leave it in the list\n"
        "  q        quit")


def _entries(lines: list[str]) -> list[tuple[int, str, str]]:
    """(line index, photo path, reasons) for every non-comment line."""
    out = []
    for i, line in enumerate(lines):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        path, _, reasons = line.rstrip("\n").partition("\t")
        out.append((i, path.strip(), reasons.strip()))
    return out


def _ask(known: set[str]) -> list[str] | Literal["skip", "quit"]:
    """Return a list of ids, or "skip" / "quit"."""
    while True:
        try:
            raw = input("people> ").strip()
        except EOFError:
            return "quit"
        if raw.lower() in ("q", "quit"):
            return "quit"
        if not raw:
            return "skip"
        if raw == "-":
            return []
        ids = list(dict.fromkeys(p.strip().lower() for p in raw.split(",") if p.strip()))
        unknown = [p for p in ids if p not in known]
        if unknown:
            print(f"  unknown id(s): {', '.join(unknown)}; try again")
            continue
        return ids


def tag(cfg: Config) -> int:
    path = manifest_path(cfg.root)
    tagging_path = cfg.root / "needs_tagging.txt"
    manifest = load_manifest(path)
    lines = tagging_path.read_text(encoding="utf-8").splitlines(keepends=True)
    entries = _entries(lines)
    known = {p.id for p in cfg.people}

    print(HELP)
    print(f"known ids: {', '.join(sorted(known))}")
    print(f"{len(entries)} photo(s) to tag\n")

    done_lines: set[int] = set()
    tagged = 0
    for n, (idx, key, reasons) in enumerate(entries, 1):
        entry = manifest.get(key)
        if entry is None:
            print(f"[{n}/{len(entries)}] {key}: not in manifest.json, skipping")
            continue
        print(f"[{n}/{len(entries)}] {key}")
        if reasons:
            print(f"  scanner: {reasons}")
        print(f"  current people: {', '.join(entry.get('people') or []) or '(none)'}")
        subprocess.run(["open", str(cfg.root / key)], check=False)

        answer = _ask(known)
        if answer == "quit":
            break
        if answer == "skip":
            print("  skipped\n")
            continue

        entry["people"] = answer
        entry["needs_review"] = False
        entry["review_reasons"] = []
        save_manifest(manifest, path)
        done_lines.add(idx)
        tagging_path.write_text("".join(line for i, line in enumerate(lines) if i not in done_lines),
                                encoding="utf-8")
        tagged += 1
        print(f"  saved: {answer or '(nobody)'}\n")

    left = len(entries) - tagged
    print(f"tagged {tagged}, {left} left in needs_tagging.txt")
    return 0
