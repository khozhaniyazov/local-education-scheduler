from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

OwnerType = Literal["student", "staff"]


def _validate_time(value: str) -> str:
    parts = value.split(":")
    if len(parts) != 2:
        raise ValueError("time must be HH:MM")
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("time must be HH:MM")
    return f"{hour:02d}:{minute:02d}"


class StudentIn(BaseModel):
    name: str = Field(min_length=1)
    notes: str = ""


class Student(StudentIn):
    id: int


class StaffIn(BaseModel):
    name: str = Field(min_length=1)
    notes: str = ""


class Staff(StaffIn):
    id: int


class RoomIn(BaseModel):
    name: str = Field(min_length=1)


class Room(RoomIn):
    id: int


class AvailabilityWindowIn(BaseModel):
    owner_type: OwnerType
    owner_id: int
    weekday: int = Field(ge=0, le=6)
    start_time: str
    end_time: str

    @field_validator("start_time", "end_time")
    @classmethod
    def valid_time(cls, value: str) -> str:
        return _validate_time(value)


class AvailabilityWindow(AvailabilityWindowIn):
    id: int


class SessionRequirementIn(BaseModel):
    student_id: int
    staff_id: int
    room_id: int
    weekly_count: int = Field(default=1, ge=1)
    chain_group: str | None = None
    chain_order: int | None = None
    notes: str = ""


class SessionRequirement(SessionRequirementIn):
    id: int
    student_name: str | None = None
    staff_name: str | None = None
    room_name: str | None = None


class GeneratedSession(BaseModel):
    id: int
    requirement_id: int
    occurrence_index: int
    weekday: int
    start_time: str
    end_time: str
    locked: bool
    student_id: int
    student_name: str
    staff_id: int
    staff_name: str
    room_id: int
    room_name: str
    chain_group: str | None = None
    chain_order: int | None = None


class UnscheduledSession(BaseModel):
    id: int
    requirement_id: int
    occurrence_index: int
    reason: str
    student_name: str
    staff_name: str
    room_name: str
    chain_group: str | None = None
    chain_order: int | None = None


class ScheduleResponse(BaseModel):
    sessions: list[GeneratedSession]
    unscheduled: list[UnscheduledSession]
