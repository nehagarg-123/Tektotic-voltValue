from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from . import models
from .config import get_settings
from .db import Base, engine, get_db
from .schemas import AppraisalCreate, AppraisalOut, BatteryProfile
from .extraction_routes import router as extraction_router
from .estimate_routes import router as estimate_router
from .appraisal_routes import router as appraisal_router

app = FastAPI(title="VoltValue API", version="0.2.0")
app.include_router(extraction_router)
app.include_router(estimate_router)
app.include_router(appraisal_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_list,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def create_tables() -> None:
    # Phase 0 uses create_all for speed. Switch to Alembic only if the schema starts changing a lot.
    Base.metadata.create_all(engine)


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("select 1"))
    s = get_settings()
    return {"status": "ok", "database": "ok", "gemini_key_set": bool(s.gemini_api_key), "gemini_model": s.gemini_model}


@app.get("/api/profile-schema")
def profile_schema():
    return BatteryProfile.model_json_schema()


def _out(a: models.Appraisal) -> AppraisalOut:
    return AppraisalOut(id=a.id, label=a.label, status=a.status, profile=BatteryProfile(**(a.profile or {})))


@app.post("/api/appraisals", response_model=AppraisalOut, status_code=201)
def create_appraisal(body: AppraisalCreate, db: Session = Depends(get_db)):
    a = models.Appraisal(label=body.label, profile=body.profile.model_dump(mode="json"))
    db.add(a)
    db.commit()
    return _out(a)


@app.get("/api/appraisals", response_model=list[AppraisalOut])
def list_appraisals(db: Session = Depends(get_db)):
    rows = db.scalars(select(models.Appraisal).order_by(models.Appraisal.id.desc()).limit(50)).all()
    return [_out(a) for a in rows]


@app.get("/api/appraisals/{appraisal_id}", response_model=AppraisalOut)
def get_appraisal(appraisal_id: int, db: Session = Depends(get_db)):
    a = db.get(models.Appraisal, appraisal_id)
    if not a:
        raise HTTPException(404, "Appraisal not found")
    return _out(a)
