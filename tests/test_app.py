"""Web app tests (accounts, dashboard, dose logging, caregiver permissions)."""

import re

import pytest

import main
import seed


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setitem(main.app.config, "DATABASE", str(tmp_path / "test.db"))
    main.app.config["TESTING"] = True
    seed.seed()
    return main.app.test_client()


def csrf(html):
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def login(client, email):
    token = csrf(client.get("/login").text)
    r = client.post("/login", data={"email": email, "password": seed.PASSWORD, "csrf_token": token},
                    follow_redirects=True)
    return r, csrf(r.text)


def test_patient_dashboard(client):
    r, _ = login(client, "pat@example.com")
    assert "Lisinopril" in r.text and "Emergency contacts" in r.text


def test_take_dose_warns_on_duplicate_and_undo_restores_count(client):
    _, t = login(client, "pat@example.com")
    r = client.post("/doses/take", data={"med_id": 1, "time": "08:00", "csrf_token": t}, follow_redirects=True)
    assert "marked as taken" in r.text and "<td>27</td>" in r.text
    r = client.post("/doses/take", data={"med_id": 1, "time": "08:00", "csrf_token": t}, follow_redirects=True)
    assert "Do not take it again" in r.text and "<td>27</td>" in r.text
    r = client.post("/doses/undo", data={"med_id": 1, "time": "08:00", "csrf_token": t}, follow_redirects=True)
    assert "<td>28</td>" in r.text


def test_add_medication_validation(client):
    _, t = login(client, "pat@example.com")
    r = client.post("/medications/new", data={"name": "", "dose": "", "pills_per_dose": "x",
                                              "pills_remaining": "1", "csrf_token": t})
    assert "Please enter the medication name" in r.text
    r = client.post("/medications/new", data={"name": "Aspirin", "dose": "81 mg", "times": ["09:00", ""],
                                              "pills_per_dose": "1", "pills_remaining": "30", "csrf_token": t},
                    follow_redirects=True)
    assert "Aspirin was added" in r.text


def test_post_without_csrf_is_rejected(client):
    login(client, "pat@example.com")
    assert client.post("/doses/take", data={"med_id": 1, "time": "08:00"}).status_code == 400


def test_caregiver_permissions(client):
    r, _ = login(client, "care@example.com")
    assert "Pat Demo" in r.text
    r = client.get("/patients/1")
    assert r.status_code == 200 and "I took it" not in r.text
    assert client.get("/patients/2").status_code == 403
    assert client.get("/medications/new").status_code == 403


def test_predictions_use_seeded_history(client):
    from ml.predict import load_model, predict_today
    if load_model() is None:
        pytest.skip("model not trained yet: run python -m ml.train")
    with main.app.app_context():
        risks = predict_today(main.get_db(), 1)
    assert len(risks) == 4
    evening = [v["risk"] for (med, t), v in risks.items() if t >= "18:00"]
    morning = [v["risk"] for (med, t), v in risks.items() if t < "12:00"]
    assert min(evening) > max(morning)  # Pat's simulated habit: evening doses get missed
