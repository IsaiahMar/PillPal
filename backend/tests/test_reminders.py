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
    sent = {"call": [], "email": [], "keypress": []}

    def fake_call(s, to, msg, keypress_url=None):
        sent["call"].append((to, msg))
        sent["keypress"].append(keypress_url)
        return "sent", "ok"

    monkeypatch.setattr(notify, "place_call", fake_call)
    monkeypatch.setattr(notify, "send_email", lambda s, to, subj, body, html=None: (sent["email"].append((to, subj, body)), ("sent", "ok"))[1])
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


def test_trial_account_falls_back_to_a_script_link(monkeypatch):
    """Trial Twilio accounts refuse the inline script, so the call is retried with a link to it."""
    from urllib.parse import parse_qs, urlsplit

    posts = []

    class Reply:
        def __init__(self, status_code, text=""):
            self.status_code, self.text = status_code, text

    def fake_post(url, auth, data, timeout):
        posts.append(data)
        if "Twiml" in data:
            return Reply(400, '{"message": "Invalid or disallowed parameters provided - trial accounts have limited parameter access"}')
        return Reply(201)

    monkeypatch.setattr(notify.httpx, "post", fake_post)
    s = Settings(_env_file=None, twilio_account_sid="AC123", twilio_auth_token="tok", twilio_from_number="+15550001111")
    # Off unless asked for: the script must not go into a web address by default.
    status, detail = notify.place_call(s, "+14155550123", "Take <one> & two")
    assert status == "failed" and "trial Twilio account" in detail and len(posts) == 1
    posts.clear()
    s = s.model_copy(update={"twilio_trial_echo": True})
    assert notify.place_call(s, "+14155550123", "Take <one> & two") == ("sent", "Call placed.")
    assert len(posts) == 2 and set(posts[1]) == {"To", "From", "Url"}
    link = urlsplit(posts[1]["Url"])
    assert link.netloc == "twimlets.com" and parse_qs(link.query)["Twiml"] == [notify.call_twiml("Take <one> & two")]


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


# --- Press 1 on a reminder call to mark the doses taken ---------------------------------------

LIVE = Settings(
    _env_file=None, twilio_account_sid="AC123", twilio_auth_token="tok", twilio_from_number="+15550001111",
    public_api_url="https://pillpal-test.example",
)


def twilio_post(client, url, digits="1", token="tok", signature=None):
    """Post a keypress the way Twilio does: form fields, signed with the auth token."""
    params = {"CallSid": "CA1", "Digits": digits, "To": "+14155550123"}
    sig = signature if signature is not None else notify.twilio_signature(token, url, params)
    path = url.removeprefix(LIVE.public_api_url)
    return client.post(path, data=params, headers={"X-Twilio-Signature": sig})


def due_call_with_keypress(client, patient, clock, calls):
    from app.config import get_settings

    client.app.dependency_overrides[get_settings] = lambda: LIVE
    save_and_verify(client, patient, calls)
    client.post("/api/medications", json=MED, headers=patient)
    client.post("/api/medications", json={**MED, "name": "Metformin", "dose": "500 mg", "pills_per_dose": 2}, headers=patient)
    clock.now += timedelta(minutes=31)  # 9:01 AM
    assert run_tick(session(client), clock.now, LIVE)["reminders"] == 1
    url = calls["keypress"][-1]
    assert url.startswith("https://pillpal-test.example/api/voice/keypress?t=")
    assert "mark it as taken in PillPal" not in calls["call"][-1][1]  # the call asks for 1 instead
    return url


def todays_statuses(client, patient):
    return {d["medication_name"]: d["status"] for d in client.get("/api/today", headers=patient).json()["doses"]}


def test_pressing_1_marks_the_doses_taken(client, patient, clock, calls):
    url = due_call_with_keypress(client, patient, clock, calls)
    r = twilio_post(client, url, "1")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
    assert "marked your Lisinopril and Metformin as taken" in r.text
    assert set(todays_statuses(client, patient).values()) == {"taken"}
    meds = {m["name"]: m["pills_remaining"] for m in client.get("/api/medications", headers=patient).json()}
    assert meds == {"Lisinopril": 29, "Metformin": 28}
    log = client.get("/api/reminders", headers=patient).json()["recent"]
    assert {n["medication_name"] for n in log if n["kind"] == "pressed"} == {"Lisinopril", "Metformin"}

    # The link works once: a replay changes nothing.
    again = twilio_post(client, url, "1")
    assert "ended" in again.text
    meds = {m["name"]: m["pills_remaining"] for m in client.get("/api/medications", headers=patient).json()}
    assert meds == {"Lisinopril": 29, "Metformin": 28}


