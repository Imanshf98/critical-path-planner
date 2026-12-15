"""Hand-computed CPM examples. Calendar Mon-Fri; 2025-01-06 is a Monday."""

from datetime import date

import pytest

from planner_core import (
    Dependency, DependencyType as T, Project, ProjectValidationError, Task, WorkCalendar, schedule,
)
from planner_core.reference import reference_schedule

MON = date(2025, 1, 6)


def run(tasks, deps=(), cal=WorkCalendar(), start=MON):
    project = Project(start_date=start, tasks=tuple(tasks), dependencies=tuple(deps), calendar=cal)
    result = schedule(project)
    assert result == reference_schedule(project)
    return result


def test_finish_to_start_and_float():
    r = run([Task("A", 3), Task("B", 2), Task("C", 1)],
            [Dependency("A", "B"), Dependency("A", "C", T.FS, 2)])
    a, b, c = r.tasks["A"], r.tasks["B"], r.tasks["C"]
    assert (a.early_start, a.early_finish) == (date(2025, 1, 6), date(2025, 1, 8))
    assert (b.early_start, b.early_finish) == (date(2025, 1, 9), date(2025, 1, 10))
    assert c.early_start == date(2025, 1, 13)  # 2-day lag crosses the weekend
    assert r.project_duration == 6 and r.project_finish == date(2025, 1, 13)
    assert b.total_float == 1 and not b.is_critical
    assert r.critical_path == ("A", "C")
    assert r.critical_dependencies == (1,)


def test_holiday_pushes_task():
    cal = WorkCalendar(holidays=frozenset({date(2025, 1, 9)}))
    r = run([Task("A", 3), Task("B", 2)], [Dependency("A", "B")], cal)
    assert r.tasks["B"].early_start == date(2025, 1, 10)
    assert r.tasks["B"].early_finish == date(2025, 1, 13)


@pytest.mark.parametrize("dep_type, lag, dur_b, expected_es", [
    (T.SS, 1, 2, 1),     # B starts 1 day after A starts
    (T.FS, -2, 2, 1),    # 2-day lead overlaps A's tail
    (T.FF, 0, 1, 2),     # B finishes with A: starts on A's last day
    (T.FF, 0, 5, 0),     # long B would start before project start: clamped
    (T.SF, 2, 1, 1),     # B must finish no earlier than A.start + 2
])
def test_dependency_types(dep_type, lag, dur_b, expected_es):
    r = run([Task("A", 3), Task("B", dur_b)], [Dependency("A", "B", dep_type, lag)])
    assert r.tasks["B"].es == expected_es


def test_milestone_and_snet():
    r = run([Task("A", 2), Task("M", 0), Task("C", 1, start_no_earlier_than=date(2025, 1, 11))],
            [Dependency("A", "M"), Dependency("M", "C")])
    m = r.tasks["M"]
    assert m.es == m.ef == 2 and m.early_start == m.early_finish == date(2025, 1, 8)
    assert r.tasks["C"].early_start == date(2025, 1, 13)  # Saturday SNET rolls to Monday
    # SNET holds C late, so A and M have slack before C.
    assert r.tasks["A"].total_float == 3 and r.critical_path == ("C",)


def test_weekend_project_start():
    r = run([Task("A", 1)], start=date(2025, 1, 4))
    assert r.project_start == date(2025, 1, 6) and r.tasks["A"].early_start == date(2025, 1, 6)


def test_empty_project():
    r = run([])
    assert r.tasks == {} and r.project_duration == 0 and r.critical_path == ()


def test_validation_reports_all_issues():
    project = Project(MON, (Task("A", -1), Task("A", 2)), (Dependency("A", "Z"),))
    with pytest.raises(ProjectValidationError) as exc:
        schedule(project)
    text = " ".join(exc.value.issues)
    assert "duration" in text and "Duplicate" in text and "'Z'" in text
