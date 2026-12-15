import random
from datetime import date

import pytest

from planner_core import CycleError, Dependency, Project, Task, schedule
from planner_core.generator import inject_cycle, random_project
from planner_core.reference import reference_schedule

from conftest import assert_is_real_cycle


def test_self_dependency():
    p = Project(date(2025, 1, 6), (Task("A", 1),), (Dependency("A", "A"),))
    with pytest.raises(CycleError) as exc:
        schedule(p)
    assert exc.value.cycle == ["A", "A"]


def test_three_cycle_is_reported_in_dependency_order():
    p = Project(date(2025, 1, 6), (Task("X", 1), Task("A", 1), Task("B", 1), Task("C", 1)),
                (Dependency("X", "A"), Dependency("A", "B"), Dependency("B", "C"), Dependency("C", "A")))
    with pytest.raises(CycleError) as exc:
        schedule(p)
    assert_is_real_cycle(p, exc.value)
    assert set(exc.value.cycle) == {"A", "B", "C"}
    assert "->" in str(exc.value)


@pytest.mark.parametrize("seed", range(300))
def test_random_cycles_rejected_by_both_schedulers(seed):
    rng = random.Random(10_000 + seed)
    project = inject_cycle(random_project(rng, max_tasks=40), rng)
    with pytest.raises(CycleError) as engine_err:
        schedule(project)
    assert_is_real_cycle(project, engine_err.value)
    with pytest.raises(CycleError) as ref_err:
        reference_schedule(project)
    assert_is_real_cycle(project, ref_err.value)
