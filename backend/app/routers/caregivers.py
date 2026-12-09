"""Caregiver access.

A patient invites a caregiver by email. The caregiver accepts (from the emailed link, or from
the invitation shown when they sign in with that email) and can then see the patient's day,
read-only. The patient can remove a caregiver at any time. Caregivers are also emailed when a
dose goes unconfirmed: see services/reminders.py.
"""
import secrets
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_db
from ..deps import get_caregiver, get_now, get_patient
from ..models import CareInvite, CareLink, Notification, Profile
from ..schemas import CaregiverInviteIn, CaregiverOut, InviteAcceptIn, InviteForMe, PatientRecord, PatientSummary
from ..services import doses as svc
from ..services import email_html, notify
from .dev import DEMO_ACCOUNTS
from .doctors import _summary_fields

# ------------------------------------------------------------------ patient side

patient_router = APIRouter(prefix="/api/caregivers", tags=["caregivers (patient)"])

MAX_CAREGIVERS = 10
MAX_INVITES_PER_DAY = 10
RESEND_GAP = timedelta(seconds=60)


def invite_url(invite: CareInvite, settings: Settings) -> str:
    return f"{settings.frontend_url.rstrip('/')}/invite?token={invite.token}"


def to_out(db: Session, invite: CareInvite, now: datetime, settings: Settings, email_status: str | None = None) -> CaregiverOut:
    caregiver = db.get(Profile, invite.caregiver_id) if invite.caregiver_id else None
    state = invite.status
    if state == "pending" and invite.expires_at <= now:
        state = "expired"
    return CaregiverOut(
        id=invite.id,
        email=invite.email,
        full_name=caregiver.full_name if caregiver else None,
        status=state,
        invited_at=invite.created_at,
        expires_at=invite.expires_at,
        invite_url=invite_url(invite, settings) if state == "pending" else None,
        email_status=email_status,
    )


@patient_router.get("", response_model=list[CaregiverOut])
def list_caregivers(
    patient: Profile = Depends(get_patient),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
):
    invites = db.scalars(
        select(CareInvite).where(CareInvite.patient_id == patient.id).order_by(CareInvite.created_at)
    ).all()
    return [to_out(db, i, now, settings) for i in invites]


@patient_router.post("", response_model=CaregiverOut, status_code=status.HTTP_201_CREATED)
def invite_caregiver(
    body: CaregiverInviteIn,
    patient: Profile = Depends(get_patient),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
):
    email = body.email.strip().lower()
    if email == patient.email.lower():
        raise HTTPException(422, "That's your own email. Enter your caregiver's email.")
    invite = db.scalars(
        select(CareInvite).where(CareInvite.patient_id == patient.id, func.lower(CareInvite.email) == email)
    ).first()
    if invite is not None and invite.status == "accepted":
        raise HTTPException(status.HTTP_409_CONFLICT, "That person is already your caregiver.")
    # Invitations send email to an address the patient typed, so keep them from being used to pester people.
    if invite is not None and now - invite.created_at < RESEND_GAP:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "You just invited that person. Wait a minute before sending it again.")
    sent_today = db.scalar(
        select(func.count()).select_from(Notification).where(
            Notification.patient_id == patient.id,
            Notification.kind == "invite",
            Notification.created_at > now - timedelta(hours=24),
        )
    )
    if sent_today >= MAX_INVITES_PER_DAY:
        # Counted from the send log, so deleting invitations doesn't reset it.
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "You've sent a lot of invitations today. Try again tomorrow.")
    if invite is None:
        count = db.scalar(select(func.count()).select_from(CareInvite).where(CareInvite.patient_id == patient.id))
        if count >= MAX_CAREGIVERS:
            raise HTTPException(status.HTTP_409_CONFLICT, f"You can have up to {MAX_CAREGIVERS} caregivers and invitations. Remove one first.")
        invite = CareInvite(patient_id=patient.id, email=email, token="", expires_at=now)
        db.add(invite)
    # Inviting the same email again sends a fresh link and restarts the clock.
    invite.token = secrets.token_urlsafe(32)
    invite.created_at = now
    invite.expires_at = now + timedelta(days=settings.invite_valid_days)
    db.commit()

    inviter = notify.plain_name(patient.full_name)
    result, detail = notify.send_email(
        settings,
        email,
        f"{inviter} invited you to PillPal",
        f"Hello,\n\n{inviter} would like you to be their caregiver on PillPal. You'll be able to see "
        "their daily medicines, and we'll email you if a dose is missed.\n\n"
        f"Accept the invitation: {invite_url(invite, settings)}\n\n"
        f"This link works for {settings.invite_valid_days} days. If you don't know {inviter}, ignore this email.",
        html=email_html.caregiver_invite(inviter, invite_url(invite, settings), settings.invite_valid_days),
    )
    db.add(Notification(
        patient_id=patient.id, kind="invite", channel="email", recipient=email, status=result,
        detail=detail[:255], created_at=now,
    ))
    db.commit()
    return to_out(db, invite, now, settings, email_status=result)


