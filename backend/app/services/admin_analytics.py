from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AdminAuditLog,
    User,
    ImageDetection,
    Notification,
    ObstructionCategory,
    ObstructionReport,
    ReportImage,
    ReportImageAnalysis,
    ReportVerification,
    ReportVote,
    RoutePlan,
    User,
)
from app.models.enums import VerificationStatus


async def overview(session: AsyncSession) -> dict[str, Any]:
    now = datetime.now(UTC)
    thirty_days_ago = now - timedelta(days=30)

    total_users = int((await session.execute(select(func.count()).select_from(User))).scalar_one())
    active_users = int((await session.execute(select(func.count()).select_from(User).where(User.is_active.is_(True)))).scalar_one())

    total_reports = int((await session.execute(select(func.count()).select_from(ObstructionReport))).scalar_one())
    verified = int((await session.execute(select(func.count()).select_from(ObstructionReport).where(ObstructionReport.verification_status == VerificationStatus.VERIFIED.value))).scalar_one())
    pending = int((await session.execute(select(func.count()).select_from(ObstructionReport).where(ObstructionReport.verification_status == VerificationStatus.PENDING.value))).scalar_one())
    rejected = int((await session.execute(select(func.count()).select_from(ObstructionReport).where(ObstructionReport.verification_status == VerificationStatus.REJECTED.value))).scalar_one())
    expired = int((await session.execute(select(func.count()).select_from(ObstructionReport).where(ObstructionReport.verification_status == VerificationStatus.EXPIRED.value))).scalar_one())

    reports_by_category = [
        {"category": name, "count": int(count)}
        for name, count in (
            await session.execute(
                select(ObstructionCategory.name, func.count(ObstructionReport.id))
                .join(ObstructionReport, ObstructionReport.category_id == ObstructionCategory.id, isouter=True)
                .group_by(ObstructionCategory.name)
                .order_by(func.count(ObstructionReport.id).desc())
            )
        ).all()
    ]

    reports_by_severity = [
        {"severity": severity, "count": int(count)}
        for severity, count in (
            await session.execute(
                select(ObstructionReport.severity, func.count())
                .group_by(ObstructionReport.severity)
                .order_by(ObstructionReport.severity)
            )
        ).all()
    ]

    ai_analyses = int((await session.execute(select(func.count()).select_from(ReportImageAnalysis))).scalar_one())
    verifications = int((await session.execute(select(func.count()).select_from(ReportVerification))).scalar_one())
    votes = int((await session.execute(select(func.count()).select_from(ReportVote))).scalar_one())
    route_plans = int((await session.execute(select(func.count()).select_from(RoutePlan))).scalar_one())
    notifications = int((await session.execute(select(func.count()).select_from(Notification))).scalar_one())
    unread_notifications = int((await session.execute(select(func.count()).select_from(Notification).where(Notification.is_read.is_(False)))).scalar_one())

    recent_reports = int((await session.execute(select(func.count()).select_from(ObstructionReport).where(ObstructionReport.created_at >= thirty_days_ago))).scalar_one())

    return {
        "users": {"total": total_users, "active": active_users},
        "reports": {
            "total": total_reports,
            "verified": verified,
            "pending": pending,
            "rejected": rejected,
            "expired": expired,
            "last_30_days": recent_reports,
        },
        "reports_by_category": reports_by_category,
        "reports_by_severity": reports_by_severity,
        "ai": {"analyses": ai_analyses},
        "community": {"verifications": verifications, "votes": votes},
        "routes": {"total": route_plans},
        "notifications": {"total": notifications, "unread": unread_notifications},
    }


async def reports_analytics(session: AsyncSession, days: int = 30) -> dict[str, Any]:
    now = datetime.now(UTC)
    start = now - timedelta(days=days)
    daily = [
        {"date": str(day), "count": int(count)}
        for day, count in (
            await session.execute(
                select(func.date(ObstructionReport.created_at), func.count())
                .where(ObstructionReport.created_at >= start)
                .group_by(func.date(ObstructionReport.created_at))
                .order_by(func.date(ObstructionReport.created_at))
            )
        ).all()
    ]
    high_severity_locations = [
        {"latitude": float(lat), "longitude": float(lon), "count": int(count)}
        for lat, lon, count in (
            await session.execute(
                select(ObstructionReport.latitude, ObstructionReport.longitude, func.count())
                .where(ObstructionReport.severity.in_(["high", "critical"]))
                .group_by(ObstructionReport.latitude, ObstructionReport.longitude)
                .order_by(func.count().desc())
                .limit(25)
            )
        ).all()
    ]
    return {"days": days, "daily": daily, "high_severity_locations": high_severity_locations}


