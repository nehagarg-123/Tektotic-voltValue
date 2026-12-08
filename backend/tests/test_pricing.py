from app.pricing import calculate_price


def test_pricing_formula_and_risk_flags():
    profile = {
        "model": "nexon", "battery_capacity_kwh": 40,
        "base_value_inr": 700000, "measured_soh_pct": None,
        "faults": [{"category": "thermal"}],
    }
    estimate = {"soh_p10": 80, "soh_p50": 85, "soh_p90": 90}
    config = {
        "currency": "INR", "default_pack_cost_per_kwh_inr": 1000,
        "pack_cost_by_model_inr": {}, "degradation_discount_multiplier": 1,
        "uncertainty_reserve_rate": 0.5,
        "grade_thresholds": {"A": 90, "B": 80, "C": 70, "D": 0},
        "risk_flags": {
            "thermal_fault": "thermal", "imbalance_fault": "imbalance", "isolation_fault": "isolation",
            "low_soh": "low", "wide_interval": "wide", "missing_measured_soh": "missing measured",
        },
        "wide_interval_threshold_pct_points": 12,
    }
    result = calculate_price(profile, estimate, config)
    # Pack cost 40,000; degradation 6,000; reserve 2,000; offer 692,000.
    assert result["replacement_pack_cost_inr"] == 40000
    assert result["degradation_discount_inr"] == 6000
    assert result["uncertainty_reserve_inr"] == 2000
    assert result["offer_inr"] == 692000
    assert result["grade"] == "B"
    assert "thermal" in result["risk_flags"]
    assert "missing measured" in result["risk_flags"]


def test_reprice_endpoint_uses_reviewed_profile():
    from fastapi.testclient import TestClient
    from app.main import app

    response = TestClient(app).post("/api/reprice", json={
        "profile": {"model": "nexon", "battery_capacity_kwh": 40, "base_value_inr": 500000},
        "estimate": {"soh_p10": 82, "soh_p50": 86, "soh_p90": 90},
    })
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["offer_inr"] < 500000
    assert body["grade"] in {"A", "B", "C", "D"}