@patient_router.delete("/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_caregiver(invite_id: int, patient: Profile = Depends(get_patient), db: Session = Depends(get_db)):
    invite = db.get(CareInvite, invite_id)
    if invite is None or invite.patient_id != patient.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Caregiver not found.")
    if invite.caregiver_id:
        db.execute(
            delete(CareLink).where(CareLink.patient_id == patient.id, CareLink.caregiver_id == invite.caregiver_id)
        )
    db.delete(invite)
    db.commit()


# --------------------------------------------------------------- caregiver side

care_router = APIRouter(prefix="/api/care", tags=["caregiver view"])


def _accept(db: Session, invite: CareInvite | None, caregiver: Profile, now: datetime) -> None:
    if invite is None or invite.status != "pending":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This invitation isn't valid any more. Ask for a new one.")
    if invite.expires_at <= now:
        raise HTTPException(status.HTTP_410_GONE, "This invitation has expired. Ask for a new one.")
    link = db.scalars(
        select(CareLink).where(CareLink.patient_id == invite.patient_id, CareLink.caregiver_id == caregiver.id)
    ).first()
    if link is None:
        link = CareLink(patient_id=invite.patient_id, caregiver_id=caregiver.id, created_at=now)
        db.add(link)
    link.status = "accepted"
    invite.status = "accepted"
    invite.caregiver_id = caregiver.id
    db.commit()


def _demo_account(caregiver: Profile, settings: Settings) -> bool:
    """Matching an invitation to whoever signs in with that email is only safe if the email is
    proven to be theirs. A sign-up email may be unconfirmed, so real accounts must use the secret
    link from the invitation. The built-in demo accounts (DEV_LOGIN) have fixed, server-issued
    emails, so for those the shortcut is kept to make demos easy."""
    return settings.dev_login and DEMO_ACCOUNTS.get(caregiver.email.lower()) == caregiver.id


@care_router.get("/invites", response_model=list[InviteForMe])
def invites_for_me(
    caregiver: Profile = Depends(get_caregiver),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
):
    """Pending invitations addressed to this caregiver's email. Demo accounts only: see _demo_account."""
    if not _demo_account(caregiver, settings):
        return []
    rows = db.execute(
        select(CareInvite, Profile.full_name)
        .join(Profile, Profile.id == CareInvite.patient_id)
        .where(
            func.lower(CareInvite.email) == caregiver.email.lower(),
            CareInvite.status == "pending",
            CareInvite.expires_at > now,
        )
        .order_by(CareInvite.created_at)
    ).all()
    return [InviteForMe(id=i.id, patient_name=name, invited_at=i.created_at) for i, name in rows]


@care_router.post("/invites/{invite_id}/accept", status_code=status.HTTP_204_NO_CONTENT)
def accept_my_invite(
    invite_id: int,
    caregiver: Profile = Depends(get_caregiver),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
):
    invite = db.get(CareInvite, invite_id) if _demo_account(caregiver, settings) else None
    if invite is not None and invite.email.lower() != caregiver.email.lower():
        invite = None  # not addressed to this person
    _accept(db, invite, caregiver, now)


@care_router.post("/accept", status_code=status.HTTP_204_NO_CONTENT)
def accept_by_link(
    body: InviteAcceptIn,
    caregiver: Profile = Depends(get_caregiver),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    """Accept using the secret link from the invitation email."""
    invite = db.scalars(select(CareInvite).where(CareInvite.token == body.token)).first()
    _accept(db, invite, caregiver, now)


def _linked(db: Session, caregiver: Profile, patient_id: str | None = None):
    q = (
        select(Profile, CareLink.created_at)
        .join(CareLink, CareLink.patient_id == Profile.id)
        .where(CareLink.caregiver_id == caregiver.id, CareLink.status == "accepted", Profile.role == "patient")
        .order_by(Profile.full_name)
    )
    if patient_id is not None:
        q = q.where(Profile.id == patient_id)
    return db.execute(q).all()


@care_router.get("/patients", response_model=list[PatientSummary])
def my_patients(
    caregiver: Profile = Depends(get_caregiver),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
):
    return [PatientSummary(**_summary_fields(db, p, at, now, settings)[0]) for p, at in _linked(db, caregiver)]


@care_router.get("/patients/{patient_id}", response_model=PatientRecord)
def patient_record(
    patient_id: str,
    caregiver: Profile = Depends(get_caregiver),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
):
    rows = _linked(db, caregiver, patient_id)
    if not rows:
        # Same answer whether the patient doesn't exist or hasn't invited them, so nothing leaks.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient not found.")
    patient, shared_at = rows[0]
    fields, doses, meds = _summary_fields(db, patient, shared_at, now, settings)
    local_date, _, _ = svc.local_day_bounds(ZoneInfo(patient.timezone), now)
    return PatientRecord(
        **fields, timezone=patient.timezone, date=local_date, doses=doses, medications=meds,
        adherence=svc.adherence_days(db, patient, now, 7),
    )
