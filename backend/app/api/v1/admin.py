"""Moderator and administrator endpoints. Not available to ordinary users."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin, require_csrf, require_moderator
from app.db.session import get_db_session
from app.models import User
from app.schemas.admin import (
    AIAnalyticsResponse,
    AccessibilityAnalyticsResponse,
    AdminUserListResponse,
    AdminUserResponse,
    CommunityAnalyticsResponse,
    OverviewResponse,
    ReportsAnalyticsResponse,
    RoleUpdateRequest,
    RoutingAnalyticsResponse,
    StatusUpdateRequest,
    UsersAnalyticsResponse,
)
from app.schemas.trust import (
    AdminReportDetail,
    AdminReportListResponse,
    ModerationFlagRequest,
    ModerationNoteRequest,
    ModerationResolveRequest,
    VotingPatternsResponse,
)
from app.services import admin_analytics as admin_analytics_service
from app.services import moderation as moderation_service
from app.services import reports as report_service

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/reports", response_model=AdminReportListResponse)
async def list_admin_reports(
    filter_name: Literal["suspicious", "flagged", "disputed", "all"] = Query(
        default="suspicious", alias="filter"
    ),
    _: User = Depends(require_moderator),
    session: AsyncSession = Depends(get_db_session),
) -> AdminReportListResponse:
    items = await moderation_service.list_admin_reports(
        session, filter_name=filter_name
    )
    return AdminReportListResponse(items=items, total=len(items))


@router.get("/reports/{report_id}", response_model=AdminReportDetail)
async def get_admin_report(
    report_id: uuid.UUID,
    _: User = Depends(require_moderator),
    session: AsyncSession = Depends(get_db_session),
) -> AdminReportDetail:
    try:
        return await moderation_service.get_admin_report(session, report_id)
    except report_service.ReportNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )


@router.post(
    "/reports/{report_id}/flag",
    response_model=AdminReportDetail,
    dependencies=[Depends(require_csrf)],
)
async def flag_report(
    report_id: uuid.UUID,
    payload: ModerationFlagRequest,
    actor: User = Depends(require_moderator),
    session: AsyncSession = Depends(get_db_session),
) -> AdminReportDetail:
    try:
        return await moderation_service.flag_report(
            session, report_id, actor, payload.reason
        )
    except report_service.ReportNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    except moderation_service.ReportAlreadyFlaggedError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This report is already flagged for review.",
        )


@router.post(
    "/reports/{report_id}/note",
    response_model=AdminReportDetail,
    dependencies=[Depends(require_csrf)],
)
async def add_moderation_note(
    report_id: uuid.UUID,
    payload: ModerationNoteRequest,
    actor: User = Depends(require_moderator),
    session: AsyncSession = Depends(get_db_session),
) -> AdminReportDetail:
    try:
        return await moderation_service.add_note(
            session, report_id, actor, payload.note
        )
    except report_service.ReportNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )


@router.post(
    "/reports/{report_id}/resolve",
    response_model=AdminReportDetail,
    dependencies=[Depends(require_csrf)],
)
async def resolve_report(
    report_id: uuid.UUID,
    payload: ModerationResolveRequest,
    actor: User = Depends(require_moderator),
    session: AsyncSession = Depends(get_db_session),
) -> AdminReportDetail:
    try:
        return await moderation_service.resolve_report(
            session,
            report_id,
            actor,
            payload.resolution,
            payload.note,
        )
    except report_service.ReportNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )


@router.get("/voting-patterns", response_model=VotingPatternsResponse)
async def voting_patterns(
    _: User = Depends(require_moderator),
    session: AsyncSession = Depends(get_db_session),
) -> VotingPatternsResponse:
    return await moderation_service.voting_patterns(session)


@router.get("/analytics/overview", response_model=OverviewResponse)
async def analytics_overview(
    _: User = Depends(require_moderator),
    session: AsyncSession = Depends(get_db_session),
) -> OverviewResponse:
    return OverviewResponse(**(await admin_analytics_service.overview(session)))


@router.get("/analytics/reports", response_model=ReportsAnalyticsResponse)
async def analytics_reports(
    days: int = Query(default=30, ge=1, le=365),
    _: User = Depends(require_moderator),
    session: AsyncSession = Depends(get_db_session),
) -> ReportsAnalyticsResponse:
    return ReportsAnalyticsResponse(**(await admin_analytics_service.reports_analytics(session, days)))


@router.get("/analytics/users", response_model=UsersAnalyticsResponse)
async def analytics_users(
    _: User = Depends(require_moderator),
    session: AsyncSession = Depends(get_db_session),
) -> UsersAnalyticsResponse:
    return UsersAnalyticsResponse(**(await admin_analytics_service.users_analytics(session)))


@router.get("/analytics/ai", response_model=AIAnalyticsResponse)
async def analytics_ai(
    _: User = Depends(require_moderator),
    session: AsyncSession = Depends(get_db_session),
) -> AIAnalyticsResponse:
    return AIAnalyticsResponse(**(await admin_analytics_service.ai_analytics(session)))


@router.get("/analytics/accessibility", response_model=AccessibilityAnalyticsResponse)
async def analytics_accessibility(
    _: User = Depends(require_moderator),
    session: AsyncSession = Depends(get_db_session),
) -> AccessibilityAnalyticsResponse:
    return AccessibilityAnalyticsResponse(**(await admin_analytics_service.accessibility_analytics(session)))


@router.get("/analytics/routing", response_model=RoutingAnalyticsResponse)
async def analytics_routing(
    _: User = Depends(require_moderator),
    session: AsyncSession = Depends(get_db_session),
) -> RoutingAnalyticsResponse:
    return RoutingAnalyticsResponse(**(await admin_analytics_service.routing_analytics(session)))


@router.get("/analytics/community", response_model=CommunityAnalyticsResponse)
async def analytics_community(
    _: User = Depends(require_moderator),
    session: AsyncSession = Depends(get_db_session),
) -> CommunityAnalyticsResponse:
    return CommunityAnalyticsResponse(**(await admin_analytics_service.community_analytics(session)))


@router.get("/users", response_model=AdminUserListResponse)
async def admin_list_users(
    q: str | None = Query(default=None),
    role: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> AdminUserListResponse:
    user_rows, total = await admin_analytics_service.list_users_with_counts(
        session, q, role, is_active, offset, limit
    )
    items = [
        AdminUserResponse(
            id=row["id"],
            full_name=row["full_name"],
            email=row["email"],
            role=row["role"],
            is_active=row["is_active"],
            created_at=row["created_at"],
            report_count=row["report_count"],
            verification_count=row["verification_count"],
        )
        for row in user_rows
    ]
    return AdminUserListResponse(items=items, total=total, offset=offset, limit=limit)


@router.get("/users/{user_id}", response_model=AdminUserResponse)
async def admin_get_user(
    user_id: uuid.UUID,
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> AdminUserResponse:
    detail = await admin_analytics_service.get_user_detail(session, user_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return AdminUserResponse(
        id=uuid.UUID(detail["id"]),
        full_name=detail["full_name"],
        email=detail["email"],
        role=detail["role"],
        is_active=detail["is_active"],
        created_at=datetime.fromisoformat(detail["created_at"]),
        report_count=detail["report_count"],
        verification_count=detail["verification_count"],
    )


@router.patch("/users/{user_id}/role", response_model=AdminUserResponse, dependencies=[Depends(require_csrf)])
async def admin_update_role(
    user_id: uuid.UUID,
    payload: RoleUpdateRequest,
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> AdminUserResponse:
    user = await admin_analytics_service.update_user_role(session, user_id, payload.role, actor)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    detail = await admin_analytics_service.get_user_detail(session, user.id)
    return AdminUserResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        report_count=detail["report_count"] if detail else 0,
        verification_count=detail["verification_count"] if detail else 0,
    )


@router.patch("/users/{user_id}/status", response_model=AdminUserResponse, dependencies=[Depends(require_csrf)])
async def admin_update_status(
    user_id: uuid.UUID,
    payload: StatusUpdateRequest,
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> AdminUserResponse:
    user = await admin_analytics_service.update_user_status(session, user_id, payload.is_active, actor)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    detail = await admin_analytics_service.get_user_detail(session, user.id)
    return AdminUserResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        report_count=detail["report_count"] if detail else 0,
        verification_count=detail["verification_count"] if detail else 0,
    )
