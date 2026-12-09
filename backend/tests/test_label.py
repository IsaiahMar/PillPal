from app.services.label import parse_label

LABEL = """
MAIN STREET PHARMACY
123 Main Street  (555) 123-4567
Rx# 7741203        Dr. A. Patel
ROSE SMITH
LISINOPRIL 10 MG TABLET
TAKE ONE TABLET BY MOUTH
TWICE DAILY WITH FOOD
QTY: 60     Refills: 2
Filled 03/10/2026
"""


def test_typical_label():
    out = parse_label(LABEL)
    assert out["name"] == "Lisinopril"
    assert out["dose"] == "10 mg"
    assert out["instructions"] == "Take one tablet by mouth twice daily with food"
    assert out["pills_remaining"] == 60
    assert out["pills_per_dose"] == 1
    assert out["times"] == ["08:00", "20:00"]
    assert set(out["found"]) == {"name", "dose", "instructions", "pills_remaining", "pills_per_dose", "times"}


def test_name_on_the_line_above_and_bedtime():
    out = parse_label("Atorvastatin Calcium\n20mg tablets\nTake 1 tablet at bedtime\nQuantity 30")
    assert out["name"] == "Atorvastatin Calcium" and out["dose"] == "20 mg"
    assert out["times"] == ["21:00"] and out["pills_per_dose"] == 1 and out["pills_remaining"] == 30


def test_three_times_a_day_and_two_pills():
    out = parse_label("AMOXICILLIN 500 MG CAPSULE\nTake two capsules three times a day until gone\nQTY 42")
    assert out["name"] == "Amoxicillin" and out["pills_per_dose"] == 2
    assert out["times"] == ["08:00", "14:00", "20:00"]


def test_unreadable_text_returns_an_empty_draft():
    out = parse_label("~~ %% blurry ## photo")
    assert out["found"] == [] and out["name"] == "" and out["times"] == []


def test_endpoint(client, patient):
    r = client.post("/api/medications/parse-label", json={"text": LABEL}, headers=patient)
    assert r.status_code == 200 and r.json()["name"] == "Lisinopril"
    assert client.post("/api/medications/parse-label", json={"text": LABEL}).status_code == 401


# --- Reading the photo itself with Gemini (optional) ---------------------------------------

import base64
import json

from app.config import Settings, get_settings
from app.services import label_ai

PHOTO = base64.b64encode(b"\xff\xd8\xff" + b"0" * 200).decode()
AI = Settings(_env_file=None, gemini_api_key="test-key")


def gemini_reply(answer, status=200):
    class Reply:
        status_code = status

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": answer if isinstance(answer, str) else json.dumps(answer)}]}}]}

    return Reply()


def test_photo_is_read_by_gemini_when_set_up(client, patient, monkeypatch):
    sent = {}

    def fake_post(url, headers, json, timeout):
        sent.update(url=url, headers=headers, body=json)
        return gemini_reply({
            "is_medicine_label": True, "name": "Metformin  HCl", "strength": "500 mg",
            "instructions": "Take one tablet by mouth\ntwice daily with food", "quantity": 60,
        })

    monkeypatch.setattr(label_ai.httpx, "post", fake_post)
    # Off by default: the app is told to read on the device, and the endpoint refuses photos.
    assert client.get("/api/medications/label-reader", headers=patient).json() == {"photo_reader": False}
    assert client.post("/api/medications/scan-label", json={"image_base64": PHOTO}, headers=patient).status_code == 503
    assert sent == {}

    client.app.dependency_overrides[get_settings] = lambda: AI
    assert client.get("/api/medications/label-reader", headers=patient).json() == {"photo_reader": True}
    r = client.post("/api/medications/scan-label", json={"image_base64": PHOTO}, headers=patient)
    assert r.status_code == 200, r.text
    assert r.json() == {
        "name": "Metformin HCl", "dose": "500 mg", "instructions": "Take one tablet by mouth twice daily with food",
        "pills_remaining": 60, "pills_per_dose": 1, "times": ["08:00", "20:00"],
        "found": ["name", "dose", "instructions", "pills_remaining", "pills_per_dose", "times"],
    }
    # The key travels in a header (never in the address), with the photo inline.
    assert "gemini-2.5-flash:generateContent" in sent["url"] and "test-key" not in sent["url"]
    assert sent["headers"] == {"x-goog-api-key": "test-key"}
    assert sent["body"]["contents"][0]["parts"][1]["inline_data"] == {"mime_type": "image/jpeg", "data": PHOTO}


def test_photo_reader_rules(client, patient, monkeypatch):
    client.app.dependency_overrides[get_settings] = lambda: AI
    replies = []
    monkeypatch.setattr(label_ai.httpx, "post", lambda url, headers, json, timeout: replies.pop(0))

    assert client.post("/api/medications/scan-label", json={"image_base64": PHOTO}).status_code == 401
    assert client.post("/api/medications/scan-label", json={"image_base64": "!" * 200}, headers=patient).status_code == 422
    assert client.post(
        "/api/medications/scan-label", json={"image_base64": PHOTO, "mime_type": "image/svg+xml"}, headers=patient
    ).status_code == 422

    # Not a medicine label: nothing is filled in, whatever else the model says.
    replies.append(gemini_reply({"is_medicine_label": False, "name": "Cat", "strength": "", "instructions": ""}))
    assert client.post("/api/medications/scan-label", json={"image_base64": PHOTO}, headers=patient).json()["found"] == []

    # Odd values are dropped rather than passed into the form.
    replies.append(gemini_reply({"is_medicine_label": True, "name": ["x"], "strength": "10 mg", "instructions": 5, "quantity": 999999}))
    out = client.post("/api/medications/scan-label", json={"image_base64": PHOTO}, headers=patient).json()
    assert out["found"] == ["dose"] and out["name"] == "" and out["pills_remaining"] is None

    # The service failing, or answering with something that isn't the JSON we asked for.
    replies.append(gemini_reply({}, status=429))
    assert client.post("/api/medications/scan-label", json={"image_base64": PHOTO}, headers=patient).status_code == 502
    replies.append(gemini_reply("sorry, I can't help with that"))
    r = client.post("/api/medications/scan-label", json={"image_base64": PHOTO}, headers=patient)
    assert r.status_code == 502 and "test-key" not in r.text
