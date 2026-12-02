"""Download the FDA NDC Directory and build PillPal's medication list (drugdata/drugs.csv).

    python -m drugdata.build            # download the latest FDA data and rebuild
    python -m drugdata.build --zip PATH # rebuild from an ndctext.zip you already downloaded

Source: U.S. Food and Drug Administration, National Drug Code Directory
        https://www.fda.gov/drugs/drug-approvals-and-databases/national-drug-code-directory
License: U.S. government work, public domain.

The raw file lists ~117,000 products (every labeler, package and variant). PillPal only
needs "what medication is this and what strengths does it come in", so this script keeps
human prescription and OTC drugs a person takes at home, drops homeopathic, discontinued and
skin-care products (sunscreens, hand sanitizer), and merges duplicates. The result is one row
per generic name and one row per brand name.
"""

import argparse
import io
import json
import os
import re
import urllib.request
import zipfile
from datetime import date, datetime

import pandas as pd

SOURCE_URL = "https://www.accessdata.fda.gov/cder/ndctext.zip"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT_CSV = os.path.join(HERE, "drugs.csv")
OUT_META = os.path.join(HERE, "metadata.json")

PRODUCT_TYPES = {"HUMAN PRESCRIPTION DRUG": "Rx", "HUMAN OTC DRUG": "OTC"}
# Ways people take medication at home. Excludes TOPICAL/CUTANEOUS/DENTAL, which are mostly
# sunscreens, sanitizers and cosmetics in this file, and hospital-only routes.
HOME_ROUTES = {"ORAL", "SUBLINGUAL", "BUCCAL", "SUBCUTANEOUS", "INHALATION", "RESPIRATORY (INHALATION)",
               "NASAL", "OPHTHALMIC", "OTIC", "TRANSDERMAL", "RECTAL", "VAGINAL", "INTRAMUSCULAR"}
SMALL_WORDS = {"and", "or", "with", "in", "of", "for"}


