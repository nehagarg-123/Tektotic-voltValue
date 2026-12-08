"""Phase 3 State-of-Health estimation endpoint."""
import sys
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from .schemas import BatteryProfile

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

router = APIRouter(tags=["estimation"])


class EstimateOut(BaseModel):
    soh_p10: float = Field(ge=0, le=100)
    soh_p50: float = Field(ge=0, le=100)
    soh_p90: float = Field(ge=0, le=100)
    confidence: str
    drivers: list[dict]
    model_version: str
    synthetic_model_warning: str


@router.post("/estimate", response_model=EstimateOut)
def estimate_soh(profile: BatteryProfile):
    """Estimate SoH from the shared BatteryProfile contract."""
    try:
        from ml.predict import estimate_profile
        result = estimate_profile(profile.model_dump(mode="json"))
        return EstimateOut(**result)
    except (FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"SoH estimation failed: {exc}") from exc
