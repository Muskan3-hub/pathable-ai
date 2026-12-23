from __future__ import annotations

import hashlib
import logging
import math
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import and_, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import Notification, NotificationPreference, ObstructionReport, RoutePlan, User
from app.models.enums import VerificationStatus
from app.schemas.notification import NotificationPreferenceUpdate

logger = logging.getLogger(__name__)

NOTIFICATION_RADIUS_DEFAULT = 1000


def _haversine(lat1, lon1, lat2, lon2) -> float:
    return 6371000.0 * 2 * math.asin(
        math.sqrt(
            math.sin(math.radians(lat2 - lat1) / 2) ** 2
            + math.cos(math.radians(lat1))
            * math.cos(math.radians(lat2))
            * math.sin(math.radians(lon2 - lon1) / 2) ** 2
        )
    )


async def get_preferences(session: AsyncSession, user_id: uuid.UUID) -> NotificationPreference:
    prefs = await session.get(NotificationPreference, user_id)
    if prefs is None:
        prefs = NotificationPreference(user_id=user_id)
        session.add(prefs)
        await session.commit()
        await session.refresh(prefs)
    return prefs


async def update_preferences(
    session: AsyncSession, user_id: uuid.UUID, payload: NotificationPreferenceUpdate
) -> NotificationPreference:
    prefs = await get_preferences(session, user_id)
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(prefs, key, value)
    prefs.updated_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(prefs)
    return prefs


async def create_notification(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    category: str,
    title: str,
    description: str,
    report_id: uuid.UUID | None = None,
    route_plan_id: uuid.UUID | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    event_key: str | None = None,
) -> Notification | None:
    if event_key is not None:
        existing = await session.execute(
            select(Notification).where(Notification.event_key == event_key)
        )
        if existing.scalar_one_or_none() is not None:
            return None

    notification = Notification(
        user_id=user_id,
        category=category,
        title=title,
        description=description,
        report_id=report_id,
        route_plan_id=route_plan_id,
        latitude=Decimal(str(latitude)) if latitude is not None else None,
        longitude=Decimal(str(longitude)) if longitude is not None else None,
        event_key=event_key,
    )
    session.add(notification)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return None
    await session.refresh(notification)
    return notification


