"""FDA medication list: build rules, search, and the /api/drugs endpoint."""

import re

import pandas as pd

from drugdata.build import build, clean_generic, format_strength
from drugdata.lookup import closest, search


# ---- build rules (run on a tiny hand-made FDA-style table, no download needed)

def fda_row(**kw):
    row = {"PRODUCTTYPENAME": "HUMAN PRESCRIPTION DRUG", "PROPRIETARYNAME": "Lisinopril",
           "NONPROPRIETARYNAME": "Lisinopril", "DOSAGEFORMNAME": "TABLET", "ROUTENAME": "ORAL",
           "ENDMARKETINGDATE": "", "MARKETINGCATEGORYNAME": "ANDA",
           "ACTIVE_NUMERATOR_STRENGTH": "10", "ACTIVE_INGRED_UNIT": "mg/1"}
    row.update(kw)
    return row


def test_build_keeps_home_medications_and_drops_the_rest():
    products = pd.DataFrame([
        fda_row(),
        fda_row(ACTIVE_NUMERATOR_STRENGTH="20"),
        fda_row(PROPRIETARYNAME="Zestril", ACTIVE_NUMERATOR_STRENGTH="5"),
        fda_row(PROPRIETARYNAME="Sun Shield", NONPROPRIETARYNAME="Zinc Oxide", ROUTENAME="TOPICAL",
                PRODUCTTYPENAME="HUMAN OTC DRUG"),
        fda_row(NONPROPRIETARYNAME="Arnica", MARKETINGCATEGORYNAME="UNAPPROVED HOMEOPATHIC"),
        fda_row(NONPROPRIETARYNAME="Oldpril", ENDMARKETINGDATE="20200101"),
        fda_row(NONPROPRIETARYNAME="Oxygen", DOSAGEFORMNAME="GAS", ROUTENAME="RESPIRATORY (INHALATION)"),
    ]).fillna("")
    out = build(products)
    assert set(out["name"]) == {"Lisinopril", "Zestril"}
    lisinopril = out[out["name"] == "Lisinopril"].iloc[0]
    assert lisinopril["strengths"] == "5 mg|10 mg|20 mg"
    zestril = out[out["name"] == "Zestril"].iloc[0]
    assert zestril["kind"] == "brand" and zestril["generic"] == "Lisinopril"


def test_clean_generic_and_strength_formatting():
    assert clean_generic("Metformin HCl ER 500 mg Tablets") == "metformin hydrochloride"
    assert format_strength("10; 12.5", "mg/1; mg/1") == "10 mg / 12.5 mg"
    assert format_strength("250", "mg/5mL") == "250 mg/5 mL"
    assert format_strength(".025", "mg/1") == "0.025 mg"
    assert format_strength("50", "ug/1") == "50 mcg"


# ---- search over the real committed list

def test_search_real_medications():
    assert search("lisin")[0]["name"] == "Lisinopril"
    zestril = search("zestril")[0]
    assert zestril["kind"] == "brand" and zestril["generic"] == "Lisinopril"
    assert "10 mg" in search("lisinopril")[0]["strengths"]
    assert search("l") == []


def test_typo_tolerant_matching():
    assert search("lisinoprl")[0]["name"] == "Lisinopril"
    assert search("lisinoprl")[0]["fuzzy"] is True
    assert closest("atorvastaton")[0]["name"].startswith("Atorvastatin")
    assert closest("qwertyuiop") == []


def test_no_duplicate_suggestions():
    names = [d["name"].lower() for d in search("metformin")]
    assert len(names) == len(set(names))


# ---- API endpoint

def test_drug_api_requires_patient_login(client):
    assert client.get("/api/drugs?q=lis").status_code == 302          # redirected to login
    token = re.search(r'name="csrf_token" value="([^"]+)"', client.get("/login").text).group(1)
    client.post("/login", data={"email": "pat@example.com", "password": "password123", "csrf_token": token})
    r = client.get("/api/drugs?q=lisin")
    assert r.status_code == 200 and r.json[0]["name"] == "Lisinopril"
    assert "Start typing and tap your medication" in client.get("/medications/new").text
