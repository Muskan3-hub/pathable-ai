from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import UUIDPrimaryKeyMixin, utc_now

if TYPE_CHECKING:
    from app.models.obstruction_report import ObstructionReport
    from app.models.report_image_analysis import ReportImageAnalysis


class ReportImage(UUIDPrimaryKeyMixin, Base):
    """Metadata for a report image. The file lives in object storage."""

    __tablename__ = "report_images"
    __table_args__ = (Index("ix_report_images_report_id", "report_id"),)

    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("obstruction_reports.id", ondelete="CASCADE"),
        nullable=False,
    )
    image_path: Mapped[str] = mapped_column(String(500), nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )

    report: Mapped[ObstructionReport] = relationship(back_populates="images")
    analysis: Mapped[ReportImageAnalysis | None] = relationship(
        back_populates="image",
        cascade="all, delete-orphan",
        single_parent=True,
        uselist=False,
    )
