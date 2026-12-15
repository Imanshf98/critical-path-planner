"""Project validation, topological ordering and cycle detection."""

from __future__ import annotations

from collections import deque

from .errors import CycleError, ProjectValidationError
from .models import DependencyType, Project


def validate_project(project: Project) -> None:
    """Raise ProjectValidationError listing every structural problem found."""
    issues: list[str] = []
    seen: set[str] = set()
    for t in project.tasks:
        if not isinstance(t.id, str) or not t.id:
            issues.append(f"Task id must be a non-empty string, got {t.id!r}")
        elif t.id in seen:
            issues.append(f"Duplicate task id {t.id!r}")
        seen.add(t.id)
        if not isinstance(t.duration, int) or isinstance(t.duration, bool) or t.duration < 0:
            issues.append(f"Task {t.id!r}: duration must be an integer >= 0, got {t.duration!r}")
    for i, d in enumerate(project.dependencies):
        for role, tid in (("predecessor", d.predecessor_id), ("successor", d.successor_id)):
            if tid not in seen:
                issues.append(f"Dependency #{i}: unknown {role} {tid!r}")
        if not isinstance(d.type, DependencyType):
            issues.append(f"Dependency #{i}: invalid type {d.type!r}")
        if not isinstance(d.lag, int) or isinstance(d.lag, bool):
            issues.append(f"Dependency #{i}: lag must be an integer, got {d.lag!r}")
    if issues:
        raise ProjectValidationError(issues)


def topological_order(project: Project) -> list[str]:
    """Kahn's algorithm, O(V + E). Ties keep the input task order.

    Raises CycleError carrying one concrete cycle if the graph is not a DAG.
    """
    ids = [t.id for t in project.tasks]
    indegree = dict.fromkeys(ids, 0)
    succs: dict[str, list[str]] = {tid: [] for tid in ids}
    preds: dict[str, list[str]] = {tid: [] for tid in ids}
    for d in project.dependencies:
        succs[d.predecessor_id].append(d.successor_id)
        preds[d.successor_id].append(d.predecessor_id)
        indegree[d.successor_id] += 1

    queue = deque(tid for tid in ids if indegree[tid] == 0)
    order: list[str] = []
    while queue:
        tid = queue.popleft()
        order.append(tid)
        for s in succs[tid]:
            indegree[s] -= 1
            if indegree[s] == 0:
                queue.append(s)

    if len(order) != len(ids):
        raise CycleError(_find_cycle({tid for tid in ids if indegree[tid] > 0}, preds, ids))
    return order


def _find_cycle(remaining: set[str], preds: dict[str, list[str]], ids: list[str]) -> list[str]:
    """Extract one cycle from the nodes Kahn's algorithm could not release.

    Every remaining node still has a predecessor that is also remaining, so
    walking predecessor links must eventually revisit a node.
    """
    node = next(tid for tid in ids if tid in remaining)
    position: dict[str, int] = {}
    walk: list[str] = []
    while node not in position:
        position[node] = len(walk)
        walk.append(node)
        node = next(p for p in preds[node] if p in remaining)
    backward = walk[position[node]:]       # node <- ... (predecessor direction)
    forward = list(reversed(backward))      # dependency direction
    return forward + [forward[0]]
