from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Iterable

from ortools.sat.python import cp_model


SESSION_MINUTES = 40
DEFAULT_WORK_START = "09:00"
DEFAULT_WORK_END = "18:20"
DEFAULT_WORK_DAYS = tuple(range(5))
REASON_NO_SHARED_AVAILABILITY = "no shared availability"
REASON_CHAIN_IMPOSSIBLE = "chain impossible"
REASON_STAFF_CONFLICT = "staff conflict"
REASON_ROOM_CONFLICT = "room conflict"
REASON_STUDENT_CONFLICT = "student conflict"


@dataclass(frozen=True)
class Availability:
    owner_type: str
    owner_id: int
    weekday: int
    start_time: str
    end_time: str


@dataclass(frozen=True)
class Requirement:
    id: int
    student_id: int
    staff_id: int
    room_id: int
    weekly_count: int = 1
    chain_group: str | None = None
    chain_order: int | None = None


@dataclass(frozen=True)
class LockedSession:
    requirement_id: int
    occurrence_index: int
    weekday: int
    start_time: str
    student_id: int
    staff_id: int
    room_id: int


@dataclass(frozen=True)
class SessionCandidate:
    requirement_id: int
    occurrence_index: int
    student_id: int
    staff_id: int
    room_id: int
    weekday: int
    start_time: str


@dataclass(frozen=True)
class Placement:
    sessions: tuple[SessionCandidate, ...]


@dataclass(frozen=True)
class Task:
    key: str
    kind: str
    sessions_template: tuple[tuple[int, int], ...]
    placements: tuple[Placement, ...]


@dataclass(frozen=True)
class ScheduledSession:
    requirement_id: int
    occurrence_index: int
    weekday: int
    start_time: str


@dataclass(frozen=True)
class UnscheduledSession:
    requirement_id: int
    occurrence_index: int
    reason: str


@dataclass(frozen=True)
class SolverResult:
    scheduled: tuple[ScheduledSession, ...]
    unscheduled: tuple[UnscheduledSession, ...]


def parse_time(value: str) -> int:
    hour, minute = value.split(":")
    return int(hour) * 60 + int(minute)


