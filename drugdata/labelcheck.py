"""Check a photographed prescription label against the patient's medications.

The phone reads the label's text in the browser (Tesseract.js, see static/check_label.js), so
the photo never leaves the phone. This module gets that text, which is often messy
("LISINOPRIL 1O MG TABLET"), and decides:

    match          the label is the medication being checked (or, with no dose chosen, one of
                   the patient's medications)
    different_med  the label is a DIFFERENT one of the patient's medications (wrong bottle)
    not_on_list    the label names a real drug (FDA list) that isn't on the patient's list
    unrecognized   no medication name could be found (blurry photo, glare, not a label)

It also compares the strength ("10 mg") with the schedule, and flags any OTHER drug named on
the label, so a "Lisinopril and Hydrochlorothiazide" bottle is never passed as plain Lisinopril.

PillPal only gives a warning or a reassurance. It does not identify loose pills or give advice.
"""

import difflib
import re

from drugdata.lookup import load as load_fda

# Words that aren't the drug itself: salts, forms, and common label words.
NON_DRUG_WORDS = {
    "hydrochloride", "hcl", "sodium", "potassium", "calcium", "magnesium", "succinate", "tartrate",
    "besylate", "maleate", "mesylate", "citrate", "sulfate", "phosphate", "acetate", "bromide",
    "chloride", "fumarate", "hyclate", "monohydrate", "dihydrate", "anhydrous", "extended", "release",
    "delayed", "tablet", "tablets", "capsule", "capsules", "oral", "solution", "suspension", "and",
    "with", "er", "xr", "sr", "dr", "odt", "usp", "film", "coated", "chewable", "take", "daily",
    "mouth", "once", "twice", "times", "every", "morning", "evening", "night", "bedtime", "refills",
    "refill", "pharmacy", "prescription", "generic", "brand", "quantity", "qty", "doctor",
    "directions", "patient", "caution", "federal", "warning", "food", "water", "before", "after",
}
UNITS = {"mg": "mg", "mcg": "mcg", "ug": "mcg", "µg": "mcg", "g": "g", "ml": "ml", "unit": "units",
         "units": "units", "iu": "units", "%": "%"}
STRENGTH_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(mg|mcg|ug|µg|ml|units?|iu|g|%)(?![a-z])", re.IGNORECASE)


def normalize(text):
    """Lowercase, fix common OCR slips in numbers ("1O mg" -> "10 mg"), keep letters/digits."""
    t = text.lower()
    t = re.sub(r"(?<=\d)[oO]|[oO](?=\d)", "0", t)
    t = re.sub(r"(?<=\d),(?=\d)", ".", t)
    return t


def tokens(text):
    # Hyphens split words: "LISINOPRIL-HYDROCHLOROTHIAZIDE" names two drugs.
    return re.findall(r"[a-z]{2,}", normalize(text))


def is_combination(name):
    """'Lisinopril and Hydrochlorothiazide' / 'Losartan/HCTZ' contain more than one drug."""
    return bool(re.search(r"\band\b|/|,|\bwith\b", name.lower()))


def drug_words(name):
    """The words that identify a drug: 'Metformin Hydrochloride' -> ['metformin']."""
    words = re.findall(r"[a-z]+", name.lower())
    return [w for w in words if w not in NON_DRUG_WORDS and len(w) >= 3]


def _similar(a, b):
    if a == b:
        return 1.0
    if min(len(a), len(b)) < 5:                 # short words must match exactly
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def _best_match(word, label_tokens):
    return max((_similar(word, t) for t in label_tokens), default=0.0)


def _name_score(name_words, label_tokens, min_ratio=0.8):
    """Every identifying word must appear on the label (allowing OCR typos). Returns 0..1."""
    if not name_words:
        return 0.0
    scores = [_best_match(w, label_tokens) for w in name_words]
    return sum(scores) / len(scores) if min(scores) >= min_ratio else 0.0


# ------------------------------------------------------------------ FDA vocabulary

_vocab = None


