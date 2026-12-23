from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


MobilityProfile = Literal[
    "general", "wheelchair", "elderly", "mobility_difficulty"
]
OptimizationPreference = Literal[
    "fastest", "shortest", "accessible", "balanced"
]


class RoutePreferences(BaseModel):
    avoid_stairs: bool = True
    prefer_ramps: bool = True
    avoid_steep_inclines: bool = True
    prefer_smooth_surfaces: bool = True
    avoid_known_obstructions: bool = True
    max_walking_distance_m: int | None = Field(default=None, ge=100, le=100000)


class RoutePlanRequest(BaseModel):
    origin_latitude: float = Field(ge=-90, le=90)
    origin_longitude: float = Field(ge=-180, le=180)
    destination_latitude: float = Field(ge=-90, le=90)
    destination_longitude: float = Field(ge=-180, le=180)
    mobility_profile: MobilityProfile = "general"
    optimization: OptimizationPreference = "balanced"
    preferences: RoutePreferences = Field(default_factory=RoutePreferences)

    @model_validator(mode="after")
    def origin_and_destination_differ(self) -> "RoutePlanRequest":
        if (
            abs(self.origin_latitude - self.destination_latitude) < 1e-9
            and abs(self.origin_longitude - self.destination_longitude) < 1e-9
        ):
            raise ValueError("Origin and destination must be different.")
        return self


class RouteSegment(BaseModel):
    sequence: int
    from_node: str
    to_node: str
    distance_m: float
    duration_seconds: float
    geometry: list[list[float]]
    highway: str | None = None
    surface: str | None = None
    smoothness: str | None = None
    width_m: float | None = None
    incline: str | None = None
    has_stairs: bool = False
    has_ramp: bool = False
    wheelchair_accessible: bool | None = None
    obstruction_penalty: float = 0.0
    cost: float


class RouteAlternative(BaseModel):
    label: str
    optimization: str
    distance_m: float
    duration_seconds: float
    accessibility_score: float | None = None
    confidence_score: float | None = None
    classification: str | None = None
    geometry: dict[str, Any]
    segments: list[RouteSegment]
    known_obstacles: list[dict[str, Any]] = Field(default_factory=list)
    unknown_factors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    explanation: str


class RoutePlanResponse(BaseModel):
    route_id: str | None = None
    status: str
    origin: dict[str, float]
    destination: dict[str, float]
    mobility_profile: str
    optimization: str
    data_source: str
    retrieved_at: str | None = None
    distance_m: float
    duration_seconds: float
    accessibility_score: float | None = None
    confidence_score: float | None = None
    classification: str | None = None
    geometry: dict[str, Any]
    segments: list[RouteSegment]
    alternatives: list[RouteAlternative]
    known_obstacles: list[dict[str, Any]] = Field(default_factory=list)
    unknown_factors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    explanation: str


class NetworkStatusResponse(BaseModel):
    available: bool
    provider: str
    data_source: str
    node_count: int = 0
    edge_count: int = 0
    cached_regions: int = 0
    last_updated: str | None = None
    error: str | None = None