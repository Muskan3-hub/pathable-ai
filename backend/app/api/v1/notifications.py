from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db_session, require_csrf
from app.models import User
from app.schemas.notification import (
    NotificationListResponse,
    NotificationPreferenceResponse,
    NotificationPreferenceUpdate,
    NotificationResponse,
    UnreadCountResponse,
)
from app.services import notifications as notification_service

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _to_response(notification) -> NotificationResponse:
    return NotificationResponse(
        id=notification.id,
        user_id=notification.user_id,
        category=notification.category,
        title=notification.title,
        description=notification.description,
        report_id=notification.report_id,
        route_plan_id=notification.route_plan_id,
        latitude=float(notification.latitude) if notification.latitude is not None else None,
        longitude=float(notification.longitude) if notification.longitude is not None else None,
        is_read=notification.is_read,
        created_at=notification.created_at,
        read_at=notification.read_at,
    )


def _pref_response(pref) -> NotificationPreferenceResponse:
    return NotificationPreferenceResponse(
        nearby_obstruction_alerts=pref.nearby_obstruction_alerts,
        high_severity_alerts=pref.high_severity_alerts,
        route_change_alerts=pref.route_change_alerts,
        verification_updates=pref.verification_updates,
        notification_radius_m=pref.notification_radius_m,
        mobility_profile_relevance=pref.mobility_profile_relevance,
    )


@router.get("", response_model=NotificationListResponse)
async def list_notifications(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> NotificationListResponse:
    items = await notification_service.list_notifications(session, current_user.id)
    unread = await notification_service.unread_count(session, current_user.id)
    return NotificationListResponse(
        items=[_to_response(item) for item in items],
        total=len(items),
        unread_count=unread,
    )


@router.get("/unread-count", response_model=UnreadCountResponse)
async def unread_count(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> UnreadCountResponse:
    count = await notification_service.unread_count(session, current_user.id)
    return UnreadCountResponse(unread_count=count)


@router.patch("/{notification_id}/read", response_model=NotificationResponse)
async def mark_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    _csrf=Depends(require_csrf),
) -> NotificationResponse:
    notification = await notification_service.mark_read(session, notification_id, current_user.id)
    if notification is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    return _to_response(notification)


@router.patch("/read-all", status_code=status.HTTP_204_NO_CONTENT)
async def mark_all_read(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    _csrf=Depends(require_csrf),
) -> None:
    await notification_service.mark_all_read(session, current_user.id)


@router.delete("/{notification_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_notification(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    _csrf=Depends(require_csrf),
) -> None:
    deleted = await notification_service.delete_notification(session, notification_id, current_user.id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")


@router.get("/preferences", response_model=NotificationPreferenceResponse)
async def get_preferences(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> NotificationPreferenceResponse:
    pref = await notification_service.get_preferences(session, current_user.id)
    return _pref_response(pref)


@router.patch("/preferences", response_model=NotificationPreferenceResponse)
async def update_preferences(
    payload: NotificationPreferenceUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    _csrf=Depends(require_csrf),
) -> NotificationPreferenceResponse:
    pref = await notification_service.update_preferences(session, current_user.id, payload)
    return _pref_response(pref)