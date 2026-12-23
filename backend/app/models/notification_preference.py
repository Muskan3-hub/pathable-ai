from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    nearby_obstruction_alerts: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    high_severity_alerts: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    route_change_alerts: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    verification_updates: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    notification_radius_m: Mapped[int] = mapped_column(Integer, nullable=False, default=1000, server_default="1000")
    mobility_profile_relevance: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())