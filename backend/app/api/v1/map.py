from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.v1.reports import get_bounding_box
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.models import User
from app.models.enums import Severity, VerificationStatus
from app.schemas.map import (
    MapObstructionListResponse,
    NearbyObstructionListResponse,
)
from app.services import map as map_service
from app.services.reports import BoundingBox

router = APIRouter(prefix="/map", tags=["map"])

MAX_BBOX_PAGE_SIZE = 200
MAX_NEARBY_PAGE_SIZE = 100


def _paginated(items: list, total: int, page: int, page_size: int) -> dict:
    pages = math.ceil(total / page_size) if total else 0
    return {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": pages,
    }


@router.get("/obstructions", response_model=MapObstructionListResponse)
async def list_map_obstructions(
    bbox: BoundingBox | None = Depends(get_bounding_box),
    category_id: uuid.UUID | None = None,
    severity: Severity | None = None,
    status_filter: VerificationStatus | None = Query(default=None, alias="status"),
    active_only: bool = Query(default=True),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=MAX_BBOX_PAGE_SIZE),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> MapObstructionListResponse:
    if bbox is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide min_lon, min_lat, max_lon and max_lat.",
        )
    items, total = await map_service.list_map_obstructions(
        session,
        bbox=bbox,
        category_id=category_id,
        severity=severity,
        status=status_filter,
        active_only=active_only,
        page=page,
        page_size=page_size,
    )
    return MapObstructionListResponse(
        **_paginated(items, total, page, page_size)
    )


@router.get("/nearby", response_model=NearbyObstructionListResponse)
async def list_nearby_obstructions(
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    radius_m: int | None = Query(default=None, ge=1),
    category_id: uuid.UUID | None = None,
    severity: Severity | None = None,
    status_filter: VerificationStatus | None = Query(default=None, alias="status"),
    active_only: bool = Query(default=True),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=MAX_NEARBY_PAGE_SIZE),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> NearbyObstructionListResponse:
    if not math.isfinite(lat) or not math.isfinite(lon):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Coordinates must be finite numbers.",
        )
    effective_radius = (
        radius_m if radius_m is not None else settings.map_default_radius_m
    )
    if effective_radius > settings.map_max_radius_m:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "radius_m must be between 1 and "
                f"{settings.map_max_radius_m}."
            ),
        )
    items, total = await map_service.list_nearby_obstructions(
        session,
        latitude=lat,
        longitude=lon,
        radius_m=effective_radius,
        category_id=category_id,
        severity=severity,
        status=status_filter,
        active_only=active_only,
        page=page,
        page_size=page_size,
    )
    return NearbyObstructionListResponse(
        **_paginated(items, total, page, page_size),
        radius_m=effective_radius,
        latitude=lat,
        longitude=lon,
    )
