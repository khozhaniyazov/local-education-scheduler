from backend.app.solver import (
    Availability,
    LockedSession,
    Requirement,
    REASON_CHAIN_IMPOSSIBLE,
    REASON_NO_SHARED_AVAILABILITY,
    generate_day_slots,
    solve_schedule,
)


def full_day(owner_type: str, owner_id: int, weekday: int = 0) -> Availability:
    return Availability(owner_type, owner_id, weekday, "09:00", "18:20")


def test_generate_day_slots_uses_40_minute_grid() -> None:
    assert generate_day_slots("09:00", "11:00") == ("09:00", "09:40", "10:20")


def test_simple_solvable_schedule() -> None:
    result = solve_schedule(
        requirements=[Requirement(id=1, student_id=1, staff_id=1, room_id=1)],
        availability=[full_day("student", 1), full_day("staff", 1)],
    )

    assert len(result.scheduled) == 1
    assert result.unscheduled == ()


def test_missing_shared_availability_is_unscheduled() -> None:
    result = solve_schedule(
        requirements=[Requirement(id=1, student_id=1, staff_id=1, room_id=1)],
        availability=[
            Availability("student", 1, 0, "09:00", "09:40"),
            Availability("staff", 1, 0, "10:20", "11:00"),
        ],
    )

    assert result.scheduled == ()
    assert result.unscheduled[0].reason == REASON_NO_SHARED_AVAILABILITY


def test_room_conflict_schedules_only_one_when_room_slot_is_limited() -> None:
    result = solve_schedule(
        requirements=[
            Requirement(id=1, student_id=1, staff_id=1, room_id=1),
            Requirement(id=2, student_id=2, staff_id=2, room_id=1),
        ],
        availability=[
            Availability("student", 1, 0, "09:00", "09:40"),
            Availability("student", 2, 0, "09:00", "09:40"),
            Availability("staff", 1, 0, "09:00", "09:40"),
            Availability("staff", 2, 0, "09:00", "09:40"),
        ],
    )

    assert len(result.scheduled) == 1
    assert len(result.unscheduled) == 1
    assert result.unscheduled[0].reason == "room conflict"


def test_hard_chain_places_sessions_back_to_back() -> None:
    result = solve_schedule(
        requirements=[
            Requirement(id=1, student_id=1, staff_id=1, room_id=1, chain_group="A", chain_order=1),
            Requirement(id=2, student_id=1, staff_id=2, room_id=2, chain_group="A", chain_order=2),
        ],
        availability=[
            Availability("student", 1, 0, "09:00", "10:20"),
            Availability("staff", 1, 0, "09:00", "09:40"),
            Availability("staff", 2, 0, "09:40", "10:20"),
        ],
    )

    scheduled = sorted(result.scheduled, key=lambda item: item.start_time)
    assert [item.requirement_id for item in scheduled] == [1, 2]
    assert [item.start_time for item in scheduled] == ["09:00", "09:40"]
    assert result.unscheduled == ()


def test_hard_chain_is_unscheduled_when_consecutive_slots_do_not_exist() -> None:
    result = solve_schedule(
        requirements=[
            Requirement(id=1, student_id=1, staff_id=1, room_id=1, chain_group="A", chain_order=1),
            Requirement(id=2, student_id=1, staff_id=2, room_id=2, chain_group="A", chain_order=2),
        ],
        availability=[
            Availability("student", 1, 0, "09:00", "11:00"),
            Availability("staff", 1, 0, "09:00", "09:40"),
            Availability("staff", 2, 0, "10:20", "11:00"),
        ],
    )

    assert result.scheduled == ()
    assert len(result.unscheduled) == 2
    assert {item.reason for item in result.unscheduled} == {REASON_CHAIN_IMPOSSIBLE}


def test_locked_session_blocks_regeneration() -> None:
    result = solve_schedule(
        requirements=[
            Requirement(id=1, student_id=1, staff_id=1, room_id=1),
            Requirement(id=2, student_id=2, staff_id=2, room_id=1),
        ],
        availability=[
            Availability("student", 1, 0, "09:00", "10:20"),
            Availability("student", 2, 0, "09:00", "09:40"),
            Availability("staff", 1, 0, "09:00", "10:20"),
            Availability("staff", 2, 0, "09:00", "09:40"),
        ],
        locked_sessions=[
            LockedSession(
                requirement_id=1,
                occurrence_index=0,
                weekday=0,
                start_time="09:00",
                student_id=1,
                staff_id=1,
                room_id=1,
            )
        ],
    )

    assert len(result.scheduled) == 0
    assert len(result.unscheduled) == 1
    assert result.unscheduled[0].requirement_id == 2
    assert result.unscheduled[0].reason == "room conflict"
