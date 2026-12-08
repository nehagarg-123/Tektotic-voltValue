"""Feature contract shared by Phase 3 training and API inference."""
from __future__ import annotations
from datetime import date
from typing import Any

FEATURE_VERSION = "battery-profile-features-v1"


def profile_features(profile: dict[str, Any], as_of: date | None = None) -> dict[str, float | str]:
    as_of = as_of or date.today()
    year, month = profile.get("registration_year"), profile.get("registration_month")
    age_years = None
    if year is not None:
        months = (as_of.year - int(year)) * 12 + (as_of.month - int(month or 6))
        age_years = max(0.0, months / 12.0)

    faults = profile.get("faults") or []
    categories = [str(f.get("category", "other")).lower() for f in faults if isinstance(f, dict)]
    features: dict[str, float | str] = {
        "age_years": float(age_years) if age_years is not None else float("nan"),
        "odometer_km": float(profile["odometer_km"]) if profile.get("odometer_km") is not None else float("nan"),
        "dc_fast_charge_pct": float(profile["dc_fast_charge_pct"]) if profile.get("dc_fast_charge_pct") is not None else float("nan"),
        "battery_capacity_kwh": float(profile["battery_capacity_kwh"]) if profile.get("battery_capacity_kwh") is not None else float("nan"),
        "charging_sessions_total": float(profile["charging_sessions_total"]) if profile.get("charging_sessions_total") is not None else float("nan"),
        "measured_soh_pct": float(profile["measured_soh_pct"]) if profile.get("measured_soh_pct") is not None else float("nan"),
        "fault_count": float(len(faults)),
        "fault_thermal_count": float(categories.count("thermal")),
        "fault_imbalance_count": float(categories.count("imbalance")),
        "fault_isolation_count": float(categories.count("isolation")),
        "fault_other_count": float(categories.count("other")),
        "model": str(profile.get("model") or "unknown"),
        "battery_chemistry": str(profile.get("battery_chemistry") or "unknown"),
        "climate": str(profile.get("climate") or "unknown"),
    }
    return features
