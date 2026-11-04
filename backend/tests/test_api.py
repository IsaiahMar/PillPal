from datetime import timedelta

from conftest import as_user

MED = {
    "name": "Lisinopril",
    "dose": "10 mg",
    "instructions": "Take with water",
    "pills_remaining": 10,
    "pills_per_dose": 1,
    "times": ["08:00", "20:00"],
}


def add_med(client, headers, **overrides):
    r = client.post("/api/medications", json={**MED, **overrides}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_requires_login(client):
    assert client.get("/api/today").status_code == 401


def test_profile_missing_then_created(client):
    h = as_user("new-user")
    r = client.get("/api/me", headers=h)
    assert r.status_code == 404 and r.json()["detail"] == "profile_missing"
    r = client.put("/api/me", json={"full_name": "Al", "role": "patient"}, headers=h)
    assert r.status_code == 200
    assert client.get("/api/me", headers=h).json()["full_name"] == "Al"


def test_bad_timezone_rejected(client):
    r = client.put(
        "/api/me",
        json={"full_name": "Al", "role": "patient", "timezone": "Mars/Base"},
        headers=as_user("x"),
    )
    assert r.status_code == 422


def test_caregiver_cannot_manage_meds(client):
    h = as_user("cg-1")
    client.put("/api/me", json={"full_name": "Dana", "role": "caregiver"}, headers=h)
    assert client.post("/api/medications", json=MED, headers=h).status_code == 403


def test_add_and_list_medication(client, patient):
    med = add_med(client, patient)
    assert med["times"] == ["08:00", "20:00"]
    assert med["days_left"] == 5  # 10 pills / 2 per day
    meds = client.get("/api/medications", headers=patient).json()
    assert [m["name"] for m in meds] == ["Lisinopril"]


def test_duplicate_times_rejected(client, patient):
    r = client.post("/api/medications", json={**MED, "times": ["08:00", "08:00"]}, headers=patient)
    assert r.status_code == 422


def test_today_schedule_uses_patient_timezone(client, patient, clock):
    add_med(client, patient)
    today = client.get("/api/today", headers=patient).json()
    assert today["date"] == "2026-03-10"
    times = [(d["local_time"], d["status"]) for d in today["doses"]]
    # It's 8:30 AM local: 8 AM dose is due (within 60 min window), 8 PM upcoming.
    assert times == [("8:00 AM", "due"), ("8:00 PM", "upcoming")]
    assert today["counts"] == {"taken": 0, "due": 1, "missed": 0, "upcoming": 1}

    clock.now += timedelta(hours=1)  # 9:30 AM local
    statuses = [d["status"] for d in client.get("/api/today", headers=patient).json()["doses"]]
    assert statuses == ["missed", "upcoming"]


def test_today_is_idempotent(client, patient):
    add_med(client, patient)
    first = client.get("/api/today", headers=patient).json()["doses"]
    second = client.get("/api/today", headers=patient).json()["doses"]
    assert [d["id"] for d in first] == [d["id"] for d in second]


def test_days_of_week_filter(client, patient):
    add_med(client, patient, days_of_week="0")  # Mondays only; test day is Tuesday
    assert client.get("/api/today", headers=patient).json()["doses"] == []


def test_take_dose_decrements_and_warns_on_double(client, patient):
    add_med(client, patient)
    dose = client.get("/api/today", headers=patient).json()["doses"][0]

    r = client.post(f"/api/doses/{dose['id']}/take", headers=patient)
    assert r.status_code == 200
    assert r.json()["status"] == "taken"
    assert r.json()["pills_remaining"] == 9

    r = client.post(f"/api/doses/{dose['id']}/take", headers=patient)
    assert r.status_code == 409
    assert r.json()["detail"] == "You already took this dose at 8:30 AM."
    assert client.get("/api/medications", headers=patient).json()[0]["pills_remaining"] == 9


def test_undo_restores_exact_pills(client, patient):
    add_med(client, patient, pills_remaining=1, pills_per_dose=2)
    dose = client.get("/api/today", headers=patient).json()["doses"][0]
    r = client.post(f"/api/doses/{dose['id']}/take", headers=patient)
    assert r.json()["pills_remaining"] == 0  # never negative

    r = client.post(f"/api/doses/{dose['id']}/undo", headers=patient)
    assert r.status_code == 200
    assert r.json()["status"] == "due"
    assert r.json()["pills_remaining"] == 1  # restored only what was deducted

    assert client.post(f"/api/doses/{dose['id']}/undo", headers=patient).status_code == 409


def test_cannot_touch_other_patients_dose(client, patient):
    add_med(client, patient)
    dose = client.get("/api/today", headers=patient).json()["doses"][0]
    other = as_user("pat-2")
    client.put("/api/me", json={"full_name": "Bo", "role": "patient"}, headers=other)
    assert client.post(f"/api/doses/{dose['id']}/take", headers=other).status_code == 404
    assert client.get("/api/medications/1", headers=other).status_code == 404


def test_edit_schedule_regenerates_future_doses(client, patient):
    med = add_med(client, patient)
    client.get("/api/today", headers=patient)
    r = client.put(f"/api/medications/{med['id']}", json={**MED, "times": ["08:00", "21:30"]}, headers=patient)
    assert r.status_code == 200
    labels = [d["local_time"] for d in client.get("/api/today", headers=patient).json()["doses"]]
    assert labels == ["8:00 AM", "9:30 PM"]


def test_delete_med_hides_it(client, patient):
    med = add_med(client, patient)
    assert client.delete(f"/api/medications/{med['id']}", headers=patient).status_code == 204
    assert client.get("/api/medications", headers=patient).json() == []
    assert client.get("/api/today", headers=patient).json()["doses"] == []


def test_emergency_contacts(client, patient):
    r = client.post(
        "/api/contacts",
        json={"name": "Jamie Smith", "phone": "(410) 555-0100", "relationship": "Daughter"},
        headers=patient,
    )
    assert r.status_code == 201
    cid = r.json()["id"]
    assert len(client.get("/api/contacts", headers=patient).json()) == 1
    assert client.post("/api/contacts", json={"name": "X", "phone": "call me"}, headers=patient).status_code == 422
    assert client.delete(f"/api/contacts/{cid}", headers=patient).status_code == 204


def test_adherence_counts_past_and_early_doses(client, patient, clock):
    add_med(client, patient)  # 8:00 AM and 8:00 PM; clock is 8:30 AM local
    doses = client.get("/api/today", headers=patient).json()["doses"]
    client.post(f"/api/doses/{doses[1]['id']}/take", headers=patient)  # evening dose taken early
    days = client.get("/api/adherence?days=3", headers=patient).json()
    assert [d["date"] for d in days] == ["2026-03-08", "2026-03-09", "2026-03-10"]
    assert days[-1] == {"date": "2026-03-10", "taken": 1, "scheduled": 2}
    assert days[0]["scheduled"] == 0
