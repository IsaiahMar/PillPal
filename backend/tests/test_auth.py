import time

import jwt
import pytest

from app.auth import decode_token
from app.config import Settings

SECRET = "test-secret-that-is-long-enough-for-hs256"


def make_token(**claims):
    payload = {"sub": "user-123", "aud": "authenticated", "exp": int(time.time()) + 60, **claims}
    return jwt.encode(payload, SECRET, algorithm="HS256")


def test_valid_hs256_token():
    claims = decode_token(make_token(email="a@b.c"), Settings(supabase_jwt_secret=SECRET))
    assert claims["sub"] == "user-123"


def test_wrong_audience_rejected():
    with pytest.raises(jwt.PyJWTError):
        decode_token(make_token(aud="anon"), Settings(supabase_jwt_secret=SECRET))


def test_expired_rejected():
    with pytest.raises(jwt.PyJWTError):
        decode_token(make_token(exp=int(time.time()) - 10), Settings(supabase_jwt_secret=SECRET))


def test_hs256_without_secret_rejected():
    with pytest.raises(jwt.PyJWTError):
        decode_token(make_token(), Settings(supabase_jwt_secret=""))
