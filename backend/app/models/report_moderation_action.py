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
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import UUIDPrimaryKeyMixin, utc_now

if TYPE_CHECKING:
    from app.models.obstruction_report import ObstructionReport
    from app.models.user import User


class ReportModerationAction(UUIDPrimaryKeyMixin, Base):
    """Append-only audit record for moderation actions on a report."""

    __tablename__ = "report_moderation_actions"
    __table_args__ = (
        CheckConstraint(
            "action IN ('flagged', 'resolved', 'note')",
            name="action_valid",
        ),
        Index("ix_report_moderation_actions_report_id", "report_id"),
        Index("ix_report_moderation_actions_actor_id", "actor_id"),
    )

    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("obstruction_reports.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    previous_status: Mapped[str | None] = mapped_column(String(16))
    new_status: Mapped[str | None] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )

    report: Mapped[ObstructionReport] = relationship(back_populates="moderation_actions")
    actor: Mapped[User] = relationship(back_populates="moderation_actions")
