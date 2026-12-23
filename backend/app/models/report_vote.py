from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import UUIDPrimaryKeyMixin, utc_now

if TYPE_CHECKING:
    from app.models.obstruction_report import ObstructionReport
    from app.models.user import User


class ReportVote(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "report_votes"
    __table_args__ = (
        CheckConstraint(
            "vote_type IN ('confirm', 'dispute')",
            name="vote_type_valid",
        ),
        UniqueConstraint(
            "report_id",
            "user_id",
            name="uq_report_votes_report_user",
        ),
        Index("ix_report_votes_user_id", "user_id"),
    )

    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("obstruction_reports.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    vote_type: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )

    report: Mapped[ObstructionReport] = relationship(back_populates="votes")
    user: Mapped[User] = relationship(back_populates="votes")
