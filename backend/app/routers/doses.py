from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_db
from ..deps import get_now, get_patient
from ..models import DoseEvent, Medication, Profile
from ..schemas import AdherenceDay, DoseOut, TodayOut
from ..services import doses as svc
from ..timeutil import friendly_time

router = APIRouter(prefix="/api", tags=["doses"])


def to_out(event: DoseEvent, tz: ZoneInfo, now: datetime, settings: Settings) -> DoseOut:
    med = event.medication
    return DoseOut(
        id=event.id,
        medication_id=med.id,
        medication_name=med.name,
        dose=med.dose,
        instructions=med.instructions,
        scheduled_for=event.scheduled_for,
        local_time=svc.local_time_label(event, tz),
        status=svc.display_status(event, now, settings.missed_after_minutes),
        taken_at=event.taken_at,
        pills_remaining=med.pills_remaining,
    )


def get_own_dose(db: Session, patient: Profile, dose_id: int) -> DoseEvent:
    event = db.get(DoseEvent, dose_id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dose not found.")
    med = db.get(Medication, event.medication_id)
    if med is None or med.patient_id != patient.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dose not found.")
    return event


@router.get("/today", response_model=TodayOut)
def today(
    patient: Profile = Depends(get_patient),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
):
    tz = ZoneInfo(patient.timezone)
    local_date, _, _ = svc.local_day_bounds(tz, now)
    events = svc.ensure_today_events(db, patient, now)
    doses = [to_out(e, tz, now, settings) for e in events]
    counts = {k: 0 for k in ("taken", "due", "missed", "upcoming")}
    for d in doses:
        counts[d.status] += 1
    return TodayOut(date=local_date, doses=doses, counts=counts)


@router.post("/doses/{dose_id}/take", response_model=DoseOut)
def take(
    dose_id: int,
    patient: Profile = Depends(get_patient),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
):
    event = get_own_dose(db, patient, dose_id)
    tz = ZoneInfo(patient.timezone)
    try:
        event = svc.take_dose(db, event, patient.id, now)
    except svc.AlreadyTaken as exc:
        when = exc.taken_at.astimezone(tz).time() if exc.taken_at else None
        msg = "You already took this dose"
        msg += f" at {friendly_time(when)}." if when else "."
        raise HTTPException(status.HTTP_409_CONFLICT, msg)
    return to_out(event, tz, now, settings)


@router.post("/doses/{dose_id}/undo", response_model=DoseOut)
def undo(
    dose_id: int,
    patient: Profile = Depends(get_patient),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
):
    event = get_own_dose(db, patient, dose_id)
    try:
        event = svc.undo_dose(db, event)
    except svc.NotTaken:
        raise HTTPException(status.HTTP_409_CONFLICT, "This dose isn't marked as taken.")
    return to_out(event, ZoneInfo(patient.timezone), now, settings)


@router.get("/adherence", response_model=list[AdherenceDay])
def adherence(
    days: int = Query(default=7, ge=1, le=31),
    patient: Profile = Depends(get_patient),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    """Per-day taken vs. scheduled for the last `days` days (oldest first), in the patient's timezone.

    Only doses whose time has passed count as scheduled, so today isn't penalised for evening doses.
    Days PillPal has no record for come back as scheduled=0.
    """
    return svc.adherence_days(db, patient, now, days)