async def list_notifications(
    session: AsyncSession, user_id: uuid.UUID, limit: int = 50
) -> list[Notification]:
    result = await session.execute(
        select(Notification)
        .where(Notification.user_id == user_id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def unread_count(session: AsyncSession, user_id: uuid.UUID) -> int:
    result = await session.execute(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user_id, Notification.is_read.is_(False))
    )
    return int(result.scalar_one())


async def mark_read(session: AsyncSession, notification_id: uuid.UUID, user_id: uuid.UUID) -> Notification | None:
    notification = await session.get(Notification, notification_id)
    if notification is None or notification.user_id != user_id:
        return None
    if not notification.is_read:
        notification.is_read = True
        notification.read_at = datetime.now(UTC)
        await session.commit()
        await session.refresh(notification)
    return notification


async def mark_all_read(session: AsyncSession, user_id: uuid.UUID) -> int:
    result = await session.execute(
        select(Notification).where(Notification.user_id == user_id, Notification.is_read.is_(False))
    )
    rows = list(result.scalars().all())
    now = datetime.now(UTC)
    for row in rows:
        row.is_read = True
        row.read_at = now
    await session.commit()
    return len(rows)


async def delete_notification(session: AsyncSession, notification_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    notification = await session.get(Notification, notification_id)
    if notification is None or notification.user_id != user_id:
        return False
    await session.delete(notification)
    await session.commit()
    return True


async def affected_route_plans(
    session: AsyncSession, report: ObstructionReport, radius_m: int
) -> list[RoutePlan]:
    report_point = func.ST_SetSRID(func.ST_MakePoint(float(report.longitude), float(report.latitude)), 4326)
    origin_point = func.ST_SetSRID(func.ST_MakePoint(RoutePlan.origin_longitude, RoutePlan.origin_latitude), 4326)
    dest_point = func.ST_SetSRID(func.ST_MakePoint(RoutePlan.destination_longitude, RoutePlan.destination_latitude), 4326)
    stmt = select(RoutePlan).where(
        func.ST_DWithin(
            origin_point.cast(Geography), report_point.cast(Geography), radius_m
        )
        | func.ST_DWithin(
            dest_point.cast(Geography), report_point.cast(Geography), radius_m
        )
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


def _effective_status(report: ObstructionReport) -> VerificationStatus:
    from app.services.reports import effective_status as report_effective_status

    return report_effective_status(report)


def _is_high_severity(report: ObstructionReport) -> bool:
    return report.severity in {"high", "critical"}


def _event_category(event_type: str, report: ObstructionReport) -> str:
    status = _effective_status(report)
    if event_type == "expired":
        return "report_expired"
    if status == VerificationStatus.REJECTED:
        return "report_resolved"
    if status == VerificationStatus.VERIFIED:
        return "verification_update"
    if _is_high_severity(report):
        return "high_severity_obstruction"
    return "nearby_obstruction"


async def process_report_event(
    session: AsyncSession,
    report: ObstructionReport,
    event_type: str,
    actor_user_id: uuid.UUID | None = None,
) -> None:
    settings = get_settings()
    now = datetime.now(UTC)
    status = _effective_status(report)
    lat = float(report.latitude)
    lon = float(report.longitude)

    # Report reporter notifications for status transitions.
    reporter_events = {"created", "updated", "verified", "rejected", "expired", "resolved", "verification_update"}
    if event_type in reporter_events and report.reporter_id != actor_user_id:
        prefs = await get_preferences(session, report.reporter_id)
        category = _event_category(event_type, report)
        if category == "verification_update" and not prefs.verification_updates:
            pass
        else:
            if category == "high_severity_obstruction" and not prefs.high_severity_alerts:
                pass
            else:
                if category in {"nearby_obstruction", "high_severity_obstruction"} and not prefs.nearby_obstruction_alerts:
                    pass
                else:
                    await create_notification(
                        session,
                        user_id=report.reporter_id,
                        category=category,
                        title=_title_for(category, report),
                        description=_description_for(event_type, report, status),
                        report_id=report.id,
                        latitude=lat,
                        longitude=lon,
                        event_key=f"{event_type}:{report.id}:{report.reporter_id}:reporter",
                    )

    # Affected route users.
    radius = settings.routing_obstruction_influence_radius_m
    routes = await affected_route_plans(session, report, max(radius, 100))
    affected_users: dict[uuid.UUID, list[RoutePlan]] = {}
    for route in routes:
        affected_users.setdefault(route.user_id, []).append(route)

    for user_id, user_routes in affected_users.items():
        prefs = await get_preferences(session, user_id)
        if not prefs.route_change_alerts:
            continue
        if not prefs.mobility_profile_relevance:
            continue
        impact = "confirmed" if status == VerificationStatus.VERIFIED else "possible"
        if status in {VerificationStatus.EXPIRED, VerificationStatus.REJECTED}:
            impact = "cleared"
        for route in user_routes:
            category = "route_affected" if impact in {"confirmed", "possible"} else "accessibility_changed"
            if _is_high_severity(report) and not prefs.high_severity_alerts:
                # High-severity route impacts still respect high-severity preference.
                continue
            await create_notification(
                session,
                user_id=user_id,
                category=category,
                title=f"Route may be affected by an obstruction",
                description=(
                    f"A {report.severity} obstruction near a saved route has a {impact} impact. "
                    f"Route distance is {float(route.distance_m) if route.distance_m is not None else 'unknown'} m."
                ),
                report_id=report.id,
                route_plan_id=route.id,
                latitude=lat,
                longitude=lon,
                event_key=f"{event_type}:{report.id}:{user_id}:{route.id}:{impact}",
            )

    # High-severity broadcast to all users with high-severity alerts.
    if _is_high_severity(report) and event_type in {"created", "updated"}:
        result = await session.execute(select(User.id))
        for (user_id,) in result.all():
            prefs = await get_preferences(session, user_id)
            if not prefs.high_severity_alerts:
                continue
            await create_notification(
                session,
                user_id=user_id,
                category="high_severity_obstruction",
                title=_title_for("high_severity_obstruction", report),
                description=_description_for(event_type, report, status),
                report_id=report.id,
                latitude=lat,
                longitude=lon,
                event_key=f"{event_type}:{report.id}:{user_id}:high_severity",
            )


def _title_for(category: str, report: ObstructionReport) -> str:
    if category == "high_severity_obstruction":
        return "High-severity obstruction reported"
    if category == "nearby_obstruction":
        return "Obstruction reported nearby"
    if category == "verification_update":
        return "Obstruction verification updated"
    if category == "report_expired":
        return "Obstruction report expired"
    if category == "report_resolved":
        return "Obstruction report resolved"
    return "Obstruction update"


def _description_for(event_type: str, report: ObstructionReport, status: VerificationStatus) -> str:
    return (
        f"An obstruction report ({report.severity} severity) is now {status.value}. "
        f"Event: {event_type}."
    )


async def process_expired_reports(session: AsyncSession) -> int:
    from app.services.verification import expire_overdue_reports

    now = datetime.now(UTC)
    # Find reports that became expired in this sweep before updating status.
    result = await session.execute(
        select(ObstructionReport).where(
            ObstructionReport.verification_status.in_(
                [VerificationStatus.PENDING.value, VerificationStatus.VERIFIED.value]
            ),
            ObstructionReport.expires_at.is_not(None),
            ObstructionReport.expires_at <= now,
        )
    )
    expired_reports = list(result.scalars().all())
    count = await expire_overdue_reports(session)
    for report in expired_reports:
        # Reload with updated status.
        report.verification_status = VerificationStatus.EXPIRED.value
        await process_report_event(session, report, "expired")
    return count


async def try_advisory_lock(session: AsyncSession, key: int) -> bool:
    result = await session.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": key})
    return bool(result.scalar())


async def geographic_impact_summary(session: AsyncSession, latitude: float, longitude: float, radius_m: int) -> dict[str, Any]:
    report_point = func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), 4326)
    stmt = select(ObstructionReport).where(
        func.ST_DWithin(
            ObstructionReport.location.cast(Geography),
            report_point.cast(Geography),
            radius_m,
        )
    )
    result = await session.execute(stmt)
    reports = list(result.scalars().all())
    return {
        "report_count": len(reports),
        "high_severity_count": sum(1 for r in reports if r.severity in {"high", "critical"}),
        "verified_count": sum(1 for r in reports if r.verification_status == "verified"),
        "radius_m": radius_m,
    }