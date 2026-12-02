from datetime import date, datetime, time
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .models import ALL_DAYS


class ProfileIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    role: Literal["patient", "caregiver"]
    timezone: str = "America/New_York"

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Unknown timezone")
        return v


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    full_name: str
    role: str
    timezone: str


class MedicationIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    dose: str = Field(min_length=1, max_length=60)
    instructions: str = Field(default="", max_length=255)
    pills_remaining: int = Field(ge=0, le=10000)
    pills_per_dose: int = Field(default=1, ge=1, le=20)
    times: list[time] = Field(min_length=1, max_length=8)
    days_of_week: str = Field(default=ALL_DAYS, pattern=r"^[0-6]{1,7}$")

    @field_validator("name", "dose", "instructions")
    @classmethod
    def strip(cls, v: str) -> str:
        return v.strip()

    @field_validator("times")
    @classmethod
    def unique_sorted(cls, v: list[time]) -> list[time]:
        cleaned = sorted({t.replace(second=0, microsecond=0) for t in v})
        if len(cleaned) != len(v):
            raise ValueError("Each dose time must be different")
        return cleaned

    @field_validator("days_of_week")
    @classmethod
    def normalize_days(cls, v: str) -> str:
        return "".join(sorted(set(v)))


class MedicationOut(BaseModel):
    id: int
    name: str
    dose: str
    instructions: str
    pills_remaining: int
    pills_per_dose: int
    times: list[str]  # "HH:MM"
    days_of_week: str
    days_left: int | None


class DoseOut(BaseModel):
    id: int
    medication_id: int
    medication_name: str
    dose: str
    instructions: str
    scheduled_for: datetime
    local_time: str  # "8:00 AM" in the patient's timezone
    status: Literal["taken", "due", "missed", "upcoming"]
    taken_at: datetime | None
    pills_remaining: int


class TodayOut(BaseModel):
    date: date
    doses: list[DoseOut]
    counts: dict[str, int]


class ContactIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str = Field(min_length=3, max_length=30, pattern=r"^[0-9+()\-.\s]+$")
    relationship: str = Field(default="", max_length=60)


class ContactOut(ContactIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class AdherenceDay(BaseModel):
    date: date
    taken: int
    scheduled: int  # doses whose time has already passed (or were taken early)
