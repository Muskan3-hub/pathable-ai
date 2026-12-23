from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class DetectionBboxResponse(BaseModel):
    """Box position as fractions of the image size (0 to 1)."""

    x: float
    y: float
    width: float
    height: float


class DetectionResponse(BaseModel):
    id: uuid.UUID
    raw_label: str
    obstruction_class: str
    obstruction_class_label: str
    confidence: float
    bbox: DetectionBboxResponse


class ImageAnalysisResponse(BaseModel):
    """Stored result of one completed model inference on one image."""

    id: uuid.UUID
    model_name: str
    model_version: str
    model_license: str
    model_source: str
    weights_sha256: str | None
    confidence_threshold: float
    image_width: int
    image_height: int
    inference_ms: int
    detection_count: int
    detections: list[DetectionResponse]
    created_at: datetime
    updated_at: datetime


class AiModelInfoResponse(BaseModel):
    name: str
    version: str
    license: str
    source: str
    weights_file: str
    weights_sha256: str | None
    confidence_threshold: float
    image_size: int


class ObstructionClassCapabilityResponse(BaseModel):
    key: str
    label: str
    description: str
    status: str
    note: str
    model_labels: list[str]


class AiCapabilitiesResponse(BaseModel):
    available: bool
    unavailable_reason: str | None
    model: AiModelInfoResponse
    classes: list[ObstructionClassCapabilityResponse]
