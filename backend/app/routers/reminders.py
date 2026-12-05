"""Reminder settings: the patient's phone number and which reminders they want."""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_db
from ..deps import get_now, get_patient
from ..models import DoseEvent, Medication, Notification, Profile, ReminderSettings
from ..schemas import NotificationOut, ReminderSettingsIn, ReminderSettingsOut
from ..services import notify
from ..services.reminders import first_name

router = APIRouter(prefix="/api/reminders", tags=["reminders"])

TEST_CALL_GAP = timedelta(seconds=60)


def to_out(db: Session, patient: Profile, rs: ReminderSettings | None, settings: Settings) -> ReminderSettingsOut:
    rows = db.execute(
        select(Notification, Medication.name)
        .outerjoin(DoseEvent, DoseEvent.id == Notification.dose_event_id)
        .outerjoin(Medication, Medication.id == DoseEvent.medication_id)
        .where(Notification.patient_id == patient.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(12)
    ).all()
    return ReminderSettingsOut(
        phone=rs.phone if rs else "",
        call_enabled=bool(rs and rs.call_enabled),
        email_enabled=bool(rs and rs.email_enabled),
        email=patient.email,
        calls_live=settings.calls_configured,
        email_live=settings.email_configured,
        recent=[
            NotificationOut(
                id=n.id, kind=n.kind, channel=n.channel, recipient=n.recipient, status=n.status,
                detail=n.detail, medication_name=med_name, created_at=n.created_at,
            )
            for n, med_name in rows
        ],
    )


@router.get("", response_model=ReminderSettingsOut)
def read_settings(
    patient: Profile = Depends(get_patient), db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
):
    return to_out(db, patient, db.get(ReminderSettings, patient.id), settings)


@router.put("", response_model=ReminderSettingsOut)
def save_settings(
    body: ReminderSettingsIn,
    patient: Profile = Depends(get_patient),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    phone = ""
    if body.phone.strip():
        try:
            phone = notify.normalize_phone(body.phone)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
    if body.call_enabled and not phone:
        raise HTTPException(422, "Add your phone number to get reminder calls.")
    if body.email_enabled and not patient.email:
        raise HTTPException(422, "Your account has no email address to send reminders to.")
    rs = db.get(ReminderSettings, patient.id)
    if rs is None:
        rs = ReminderSettings(patient_id=patient.id)
        db.add(rs)
    rs.phone = phone
    rs.call_enabled = body.call_enabled
    rs.email_enabled = body.email_enabled
    db.commit()
    return to_out(db, patient, rs, settings)


@router.post("/test-call", response_model=NotificationOut)
def test_call(
    patient: Profile = Depends(get_patient),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
):
    """Ring the saved number right now so the patient knows what a reminder sounds like."""
    rs = db.get(ReminderSettings, patient.id)
    if rs is None or not rs.phone:
        raise HTTPException(status.HTTP_409_CONFLICT, "Save your phone number first.")
    last = db.scalars(
        select(Notification)
        .where(Notification.patient_id == patient.id, Notification.kind == "test")
        .order_by(Notification.created_at.desc())
        .limit(1)
    ).first()
    if last is not None and now - last.created_at < TEST_CALL_GAP:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Please wait a minute before trying another test call.")
    message = (
        f"Hello {first_name(patient)}. This is a test call from PillPal. "
        "When it is time to take your medicine, we will call this number and tell you which one. Goodbye."
    )
    result, detail = notify.place_call(settings, rs.phone, message)
    n = Notification(
        patient_id=patient.id, kind="test", channel="call", recipient=rs.phone,
        status=result, detail=detail[:255], created_at=now,
    )
    db.add(n)
    db.commit()
    return NotificationOut(
        id=n.id, kind=n.kind, channel=n.channel, recipient=n.recipient, status=n.status,
        detail=n.detail, medication_name=None, created_at=n.created_at,
    )
