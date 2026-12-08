
"""Load and run the trained Phase 3 SoH model."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import joblib
import numpy as np

from .features import profile_features

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "ml/artifacts/soh_quantile_bundle.joblib"


class ModelNotReadyError(RuntimeError):
    """Raised when the trained model artifact is unavailable."""


def load_bundle(path: Path = MODEL_PATH) -> dict:
    """Load the trained model bundle."""
    if not path.exists():
        raise ModelNotReadyError(
            f"Model artifact not found at {path}. "
            "Run: python -m ml.train"
        )

    bundle = joblib.load(path)

    required_keys = {
        "models",
        "vectorizer",
        "conformal_q",
        "model_version",
        "training_as_of",
    }

    missing = required_keys - bundle.keys()
    if missing:
        raise ModelNotReadyError(
            f"Model bundle is missing required fields: {sorted(missing)}. "
            "Retrain using: python -m ml.train"
        )

    return bundle


def estimate_profile(profile: dict, bundle: dict | None = None) -> dict:
    """Estimate battery SoH and return prediction interval and drivers."""
    bundle = bundle or load_bundle()

    # Use the same reference date used during model training.
    training_as_of = date.fromisoformat(bundle["training_as_of"])

    # Transform the input using the exact training feature pipeline.
    features = profile_features(profile, training_as_of)
    x = bundle["vectorizer"].transform([features])

    models = bundle["models"]

    # Generate raw quantile predictions.
    raw = {
        name: float(models[name].predict(x)[0])
        for name in ("p10", "p50", "p90")
    }

    # Ensure the lower and upper predictions are correctly ordered.
    low = min(raw["p10"], raw["p90"])
    high = max(raw["p10"], raw["p90"])

    # Apply conformal calibration and keep SoH within 0–100%.
    conformal_q = float(bundle["conformal_q"])

    p10 = float(np.clip(low - conformal_q, 0, 100))
    p90 = float(np.clip(high + conformal_q, 0, 100))
    p50 = float(np.clip(raw["p50"], p10, p90))

    # Confidence is a heuristic based on prediction interval width.
    interval_width = p90 - p10

    if interval_width <= 6:
        confidence = "high"
    elif interval_width <= 12:
        confidence = "medium"
    else:
        confidence = "low"

    # Calculate per-feature contributions for the median prediction.
    contributions = np.asarray(
        models["p50"].booster_.predict(
            x.toarray(),
            pred_contrib=True
        )
    ).reshape(-1)[:-1]

    feature_names = bundle["vectorizer"].feature_names_

    top_features = sorted(
        zip(feature_names, contributions),
        key=lambda pair: abs(float(pair[1])),
        reverse=True
    )[:5]

    drivers = [
        {
            "feature": name,
            "direction": (
                "increases_soh_estimate"
                if value > 0
                else "decreases_soh_estimate"
            ),
            "contribution": round(float(value), 3),
        }
        for name, value in top_features
    ]

    return {
        "soh_p10": round(p10, 2),
        "soh_p50": round(p50, 2),
        "soh_p90": round(p90, 2),
        "confidence": confidence,
        "drivers": drivers,
        "model_version": bundle["model_version"],
        "synthetic_model_warning": (
            "Development model trained on synthetic data only; "
            "not validated for real-world trade-in decisions."
        ),
    }
