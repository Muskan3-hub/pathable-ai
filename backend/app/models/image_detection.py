from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import UUIDPrimaryKeyMixin, utc_now

if TYPE_CHECKING:
    from app.models.report_image_analysis import ReportImageAnalysis


class ImageDetection(UUIDPrimaryKeyMixin, Base):
    """One object box produced by a model inference run."""

    __tablename__ = "image_detections"
    __table_args__ = (
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence_range"),
        CheckConstraint("bbox_x >= 0 AND bbox_x <= 1", name="bbox_x_range"),
        CheckConstraint("bbox_y >= 0 AND bbox_y <= 1", name="bbox_y_range"),
        CheckConstraint(
            "bbox_width > 0 AND bbox_width <= 1", name="bbox_width_range"
        ),
        CheckConstraint(
            "bbox_height > 0 AND bbox_height <= 1", name="bbox_height_range"
        ),
        Index("ix_image_detections_analysis_id", "analysis_id"),
    )

    analysis_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("report_image_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    raw_label: Mapped[str] = mapped_column(String(64), nullable=False)
    obstruction_class: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_x: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_y: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_width: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_height: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )

    analysis: Mapped[ReportImageAnalysis] = relationship(back_populates="detections")
