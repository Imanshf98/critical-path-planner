"""Deterministic random project generator (stdlib ``random`` only).

Used by the differential test suite now, and by the synthetic-data endpoint
in Phase 4. Same seed gives the same project.
"""

from __future__ import annotations

import random
from dataclasses import replace
from datetime import date, timedelta

from .calendar import MON_FRI, WorkCalendar
from .models import Dependency, DependencyType, Project, Task

_WORKWEEKS: list[tuple[frozenset[int], int]] = [
    (MON_FRI, 60),                               # Mon-Fri
    (frozenset({0, 1, 2, 3, 4, 5}), 10),         # Mon-Sat
    (frozenset({6, 0, 1, 2, 3}), 8),             # Sun-Thu
    (frozenset(range(7)), 7),                    # every day
    (frozenset({0, 1, 2, 3}), 5),                # four-day week
]
_DEP_TYPES = [DependencyType.FS] * 5 + [DependencyType.SS] * 2 + [DependencyType.FF] * 2 + [DependencyType.SF]


def random_calendar(rng: random.Random, around: date, horizon_days: int = 900) -> WorkCalendar:
    roll = rng.random()
    if roll < 0.08:  # occasionally a sparse, irregular workweek
        weekdays = frozenset(rng.sample(range(7), rng.randint(1, 3)))
    else:
        weekdays = rng.choices([w for w, _ in _WORKWEEKS], weights=[p for _, p in _WORKWEEKS])[0]
    n_holidays = rng.choice([0, 0, 3, 10, 25, 60])
    holidays = frozenset(
        around + timedelta(days=rng.randint(-10, horizon_days)) for _ in range(n_holidays)
    )
    return WorkCalendar(working_weekdays=weekdays, holidays=holidays)


def random_project(
    rng: random.Random,
    *,
    min_tasks: int = 1,
    max_tasks: int = 60,
    density: float | None = None,
    max_lag: int = 10,
    max_lead: int = 6,
) -> Project:
    """A random acyclic project with mixed dependency types, lags/leads,
    milestones, start-no-earlier-than constraints and holiday calendars.
    """
    n = rng.randint(min_tasks, max_tasks)
    start = date(2025, 1, 1) + timedelta(days=rng.randint(0, 730))
    calendar = random_calendar(rng, start)
    if density is None:
        density = rng.choice([0.02, 0.05, 0.1, 0.2, 0.4])

    ids = [f"T{i}" for i in range(n)]
    tasks = []
    for tid in ids:
        duration = 0 if rng.random() < 0.1 else rng.randint(1, 15)
        snet = None
        if rng.random() < 0.1:
            snet = start + timedelta(days=rng.randint(-5, 120))
        tasks.append(Task(id=tid, name=f"Task {tid}", duration=duration, start_no_earlier_than=snet))

    # Edges only go "forward" in a hidden random order, so the graph is a DAG.
    hidden = ids[:]
    rng.shuffle(hidden)
    deps: list[Dependency] = []
    for j in range(1, n):
        for i in range(j):
            if rng.random() < density:
                lag = rng.randint(-max_lead, max_lag) if rng.random() < 0.5 else 0
                deps.append(Dependency(hidden[i], hidden[j], rng.choice(_DEP_TYPES), lag))
    # Keep most tasks connected so long dependency chains are common.
    for j in range(1, n):
        if rng.random() < 0.3:
            deps.append(Dependency(hidden[rng.randrange(j)], hidden[j], DependencyType.FS, 0))

    rng.shuffle(tasks)   # input order is not a topological order
    rng.shuffle(deps)
    return Project(start_date=start, tasks=tuple(tasks), dependencies=tuple(deps), calendar=calendar)


def inject_cycle(project: Project, rng: random.Random) -> Project:
    """Return a copy of ``project`` with dependencies forming a new cycle."""
    ids = [t.id for t in project.tasks]
    k = rng.randint(1, min(4, len(ids)))
    members = rng.sample(ids, k)
    extra = [
        Dependency(members[i], members[(i + 1) % k], rng.choice(_DEP_TYPES), rng.randint(-3, 3))
        for i in range(k)
    ]
    deps = list(project.dependencies) + extra
    rng.shuffle(deps)
    return replace(project, dependencies=tuple(deps))
