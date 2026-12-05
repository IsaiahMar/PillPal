"""Use the trained model inside the app: risk of each of today's doses being missed.

The app's database only records doses that were TAKEN. Here we rebuild the full schedule
(every medication x every time x every day since it was added), mark each past dose taken
or missed, run the same build_features() used in training, and score today's doses.

If the model file doesn't exist yet (run `python -m ml.train`), predictions are skipped and
the app works normally.
"""

import os
from datetime import date, datetime, timedelta

import pandas as pd

from ml.features import build_features

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "miss_risk.joblib")
HISTORY_DAYS = 35  # enough for every feature's look-back window

_cache = {"mtime": None, "bundle": None}


def load_model():
    """Load the model once; reload automatically if it is retrained."""
    if not os.path.exists(MODEL_PATH):
        return None
    mtime = os.path.getmtime(MODEL_PATH)
    if _cache["mtime"] != mtime:
        import joblib
        _cache.update(mtime=mtime, bundle=joblib.load(MODEL_PATH))
    return _cache["bundle"]


def schedule_events(db, user_id, today):
    """Past + today's scheduled doses for one patient as a DataFrame (see features.py)."""
    meds = db.execute(
        "SELECT id, pills_per_dose, created_at FROM medications WHERE user_id = ? AND active = 1",
        (user_id,)).fetchall()
    rows = []
    for m in meds:
        times = [r[0] for r in db.execute(
            "SELECT time_of_day FROM med_times WHERE medication_id = ?", (m["id"],))]
        created = m["created_at"]  # text in SQLite, a datetime object in MySQL
        added = (created if isinstance(created, datetime) else datetime.fromisoformat(created)).date()
        start = max(added + timedelta(days=1), today - timedelta(days=HISTORY_DAYS))
        taken = {(r[0], r[1]) for r in db.execute(
            "SELECT scheduled_date, scheduled_time FROM dose_logs WHERE medication_id = ? AND scheduled_date >= ?",
            (m["id"], start.isoformat()))}
        d = min(start, today)
        while d <= today:
            for t in times:
                rows.append({
                    "patient_id": user_id, "med_id": m["id"], "date": d, "time": t,
                    "pills_per_dose": m["pills_per_dose"],
                    # Today's outcome is unknown; past doses without a log were missed.
                    # (Prototype limitation: assumes the schedule hasn't changed over time.)
                    "taken": float("nan") if d == today else float((d.isoformat(), t) in taken),
                })
            d += timedelta(days=1)
    return pd.DataFrame(rows)


def predict_today(db, user_id, today=None):
    """{(med_id, "HH:MM"): {"risk": 0.0-1.0, "high": bool}} for today's doses."""
    bundle = load_model()
    if bundle is None:
        return {}
    today = today or date.today()
    events = schedule_events(db, user_id, today)
    if events.empty:
        return {}
    feats = build_features(events)
    todays = feats[feats["date"].dt.date == today]
    probs = bundle["model"].predict_proba(todays[bundle["features"]])[:, 1]
    return {
        (int(r.med_id), r.time): {"risk": float(p), "high": bool(p >= bundle["threshold"])}
        for r, p in zip(todays.itertuples(), probs)
    }
