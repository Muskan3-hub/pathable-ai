"""Spatial queries for the interactive map and nearby discovery.

All coordinates use SRID 4326. Bounding-box filters use ST_Intersects with
ST_MakeEnvelope. Nearby queries prefilter with the GiST-indexed envelope, then
use ST_DWithin and ST_Distance on geography for accurate metre distances.
"""
from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import ObstructionReport, ReportImage
from app.models.enums import Severity, VerificationStatus
from app.schemas.map import (
    MapObstructionResponse,
    NearbyObstructionResponse,
)
from app.schemas.report import CategoryResponse
from app.services.reports import (
    BoundingBox,
    effective_status,
    effective_status_column,
)

MAP_DESCRIPTION_LIMIT = 180
METERS_PER_DEGREE_LATITUDE = 111_320.0


def short_description(value: str | None) -> str:
    cleaned = " ".join((value or "").split())
    if len(cleaned) <= MAP_DESCRIPTION_LIMIT:
        return cleaned
    return cleaned[: MAP_DESCRIPTION_LIMIT - 1].rstrip() + "…"


def _status_conditions(
    now: datetime,
    *,
    status: VerificationStatus | None,
    active_only: bool,
) -> list:
    conditions = []
    status_column = effective_status_column(now)
    if active_only:
        conditions.append(
            status_column.in_(
                [
                    VerificationStatus.PENDING.value,
                    VerificationStatus.VERIFIED.value,
                ]
            )
        )
    if status is not None:
        conditions.append(status_column == status.value)
    return conditions


def _filter_conditions(
    now: datetime,
    *,
    category_id: uuid.UUID | None,
    severity: Severity | None,
    status: VerificationStatus | None,
    active_only: bool,
) -> list:
    conditions = _status_conditions(now, status=status, active_only=active_only)
    if category_id is not None:
        conditions.append(ObstructionReport.category_id == category_id)
    if severity is not None:
        conditions.append(ObstructionReport.severity == severity.value)
    return conditions


def _has_image_expression():
    return exists(
        select(ReportImage.id)
        .where(ReportImage.report_id == ObstructionReport.id)
        .correlate(ObstructionReport)
    ).label("has_image")


def _to_response(
    report: ObstructionReport,
    has_image: bool,
    now: datetime,
) -> MapObstructionResponse:
    status_value = effective_status(report, now)
    return MapObstructionResponse(
        id=report.id,
        category=CategoryResponse.model_validate(report.category),
        description=short_description(report.description),
        latitude=float(report.latitude),
        longitude=float(report.longitude),
        severity=Severity(report.severity),
        verification_status=status_value,
        is_active=status_value
        in (VerificationStatus.PENDING, VerificationStatus.VERIFIED),
        has_image=bool(has_image),
        created_at=report.created_at,
        expires_at=report.expires_at,
    )


async def list_map_obstructions(
    session: AsyncSession,
    *,
    bbox: BoundingBox,
    category_id: uuid.UUID | None = None,
    severity: Severity | None = None,
    status: VerificationStatus | None = None,
    active_only: bool = True,
    page: int = 1,
    page_size: int = 100,
) -> tuple[list[MapObstructionResponse], int]:
    now = datetime.now(UTC)
    conditions = _filter_conditions(
        now,
        category_id=category_id,
        severity=severity,
        status=status,
        active_only=active_only,
    )
    conditions.append(
        func.ST_Intersects(
            ObstructionReport.location,
            func.ST_MakeEnvelope(
                bbox.min_lon,
                bbox.min_lat,
                bbox.max_lon,
                bbox.max_lat,
                4326,
            ),
        )
    )

    total = int(
        (
            await session.execute(
                select(func.count())
                .select_from(ObstructionReport)
                .where(*conditions)
            )
        ).scalar_one()
    )
    has_image = _has_image_expression()
    result = await session.execute(
        select(ObstructionReport, has_image)
        .where(*conditions)
        .options(selectinload(ObstructionReport.category))
        .order_by(
            ObstructionReport.created_at.desc(),
            ObstructionReport.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
        .execution_options(populate_existing=True)
    )
    items = [
        _to_response(report, bool(image_flag), now)
        for report, image_flag in result.all()
    ]
    return items, total


def _degree_window(
    latitude: float,
    longitude: float,
    radius_m: float,
) -> tuple[float, float, float, float]:
    lat_delta = radius_m / METERS_PER_DEGREE_LATITUDE
    cos_lat = max(math.cos(math.radians(latitude)), 0.01)
    lon_delta = radius_m / (METERS_PER_DEGREE_LATITUDE * cos_lat)
    min_lat = max(-90.0, latitude - lat_delta)
    max_lat = min(90.0, latitude + lat_delta)
    min_lon = max(-180.0, longitude - lon_delta)
    max_lon = min(180.0, longitude + lon_delta)
    return min_lon, min_lat, max_lon, max_lat


async def list_nearby_obstructions(
    session: AsyncSession,
    *,
    latitude: float,
    longitude: float,
    radius_m: int,
    category_id: uuid.UUID | None = None,
    severity: Severity | None = None,
    status: VerificationStatus | None = None,
    active_only: bool = True,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[NearbyObstructionResponse], int]:
    now = datetime.now(UTC)
    conditions = _filter_conditions(
        now,
        category_id=category_id,
        severity=severity,
        status=status,
        active_only=active_only,
    )

    min_lon, min_lat, max_lon, max_lat = _degree_window(
        latitude, longitude, float(radius_m)
    )
    # The envelope condition uses the GiST index on location. ST_DWithin on
    # geography applies the exact metre radius.
    conditions.append(
        func.ST_Intersects(
            ObstructionReport.location,
            func.ST_MakeEnvelope(min_lon, min_lat, max_lon, max_lat, 4326),
        )
    )
    point_geometry = func.ST_SetSRID(
        func.ST_MakePoint(longitude, latitude), 4326
    )
    location_geography = func.geography(ObstructionReport.location)
    point_geography = func.geography(point_geometry)
    conditions.append(
        func.ST_DWithin(location_geography, point_geography, radius_m)
    )

    total = int(
        (
            await session.execute(
                select(func.count())
                .select_from(ObstructionReport)
                .where(*conditions)
            )
        ).scalar_one()
    )
    has_image = _has_image_expression()
    distance = func.ST_Distance(
        location_geography, point_geography
    ).label("distance_m")
    result = await session.execute(
        select(ObstructionReport, has_image, distance)
        .where(*conditions)
        .options(selectinload(ObstructionReport.category))
        .order_by(
            distance.asc(),
            ObstructionReport.created_at.desc(),
            ObstructionReport.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
        .execution_options(populate_existing=True)
    )

    items: list[NearbyObstructionResponse] = []
    for report, image_flag, distance_value in result.all():
        base = _to_response(report, bool(image_flag), now)
        items.append(
            NearbyObstructionResponse(
                **base.model_dump(),
                distance_m=round(max(0.0, float(distance_value)), 1),
            )
        )
    return items, total
