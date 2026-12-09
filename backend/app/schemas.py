import re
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


class DoctorShareIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)


class DoctorOut(BaseModel):
    id: str
    full_name: str
    email: str
    shared_at: datetime


class PatientSummary(BaseModel):
    id: str
    full_name: str
    email: str
    counts: dict[str, int]  # today's taken / due / missed / upcoming
    needs_review: bool  # at least one missed dose today
    low_supply: int  # medicines with a week or less left
    shared_at: datetime


class PatientRecord(PatientSummary):
    timezone: str
    date: date
    doses: list[DoseOut]
    medications: list[MedicationOut]
    adherence: list[AdherenceDay]


# ---------------------------------------------------------------- reminders

class ReminderSettingsIn(BaseModel):
    phone: str = Field(default="", max_length=30)
    call_enabled: bool = False
    email_enabled: bool = False


class NotificationOut(BaseModel):
    id: int
    kind: str  # due | missed | test | invite
    channel: str  # call | email
    recipient: str
    status: str  # queued | sent | simulated | failed
    detail: str
    medication_name: str | None
    created_at: datetime


class ReminderSettingsOut(BaseModel):
    phone: str
    phone_verified: bool  # reminder calls only start once the number is verified
    call_enabled: bool
    email_enabled: bool
    email: str
    calls_live: bool  # False = simulated mode (no Twilio credentials on the server)
    press_one_live: bool = False  # calls ask "press 1 once you've taken it"
    email_live: bool
    recent: list[NotificationOut]


class VerifyStartOut(BaseModel):
    status: str  # sent | simulated | failed
    detail: str
    demo_code: str | None  # only in simulated mode, where no phone can ring


class VerifyConfirmIn(BaseModel):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


# ---------------------------------------------------------------- caregivers

class CaregiverInviteIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)

    @field_validator("email")
    @classmethod
    def looks_like_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            raise ValueError("Enter a full email address, like name@example.com")
        return v


class CaregiverOut(BaseModel):
    id: int
    email: str
    full_name: str | None  # once they've accepted
    status: Literal["pending", "accepted", "expired"]
    invited_at: datetime
    expires_at: datetime
    invite_url: str | None  # pending invitations only, so the patient can share it themselves
    email_status: str | None = None  # set right after sending: sent | simulated | failed


class InviteForMe(BaseModel):
    id: int
    patient_name: str
    invited_at: datetime


class InviteAcceptIn(BaseModel):
    token: str = Field(min_length=10, max_length=64)


# ---------------------------------------------------------------- label scan

class LabelIn(BaseModel):
    text: str = Field(max_length=6000)


class LabelPhotoIn(BaseModel):
    """A photo of a label, base64-encoded (the app shrinks it to a JPEG first)."""

    image_base64: str = Field(min_length=100, max_length=4_100_000)
    mime_type: Literal["image/jpeg", "image/png", "image/webp"] = "image/jpeg"


class LabelReaderOut(BaseModel):
    # True when label photos are read by the server (Gemini) instead of on the device.
    photo_reader: bool


class LabelOut(BaseModel):
    name: str
    dose: str
    instructions: str
    pills_remaining: int | None
    pills_per_dose: int | None
    times: list[str]
    found: list[str]
