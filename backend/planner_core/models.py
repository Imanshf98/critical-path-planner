"""Domain models for the scheduling core (standard library only).

These immutable dataclasses are the engine's input and output contract. The
REST layer (Phase 2) maps its Pydantic schemas onto them, which keeps the core
free of any framework dependency.

Semantics, on the working-day axis (see ``calendar.py``):

* A task occupies the half-open range ``[es, ef)`` with ``ef = es + duration``.
  Its first working day is ``es`` and its last is ``ef - 1``. A milestone
  (duration 0) has ``es == ef``.
* Dependency constraints, with ``lag`` in working days (negative = lead):

  ====  =====================================
  FS    succ.start  >= pred.finish + lag
  SS    succ.start  >= pred.start  + lag
  FF    succ.finish >= pred.finish + lag
  SF    succ.finish >= pred.start  + lag
  ====  =====================================

* No task starts before the project start (index 0), nor before its
  ``start_no_earlier_than`` date (rolled forward to a working day). Dragging a
  bar in the Gantt view sets this constraint.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum

from .calendar import WorkCalendar


class DependencyType(str, Enum):
    FS = "FS"  # Finish-to-Start
    SS = "SS"  # Start-to-Start
    FF = "FF"  # Finish-to-Finish
    SF = "SF"  # Start-to-Finish


@dataclass(frozen=True)
class Task:
    id: str
    duration: int  # working days, >= 0 (0 = milestone)
    name: str = ""
    start_no_earlier_than: date | None = None


@dataclass(frozen=True)
class Dependency:
    predecessor_id: str
    successor_id: str
    type: DependencyType = DependencyType.FS
    lag: int = 0  # working days; negative values are leads


@dataclass(frozen=True)
class Project:
    start_date: date
    tasks: tuple[Task, ...]
    dependencies: tuple[Dependency, ...] = ()
    calendar: WorkCalendar = field(default_factory=WorkCalendar)


@dataclass(frozen=True)
class ScheduledTask:
    task_id: str
    duration: int
    # Working-day indices; finishes are exclusive (ef = es + duration).
    es: int
    ef: int
    ls: int
    lf: int
    total_float: int
    is_critical: bool
    # Calendar dates; finish dates are the last working day the task occupies
    # (for a milestone, the same date as its start).
    early_start: date
    early_finish: date
    late_start: date
    late_finish: date


@dataclass(frozen=True)
class ScheduleResult:
    tasks: dict[str, ScheduledTask]
    project_start: date            # first working day of the project
    project_finish: date           # last working day of the project
    project_duration: int          # working days (max ef)
    critical_path: tuple[str, ...]  # critical task ids, ordered by (es, ef, input order)
    critical_dependencies: tuple[int, ...]  # indices into project.dependencies