def test_other_keys_ask_again_and_change_nothing(client, patient, clock, calls):
    url = due_call_with_keypress(client, patient, clock, calls)
    r = twilio_post(client, url, "2")
    assert r.status_code == 200 and "<Gather" in r.text and "press 1" in r.text
    assert "taken" not in set(todays_statuses(client, patient).values())
    assert "marked your" in twilio_post(client, url, "1").text  # still usable afterwards


def test_keypress_needs_twilios_signature_and_a_live_token(client, patient, clock, calls):
    url = due_call_with_keypress(client, patient, clock, calls)
    assert twilio_post(client, url, signature="forged").status_code == 403
    assert twilio_post(client, url, token="wrong-auth-token").status_code == 403
    # A correctly signed request for a made-up token does nothing.
    fake = url.split("?t=")[0] + "?t=made-up"
    assert "ended" in twilio_post(client, fake).text
    # Tokens expire.
    clock.now += timedelta(hours=3)
    assert "ended" in twilio_post(client, url).text
    assert "taken" not in set(todays_statuses(client, patient).values())


def test_keypress_is_off_without_a_public_url(client, patient, clock, calls):
    from app.config import get_settings

    no_url = Settings(_env_file=None, twilio_account_sid="AC123", twilio_auth_token="tok", twilio_from_number="+15550001111")
    client.app.dependency_overrides[get_settings] = lambda: no_url
    save_and_verify(client, patient, calls)
    client.post("/api/medications", json=MED, headers=patient)
    clock.now += timedelta(minutes=31)
    run_tick(session(client), clock.now, no_url)
    assert calls["keypress"][-1] is None and "mark it as taken in PillPal" in calls["call"][-1][1]
    assert client.post("/api/voice/keypress?t=x", data={"Digits": "1"}).status_code == 404


def test_test_call_offers_press_1_without_marking_anything(client, patient, clock, calls):
    from app.config import get_settings

    client.app.dependency_overrides[get_settings] = lambda: LIVE
    save_and_verify(client, patient, calls)
    assert client.get("/api/reminders", headers=patient).json()["press_one_live"] is True
    clock.now += timedelta(seconds=61)
    assert client.post("/api/reminders/test-call", headers=patient).status_code == 200
    r = twilio_post(client, calls["keypress"][-1], "1")
    assert "That's all you need to do" in r.text


def test_demo_call_rings_now_with_the_next_dose_and_press_1_marks_it(client, patient, clock, calls):
    from app.config import get_settings

    client.app.dependency_overrides[get_settings] = lambda: LIVE
    assert client.post("/api/reminders/demo-call", headers=patient).status_code == 409  # no number yet
    save_and_verify(client, patient, calls)
    assert client.post("/api/reminders/demo-call", headers=patient).status_code == 409  # no medicine yet
    client.post("/api/medications", json=MED, headers=patient)
    client.post("/api/medications", json={**MED, "name": "Metformin", "dose": "500 mg", "times": ["09:00", "20:00"]}, headers=patient)

    # 8:30 AM: the 9:00 doses aren't due, but the demo call goes out straight away.
    r = client.post("/api/reminders/demo-call", headers=patient)
    assert r.status_code == 200, r.text
    assert r.json()["kind"] == "demo" and r.json()["status"] == "sent" and r.json()["medication_name"] == "Lisinopril, Metformin"
    to, message = calls["call"][-1]
    assert to == "+14155550123" and "9:00 AM" in message and "Lisinopril" in message and "Metformin" in message
    assert client.post("/api/reminders/demo-call", headers=patient).status_code == 429  # one a minute

    assert "marked your Lisinopril and Metformin as taken" in twilio_post(client, calls["keypress"][-1], "1").text
    statuses = [d["status"] for d in client.get("/api/today", headers=patient).json()["doses"]]
    assert sorted(statuses) == ["taken", "taken", "upcoming"]  # the 8:00 PM dose is untouched

    # The next demo call moves on to the evening dose; once everything is taken there is nothing to say.
    clock.now += timedelta(seconds=61)
    assert client.post("/api/reminders/demo-call", headers=patient).status_code == 200
    assert "8:00 PM" in calls["call"][-1][1] and "Lisinopril" not in calls["call"][-1][1]
    twilio_post(client, calls["keypress"][-1], "1")

    # With nothing left today it still rings, reading the first dose of the day; pressing 1 marks nothing.
    clock.now += timedelta(seconds=61)
    assert client.post("/api/reminders/demo-call", headers=patient).status_code == 200
    assert "9:00 AM" in calls["call"][-1][1] and "Lisinopril" in calls["call"][-1][1] and "Metformin" in calls["call"][-1][1]
    pills = {m["name"]: m["pills_remaining"] for m in client.get("/api/medications", headers=patient).json()}
    assert "That's all you need to do" in twilio_post(client, calls["keypress"][-1], "1").text
    assert pills == {m["name"]: m["pills_remaining"] for m in client.get("/api/medications", headers=patient).json()}


