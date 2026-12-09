"""Dose scheduling and logging -- the heart of PillPal.

Dose events for a day are created lazily the first time that day's schedule
is requested. Later, the reminder job will call the same function.
"""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from ..models import DoseEvent, Medication, Profile
from ..schemas import AdherenceDay
from ..timeutil import friendly_time


class AlreadyTaken(Exception):
    def __init__(self, taken_at: datetime | None):
        self.taken_at = taken_at


class NotTaken(Exception):
    pass


def local_day_bounds(tz: ZoneInfo, now: datetime):
    """(local date, start UTC, end UTC) for the patient's current day."""
    today = now.astimezone(tz).date()
    start = datetime.combine(today, time.min, tzinfo=tz).astimezone(timezone.utc)
    end = datetime.combine(today + timedelta(days=1), time.min, tzinfo=tz).astimezone(timezone.utc)
    return today, start, end


def ensure_today_events(db: Session, patient: Profile, now: datetime) -> list[DoseEvent]:
    tz = ZoneInfo(patient.timezone)
    today, start, end = local_day_bounds(tz, now)
    weekday = str(today.weekday())

    meds = db.scalars(
        select(Medication)
        .where(Medication.patient_id == patient.id, Medication.active.is_(True))
        .options(joinedload(Medication.schedule_times))
    ).unique().all()

    wanted = set()
    for med in meds:
        for st in med.schedule_times:
            if weekday in st.days_of_week:
                local_dt = datetime.combine(today, st.time_of_day, tzinfo=tz)
                wanted.add((med.id, local_dt.astimezone(timezone.utc)))

    def load():
        return db.scalars(
            select(DoseEvent)
            .join(Medication)
            .where(
                Medication.patient_id == patient.id,
                Medication.active.is_(True),
                DoseEvent.scheduled_for >= start,
                DoseEvent.scheduled_for < end,
            )
            .options(joinedload(DoseEvent.medication))
            .order_by(DoseEvent.scheduled_for, Medication.name)
        ).all()

    existing = {(e.medication_id, e.scheduled_for) for e in load()}
    missing = wanted - existing
    if missing:
        # One statement that skips rows another request created at the same moment, so a race
        # never aborts the transaction (on serverless hosts an aborted one can be left holding locks).
        insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
        rows = [{"medication_id": m, "scheduled_for": w, "status": "pending", "pills_deducted": 0} for m, w in missing]
        try:
            db.execute(insert(DoseEvent).values(rows).on_conflict_do_nothing(index_elements=["medication_id", "scheduled_for"]))
            db.commit()
        except IntegrityError:
            db.rollback()
    return load()


def display_status(event: DoseEvent, now: datetime, missed_after_minutes: int) -> str:
    if event.status == "taken":
        return "taken"
    if event.status == "missed" or now >= event.scheduled_for + timedelta(minutes=missed_after_minutes):
        return "missed"
    if now >= event.scheduled_for:
        return "due"
    return "upcoming"


def local_time_label(event: DoseEvent, tz: ZoneInfo) -> str:
    return friendly_time(event.scheduled_for.astimezone(tz).time())


def take_dose(db: Session, event: DoseEvent, user_id: str, now: datetime) -> DoseEvent:
    # Conditional update: only one request can flip pending -> taken, even on double-click.
    result = db.execute(
        update(DoseEvent)
        .where(DoseEvent.id == event.id, DoseEvent.status != "taken")
        .values(status="taken", taken_at=now, logged_by=user_id)
    )
    if result.rowcount == 0:
        db.rollback()
        db.refresh(event)
        raise AlreadyTaken(event.taken_at)

    med = db.scalars(
        select(Medication).where(Medication.id == event.medication_id).with_for_update()
    ).one()
    deducted = min(med.pills_remaining, med.pills_per_dose)
    med.pills_remaining -= deducted
    db.execute(update(DoseEvent).where(DoseEvent.id == event.id).values(pills_deducted=deducted))
    db.commit()
    db.refresh(event)
    db.refresh(med)
    return event


def undo_dose(db: Session, event: DoseEvent) -> DoseEvent:
    # Lock the row and re-read it so we restore exactly what was deducted.
    event = db.scalars(
        select(DoseEvent)
        .where(DoseEvent.id == event.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    if event.status != "taken":
        db.rollback()
        raise NotTaken()
    med = db.scalars(
        select(Medication).where(Medication.id == event.medication_id).with_for_update()
    ).one()
    med.pills_remaining += event.pills_deducted
    event.status = "pending"
    event.taken_at = None
    event.logged_by = None
    event.pills_deducted = 0
    db.commit()
    return event


def days_left(med: Medication) -> int | None:
    times = len(med.schedule_times)
    days = len(set(med.schedule_times[0].days_of_week)) if times else 0
    per_day = med.pills_per_dose * times * days / 7
    if per_day <= 0:
        return None
    return int(med.pills_remaining // per_day)


def adherence_days(db: Session, patient: Profile, now: datetime, days: int) -> list[AdherenceDay]:
    """Per-day taken vs. scheduled for the last `days` days (oldest first), in the patient's timezone.

    Only doses whose time has passed count as scheduled, so today isn't penalised for evening doses.
    Days PillPal has no record for come back as scheduled=0.
    """
    tz = ZoneInfo(patient.timezone)
    today = now.astimezone(tz).date()
    first = today - timedelta(days=days - 1)
    start = datetime.combine(first, time.min, tzinfo=tz).astimezone(timezone.utc)
    events = db.scalars(
        select(DoseEvent)
        .join(Medication)
        .where(
            Medication.patient_id == patient.id,
            DoseEvent.scheduled_for >= start,
            DoseEvent.scheduled_for <= now,
        )
    ).all()
    # Doses taken early (before their time) still count for their day.
    early = db.scalars(
        select(DoseEvent)
        .join(Medication)
        .where(Medication.patient_id == patient.id, DoseEvent.scheduled_for > now, DoseEvent.status == "taken")
    ).all()
    buckets = {first + timedelta(days=i): [0, 0] for i in range(days)}
    for e in [*events, *early]:
        d = e.scheduled_for.astimezone(tz).date()
        if d in buckets:
            buckets[d][1] += 1
            if e.status == "taken":
                buckets[d][0] += 1
    return [AdherenceDay(date=d, taken=t, scheduled=s) for d, (t, s) in buckets.items()]
