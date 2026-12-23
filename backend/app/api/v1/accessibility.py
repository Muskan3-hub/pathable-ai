from __future__ import annotations

import math
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.session import get_db_session
from app.models import User
from app.schemas.accessibility import AccessibilityAreaResponse, AccessibilityAssessResponse
from app.services import accessibility as accessibility_service
from app.services import osm as osm_service

router = APIRouter(prefix="/accessibility", tags=["accessibility"])


def _validate_radius(radius_m: int | None) -> int | None:
    settings = get_settings()
    if radius_m is None:
        return None
    if radius_m < 50 or radius_m > settings.accessibility_max_radius_m:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Radius must be between 50 and {settings.accessibility_max_radius_m} m.",
        )
    return radius_m


@router.get("/assess", response_model=AccessibilityAssessResponse)
async def assess_location(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    radius_m: int | None = Query(default=None, ge=50),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> AccessibilityAssessResponse:
    settings = get_settings()
    if not math.isfinite(latitude) or not math.isfinite(longitude):
        raise HTTPException(status_code=422, detail="Invalid coordinates.")
    radius = _validate_radius(radius_m)
    if radius is None:
        radius = settings.accessibility_default_radius_m
    result = await accessibility_service.assess(session, latitude, longitude, radius_m=radius)
    return AccessibilityAssessResponse(**result.to_dict())


@router.get("/nearby", response_model=AccessibilityAssessResponse)
async def assess_nearby(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    radius_m: int = Query(default=500, ge=50),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> AccessibilityAssessResponse:
    settings = get_settings()
    radius = _validate_radius(radius_m)
    if radius is None:
        radius = settings.accessibility_default_radius_m
    result = await accessibility_service.assess(session, latitude, longitude, radius_m=radius)
    return AccessibilityAssessResponse(**result.to_dict())


@router.get("/area", response_model=AccessibilityAreaResponse)
async def assess_area(
    min_lon: float = Query(ge=-180, le=180),
    min_lat: float = Query(ge=-90, le=90),
    max_lon: float = Query(ge=-180, le=180),
    max_lat: float = Query(ge=-90, le=90),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> AccessibilityAreaResponse:
    if min_lon >= max_lon or min_lat >= max_lat:
        raise HTTPException(status_code=422, detail="Invalid bounding box.")
    data = await accessibility_service.assess_area(session, (min_lon, min_lat, max_lon, max_lat))
    return AccessibilityAreaResponse(**data)


@router.get("/factors")
async def assess_factors(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    radius_m: int | None = Query(default=None, ge=50),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    settings = get_settings()
    radius = radius_m if radius_m is not None else settings.accessibility_default_radius_m
    radius = _validate_radius(radius) or settings.accessibility_default_radius_m
    return await accessibility_service.assess_factors(session, latitude, longitude, radius_m=radius)


@router.get("/infrastructure")
async def infrastructure(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    radius_m: int | None = Query(default=None, ge=50),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    settings = get_settings()
    radius = radius_m if radius_m is not None else settings.osm_radius_m
    radius = max(50, min(radius, 1000))
    osm = await osm_service.get_osm_service().get_infrastructure(latitude, longitude, radius)
    return osm.to_dict()
