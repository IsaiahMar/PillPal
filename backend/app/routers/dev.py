"""Local demo login. Disabled unless DEV_LOGIN=true (returns 404 otherwise).

Lets the team demo PillPal before a Supabase project exists. Issues the same kind of
token Supabase would, signed with SUPABASE_JWT_SECRET, so the rest of the app is unchanged.
"""
import hmac
import time

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from ..config import Settings, get_settings

router = APIRouter(prefix="/api/dev", tags=["dev (local demos only)"])

DEMO_PASSWORD = "pillpal123"
DEMO_ACCOUNTS = {
    "rose@example.com": "demo-user",  # patient with sample medicines
    "dana@example.com": "demo-caregiver",  # caregiver
}
SESSION_SECONDS = 12 * 60 * 60


class DevLoginIn(BaseModel):
    email: str
    password: str


@router.post("/login")
def dev_login(body: DevLoginIn, settings: Settings = Depends(get_settings)):
    if not settings.dev_login or not settings.supabase_jwt_secret:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    email = body.email.strip().lower()
    user_id = DEMO_ACCOUNTS.get(email)
    if user_id is None or not hmac.compare_digest(body.password, DEMO_PASSWORD):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "That email and password don't match a demo account.")
    expires_at = int(time.time()) + SESSION_SECONDS
    token = jwt.encode(
        {"sub": user_id, "email": email, "aud": "authenticated", "role": "authenticated", "exp": expires_at},
        settings.supabase_jwt_secret,
        algorithm="HS256",
    )
    return {"access_token": token, "expires_at": expires_at, "user": {"id": user_id, "email": email}}
