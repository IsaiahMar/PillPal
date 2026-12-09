from datetime import datetime, time

from sqlalchemy import Boolean, ForeignKey, Integer, String, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .timeutil import UTCDateTime, utcnow

ALL_DAYS = "0123456"  # Monday=0 ... Sunday=6


class Profile(Base):
    """One row per Supabase auth user. `id` is the Supabase user id (JWT `sub`)."""

    __tablename__ = "profiles"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), default="")
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(16))  # "patient" | "caregiver" | "doctor"
    timezone: Mapped[str] = mapped_column(String(64), default="America/New_York")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class CareLink(Base):
    """A patient grants a caregiver read access. Used in weeks 10-12."""

    __tablename__ = "care_links"
    __table_args__ = (UniqueConstraint("patient_id", "caregiver_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    caregiver_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | accepted
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class DoctorLink(Base):
    """A patient shares their read-only records with a doctor. The patient can remove it any time."""

    __tablename__ = "doctor_links"
    __table_args__ = (UniqueConstraint("patient_id", "doctor_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    doctor_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Medication(Base):
    __tablename__ = "medications"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    dose: Mapped[str] = mapped_column(String(60))  # free text, e.g. "10 mg"
    instructions: Mapped[str] = mapped_column(String(255), default="")
    pills_remaining: Mapped[int] = mapped_column(Integer, default=0)
    pills_per_dose: Mapped[int] = mapped_column(Integer, default=1)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    schedule_times: Mapped[list["ScheduleTime"]] = relationship(
        back_populates="medication",
        cascade="all, delete-orphan",
        order_by="ScheduleTime.time_of_day",
    )


class ScheduleTime(Base):
    __tablename__ = "schedule_times"

    id: Mapped[int] = mapped_column(primary_key=True)
    medication_id: Mapped[int] = mapped_column(ForeignKey("medications.id"), index=True)
    time_of_day: Mapped[time] = mapped_column(Time)  # patient's local clock time
    days_of_week: Mapped[str] = mapped_column(String(7), default=ALL_DAYS)

    medication: Mapped[Medication] = relationship(back_populates="schedule_times")


class DoseEvent(Base):
    """One scheduled dose. The unique constraint makes double-logging impossible."""

    __tablename__ = "dose_events"
    __table_args__ = (UniqueConstraint("medication_id", "scheduled_for"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    medication_id: Mapped[int] = mapped_column(ForeignKey("medications.id"), index=True)
    scheduled_for: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending | taken | missed
    taken_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    logged_by: Mapped[str | None] = mapped_column(ForeignKey("profiles.id"), nullable=True)
    # How many pills were subtracted when marked taken, so Undo restores exactly that.
    pills_deducted: Mapped[int] = mapped_column(Integer, default=0)
    # Set by the missed-dose job (weeks 10-12) so the caregiver is emailed only once.
    caregiver_notified_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    medication: Mapped[Medication] = relationship()


class EmergencyContact(Base):
    __tablename__ = "emergency_contacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(30))
    relationship: Mapped[str] = mapped_column(String(60), default="")


class ReminderSettings(Base):
    """How a patient wants to be reminded. One row per patient, created on first save."""

    __tablename__ = "reminder_settings"

    patient_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), primary_key=True)
    phone: Mapped[str] = mapped_column(String(20), default="")  # E.164, e.g. +14155550123
    call_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    email_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class Notification(Base):
    """Every call or email PillPal sends (or tries to). Doubles as the "already sent" record:
    the unique constraint means one dose can only ever trigger one reminder per channel and person."""

    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("dose_event_id", "kind", "channel", "recipient"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    dose_event_id: Mapped[int | None] = mapped_column(ForeignKey("dose_events.id"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(10))  # due | missed | test | demo | invite | verify | pressed
    channel: Mapped[str] = mapped_column(String(10))  # call | email
    recipient: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(10), default="queued")  # queued | sent | simulated | failed
    detail: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


class CareInvite(Base):
    """A patient invites a caregiver by email. Accepting it creates the CareLink."""

    __tablename__ = "care_invites"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    email: Mapped[str] = mapped_column(String(255), index=True)
    token: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | accepted
    caregiver_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)


class CallKeypress(Base):
    """A reminder call that lets the patient press 1 to mark the doses taken. Twilio sends the
    keypress to a link carrying a random token; only the token's hash is stored. It expires and
    works once. An empty dose list means a test call (pressing 1 changes nothing)."""

    __tablename__ = "call_keypresses"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    dose_event_ids: Mapped[str] = mapped_column(String(255), default="")  # comma-separated
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class PhoneVerification(Base):
    """Proof that a patient can answer the phone number they entered. PillPal calls the number and
    reads out a code; reminder calls only go to a number once its code has been typed back in."""

    __tablename__ = "phone_verifications"

    patient_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), primary_key=True)
    phone: Mapped[str] = mapped_column(String(20))
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    doctor_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    medication_id: Mapped[int | None] = mapped_column(ForeignKey("medications.id"), nullable=True)
    subject: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), index=True)
    sender_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"))
    body: Mapped[str] = mapped_column(String(4000))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    read_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class DoctorNote(Base):
    __tablename__ = "doctor_notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    doctor_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    body: Mapped[str] = mapped_column(String(2000))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class DoctorReview(Base):
    __tablename__ = "doctor_reviews"
    patient_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), primary_key=True)
    doctor_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), primary_key=True)
    reviewed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    follow_up: Mapped[str | None] = mapped_column(String(10), nullable=True)
