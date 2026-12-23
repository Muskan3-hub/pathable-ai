from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from geoalchemy2 import Geometry
from geoalchemy2.elements import WKBElement
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import VerificationStatus

if TYPE_CHECKING:
    from app.models.obstruction_category import ObstructionCategory
    from app.models.report_image import ReportImage
    from app.models.report_moderation_action import ReportModerationAction
    from app.models.report_verification import ReportVerification
    from app.models.report_vote import ReportVote
    from app.models.user import User


class ObstructionReport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "obstruction_reports"
    __table_args__ = (
        CheckConstraint(
            "latitude >= -90 AND latitude <= 90",
            name="latitude_range",
        ),
        CheckConstraint(
            "longitude >= -180 AND longitude <= 180",
            name="longitude_range",
        ),
        CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')",
            name="severity_valid",
        ),
        CheckConstraint(
            "verification_status IN ('pending', 'verified', 'rejected', 'expired')",
            name="verification_status_valid",
        ),
        Index(
            "ix_obstruction_reports_location",
            "location",
            postgresql_using="gist",
        ),
        Index("ix_obstruction_reports_reporter_id", "reporter_id"),
        Index("ix_obstruction_reports_category_id", "category_id"),
        Index("ix_obstruction_reports_verification_status", "verification_status"),
        Index("ix_obstruction_reports_created_at", "created_at"),
        Index("ix_obstruction_reports_expires_at", "expires_at"),
        Index("ix_obstruction_reports_flagged_for_review", "flagged_for_review"),
    )

    reporter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("obstruction_categories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(Text)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    location: Mapped[WKBElement] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=False),
        nullable=False,
    )
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=VerificationStatus.PENDING.value,
        server_default=VerificationStatus.PENDING.value,
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Moderation state (Phase 6). Only moderators and admins can change it.
    flagged_for_review: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    flag_reason: Mapped[str | None] = mapped_column(Text)
    flagged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    flagged_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    moderation_resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    moderation_resolution: Mapped[str | None] = mapped_column(Text)

    reporter: Mapped[User] = relationship(
        back_populates="reports",
        foreign_keys=[reporter_id],
    )
    category: Mapped[ObstructionCategory] = relationship(back_populates="reports")
    images: Mapped[list[ReportImage]] = relationship(
        back_populates="report",
        cascade="all, delete-orphan",
    )
    verifications: Mapped[list[ReportVerification]] = relationship(
        back_populates="report",
        cascade="all, delete-orphan",
    )
    votes: Mapped[list[ReportVote]] = relationship(
        back_populates="report",
        cascade="all, delete-orphan",
    )
    moderation_actions: Mapped[list[ReportModerationAction]] = relationship(
        back_populates="report",
        cascade="all, delete-orphan",
    )
