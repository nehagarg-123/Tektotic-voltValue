from fastapi.testclient import TestClient
from app.main import app


def test_estimate_endpoint_returns_valid_range():
    client = TestClient(app)
    response = client.post("/estimate", json={
        "model": "nexon",
        "battery_chemistry": "LFP",
        "battery_capacity_kwh": 40.5,
        "registration_year": 2022,
        "registration_month": 5,
        "odometer_km": 52000,
        "dc_fast_charge_pct": 18,
        "charging_sessions_total": 1200,
        "climate": "hot",
        "measured_soh_pct": 91.2,
        "faults": [],
        "base_value_inr": 700000,
        "battery_events": [],
    })
    assert response.status_code == 200, response.text
    data = response.json()
    assert 0 <= data["soh_p10"] <= data["soh_p50"] <= data["soh_p90"] <= 100
    assert data["confidence"] in {"high", "medium", "low"}
    assert data["drivers"]
    assert data["model_version"] == "lightgbm-quantile-v1"
    assert "synthetic data only" in data["synthetic_model_warning"]
