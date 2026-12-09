"""The reminder job: phone calls and emails when a dose is due, and an email to caregivers
when a dose was missed. `run_tick` is called every few seconds by the background task in
main.py; it is safe to call as often as you like because every send is recorded first.
"""
import logging
from collections import defaultdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from ..config import Settings
from ..models import CareLink, DoseEvent, Medication, Notification, PhoneVerification, Profile, ReminderSettings
from ..timeutil import friendly_time
from . import email_html, notify
from .doses import ensure_today_events
from ..routers.voice import new_keypress_url

log = logging.getLogger("pillpal.reminders")

MISSED_LOOKBACK = timedelta(hours=24)


def claim(db: Session, **fields) -> Notification | None:
    """Record that we're about to send something. Returns None if it was already sent
    (the unique constraint on notifications rejects the duplicate)."""
    n = Notification(**fields, status="queued")
    db.add(n)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return None
    return n


def finish(db: Session, claimed: list[Notification], status: str, detail: str) -> None:
    for n in claimed:
        n.status = status
        n.detail = detail[:255]
    db.commit()


def phone_verified(db: Session, rs: ReminderSettings | None) -> bool:
    """Has this patient proved the saved number is theirs (see routers/reminders.py)?"""
    if rs is None or not rs.phone:
        return False
    v = db.get(PhoneVerification, rs.patient_id)
    return v is not None and v.verified_at is not None and v.phone == rs.phone


def calls_in_last_day(db: Session, patient_id: str, now: datetime) -> int:
    return db.scalar(
        select(func.count()).select_from(Notification).where(
            Notification.patient_id == patient_id,
            Notification.channel == "call",
            Notification.created_at > now - timedelta(hours=24),
        )
    )


def first_name(profile: Profile) -> str:
    return profile.full_name.split(" ")[0]


def describe(med: Medication) -> str:
    pills = f"{med.pills_per_dose} pills" if med.pills_per_dose > 1 else "1 pill"
    return f"{med.name}, {med.dose}, {pills}"


def call_message(patient: Profile, time_label: str, meds: list[Medication], press_one: bool = False) -> str:
    items = ". ".join(describe(m) for m in meds)
    message = (
        f"Hello {first_name(patient)}. This is PillPal with a medicine reminder. "
        f"It is time for your {time_label} medicine. {items}."
    )
    # With press-one the call itself goes on to ask for the key (notify.call_twiml).
    return message if press_one else message + " After you take it, please mark it as taken in PillPal. Goodbye."


def email_body(patient: Profile, time_label: str, meds: list[Medication], settings: Settings) -> str:
    lines = "\n".join(
        f"  - {describe(m)}" + (f" ({m.instructions})" if m.instructions else "") for m in meds
    )
    return (
        f"Hi {first_name(patient)},\n\nIt's time for your {time_label} medicine:\n\n{lines}\n\n"
        f"Mark it as taken: {settings.frontend_url}/today\n\n"
        "PillPal reminds and records. It never changes your doses or gives medical advice."
    )


def reminder_html(patient: Profile, time_label: str, meds: list[Medication], settings: Settings) -> str:
    def amount(m: Medication) -> str:
        return f"{m.dose} · " + (f"{m.pills_per_dose} pills" if m.pills_per_dose > 1 else "1 pill")

    return email_html.dose_reminder(
        first_name(patient), time_label, [(m.name, amount(m), m.instructions) for m in meds], f"{settings.frontend_url}/today"
    )


def send_due_reminders(
    db: Session, patient: Profile, rs: ReminderSettings, events: list[DoseEvent], now: datetime, settings: Settings
) -> int:
    """Remind about doses whose time has come and that aren't taken or missed yet."""
    window = timedelta(minutes=settings.missed_after_minutes)
    groups: dict[datetime, list[DoseEvent]] = defaultdict(list)
    for e in events:
        if e.status == "pending" and e.scheduled_for <= now < e.scheduled_for + window:
            groups[e.scheduled_for].append(e)
    if not groups:
        return 0

    channels = []
    if (
        rs.call_enabled
        and phone_verified(db, rs)
        and notify.callable_number(settings, rs.phone)
        and calls_in_last_day(db, patient.id, now) < settings.max_calls_per_day
    ):
        channels.append(("call", rs.phone))
    if rs.email_enabled and patient.email:
        channels.append(("email", patient.email))

    tz = ZoneInfo(patient.timezone)
    sent = 0
    for channel, recipient in channels:
        for when, group in sorted(groups.items()):
            # Doses at the same time share one call / one email.
            claimed, meds = [], []
            for e in group:
                n = claim(db, patient_id=patient.id, dose_event_id=e.id, kind="due", channel=channel, recipient=recipient, created_at=now)
                if n is not None:
                    claimed.append(n)
                    meds.append(e.medication)
            if not claimed:
                continue
            label = friendly_time(when.astimezone(tz).time())
            if channel == "call":
                press_one = settings.keypress_configured
                keypress_url = None
                if press_one:
                    keypress_url = new_keypress_url(db, settings, patient.id, [n.dose_event_id for n in claimed], now)
                    db.commit()
                status, detail = notify.place_call(
                    settings, recipient, call_message(patient, label, meds, press_one), keypress_url=keypress_url
                )
            else:
                status, detail = notify.send_email(
                    settings, recipient, f"PillPal: time for your {label} medicine", email_body(patient, label, meds, settings),
                    html=reminder_html(patient, label, meds, settings),
                )
            finish(db, claimed, status, detail)
            sent += 1
    return sent


