"""Transparent trade-in adjustment calculation; all commercial assumptions live in pricing_config.json."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CONFIG_PATH = Path(__file__).with_name("pricing_config.json")


class PricingError(ValueError):
    pass


def load_pricing_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PricingError(f"Could not load pricing configuration: {exc}") from exc


def calculate_price(profile: dict[str, Any], estimate: dict[str, Any], config: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = config or load_pricing_config()
    base_value = profile.get("base_value_inr")
    if base_value is None:
        raise PricingError("base_value_inr is required to calculate a trade-in offer. Supply it in the diagnostic source or as an appraisal override.")
    base_value = int(base_value)
    if base_value < 0:
        raise PricingError("base_value_inr cannot be negative")

    capacity = profile.get("battery_capacity_kwh")
    if capacity is None:
        raise PricingError("battery_capacity_kwh is required to calculate the battery adjustment. Supply the pack capacity before pricing.")

    model = profile.get("model") or "other"
    pack_costs = cfg.get("pack_cost_by_model_inr", {})
    pack_cost = float(pack_costs.get(model, float(capacity) * float(cfg["default_pack_cost_per_kwh_inr"])))
    soh = float(estimate["soh_p50"])
    low, high = float(estimate["soh_p10"]), float(estimate["soh_p90"])
    if not (0 <= low <= soh <= high <= 100):
        raise PricingError("SoH estimate must satisfy 0 <= P10 <= P50 <= P90 <= 100")

    soh_gap_fraction = max(0.0, (100.0 - soh) / 100.0)
    degradation_discount = pack_cost * soh_gap_fraction * float(cfg["degradation_discount_multiplier"])
    interval_width = max(0.0, high - low)
    uncertainty_reserve = pack_cost * (interval_width / 100.0) * float(cfg["uncertainty_reserve_rate"])
    total_adjustment = min(float(base_value), degradation_discount + uncertainty_reserve)
    offer = max(0, int(round(base_value - total_adjustment)))

    thresholds = cfg["grade_thresholds"]
    grade = next((g for g in ("A", "B", "C", "D") if soh >= float(thresholds[g])), "D")
    messages = cfg["risk_flags"]
    categories = {str(f.get("category", "other")).lower() for f in profile.get("faults", []) if isinstance(f, dict)}
    flags = []
    for category, key in (("thermal", "thermal_fault"), ("imbalance", "imbalance_fault"), ("isolation", "isolation_fault")):
        if category in categories:
            flags.append(messages[key])
    if soh < 80:
        flags.append(messages["low_soh"])
    if interval_width >= float(cfg["wide_interval_threshold_pct_points"]):
        flags.append(messages["wide_interval"])
    if profile.get("measured_soh_pct") is None:
        flags.append(messages["missing_measured_soh"])

    return {
        "currency": cfg.get("currency", "INR"),
        "base_value_inr": base_value,
        "replacement_pack_cost_inr": int(round(pack_cost)),
        "soh_gap_pct": round(100.0 - soh, 2),
        "degradation_discount_inr": int(round(degradation_discount)),
        "uncertainty_reserve_inr": int(round(uncertainty_reserve)),
        "total_battery_adjustment_inr": int(round(total_adjustment)),
        "offer_inr": offer,
        "grade": grade,
        "risk_flags": flags,
        "formula": "offer = base value - min(base value, (pack cost × (100 - P50 SoH)/100 × degradation multiplier) + (pack cost × (P90 - P10)/100 × uncertainty reserve rate))",
        "pricing_config_version": "pricing-v1"
    }
