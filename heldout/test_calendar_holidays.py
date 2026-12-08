"""spec §5.2 (Monday-first weeks, Lithuanian names) and §5.4 / data/holidays_2027.yaml."""
from __future__ import annotations

import calendar as pycal
from datetime import date
from pathlib import Path

import pytest
import yaml

from calgen import calendar_lt
from calgen.holidays_lt import holidays

HOLIDAY_YAML = (Path(__file__).resolve().parents[1] / "data/holidays_2027.yaml")


def test_names():
    assert calendar_lt.MONTHS[0] == "SAUSIS" and calendar_lt.MONTHS[11] == "GRUODIS"
    assert len(calendar_lt.MONTHS) == 12
    assert calendar_lt.WEEKDAYS == ["Pr", "An", "Tr", "Kt", "Pn", "Št", "Sk"]


@pytest.mark.parametrize("month", range(1, 13))
def test_weeks_monday_first_and_complete(month):
    rows = calendar_lt.weeks(2027, month)
    assert 4 <= len(rows) <= 6
    days = [d for r in rows for d in r if d is not None]
    n = pycal.monthrange(2027, month)[1]
    assert days == [date(2027, month, i) for i in range(1, n + 1)]
    for r in rows:
        assert len(r) == 7
        for col, d in enumerate(r):
            if d is not None:
                assert d.weekday() == col          # column 0 = Monday
    # None only as leading cells of the first week / trailing cells of the last
    assert all(d is not None for r in rows[1:-1] for d in r)


def test_known_2027_weekdays():
    jan = calendar_lt.weeks(2027, 1)
    assert jan[0].index(date(2027, 1, 1)) == 4     # 1 Jan 2027 is a Friday
    feb = calendar_lt.weeks(2027, 2)
    assert feb[0][0] == date(2027, 2, 1)           # 1 Feb 2027 is a Monday
    assert len(feb) == 4                           # Feb 2027: exactly 4 Monday-first weeks
    aug = calendar_lt.weeks(2027, 8)
    assert aug[0].index(date(2027, 8, 1)) == 6 and len(aug) == 6


def test_holidays_match_yaml():
    raw = yaml.safe_load(HOLIDAY_YAML.read_text(encoding="utf-8"))
    expected = {date(2027, *map(int, k.split("-"))): v for k, v in raw.items()}
    assert holidays(2027) == expected


def test_holidays_match_spec_dates():
    spec = {(1, 1), (2, 16), (3, 11), (3, 28), (3, 29), (5, 1), (5, 2), (6, 6), (6, 24), (7, 6),
            (8, 15), (11, 1), (11, 2), (12, 24), (12, 25), (12, 26)}
    assert {(d.month, d.day) for d in holidays(2027)} == spec
    h = holidays(2027)
    assert h[date(2027, 1, 1)] == "Naujieji metai"
    assert h[date(2027, 3, 28)] == "Velykos"
    assert h[date(2027, 12, 24)] == "Kūčios"


def test_movable_holidays_are_sundays():
    # Easter, Mother's day (1st Sunday of May), Father's day (1st Sunday of June)
    for d in (date(2027, 3, 28), date(2027, 5, 2), date(2027, 6, 6)):
        assert d.weekday() == 6


def test_missing_year_raises():
    with pytest.raises(FileNotFoundError):
        holidays(1899)
