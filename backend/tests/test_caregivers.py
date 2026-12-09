from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest

from app.config import Settings, get_settings
from app.db import get_db
from app.services import notify
from app.services.reminders import run_tick

from conftest import as_user

CG = as_user("cg-1")
OTHER = as_user("cg-2")
MED = {"name": "Lisinopril", "dose": "10 mg", "pills_remaining": 30, "times": ["08:00", "20:00"]}
SETTINGS = Settings(_env_file=None)


@pytest.fixture
def caregiver(client):
    for h, name in ((CG, "Dana Lee"), (OTHER, "Someone Else")):
        assert client.put("/api/me", json={"full_name": name, "role": "caregiver"}, headers=h).status_code == 200
    return CG


def invite(client, patient, email="cg-1@example.com"):
    r = client.post("/api/caregivers", json={"email": email}, headers=patient)
    assert r.status_code == 201, r.text
    return r.json()


def token_of(inv):
    return parse_qs(urlparse(inv["invite_url"]).query)["token"][0]


def test_invite_then_accept_by_link(client, patient, caregiver):
    client.post("/api/medications", json=MED, headers=patient)
    inv = invite(client, patient, " CG-1@Example.com ")
    assert inv["status"] == "pending" and inv["email"] == "cg-1@example.com" and inv["email_status"] == "simulated"

    # Nothing visible until the caregiver accepts.
    assert client.get("/api/care/patients", headers=CG).json() == []
    assert client.get("/api/care/patients/pat-1", headers=CG).status_code == 404

    assert client.post("/api/care/accept", json={"token": token_of(inv)}, headers=CG).status_code == 204
    patients = client.get("/api/care/patients", headers=CG).json()
    assert [p["full_name"] for p in patients] == ["Rose Smith"]
    rec = client.get("/api/care/patients/pat-1", headers=CG).json()
    assert [d["status"] for d in rec["doses"]] == ["due", "upcoming"]
    assert rec["medications"][0]["name"] == "Lisinopril"

    mine = client.get("/api/caregivers", headers=patient).json()
    assert mine[0]["status"] == "accepted" and mine[0]["full_name"] == "Dana Lee" and mine[0]["invite_url"] is None
    # A used link can't be used again, by anyone.
    assert client.post("/api/care/accept", json={"token": token_of(inv)}, headers=OTHER).status_code == 404
    assert client.post("/api/caregivers", json={"email": "cg-1@example.com"}, headers=patient).status_code == 409


def test_email_match_is_not_enough_to_accept(client, patient, caregiver):
    """Sign-up emails may be unconfirmed, so knowing the invited address must not grant access."""
    inv = invite(client, patient)  # addressed to cg-1@example.com, which is CG's email
    assert client.get("/api/care/invites", headers=CG).json() == []
    assert client.post(f"/api/care/invites/{inv['id']}/accept", headers=CG).status_code == 404
    assert client.get("/api/care/patients", headers=CG).json() == []
    # The secret link still works.
    assert client.post("/api/care/accept", json={"token": token_of(inv)}, headers=CG).status_code == 204


def test_demo_caregiver_sees_invitation_at_sign_in(client, patient):
    """The built-in demo accounts have fixed, server-issued emails, so the shortcut is kept for them."""
    from app.models import Profile

    client.app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, dev_login=True, supabase_jwt_secret="x" * 40)
    demo, other = as_user("demo-caregiver"), as_user("cg-2")
    for h in (demo, other):
        client.put("/api/me", json={"full_name": "Dana Lee", "role": "caregiver"}, headers=h)
    db = next(client.app.dependency_overrides[get_db]())
    for user_id in ("demo-caregiver", "cg-2"):
        db.get(Profile, user_id).email = "dana@example.com"  # cg-2 merely claims the same address
    db.commit()

    inv = invite(client, patient, "dana@example.com")
    assert client.get("/api/care/invites", headers=other).json() == []
    assert client.post(f"/api/care/invites/{inv['id']}/accept", headers=other).status_code == 404
    assert [p["patient_name"] for p in client.get("/api/care/invites", headers=demo).json()] == ["Rose Smith"]
    assert client.post(f"/api/care/invites/{inv['id']}/accept", headers=demo).status_code == 204
    assert len(client.get("/api/care/patients", headers=demo).json()) == 1


def test_invitation_expires_and_can_be_resent(client, patient, caregiver, clock):
    inv = invite(client, patient)
    clock.now += timedelta(days=7, minutes=1)
    assert client.get("/api/caregivers", headers=patient).json()[0]["status"] == "expired"
    assert client.post("/api/care/accept", json={"token": token_of(inv)}, headers=CG).status_code == 410
    assert client.get("/api/care/invites", headers=CG).json() == []

    again = invite(client, patient)
    assert again["id"] == inv["id"] and token_of(again) != token_of(inv)
    assert client.post("/api/care/accept", json={"token": token_of(again)}, headers=CG).status_code == 204


