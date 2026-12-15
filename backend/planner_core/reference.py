"""Brute-force reference scheduler, used only to verify ``engine.schedule``.

It deliberately shares no algorithmic code with the engine:

* Calendar: walks the calendar one day at a time with ``WorkCalendar.is_working_day``
  (the engine uses closed-form week arithmetic + binary search).
* Ordering: no topological sort. It repairs violated constraints over and over
  until a fixed point is reached (Bellman-Ford style relaxation).
* Cycles: detected by unit-weight relaxation: in a DAG every path has fewer
  than n edges, so path lengths stop growing within n sweeps.
* Constraints are written as "how much is this dependency violated?" rather
  than as per-type bound formulas.

Simple, slow and obviously correct, by design.
"""

from __future__ import annotations

from collections import deque
from datetime import date, timedelta

from .errors import CycleError
from .models import Dependency, DependencyType, Project, ScheduledTask, ScheduleResult


def _violation(dep: Dependency, p_start: int, p_finish: int, s_start: int, s_finish: int) -> int:
    """How many working days the dependency is violated by (<= 0 means satisfied)."""
    if dep.type is DependencyType.FS:
        return (p_finish + dep.lag) - s_start
    if dep.type is DependencyType.SS:
        return (p_start + dep.lag) - s_start
    if dep.type is DependencyType.FF:
        return (p_finish + dep.lag) - s_finish
    if dep.type is DependencyType.SF:
        return (p_start + dep.lag) - s_finish
    raise ValueError(dep.type)


def _check_acyclic(project: Project) -> None:
    ids = [t.id for t in project.tasks]
    depth = dict.fromkeys(ids, 0)
    for _ in range(len(ids) + 1):
        changed = False
        for d in project.dependencies:
            if depth[d.predecessor_id] + 1 > depth[d.successor_id]:
                depth[d.successor_id] = depth[d.predecessor_id] + 1
                changed = True
        if not changed:
            return
    # A cycle exists: find a dependency b -> a whose head can reach its tail.
    for d in project.dependencies:
        path = _bfs_path(project, d.successor_id, d.predecessor_id)
        if path is not None:
            raise CycleError([d.predecessor_id] + path)
    raise AssertionError("unreachable: relaxation diverged without a cycle")


def _bfs_path(project: Project, source: str, target: str) -> list[str] | None:
    parent: dict[str, str | None] = {source: None}
    queue = deque([source])
    while queue:
        node = queue.popleft()
        if node == target:
            path = [node]
            while parent[path[-1]] is not None:
                path.append(parent[path[-1]])  # type: ignore[arg-type]
            return path[::-1]
        for d in project.dependencies:
            if d.predecessor_id == node and d.successor_id not in parent:
                parent[d.successor_id] = node
                queue.append(d.successor_id)
    return None


class _NaiveCalendar:
    def __init__(self, project: Project):
        self.cal = project.calendar
        self.start = project.start_date
        self.days: list[date] = []
        self._cursor = self.start

    def date_at(self, index: int) -> date:
        while len(self.days) <= index:
            if self.cal.is_working_day(self._cursor):
                self.days.append(self._cursor)
            self._cursor += timedelta(days=1)
        return self.days[index]

    def index_on_or_after(self, d: date) -> int:
        count, cur = 0, self.start
        while cur < d:
            count += self.cal.is_working_day(cur)
            cur += timedelta(days=1)
        return count


def reference_schedule(project: Project) -> ScheduleResult:
    _check_acyclic(project)
    cal = _NaiveCalendar(project)
    dur = {t.id: t.duration for t in project.tasks}

    # Earliest starts: begin at the lower bounds and push tasks later until
    # no dependency is violated.
    es: dict[str, int] = {}
    for t in project.tasks:
        floor = 0
        if t.start_no_earlier_than is not None:
            floor = max(floor, cal.index_on_or_after(t.start_no_earlier_than))
        es[t.id] = floor
    changed = True
    while changed:
        changed = False
        for d in project.dependencies:
            p, s = d.predecessor_id, d.successor_id
            v = _violation(d, es[p], es[p] + dur[p], es[s], es[s] + dur[s])
            if v > 0:
                es[s] += v
                changed = True

    finish = max((es[t] + dur[t] for t in dur), default=0)

    # Latest starts: begin with every task ending at the project finish and
    # pull predecessors earlier until no dependency is violated.
    ls = {tid: finish - dur[tid] for tid in dur}
    changed = True
    while changed:
        changed = False
        for d in project.dependencies:
            p, s = d.predecessor_id, d.successor_id
            v = _violation(d, ls[p], ls[p] + dur[p], ls[s], ls[s] + dur[s])
            if v > 0:
                ls[p] -= v
                changed = True

    tasks: dict[str, ScheduledTask] = {}
    for t in project.tasks:
        e, l, n = es[t.id], ls[t.id], t.duration
        last_e = e + n - 1 if n > 0 else e
        last_l = l + n - 1 if n > 0 else l
        tasks[t.id] = ScheduledTask(
            task_id=t.id, duration=n,
            es=e, ef=e + n, ls=l, lf=l + n,
            total_float=l - e, is_critical=(l == e),
            early_start=cal.date_at(e), early_finish=cal.date_at(last_e),
            late_start=cal.date_at(l), late_finish=cal.date_at(last_l),
        )

    input_pos = {t.id: i for i, t in enumerate(project.tasks)}
    critical = [t.id for t in project.tasks if tasks[t.id].is_critical]
    critical.sort(key=lambda tid: (tasks[tid].es, tasks[tid].ef, input_pos[tid]))
    critical_deps = []
    for i, d in enumerate(project.dependencies):
        p, s = tasks[d.predecessor_id], tasks[d.successor_id]
        if p.is_critical and s.is_critical and _violation(d, p.es, p.ef, s.es, s.ef) == 0:
            critical_deps.append(i)

    return ScheduleResult(
        tasks=tasks,
        project_start=cal.date_at(0),
        project_finish=cal.date_at(finish - 1 if finish > 0 else 0),
        project_duration=finish,
        critical_path=tuple(critical),
        critical_dependencies=tuple(critical_deps),
    )