def test_demo_call_in_simulated_mode_and_unverified(client, patient, clock, calls):
    client.put("/api/reminders", json={"phone": "4155550123", "call_enabled": True}, headers=patient)
    client.post("/api/medications", json=MED, headers=patient)
    assert client.post("/api/reminders/demo-call", headers=patient).status_code == 409  # not verified
    assert calls["call"] == []


def test_call_twiml_listens_for_a_key():
    xml = notify.call_twiml("Take <one>", "https://x.example/api/voice/keypress?t=a&b")
    assert xml.count("<Gather") == 2 and 'action="https://x.example/api/voice/keypress?t=a&amp;b"' in xml
    assert "Take &lt;one&gt;" in xml and "press 1" in xml


def test_tunnel_only_exposes_the_voice_endpoint(monkeypatch):
    """Demo mode behind a tunnel: the internet can reach the keypress endpoint and nothing else."""
    from fastapi.testclient import TestClient

    from app import config, main
    from app.db import get_db

    original_get_settings = config.get_settings
    tunnel = Settings(
        _env_file=None, dev_login=True, public_api_url="https://pp.example",
        twilio_account_sid="AC123", twilio_auth_token="tok", twilio_from_number="+15550001111",
    )
    monkeypatch.setattr(config, "get_settings", lambda: tunnel)
    monkeypatch.setattr(main, "get_settings", config.get_settings)
    app = main.create_app(create_tables=False)
    app.dependency_overrides[original_get_settings] = lambda: tunnel
    app.dependency_overrides[get_db] = lambda: iter([None])  # never reached: the signature check fails first
    c = TestClient(app)
    assert c.get("/api/health").status_code == 200  # local
    assert c.get("/api/health", headers={"Host": "pp.example"}).status_code == 404
    assert c.get("/api/health", headers={"X-Forwarded-For": "1.2.3.4"}).status_code == 404
    assert c.post("/api/dev/login", json={}, headers={"X-Forwarded-For": "1.2.3.4"}).status_code == 404
    # Gets past the guard to the endpoint, which then rejects the unsigned request.
    assert c.post("/api/voice/keypress?t=x", headers={"Host": "pp.example"}).status_code == 403


def test_cron_tick_needs_the_secret_and_sends_due_reminders(client, patient, clock, calls):
    from app.config import get_settings

    client.put("/api/reminders", json={"email_enabled": True}, headers=patient)
    client.post("/api/medications", json=MED, headers=patient)
    clock.now += timedelta(minutes=31)
    # No secret configured: the endpoint does not exist.
    assert client.post("/api/cron/tick", headers={"X-Cron-Secret": "anything"}).status_code == 404
    client.app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, cron_secret="s3cret")
    assert client.post("/api/cron/tick").status_code == 404
    assert client.post("/api/cron/tick", headers={"X-Cron-Secret": "wrong"}).status_code == 404
    assert calls["email"] == []
    r = client.post("/api/cron/tick", headers={"X-Cron-Secret": "s3cret"})
    assert r.status_code == 200 and r.json()["reminders"] == 1
    assert len(calls["email"]) == 1
    # A second pass does not send the same reminder again.
    assert client.post("/api/cron/tick", headers={"X-Cron-Secret": "s3cret"}).json()["reminders"] == 0


def test_emails_have_an_escaped_html_version(monkeypatch):
    from app.services import email_html

    html = email_html.dose_reminder("Ann<b>", "8:00 AM", [("Pill <x>", "10 mg · 1 pill", "with food & water")], "https://example.com/today")
    assert "Ann&lt;b&gt;" in html and "Pill &lt;x&gt;" in html and "with food &amp; water" in html
    assert 'href="https://example.com/today"' in html and "Mark as taken" in html
    html = email_html.missed_dose("Dana", "Rose Alvarez", "Rose", [("8:00 AM", "Lisinopril, 10 mg")], "https://example.com/today")
    assert "Rose may have missed a dose" in html and "Lisinopril, 10 mg" in html
    sent = []

    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def ehlo(self): pass
        def has_extn(self, name): return False
        def login(self, *a): pass
        def send_message(self, msg): sent.append(msg)

    monkeypatch.setattr(notify.smtplib, "SMTP", FakeSMTP)
    status, _ = notify.send_email(Settings(_env_file=None, smtp_host="smtp.test"), "a@example.com", "Hi", "plain text", html="<p>rich</p>")
    assert status == "sent"
    parts = {p.get_content_type(): p.get_content() for p in sent[0].iter_parts()}
    assert "plain text" in parts["text/plain"] and "<p>rich</p>" in parts["text/html"]
