from __future__ import annotations

import math
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AccessibilityAssessResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    latitude: float
    longitude: float
    radius_m: int
    accessibility_score: float | None
    confidence_score: float
    classification: str
    confidence_classification: str
    factors: list[dict[str, Any]]
    verified_obstruction_count: int
    pending_obstruction_count: int
    total_obstruction_count: int
    supporting_reports: int
    known_obstacles: list[dict[str, Any]]
    unknown_factors: list[str]
    infrastructure: dict[str, Any] | None
    data_sources: list[str]
    last_updated: str | None
    evidence_count: int
    missing_information: list[str]
    explanation: str
    counts_by_category: dict[str, int]
    counts_by_severity: dict[str, int]
    counts_by_status: dict[str, int]


class AccessibilityAreaResponse(AccessibilityAssessResponse):
    bbox: dict[str, float] | None = None
    area_report_count: int | None = None


class CoordinateQuery(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)

    @field_validator("latitude", "longitude")
    @classmethod
    def finite(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("Coordinate must be finite.")
        return value


def validate_bbox(min_lon, min_lat, max_lon, max_lat):
    if min_lon >= max_lon or min_lat >= max_lat:
        raise ValueError("Invalid bounding box.")
    return min_lon, min_lat, max_lon, max_lat
