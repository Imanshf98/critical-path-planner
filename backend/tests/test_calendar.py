import random
from datetime import date, timedelta

import pytest

from planner_core.calendar import WorkCalendar, WorkingDayAxis
from planner_core.generator import random_calendar


def test_mon_fri_axis_skips_weekend():
    axis = WorkingDayAxis(WorkCalendar(), date(2025, 1, 3))  # Friday
    assert axis.date_at(0) == date(2025, 1, 3)
    assert axis.date_at(1) == date(2025, 1, 6)  # Monday
    assert axis.index_on_or_after(date(2025, 1, 4)) == 1  # Sat rolls to Mon
    assert axis.index_on_or_after(date(2024, 12, 1)) == 0  # before anchor


def test_anchor_on_weekend_rolls_forward():
    axis = WorkingDayAxis(WorkCalendar(), date(2025, 1, 4))  # Saturday
    assert axis.date_at(0) == date(2025, 1, 6)


def test_holidays_are_skipped():
    cal = WorkCalendar(holidays=frozenset({date(2025, 1, 7), date(2025, 1, 11)}))  # Tue, Sat
    axis = WorkingDayAxis(cal, date(2025, 1, 6))
    assert [axis.date_at(i) for i in range(4)] == [
        date(2025, 1, 6), date(2025, 1, 8), date(2025, 1, 9), date(2025, 1, 10)]
    assert axis.date_at(4) == date(2025, 1, 13)


def test_invalid_calendars():
    with pytest.raises(ValueError):
        WorkCalendar(working_weekdays=frozenset())
    with pytest.raises(ValueError):
        WorkCalendar(working_weekdays=frozenset({7}))


@pytest.mark.parametrize("seed", range(200))
def test_axis_matches_day_by_day_walk(seed):
    rng = random.Random(seed)
    anchor = date(2025, 1, 1) + timedelta(days=rng.randint(0, 700))
    cal = random_calendar(rng, anchor)
    axis = WorkingDayAxis(cal, anchor)
    working = [d for d in (anchor + timedelta(days=k) for k in range(1500)) if cal.is_working_day(d)]
    for i in range(0, min(len(working), 300)):
        assert axis.date_at(i) == working[i]
    for k in range(-20, 400):
        d = anchor + timedelta(days=k)
        assert axis.index_on_or_after(d) == sum(1 for w in working if w < d)
