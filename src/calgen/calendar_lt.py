"""Lithuanian month grid helpers (Monday-first weeks)."""
from __future__ import annotations

import calendar
from datetime import date

MONTHS = ["SAUSIS", "VASARIS", "KOVAS", "BALANDIS", "GEGUŽĖ", "BIRŽELIS",
          "LIEPA", "RUGPJŪTIS", "RUGSĖJIS", "SPALIS", "LAPKRITIS", "GRUODIS"]
WEEKDAYS = ["Pr", "An", "Tr", "Kt", "Pn", "Št", "Sk"]


def weeks(year: int, month: int) -> list[list[date | None]]:
    """Rows of 7 cells; None for days outside the month."""
    cal = calendar.Calendar(firstweekday=0)
    return [[d if d.month == month else None for d in week]
            for week in cal.monthdatescalendar(year, month)]
