"""Search the FDA medication list (drugdata/drugs.csv).

    search("lisin")       -> Lisinopril, Lisinopril and Hydrochlorothiazide, ...
    search("zestril")     -> Zestril (brand of Lisinopril)
    search("lisinoprl")   -> no exact match, so a typo-tolerant "did you mean" match: Lisinopril

The same typo-tolerant matching can later correct names read by label scanning (feature #4).
"""

import csv
import difflib
import os

CSV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "drugs.csv")

_drugs = None


def load():
    """Read the list once (about 12,000 rows, loads in well under a second)."""
    global _drugs
    if _drugs is None:
        if not os.path.exists(CSV_PATH):
            _drugs = []
        else:
            with open(CSV_PATH, encoding="utf-8", newline="") as f:
                _drugs = [{
                    "name": r["name"],
                    "kind": r["kind"],
                    "generic": r["generic"],
                    "rx_otc": r["rx_otc"],
                    "forms": [x for x in r["forms"].split("|") if x],
                    "strengths": [x for x in r["strengths"].split("|") if x],
                    "products": int(r["products"]),
                    "_lower": r["name"].lower(),
                    "_words": r["name"].lower().split(),
                } for r in csv.DictReader(f)]
                _drugs.sort(key=lambda d: -d["products"])   # most common first
    return _drugs


def _public(d, fuzzy=False):
    return {k: v for k, v in d.items() if not k.startswith("_")} | {"fuzzy": fuzzy}


def search(query, limit=8):
    """Best matches for what the user has typed so far, most common medications first."""
    q = " ".join(query.lower().split())
    if len(q) < 2:
        return []
    drugs = load()
    starts, word_starts, contains = [], [], []
    for d in drugs:
        if d["_lower"].startswith(q):
            starts.append(d)
        elif any(w.startswith(q) for w in d["_words"]):
            word_starts.append(d)
        elif len(q) >= 3 and q in d["_lower"]:
            contains.append(d)
        if len(starts) >= limit:
            break
    results, seen = [], set()
    for d in starts + word_starts + contains:
        if d["_lower"] not in seen:
            seen.add(d["_lower"])
            results.append(d)
    results = results[:limit]
    if results:
        return [_public(d) for d in results]
    return [_public(d, fuzzy=True) for d in closest(q, limit=3)]


_match_keys = None


def _keys():
    """Names to fuzzy-match against: the full name, plus its first word ("atorvastatin" for
    "Atorvastatin Calcium"), since people rarely type the salt part of the name."""
    global _match_keys
    if _match_keys is None:
        _match_keys = {}
        for d in reversed(load()):          # most common drug wins when keys collide
            _match_keys[d["_lower"]] = d
            if len(d["_words"][0]) >= 5:
                _match_keys.setdefault(d["_words"][0], d)
    return _match_keys


def closest(text, limit=3, cutoff=0.8):
    """Typo-tolerant match, e.g. 'lisinoprl' -> Lisinopril."""
    q = " ".join(text.lower().split())
    if len(q) < 4:
        return []
    keys = _keys()
    found = []
    for k in difflib.get_close_matches(q, keys.keys(), n=limit * 3, cutoff=cutoff):
        if keys[k] not in found:
            found.append(keys[k])
    return found[:limit]
