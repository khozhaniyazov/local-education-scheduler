from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Response, status
from fastapi.middleware.cors import CORSMiddleware

from backend.app.db import connect, init_db, row_to_dict
from backend.app.schemas import (
    AvailabilityWindow,
    AvailabilityWindowIn,
    Room,
    RoomIn,
    ScheduleResponse,
    SessionRequirement,
    SessionRequirementIn,
    Staff,
    StaffIn,
    Student,
    StudentIn,
)
from backend.app.solver import (
    Availability,
    LockedSession,
    Requirement,
    end_time,
    solve_schedule,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Local Educational Centre Scheduler", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/students", response_model=list[Student])
def list_students() -> list[dict]:
    return _list_simple("students")


@app.post("/api/students", response_model=Student, status_code=status.HTTP_201_CREATED)
def create_student(payload: StudentIn) -> dict:
    return _create_simple("students", {"name": payload.name, "notes": payload.notes})


@app.put("/api/students/{student_id}", response_model=Student)
def update_student(student_id: int, payload: StudentIn) -> dict:
    return _update_simple("students", student_id, {"name": payload.name, "notes": payload.notes})


@app.delete("/api/students/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_student(student_id: int) -> Response:
    with connect() as conn:
        _ensure_exists(conn, "students", student_id)
        conn.execute("DELETE FROM availability_windows WHERE owner_type = 'student' AND owner_id = ?", (student_id,))
        conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/api/staff", response_model=list[Staff])
def list_staff() -> list[dict]:
    return _list_simple("staff")


@app.post("/api/staff", response_model=Staff, status_code=status.HTTP_201_CREATED)
def create_staff(payload: StaffIn) -> dict:
    return _create_simple("staff", {"name": payload.name, "notes": payload.notes})


@app.put("/api/staff/{staff_id}", response_model=Staff)
def update_staff(staff_id: int, payload: StaffIn) -> dict:
    return _update_simple("staff", staff_id, {"name": payload.name, "notes": payload.notes})


@app.delete("/api/staff/{staff_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_staff(staff_id: int) -> Response:
    with connect() as conn:
        _ensure_exists(conn, "staff", staff_id)
        conn.execute("DELETE FROM availability_windows WHERE owner_type = 'staff' AND owner_id = ?", (staff_id,))
        conn.execute("DELETE FROM staff WHERE id = ?", (staff_id,))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/api/rooms", response_model=list[Room])
def list_rooms() -> list[dict]:
    return _list_simple("rooms")


@app.post("/api/rooms", response_model=Room, status_code=status.HTTP_201_CREATED)
def create_room(payload: RoomIn) -> dict:
    return _create_simple("rooms", {"name": payload.name})


@app.put("/api/rooms/{room_id}", response_model=Room)
def update_room(room_id: int, payload: RoomIn) -> dict:
    return _update_simple("rooms", room_id, {"name": payload.name})


@app.delete("/api/rooms/{room_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_room(room_id: int) -> Response:
    _delete_simple("rooms", room_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/api/availability", response_model=list[AvailabilityWindow])
def list_availability() -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT * FROM availability_windows
            ORDER BY owner_type, owner_id, weekday, start_time
            """
        ).fetchall()
    return [row_to_dict(row) for row in rows]


@app.post("/api/availability", response_model=AvailabilityWindow, status_code=status.HTTP_201_CREATED)
def create_availability(payload: AvailabilityWindowIn) -> dict:
    if payload.start_time >= payload.end_time:
        raise HTTPException(status_code=422, detail="start_time must be before end_time")
    with connect() as conn:
        _ensure_exists(conn, "students" if payload.owner_type == "student" else "staff", payload.owner_id)
        cursor = conn.execute(
            """
            INSERT INTO availability_windows (owner_type, owner_id, weekday, start_time, end_time)
            VALUES (?, ?, ?, ?, ?)
            """,
            (payload.owner_type, payload.owner_id, payload.weekday, payload.start_time, payload.end_time),
        )
        row = conn.execute("SELECT * FROM availability_windows WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return row_to_dict(row)


@app.delete("/api/availability/{availability_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_availability(availability_id: int) -> Response:
    _delete_simple("availability_windows", availability_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/api/requirements", response_model=list[SessionRequirement])
def list_requirements() -> list[dict]:
    with connect() as conn:
        rows = conn.execute(_REQUIREMENT_SELECT).fetchall()
    return [row_to_dict(row) for row in rows]


@app.post("/api/requirements", response_model=SessionRequirement, status_code=status.HTTP_201_CREATED)
def create_requirement(payload: SessionRequirementIn) -> dict:
    with connect() as conn:
        _ensure_exists(conn, "students", payload.student_id)
        _ensure_exists(conn, "staff", payload.staff_id)
        _ensure_exists(conn, "rooms", payload.room_id)
        cursor = conn.execute(
            """
            INSERT INTO session_requirements
                (student_id, staff_id, room_id, weekly_count, chain_group, chain_order, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.student_id,
                payload.staff_id,
                payload.room_id,
                payload.weekly_count,
                _clean_optional_text(payload.chain_group),
                payload.chain_order,
                payload.notes,
            ),
        )
        row = conn.execute(_REQUIREMENT_SELECT + " WHERE sr.id = ?", (cursor.lastrowid,)).fetchone()
    return row_to_dict(row)


@app.put("/api/requirements/{requirement_id}", response_model=SessionRequirement)
def update_requirement(requirement_id: int, payload: SessionRequirementIn) -> dict:
    with connect() as conn:
        _ensure_exists(conn, "session_requirements", requirement_id)
        _ensure_exists(conn, "students", payload.student_id)
        _ensure_exists(conn, "staff", payload.staff_id)
        _ensure_exists(conn, "rooms", payload.room_id)
        conn.execute(
            """
            UPDATE session_requirements
            SET student_id = ?, staff_id = ?, room_id = ?, weekly_count = ?,
                chain_group = ?, chain_order = ?, notes = ?
            WHERE id = ?
            """,
            (
                payload.student_id,
                payload.staff_id,
                payload.room_id,
                payload.weekly_count,
                _clean_optional_text(payload.chain_group),
                payload.chain_order,
                payload.notes,
                requirement_id,
            ),
        )
        row = conn.execute(_REQUIREMENT_SELECT + " WHERE sr.id = ?", (requirement_id,)).fetchone()
    return row_to_dict(row)


@app.delete("/api/requirements/{requirement_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_requirement(requirement_id: int) -> Response:
    _delete_simple("session_requirements", requirement_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/api/schedule", response_model=ScheduleResponse)
def get_schedule() -> dict:
    return _read_schedule()


@app.post("/api/generate", response_model=ScheduleResponse)
def generate_schedule() -> dict:
    with connect() as conn:
        requirements = [
            Requirement(
                id=row["id"],
                student_id=row["student_id"],
                staff_id=row["staff_id"],
                room_id=row["room_id"],
                weekly_count=row["weekly_count"],
                chain_group=row["chain_group"],
                chain_order=row["chain_order"],
            )
            for row in conn.execute("SELECT * FROM session_requirements").fetchall()
        ]
        availability = [
            Availability(
                owner_type=row["owner_type"],
                owner_id=row["owner_id"],
                weekday=row["weekday"],
                start_time=row["start_time"],
                end_time=row["end_time"],
            )
            for row in conn.execute("SELECT * FROM availability_windows").fetchall()
        ]
        locked = [
            LockedSession(
                requirement_id=row["requirement_id"],
                occurrence_index=row["occurrence_index"],
                weekday=row["weekday"],
                start_time=row["start_time"],
                student_id=row["student_id"],
                staff_id=row["staff_id"],
                room_id=row["room_id"],
            )
            for row in conn.execute(
                """
                SELECT gs.*, sr.student_id, sr.staff_id, sr.room_id
                FROM generated_sessions gs
                JOIN session_requirements sr ON sr.id = gs.requirement_id
                WHERE gs.locked = 1
                """
            ).fetchall()
        ]

        result = solve_schedule(requirements, availability, locked)
        conn.execute("DELETE FROM generated_sessions WHERE locked = 0")
        conn.execute("DELETE FROM unscheduled_sessions")
        for session in result.scheduled:
            conn.execute(
                """
                INSERT OR REPLACE INTO generated_sessions
                    (requirement_id, occurrence_index, weekday, start_time, locked)
                VALUES (?, ?, ?, ?, 0)
                """,
                (
                    session.requirement_id,
                    session.occurrence_index,
                    session.weekday,
                    session.start_time,
                ),
            )
        for item in result.unscheduled:
            conn.execute(
                """
                INSERT INTO unscheduled_sessions (requirement_id, occurrence_index, reason)
                VALUES (?, ?, ?)
                """,
                (item.requirement_id, item.occurrence_index, item.reason),
            )
    return _read_schedule()


@app.post("/api/sessions/{session_id}/lock", response_model=ScheduleResponse)
def lock_session(session_id: int) -> dict:
    _set_lock(session_id, True)
    return _read_schedule()


@app.post("/api/sessions/{session_id}/unlock", response_model=ScheduleResponse)
def unlock_session(session_id: int) -> dict:
    _set_lock(session_id, False)
    return _read_schedule()


_REQUIREMENT_SELECT = """
    SELECT
        sr.*,
        students.name AS student_name,
        staff.name AS staff_name,
        rooms.name AS room_name
    FROM session_requirements sr
    JOIN students ON students.id = sr.student_id
    JOIN staff ON staff.id = sr.staff_id
    JOIN rooms ON rooms.id = sr.room_id
"""


def _list_simple(table: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
    return [row_to_dict(row) for row in rows]


def _create_simple(table: str, values: dict) -> dict:
    columns = ", ".join(values.keys())
    placeholders = ", ".join("?" for _ in values)
    with connect() as conn:
        cursor = conn.execute(
            f"INSERT INTO {table} ({columns}) VALUES ({placeholders})",
            tuple(values.values()),
        )
        row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return row_to_dict(row)


def _update_simple(table: str, item_id: int, values: dict) -> dict:
    assignments = ", ".join(f"{column} = ?" for column in values)
    with connect() as conn:
        _ensure_exists(conn, table, item_id)
        conn.execute(
            f"UPDATE {table} SET {assignments} WHERE id = ?",
            tuple(values.values()) + (item_id,),
        )
        row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (item_id,)).fetchone()
    return row_to_dict(row)


def _delete_simple(table: str, item_id: int) -> None:
    with connect() as conn:
        _ensure_exists(conn, table, item_id)
        conn.execute(f"DELETE FROM {table} WHERE id = ?", (item_id,))


def _ensure_exists(conn, table: str, item_id: int) -> None:
    row = conn.execute(f"SELECT id FROM {table} WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"{table} item not found")


def _clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _read_schedule() -> dict:
    with connect() as conn:
        session_rows = conn.execute(
            """
            SELECT
                gs.id,
                gs.requirement_id,
                gs.occurrence_index,
                gs.weekday,
                gs.start_time,
                gs.locked,
                sr.student_id,
                students.name AS student_name,
                sr.staff_id,
                staff.name AS staff_name,
                sr.room_id,
                rooms.name AS room_name,
                sr.chain_group,
                sr.chain_order
            FROM generated_sessions gs
            JOIN session_requirements sr ON sr.id = gs.requirement_id
            JOIN students ON students.id = sr.student_id
            JOIN staff ON staff.id = sr.staff_id
            JOIN rooms ON rooms.id = sr.room_id
            ORDER BY gs.weekday, gs.start_time, students.name, staff.name
            """
        ).fetchall()
        unscheduled_rows = conn.execute(
            """
            SELECT
                us.id,
                us.requirement_id,
                us.occurrence_index,
                us.reason,
                students.name AS student_name,
                staff.name AS staff_name,
                rooms.name AS room_name,
                sr.chain_group,
                sr.chain_order
            FROM unscheduled_sessions us
            JOIN session_requirements sr ON sr.id = us.requirement_id
            JOIN students ON students.id = sr.student_id
            JOIN staff ON staff.id = sr.staff_id
            JOIN rooms ON rooms.id = sr.room_id
            ORDER BY students.name, staff.name, us.occurrence_index
            """
        ).fetchall()

    sessions = []
    for row in session_rows:
        item = row_to_dict(row)
        item["locked"] = bool(item["locked"])
        item["end_time"] = end_time(item["start_time"])
        sessions.append(item)
    return {
        "sessions": sessions,
        "unscheduled": [row_to_dict(row) for row in unscheduled_rows],
    }


def _set_lock(session_id: int, locked: bool) -> None:
    with connect() as conn:
        session = conn.execute(
            """
            SELECT gs.*, sr.chain_group
            FROM generated_sessions gs
            JOIN session_requirements sr ON sr.id = gs.requirement_id
            WHERE gs.id = ?
            """,
            (session_id,),
        ).fetchone()
        if session is None:
            raise HTTPException(status_code=404, detail="session not found")

        value = 1 if locked else 0
        if session["chain_group"]:
            conn.execute(
                """
                UPDATE generated_sessions
                SET locked = ?
                WHERE occurrence_index = ?
                  AND requirement_id IN (
                    SELECT id FROM session_requirements WHERE chain_group = ?
                  )
                """,
                (value, session["occurrence_index"], session["chain_group"]),
            )
        else:
            conn.execute("UPDATE generated_sessions SET locked = ? WHERE id = ?", (value, session_id))