async def users_analytics(session: AsyncSession) -> dict[str, Any]:
    by_role = [
        {"role": role, "count": int(count)}
        for role, count in (
            await session.execute(select(User.role, func.count()).group_by(User.role))
        ).all()
    ]
    top_reporters = [
        {"user_id": str(user_id), "full_name": full_name, "report_count": int(count)}
        for user_id, full_name, count in (
            await session.execute(
                select(User.id, User.full_name, func.count(ObstructionReport.id))
                .join(ObstructionReport, ObstructionReport.reporter_id == User.id)
                .group_by(User.id, User.full_name)
                .order_by(func.count(ObstructionReport.id).desc())
                .limit(10)
            )
        ).all()
    ]
    return {"by_role": by_role, "top_reporters": top_reporters}


async def ai_analytics(session: AsyncSession) -> dict[str, Any]:
    total_images = int((await session.execute(select(func.count()).select_from(ReportImage))).scalar_one())
    total_analyses = int((await session.execute(select(func.count()).select_from(ReportImageAnalysis))).scalar_one())
    detection_total = int((await session.execute(select(func.count()).select_from(ImageDetection))).scalar_one())
    by_class = [
        {"obstruction_class": cls, "count": int(count)}
        for cls, count in (
            await session.execute(
                select(ImageDetection.obstruction_class, func.count())
                .group_by(ImageDetection.obstruction_class)
                .order_by(func.count().desc())
            )
        ).all()
    ]
    by_raw_label = [
        {"raw_label": label, "count": int(count)}
        for label, count in (
            await session.execute(
                select(ImageDetection.raw_label, func.count())
                .group_by(ImageDetection.raw_label)
                .order_by(func.count().desc())
                .limit(20)
            )
        ).all()
    ]
    return {
        "images": total_images,
        "analyses": total_analyses,
        "images_without_analysis": max(0, total_images - total_analyses),
        "detections": detection_total,
        "by_obstruction_class": by_class,
        "by_raw_label": by_raw_label,
        "model_note": "Generic COCO detections are not trained obstruction detections.",
    }


async def accessibility_analytics(session: AsyncSession) -> dict[str, Any]:
    # No persisted assessments; summarize obstruction-based concerns.
    counts_by_category = [
        {"category": name, "count": int(count)}
        for name, count in (
            await session.execute(
                select(ObstructionCategory.name, func.count(ObstructionReport.id))
                .join(ObstructionReport, ObstructionReport.category_id == ObstructionCategory.id, isouter=True)
                .group_by(ObstructionCategory.name)
                .order_by(func.count(ObstructionReport.id).desc())
            )
        ).all()
    ]
    return {
        "report_categories": counts_by_category,
        "note": "Accessibility assessments are computed on demand; unknown areas remain distinct from accessible areas.",
    }


async def routing_analytics(session: AsyncSession) -> dict[str, Any]:
    total = int((await session.execute(select(func.count()).select_from(RoutePlan))).scalar_one())
    successful = int((await session.execute(select(func.count()).select_from(RoutePlan).where(RoutePlan.status == "completed"))).scalar_one())
    failed = int((await session.execute(select(func.count()).select_from(RoutePlan).where(RoutePlan.status == "failed"))).scalar_one())
    by_profile = [
        {"profile": profile, "count": int(count)}
        for profile, count in (
            await session.execute(select(RoutePlan.mobility_profile, func.count()).group_by(RoutePlan.mobility_profile))
        ).all()
    ]
    by_optimization = [
        {"optimization": opt, "count": int(count)}
        for opt, count in (
            await session.execute(select(RoutePlan.optimization, func.count()).group_by(RoutePlan.optimization))
        ).all()
    ]
    common_failures = [
        {"error": error, "count": int(count)}
        for error, count in (
            await session.execute(
                select(RoutePlan.error_detail, func.count())
                .where(RoutePlan.status == "failed")
                .group_by(RoutePlan.error_detail)
                .order_by(func.count().desc())
            )
        ).all()
    ]
    return {
        "total": total,
        "successful": successful,
        "failed": failed,
        "by_profile": by_profile,
        "by_optimization": by_optimization,
        "common_failures": common_failures,
    }


