import fitz
from fastapi.testclient import TestClient

from app import appraisal_routes
from app.main import app
from app.schemas import BatteryProfile


def _pdf_bytes():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "EV battery diagnostic report - test fixture")
    data = doc.tobytes()
    doc.close()
    return data


def test_appraise_saves_complete_appraisal_and_compare(monkeypatch):
    profile = BatteryProfile(
        model="nexon", battery_capacity_kwh=40, registration_year=2022,
        odometer_km=30000, base_value_inr=500000,
    )
    monkeypatch.setattr(appraisal_routes, "extract_profile", lambda *_: (profile, "gemini_text"))
    monkeypatch.setattr(appraisal_routes, "extract_pdf_text", lambda *_: "test diagnostic report text")
    monkeypatch.setattr(appraisal_routes, "_run_estimate", lambda _profile: {
        "soh_p10": 82.0, "soh_p50": 86.0, "soh_p90": 90.0,
        "confidence": "high", "drivers": [{"feature": "age_years", "contribution": -1.2}],
        "model_version": "test-model", "synthetic_model_warning": "test only",
    })
    client = TestClient(app)
    response = client.post("/appraise", data={"kind": "diagnostic"}, files={"file": ("report.pdf", _pdf_bytes(), "application/pdf")})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "priced"
    assert body["estimate"]["soh_p50"] == 86.0
    assert body["pricing"]["offer_inr"] < 500000
    rows = client.get("/appraisals").json()
    saved = next(row for row in rows if row["id"] == body["appraisal_id"])
    assert saved["prediction"]["offer_inr"] == body["pricing"]["offer_inr"]
    assert saved["status"] == "priced"


def test_pricing_requires_base_value_and_capacity(monkeypatch):
    profile = BatteryProfile(model="nexon", battery_capacity_kwh=40, registration_year=2022, odometer_km=30000)
    monkeypatch.setattr(appraisal_routes, "extract_profile", lambda *_: (profile, "gemini_text"))
    monkeypatch.setattr(appraisal_routes, "extract_pdf_text", lambda *_: "test")
    monkeypatch.setattr(appraisal_routes, "_run_estimate", lambda _profile: {
        "soh_p10": 80, "soh_p50": 85, "soh_p90": 90, "confidence": "medium", "drivers": [], "model_version": "test",
    })
    response = TestClient(app).post("/appraise", files={"file": ("report.pdf", _pdf_bytes(), "application/pdf")})
    assert response.status_code == 422
    assert "base_value_inr is required" in response.json()["detail"]
