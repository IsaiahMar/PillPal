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
