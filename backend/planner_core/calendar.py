"""Working calendars and the working-day time axis.

Time model
----------
The engine never does arithmetic on calendar dates. Every project gets a
*working-day axis* anchored at its start date: index 0 is the first working
day on or after ``project.start_date``, index 1 the next working day, and so on.
Durations and lags are counted in working days, so all CPM arithmetic is plain
integer arithmetic on this axis and non-working days are skipped by construction.

``WorkingDayAxis`` converts between the two worlds in O(log H) time per call
(H = number of holidays) using closed-form week arithmetic plus binary search,
without materializing a list of dates.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from datetime import date, timedelta

MONDAY, TUESDAY, WEDNESDAY, THURSDAY, FRIDAY, SATURDAY, SUNDAY = range(7)
MON_FRI: frozenset[int] = frozenset({MONDAY, TUESDAY, WEDNESDAY, THURSDAY, FRIDAY})


@dataclass(frozen=True)
class WorkCalendar:
    """A workweek (weekday numbers, Monday=0 .. Sunday=6) plus holiday dates."""

    working_weekdays: frozenset[int] = MON_FRI
    holidays: frozenset[date] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        weekdays = frozenset(self.working_weekdays)
        if not weekdays:
            raise ValueError("A calendar needs at least one working weekday")
        if not weekdays <= frozenset(range(7)):
            raise ValueError(f"Weekdays must be in 0..6, got {sorted(weekdays)}")
        object.__setattr__(self, "working_weekdays", weekdays)
        object.__setattr__(self, "holidays", frozenset(self.holidays))

    def is_working_day(self, d: date) -> bool:
        return d.weekday() in self.working_weekdays and d not in self.holidays


class WorkingDayAxis:
    """Maps between dates and working-day indices for one calendar and anchor."""

    def __init__(self, calendar: WorkCalendar, anchor: date):
        self.calendar = calendar
        self.anchor = anchor
        self._weekdays = calendar.working_weekdays
        self._per_week = len(self._weekdays)
        # Only holidays that fall on a working weekday remove a working day.
        self._holidays = sorted(h for h in calendar.holidays if h.weekday() in self._weekdays)

    # -- counting ---------------------------------------------------------

    def _count(self, start: date, end: date) -> int:
        """Number of working days in the half-open range [start, end)."""
        if end <= start:
            return 0
        days = (end - start).days
        weeks, rem = divmod(days, 7)
        first = start.weekday()
        n = weeks * self._per_week + sum(1 for i in range(rem) if (first + i) % 7 in self._weekdays)
        n -= bisect.bisect_left(self._holidays, end) - bisect.bisect_left(self._holidays, start)
        return n

    def index_on_or_after(self, d: date) -> int:
        """Index of the first working day on or after ``d`` (0 if before the anchor)."""
        return self._count(self.anchor, d)

    # -- inverse ----------------------------------------------------------

    def date_at(self, index: int) -> date:
        """Date of the working day with the given index (index >= 0)."""
        if index < 0:
            raise ValueError(f"Working-day index must be >= 0, got {index}")
        target = index + 1  # need a date d with count([anchor, d]) == index + 1
        lo = 0
        # Every 7 calendar days hold >= 1 working weekday, and each holiday
        # costs at most one more week, so this upper bound always suffices.
        hi = 7 * (target // self._per_week + 1 + len(self._holidays)) + 7
        while lo < hi:  # smallest offset with count([anchor, anchor+off]) >= target
            mid = (lo + hi) // 2
            if self._count(self.anchor, self.anchor + timedelta(days=mid + 1)) >= target:
                hi = mid
            else:
                lo = mid + 1
        return self.anchor + timedelta(days=lo)
