"""Keypresses from reminder calls. During a reminder call the patient can press 1 to mark the
doses taken; Twilio posts that key here.

Twilio isn't signed in as anyone, so each request is checked twice: it must carry Twilio's
signature (made with our auth token), and the link must hold the call's one-time token, which
names the patient and the exact doses the call was about and expires after a couple of hours.
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from urllib.parse import parse_qsl

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_db
from ..deps import get_now
from ..models import CallKeypress, DoseEvent, Medication, Notification
from ..services import notify
from ..services.doses import AlreadyTaken, take_dose

router = APIRouter(prefix="/api/voice", tags=["voice"])

KEYPRESS_PATH = "/api/voice/keypress"
TOKEN_VALID = timedelta(hours=2)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_keypress_url(db: Session, settings: Settings, patient_id: str, dose_event_ids: list[int], now: datetime) -> str:
    """Make the one-time link a reminder call sends the keypress to (committed by the caller)."""
    token = secrets.token_urlsafe(24)
    db.add(CallKeypress(
        token_hash=token_hash(token), patient_id=patient_id,
        dose_event_ids=",".join(str(i) for i in dose_event_ids), expires_at=now + TOKEN_VALID,
    ))
    return f"{settings.public_api_url.rstrip('/')}{KEYPRESS_PATH}?t={token}"


def xml(body: str) -> Response:
    return Response(notify.twiml(body), media_type="application/xml")


def spoken_list(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


@router.post(KEYPRESS_PATH.removeprefix("/api/voice"), include_in_schema=False)
async def keypress(
    request: Request,
    t: str = "",
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
):
    if not settings.keypress_configured:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    params = dict(parse_qsl((await request.body()).decode("utf-8", "replace"), keep_blank_values=True))
    # Twilio signs the exact public URL it called, so rebuild that rather than trusting Host.
    url = f"{settings.public_api_url.rstrip('/')}{request.url.path}" + (f"?{request.url.query}" if request.url.query else "")
    expected = notify.twilio_signature(settings.twilio_auth_token, url, params)
    if not hmac.compare_digest(expected, request.headers.get("x-twilio-signature", "")):
        raise HTTPException(status.HTTP_403_FORBIDDEN)

    kp = db.get(CallKeypress, token_hash(t)) if t else None
    if kp is None or kp.used_at is not None or kp.expires_at <= now:
        return xml(notify.say("Sorry, this reminder has ended. Please mark your medicine in the PillPal app. Goodbye."))

    if params.get("Digits") != "1":
        return xml(
            notify.gather(url, "If you have taken your medicine, press 1. Otherwise, you can hang up.")
            + notify.say("Goodbye.")
        )

    # Use the token up in one UPDATE, so a repeated request can't log the doses twice.
    claimed = db.execute(
        update(CallKeypress).where(CallKeypress.token_hash == kp.token_hash, CallKeypress.used_at.is_(None)).values(used_at=now)
    ).rowcount
    db.commit()
    if not claimed:
        return xml(notify.say("That's already done. Goodbye."))

    ids = [int(i) for i in kp.dose_event_ids.split(",") if i]
    if not ids:
        return xml(notify.say(
            "Thank you. That's all you need to do. On a real reminder, pressing 1 marks your medicine as taken in PillPal. Goodbye."
        ))

    events = db.scalars(
        select(DoseEvent).join(Medication)
        .where(DoseEvent.id.in_(ids), Medication.patient_id == kp.patient_id)
        .order_by(DoseEvent.medication_id)
    ).all()
    names = []
    for e in events:
        try:
            take_dose(db, e, kp.patient_id, now)
        except AlreadyTaken:
            pass
        names.append(e.medication.name)
        db.add(Notification(
            patient_id=kp.patient_id, dose_event_id=e.id, kind="pressed", channel="call",
            recipient=params.get("To", "")[:255], status="sent", detail="Pressed 1 on the reminder call: marked as taken.",
            created_at=now,
        ))
    db.commit()
    if not names:
        return xml(notify.say("Sorry, I couldn't find that medicine. Please check the PillPal app. Goodbye."))
    return xml(notify.say(f"Thank you. I have marked your {spoken_list(names)} as taken. Goodbye."))
