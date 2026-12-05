import pytest
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.models import Profile

from conftest import as_user

DOC = as_user("doc-1")
OTHER_DOC = as_user("doc-2")
MED = {"name": "Lisinopril", "dose": "10 mg", "pills_remaining": 30, "times": ["08:00", "20:00"]}


def make_doctor(client, user_id: str, email: str):
    """Doctors can't sign up publicly, so insert the profile directly."""
    db: Session = next(client.app.dependency_overrides[get_db]())
    db.add(Profile(id=user_id, email=email, full_name=f"Dr. {user_id}", role="doctor"))
    db.commit()
    db.close()


@pytest.fixture
def doctor(client):
    make_doctor(client, "doc-1", "doc-1@example.com")
    make_doctor(client, "doc-2", "doc-2@example.com")
    return DOC


def test_public_signup_cannot_choose_doctor(client):
    r = client.put("/api/me", json={"full_name": "Sneaky", "role": "doctor"}, headers=as_user("x"))
    assert r.status_code == 422


def test_patient_shares_and_doctor_sees_record(client, patient, doctor):
    assert client.post("/api/medications", json=MED, headers=patient).status_code == 201

    # Nothing shared yet.
    assert client.get("/api/doctor/patients", headers=DOC).json() == []

    r = client.post("/api/doctors", json={"email": " DOC-1@example.com "}, headers=patient)
    assert r.status_code == 201, r.text
    assert r.json()["id"] == "doc-1"
    # Sharing twice is harmless.
    assert client.post("/api/doctors", json={"email": "doc-1@example.com"}, headers=patient).status_code == 201
    assert len(client.get("/api/doctors", headers=patient).json()) == 1

    patients = client.get("/api/doctor/patients", headers=DOC).json()
    assert [p["id"] for p in patients] == ["pat-1"]
    # 8:30 AM: the 8 AM dose is due, the 8 PM dose is later.
    assert patients[0]["counts"] == {"taken": 0, "due": 1, "missed": 0, "upcoming": 1}

    record = client.get("/api/doctor/patients/pat-1", headers=DOC).json()
    assert record["medications"][0]["name"] == "Lisinopril"
    assert len(record["doses"]) == 2
    assert len(record["adherence"]) == 7


def test_doctor_cannot_see_unshared_patient(client, patient, doctor):
    client.post("/api/doctors", json={"email": "doc-1@example.com"}, headers=patient)
    assert client.get("/api/doctor/patients", headers=OTHER_DOC).json() == []
    assert client.get("/api/doctor/patients/pat-1", headers=OTHER_DOC).status_code == 404


def test_stop_sharing_removes_access(client, patient, doctor):
    client.post("/api/doctors", json={"email": "doc-1@example.com"}, headers=patient)
    assert client.delete("/api/doctors/doc-1", headers=patient).status_code == 204
    assert client.get("/api/doctor/patients/pat-1", headers=DOC).status_code == 404
    assert client.delete("/api/doctors/doc-1", headers=patient).status_code == 404


def test_share_only_with_doctor_accounts(client, patient, doctor):
    client.put("/api/me", json={"full_name": "Care", "role": "caregiver"}, headers=as_user("cg"))
    r = client.post("/api/doctors", json={"email": "cg@example.com"}, headers=patient)
    assert r.status_code == 404


def test_roles_are_enforced(client, patient, doctor):
    assert client.get("/api/doctor/patients", headers=patient).status_code == 403
    assert client.get("/api/medications", headers=DOC).status_code == 403
    assert client.post("/api/doctors", json={"email": "x@example.com"}, headers=DOC).status_code == 403


def test_demo_doctor_login_creates_profile_and_link(client, patient):
    secret = "dev-secret-dev-secret-dev-secret-xx"
    client.app.dependency_overrides[get_settings] = lambda: Settings(dev_login=True, supabase_jwt_secret=secret)
    # The demo patient has the id "demo-user".
    client.put("/api/me", json={"full_name": "Rose", "role": "patient"}, headers=as_user("demo-user"))
    for _ in range(2):  # second login must not duplicate anything
        r = client.post("/api/dev/login", json={"email": "doctor@example.com", "password": "pillpal123"})
        assert r.status_code == 200
    patients = client.get("/api/doctor/patients", headers=as_user("demo-doctor")).json()
    assert [p["id"] for p in patients] == ["demo-user"]
