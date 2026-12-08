from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from calgen import calendar_lt, holidays_lt
from calgen.holidays_lt import holidays


def test_names():
    assert len(calendar_lt.MONTHS) == 12
    assert calendar_lt.MONTHS[0] == "SAUSIS"
    assert calendar_lt.MONTHS[11] == "GRUODIS"
    assert calendar_lt.WEEKDAYS == ["Pr", "An", "Tr", "Kt", "Pn", "Št", "Sk"]


def test_weeks_january_2027():
    weeks = calendar_lt.weeks(2027, 1)          # 1 Jan 2027 is a Friday
    assert len(weeks) == 5
    assert weeks[0] == [None, None, None, None, date(2027, 1, 1), date(2027, 1, 2), date(2027, 1, 3)]
    assert weeks[-1] == [date(2027, 1, d) for d in range(25, 32)]


def test_weeks_february_2027_is_four_rows():
    weeks = calendar_lt.weeks(2027, 2)          # starts on a Monday, 28 days
    assert len(weeks) == 4
    assert weeks[0][0] == date(2027, 2, 1)
    assert weeks[-1][-1] == date(2027, 2, 28)


@pytest.mark.parametrize("month", range(1, 13))
def test_weeks_cover_every_day_once(month):
    weeks = calendar_lt.weeks(2027, month)
    assert all(len(w) == 7 for w in weeks)
    days = [d for w in weeks for d in w if d is not None]
    assert days[0] == date(2027, month, 1)
    assert [d.day for d in days] == list(range(1, len(days) + 1))
    assert all(d.month == month for d in days)
    for w in weeks:
        for col, d in enumerate(w):
            if d:
                assert d.weekday() == col              # Monday first


def test_row_counts_2027():
    assert [len(calendar_lt.weeks(2027, m)) for m in range(1, 13)] == [5, 4, 5, 5, 6, 5, 5, 6, 5, 5, 5, 5]


def test_holidays_2027():
    hol = holidays(2027)
    assert len(hol) == 16
    assert hol[date(2027, 1, 1)] == "Naujieji metai"
    assert hol[date(2027, 3, 28)] == "Velykos"
    assert hol[date(2027, 7, 6)] == "Valstybės diena"
    assert sorted(d.month for d in hol) == [1, 2, 3, 3, 3, 5, 5, 6, 6, 7, 8, 11, 11, 12, 12, 12]
    assert holidays(2027) is hol  # cached


def test_holidays_data_dir_is_repo_data():
    used, repo = holidays_lt.DATA_DIR, Path(__file__).resolve().parents[1]
    assert used == repo / "data"


def test_holidays_missing_year():
    with pytest.raises(FileNotFoundError, match=r"No holiday file for 1999: create .*holidays_1999.yaml"):
        holidays(1999)


def test_holidays_from_other_dir(tmp_path, monkeypatch):
    (tmp_path / "holidays_2030.yaml").write_text('"01-01": Naujieji\n"12-25": 1\n', encoding="utf-8")
    (tmp_path / "holidays_2031.yaml").write_text("# empty\n", encoding="utf-8")
    monkeypatch.setattr(holidays_lt, "DATA_DIR", tmp_path)
    holidays.cache_clear()
    try:
        assert holidays(2030) == {date(2030, 1, 1): "Naujieji", date(2030, 12, 25): "1"}
        assert holidays(2031) == {}
    finally:
        holidays.cache_clear()
