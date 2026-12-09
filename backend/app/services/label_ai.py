"""Read a photo of a prescription label with Google Gemini (optional).

Used only when GEMINI_API_KEY is set. Without it the label is read on the patient's device
(tesseract.js) and only the text reaches PillPal. With it, the photo is sent to Google to be
read; PillPal does not keep the photo. Either way the result is only a draft: the patient
checks every field before saving.
"""
import base64
import json
import re

import httpx

from ..config import Settings
from .label import parse_label

GEMINI_API = "https://generativelanguage.googleapis.com/v1beta"
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_IMAGE_BYTES = 3_000_000  # the app shrinks photos first; this also fits hosts' request limits

PROMPT = (
    "This is a photo of a pharmacy prescription label or a medicine package. Copy out only what "
    "is printed on it. Do not guess, do not add advice, and leave a field empty if it is not "
    "clearly readable. name: the medicine name only (no strength, no form). strength: the amount "
    "per unit with its unit, e.g. '10 mg' or '250 mg/5 ml'. instructions: the directions for the "
    "patient, exactly as printed. quantity: the number of pills dispensed, if printed. If the "
    "photo is not a medicine label or package, set is_medicine_label to false."
)
SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "is_medicine_label": {"type": "BOOLEAN"},
        "name": {"type": "STRING"},
        "strength": {"type": "STRING"},
        "instructions": {"type": "STRING"},
        "quantity": {"type": "INTEGER", "nullable": True},
    },
    "required": ["is_medicine_label", "name", "strength", "instructions"],
}


class LabelReadError(Exception):
    """The photo couldn't be read (service down, refused, or an answer we can't use)."""


def _text(value, limit: int) -> str:
    """One clean line of plain text from whatever the model returned."""
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value).strip()[:limit]


def read_label_photo(settings: Settings, image: bytes, mime_type: str) -> dict:
    """Returns a draft in the same shape as `parse_label`. Raises LabelReadError."""
    body = {
        "contents": [{"parts": [
            {"text": PROMPT},
            {"inline_data": {"mime_type": mime_type, "data": base64.b64encode(image).decode()}},
        ]}],
        "generationConfig": {"temperature": 0, "response_mime_type": "application/json", "response_schema": SCHEMA},
    }
    try:
        r = httpx.post(
            f"{GEMINI_API}/models/{settings.gemini_model}:generateContent",
            headers={"x-goog-api-key": settings.gemini_api_key},
            json=body,
            timeout=40,
        )
    except httpx.HTTPError as exc:
        raise LabelReadError(f"Couldn't reach the label reader: {type(exc).__name__}") from exc
    if r.status_code >= 400:
        raise LabelReadError(f"The label reader refused the photo ({r.status_code}).")
    try:
        answer = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise LabelReadError("The label reader gave an answer PillPal couldn't use.") from exc
    if not isinstance(answer, dict):
        raise LabelReadError("The label reader gave an answer PillPal couldn't use.")

    out: dict = {"name": "", "dose": "", "instructions": "", "pills_remaining": None, "pills_per_dose": None, "times": []}
    if answer.get("is_medicine_label") is not False:
        # Labels are usually printed in capitals; show them the way the rest of the app does.
        name = _text(answer.get("name"), 120)
        out["name"] = name.title() if name.isupper() else name
        out["dose"] = re.sub(r"[A-Za-z]+", lambda m: "IU" if m.group().lower() == "iu" else m.group().lower(), _text(answer.get("strength"), 60))
        directions = _text(answer.get("instructions"), 255)
        out["instructions"] = directions.capitalize() if directions.isupper() else directions
        quantity = answer.get("quantity")
        if isinstance(quantity, int) and not isinstance(quantity, bool) and 0 < quantity <= 10000:
            out["pills_remaining"] = quantity
        # Pills each time and the times of day come from the directions, by the same rules as
        # the on-device reader, so both readers suggest the same schedule for the same label.
        from_directions = parse_label(out["instructions"])
        out["pills_per_dose"] = from_directions["pills_per_dose"]
        out["times"] = from_directions["times"]
    out["found"] = [k for k in ("name", "dose", "instructions", "pills_remaining", "pills_per_dose", "times") if out[k]]
    return out
