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


def spoken_code(message: str) -> str:
    return "".join(ch for ch in message.split("code is:")[1].split(".")[0] if ch.isdigit())


def save_and_verify(client, patient, calls=None):
    """Save reminder settings, then prove the number is ours with the code: shown on screen in
    demo mode, otherwise only spoken in the call (which the `calls` fixture captures)."""
    r = client.put("/api/reminders", json={"phone": "4155550123", "call_enabled": True}, headers=patient)
    assert r.status_code == 200, r.text
    code = client.post("/api/reminders/verify", headers=patient).json()["demo_code"]
    if calls is not None:
        assert code is None
        code = spoken_code(calls["call"][-1][1])
    r = client.post("/api/reminders/verify/confirm", json={"code": code}, headers=patient)
    assert r.status_code == 200 and r.json()["phone_verified"] is True, r.text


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
    # Only US/Canada numbers by default, and never premium-rate ones.
    assert client.put("/api/reminders", json={"phone": "+44 20 7946 0958"}, headers=patient).status_code == 422
    assert client.put("/api/reminders", json={"phone": "1-900-555-0123"}, headers=patient).status_code == 422
    # +1 is shared with other countries, and has personal numbers that bill the caller.
    assert client.put("/api/reminders", json={"phone": "+1 876 555 0123"}, headers=patient).status_code == 422  # Jamaica
    assert client.put("/api/reminders", json={"phone": "500-555-0123"}, headers=patient).status_code == 422
    assert client.put("/api/reminders", json={"phone": "604-555-0123"}, headers=patient).json()["phone"] == "+16045550123"  # Canada


def test_call_goes_out_once_when_dose_is_due(client, patient, clock, calls):
    save_and_verify(client, patient, calls)
    calls["call"].clear()  # drop the verification call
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
    due = [n for n in log if n["kind"] == "due"]
    assert {(n["channel"], n["status"]) for n in due} == {("call", "sent")}
    assert {n["medication_name"] for n in due} == {"Lisinopril", "Metformin"}


def test_no_call_if_already_taken_or_turned_off(client, patient, clock, calls):
    save_and_verify(client, patient, calls)
    calls["call"].clear()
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
    save_and_verify(client, patient)
    out = client.get("/api/reminders", headers=patient).json()
    assert out["calls_live"] is False

    r = client.post("/api/reminders/test-call", headers=patient)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "simulated" and r.json()["recipient"] == "+14155550123"
    # One test call a minute.
    assert client.post("/api/reminders/test-call", headers=patient).status_code == 429
    clock.now += timedelta(seconds=61)
    assert client.post("/api/reminders/test-call", headers=patient).status_code == 200


def test_unverified_number_is_never_called(client, patient, clock, calls):
    client.put("/api/reminders", json={"phone": "4155550123", "call_enabled": True}, headers=patient)
    client.post("/api/medications", json=MED, headers=patient)
    assert client.get("/api/reminders", headers=patient).json()["phone_verified"] is False
    assert client.post("/api/reminders/test-call", headers=patient).status_code == 409
    clock.now += timedelta(minutes=31)
    assert run_tick(session(client), clock.now, SETTINGS)["reminders"] == 0
    assert calls["call"] == []


def test_verification_code_rules(client, patient, clock, calls):
    client.put("/api/reminders", json={"phone": "4155550123", "call_enabled": True}, headers=patient)
    assert client.post("/api/reminders/verify/confirm", json={"code": "123456"}, headers=patient).status_code == 409

    # With a real phone service the code is only ever spoken, never returned.
    r = client.post("/api/reminders/verify", headers=patient).json()
    assert r["status"] == "sent" and r["demo_code"] is None
    spoken = calls["call"][0][1]
    code = spoken_code(spoken)
    assert len(code) == 6

    wrong = "000000" if code != "000000" else "111111"
    assert client.post("/api/reminders/verify/confirm", json={"code": wrong}, headers=patient).status_code == 422
    assert client.post("/api/reminders/verify/confirm", json={"code": code}, headers=patient).json()["phone_verified"] is True
    assert client.post("/api/reminders/verify", headers=patient).status_code == 409  # already verified

    # A new number starts unverified again.
    assert client.put("/api/reminders", json={"phone": "4155550199", "call_enabled": True}, headers=patient).json()["phone_verified"] is False
    assert client.post("/api/reminders/verify/confirm", json={"code": code}, headers=patient).status_code == 409


def test_verification_guessing_and_call_limits(client, patient, clock):
    client.put("/api/reminders", json={"phone": "4155550123"}, headers=patient)
    code = client.post("/api/reminders/verify", headers=patient).json()["demo_code"]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert client.post("/api/reminders/verify/confirm", json={"code": wrong}, headers=patient).status_code == 422
    # After five wrong guesses even the right code is refused.
    assert client.post("/api/reminders/verify/confirm", json={"code": code}, headers=patient).status_code == 410

    assert client.post("/api/reminders/verify", headers=patient).status_code == 200
    code = client.post("/api/reminders/verify", headers=patient).json()["demo_code"]
    assert client.post("/api/reminders/verify", headers=patient).status_code == 429  # three calls an hour
    clock.now += timedelta(minutes=11)
    assert client.post("/api/reminders/verify/confirm", json={"code": code}, headers=patient).status_code == 410  # expired
    # The code is never written to the activity log.
    assert code not in str(client.get("/api/reminders", headers=patient).json()["recent"])


def test_daily_call_cap(client, patient, clock, calls):
    save_and_verify(client, patient, calls)
    calls["call"].clear()
    client.post("/api/medications", json=MED, headers=patient)
    clock.now += timedelta(minutes=31)
    capped = Settings(_env_file=None, max_calls_per_day=1)  # the verification call already used it
    assert run_tick(session(client), clock.now, capped)["reminders"] == 0
    assert calls["call"] == []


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


def test_verification_call_obeys_the_same_limits(client, patient, clock):
    from app.config import get_settings

    client.put("/api/reminders", json={"phone": "4155550123"}, headers=patient)
    # The allowed regions were narrowed after the number was saved: it must not be dialled.
    client.app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, call_regions=["CA"])
    assert client.post("/api/reminders/verify", headers=patient).status_code == 422
    # And the daily cap applies to verification calls too.
    client.app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, max_calls_per_day=0)
    assert client.post("/api/reminders/verify", headers=patient).status_code == 429


def test_plain_name():
    assert notify.plain_name("Dr. Rose O'Neil-Smith") == "Dr. Rose O'Neil-Smith"
    assert notify.plain_name("José Álvarez") == "José Álvarez"
    cleaned = notify.plain_name("Prize at evil.example/x?y=1 or bit.ly/abc")
    assert "." not in cleaned and "/" not in cleaned and "?" not in cleaned
    assert notify.plain_name("12345 !!!") == "A PillPal user"
