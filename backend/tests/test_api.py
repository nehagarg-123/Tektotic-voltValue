"""Runs against SQLite so it needs no Postgres:  DATABASE_URL=sqlite:///./test.db pytest"""
import os

os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def test_health_and_create_list():
    with TestClient(app) as c:
        assert c.get("/api/health").json()["database"] == "ok"
        r = c.post("/api/appraisals", json={"label": "t", "profile": {"model": "nexon", "odometer_km": 1000}})
        assert r.status_code == 201
        assert any(a["id"] == r.json()["id"] for a in c.get("/api/appraisals").json())