def test_patient_removes_caregiver(client, patient, caregiver):
    inv = invite(client, patient)
    client.post("/api/care/accept", json={"token": token_of(inv)}, headers=CG)
    assert client.delete(f"/api/caregivers/{inv['id']}", headers=patient).status_code == 204
    assert client.get("/api/care/patients", headers=CG).json() == []
    assert client.get("/api/care/patients/pat-1", headers=CG).status_code == 404
    assert client.get("/api/caregivers", headers=patient).json() == []


def test_roles_and_ownership(client, patient, caregiver):
    inv = invite(client, patient)
    assert client.post("/api/caregivers", json={"email": "pat-1@example.com"}, headers=patient).status_code == 422
    assert client.post("/api/caregivers", json={"email": "not-an-email"}, headers=patient).status_code == 422
    # Patients can't accept; caregivers can't invite; nobody can delete someone else's invitation.
    assert client.post("/api/care/accept", json={"token": token_of(inv)}, headers=patient).status_code == 403
    assert client.post("/api/caregivers", json={"email": "x@example.com"}, headers=CG).status_code == 403
    other_patient = as_user("pat-2")
    client.put("/api/me", json={"full_name": "Al", "role": "patient"}, headers=other_patient)
    assert client.delete(f"/api/caregivers/{inv['id']}", headers=other_patient).status_code == 404


def test_caregiver_is_emailed_once_about_a_missed_dose(client, patient, caregiver, clock, monkeypatch):
    emails = []
    monkeypatch.setattr(notify, "send_email", lambda s, to, subj, body, html=None: (emails.append((to, subj, body)), ("sent", "ok"))[1])
    client.post("/api/medications", json=MED, headers=patient)
    inv = invite(client, patient)
    client.post("/api/care/accept", json={"token": token_of(inv)}, headers=CG)
    emails.clear()  # drop the invitation email
    db = next(client.app.dependency_overrides[get_db]())

    # 8:30 AM: the 8:00 dose is late but not yet "missed" (that takes 60 minutes).
    assert run_tick(db, clock.now, SETTINGS)["missed_emails"] == 0
    clock.now += timedelta(minutes=31)  # 9:01 AM
    assert run_tick(db, clock.now, SETTINGS)["missed_emails"] == 1
    to, subject, body = emails[0]
    assert to == "cg-1@example.com" and "Rose" in subject and "8:00 AM: Lisinopril, 10 mg" in body

    clock.now += timedelta(minutes=5)
    assert run_tick(db, clock.now, SETTINGS)["missed_emails"] == 0
    assert len(emails) == 1


def test_no_missed_email_when_the_dose_was_taken(client, patient, caregiver, clock, monkeypatch):
    emails = []
    monkeypatch.setattr(notify, "send_email", lambda s, to, subj, body, html=None: (emails.append(to), ("sent", "ok"))[1])
    client.post("/api/medications", json=MED, headers=patient)
    inv = invite(client, patient)
    client.post("/api/care/accept", json={"token": token_of(inv)}, headers=CG)
    emails.clear()
    dose = client.get("/api/today", headers=patient).json()["doses"][0]
    client.post(f"/api/doses/{dose['id']}/take", headers=patient)
    clock.now += timedelta(minutes=45)
    assert run_tick(next(client.app.dependency_overrides[get_db]()), clock.now, SETTINGS)["missed_emails"] == 0
    assert emails == []


def test_invitations_are_limited(client, patient, caregiver, clock):
    inv = invite(client, patient)
    # Re-sending straight away is refused; a minute later it works.
    assert client.post("/api/caregivers", json={"email": "cg-1@example.com"}, headers=patient).status_code == 429
    clock.now += timedelta(seconds=61)
    invite(client, patient)

    # Ten invitation emails a day, and deleting invitations doesn't reset the count.
    for i in range(8):
        invite(client, patient, f"friend{i}@example.com")
    assert client.delete(f"/api/caregivers/{inv['id']}", headers=patient).status_code == 204
    assert client.post("/api/caregivers", json={"email": "late@example.com"}, headers=patient).status_code == 429

    # Separately, at most ten caregivers and invitations at once.
    clock.now += timedelta(days=1, minutes=1)
    invite(client, patient, "nine@example.com")
    invite(client, patient, "ten@example.com")
    assert client.post("/api/caregivers", json={"email": "eleven@example.com"}, headers=patient).status_code == 409


def test_links_in_a_name_never_reach_the_email(client, caregiver, monkeypatch):
    emails = []
    monkeypatch.setattr(notify, "send_email", lambda s, to, subj, body, html=None: (emails.append((subj, body)), ("sent", "ok"))[1])
    h = as_user("pat-9")
    client.put("/api/me", json={"full_name": "Win a prize http://evil.example/x", "role": "patient"}, headers=h)
    client.post("/api/caregivers", json={"email": "victim@example.com"}, headers=h)
    subject, body = emails[0]
    assert "evil.example" not in subject and "evil.example" not in body and "Win a prize" in subject
