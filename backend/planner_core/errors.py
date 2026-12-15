"""Exceptions raised by the scheduling core."""

from __future__ import annotations


class SchedulingError(Exception):
    """Base class for every error the scheduling core raises."""


class ProjectValidationError(SchedulingError):
    """The project definition is malformed (unknown ids, bad durations, ...).

    ``issues`` holds one human-readable message per problem found, so a caller
    (e.g. the REST layer) can report all of them at once.
    """

    def __init__(self, issues: list[str]):
        self.issues = list(issues)
        super().__init__("Invalid project: " + "; ".join(self.issues))


class CycleError(SchedulingError):
    """The dependency graph contains a circular dependency.

    ``cycle`` is a closed walk of task ids, first id repeated at the end,
    e.g. ``["A", "B", "C", "A"]`` meaning A -> B -> C -> A.
    """

    def __init__(self, cycle: list[str]):
        self.cycle = list(cycle)
        super().__init__("Circular dependency detected: " + " -> ".join(self.cycle))
