from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.user import User


class RoutePlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "route_plans"
    __table_args__ = (
        Index("ix_route_plans_user_created", "user_id", "created_at"),
    )

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    origin_latitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    origin_longitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    destination_latitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    destination_longitude: Mapped[float] = mapped_column(Numeric(9, 6), nullable=False)
    mobility_profile: Mapped[str] = mapped_column(String(32), nullable=False, default="general")
    preferences: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    optimization: Mapped[str] = mapped_column(String(32), nullable=False, default="balanced")
    data_source: Mapped[str] = mapped_column(String(64), nullable=False, default="unknown")
    distance_m: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    accessibility_score: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    confidence_score: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    classification: Mapped[str | None] = mapped_column(String(64), nullable=True)
    route_geojson: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    segments: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    alternatives: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    warnings: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    unknown_factors: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    known_obstacles: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship()