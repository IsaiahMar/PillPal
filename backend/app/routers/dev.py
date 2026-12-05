"""Local demo login. Disabled unless DEV_LOGIN=true (returns 404 otherwise).

Lets the team demo PillPal before a Supabase project exists. Issues the same kind of
token Supabase would, signed with SUPABASE_JWT_SECRET, so the rest of the app is unchanged.
"""
import hmac
import time

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_db
from ..models import DoctorLink, Profile

router = APIRouter(prefix="/api/dev", tags=["dev (local demos only)"])

DEMO_PASSWORD = "pillpal123"
DEMO_ACCOUNTS = {
    "rose@example.com": "demo-user",  # patient with sample medicines
    "dana@example.com": "demo-caregiver",  # caregiver
    "doctor@example.com": "demo-doctor",  # doctor; Rose shares her records with them
}
DEMO_PATIENT_ID = "demo-user"
DEMO_DOCTOR_ID = "demo-doctor"
SESSION_SECONDS = 12 * 60 * 60


class DevLoginIn(BaseModel):
    email: str
    password: str


def ensure_demo_doctor(db: Session) -> None:
    """Public signup can't create doctors, so the demo doctor's profile is made here."""
    if db.get(Profile, DEMO_DOCTOR_ID) is None:
        db.add(Profile(id=DEMO_DOCTOR_ID, email="doctor@example.com", full_name="Dr. Maya Chen", role="doctor"))
        db.flush()
    if db.get(Profile, DEMO_PATIENT_ID) is not None and db.scalars(
        select(DoctorLink).where(DoctorLink.patient_id == DEMO_PATIENT_ID, DoctorLink.doctor_id == DEMO_DOCTOR_ID)
    ).first() is None:
        db.add(DoctorLink(patient_id=DEMO_PATIENT_ID, doctor_id=DEMO_DOCTOR_ID))
    db.commit()


@router.post("/login")
def dev_login(body: DevLoginIn, settings: Settings = Depends(get_settings), db: Session = Depends(get_db)):
    if not settings.dev_login or not settings.supabase_jwt_secret:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    email = body.email.strip().lower()
    user_id = DEMO_ACCOUNTS.get(email)
    if user_id is None or not hmac.compare_digest(body.password, DEMO_PASSWORD):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "That email and password don't match a demo account.")
    if user_id == DEMO_DOCTOR_ID:
        ensure_demo_doctor(db)
    expires_at = int(time.time()) + SESSION_SECONDS
    token = jwt.encode(
        {"sub": user_id, "email": email, "aud": "authenticated", "role": "authenticated", "exp": expires_at},
        settings.supabase_jwt_secret,
        algorithm="HS256",
    )
    return {"access_token": token, "expires_at": expires_at, "user": {"id": user_id, "email": email}}