def format_time(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def end_time(start_time: str) -> str:
    return format_time(parse_time(start_time) + SESSION_MINUTES)


def generate_day_slots(
    start_time: str = DEFAULT_WORK_START,
    end_time_value: str = DEFAULT_WORK_END,
) -> tuple[str, ...]:
    start = parse_time(start_time)
    end = parse_time(end_time_value)
    slots: list[str] = []
    current = start
    while current + SESSION_MINUTES <= end:
        slots.append(format_time(current))
        current += SESSION_MINUTES
    return tuple(slots)


def slot_fits_window(slot_start: str, window_start: str, window_end: str) -> bool:
    start = parse_time(slot_start)
    return parse_time(window_start) <= start and start + SESSION_MINUTES <= parse_time(window_end)


def solve_schedule(
    requirements: Iterable[Requirement],
    availability: Iterable[Availability],
    locked_sessions: Iterable[LockedSession] = (),
    work_days: Iterable[int] = DEFAULT_WORK_DAYS,
    work_start: str = DEFAULT_WORK_START,
    work_end: str = DEFAULT_WORK_END,
) -> SolverResult:
    reqs = tuple(requirements)
    windows = tuple(availability)
    locked = tuple(locked_sessions)
    days = tuple(work_days)
    slots = generate_day_slots(work_start, work_end)
    locked_busy = _busy_from_locked(locked)
    tasks, pre_unscheduled = _build_tasks(reqs, windows, locked, locked_busy, days, slots)

    if not tasks:
        return SolverResult(scheduled=(), unscheduled=tuple(pre_unscheduled))

    model = cp_model.CpModel()
    placement_vars: dict[tuple[str, int], cp_model.IntVar] = {}
    task_vars: dict[str, list[cp_model.IntVar]] = {}
    resource_map: dict[tuple[str, int, int, str], list[cp_model.IntVar]] = defaultdict(list)

    for task in tasks:
        vars_for_task: list[cp_model.IntVar] = []
        for index, placement in enumerate(task.placements):
            var = model.NewBoolVar(f"place_{task.key}_{index}")
            placement_vars[(task.key, index)] = var
            vars_for_task.append(var)
            for session in placement.sessions:
                for resource in _resources(session):
                    resource_map[resource].append(var)
        model.Add(sum(vars_for_task) <= 1)
        task_vars[task.key] = vars_for_task

    for vars_for_resource in resource_map.values():
        model.Add(sum(vars_for_resource) <= 1)

    objective_terms = []
    for task in tasks:
        scheduled_expr = sum(task_vars[task.key])
        objective_terms.append(100_000 * len(task.sessions_template) * scheduled_expr)

    objective_terms.extend(_adjacency_rewards(model, resource_map, days, slots, "student", 20))
    objective_terms.extend(_adjacency_rewards(model, resource_map, days, slots, "staff", 5))
    model.Maximize(sum(objective_terms))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 10
    solver.parameters.num_search_workers = 8
    status = solver.Solve(model)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return SolverResult(
            scheduled=(),
            unscheduled=tuple(
                pre_unscheduled
                + [
                    UnscheduledSession(requirement_id, occurrence, REASON_NO_SHARED_AVAILABILITY)
                    for task in tasks
                    for requirement_id, occurrence in task.sessions_template
                ]
            ),
        )

    scheduled: list[ScheduledSession] = []
    chosen_busy = set(locked_busy)
    unscheduled: list[UnscheduledSession] = list(pre_unscheduled)

    chosen_by_task: dict[str, Placement] = {}
    for task in tasks:
        for index, placement in enumerate(task.placements):
            if solver.BooleanValue(placement_vars[(task.key, index)]):
                chosen_by_task[task.key] = placement
                break

    for placement in chosen_by_task.values():
        for session in placement.sessions:
            scheduled.append(
                ScheduledSession(
                    requirement_id=session.requirement_id,
                    occurrence_index=session.occurrence_index,
                    weekday=session.weekday,
                    start_time=session.start_time,
                )
            )
            chosen_busy.update(_resources(session))

    for task in tasks:
        if task.key in chosen_by_task:
            continue
        reason = _conflict_reason(task, chosen_busy)
        for requirement_id, occurrence in task.sessions_template:
            unscheduled.append(UnscheduledSession(requirement_id, occurrence, reason))

    return SolverResult(scheduled=tuple(scheduled), unscheduled=tuple(unscheduled))


def _build_tasks(
    requirements: tuple[Requirement, ...],
    availability: tuple[Availability, ...],
    locked_sessions: tuple[LockedSession, ...],
    locked_busy: set[tuple[str, int, int, str]],
    days: tuple[int, ...],
    slots: tuple[str, ...],
) -> tuple[list[Task], list[UnscheduledSession]]:
    locked_req_occurrences = {
        (session.requirement_id, session.occurrence_index) for session in locked_sessions
    }
    chain_locked_occurrences = _chain_locked_occurrences(requirements, locked_req_occurrences)
    tasks: list[Task] = []
    unscheduled: list[UnscheduledSession] = []

    by_chain: dict[str, list[Requirement]] = defaultdict(list)
    singles: list[Requirement] = []
    for req in requirements:
        if req.chain_group:
            by_chain[req.chain_group].append(req)
        else:
            singles.append(req)

    for req in singles:
        for occurrence in range(req.weekly_count):
            if (req.id, occurrence) in locked_req_occurrences:
                continue
            availability_placements = _single_placements(req, occurrence, availability, set(), days, slots)
            placements = tuple(
                placement
                for placement in availability_placements
                if not _placement_conflicts_with_busy(placement, locked_busy)
            )
            if placements:
                tasks.append(
                    Task(
                        key=f"req_{req.id}_{occurrence}",
                        kind="single",
                        sessions_template=((req.id, occurrence),),
                        placements=tuple(placements),
                    )
                )
            else:
                reason = (
                    REASON_NO_SHARED_AVAILABILITY
                    if not availability_placements
                    else _conflict_reason(
                        Task(
                            key=f"req_{req.id}_{occurrence}",
                            kind="single",
                            sessions_template=((req.id, occurrence),),
                            placements=tuple(availability_placements),
                        ),
                        locked_busy,
                    )
                )
                unscheduled.append(
                    UnscheduledSession(req.id, occurrence, reason)
                )

    for group_name, group_reqs in by_chain.items():
        ordered = sorted(group_reqs, key=lambda item: (item.chain_order is None, item.chain_order or 0, item.id))
        counts = {req.weekly_count for req in ordered}
        if len(counts) != 1 or any(req.chain_order is None for req in ordered):
            for req in ordered:
                for occurrence in range(req.weekly_count):
                    if (req.id, occurrence) not in locked_req_occurrences:
                        unscheduled.append(
                            UnscheduledSession(req.id, occurrence, REASON_CHAIN_IMPOSSIBLE)
                        )
            continue

        weekly_count = ordered[0].weekly_count
        for occurrence in range(weekly_count):
            if (group_name, occurrence) in chain_locked_occurrences:
                continue
            availability_placements = _chain_placements(ordered, occurrence, availability, set(), days, slots)
            placements = tuple(
                placement
                for placement in availability_placements
                if not _placement_conflicts_with_busy(placement, locked_busy)
            )
            template = tuple((req.id, occurrence) for req in ordered)
            if placements:
                tasks.append(
                    Task(
                        key=f"chain_{group_name}_{occurrence}",
                        kind="chain",
                        sessions_template=template,
                        placements=tuple(placements),
                    )
                )
            else:
                reason = (
                    REASON_CHAIN_IMPOSSIBLE
                    if not availability_placements
                    else _conflict_reason(
                        Task(
                            key=f"chain_{group_name}_{occurrence}",
                            kind="chain",
                            sessions_template=template,
                            placements=tuple(availability_placements),
                        ),
                        locked_busy,
                    )
                )
                for req in ordered:
                    unscheduled.append(
                        UnscheduledSession(req.id, occurrence, reason)
                    )

    return tasks, unscheduled


def _single_placements(
    req: Requirement,
    occurrence: int,
    availability: tuple[Availability, ...],
    locked_busy: set[tuple[str, int, int, str]],
    days: tuple[int, ...],
    slots: tuple[str, ...],
) -> list[Placement]:
    placements: list[Placement] = []
    for day in days:
        for slot in slots:
            session = SessionCandidate(req.id, occurrence, req.student_id, req.staff_id, req.room_id, day, slot)
            if _session_is_valid(session, availability, locked_busy):
                placements.append(Placement((session,)))
    return placements


def _chain_placements(
    ordered: list[Requirement],
    occurrence: int,
    availability: tuple[Availability, ...],
    locked_busy: set[tuple[str, int, int, str]],
    days: tuple[int, ...],
    slots: tuple[str, ...],
) -> list[Placement]:
    placements: list[Placement] = []
    slot_minutes = [parse_time(slot) for slot in slots]
    valid_starts = {
        day: [
            format_time(start)
            for start in slot_minutes
            if all(format_time(start + SESSION_MINUTES * offset) in slots for offset in range(len(ordered)))
        ]
        for day in days
    }
    for day, starts in valid_starts.items():
        for chain_start in starts:
            base = parse_time(chain_start)
            sessions = tuple(
                SessionCandidate(
                    requirement_id=req.id,
                    occurrence_index=occurrence,
                    student_id=req.student_id,
                    staff_id=req.staff_id,
                    room_id=req.room_id,
                    weekday=day,
                    start_time=format_time(base + SESSION_MINUTES * index),
                )
                for index, req in enumerate(ordered)
            )
            if all(_session_is_valid(session, availability, locked_busy) for session in sessions):
                placements.append(Placement(sessions))
    return placements


def _session_is_valid(
    session: SessionCandidate,
    availability: tuple[Availability, ...],
    locked_busy: set[tuple[str, int, int, str]],
) -> bool:
    if any(resource in locked_busy for resource in _resources(session)):
        return False
    return _is_available("student", session.student_id, session.weekday, session.start_time, availability) and _is_available(
        "staff", session.staff_id, session.weekday, session.start_time, availability
    )


def _placement_conflicts_with_busy(
    placement: Placement,
    busy: set[tuple[str, int, int, str]],
) -> bool:
    return any(resource in busy for session in placement.sessions for resource in _resources(session))


def _is_available(
    owner_type: str,
    owner_id: int,
    weekday: int,
    slot_start: str,
    availability: tuple[Availability, ...],
) -> bool:
    return any(
        window.owner_type == owner_type
        and window.owner_id == owner_id
        and window.weekday == weekday
        and slot_fits_window(slot_start, window.start_time, window.end_time)
        for window in availability
    )


def _resources(session: SessionCandidate | LockedSession) -> tuple[tuple[str, int, int, str], ...]:
    return (
        ("student", session.student_id, session.weekday, session.start_time),
        ("staff", session.staff_id, session.weekday, session.start_time),
        ("room", session.room_id, session.weekday, session.start_time),
    )


def _busy_from_locked(locked_sessions: tuple[LockedSession, ...]) -> set[tuple[str, int, int, str]]:
    busy: set[tuple[str, int, int, str]] = set()
    for session in locked_sessions:
        busy.update(_resources(session))
    return busy


def _chain_locked_occurrences(
    requirements: tuple[Requirement, ...],
    locked_req_occurrences: set[tuple[int, int]],
) -> set[tuple[str, int]]:
    chain_by_req = {req.id: req.chain_group for req in requirements if req.chain_group}
    locked: set[tuple[str, int]] = set()
    for requirement_id, occurrence in locked_req_occurrences:
        chain_group = chain_by_req.get(requirement_id)
        if chain_group:
            locked.add((chain_group, occurrence))
    return locked


def _adjacency_rewards(
    model: cp_model.CpModel,
    resource_map: dict[tuple[str, int, int, str], list[cp_model.IntVar]],
    days: tuple[int, ...],
    slots: tuple[str, ...],
    resource_type: str,
    weight: int,
) -> list[cp_model.IntVar | cp_model.LinearExpr]:
    ids = sorted({key[1] for key in resource_map if key[0] == resource_type})
    rewards: list[cp_model.IntVar | cp_model.LinearExpr] = []
    for resource_id in ids:
        for day in days:
            for index, slot in enumerate(slots[:-1]):
                next_slot = slots[index + 1]
                current_vars = resource_map.get((resource_type, resource_id, day, slot))
                next_vars = resource_map.get((resource_type, resource_id, day, next_slot))
                if not current_vars or not next_vars:
                    continue
                current_expr = sum(current_vars)
                next_expr = sum(next_vars)
                adjacent = model.NewBoolVar(f"adj_{resource_type}_{resource_id}_{day}_{slot}")
                model.Add(adjacent <= current_expr)
                model.Add(adjacent <= next_expr)
                model.Add(adjacent >= current_expr + next_expr - 1)
                rewards.append(weight * adjacent)
    return rewards


def _conflict_reason(task: Task, busy: set[tuple[str, int, int, str]]) -> str:
    conflicts: Counter[str] = Counter()
    for placement in task.placements:
        placement_conflicts = {
            resource[0]
            for session in placement.sessions
            for resource in _resources(session)
            if resource in busy
        }
        conflicts.update(placement_conflicts)

    if not conflicts:
        return REASON_NO_SHARED_AVAILABILITY
    if conflicts[REASON_STAFF_CONFLICT.split()[0]] >= max(
        conflicts["room"], conflicts["student"]
    ):
        return REASON_STAFF_CONFLICT
    if conflicts["room"] >= conflicts["student"]:
        return REASON_ROOM_CONFLICT
    return REASON_STUDENT_CONFLICT
