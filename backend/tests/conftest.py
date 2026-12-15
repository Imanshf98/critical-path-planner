from __future__ import annotations

from planner_core.errors import CycleError
from planner_core.models import DependencyType, Project, ScheduleResult


def describe_mismatch(a: ScheduleResult, b: ScheduleResult) -> str:
    """First differences between two results, for readable assertion failures."""
    lines = []
    for field in ("project_start", "project_finish", "project_duration",
                  "critical_path", "critical_dependencies"):
        if getattr(a, field) != getattr(b, field):
            lines.append(f"{field}: engine={getattr(a, field)!r} reference={getattr(b, field)!r}")
    for tid in a.tasks.keys() | b.tasks.keys():
        if a.tasks.get(tid) != b.tasks.get(tid):
            lines.append(f"task {tid}:\n  engine   ={a.tasks.get(tid)}\n  reference={b.tasks.get(tid)}")
        if len(lines) > 8:
            break
    return "\n".join(lines)


def assert_is_real_cycle(project: Project, err: CycleError) -> None:
    cycle = err.cycle
    assert len(cycle) >= 2 and cycle[0] == cycle[-1], cycle
    edges = {(d.predecessor_id, d.successor_id) for d in project.dependencies}
    for a, b in zip(cycle, cycle[1:]):
        assert (a, b) in edges, f"{a}->{b} is not a dependency (cycle {cycle})"


def violation(dep_type: DependencyType, lag: int, ps: int, pf: int, ss: int, sf: int) -> int:
    """Independent restatement of the constraint table in models.py."""
    lhs, rhs = {
        DependencyType.FS: (pf + lag, ss),
        DependencyType.SS: (ps + lag, ss),
        DependencyType.FF: (pf + lag, sf),
        DependencyType.SF: (ps + lag, sf),
    }[dep_type]
    return lhs - rhs
