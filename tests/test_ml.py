"""ML pipeline tests.   Run all tests with:  python -m pytest"""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from ml.features import FEATURES, build_features
from ml.simulate import random_meds, random_traits, simulate, simulate_patient


def small_history():
    rng = np.random.default_rng(0)
    rows = simulate_patient(rng, 1, random_traits(rng), random_meds(rng, n_meds=3), date(2026, 1, 1), 40)
    return pd.DataFrame(rows)


def test_no_data_leakage():
    """Changing what happened on later days must not change features for earlier days."""
    events = small_history()
    cutoff = pd.Timestamp(2026, 1, 25)
    before = build_features(events)

    changed = events.copy()
    future = pd.to_datetime(changed["date"]) >= cutoff
    changed.loc[future, "taken"] = 1 - changed.loc[future, "taken"]   # flip every future outcome
    after = build_features(changed)

    key = ["patient_id", "med_id", "time", "date"]
    b = before[before["date"] <= cutoff].sort_values(key)[FEATURES].reset_index(drop=True)
    a = after[after["date"] <= cutoff].sort_values(key)[FEATURES].reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b)


def test_features_for_unknown_today_rows():
    """Today's doses have taken = NaN; they still get complete history features."""
    events = small_history()
    last = events["date"].max()
    events.loc[events["date"] == last, "taken"] = np.nan
    feats = build_features(events)
    today = feats[feats["date"] == pd.Timestamp(last)]
    assert not today[["adh_patient_7d", "adh_slot_14d", "slot_streak"]].isna().any().any()


def test_streak_and_yesterday():
    events = pd.DataFrame({
        "patient_id": 1, "med_id": 1, "time": "08:00", "pills_per_dose": 1,
        "date": [date(2026, 1, 1) + timedelta(days=i) for i in range(5)],
        "taken": [1, 1, 0, 1, 1],
    })
    f = build_features(events)
    assert f["slot_streak"].tolist() == [0, 1, 2, 0, 1]
    assert f["missed_slot_yesterday"].tolist()[1:] == [0, 0, 1, 0]


def test_model_beats_baselines():
    """A quick training run must beat guessing the average."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.impute import SimpleImputer
    from sklearn.metrics import average_precision_score
    from sklearn.pipeline import make_pipeline

    df = build_features(simulate(n_patients=80, days=60, seed=1))
    df["missed"] = 1 - df["taken"]
    train, test = df[df.patient_id <= 60], df[df.patient_id > 60]
    model = make_pipeline(SimpleImputer(), LogisticRegression(max_iter=1000))
    model.fit(train[FEATURES], train["missed"])
    pr_auc = average_precision_score(test["missed"], model.predict_proba(test[FEATURES])[:, 1])
    assert pr_auc > test["missed"].mean() + 0.1
