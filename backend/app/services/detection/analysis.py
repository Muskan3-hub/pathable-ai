"""Detection orchestration: validate, preprocess, infer, classify, store."""
from __future__ import annotations

import logging
import math
import time
import uuid
from collections.abc import Mapping, Sequence
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.models import ImageDetection, ReportImageAnalysis, User
from app.schemas.detection import (
    AiCapabilitiesResponse,
    AiModelInfoResponse,
    ObstructionClassCapabilityResponse,
)
from app.services import reports as report_service
from app.services.detection import classes as class_registry
from app.services.detection.classes import (
    ClassMapConfigError,
    ObstructionClass,
    load_label_map,
)
from app.services.detection.model import (
    MODEL_LICENSE,
    MODEL_SOURCE_URL,
    Detector,
    RawDetection,
    runtime_version,
    unavailable_reason,
    weights_sha256_for,
)
from app.services.detection.preprocess import (
    ImagePreprocessError,
    preprocess_image_bytes,
)
from app.services.storage import StorageBackend, StorageError

logger = logging.getLogger(__name__)

MAX_MODEL_LABEL_LENGTH = 64


class ImageAnalysisInputError(Exception):
    """The stored image could not be decoded for analysis."""


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def select_detections(
    raw_detections: Sequence[RawDetection],
    *,
    inference_width: int,
    inference_height: int,
    confidence_threshold: float,
    label_map: Mapping[str, ObstructionClass],
    max_detections: int,
) -> list[ImageDetection]:
    """Filter, classify and normalize raw model boxes.

    Boxes below the threshold are dropped. Labels that do not map to a target
    obstruction class are ignored. Coordinates become fractions of the image
    size (0 to 1), in the coordinate space of the image given to the detector.
    """
    selected: list[ImageDetection] = []
    threshold = _clamp(confidence_threshold, 0.0, 1.0)
    for raw in raw_detections:
        if not math.isfinite(raw.confidence):
            continue
        confidence = _clamp(raw.confidence, 0.0, 1.0)
        if confidence < threshold:
            continue
        if not all(
            math.isfinite(value)
            for value in (raw.x1, raw.y1, raw.x2, raw.y2)
        ):
            continue
        obstruction_class = class_registry.classify_label(raw.label, label_map)
        if obstruction_class is None:
            continue
        left = _clamp(min(raw.x1, raw.x2), 0.0, float(inference_width))
        right = _clamp(max(raw.x1, raw.x2), 0.0, float(inference_width))
        top = _clamp(min(raw.y1, raw.y2), 0.0, float(inference_height))
        bottom = _clamp(max(raw.y1, raw.y2), 0.0, float(inference_height))
        width = (right - left) / inference_width
        height = (bottom - top) / inference_height
        if width <= 0 or height <= 0:
            continue
        x = round(left / inference_width, 5)
        y = round(top / inference_height, 5)
        rounded_width = min(round(width, 5), round(1.0 - x, 5))
        rounded_height = min(round(height, 5), round(1.0 - y, 5))
        if rounded_width <= 0 or rounded_height <= 0:
            continue
        raw_label = raw.label.strip()[:MAX_MODEL_LABEL_LENGTH] or "unknown"
        selected.append(
            ImageDetection(
                raw_label=raw_label,
                obstruction_class=obstruction_class.value,
                confidence=round(confidence, 4),
                bbox_x=x,
                bbox_y=y,
                bbox_width=rounded_width,
                bbox_height=rounded_height,
            )
        )
    selected.sort(key=lambda item: (-item.confidence, item.raw_label))
    return selected[:max_detections]


async def analyze_image(
    session: AsyncSession,
    report_id: uuid.UUID,
    image_id: uuid.UUID,
    user: User,
    storage: StorageBackend,
    detector: Detector,
) -> ReportImageAnalysis:
    """Run the model on one stored report image and store the result.

    The caller must own the report. The session is not changed when the model
    is unavailable or inference fails.
    """
    report = await report_service.get_owned_report(session, report_id, user)
    image = next((item for item in report.images if item.id == image_id), None)
    if image is None:
        raise report_service.ImageNotFoundError
    try:
        data = storage.read(image.image_path)
    except (FileNotFoundError, StorageError, OSError) as exc:
        raise report_service.ImageNotFoundError from exc

    settings = get_settings()
    # Raises ClassMapConfigError before any heavy work when the map is bad.
    label_map = load_label_map(settings.ai_class_map_path)
    if not settings.ai_detection_enabled:
        from app.services.detection.model import DetectorUnavailableError

        raise DetectorUnavailableError("AI detection is disabled by configuration.")

    try:
        prepared = preprocess_image_bytes(data)
    except ImagePreprocessError as exc:
        raise ImageAnalysisInputError(str(exc)) from exc

    started = time.perf_counter()
    raw_detections = await run_in_threadpool(detector.detect, prepared.bgr)
    inference_ms = max(0, round((time.perf_counter() - started) * 1000))

    detections = select_detections(
        raw_detections,
        inference_width=prepared.inference_width,
        inference_height=prepared.inference_height,
        confidence_threshold=detector.confidence_threshold,
        label_map=label_map,
        max_detections=settings.yolo_max_detections,
    )

    existing_result = await session.execute(
        select(ReportImageAnalysis)
        .where(ReportImageAnalysis.image_id == image.id)
        .options(selectinload(ReportImageAnalysis.detections))
    )
    existing = existing_result.scalar_one_or_none()
    if existing is not None:
        await session.delete(existing)
        await session.flush()

    analysis = ReportImageAnalysis(
        image_id=image.id,
        model_name=detector.model_name[:100],
        model_version=detector.model_version[:50],
        model_license=detector.model_license[:50],
        model_source=detector.model_source[:300],
        weights_sha256=detector.weights_sha256,
        confidence_threshold=round(_clamp(detector.confidence_threshold, 0.0, 1.0), 4),
        image_width=prepared.original_width,
        image_height=prepared.original_height,
        inference_ms=inference_ms,
        detection_count=len(detections),
        detections=detections,
    )
    session.add(analysis)
    await session.commit()
    return analysis


def capabilities(settings: Settings | None = None) -> AiCapabilitiesResponse:
    """Describe the model, its license, and which target classes it supports."""
    settings = settings or get_settings()
    reason = unavailable_reason(settings)
    label_map: dict[str, ObstructionClass] | None
    try:
        label_map = load_label_map(settings.ai_class_map_path)
    except ClassMapConfigError as exc:
        label_map = None
        reason = reason or str(exc)

    weights_path = Path(settings.yolo_weights_path)
    sha256 = (
        weights_sha256_for(weights_path) if weights_path.is_file() else None
    )

    class_items: list[ObstructionClassCapabilityResponse] = []
    for info in class_registry.OBSTRUCTION_CLASSES:
        if label_map is not None:
            support, model_labels = class_registry.class_support(info, label_map)
        else:
            support, model_labels = info.base_support, []
        class_items.append(
            ObstructionClassCapabilityResponse(
                key=info.key.value,
                label=info.label,
                description=info.description,
                status=support.value,
                note=info.note,
                model_labels=model_labels,
            )
        )

    return AiCapabilitiesResponse(
        available=reason is None,
        unavailable_reason=reason,
        model=AiModelInfoResponse(
            name=settings.yolo_model_name,
            version=runtime_version(),
            license=MODEL_LICENSE,
            source=MODEL_SOURCE_URL,
            weights_file=weights_path.name,
            weights_sha256=sha256,
            confidence_threshold=settings.yolo_confidence_threshold,
            image_size=settings.yolo_image_size,
        ),
        classes=class_items,
    )