def _fda_vocab():
    """{identifying word: display name} for every FDA generic and brand name, plus
    synonyms {generic main word: set of brand words} for brand <-> generic matching."""
    global _vocab
    if _vocab is None:
        words, synonyms = {}, {}
        for d in reversed(load_fda()):          # common drugs win on collisions
            dw = drug_words(d["name"])
            if not dw:
                continue
            if d["kind"] == "brand":
                # A brand word names the whole product, e.g. "zestoretic" -> its combination.
                if len(dw[0]) >= 6:
                    words[dw[0]] = f"{d['name']} ({d['generic']})" if d["generic"] else d["name"]
                # Brand <-> generic synonyms only for single-ingredient drugs: "Zestril" is
                # Lisinopril, but "Zestoretic" (Lisinopril + Hydrochlorothiazide) is not.
                if d["generic"] and not is_combination(d["generic"]):
                    gw = drug_words(d["generic"])
                    if gw:
                        synonyms.setdefault(gw[0], set()).add(dw[0])
                        synonyms.setdefault(dw[0], set()).add(gw[0])
            elif not is_combination(d["name"]):
                for w in dw:                    # single-ingredient generic: each of its words
                    if len(w) >= 6:
                        words[w] = d["name"]
        _vocab = (words, synonyms)
    return _vocab


def name_variants(med_name):
    """Ways a label can name this medication: its own name, plus brand/generic equivalents
    ('Lisinopril' -> also 'Zestril', 'Prinivil'; 'Zestril' -> also 'Lisinopril')."""
    own = drug_words(med_name)
    variants = [own] if own else []
    if own:
        _, synonyms = _fda_vocab()
        for alt in sorted(synonyms.get(own[0], ())):
            variants.append([alt] + own[1:] if len(own) > 1 and alt not in own else [alt])
    return variants


def drugs_named_on_label(label_tokens):
    """Real drug names (from the FDA list) that appear on the label."""
    words, _ = _fda_vocab()
    found = {}
    for t in label_tokens:
        if len(t) < 6 or t in NON_DRUG_WORDS:
            continue
        if t in words:
            found[t] = words[t]
            continue
        close = difflib.get_close_matches(t, [w for w in words if w[0] == t[0] and abs(len(w) - len(t)) <= 2],
                                          n=1, cutoff=0.9)
        if close:
            found[close[0]] = words[close[0]]
    return found


# ------------------------------------------------------------------ strength

def parse_strength(text):
    """'10 mg' -> (10.0, 'mg'). Returns None if there is no number + unit."""
    m = STRENGTH_RE.search(normalize(text))
    if not m:
        return None
    return float(m.group(1).replace(",", ".")), UNITS[m.group(2).lower()]


def label_strengths(text):
    seen = []
    for m in STRENGTH_RE.finditer(normalize(text)):
        s = (float(m.group(1).replace(",", ".")), UNITS[m.group(2).lower()])
        if s not in seen:
            seen.append(s)
    return seen


def format_strength(s):
    amount, unit = s
    return f"{amount:g} {unit}"


def strength_check(med_dose, found):
    """True: label shows the scheduled strength. False: label shows a different strength in the
    same unit. None: can't tell (no strength on the label, or the dose isn't a number + unit)."""
    expected = parse_strength(med_dose or "")
    if not expected or not found:
        return None
    same_unit = [s for s in found if s[1] == expected[1]]
    if not same_unit:
        return None
    return any(abs(s[0] - expected[0]) < 1e-9 for s in same_unit)


# ------------------------------------------------------------------ main entry point

def public_med(med):
    """The fields of a medication sent back to the browser."""
    out = {k: med[k] for k in ("id", "name", "dose", "times")}
    out.update({k: med.get(k) for k in ("photo_url", "imprint")})
    return out


def check_label(text, meds, expected_id=None):
    """meds: the patient's active medications, as dicts with id, name, dose, times."""
    label_tokens = tokens(text)
    found_strengths = label_strengths(text)
    result = {
        "status": "unrecognized", "expected": None, "matched": None, "fda_name": None,
        "label_strengths": [format_strength(s) for s in found_strengths],
        "strength_ok": None, "extra_drugs": [],
    }
    expected = next((m for m in meds if m["id"] == expected_id), None)
    if expected:
        result["expected"] = public_med(expected)
    if len("".join(label_tokens)) < 4:
        return result

    # Which of the patient's medications does the label name? (best score wins)
    best, best_score = None, 0.0
    for med in meds:
        score = max((_name_score(v, label_tokens) for v in name_variants(med["name"])), default=0.0)
        if score > best_score:
            best, best_score = med, score

    named = drugs_named_on_label(label_tokens)
    if best:
        result["matched"] = public_med(best)
        result["strength_ok"] = strength_check(best["dose"], found_strengths)
        own_words = {w for v in name_variants(best["name"]) for w in v}
        result["extra_drugs"] = sorted({display for word, display in named.items()
                                        if word not in own_words and _best_match(word, own_words) < 0.85})
        if expected and best["id"] != expected["id"]:
            result["status"] = "different_med"
        else:
            result["status"] = "match"
    elif named:
        result["status"] = "not_on_list"
        result["fda_name"] = next(iter(named.values()))
    return result
