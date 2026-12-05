from datetime import datetime

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from .auth import AuthUser, get_current_user
from .db import get_db
from .models import Profile
from .timeutil import utcnow


def get_now() -> datetime:
    """Current time. Tests override this to freeze the clock."""
    return utcnow()


def get_profile(
    user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> Profile:
    profile = db.get(Profile, user.id)
    if profile is None:
        # The frontend sends the user to the "finish setting up" page on this code.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "profile_missing")
    return profile


def get_patient(profile: Profile = Depends(get_profile)) -> Profile:
    if profile.role != "patient":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only patients can manage medications.")
    return profile


def get_doctor(profile: Profile = Depends(get_profile)) -> Profile:
    if profile.role != "doctor":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only doctors can open the doctor portal.")
    return profile


def get_caregiver(profile: Profile = Depends(get_profile)) -> Profile:
    if profile.role != "caregiver":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only caregivers can open the caregiver view.")
    return profile
