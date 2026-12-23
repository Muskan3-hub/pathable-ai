"""Image validation and preprocessing for object detection.

Pillow validates the file and applies the EXIF orientation. OpenCV converts
the image to the BGR array that the YOLO runtime expects. Large images are
scaled down for inference. Boxes are stored as fractions of the image size,
so they fit the original image without a second coordinate transform.
"""
from __future__ import annotations

import io
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageOps

MAX_INFERENCE_DIMENSION = 1600
ACCEPTED_FORMATS = ("JPEG", "PNG", "WEBP")


class ImagePreprocessError(Exception):
    """The stored image cannot be decoded for analysis."""


@dataclass(frozen=True)
class PreprocessedImage:
    bgr: np.ndarray
    original_width: int
    original_height: int
    inference_width: int
    inference_height: int


def preprocess_image_bytes(
    data: bytes,
    max_dimension: int = MAX_INFERENCE_DIMENSION,
) -> PreprocessedImage:
    """Validate image bytes and prepare a BGR array for the detector."""
    if not data:
        raise ImagePreprocessError("The image file is empty.")
    try:
        with Image.open(io.BytesIO(data)) as probe:
            actual_format = probe.format
            if actual_format not in ACCEPTED_FORMATS:
                raise ImagePreprocessError("Unsupported image type.")
            width, height = probe.size
            if width < 1 or height < 1:
                raise ImagePreprocessError("Image dimensions are not allowed.")
            probe.verify()

        with Image.open(io.BytesIO(data)) as image:
            image = ImageOps.exif_transpose(image)
            if image.mode != "RGB":
                image = image.convert("RGB")
            original_width, original_height = image.size
            scale = min(
                1.0,
                max_dimension / max(original_width, original_height),
            )
            if scale < 1.0:
                size = (
                    max(1, round(original_width * scale)),
                    max(1, round(original_height * scale)),
                )
                image = image.resize(size, Image.Resampling.LANCZOS)
            rgb_array = np.asarray(image, dtype=np.uint8)
            bgr_array = cv2.cvtColor(rgb_array, cv2.COLOR_RGB2BGR)
    except ImagePreprocessError:
        raise
    except Exception as exc:
        raise ImagePreprocessError("The image could not be decoded.") from exc
    if bgr_array.ndim != 3 or bgr_array.shape[2] != 3:
        raise ImagePreprocessError("The image could not be decoded.")
    return PreprocessedImage(
        bgr=np.ascontiguousarray(bgr_array),
        original_width=original_width,
        original_height=original_height,
        inference_width=int(bgr_array.shape[1]),
        inference_height=int(bgr_array.shape[0]),
    )
