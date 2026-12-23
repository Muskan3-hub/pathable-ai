"""Response builders for stored detection results."""
from __future__ import annotations

from app.models import ImageDetection, ReportImageAnalysis
from app.schemas.detection import (
    DetectionBboxResponse,
    DetectionResponse,
    ImageAnalysisResponse,
)
from app.services.detection.classes import label_for_class


def detection_response(detection: ImageDetection) -> DetectionResponse:
    return DetectionResponse(
        id=detection.id,
        raw_label=detection.raw_label,
        obstruction_class=detection.obstruction_class,
        obstruction_class_label=label_for_class(detection.obstruction_class),
        confidence=detection.confidence,
        bbox=DetectionBboxResponse(
            x=detection.bbox_x,
            y=detection.bbox_y,
            width=detection.bbox_width,
            height=detection.bbox_height,
        ),
    )


def analysis_response(analysis: ReportImageAnalysis) -> ImageAnalysisResponse:
    detections = sorted(
        analysis.detections,
        key=lambda item: (-item.confidence, str(item.id)),
    )
    return ImageAnalysisResponse(
        id=analysis.id,
        model_name=analysis.model_name,
        model_version=analysis.model_version,
        model_license=analysis.model_license,
        model_source=analysis.model_source,
        weights_sha256=analysis.weights_sha256,
        confidence_threshold=analysis.confidence_threshold,
        image_width=analysis.image_width,
        image_height=analysis.image_height,
        inference_ms=analysis.inference_ms,
        detection_count=len(detections),
        detections=[detection_response(item) for item in detections],
        created_at=analysis.created_at,
        updated_at=analysis.updated_at,
    )
