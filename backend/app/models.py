from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

JsonType = JSON().with_variant(JSONB(), "postgresql")


class Appraisal(Base):
    __tablename__ = "appraisals"
    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[Optional[str]] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(30), default="draft")  # draft | extracted | estimated | priced
    profile: Mapped[dict] = mapped_column(JsonType, default=dict)     # BatteryProfile as JSON
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    documents: Mapped[list["Document"]] = relationship(back_populates="appraisal", cascade="all, delete-orphan")
    fields: Mapped[list["ExtractedField"]] = relationship(back_populates="appraisal", cascade="all, delete-orphan")
    predictions: Mapped[list["Prediction"]] = relationship(back_populates="appraisal", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    appraisal_id: Mapped[int] = mapped_column(ForeignKey("appraisals.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(30))            # diagnostic | service_history | other
    filename: Mapped[Optional[str]] = mapped_column(String(300))
    content_type: Mapped[Optional[str]] = mapped_column(String(100))
    text: Mapped[Optional[str]] = mapped_column(Text)        # extracted text, when available
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    appraisal: Mapped[Appraisal] = relationship(back_populates="documents")


class ExtractedField(Base):
    """One row per field, so the UI can show where each value came from."""
    __tablename__ = "extracted_fields"
    id: Mapped[int] = mapped_column(primary_key=True)
    appraisal_id: Mapped[int] = mapped_column(ForeignKey("appraisals.id", ondelete="CASCADE"))
    field: Mapped[str] = mapped_column(String(60))
    value: Mapped[Optional[dict]] = mapped_column(JsonType)  # {"v": ...}
    source: Mapped[str] = mapped_column(String(20))          # document | gemini | manual | assumed
    confidence: Mapped[Optional[float]] = mapped_column(Float)
    appraisal: Mapped[Appraisal] = relationship(back_populates="fields")


class Prediction(Base):
    __tablename__ = "predictions"
    id: Mapped[int] = mapped_column(primary_key=True)
    appraisal_id: Mapped[int] = mapped_column(ForeignKey("appraisals.id", ondelete="CASCADE"))
    soh_p10: Mapped[Optional[float]] = mapped_column(Float)
    soh_p50: Mapped[Optional[float]] = mapped_column(Float)
    soh_p90: Mapped[Optional[float]] = mapped_column(Float)
    confidence: Mapped[Optional[float]] = mapped_column(Float)
    grade: Mapped[Optional[str]] = mapped_column(String(2))
    offer_inr: Mapped[Optional[int]] = mapped_column(Integer)
    drivers: Mapped[Optional[list]] = mapped_column(JsonType)
    flags: Mapped[Optional[list]] = mapped_column(JsonType)
    model_version: Mapped[Optional[str]] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    appraisal: Mapped[Appraisal] = relationship(back_populates="predictions")
