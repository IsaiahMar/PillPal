"""Pill bottle check: matching label text to the patient's medications."""

import re

import pytest

from drugdata.labelcheck import check_label, name_variants, parse_strength

MEDS = [
    {"id": 1, "name": "Lisinopril", "dose": "10 mg", "times": ["8:00 AM"]},
    {"id": 2, "name": "Metformin", "dose": "500 mg", "times": ["8:00 AM", "6:00 PM"]},
    {"id": 3, "name": "Atorvastatin", "dose": "20 mg", "times": ["9:00 PM"]},
]
PHARMACY_LABEL = """CVS pharmacy  Rx# 4471  PAT DEMO
LISINOPRIL 10 MG TABLET
TAKE 1 TABLET BY MOUTH DAILY
QTY 30  REFILLS 2"""


def check(text, expected=1):
    return check_label(text, MEDS, expected)


def test_right_bottle():
    r = check(PHARMACY_LABEL)
    assert r["status"] == "match" and r["matched"]["name"] == "Lisinopril"
    assert r["strength_ok"] is True and r["extra_drugs"] == []


@pytest.mark.parametrize("text", [
    "LISINOPRL 1O MG TABLETS take one daily",     # OCR typos in the name and the number
    "ZESTRIL 10mg tablets",                       # brand name of the same drug
    "LISINOPRIL 10MG TAB (GENERIC FOR ZESTRIL)",
])
def test_messy_and_brand_labels_still_match(text):
    r = check(text)
    assert r["status"] == "match" and r["strength_ok"] is True and r["extra_drugs"] == []


def test_wrong_strength_is_flagged():
    r = check("LISINOPRIL 20 MG TAB")
    assert r["status"] == "match" and r["strength_ok"] is False


def test_wrong_bottle_names_the_other_medication():
    r = check("METFORMIN HCL 500 MG TABLET take with food")
    assert r["status"] == "different_med" and r["matched"]["name"] == "Metformin"


def test_combination_pill_is_never_a_plain_match():
    r = check("LISINOPRIL-HYDROCHLOROTHIAZIDE 10-12.5 MG TAB")
    assert r["extra_drugs"] == ["Hydrochlorothiazide"]
    # "Zestoretic" is Lisinopril + Hydrochlorothiazide, so it must not count as Lisinopril
    assert ["zestoretic"] not in name_variants("Lisinopril")
    assert check("ZESTORETIC 10-12.5 MG")["status"] == "not_on_list"


def test_drug_not_on_list_and_unreadable():
    r = check("IBUPROFEN 200 MG tablets pain reliever")
    assert r["status"] == "not_on_list" and r["fda_name"] == "Ibuprofen"
    assert check("~~ ,. ;; 7")["status"] == "unrecognized"
    assert check("")["status"] == "unrecognized"


def test_salt_names_and_general_check():
    assert check("METFORMIN HYDROCHLORIDE ER 500 MG", expected=2)["status"] == "match"
    r = check("ATORVASTATIN CALCIUM 20 MG TABLET", expected=None)
    assert r["status"] == "match" and r["matched"]["name"] == "Atorvastatin"


def test_parse_strength():
    assert parse_strength("10 mg") == (10.0, "mg")
    assert parse_strength("0.5mg") == (0.5, "mg")
    assert parse_strength("50 ug") == (50.0, "mcg")
    assert parse_strength("one tablet") is None


# ---- pages and API

def login_patient(client):
    token = re.search(r'name="csrf_token" value="([^"]+)"', client.get("/login").text).group(1)
    r = client.post("/login", data={"email": "pat@example.com", "password": "password123", "csrf_token": token},
                    follow_redirects=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', r.text).group(1)


def test_check_page_and_api(client):
    token = login_patient(client)
    page = client.get("/check?med_id=1&time=08:00")
    assert page.status_code == 200 and "Checking for: <strong>Lisinopril 10 mg" in page.text
    assert 'capture="environment"' in page.text
    assert client.get("/check?med_id=999").status_code == 404
    assert "Check a pill bottle" in client.get("/dashboard").text

    r = client.post("/api/check-label", data={"text": PHARMACY_LABEL, "med_id": "1", "csrf_token": token})
    assert r.status_code == 200 and r.json["status"] == "match"
    r = client.post("/api/check-label", data={"text": "METFORMIN 500 MG", "med_id": "1", "csrf_token": token})
    assert r.json["status"] == "different_med"
    assert client.post("/api/check-label", data={"text": "x"}).status_code == 400   # no CSRF token


def test_check_requires_patient(client):
    assert client.get("/check").status_code == 302