def notify_missed(db: Session, now: datetime, settings: Settings) -> int:
    """Email a patient's caregivers once about each dose that went unconfirmed."""
    cutoff = now - timedelta(minutes=settings.missed_after_minutes)
    events = db.scalars(
        select(DoseEvent)
        .join(Medication)
        .where(
            Medication.active.is_(True),
            DoseEvent.status == "pending",
            DoseEvent.scheduled_for <= cutoff,
            DoseEvent.scheduled_for > now - MISSED_LOOKBACK,
            DoseEvent.caregiver_notified_at.is_(None),
        )
        .options(joinedload(DoseEvent.medication))
        .order_by(DoseEvent.scheduled_for)
    ).all()
    by_patient: dict[str, list[DoseEvent]] = defaultdict(list)
    for e in events:
        by_patient[e.medication.patient_id].append(e)

    sent = 0
    for patient_id, missed in by_patient.items():
        patient = db.get(Profile, patient_id)
        caregivers = db.scalars(
            select(Profile)
            .join(CareLink, CareLink.caregiver_id == Profile.id)
            .where(CareLink.patient_id == patient_id, CareLink.status == "accepted")
        ).all()
        tz = ZoneInfo(patient.timezone)
        for cg in caregivers:
            if not cg.email:
                continue
            claimed, lines, rows = [], [], []
            for e in missed:
                n = claim(db, patient_id=patient_id, dose_event_id=e.id, kind="missed", channel="email", recipient=cg.email, created_at=now)
                if n is not None:
                    claimed.append(n)
                    at = friendly_time(e.scheduled_for.astimezone(tz).time())
                    lines.append(f"  - {at}: {e.medication.name}, {e.medication.dose}")
                    rows.append((at, f"{e.medication.name}, {e.medication.dose}"))
            if not claimed:
                continue
            body = (
                f"Hi {first_name(cg)},\n\n{notify.plain_name(patient.full_name)} hasn't confirmed "
                f"{'this dose' if len(lines) == 1 else 'these doses'} in PillPal:\n\n" + "\n".join(lines) + "\n\n"
                "This means the dose wasn't marked as taken. It may still have been taken. "
                f"You might want to check in.\n\nSee their day: {settings.frontend_url}/today"
            )
            status, detail = notify.send_email(
                settings, cg.email, f"PillPal: {notify.plain_name(first_name(patient))} may have missed a dose", body,
                html=email_html.missed_dose(
                    first_name(cg), notify.plain_name(patient.full_name), notify.plain_name(first_name(patient)),
                    rows, f"{settings.frontend_url}/today",
                ),
            )
            finish(db, claimed, status, detail)
            sent += 1
        for e in missed:
            e.caregiver_notified_at = now
        db.commit()
    return sent


def run_tick(db: Session, now: datetime, settings: Settings) -> dict[str, int]:
    """One pass of the reminder job. Returns how many reminders / missed-dose emails went out."""
    result = {"reminders": 0, "missed_emails": 0}
    patients = db.scalars(select(Profile).where(Profile.role == "patient")).all()
    for patient in patients:
        try:
            # Creates today's dose rows even if the patient hasn't opened the app today.
            events = ensure_today_events(db, patient, now)
            rs = db.get(ReminderSettings, patient.id)
            if rs is not None and (rs.call_enabled or rs.email_enabled):
                result["reminders"] += send_due_reminders(db, patient, rs, events, now, settings)
        except Exception:  # one patient's bad data must not stop everyone else's reminders
            db.rollback()
            log.exception("Reminder pass failed for patient %s", patient.id)
    try:
        result["missed_emails"] = notify_missed(db, now, settings)
    except Exception:
        db.rollback()
        log.exception("Missed-dose pass failed")
    return result
