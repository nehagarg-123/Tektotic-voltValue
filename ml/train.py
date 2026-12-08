#!/usr/bin/env python3
"""Train calibrated LightGBM quantile models on the synthetic Phase 1 fleet.

The output is a development artifact only. Synthetic labels are not measured fleet data.
"""
from __future__ import annotations
import argparse, json, sys
from datetime import date
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import lightgbm as lgb
from sklearn.feature_extraction import DictVectorizer
from sklearn.model_selection import train_test_split
from .features import profile_features, FEATURE_VERSION

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / "data/generated/fleet_synthetic.csv"
ARTIFACTS = ROOT / "ml/artifacts"
MODEL_VERSION = "lightgbm-quantile-v1"
AS_OF = date(2026, 12, 7)  # matches the Phase 1 simulator's documented reference date


def load_rows(path: Path):
    df = pd.read_csv(path)
    if "profile_json" not in df or "true_soh_pct" not in df:
        raise ValueError("Dataset must contain profile_json and true_soh_pct columns")
    profiles = [json.loads(v) for v in df.profile_json]
    Xdict = [profile_features(p, AS_OF) for p in profiles]
    return Xdict, df.true_soh_pct.astype(float).to_numpy()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA)
    ap.add_argument("--out", type=Path, default=ARTIFACTS)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    if not args.data.exists():
        raise SystemExit(f"Dataset not found: {args.data}. Run ml/simulate_fleet.py first.")
    rows, y = load_rows(args.data)
    indices = np.arange(len(y))
    train_idx, temp_idx = train_test_split(indices, test_size=0.30, random_state=args.seed)
    calib_idx, test_idx = train_test_split(temp_idx, test_size=0.50, random_state=args.seed)

    vectorizer = DictVectorizer(sparse=True, sort=True)
    X_train = vectorizer.fit_transform([rows[i] for i in train_idx])
    X_cal = vectorizer.transform([rows[i] for i in calib_idx])
    X_test = vectorizer.transform([rows[i] for i in test_idx])
    models = {}
    for name, alpha in (("p10", 0.10), ("p50", 0.50), ("p90", 0.90)):
        model = lgb.LGBMRegressor(
            objective="quantile", alpha=alpha, n_estimators=500,
            learning_rate=0.035, num_leaves=15, max_depth=-1,
            min_child_samples=35, reg_lambda=2.0,
            subsample=0.85, colsample_bytree=0.90,
            random_state=args.seed, verbosity=-1, n_jobs=-1,
        )
        model.fit(X_train, y[train_idx])
        models[name] = model

    cal_lo = models["p10"].predict(X_cal)
    cal_hi = models["p90"].predict(X_cal)
    nonconformity = np.maximum(cal_lo - y[calib_idx], y[calib_idx] - cal_hi)
    # Finite-sample split-conformal quantile for nominal 80% marginal coverage.
    q_level = min(1.0, np.ceil((len(nonconformity) + 1) * 0.80) / len(nonconformity))
    conformal_q = max(0.0, float(np.quantile(nonconformity, q_level, method="higher")))

    pred = {k: m.predict(X_test) for k, m in models.items()}
    lo = np.minimum(pred["p10"], pred["p90"]) - conformal_q
    hi = np.maximum(pred["p10"], pred["p90"]) + conformal_q
    med = pred["p50"]
    y_test = y[test_idx]
    mae = float(np.mean(np.abs(med - y_test)))
    coverage = float(np.mean((y_test >= lo) & (y_test <= hi)))
    mean_width = float(np.mean(hi - lo))

    # Deliberately simple baseline: linear regression using age and odometer only.
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LinearRegression
    baseline_cols = [[rows[i]["age_years"], rows[i]["odometer_km"]] for i in train_idx]
    test_cols = [[rows[i]["age_years"], rows[i]["odometer_km"]] for i in test_idx]
    imputer = SimpleImputer(strategy="median")
    baseline = LinearRegression().fit(imputer.fit_transform(baseline_cols), y[train_idx])
    baseline_pred = baseline.predict(imputer.transform(test_cols))
    baseline_mae = float(np.mean(np.abs(baseline_pred - y_test)))

    # Feature contributions from LightGBM's native per-row contribution output.
    contributions = models["p50"].booster_.predict(X_test.toarray(), pred_contrib=True)
    names = vectorizer.feature_names_
    mean_abs = np.asarray(np.mean(np.abs(contributions[:, :-1]), axis=0)).reshape(-1)
    top_drivers = [{"feature": names[i], "mean_abs_contribution": round(float(mean_abs[i]), 4)}
                   for i in np.argsort(mean_abs)[::-1][:10]]

    metrics = {
        "dataset": str(args.data.name), "rows": int(len(y)),
        "split": {"train": int(len(train_idx)), "calibration": int(len(calib_idx)), "test": int(len(test_idx))},
        "synthetic_data_only": True,
        "test_mae_p50_percentage_points": round(mae, 4),
        "baseline_mae_age_km_percentage_points": round(baseline_mae, 4),
        "beats_baseline": bool(mae < baseline_mae),
        "conformal_nominal_coverage": 0.80,
        "test_interval_coverage": round(coverage, 4),
        "test_mean_interval_width_percentage_points": round(mean_width, 4),
        "conformal_expansion_percentage_points": round(conformal_q, 4),
        "top_drivers": top_drivers,
        "warning": "Synthetic simulator labels are not observed fleet measurements; do not use this model for real vehicle appraisal decisions.",
    }
    args.out.mkdir(parents=True, exist_ok=True)
    bundle = {
        "models": models, "vectorizer": vectorizer, "conformal_q": conformal_q,
        "model_version": MODEL_VERSION, "feature_version": FEATURE_VERSION,
        "training_as_of": AS_OF.isoformat(), "top_drivers": top_drivers,
        "metrics": metrics,
    }
    joblib.dump(bundle, args.out / "soh_quantile_bundle.joblib")
    (args.out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))
    print(f"Saved model: {args.out / 'soh_quantile_bundle.joblib'}")

if __name__ == "__main__":
    main()
