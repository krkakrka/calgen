"""`calgen dates`: every month grid as text, with holidays and family days, for checking dates."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from . import calendar_lt
from .config import Config
from .holidays_lt import holidays


def dates_text(cfg: Config) -> str:
    hol = holidays(cfg.year)
    lines = []
    for m in range(1, 13):
        lines.append(f"{calendar_lt.MONTHS[m - 1]} {cfg.year}")
        lines.append("  " + "  ".join(f"{d:>2}" for d in calendar_lt.WEEKDAYS))
        for week in calendar_lt.weeks(cfg.year, m):
            lines.append("  " + "  ".join(f"{d.day:>2}" if d else "  " for d in week))
        for d, name in sorted(hol.items()):
            if d.month == m:
                lines.append(f"  * {d.day:>2} {calendar_lt.WEEKDAYS[d.weekday()]}  {name}")
        for fd in cfg.family_days(m):
            wd = calendar_lt.WEEKDAYS[date(cfg.year, m, fd.day).weekday()]
            kind = "gimtadienis" if fd.kind == "birthday" else "metinės"
            lines.append(f"  ♥ {fd.day:>2} {wd}  {fd.label} ({kind})")
        lines.append("")
    return "\n".join(lines)


def write_dates(cfg: Config, text: str) -> Path:
    """Save the listing as output/dates_<year>.txt."""
    out = cfg.root / "output" / f"dates_{cfg.year}.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text + "\n", encoding="utf-8")
    return out
