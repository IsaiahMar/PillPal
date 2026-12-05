"""Feature engineering, shared by training (ml/train.py) and the live app (ml/predict.py).

Using one function for both is deliberate: if training and the app computed features
differently, the model would silently get worse in the app ("training/serving skew").

Input: one row per *scheduled* dose (every medication, every time, every day) with columns
    patient_id, med_id, date, time ("HH:MM"), pills_per_dose, taken (1, 0, or NaN if unknown)

Every history feature only looks at days *before* the dose being predicted (note the
.shift(1) calls). Otherwise the model could peek at the answer ("data leakage").
"""

import numpy as np
import pandas as pd

FEATURES = [
    "hour",                       # time of day, e.g. 18.0
    "day_of_week",                # 0 = Monday ... 6 = Sunday
    "is_weekend",
    "med_doses_per_day",          # how many times a day this medication is taken
    "patient_doses_per_day",      # total pill-taking moments per day (pill burden)
    "pills_per_dose",
    "adh_patient_7d",             # share of ALL the patient's doses taken in the last 7 days
    "adh_med_7d",                 # share of this medication's doses taken in the last 7 days
    "adh_slot_14d",               # this exact medication+time over the last 14 days
    "adh_slot_same_weekday_4w",   # this medication+time on the same weekday, last 4 weeks
    "missed_slot_yesterday",      # 1 if this exact dose was missed yesterday
    "slot_streak",                # days in a row this dose has been taken
    "history_days",               # how much history exists (capped at 30)
]


def build_features(events: pd.DataFrame) -> pd.DataFrame:
    df = events.copy()
    df["date"] = pd.to_datetime(df["date"])
    df["taken"] = df["taken"].astype(float)
    df = df.sort_values(["patient_id", "med_id", "time", "date"]).reset_index(drop=True)

    hhmm = df["time"].str.split(":", expand=True).astype(int)
    df["hour"] = hhmm[0] + hhmm[1] / 60
    df["day_of_week"] = df["date"].dt.day_of_week
    df["is_weekend"] = (df["day_of_week"] >= 5).astype(int)
    df["med_doses_per_day"] = df.groupby(["patient_id", "med_id", "date"])["time"].transform("size")
    df["patient_doses_per_day"] = df.groupby(["patient_id", "date"])["time"].transform("size")

    # --- history of this exact dose (same patient, medication and time), one row per day
    slot_keys = ["patient_id", "med_id", "time"]
    slot = df.groupby(slot_keys)["taken"]
    df["missed_slot_yesterday"] = 1 - slot.shift(1)
    df["adh_slot_14d"] = slot.transform(lambda s: s.shift(1).rolling(14, min_periods=1).mean())
    df["adh_slot_same_weekday_4w"] = df.groupby(slot_keys + ["day_of_week"])["taken"].transform(
        lambda s: s.shift(1).rolling(4, min_periods=1).mean())
    df["slot_streak"] = slot.transform(_streak_before)
    df["history_days"] = slot.cumcount().clip(upper=30)

    # --- broader adherence over the previous 7 days
    df["adh_med_7d"] = _rolling_daily_rate(df, ["patient_id", "med_id"], window=7)
    df["adh_patient_7d"] = _rolling_daily_rate(df, ["patient_id"], window=7)
    return df


def _streak_before(taken: pd.Series) -> pd.Series:
    """Number of consecutive taken doses immediately before each row."""
    out = np.zeros(len(taken))
    run = 0
    for i, v in enumerate(taken.to_numpy()):
        out[i] = run
        run = run + 1 if v == 1 else 0
    return pd.Series(out, index=taken.index)


def _rolling_daily_rate(df, keys, window):
    daily = (df.groupby(keys + ["date"])["taken"]
               .agg(taken="sum", scheduled="count")   # "count" ignores unknown (NaN) doses
               .reset_index()
               .sort_values(keys + ["date"]))
    g = daily.groupby(keys)
    taken = g["taken"].transform(lambda s: s.shift(1).rolling(window, min_periods=1).sum())
    scheduled = g["scheduled"].transform(lambda s: s.shift(1).rolling(window, min_periods=1).sum())
    daily["rate"] = taken / scheduled.replace(0, np.nan)
    merged = df[keys + ["date"]].merge(daily[keys + ["date", "rate"]], on=keys + ["date"], how="left")
    return merged["rate"].to_numpy()
