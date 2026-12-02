from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import AuthUser, get_current_user
from ..db import get_db
from ..deps import get_profile
from ..models import Profile
from ..schemas import ProfileIn, ProfileOut

router = APIRouter(prefix="/api/me", tags=["profile"])


@router.get("", response_model=ProfileOut)
def read_me(profile: Profile = Depends(get_profile)):
    return profile


@router.put("", response_model=ProfileOut)
def upsert_me(
    body: ProfileIn,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.get(Profile, user.id)
    if profile is None:
        profile = Profile(id=user.id, email=user.email, **body.model_dump())
        db.add(profile)
    else:
        # Role is chosen once at setup; changing it would orphan data.
        profile.full_name = body.full_name
        profile.timezone = body.timezone
        profile.email = user.email or profile.email
    db.commit()
    return profile
