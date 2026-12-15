"""Optimized CPM scheduler: one topological forward pass, one backward pass.

Complexity: O(V + E) passes plus O(V log H) calendar conversions.
"""

from __future__ import annotations

from collections.abc import Callable

from .calendar import WorkingDayAxis
from .graph import topological_order, validate_project
from .models import Dependency, DependencyType, Project, ScheduledTask, ScheduleResult

# Forward pass: lower bound on the successor's early start.
#   (pred_start, pred_finish, succ_duration, lag) -> bound
_FORWARD: dict[DependencyType, Callable[[int, int, int, int], int]] = {
    DependencyType.FS: lambda ps, pf, sd, lag: pf + lag,
    DependencyType.SS: lambda ps, pf, sd, lag: ps + lag,
    DependencyType.FF: lambda ps, pf, sd, lag: pf + lag - sd,
    DependencyType.SF: lambda ps, pf, sd, lag: ps + lag - sd,
}

# Backward pass: upper bound on the predecessor's late finish.
#   (succ_late_start, succ_late_finish, pred_duration, lag) -> bound
_BACKWARD: dict[DependencyType, Callable[[int, int, int, int], int]] = {
    DependencyType.FS: lambda ss, sf, pd, lag: ss - lag,
    DependencyType.SS: lambda ss, sf, pd, lag: ss - lag + pd,
    DependencyType.FF: lambda ss, sf, pd, lag: sf - lag,
    DependencyType.SF: lambda ss, sf, pd, lag: sf - lag + pd,
}


def forward_bound(dep: Dependency, pred_es: int, pred_ef: int, succ_duration: int) -> int:
    return _FORWARD[dep.type](pred_es, pred_ef, succ_duration, dep.lag)


def schedule(project: Project) -> ScheduleResult:
    """Compute ES/EF/LS/LF, total float and the critical path for every task.

    Raises ProjectValidationError for malformed input and CycleError for
    circular dependencies.
    """
    validate_project(project)
    order = topological_order(project)
    axis = WorkingDayAxis(project.calendar, project.start_date)

    tasks = {t.id: t for t in project.tasks}
    dur = {t.id: t.duration for t in project.tasks}
    incoming: dict[str, list[Dependency]] = {tid: [] for tid in tasks}
    outgoing: dict[str, list[Dependency]] = {tid: [] for tid in tasks}
    for d in project.dependencies:
        incoming[d.successor_id].append(d)
        outgoing[d.predecessor_id].append(d)

    # Forward pass: earliest dates.
    es: dict[str, int] = {}
    ef: dict[str, int] = {}
    for tid in order:
        start = 0
        snet = tasks[tid].start_no_earlier_than
        if snet is not None:
            start = max(start, axis.index_on_or_after(snet))
        for d in incoming[tid]:
            p = d.predecessor_id
            start = max(start, _FORWARD[d.type](es[p], ef[p], dur[tid], d.lag))
        es[tid] = start
        ef[tid] = start + dur[tid]

    project_duration = max(ef.values(), default=0)

    # Backward pass: latest dates that do not delay the project finish.
    ls: dict[str, int] = {}
    lf: dict[str, int] = {}
    for tid in reversed(order):
        finish = project_duration
        for d in outgoing[tid]:
            s = d.successor_id
            finish = min(finish, _BACKWARD[d.type](ls[s], lf[s], dur[tid], d.lag))
        lf[tid] = finish
        ls[tid] = finish - dur[tid]

    return build_result(project, axis, es, ls)


def build_result(
    project: Project,
    axis: WorkingDayAxis,
    es: dict[str, int],
    ls: dict[str, int],
) -> ScheduleResult:
    """Assemble a ScheduleResult from early/late start indices."""
    scheduled: dict[str, ScheduledTask] = {}
    for t in project.tasks:
        e, l, n = es[t.id], ls[t.id], t.duration
        tf = l - e
        scheduled[t.id] = ScheduledTask(
            task_id=t.id,
            duration=n,
            es=e,
            ef=e + n,
            ls=l,
            lf=l + n,
            total_float=tf,
            is_critical=tf == 0,
            early_start=axis.date_at(e),
            early_finish=axis.date_at(e + n - 1 if n else e),
            late_start=axis.date_at(l),
            late_finish=axis.date_at(l + n - 1 if n else l),
        )

    position = {t.id: i for i, t in enumerate(project.tasks)}
    critical = sorted(
        (tid for tid, st in scheduled.items() if st.is_critical),
        key=lambda tid: (scheduled[tid].es, scheduled[tid].ef, position[tid]),
    )
    critical_deps = tuple(
        i
        for i, d in enumerate(project.dependencies)
        if scheduled[d.predecessor_id].is_critical
        and scheduled[d.successor_id].is_critical
        and forward_bound(d, es[d.predecessor_id], scheduled[d.predecessor_id].ef,
                          scheduled[d.successor_id].duration) == es[d.successor_id]
    )
    duration = max((st.ef for st in scheduled.values()), default=0)
    return ScheduleResult(
        tasks=scheduled,
        project_start=axis.date_at(0),
        project_finish=axis.date_at(max(duration - 1, 0)),
        project_duration=duration,
        critical_path=tuple(critical),
        critical_dependencies=critical_deps,
    )
