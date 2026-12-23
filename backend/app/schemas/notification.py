from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

NotificationCategory = Literal[
    "nearby_obstruction",
    "high_severity_obstruction",
    "verification_update",
    "route_affected",
    "accessibility_changed",
    "community_update",
    "report_expired",
    "report_resolved",
]


class NotificationResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    category: str
    title: str
    description: str
    report_id: uuid.UUID | None = None
    route_plan_id: uuid.UUID | None = None
    latitude: float | None = None
    longitude: float | None = None
    is_read: bool
    created_at: datetime
    read_at: datetime | None = None


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]
    total: int
    unread_count: int


class UnreadCountResponse(BaseModel):
    unread_count: int


class NotificationPreferenceResponse(BaseModel):
    nearby_obstruction_alerts: bool
    high_severity_alerts: bool
    route_change_alerts: bool
    verification_updates: bool
    notification_radius_m: int
    mobility_profile_relevance: bool


class NotificationPreferenceUpdate(BaseModel):
    nearby_obstruction_alerts: bool | None = None
    high_severity_alerts: bool | None = None
    route_change_alerts: bool | None = None
    verification_updates: bool | None = None
    notification_radius_m: int | None = Field(default=None, ge=100, le=50000)
    mobility_profile_relevance: bool | None = None