def download(url=SOURCE_URL):
    req = urllib.request.Request(url, headers={"User-Agent": "PillPal-class-project"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def read_products(zip_bytes):
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        raw = z.read("product.txt")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    return pd.read_csv(io.StringIO(text), sep="\t", dtype=str, quoting=3).fillna("")


def nice_name(name):
    """'METFORMIN HYDROCHLORIDE' -> 'Metformin Hydrochloride' (keeps 'and', 'with' lowercase)."""
    words = re.split(r"(\s+|-|/)", name.strip())
    out = []
    for i, w in enumerate(words):
        lw = w.lower()
        out.append(lw if (i > 0 and lw in SMALL_WORDS) else w[:1].upper() + w[1:].lower())
    return re.sub(r"\s+", " ", "".join(out))


# Words the FDA sometimes tacks onto the generic name ("Metformin Hcl Er 500 Mg Tablets").
FORM_SUFFIX = re.compile(
    r"\s+(usp|tablets?|capsules?|caplets?|extended[- ]release|delayed[- ]release|orally disintegrating|"
    r"film[- ]coated|chewable|oral|solution|suspension|er|xr|sr|dr|odt|"
    r"\d+(\.\d+)?\s*(mg|mcg|g|ml|%))$", re.IGNORECASE)


def clean_generic(name):
    """'Metformin Hcl Er 500 Mg Tablets' -> 'metformin hydrochloride' (used for grouping)."""
    n = " ".join(name.lower().replace(",", " ").split())
    n = re.sub(r"\bhcl\b", "hydrochloride", n)
    n = re.sub(r"\s*/\s*hctz\b", " and hydrochlorothiazide", n)
    prev = None
    while prev != n:
        prev, n = n, FORM_SUFFIX.sub("", n).strip()
    return n


def format_strength(amounts, units):
    """('10; 12.5', 'mg/1; mg/1') -> '10 mg / 12.5 mg';  ('250', 'mg/5mL') -> '250 mg/5 mL'."""
    parts = []
    for a, u in zip(amounts.split(";"), units.split(";")):
        a, u = a.strip(), u.strip()
        if not a:
            continue
        if a.startswith("."):
            a = "0" + a                                 # ".025" is easy to misread; "0.025" isn't
        u = re.sub(r"/1$", "", u)                       # "mg/1" means "mg per tablet"
        if re.search(r"/\d+$", u):
            return ""                                   # malformed FDA units like "mg/1201": skip
        u = re.sub(r"/(\.?\d*\.?\d+)\s*(mL|g|L)", lambda m: f"/{m.group(1)} {m.group(2)}", u)
        u = u.replace("[iU]", "units").replace("[USP'U]", "USP units")
        u = re.sub(r"\bug\b", "mcg", u)               # labels say "mcg", not "ug"
        parts.append(f"{a} {u}")
    return " / ".join(parts)


def strength_sort_key(s):
    m = re.match(r"[\d.]+", s)
    return (float(m.group()) if m else 1e9, s)


def nice_form(form):
    return form.strip().capitalize()


def build(products, today=None):
    today = today or date.today()
    p = products.copy()
    p = p[p["PRODUCTTYPENAME"].isin(PRODUCT_TYPES)]
    p = p[~p["MARKETINGCATEGORYNAME"].str.contains("HOMEOPATHIC", case=False)]
    ended = p["ENDMARKETINGDATE"].str.len() == 8
    p = p[~ended | (p["ENDMARKETINGDATE"] >= today.strftime("%Y%m%d"))]
    p = p[p["ROUTENAME"].str.split(";").apply(lambda rs: any(r.strip() in HOME_ROUTES for r in rs))]
    p = p[p["NONPROPRIETARYNAME"].str.strip() != ""]
    p = p[p["DOSAGEFORMNAME"] != "GAS"]                 # medical oxygen, nitrous oxide, etc.

    p["generic"] = p["NONPROPRIETARYNAME"].map(clean_generic).map(nice_name)
    p["brand"] = p["PROPRIETARYNAME"].map(nice_name)
    p["rx_otc"] = p["PRODUCTTYPENAME"].map(PRODUCT_TYPES)
    p["strength"] = [format_strength(a, u) for a, u in zip(p["ACTIVE_NUMERATOR_STRENGTH"], p["ACTIVE_INGRED_UNIT"])]
    p["form"] = p["DOSAGEFORMNAME"].map(nice_form)

    def summarize(group, name, kind, generic):
        # The most common strengths (rare ones are mostly odd packaging variants), smallest first.
        common = group.loc[group["strength"] != "", "strength"].value_counts().index[:12]
        strengths = sorted(common, key=strength_sort_key)
        forms = group["form"].value_counts().index.tolist()
        rx_otc = sorted(set(group["rx_otc"]))
        return {
            "name": name,
            "kind": kind,
            "generic": generic,
            "rx_otc": "/".join(rx_otc),
            "forms": "|".join(forms[:5]),
            "strengths": "|".join(strengths),
            "products": len(group),          # how many listed products: used to rank suggestions
        }

    rows = []
    for key, g in p.groupby(p["generic"].str.lower()):
        rows.append(summarize(g, g["generic"].mode().iloc[0], "generic", ""))
    # Brand rows only for real brand names (e.g. "Zestril"), not products whose "brand" is just
    # a generic name ("Metformin Hcl Tablets").
    generic_names = set(p["generic"].str.lower())
    brand_clean = p["brand"].map(clean_generic)
    brands = p[(p["brand"] != "") & ~brand_clean.isin(generic_names)]
    for key, g in brands.groupby(brands["brand"].str.lower()):
        rows.append(summarize(g, g["brand"].mode().iloc[0], "brand", g["generic"].mode().iloc[0]))

    out = pd.DataFrame(rows).sort_values(["products", "name"], ascending=[False, True])
    return out.reset_index(drop=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zip", help="use an existing ndctext.zip instead of downloading")
    args = ap.parse_args()

    if args.zip:
        with open(args.zip, "rb") as f:
            zip_bytes = f.read()
    else:
        print(f"Downloading {SOURCE_URL} ...")
        zip_bytes = download()
    products = read_products(zip_bytes)
    drugs = build(products)
    drugs.to_csv(OUT_CSV, index=False)
    meta = {
        "source": "U.S. FDA National Drug Code Directory (product.txt)",
        "source_url": SOURCE_URL,
        "license": "Public domain (U.S. government work)",
        "built_at": datetime.now().isoformat(timespec="seconds"),
        "raw_products": len(products),
        "rows": len(drugs),
        "generic_names": int((drugs["kind"] == "generic").sum()),
        "brand_names": int((drugs["kind"] == "brand").sum()),
    }
    with open(OUT_META, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    size_kb = os.path.getsize(OUT_CSV) / 1024
    print(f"Kept {meta['generic_names']:,} generic + {meta['brand_names']:,} brand names "
          f"from {meta['raw_products']:,} FDA products -> {os.path.relpath(OUT_CSV)} ({size_kb:,.0f} KB)")


if __name__ == "__main__":
    main()
