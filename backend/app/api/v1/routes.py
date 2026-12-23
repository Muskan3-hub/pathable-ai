from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.models import User
from app.schemas.route import (
    NetworkStatusResponse,
    RoutePlanRequest,
    RoutePlanResponse,
)
from app.services import routes as route_service

router = APIRouter(prefix="/routes", tags=["routes"])


@router.post("/plan", response_model=RoutePlanResponse)
async def plan_route(
    payload: RoutePlanRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> RoutePlanResponse:
    try:
        return await route_service.plan_route(session, current_user.id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))



@router.get("/history")
async def route_history(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict]:
    plans = await route_service.list_history(session, current_user.id)
    return [
        {
            "route_id": str(p.id),
            "origin": {"latitude": float(p.origin_latitude), "longitude": float(p.origin_longitude)},
            "destination": {"latitude": float(p.destination_latitude), "longitude": float(p.destination_longitude)},
            "mobility_profile": p.mobility_profile,
            "distance_m": float(p.distance_m) if p.distance_m is not None else None,
            "duration_seconds": float(p.duration_seconds) if p.duration_seconds is not None else None,
            "accessibility_score": float(p.accessibility_score) if p.accessibility_score is not None else None,
            "status": p.status,
            "created_at": p.created_at.isoformat(),
        }
        for p in plans
    ]


@router.get("/network-status", response_model=NetworkStatusResponse)
async def network_status(
    current_user: User = Depends(get_current_user),
) -> NetworkStatusResponse:
    data = await route_service.network_status()
    return NetworkStatusResponse(**data)


@router.get("/{route_id}")
async def get_route(
    route_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    plan = await route_service.get_route(session, route_id, current_user.id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Route not found.")
    return {
        "route_id": str(plan.id),
        "status": plan.status,
        "origin": {"latitude": float(plan.origin_latitude), "longitude": float(plan.origin_longitude)},
        "destination": {"latitude": float(plan.destination_latitude), "longitude": float(plan.destination_longitude)},
        "mobility_profile": plan.mobility_profile,
        "optimization": plan.optimization,
        "data_source": plan.data_source,
        "distance_m": float(plan.distance_m) if plan.distance_m is not None else None,
        "duration_seconds": float(plan.duration_seconds) if plan.duration_seconds is not None else None,
        "accessibility_score": float(plan.accessibility_score) if plan.accessibility_score is not None else None,
        "confidence_score": float(plan.confidence_score) if plan.confidence_score is not None else None,
        "classification": plan.classification,
        "geometry": plan.route_geojson,
        "segments": plan.segments,
        "alternatives": plan.alternatives,
        "known_obstacles": plan.known_obstacles,
        "unknown_factors": plan.unknown_factors,
        "warnings": plan.warnings,
        "error_detail": plan.error_detail,
        "created_at": plan.created_at.isoformat(),
    }
