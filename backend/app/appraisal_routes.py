
"""Phase 4: end-to-end appraisal and comparison endpoints."""
from __future__ import annotations

import math

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models
from .config import get_settings
from .db import get_db
from .extraction import (
    MAX_PDF_BYTES,
    ExtractionError,
    extract_pdf_text,
    extract_profile,
)
from .pricing import PricingError, calculate_price
from .schemas import BatteryProfile

router = APIRouter(tags=["appraisal"])


def _run_estimate(profile: BatteryProfile) -> dict:
    try:
        from ml.predict import estimate_profile

        return estimate_profile(profile.model_dump(mode="json"))

    except (FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(
            503, f"SoH model is not ready: {exc}"
        ) from exc

    except Exception as exc:
        raise HTTPException(
            500, f"SoH estimation failed: {exc}"
        ) from exc


@router.post("/appraise", summary="Extract, estimate and price an EV appraisal")
@router.post("/api/appraise", include_in_schema=False)
def create_complete_appraisal(
    file: UploadFile = File(...),
    kind: str = Form("diagnostic"),
    label: str | None = Form(None),
    base_value_inr: int | None = Form(None),
    battery_capacity_kwh: float | None = Form(None),
    db: Session = Depends(get_db),
):
    # 1. Validate request
    if kind not in {"diagnostic", "service_history", "other"}:
        raise HTTPException(
            422, "kind must be diagnostic, service_history or other"
        )

    if (
        file.content_type not in {
            "application/pdf",
            "application/octet-stream",
        }
        and not (file.filename or "").lower().endswith(".pdf")
    ):
        raise HTTPException(415, "Upload a PDF file")

    raw = file.file.read(MAX_PDF_BYTES + 1)

    if len(raw) > MAX_PDF_BYTES:
        raise HTTPException(413, "PDF exceeds the 20 MB upload limit")

    if not raw.startswith(b"%PDF"):
        raise HTTPException(415, "The uploaded file is not a valid PDF")

    # 2. Extract battery profile
    try:
        extracted_text = extract_pdf_text(raw)
        profile, extraction_mode = extract_profile(
            raw, extracted_text, get_settings()
        )

    except ExtractionError as exc:
        raise HTTPException(502, str(exc)) from exc

    # 3. Merge extracted values with manually supplied values
    profile_data = profile.model_dump(mode="json")

    if base_value_inr is not None:
        if base_value_inr < 0:
            raise HTTPException(
                422, "base_value_inr cannot be negative"
            )

        profile_data["base_value_inr"] = base_value_inr

    if battery_capacity_kwh is not None:
        if (
            not math.isfinite(battery_capacity_kwh)
            or battery_capacity_kwh <= 0
        ):
            raise HTTPException(
                422,
                "battery_capacity_kwh must be a valid positive number",
            )

        profile_data["battery_capacity_kwh"] = battery_capacity_kwh

    # Validate the final merged profile before prediction.
    try:
        profile = BatteryProfile.model_validate(profile_data)
    except Exception as exc:
        raise HTTPException(
            422, f"Invalid battery profile: {exc}"
        ) from exc

    # 4. Estimate battery State of Health
    estimate = _run_estimate(profile)

    # 5. Calculate trade-in pricing
    try:
        pricing = calculate_price(
            profile.model_dump(mode="json"),
            estimate,
        )

    except PricingError as exc:
        raise HTTPException(422, str(exc)) from exc

    # 6. Save appraisal, document, extracted fields and prediction
    try:
        appraisal = models.Appraisal(
            label=(label or file.filename or "EV appraisal")[:200],
            status="priced",
            profile=profile.model_dump(mode="json"),
        )

        db.add(appraisal)
        db.flush()

        document = models.Document(
            appraisal_id=appraisal.id,
            kind=kind,
            filename=(file.filename or "upload.pdf")[:300],
            content_type=file.content_type or "application/pdf",
            text=extracted_text or None,
        )

        db.add(document)

        for field_name, value in profile.model_dump(
            mode="json"
        ).items():

            if value is not None and value != []:
                source = "gemini"

                if (
                    field_name == "battery_capacity_kwh"
                    and battery_capacity_kwh is not None
                ):
                    source = "manual"

                elif (
                    field_name == "base_value_inr"
                    and base_value_inr is not None
                ):
                    source = "manual"

                db.add(
                    models.ExtractedField(
                        appraisal_id=appraisal.id,
                        field=field_name,
                        value={"v": value},
                        source=source,
                        confidence=None,
                    )
                )

        db.add(
            models.Prediction(
                appraisal_id=appraisal.id,
                soh_p10=estimate["soh_p10"],
                soh_p50=estimate["soh_p50"],
                soh_p90=estimate["soh_p90"],
                confidence=None,
                grade=pricing["grade"],
                offer_inr=pricing["offer_inr"],
                drivers=estimate.get("drivers", []),
                flags=pricing["risk_flags"],
                model_version=estimate.get(
                    "model_version", "unknown"
                ),
            )
        )

        db.commit()
        db.refresh(appraisal)
        db.refresh(document)

    except Exception:
        db.rollback()
        raise

    # 7. Return completed appraisal
    return {
        "appraisal_id": appraisal.id,
        "document_id": document.id,
        "status": appraisal.status,
        "extraction_mode": extraction_mode,
        "profile": profile.model_dump(mode="json"),
        "estimate": estimate,
        "pricing": pricing,
        "message": (
            "Appraisal completed and saved. Review extracted values "
            "and commercial assumptions before making a trade-in decision."
        ),
    }


@router.get("/appraisals", summary="List saved appraisals for comparison")
def compare_appraisals(
    limit: int = 50,
    db: Session = Depends(get_db),
):
    limit = max(1, min(limit, 100))

    rows = db.scalars(
        select(models.Appraisal)
        .order_by(models.Appraisal.id.desc())
        .limit(limit)
    ).all()

    result = []

    for appraisal in rows:
        latest = db.scalars(
            select(models.Prediction)
            .where(
                models.Prediction.appraisal_id == appraisal.id
            )
            .order_by(models.Prediction.id.desc())
            .limit(1)
        ).first()

        result.append(
            {
                "id": appraisal.id,
                "label": appraisal.label,
                "status": appraisal.status,
                "created_at": appraisal.created_at,
                "profile": appraisal.profile,
                "prediction": (
                    None
                    if latest is None
                    else {
                        "soh_p10": latest.soh_p10,
                        "soh_p50": latest.soh_p50,
                        "soh_p90": latest.soh_p90,
                        "grade": latest.grade,
                        "offer_inr": latest.offer_inr,
                        "drivers": latest.drivers or [],
                        "flags": latest.flags or [],
                        "model_version": latest.model_version,
                    }
                ),
            }
        )

    return result


class RepriceRequest(BaseModel):
    profile: BatteryProfile
    estimate: dict


@router.post(
    "/api/reprice",
    summary="Recalculate an offer for a reviewed battery profile",
)
def reprice_reviewed_profile(body: RepriceRequest):
    try:
        return calculate_price(
            body.profile.model_dump(mode="json"),
            body.estimate,
        )

    except PricingError as exc:
        raise HTTPException(422, str(exc)) from exc
