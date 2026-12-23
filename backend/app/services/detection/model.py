"""YOLO detector wrapper.

Ultralytics YOLO11 is used with PyTorch. The model is loaded lazily, on the
first analysis request. If the inference packages or the weight file are
missing, the detector raises ``DetectorUnavailableError``. It never returns
invented detections.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

MODEL_LICENSE = "AGPL-3.0"
MODEL_SOURCE_URL = "https://github.com/ultralytics/assets/releases/tag/v8.3.0"
RUNTIME_PACKAGE = "ultralytics"


class DetectorUnavailableError(Exception):
    """The model weights or the inference runtime are not available."""


class DetectionFailedError(Exception):
    """The model ran but inference failed."""


@dataclass(frozen=True)
class RawDetection:
    """One model box in pixel coordinates of the input array."""

    label: str
    confidence: float
    x1: float
    y1: float
    x2: float
    y2: float


class Detector(Protocol):
    model_name: str
    model_version: str
    model_license: str
    model_source: str
    confidence_threshold: float

    @property
    def weights_sha256(self) -> str | None: ...

    def detect(self, image_bgr: np.ndarray) -> list[RawDetection]: ...


def runtime_version() -> str:
    try:
        return importlib.metadata.version(RUNTIME_PACKAGE)
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def weights_sha256_for(path: Path) -> str | None:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


def unavailable_reason(settings: Settings) -> str | None:
    """Return why AI detection cannot run, or None when it can run."""
    if not settings.ai_detection_enabled:
        return "AI detection is disabled by configuration."
    if importlib.util.find_spec(RUNTIME_PACKAGE) is None:
        return "The Ultralytics inference package is not installed."
    if not Path(settings.yolo_weights_path).is_file():
        return "The model weight file is not installed."
    return None


def _as_numpy(value) -> np.ndarray:
    if hasattr(value, "cpu"):
        value = value.cpu()
    if hasattr(value, "numpy"):
        value = value.numpy()
    return np.asarray(value, dtype=float)


class YoloDetector:
    """Run Ultralytics YOLO object detection on CPU by default."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._weights_path = Path(settings.yolo_weights_path)
        self._model = None
        self._sha256: str | None = None
        self._lock = threading.Lock()
        self.model_name = settings.yolo_model_name
        self.model_version = runtime_version()
        self.model_license = MODEL_LICENSE
        self.model_source = MODEL_SOURCE_URL
        self.confidence_threshold = settings.yolo_confidence_threshold

    @property
    def weights_sha256(self) -> str | None:
        if self._sha256 is None:
            self._sha256 = weights_sha256_for(self._weights_path)
        return self._sha256

    def _load_model(self):
        if self._model is not None:
            return self._model
        reason = unavailable_reason(self._settings)
        if reason is not None:
            raise DetectorUnavailableError(reason)
        try:
            from ultralytics import YOLO
        except Exception as exc:  # pragma: no cover - depends on environment
            logger.exception("Could not import the Ultralytics runtime")
            raise DetectorUnavailableError(
                "The Ultralytics inference package is not available."
            ) from exc
        try:
            model = YOLO(str(self._weights_path), task="detect")
        except Exception as exc:
            logger.exception(
                "Could not load YOLO weights from %s", self._weights_path
            )
            raise DetectorUnavailableError(
                "The model weight file could not be loaded."
            ) from exc
        self._sha256 = weights_sha256_for(self._weights_path)
        self._model = model
        return model

    def detect(self, image_bgr: np.ndarray) -> list[RawDetection]:
        with self._lock:
            model = self._load_model()
            try:
                results = model.predict(
                    source=image_bgr,
                    conf=self._settings.yolo_confidence_threshold,
                    iou=self._settings.yolo_iou_threshold,
                    imgsz=self._settings.yolo_image_size,
                    device=self._settings.yolo_device,
                    max_det=self._settings.yolo_max_detections,
                    verbose=False,
                )
            except Exception as exc:
                logger.exception("YOLO inference failed")
                raise DetectionFailedError("Model inference failed.") from exc

        detections: list[RawDetection] = []
        for result in results:
            names = result.names or {}
            boxes = result.boxes
            if boxes is None or len(boxes) == 0:
                continue
            xyxy = _as_numpy(boxes.xyxy)
            confidences = _as_numpy(boxes.conf).reshape(-1)
            class_ids = _as_numpy(boxes.cls).reshape(-1)
            for (x1, y1, x2, y2), confidence, class_index in zip(
                xyxy, confidences, class_ids, strict=False
            ):
                label = str(names.get(int(class_index), int(class_index)))
                detections.append(
                    RawDetection(
                        label=label,
                        confidence=float(confidence),
                        x1=float(x1),
                        y1=float(y1),
                        x2=float(x2),
                        y2=float(y2),
                    )
                )
        return detections


_detector_lock = threading.Lock()
_detector: YoloDetector | None = None


def get_detector() -> Detector:
    """FastAPI dependency. Returns one shared detector per process."""
    global _detector
    settings = get_settings()
    with _detector_lock:
        if _detector is None or _detector._settings is not settings:
            _detector = YoloDetector(settings)
        return _detector
