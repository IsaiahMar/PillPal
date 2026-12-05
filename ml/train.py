"""Train the missed-dose risk model.

    python -m ml.train                 # default: 400 simulated patients x 90 days
    python -m ml.train --patients 1000 # more data

Task:   binary classification. For each scheduled dose, predict P(missed).
Split:  by PATIENT (70% train / 15% validation / 15% test), so the test set only contains
        people the model has never seen. That's how it will be used on new users.
Models: compared against two baselines. A model is only worth deploying if it beats them.
Output: ml/models/miss_risk.joblib (model + threshold) and ml/models/metrics.json
"""

import argparse
import json
import os
import time
from datetime import datetime

import joblib
import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, brier_score_loss,
                             precision_recall_fscore_support, roc_auc_score)
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ml.features import FEATURES, build_features
from ml.simulate import simulate

MODEL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")
MODEL_PATH = os.path.join(MODEL_DIR, "miss_risk.joblib")
METRICS_PATH = os.path.join(MODEL_DIR, "metrics.json")


def split_by_patient(df, seed):
    outer = GroupShuffleSplit(n_splits=1, test_size=0.30, random_state=seed)
    train_idx, rest_idx = next(outer.split(df, groups=df["patient_id"]))
    rest = df.iloc[rest_idx]
    inner = GroupShuffleSplit(n_splits=1, test_size=0.50, random_state=seed)
    val_idx, test_idx = next(inner.split(rest, groups=rest["patient_id"]))
    return df.iloc[train_idx], rest.iloc[val_idx], rest.iloc[test_idx]


def evaluate(y_true, prob, threshold):
    pred = (prob >= threshold).astype(int)
    precision, recall, f1, _ = precision_recall_fscore_support(y_true, pred, average="binary", zero_division=0)
    return {
        "roc_auc": round(roc_auc_score(y_true, prob), 4),
        "pr_auc": round(average_precision_score(y_true, prob), 4),   # main metric: misses are rare
        "brier": round(brier_score_loss(y_true, prob), 4),          # lower = better-calibrated probabilities
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "flagged_share": round(pred.mean(), 4),
    }


def best_f1_threshold(y_true, prob):
    thresholds = np.linspace(0.05, 0.9, 86)
    scores = [precision_recall_fscore_support(y_true, (prob >= t).astype(int), average="binary",
                                              zero_division=0)[2] for t in thresholds]
    return float(thresholds[int(np.argmax(scores))])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--patients", type=int, default=400)
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    t0 = time.time()
    print(f"Simulating {args.patients} patients x {args.days} days ...")
    df = build_features(simulate(args.patients, args.days, args.seed))
    df["missed"] = (1 - df["taken"]).astype(int)
    print(f"  {len(df):,} scheduled doses, {df.missed.mean():.1%} missed")

    train, val, test = split_by_patient(df, args.seed)
    print(f"  split by patient: train {train.patient_id.nunique()}, "
          f"val {val.patient_id.nunique()}, test {test.patient_id.nunique()} patients")
    Xtr, ytr = train[FEATURES], train["missed"]
    Xva, yva = val[FEATURES], val["missed"]
    Xte, yte = test[FEATURES], test["missed"]

    # --- baselines
    candidates = {
        "baseline_always_average": DummyClassifier(strategy="prior").fit(Xtr, ytr),
        "logistic_regression": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                             LogisticRegression(max_iter=1000)).fit(Xtr, ytr),
        "gradient_boosting": HistGradientBoostingClassifier(
            max_iter=300, learning_rate=0.05, max_leaf_nodes=31, l2_regularization=1.0,
            early_stopping=True, validation_fraction=0.1, random_state=args.seed).fit(Xtr, ytr),
    }

    def heuristic(X):  # "if you missed this dose a lot recently, you'll probably miss it again"
        return (1 - X["adh_slot_14d"]).fillna(ytr.mean()).to_numpy()

    probs = {name: (m.predict_proba(Xva)[:, 1], m.predict_proba(Xte)[:, 1]) for name, m in candidates.items()}
    probs["baseline_recent_misses"] = (heuristic(Xva), heuristic(Xte))
    # Upper bound: the simulator's true probabilities. Misses are partly random, so even a
    # perfect model can't reach PR-AUC 1.0. Compare our model with this, not with 1.0.
    probs["oracle_true_probability"] = (val["true_p_miss"].to_numpy(), test["true_p_miss"].to_numpy())

    results = {}
    for name, (pva, pte) in probs.items():
        thr = best_f1_threshold(yva, pva)          # threshold chosen on VALIDATION, never on test
        results[name] = {"threshold": round(thr, 2), "test": evaluate(yte, pte, thr)}

    print("\nTest-set results (patients never seen in training):")
    print(f"  {'model':26} {'PR-AUC':>7} {'ROC-AUC':>8} {'Brier':>7} {'Prec':>6} {'Recall':>7} {'F1':>6}")
    for name, r in results.items():
        t = r["test"]
        print(f"  {name:26} {t['pr_auc']:7.3f} {t['roc_auc']:8.3f} {t['brier']:7.4f} "
              f"{t['precision']:6.3f} {t['recall']:7.3f} {t['f1']:6.3f}")

    # --- pick the best model by validation PR-AUC
    best_name = max(candidates, key=lambda n: average_precision_score(yva, probs[n][0]))
    best_model = candidates[best_name]
    print(f"\nSelected model: {best_name} (best validation PR-AUC)")

    sample = test.sample(min(len(test), 20000), random_state=args.seed)
    imp = permutation_importance(best_model, sample[FEATURES], sample["missed"],
                                 scoring="average_precision", n_repeats=5, random_state=args.seed)
    importance = sorted(zip(FEATURES, imp.importances_mean), key=lambda x: -x[1])
    print("Most useful features (drop in PR-AUC when shuffled):")
    for f, v in importance[:6]:
        print(f"  {f:28} {v:.4f}")

    os.makedirs(MODEL_DIR, exist_ok=True)
    metrics = {
        "trained_at": datetime.now().isoformat(timespec="seconds"),
        "data": {"simulated_patients": args.patients, "days": args.days, "seed": args.seed,
                 "doses": len(df), "miss_rate": round(df.missed.mean(), 4)},
        "selected_model": best_name,
        "threshold": results[best_name]["threshold"],
        "results": results,
        "feature_importance": {f: round(v, 4) for f, v in importance},
    }
    joblib.dump({"model": best_model, "features": FEATURES, "threshold": metrics["threshold"],
                 "metrics": metrics}, MODEL_PATH)
    with open(METRICS_PATH, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
    print(f"\nSaved {os.path.relpath(MODEL_PATH)} and {os.path.relpath(METRICS_PATH)} "
          f"in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
