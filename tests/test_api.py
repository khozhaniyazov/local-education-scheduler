import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("SCHEDULER_DB", str(tmp_path / "test.sqlite"))
    from backend.app.db import init_db
    from backend.app.main import app

    init_db()
    return TestClient(app)


def create_core_records(client: TestClient) -> dict[str, int]:
    student_id = client.post("/api/students", json={"name": "Aruzhan", "notes": ""}).json()["id"]
    staff_id = client.post("/api/staff", json={"name": "Teacher A", "notes": ""}).json()["id"]
    room_id = client.post("/api/rooms", json={"name": "Room 1"}).json()["id"]
    return {"student_id": student_id, "staff_id": staff_id, "room_id": room_id}


def test_generate_simple_schedule(client: TestClient) -> None:
    ids = create_core_records(client)
    client.post(
        "/api/availability",
        json={"owner_type": "student", "owner_id": ids["student_id"], "weekday": 0, "start_time": "09:00", "end_time": "10:20"},
    )
    client.post(
        "/api/availability",
        json={"owner_type": "staff", "owner_id": ids["staff_id"], "weekday": 0, "start_time": "09:00", "end_time": "10:20"},
    )
    client.post("/api/requirements", json={**ids, "weekly_count": 1, "notes": ""})

    response = client.post("/api/generate")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["sessions"]) == 1
    assert payload["sessions"][0]["student_name"] == "Aruzhan"
    assert payload["sessions"][0]["end_time"] == "09:40"
    assert payload["unscheduled"] == []


def test_lock_then_regenerate_keeps_locked_session(client: TestClient) -> None:
    ids = create_core_records(client)
    client.post(
        "/api/availability",
        json={"owner_type": "student", "owner_id": ids["student_id"], "weekday": 0, "start_time": "09:00", "end_time": "10:20"},
    )
    client.post(
        "/api/availability",
        json={"owner_type": "staff", "owner_id": ids["staff_id"], "weekday": 0, "start_time": "09:00", "end_time": "10:20"},
    )
    client.post("/api/requirements", json={**ids, "weekly_count": 1, "notes": ""})
    first = client.post("/api/generate").json()
    session_id = first["sessions"][0]["id"]
    locked = client.post(f"/api/sessions/{session_id}/lock").json()

    assert locked["sessions"][0]["locked"] is True

    regenerated = client.post("/api/generate").json()

    assert len(regenerated["sessions"]) == 1
    assert regenerated["sessions"][0]["id"] == session_id
    assert regenerated["sessions"][0]["locked"] is True
