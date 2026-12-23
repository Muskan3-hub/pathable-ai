from __future__ import annotations

import math
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import Severity, VerificationStatus
from app.schemas.detection import ImageAnalysisResponse
from app.schemas.trust import TrustSummary


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None


class ReportImageResponse(BaseModel):
    id: uuid.UUID
    url: str
    uploaded_at: datetime
    analysis: ImageAnalysisResponse | None = None


class ReporterResponse(BaseModel):
    id: uuid.UUID
    full_name: str


class ReportResponse(BaseModel):
    id: uuid.UUID
    category: CategoryResponse
    description: str
    latitude: float
    longitude: float
    severity: Severity
    verification_status: VerificationStatus
    is_active: bool
    reporter: ReporterResponse
    images: list[ReportImageResponse]
    created_at: datetime
    updated_at: datetime
    expires_at: datetime | None
    trust: TrustSummary | None = None


class PaginatedReportsResponse(BaseModel):
    items: list[ReportResponse]
    page: int
    page_size: int
    total: int
    pages: int


def _clean_description(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) < 5:
        raise ValueError("Description must be at least 5 characters.")
    return cleaned


def _check_finite_coordinate(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError("Coordinates must be finite numbers.")
    return value


class ReportCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: uuid.UUID
    description: str = Field(min_length=5, max_length=2000)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    severity: Severity

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str) -> str:
        return _clean_description(value)

    @field_validator("latitude", "longitude")
    @classmethod
    def finite_coordinate(cls, value: float) -> float:
        return _check_finite_coordinate(value)


class ReportUpdateRequest(BaseModel):
    """Fields the report owner may change. Status and reporter are never accepted."""

    model_config = ConfigDict(extra="forbid")

    category_id: uuid.UUID | None = None
    description: str | None = Field(default=None, min_length=5, max_length=2000)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    severity: Severity | None = None

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_description(value)

    @field_validator("latitude", "longitude")
    @classmethod
    def finite_coordinate(cls, value: float | None) -> float | None:
        if value is None:
            return None
        return _check_finite_coordinate(value)

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "ReportUpdateRequest":
        if all(
            value is None
            for value in (
                self.category_id,
                self.description,
                self.latitude,
                self.longitude,
                self.severity,
            )
        ):
            raise ValueError("Provide at least one field to update.")
        return self
