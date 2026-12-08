"""Phase 2 extraction endpoint."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import delete
from sqlalchemy.orm import Session

from . import models
from .config import get_settings
from .db import get_db
from .extraction import MAX_PDF_BYTES, ExtractionError, extract_pdf_text, extract_profile
from .schemas import BatteryProfile

router = APIRouter(tags=["extraction"])
ALLOWED_KINDS = {"diagnostic", "service_history", "other"}


@router.post("/extract", summary="Extract a BatteryProfile from an EV PDF")
@router.post("/api/extract", include_in_schema=False)
def extract_document(
    file: UploadFile = File(...),
    kind: str = Form("diagnostic"),
    label: str | None = Form(None),
    appraisal_id: int | None = Form(None),
    db: Session = Depends(get_db),
):
    if kind not in ALLOWED_KINDS:
        raise HTTPException(422, f"kind must be one of: {', '.join(sorted(ALLOWED_KINDS))}")
    if file.content_type not in {"application/pdf", "application/octet-stream"} and not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(415, "Upload a PDF file")
    raw = file.file.read(MAX_PDF_BYTES + 1)
    if len(raw) > MAX_PDF_BYTES:
        raise HTTPException(413, "PDF exceeds the 20 MB upload limit")
    if not raw.startswith(b"%PDF"):
        raise HTTPException(415, "The uploaded file is not a valid PDF")

    try:
        text = extract_pdf_text(raw)
    except ExtractionError as exc:
        raise HTTPException(422, str(exc)) from exc
    try:
        profile, extraction_mode = extract_profile(raw, text, get_settings())
    except ExtractionError as exc:
        # A bad/temporarily unavailable provider response is not a successful appraisal.
        raise HTTPException(502, str(exc)) from exc

    if appraisal_id is not None:
        appraisal = db.get(models.Appraisal, appraisal_id)
        if appraisal is None:
            raise HTTPException(404, "Appraisal not found")
        # A new document updates the current profile; source documents remain attached.
        appraisal.profile = profile.model_dump(mode="json")
        appraisal.status = "extracted"
        if label and not appraisal.label:
            appraisal.label = label
    else:
        appraisal = models.Appraisal(
            label=label or (file.filename or "EV appraisal")[:200],
            status="extracted",
            profile=profile.model_dump(mode="json"),
        )
        db.add(appraisal)
        db.flush()

    # Keep the field snapshot aligned with the latest extracted profile.
    db.execute(delete(models.ExtractedField).where(models.ExtractedField.appraisal_id == appraisal.id))
    document = models.Document(
        appraisal_id=appraisal.id,
        kind=kind,
        filename=(file.filename or "upload.pdf")[:300],
        content_type=file.content_type or "application/pdf",
        text=text or None,
    )
    db.add(document)
    for field_name, value in profile.model_dump(mode="json").items():
        if value is not None and value != []:
            db.add(models.ExtractedField(
                appraisal_id=appraisal.id,
                field=field_name,
                value={"v": value},
                source="gemini",
                confidence=None,
            ))
    db.commit()
    db.refresh(appraisal)
    db.refresh(document)
    return {
        "appraisal_id": appraisal.id,
        "document_id": document.id,
        "status": appraisal.status,
        "extraction_mode": extraction_mode,
        "extracted_text_chars": len(text),
        "profile": BatteryProfile.model_validate(appraisal.profile).model_dump(mode="json"),
        "message": "Extraction completed. Review the fields before using this profile for an estimate.",
    }
