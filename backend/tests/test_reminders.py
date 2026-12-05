from datetime import timedelta

import pytest

from app.config import Settings
from app.db import get_db
from app.services import notify
from app.services.reminders import run_tick

from conftest import as_user

MED = {"name": "Lisinopril", "dose": "10 mg", "pills_remaining": 30, "times": ["09:00"]}
SETTINGS = Settings(_env_file=None)


def session(client):
    return next(client.app.dependency_overrides[get_db]())


@pytest.fixture
def calls(monkeypatch):
    """Capture outgoing calls and emails instead of sending them."""
    sent = {"call": [], "email": []}
    monkeypatch.setattr(notify, "place_call", lambda s, to, msg: (sent["call"].append((to, msg)), ("sent", "ok"))[1])
    monkeypatch.setattr(notify, "send_email", lambda s, to, subj, body: (sent["email"].append((to, subj, body)), ("sent", "ok"))[1])
    return sent


def test_phone_number_is_normalized_and_validated(client, patient):
    r = client.put("/api/reminders", json={"phone": "(415) 555-0123", "call_enabled": True}, headers=patient)
    assert r.status_code == 200, r.text
    assert r.json()["phone"] == "+14155550123" and r.json()["call_enabled"] is True
    assert client.get("/api/reminders", headers=patient).json()["phone"] == "+14155550123"

    assert client.put("/api/reminders", json={"phone": "12345", "call_enabled": True}, headers=patient).status_code == 422
    # Calls can't be on without a number.
    assert client.put("/api/reminders", json={"phone": "", "call_enabled": True}, headers=patient).status_code == 422
    assert client.put("/api/reminders", json={"phone": "+44 20 7946 0958"}, headers=patient).json()["phone"] == "+442079460958"


def test_call_goes_out_once_when_dose_is_due(client, patient, clock, calls):
    client.put("/api/reminders", json={"phone": "4155550123", "call_enabled": True}, headers=patient)
    client.post("/api/medications", json=MED, headers=patient)
    client.post("/api/medications", json={**MED, "name": "Metformin", "dose": "500 mg", "pills_per_dose": 2}, headers=patient)
    db = session(client)

    # 8:30 AM in New York: nothing is due yet.
    assert run_tick(db, clock.now, SETTINGS)["reminders"] == 0
    assert calls["call"] == []

    clock.now += timedelta(minutes=31)  # 9:01 AM
    assert run_tick(db, clock.now, SETTINGS)["reminders"] == 1
    # Both 9:00 medicines share one call.
    assert len(calls["call"]) == 1
    to, message = calls["call"][0]
    assert to == "+14155550123"
    assert "Rose" in message and "9:00 AM" in message and "Lisinopril, 10 mg, 1 pill" in message and "Metformin, 500 mg, 2 pills" in message

    # The job runs again and again; the patient is only called once.
    clock.now += timedelta(minutes=1)
    assert run_tick(db, clock.now, SETTINGS)["reminders"] == 0
    assert len(calls["call"]) == 1

    log = client.get("/api/reminders", headers=patient).json()["recent"]
    assert {(n["kind"], n["channel"], n["status"]) for n in log} == {("due", "call", "sent")}
    assert {n["medication_name"] for n in log} == {"Lisinopril", "Metformin"}


def test_no_call_if_already_taken_or_turned_off(client, patient, clock, calls):
    client.put("/api/reminders", json={"phone": "4155550123", "call_enabled": True}, headers=patient)
    client.post("/api/medications", json=MED, headers=patient)
    dose = client.get("/api/today", headers=patient).json()["doses"][0]
    client.post(f"/api/doses/{dose['id']}/take", headers=patient)  # taken early
    clock.now += timedelta(minutes=31)
    assert run_tick(session(client), clock.now, SETTINGS)["reminders"] == 0

    client.post(f"/api/doses/{dose['id']}/undo", headers=patient)
    client.put("/api/reminders", json={"phone": "4155550123", "call_enabled": False}, headers=patient)
    assert run_tick(session(client), clock.now, SETTINGS)["reminders"] == 0
    assert calls["call"] == []


def test_email_reminder(client, patient, clock, calls):
    client.put("/api/reminders", json={"email_enabled": True}, headers=patient)
    client.post("/api/medications", json=MED, headers=patient)
    clock.now += timedelta(minutes=31)
    assert run_tick(session(client), clock.now, SETTINGS)["reminders"] == 1
    to, subject, body = calls["email"][0]
    assert to == "pat-1@example.com" and "9:00 AM" in subject and "Lisinopril" in body


def test_simulated_mode_records_the_call_without_twilio(client, patient, clock):
    client.put("/api/reminders", json={"phone": "4155550123", "call_enabled": True}, headers=patient)
    out = client.get("/api/reminders", headers=patient).json()
    assert out["calls_live"] is False

    r = client.post("/api/reminders/test-call", headers=patient)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "simulated" and r.json()["recipient"] == "+14155550123"
    # One test call a minute.
    assert client.post("/api/reminders/test-call", headers=patient).status_code == 429
    clock.now += timedelta(seconds=61)
    assert client.post("/api/reminders/test-call", headers=patient).status_code == 200


def test_test_call_needs_a_number(client, patient):
    assert client.post("/api/reminders/test-call", headers=patient).status_code == 409


def test_twilio_request_shape(monkeypatch):
    seen = {}

    class Reply:
        status_code = 201

    def fake_post(url, auth, data, timeout):
        seen.update(url=url, auth=auth, data=data)
        return Reply()

    monkeypatch.setattr(notify.httpx, "post", fake_post)
    s = Settings(_env_file=None, twilio_account_sid="AC123", twilio_auth_token="tok", twilio_from_number="+15550001111")
    assert notify.place_call(s, "+14155550123", "Take <one> & two") == ("sent", "Call placed.")
    assert seen["url"].endswith("/Accounts/AC123/Calls.json") and seen["auth"] == ("AC123", "tok")
    assert seen["data"]["To"] == "+14155550123" and seen["data"]["From"] == "+15550001111"
    assert "Take &lt;one&gt; &amp; two" in seen["data"]["Twiml"]


def test_caregiver_cannot_use_reminder_settings(client):
    h = as_user("cg-1")
    client.put("/api/me", json={"full_name": "Dana", "role": "caregiver"}, headers=h)
    assert client.get("/api/reminders", headers=h).status_code == 403
