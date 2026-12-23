from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.image_detection import ImageDetection
    from app.models.report_image import ReportImage


class ReportImageAnalysis(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One completed AI detection run for one report image.

    A row exists only when model inference ran and completed. Stored boxes
    are fractions of the image width and height (0 to 1).
    """

    __tablename__ = "report_image_analyses"
    __table_args__ = (
        UniqueConstraint("image_id", name="uq_report_image_analyses_image_id"),
        CheckConstraint(
            "confidence_threshold >= 0 AND confidence_threshold <= 1",
            name="confidence_threshold_range",
        ),
        CheckConstraint(
            "image_width > 0 AND image_height > 0",
            name="image_dimensions_positive",
        ),
        CheckConstraint("inference_ms >= 0", name="inference_ms_non_negative"),
        CheckConstraint("detection_count >= 0", name="detection_count_non_negative"),
    )

    image_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("report_images.id", ondelete="CASCADE"),
        nullable=False,
    )
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_version: Mapped[str] = mapped_column(String(50), nullable=False)
    model_license: Mapped[str] = mapped_column(String(50), nullable=False)
    model_source: Mapped[str] = mapped_column(String(300), nullable=False)
    weights_sha256: Mapped[str | None] = mapped_column(String(64))
    confidence_threshold: Mapped[float] = mapped_column(Float, nullable=False)
    image_width: Mapped[int] = mapped_column(Integer, nullable=False)
    image_height: Mapped[int] = mapped_column(Integer, nullable=False)
    inference_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    detection_count: Mapped[int] = mapped_column(Integer, nullable=False)

    image: Mapped[ReportImage] = relationship(back_populates="analysis")
    detections: Mapped[list[ImageDetection]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
        order_by="ImageDetection.confidence.desc()",
    )
