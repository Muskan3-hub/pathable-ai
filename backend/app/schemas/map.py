from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import Severity, VerificationStatus
from app.schemas.report import CategoryResponse


class MapObstructionResponse(BaseModel):
    """Compact obstruction record for map markers and nearby lists."""

    id: uuid.UUID
    category: CategoryResponse
    description: str
    latitude: float
    longitude: float
    severity: Severity
    verification_status: VerificationStatus
    is_active: bool
    has_image: bool
    created_at: datetime
    expires_at: datetime | None


class NearbyObstructionResponse(MapObstructionResponse):
    distance_m: float


class MapObstructionListResponse(BaseModel):
    items: list[MapObstructionResponse]
    page: int
    page_size: int
    total: int
    pages: int


class NearbyObstructionListResponse(BaseModel):
    items: list[NearbyObstructionResponse]
    page: int
    page_size: int
    total: int
    pages: int
    radius_m: int
    latitude: float
    longitude: float


class GeocodeBoundingBoxResponse(BaseModel):
    south: float
    north: float
    west: float
    east: float


class GeocodeResultResponse(BaseModel):
    place_id: int | None
    display_name: str
    latitude: float
    longitude: float
    result_type: str | None
    importance: float | None
    bounding_box: GeocodeBoundingBoxResponse | None


class GeocodeSearchResponse(BaseModel):
    query: str
    results: list[GeocodeResultResponse]
