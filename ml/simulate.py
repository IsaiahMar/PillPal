"""Synthetic dose-history generator.

PillPal's prototype may only use made-up data, so we simulate patients. Each simulated
patient has hidden habits that change their chance of taking a dose:

    * a baseline adherence level
    * missing evening doses, especially on weekends
    * missing the midday dose (out of the house at lunch)
    * a heavier daily pill burden -> more misses
    * "bad day" streaks (illness, travel) modeled as a two-state Markov chain
    * adherence fatigue: slowly getting worse week after week
    * a per-medication effect (e.g. a pill with unpleasant side effects)

The model never sees these hidden traits. It only sees the dose history (which doses were
taken), the same information the real app records, and has to learn the patterns from it.

Run directly to write a CSV you can inspect:
    python -m ml.simulate --patients 50 --days 60 --out sim.csv
"""

import argparse
from datetime import date, timedelta

import numpy as np
import pandas as pd

SLOT_TIMES = ["08:00", "12:00", "18:00", "21:00"]


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def random_traits(rng):
    """Hidden habits for one simulated patient."""
    return {
        "base": rng.normal(2.2, 0.8),                                   # ~90% adherence on average
        "evening": rng.normal(-0.4, 0.4),                               # doses at or after 17:00
        "weekend_evening": -abs(rng.normal(1.3, 0.5)) if rng.random() < 0.4 else 0.0,
        "weekend": rng.normal(-0.1, 0.3),
        "midday": rng.normal(-0.5, 0.4),                                # 11:00-14:00 doses
        "burden": 0.12,                                                 # per daily dose above 3
        "fatigue_per_week": abs(rng.normal(0, 0.05)) if rng.random() < 0.3 else 0.0,
        "bad_enter": rng.uniform(0.01, 0.06),                           # P(good day -> bad day)
        "bad_stay": rng.uniform(0.4, 0.75),                             # P(bad day -> bad day)
        "bad_effect": -3.0,
    }


def random_meds(rng, n_meds=None):
    n_meds = n_meds or int(rng.integers(1, 6))
    meds = []
    for i in range(n_meds):
        n_times = int(rng.choice([1, 1, 2, 2, 3]))
        meds.append({
            "med_id": i + 1,
            "times": sorted(rng.choice(SLOT_TIMES, size=n_times, replace=False).tolist()),
            "pills_per_dose": int(rng.choice([1, 1, 1, 2])),
            "effect": rng.normal(0, 0.4),
        })
    return meds


def simulate_patient(rng, patient_id, traits, meds, start, days):
    """Return one row per scheduled dose with taken = 1 (taken) or 0 (missed)."""
    doses_per_day = sum(len(m["times"]) for m in meds)
    rows = []
    bad = False
    for day in range(days):
        d = start + timedelta(days=day)
        bad = rng.random() < (traits["bad_stay"] if bad else traits["bad_enter"])
        weekend = d.weekday() >= 5
        for med in meds:
            for t in med["times"]:
                hour = int(t[:2])
                evening = hour >= 17
                logit = (traits["base"]
                         + med.get("effect", 0.0)
                         + traits["evening"] * evening
                         + traits["weekend"] * weekend
                         + traits["weekend_evening"] * (weekend and evening)
                         + traits["midday"] * (11 <= hour < 14)
                         - traits["burden"] * max(doses_per_day - 3, 0)
                         - traits["fatigue_per_week"] * (day / 7)
                         + traits["bad_effect"] * bad)
                p_take = sigmoid(logit)
                rows.append({
                    "patient_id": patient_id,
                    "med_id": med["med_id"],
                    "date": d,
                    "time": t,
                    "pills_per_dose": med["pills_per_dose"],
                    "taken": int(rng.random() < p_take),
                    # The true miss probability. Never used as a feature; only used to measure
                    # the best score any model could reach (the "oracle" in ml/train.py).
                    "true_p_miss": 1 - p_take,
                })
    return rows


def simulate(n_patients=400, days=90, seed=42):
    rng = np.random.default_rng(seed)
    start = date(2026, 1, 5)
    rows = []
    for pid in range(1, n_patients + 1):
        rows += simulate_patient(rng, pid, random_traits(rng), random_meds(rng), start, days)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--patients", type=int, default=50)
    p.add_argument("--days", type=int, default=60)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", default="sim.csv")
    a = p.parse_args()
    df = simulate(a.patients, a.days, a.seed)
    df.to_csv(a.out, index=False)
    print(f"Wrote {len(df):,} doses to {a.out}  (overall adherence {df.taken.mean():.1%})")
