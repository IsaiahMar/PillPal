from datetime import datetime, timezone

import pytest
from fastapi import Header
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import AuthUser, get_current_user
from app.config import Settings, get_settings
from app.db import Base, get_db
from app.deps import get_now
from app.main import create_app


class Clock:
    # 2026-03-10 is a Tuesday. 12:30 UTC = 8:30 AM in New York (EDT).
    def __init__(self):
        self.now = datetime(2026, 3, 10, 12, 30, tzinfo=timezone.utc)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def client(clock):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    def fake_user(x_test_user: str | None = Header(default=None)):
        from fastapi import HTTPException

        if not x_test_user:
            raise HTTPException(401, "Please sign in.")
        return AuthUser(id=x_test_user, email=f"{x_test_user}@example.com")

    app = create_app(create_tables=False)
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = fake_user
    app.dependency_overrides[get_now] = lambda: clock.now
    # Never read the developer's .env: a real Twilio login there would make tests place calls.
    test_settings = Settings(_env_file=None)
    app.dependency_overrides[get_settings] = lambda: test_settings
    return TestClient(app)


def as_user(user_id: str) -> dict:
    return {"X-Test-User": user_id}


@pytest.fixture
def patient(client):
    h = as_user("pat-1")
    r = client.put(
        "/api/me",
        json={"full_name": "Rose Smith", "role": "patient", "timezone": "America/New_York"},
        headers=h,
    )
    assert r.status_code == 200, r.text
    return h
