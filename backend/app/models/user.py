from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, Index, String, text, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import UserRole

if TYPE_CHECKING:
    from app.models.obstruction_report import ObstructionReport
    from app.models.report_moderation_action import ReportModerationAction
    from app.models.report_verification import ReportVerification
    from app.models.report_vote import ReportVote


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        # Case-insensitive uniqueness: "User@Example.com" equals "user@example.com".
        Index("uq_users_email_lower", text("lower(email)"), unique=True),
        CheckConstraint(
            "role IN ('user', 'moderator', 'admin')",
            name="role_valid",
        ),
    )

    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )
    role: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=UserRole.USER.value,
        server_default=UserRole.USER.value,
    )

    reports: Mapped[list[ObstructionReport]] = relationship(
        back_populates="reporter",
        foreign_keys="ObstructionReport.reporter_id",
    )
    verifications: Mapped[list[ReportVerification]] = relationship(
        back_populates="verifier"
    )
    votes: Mapped[list[ReportVote]] = relationship(back_populates="user")
    moderation_actions: Mapped[list[ReportModerationAction]] = relationship(
        back_populates="actor"
    )
