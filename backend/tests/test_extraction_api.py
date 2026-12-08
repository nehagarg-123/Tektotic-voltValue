import os
os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")

import fitz
from fastapi.testclient import TestClient

from app import extraction_routes
from app.main import app
from app.schemas import BatteryProfile


def _pdf_bytes():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "EV diagnostic report\nVehicle: Tata Nexon EV\nOdometer: 52310 km")
    data = doc.tobytes()
    doc.close()
    return data


def test_extract_endpoint_persists_appraisal_and_document(monkeypatch):
    def fake_extract(pdf_bytes, text, settings):
        assert b"%PDF" in pdf_bytes[:10]
        assert "52310" in text
        return BatteryProfile(model="nexon", odometer_km=52310), "gemini_text"

    monkeypatch.setattr(extraction_routes, "extract_profile", fake_extract)
    with TestClient(app) as client:
        response = client.post(
            "/extract",
            files={"file": ("report.pdf", _pdf_bytes(), "application/pdf")},
            data={"kind": "diagnostic", "label": "Test vehicle"},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["status"] == "extracted"
        assert body["profile"]["odometer_km"] == 52310
        appraisal = client.get(f"/api/appraisals/{body['appraisal_id']}")
        assert appraisal.status_code == 200
        assert appraisal.json()["profile"]["model"] == "nexon"


def test_extract_rejects_non_pdf():
    with TestClient(app) as client:
        response = client.post(
            "/extract",
            files={"file": ("report.txt", b"not a pdf", "text/plain")},
        )
        assert response.status_code == 415
