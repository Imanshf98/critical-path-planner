# Critical Path Planner

An offline-first project management tool with synchronized **Kanban** and
**auto-scheduling Gantt** views. When a task is delayed, resized or dragged,
the scheduling engine recalculates every dependent task's dates, respects
working calendars and holidays, and updates the **critical path (CPM)**.

| Phase | Scope | Status |
|-------|-------|--------|
| 1 | Pure-Python CPM scheduling engine + 2,000-project differential test suite | ✅ Done |
| 2 | FastAPI REST layer, local SQLite/JSON storage, synthetic project generator | 🗓️ Planned |
| 3 | React + TypeScript frontend: Gantt (drag/resize, critical path) + Kanban | 🗓️ Planned |

See the [Roadmap](#roadmap) for what Phases 2 and 3 will deliver.

## Folder structure

```
critical-path-planner/
├── README.md
├── backend/
│   ├── pyproject.toml
│   ├── planner_core/            # Phase 1: pure scheduling core (stdlib only, no I/O)
│   │   ├── __init__.py          #   public API: schedule(), models, errors
│   │   ├── models.py            #   Task, Dependency, Project, ScheduleResult (frozen dataclasses)
│   │   ├── calendar.py          #   WorkCalendar + WorkingDayAxis (date <-> working-day index)
│   │   ├── graph.py             #   validation, Kahn topological sort, cycle extraction
│   │   ├── engine.py            #   optimized CPM: forward/backward pass, float, critical path
│   │   ├── reference.py         #   brute-force fixed-point reference scheduler (for verification)
│   │   ├── generator.py         #   seeded random project / calendar / cycle generator
│   │   └── errors.py            #   SchedulingError, ProjectValidationError, CycleError
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_calendar.py     #   calendar axis vs day-by-day walk (200 random calendars)
│   │   ├── test_engine.py       #   hand-computed CPM examples for every dependency type
│   │   ├── test_cycles.py       #   self-loops, 3-cycles, 300 random injected cycles
│   │   └── test_differential.py #   2,000 random DAG projects: engine == reference
│   └── app/                     # Phase 2 (planned)
└── frontend/                    # Phase 3 (planned)
```

## Phase 1: scheduling engine

### Time model
Every date is mapped onto a *working-day axis*: index 0 is the first working
day on or after the project start. Durations and lags are counted in working
days, so the engine does all its CPM arithmetic on integers and skips weekends
and holidays by construction. A task occupies `[es, ef)` with `ef = es + duration`.
Duration 0 makes a milestone.

| Type | Constraint (lag < 0 is a lead)     |
|------|------------------------------------|
| FS   | succ.start  ≥ pred.finish + lag    |
| SS   | succ.start  ≥ pred.start  + lag    |
| FF   | succ.finish ≥ pred.finish + lag    |
| SF   | succ.finish ≥ pred.start  + lag    |

Tasks also cannot start before the project start or before their optional
`start_no_earlier_than` date. A Gantt drag will set that date in Phase 3.
`total_float = LS − ES`, and a task is critical when its float is 0.

### Usage
```python
from datetime import date
from planner_core import Project, Task, Dependency, DependencyType, WorkCalendar, schedule

project = Project(
    start_date=date(2025, 1, 6),
    tasks=(Task("design", 3), Task("build", 5), Task("docs", 2)),
    dependencies=(
        Dependency("design", "build"),
        Dependency("build", "docs", DependencyType.FF, lag=1),
    ),
    calendar=WorkCalendar(holidays=frozenset({date(2025, 1, 9)})),
)
result = schedule(project)
result.critical_path            # ('design', 'build', 'docs')
result.tasks["build"].early_start
```

### Verification
`reference.py` is an independent scheduler. It walks the calendar one day at
a time, relaxes constraint violations until nothing changes (no topological
sort), and detects cycles by unit-weight relaxation. `test_differential.py`
generates 2,000 random acyclic projects (1–80 tasks, FS/SS/FF/SF, lags and
leads, milestones, SNET constraints, irregular workweeks, holidays, unsorted
input). For each project it asserts exact equality on every ES/EF/LS/LF index,
date, float, critical flag, the critical path and the critical dependencies.
It also checks the engine's schedule against a declarative oracle: every
constraint holds, and every early start is pinned by some constraint.

## Running the tests

```powershell
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv -e . pytest pytest-xdist

.venv\Scripts\python -m pytest                                  # whole suite (2,517 tests)
.venv\Scripts\python -m pytest tests/test_differential.py -v    # just the 2,000 randomized projects
.venv\Scripts\python -m pytest -n auto                          # parallel
```

On macOS/Linux, use `.venv/bin/python` instead of `.venv\Scripts\python`.

## Roadmap

### Phase 2: REST API and local storage (planned)
FastAPI + Pydantic layer in `backend/app/`. It wraps `planner_core` without
changing it.

```
backend/app/
├── main.py              # FastAPI app, CORS for the local frontend
├── schemas.py           # Pydantic request/response models <-> planner_core dataclasses
├── storage/             # repository interface with SQLite and JSON-file implementations
├── routers/             # /projects, /tasks, /dependencies, /schedule, /samples
└── synthetic.py         # realistic sample projects of varying size (built on generator.py)
```

- CRUD for projects, tasks, dependencies and calendars (workweek + holidays).
- Every change returns the recomputed schedule: dates, float, critical path
  and critical dependencies.
- Circular dependencies are rejected with `409 Conflict` and the offending
  cycle. Validation errors list every issue at once.
- Task status (To Do / In Progress / Done) is stored alongside the schedule but
  does not affect it, so Kanban moves never break constraints.
- `POST /samples/{size}` loads a synthetic project (small / medium / large).
- Fully offline: no cloud services, no AI dependencies.

### Phase 3: React frontend (planned)
Vite + React + TypeScript + Tailwind in `frontend/`.

- **Gantt view:** task bars, dependency arrows, highlighted critical path,
  shaded weekends and holidays. Dragging a bar sets a "start no earlier than"
  date and resizing a bar changes its duration; both trigger live rescheduling.
- **Kanban view:** To Do / In Progress / Done columns backed by the same task
  store as the Gantt view.
- **Sample data loader:** a button to load synthetic projects of varying complexity.

### Later
Multi-user sync, CSV/PDF export, resource leveling.
