"""Reminder settings: the patient's phone number and which reminders they want.

A number has to be verified before PillPal will call it: we ring it once, read out a code, and
the patient types the code back in. That stops anyone pointing reminder calls at a stranger.
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from ..config import Settings, get_settings
from ..db import get_db
from ..deps import get_now, get_patient
from ..models import DoseEvent, Medication, Notification, PhoneVerification, Profile, ReminderSettings
from ..schemas import (
    NotificationOut, ReminderSettingsIn, ReminderSettingsOut, VerifyConfirmIn, VerifyStartOut,
)
from ..services import notify
from ..services.doses import ensure_today_events
from ..services.reminders import call_message, calls_in_last_day, first_name, phone_verified
from ..timeutil import friendly_time
from .voice import new_keypress_url

router = APIRouter(prefix="/api/reminders", tags=["reminders"])

TEST_CALL_GAP = timedelta(seconds=60)
CODE_VALID = timedelta(minutes=10)
CODE_ATTEMPTS = 5
VERIFY_CALLS_PER_HOUR = 3


def note_out(n: Notification, med_name: str | None = None) -> NotificationOut:
    return NotificationOut(
        id=n.id, kind=n.kind, channel=n.channel, recipient=n.recipient, status=n.status,
        detail=n.detail, medication_name=med_name, created_at=n.created_at,
    )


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
        phone_verified=phone_verified(db, rs),
        call_enabled=bool(rs and rs.call_enabled),
        email_enabled=bool(rs and rs.email_enabled),
        email=patient.email,
        calls_live=settings.calls_configured,
        press_one_live=settings.keypress_configured,
        email_live=settings.email_configured,
        recent=[note_out(n, med_name) for n, med_name in rows],
    )


def code_hash(patient_id: str, code: str) -> str:
    return hashlib.sha256(f"{patient_id}:{code}".encode()).hexdigest()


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
        if not notify.callable_number(settings, phone):
            raise HTTPException(422, "PillPal can't call that number. Use a regular US or Canadian phone number.")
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


@router.post("/verify", response_model=VerifyStartOut)
def start_verification(
    patient: Profile = Depends(get_patient),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
):
    """Call the saved number and read out a 6-digit code."""
    rs = db.get(ReminderSettings, patient.id)
    if rs is None or not rs.phone:
        raise HTTPException(status.HTTP_409_CONFLICT, "Save your phone number first.")
    if phone_verified(db, rs):
        raise HTTPException(status.HTTP_409_CONFLICT, "This number is already verified.")
    # The same limits as every other call: this endpoint dials the number too.
    if not notify.callable_number(settings, rs.phone):
        raise HTTPException(422, "PillPal can't call that number. Use a regular US or Canadian phone number.")
    if calls_in_last_day(db, patient.id, now) >= settings.max_calls_per_day:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "PillPal has called this number a lot today. Try again tomorrow.")
    recent = db.scalar(
        select(func.count()).select_from(Notification).where(
            Notification.patient_id == patient.id,
            Notification.kind == "verify",
            Notification.created_at > now - timedelta(hours=1),
        )
    )
    if recent >= VERIFY_CALLS_PER_HOUR:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many verification calls. Please try again in an hour.")

    code = f"{secrets.randbelow(10**6):06d}"
    v = db.get(PhoneVerification, patient.id)
    if v is None:
        v = PhoneVerification(patient_id=patient.id, phone=rs.phone, code_hash="", expires_at=now)
        db.add(v)
    v.phone = rs.phone
    v.code_hash = code_hash(patient.id, code)
    v.expires_at = now + CODE_VALID
    v.attempts = 0
    v.verified_at = None

    spoken = ", ".join(code)
    result, detail = notify.place_call(
        settings, rs.phone,
        f"Hello. This is PillPal. Your verification code is: {spoken}. Once more, your code is: {spoken}. Goodbye.",
    )
    if result == "simulated":
        detail = "Calling isn't connected, so no phone rang."  # never store the code in the log
    db.add(Notification(
        patient_id=patient.id, kind="verify", channel="call", recipient=rs.phone,
        status=result, detail=detail[:255], created_at=now,
    ))
    db.commit()
    # With no phone service there is no way to hear the code, so demo mode shows it on screen.
    return VerifyStartOut(status=result, detail=detail, demo_code=code if result == "simulated" else None)


@router.post("/verify/confirm", response_model=ReminderSettingsOut)
def confirm_verification(
    body: VerifyConfirmIn,
    patient: Profile = Depends(get_patient),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
):
    rs = db.get(ReminderSettings, patient.id)
    v = db.get(PhoneVerification, patient.id)
    if rs is None or v is None or v.phone != rs.phone or v.verified_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ask for a new code first.")
    expected = v.code_hash
    # Use up one attempt in a single UPDATE, so guesses sent at the same moment can't all slip
    # past the limit. The code is only compared if this request really got an attempt.
    got_attempt = db.execute(
        update(PhoneVerification)
        .where(
            PhoneVerification.patient_id == patient.id,
            PhoneVerification.verified_at.is_(None),
            PhoneVerification.expires_at > now,
            PhoneVerification.attempts < CODE_ATTEMPTS,
        )
        .values(attempts=PhoneVerification.attempts + 1)
    ).rowcount
    db.commit()
    if not got_attempt:
        raise HTTPException(status.HTTP_410_GONE, "That code has expired. Ask for a new one.")
    ok = hmac.compare_digest(expected, code_hash(patient.id, body.code))
    if ok:
        db.execute(
            update(PhoneVerification)
            .where(PhoneVerification.patient_id == patient.id, PhoneVerification.phone == rs.phone)
            .values(verified_at=now)
        )
        db.commit()
    if not ok:
        raise HTTPException(422, "That code doesn't match. Check it and try again.")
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
    if not phone_verified(db, rs):
        raise HTTPException(status.HTTP_409_CONFLICT, "Verify your phone number first.")
    last = db.scalars(
        select(Notification)
        .where(Notification.patient_id == patient.id, Notification.kind == "test")
        .order_by(Notification.created_at.desc())
        .limit(1)
    ).first()
    if last is not None and now - last.created_at < TEST_CALL_GAP:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Please wait a minute before trying another test call.")
    if calls_in_last_day(db, patient.id, now) >= settings.max_calls_per_day:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "PillPal has called this number a lot today. Try again tomorrow.")
    message = (
        f"Hello {first_name(patient)}. This is a test call from PillPal. "
        "When it is time to take your medicine, we will call this number and tell you which one."
    )
    keypress_url = None
    if settings.keypress_configured:
        # Let them try pressing 1; a test call has no doses, so nothing is marked.
        keypress_url = new_keypress_url(db, settings, patient.id, [], now)
    else:
        message += " Goodbye."
    result, detail = notify.place_call(settings, rs.phone, message, keypress_url=keypress_url)
    n = Notification(
        patient_id=patient.id, kind="test", channel="call", recipient=rs.phone,
        status=result, detail=detail[:255], created_at=now,
    )
    db.add(n)
    db.commit()
    return note_out(n)


@router.post("/demo-call", response_model=NotificationOut)
def demo_call(
    patient: Profile = Depends(get_patient),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
):
    """Place a real reminder call right now, without waiting for the dose time: it names the
    patient's next medicines today and, when press-1 is on, pressing 1 marks them taken. If
    nothing is left today it reads out the first dose of the day. Made for showing PillPal to
    someone. The same rules as every other call apply."""
    rs = db.get(ReminderSettings, patient.id)
    if rs is None or not rs.phone:
        raise HTTPException(status.HTTP_409_CONFLICT, "Save your phone number first.")
    if not phone_verified(db, rs):
        raise HTTPException(status.HTTP_409_CONFLICT, "Verify your phone number first.")
    if not notify.callable_number(settings, rs.phone):
        raise HTTPException(422, "PillPal can't call that number. Use a regular US or Canadian phone number.")
    last = db.scalars(
        select(Notification)
        .where(Notification.patient_id == patient.id, Notification.kind.in_(("test", "demo")))
        .order_by(Notification.created_at.desc())
        .limit(1)
    ).first()
    if last is not None and now - last.created_at < TEST_CALL_GAP:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Please wait a minute before trying another call.")
    if calls_in_last_day(db, patient.id, now) >= settings.max_calls_per_day:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "PillPal has called this number a lot today. Try again tomorrow.")

    # The next doses still waiting today (ones at the same time share the call).
    missed_before = now - timedelta(minutes=settings.missed_after_minutes)
    waiting = sorted(
        (e for e in ensure_today_events(db, patient, now) if e.status == "pending" and e.scheduled_for > missed_before),
        key=lambda e: (e.scheduled_for, e.medication_id),
    )
    tz = ZoneInfo(patient.timezone)
    if waiting:
        group = [e for e in waiting if e.scheduled_for == waiting[0].scheduled_for]
        meds, dose_ids = [e.medication for e in group], [e.id for e in group]
        when = group[0].scheduled_for.astimezone(tz).time()
    else:
        # Nothing left today (a late-evening demo): read out the first dose of the day instead.
        # No dose is attached, so pressing 1 is only a walk-through and marks nothing.
        slots = sorted(
            ((st.time_of_day, m.id, m) for m in db.scalars(
                select(Medication)
                .where(Medication.patient_id == patient.id, Medication.active.is_(True))
                .options(joinedload(Medication.schedule_times))
            ).unique() for st in m.schedule_times),
            key=lambda s: s[:2],
        )
        if not slots:
            raise HTTPException(status.HTTP_409_CONFLICT, "Add a medicine with a time first, so there's something to remind you about.")
        when, dose_ids = slots[0][0], []
        meds = list({m.id: m for t, _, m in slots if t == when}.values())
    label = friendly_time(when)
    press_one = settings.keypress_configured
    keypress_url = new_keypress_url(db, settings, patient.id, dose_ids, now) if press_one else None
    result, detail = notify.place_call(
        settings, rs.phone, call_message(patient, label, meds, press_one), keypress_url=keypress_url
    )
    n = Notification(
        patient_id=patient.id, kind="demo", channel="call", recipient=rs.phone,
        status=result, detail=detail[:255], created_at=now,
    )
    db.add(n)
    db.commit()
    return note_out(n, ", ".join(m.name for m in meds))
