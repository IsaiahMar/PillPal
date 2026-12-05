"""Turn the text read off a prescription label (OCR) into a first draft of the medicine form.

This is deliberately simple pattern matching. Labels vary a lot and OCR makes mistakes, so the
result is only ever used to pre-fill the form: the person checks and fixes every field.
"""
import re

STRENGTH = re.compile(r"(\d+(?:[.,]\d+)?)\s*(mcg|mg|ml|g|iu|units?)\b(?:\s*/\s*(\d+(?:\.\d+)?)\s*(ml|mg|g))?", re.I)
QUANTITY = re.compile(r"\b(?:qty|quantity|disp(?:ensed?)?)\b[\s:#.]*(\d{1,4})\b", re.I)
DIRECTION = re.compile(r"^\W*(take|give|use|apply|inhale|inject|place|chew|swallow|instill|dissolve)\b", re.I)
# Lines that are about the pharmacy, prescriber or paperwork rather than the medicine.
NOISE = re.compile(
    r"pharmacy|\brx\b|refill|\bqty\b|quantity|prescriber|\bdr\b|\bmd\b|doctor|phone|\d{3}[-.\s]\d{4}|filled|discard|"
    r"\bexp\b|expires|caution|federal|\bstore\b|street|\bave\b|\bblvd\b|\bmfg\b|\bndc\b|\bdate\b|patient|www\.|\.com",
    re.I,
)
FORM_WORDS = {
    "tablet", "tablets", "tab", "tabs", "capsule", "capsules", "cap", "caps", "oral", "generic", "for", "er", "xr",
    "sr", "dr", "hcl", "usp", "solution", "suspension", "each", "strength", "the", "of", "delayed", "extended", "release",
}
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "1": 1, "2": 2, "3": 3, "4": 4}
PER_DOSE = re.compile(
    r"\b(?:take|chew|swallow|give|dissolve)\s+(one|two|three|four|[1-4])\s+(?:\w+\s+)?(?:tablets?|capsules?|pills?|tabs?|caps?)\b", re.I
)
# (pattern, times) — first match wins, so the more specific ones come first.
FREQUENCY = [
    (r"four times|4 times|\bqid\b|every 6 hours|every six hours", ["08:00", "12:00", "16:00", "20:00"]),
    (r"three times|3 times|\btid\b|every 8 hours|every eight hours", ["08:00", "14:00", "20:00"]),
    (r"twice|two times|2 times|\bbid\b|every 12 hours|every twelve hours|morning and (?:evening|night|at bedtime|bedtime)", ["08:00", "20:00"]),
    (r"bedtime|at night|nightly|every night|\bqhs\b|in the evening|every evening", ["21:00"]),
    (r"once|daily|every day|each day|every morning|in the morning|\bqd\b|a day", ["08:00"]),
]


def _clean_name(text: str) -> str:
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z\-]{1,}", text) if w.lower() not in FORM_WORDS]
    return " ".join(w.capitalize() for w in words[:4])


def parse_label(text: str) -> dict:
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    out: dict = {"name": "", "dose": "", "instructions": "", "pills_remaining": None, "pills_per_dose": None, "times": []}

    # Strength, and the medicine name written just before it ("LISINOPRIL 10 MG TABLET").
    for i, ln in enumerate(lines):
        if DIRECTION.match(ln):
            continue  # "take 5 ml" is a direction, not the strength
        m = STRENGTH.search(ln)
        if not m:
            continue
        dose = f"{m.group(1).replace(',', '.')} {m.group(2).lower()}"
        if m.group(3):
            dose += f"/{m.group(3)} {m.group(4).lower()}"
        out["dose"] = dose
        name = _clean_name(ln[: m.start()])
        if not name and i > 0 and not NOISE.search(lines[i - 1]) and not DIRECTION.match(lines[i - 1]):
            name = _clean_name(lines[i - 1])
        out["name"] = name
        break

    # Directions: the line that starts with "Take ..." plus any lines it wraps onto.
    for i, ln in enumerate(lines):
        if not DIRECTION.match(ln):
            continue
        parts = [ln]
        for nxt in lines[i + 1 : i + 4]:
            if NOISE.search(nxt) or QUANTITY.search(nxt) or STRENGTH.search(nxt):
                break
            parts.append(nxt)
        sentence = re.sub(r"^\W+", "", " ".join(parts)).lower()
        out["instructions"] = (sentence[:1].upper() + sentence[1:])[:255]
        break

    m = QUANTITY.search(text)
    if m and 0 < int(m.group(1)) <= 10000:
        out["pills_remaining"] = int(m.group(1))

    directions = out["instructions"].lower()
    m = PER_DOSE.search(directions)
    if m:
        out["pills_per_dose"] = NUMBER_WORDS[m.group(1).lower()]
    for pattern, times in FREQUENCY:
        if re.search(pattern, directions):
            out["times"] = times
            break

    out["found"] = [k for k in ("name", "dose", "instructions", "pills_remaining", "pills_per_dose", "times") if out[k]]
    return out
