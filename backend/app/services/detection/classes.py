"""Target obstruction classes and the mapping from model labels.

The default model is trained on COCO. COCO has no pothole, damaged-footpath,
uneven-surface, construction-barrier or wheelchair-ramp classes. Those classes
are marked as needing training and are never predicted with COCO weights.

A fine-tuned model can be added later. Put its label-to-class mapping in a
JSON file and set ``AI_CLASS_MAP_PATH``. Labels in that file are added to (or
replace) the built-in COCO label map.
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class SupportLevel(StrEnum):
    SUPPORTED = "supported"
    REQUIRES_TRAINING = "requires_training"
    NOT_SUPPORTED = "not_supported"


class ObstructionClass(StrEnum):
    POTHOLE = "potholes"
    DAMAGED_FOOTPATH = "damaged_footpaths"
    UNEVEN_SURFACE = "uneven_walking_surfaces"
    CONSTRUCTION_BARRIER = "construction_barriers"
    PATHWAY_BLOCKAGE = "pedestrian_pathway_blockages"
    VEHICLE_ON_FOOTPATH = "vehicles_blocking_footpaths"
    OTHER_OBSTACLE = "other_detectable_obstacles"
    WHEELCHAIR_RAMP = "missing_or_inaccessible_wheelchair_ramps"


@dataclass(frozen=True)
class ObstructionClassInfo:
    key: ObstructionClass
    label: str
    description: str
    base_support: SupportLevel
    note: str


OBSTRUCTION_CLASSES: tuple[ObstructionClassInfo, ...] = (
    ObstructionClassInfo(
        key=ObstructionClass.POTHOLE,
        label="Potholes",
        description="Holes or broken road surface at crossings and footpaths.",
        base_support=SupportLevel.REQUIRES_TRAINING,
        note=(
            "COCO weights do not detect potholes. A fine-tuned model and a "
            "labelled pothole dataset are needed."
        ),
    ),
    ObstructionClassInfo(
        key=ObstructionClass.DAMAGED_FOOTPATH,
        label="Damaged Footpaths",
        description="Cracked, broken or worn footpath surfaces.",
        base_support=SupportLevel.REQUIRES_TRAINING,
        note=(
            "COCO weights do not detect damaged footpath surfaces. A "
            "fine-tuned model and a labelled dataset are needed."
        ),
    ),
    ObstructionClassInfo(
        key=ObstructionClass.UNEVEN_SURFACE,
        label="Uneven Walking Surfaces",
        description="Loose paving, raised edges or other uneven ground.",
        base_support=SupportLevel.REQUIRES_TRAINING,
        note=(
            "COCO weights do not detect uneven surfaces. Depth or ground "
            "condition training data is needed for reliable results."
        ),
    ),
    ObstructionClassInfo(
        key=ObstructionClass.CONSTRUCTION_BARRIER,
        label="Construction Barriers",
        description="Building works that block or narrow a path.",
        base_support=SupportLevel.REQUIRES_TRAINING,
        note=(
            "COCO weights do not detect construction barriers, fences or "
            "cones. A fine-tuned model and a labelled dataset are needed."
        ),
    ),
    ObstructionClassInfo(
        key=ObstructionClass.PATHWAY_BLOCKAGE,
        label="Pedestrian Pathway Blockages",
        description="Objects or debris that block a pedestrian route.",
        base_support=SupportLevel.REQUIRES_TRAINING,
        note=(
            "Pathway blockages need scene context. COCO weights cannot "
            "decide if an object blocks a path. A fine-tuned model and "
            "pathway images are needed."
        ),
    ),
    ObstructionClassInfo(
        key=ObstructionClass.VEHICLE_ON_FOOTPATH,
        label="Vehicles Blocking Footpaths",
        description="Vehicles parked on or across a footpath or crossing.",
        base_support=SupportLevel.SUPPORTED,
        note=(
            "The COCO-trained model detects cars, buses, trucks, motorcycles "
            "and bicycles. A person must confirm that the vehicle blocks "
            "the path."
        ),
    ),
    ObstructionClassInfo(
        key=ObstructionClass.OTHER_OBSTACLE,
        label="Other Detectable Obstacles",
        description="Other barriers to people walking or rolling.",
        base_support=SupportLevel.SUPPORTED,
        note=(
            "The COCO-trained model detects a small set of street objects: "
            "bench, suitcase, backpack, handbag, skateboard, umbrella, "
            "fire hydrant and parking meter."
        ),
    ),
    ObstructionClassInfo(
        key=ObstructionClass.WHEELCHAIR_RAMP,
        label="Missing or Inaccessible Wheelchair Ramps",
        description="No ramp, or a ramp that cannot be used safely.",
        base_support=SupportLevel.NOT_SUPPORTED,
        note=(
            "A missing or unusable ramp cannot be identified reliably from "
            "an arbitrary photograph. This class is not predicted."
        ),
    ),
)

OBSTRUCTION_CLASS_BY_KEY: dict[str, ObstructionClassInfo] = {
    info.key.value: info for info in OBSTRUCTION_CLASSES
}


class ClassMapConfigError(Exception):
    """The configured model-label map is missing or invalid."""


# COCO labels that the default YOLO11n weights can detect and that map to a
# target obstruction class. All other COCO labels are ignored.
DEFAULT_COCO_LABEL_MAP: dict[str, ObstructionClass] = {
    "car": ObstructionClass.VEHICLE_ON_FOOTPATH,
    "bus": ObstructionClass.VEHICLE_ON_FOOTPATH,
    "truck": ObstructionClass.VEHICLE_ON_FOOTPATH,
    "motorcycle": ObstructionClass.VEHICLE_ON_FOOTPATH,
    "bicycle": ObstructionClass.VEHICLE_ON_FOOTPATH,
    "bench": ObstructionClass.OTHER_OBSTACLE,
    "suitcase": ObstructionClass.OTHER_OBSTACLE,
    "backpack": ObstructionClass.OTHER_OBSTACLE,
    "handbag": ObstructionClass.OTHER_OBSTACLE,
    "skateboard": ObstructionClass.OTHER_OBSTACLE,
    "umbrella": ObstructionClass.OTHER_OBSTACLE,
    "fire hydrant": ObstructionClass.OTHER_OBSTACLE,
    "parking meter": ObstructionClass.OTHER_OBSTACLE,
}


def normalize_model_label(label: str) -> str:
    return " ".join(label.strip().lower().split())


def build_label_map(
    overrides: Mapping[str, str] | None = None,
) -> dict[str, ObstructionClass]:
    """Return the active label map: COCO defaults plus optional overrides."""
    mapping = dict(DEFAULT_COCO_LABEL_MAP)
    for raw_label, class_key in (overrides or {}).items():
        try:
            key = ObstructionClass(class_key)
        except ValueError as exc:
            raise ClassMapConfigError(
                f"Unknown obstruction class '{class_key}'."
            ) from exc
        info = OBSTRUCTION_CLASS_BY_KEY[key.value]
        if info.base_support == SupportLevel.NOT_SUPPORTED:
            raise ClassMapConfigError(
                f"Class '{class_key}' cannot be predicted from photographs."
            )
        clean_label = normalize_model_label(raw_label)
        if not clean_label:
            raise ClassMapConfigError("Model labels must not be empty.")
        mapping[clean_label] = key
    return mapping


def load_label_map(path: str | Path | None = None) -> dict[str, ObstructionClass]:
    """Load the label map, optionally extending it from a JSON file.

    The JSON file is an object with model label names as keys and obstruction
    class keys as values, for example ``{"pothole": "potholes"}``.
    """
    if path is None or str(path).strip() == "":
        return build_label_map()
    map_path = Path(path)
    if not map_path.is_file():
        raise ClassMapConfigError("AI class map file was not found.")
    try:
        payload = json.loads(map_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ClassMapConfigError("AI class map file is not valid JSON.") from exc
    if not isinstance(payload, dict) or not all(
        isinstance(key, str) and isinstance(value, str)
        for key, value in payload.items()
    ):
        raise ClassMapConfigError(
            "AI class map must be a JSON object of label to class key."
        )
    return build_label_map(payload)


def classify_label(
    raw_label: str,
    label_map: Mapping[str, ObstructionClass],
) -> ObstructionClass | None:
    """Map a model label to a target obstruction class, or None to ignore it."""
    return label_map.get(normalize_model_label(raw_label))


def class_support(
    info: ObstructionClassInfo,
    label_map: Mapping[str, ObstructionClass],
) -> tuple[SupportLevel, list[str]]:
    """Return the effective support level and the model labels for a class."""
    labels = sorted(
        label for label, key in label_map.items() if key == info.key
    )
    if info.base_support == SupportLevel.NOT_SUPPORTED:
        return SupportLevel.NOT_SUPPORTED, []
    if labels:
        return SupportLevel.SUPPORTED, labels
    return SupportLevel.REQUIRES_TRAINING, []


def label_for_class(class_key: str) -> str:
    info = OBSTRUCTION_CLASS_BY_KEY.get(class_key)
    return info.label if info else class_key
