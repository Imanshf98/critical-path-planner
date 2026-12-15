"""Differential verification: optimized engine vs brute-force reference.

2,000 randomized acyclic projects (1-80 tasks, all four dependency types,
lags and leads, milestones, start-no-earlier-than constraints, irregular
workweeks and holiday calendars). For each one the engine and the reference
must agree exactly on every index, date, float, critical flag, the critical
path and the critical dependencies. The engine's schedule is also checked
against a third, declarative oracle: it must satisfy every constraint, and
every early start must be pinned by some constraint (i.e. it is the minimum).
"""

import random

import pytest

from planner_core import schedule
from planner_core.calendar import WorkingDayAxis
from planner_core.generator import random_project
from planner_core.reference import reference_schedule

from conftest import describe_mismatch, violation

N_PROJECTS = 2000


@pytest.mark.differential
@pytest.mark.parametrize("seed", range(N_PROJECTS))
def test_engine_matches_reference(seed):
    rng = random.Random(seed)
    # Mix small, medium and large projects.
    size = rng.choice([(1, 5), (5, 20), (20, 50), (50, 80)])
    project = random_project(rng, min_tasks=size[0], max_tasks=size[1])

    engine = schedule(project)
    reference = reference_schedule(project)
    assert engine == reference, describe_mismatch(engine, reference)

    _check_declarative_oracle(project, engine)


def _check_declarative_oracle(project, result):
    axis = WorkingDayAxis(project.calendar, project.start_date)
    t = result.tasks
    pinned = {tid: False for tid in t}

    for task in project.tasks:
        st = t[task.id]
        floor = 0
        if task.start_no_earlier_than is not None:
            floor = axis.index_on_or_after(task.start_no_earlier_than)
        assert st.es >= floor
        pinned[task.id] |= st.es == floor
        assert st.ef <= result.project_duration and st.lf <= result.project_duration
        assert st.total_float >= 0
        assert project.calendar.is_working_day(st.early_start)
        assert project.calendar.is_working_day(st.late_finish)

    for d in project.dependencies:
        p, s = t[d.predecessor_id], t[d.successor_id]
        early = violation(d.type, d.lag, p.es, p.ef, s.es, s.ef)
        late = violation(d.type, d.lag, p.ls, p.lf, s.ls, s.lf)
        assert early <= 0 and late <= 0, f"dependency {d} violated"
        pinned[d.successor_id] |= early == 0

    assert all(pinned.values()), "an early start is later than necessary"
    if result.tasks:
        assert result.critical_path, "a non-empty project always has a critical task"