async def community_analytics(session: AsyncSession) -> dict[str, Any]:
    verifications_total = int((await session.execute(select(func.count()).select_from(ReportVerification))).scalar_one())
    by_result = [
        {"result": result, "count": int(count)}
        for result, count in (
            await session.execute(select(ReportVerification.verification_result, func.count()).group_by(ReportVerification.verification_result))
        ).all()
    ]
    votes_total = int((await session.execute(select(func.count()).select_from(ReportVote))).scalar_one())
    by_vote = [
        {"vote_type": vtype, "count": int(count)}
        for vtype, count in (
            await session.execute(select(ReportVote.vote_type, func.count()).group_by(ReportVote.vote_type))
        ).all()
    ]
    return {
        "verifications": verifications_total,
        "verifications_by_result": by_result,
        "votes": votes_total,
        "votes_by_type": by_vote,
    }


async def list_users(
    session: AsyncSession, q: str | None, role: str | None, is_active: bool | None, offset: int, limit: int
) -> tuple[list[User], int]:
    conditions = []
    if q:
        conditions.append(User.full_name.ilike(f"%{q}%") | User.email.ilike(f"%{q}%"))
    if role:
        conditions.append(User.role == role)
    if is_active is not None:
        conditions.append(User.is_active.is_(is_active))
    total = int((await session.execute(select(func.count()).select_from(User).where(*conditions))).scalar_one())
    result = await session.execute(
        select(User).where(*conditions).order_by(User.created_at.desc()).offset(offset).limit(limit)
    )
    return list(result.scalars().all()), total


async def list_users_with_counts(
    session: AsyncSession,
    q: str | None,
    role: str | None,
    is_active: bool | None,
    offset: int,
    limit: int,
) -> tuple[list[dict[str, Any]], int]:
    """List users with report and verification counts in one query."""
    conditions = []
    if q:
        conditions.append(User.full_name.ilike(f"%{q}%") | User.email.ilike(f"%{q}%"))
    if role:
        conditions.append(User.role == role)
    if is_active is not None:
        conditions.append(User.is_active.is_(is_active))

    total = int(
        (
            await session.execute(
                select(func.count()).select_from(User).where(*conditions)
            )
        ).scalar_one()
    )

    report_counts = (
        select(
            ObstructionReport.reporter_id.label("user_id"),
            func.count(ObstructionReport.id).label("report_count"),
        )
        .group_by(ObstructionReport.reporter_id)
        .subquery()
    )
    verification_counts = (
        select(
            ReportVerification.verifier_id.label("user_id"),
            func.count(ReportVerification.id).label("verification_count"),
        )
        .group_by(ReportVerification.verifier_id)
        .subquery()
    )

    result = await session.execute(
        select(
            User,
            func.coalesce(report_counts.c.report_count, 0),
            func.coalesce(verification_counts.c.verification_count, 0),
        )
        .outerjoin(
            report_counts,
            report_counts.c.user_id == User.id,
        )
        .outerjoin(
            verification_counts,
            verification_counts.c.user_id == User.id,
        )
        .where(*conditions)
        .order_by(User.created_at.desc())
        .offset(offset)
        .limit(limit)
    )

    items: list[dict[str, Any]] = []
    for user, report_count, verification_count in result.all():
        items.append(
            {
                "id": user.id,
                "full_name": user.full_name,
                "email": user.email,
                "role": user.role,
                "is_active": user.is_active,
                "created_at": user.created_at,
                "report_count": int(report_count or 0),
                "verification_count": int(verification_count or 0),
            }
        )
    return items, total


async def get_user_detail(session: AsyncSession, user_id: uuid.UUID) -> dict[str, Any] | None:
    user = await session.get(User, user_id)
    if user is None:
        return None
    report_count = int((await session.execute(select(func.count()).select_from(ObstructionReport).where(ObstructionReport.reporter_id == user_id))).scalar_one())
    verification_count = int((await session.execute(select(func.count()).select_from(ReportVerification).where(ReportVerification.verifier_id == user_id))).scalar_one())
    return {
        "id": str(user.id),
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat(),
        "report_count": report_count,
        "verification_count": verification_count,
    }


async def update_user_role(session: AsyncSession, user_id: uuid.UUID, role: str, actor: User) -> User | None:
    user = await session.get(User, user_id)
    if user is None:
        return None
    previous = user.role
    user.role = role
    session.add(AdminAuditLog(actor_id=actor.id, target_user_id=user.id, action="role_change", details=f"{previous} -> {role}"))
    await session.commit()
    await session.refresh(user)
    return user


async def update_user_status(session: AsyncSession, user_id: uuid.UUID, is_active: bool, actor: User) -> User | None:
    user = await session.get(User, user_id)
    if user is None:
        return None
    previous = user.is_active
    user.is_active = is_active
    session.add(AdminAuditLog(actor_id=actor.id, target_user_id=user.id, action="status_change", details=f"{previous} -> {is_active}"))
    await session.commit()
    await session.refresh(user)
    return user