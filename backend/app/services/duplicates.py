"""PostGIS duplicate report detection and duplicate-signal counting."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, selectinload

from app.core.config import get_settings
from app.models import ObstructionReport
from app.models.enums import Severity, VerificationStatus
from app.schemas.trust import (
    DuplicateReportItem,
    DuplicateReportListResponse,
    TrustCategory,
)
from app.services.reports import effective_status


async def find_duplicates(
    session: AsyncSession,
    *,
    category_id: uuid.UUID,
    latitude: float,
    longitude: float,
    radius_m: int | None = None,
    exclude_report_id: uuid.UUID | None = None,
    now: datetime | None = None,
) -> DuplicateReportListResponse:
    settings = get_settings()
    moment = now or datetime.now(UTC)
    radius = radius_m if radius_m is not None else settings.duplicate_radius_m
    if radius < 1 or radius > settings.duplicate_max_radius_m:
        raise ValueError(
            f"Duplicate radius must be between 1 and {settings.duplicate_max_radius_m} m."
        )
    cutoff = moment - timedelta(hours=settings.duplicate_time_window_hours)
    point_geography = func.geography(
        func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), 4326)
    )
    location_geography = func.geography(ObstructionReport.location)
    distance = func.ST_Distance(location_geography, point_geography).label("distance_m")

    conditions = [
        ObstructionReport.category_id == category_id,
        ObstructionReport.created_at >= cutoff,
        ObstructionReport.verification_status.in_(
            [
                VerificationStatus.PENDING.value,
                VerificationStatus.VERIFIED.value,
            ]
        ),
        or_(
            ObstructionReport.expires_at.is_(None),
            ObstructionReport.expires_at > moment,
        ),
        # Uses the GiST index through the geography distance operator.
        func.ST_DWithin(location_geography, point_geography, float(radius)),
    ]
    if exclude_report_id is not None:
        conditions.append(ObstructionReport.id != exclude_report_id)

    result = await session.execute(
        select(ObstructionReport, distance)
        .where(*conditions)
        .options(selectinload(ObstructionReport.category))
        .order_by(distance.asc(), ObstructionReport.created_at.desc())
        .limit(20)
        .execution_options(populate_existing=True)
    )
    items: list[DuplicateReportItem] = []
    for report, distance_value in result.all():
        status_value = effective_status(report, moment)
        if status_value not in (
            VerificationStatus.PENDING,
            VerificationStatus.VERIFIED,
        ):
            continue
        age_hours = max(
            0.0,
            (moment - report.created_at).total_seconds() / 3600.0,
        )
        items.append(
            DuplicateReportItem(
                id=report.id,
                category=TrustCategory.model_validate(report.category),
                description=report.description or "",
                latitude=float(report.latitude),
                longitude=float(report.longitude),
                severity=Severity(report.severity),
                verification_status=status_value,
                created_at=report.created_at,
                expires_at=report.expires_at,
                distance_m=round(max(0.0, float(distance_value)), 1),
                age_hours=round(age_hours, 1),
            )
        )
    return DuplicateReportListResponse(
        category_id=category_id,
        latitude=latitude,
        longitude=longitude,
        radius_m=radius,
        time_window_hours=settings.duplicate_time_window_hours,
        items=items,
    )


async def attach_duplicate_counts(
    session: AsyncSession,
    reports: list[ObstructionReport],
    now: datetime | None = None,
) -> None:
    """Set `_duplicate_count` on each report for the credibility score."""
    if not reports:
        return
    settings = get_settings()
    moment = now or datetime.now(UTC)
    cutoff = moment - timedelta(hours=settings.duplicate_time_window_hours)
    ids = [report.id for report in reports]
    source = aliased(ObstructionReport)
    other = aliased(ObstructionReport)
    conditions = [
        other.category_id == source.category_id,
        other.id != source.id,
        other.created_at >= cutoff,
        other.verification_status.in_(
            [
                VerificationStatus.PENDING.value,
                VerificationStatus.VERIFIED.value,
            ]
        ),
        or_(other.expires_at.is_(None), other.expires_at > moment),
        func.ST_DWithin(
            func.geography(other.location),
            func.geography(source.location),
            float(settings.duplicate_radius_m),
        ),
    ]
    rows = (
        await session.execute(
            select(source.id, func.count(other.id))
            .select_from(source)
            .join(other, and_(*conditions))
            .where(source.id.in_(ids))
            .group_by(source.id)
        )
    ).all()
    counts = {row[0]: int(row[1]) for row in rows}
    for report in reports:
        setattr(report, "_duplicate_count", counts.get(report.id, 0))
