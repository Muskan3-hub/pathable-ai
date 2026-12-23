from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class OverviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    users: dict[str, Any]
    reports: dict[str, Any]
    reports_by_category: list[dict[str, Any]]
    reports_by_severity: list[dict[str, Any]]
    ai: dict[str, Any]
    community: dict[str, Any]
    routes: dict[str, Any]
    notifications: dict[str, Any]


class ReportsAnalyticsResponse(BaseModel):
    days: int
    daily: list[dict[str, Any]]
    high_severity_locations: list[dict[str, Any]]


class UsersAnalyticsResponse(BaseModel):
    by_role: list[dict[str, Any]]
    top_reporters: list[dict[str, Any]]


class AIAnalyticsResponse(BaseModel):
    images: int
    analyses: int
    images_without_analysis: int
    detections: int
    by_obstruction_class: list[dict[str, Any]]
    by_raw_label: list[dict[str, Any]]
    model_note: str


class AccessibilityAnalyticsResponse(BaseModel):
    report_categories: list[dict[str, Any]]
    note: str


class RoutingAnalyticsResponse(BaseModel):
    total: int
    successful: int
    failed: int
    by_profile: list[dict[str, Any]]
    by_optimization: list[dict[str, Any]]
    common_failures: list[dict[str, Any]]


class CommunityAnalyticsResponse(BaseModel):
    verifications: int
    verifications_by_result: list[dict[str, Any]]
    votes: int
    votes_by_type: list[dict[str, Any]]


class AdminUserResponse(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime
    report_count: int = 0
    verification_count: int = 0


class AdminUserListResponse(BaseModel):
    items: list[AdminUserResponse]
    total: int
    offset: int
    limit: int


class RoleUpdateRequest(BaseModel):
    role: str = Field(pattern="^(user|moderator|admin)$")


class StatusUpdateRequest(BaseModel):
    is_active: bool