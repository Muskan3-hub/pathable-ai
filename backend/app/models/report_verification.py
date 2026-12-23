from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import UUIDPrimaryKeyMixin, utc_now

if TYPE_CHECKING:
    from app.models.obstruction_report import ObstructionReport
    from app.models.user import User


class ReportVerification(UUIDPrimaryKeyMixin, Base):
    """One community verification event.

    Rows are never deleted when a report is re-verified. A superseded row keeps
    its history and stops counting as active evidence.
    """

    __tablename__ = "report_verifications"
    __table_args__ = (
        CheckConstraint(
            "verification_result IN ('confirmed', 'removed', 'incorrect', 'rejected')",
            name="verification_result_valid",
        ),
        CheckConstraint(
            "comments IS NULL OR length(comments) <= 1000",
            name="comments_length_valid",
        ),
        CheckConstraint(
            "(verifier_latitude IS NULL AND verifier_longitude IS NULL) "
            "OR (verifier_latitude >= -90 AND verifier_latitude <= 90 "
            "AND verifier_longitude >= -180 AND verifier_longitude <= 180)",
            name="verifier_location_valid",
        ),
        Index(
            "uq_report_verifications_active",
            "report_id",
            "verifier_id",
            unique=True,
            postgresql_where=text("superseded_at IS NULL"),
        ),
        Index("ix_report_verifications_verifier_id", "verifier_id"),
        Index("ix_report_verifications_created_at", "created_at"),
    )

    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("obstruction_reports.id", ondelete="CASCADE"),
        nullable=False,
    )
    verifier_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    verification_result: Mapped[str] = mapped_column(String(16), nullable=False)
    comments: Mapped[str | None] = mapped_column(Text)
    verifier_latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    verifier_longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )

    report: Mapped[ObstructionReport] = relationship(back_populates="verifications")
    verifier: Mapped[User] = relationship(back_populates="verifications")
