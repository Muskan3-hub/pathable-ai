import hashlib
import io
import json
import math
import uuid
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.main import app
from app.models import (
    ImageDetection,
    ObstructionCategory,
    ReportImage,
    ReportImageAnalysis,
)
from app.services.detection import classes as class_registry
from app.services.detection.analysis import capabilities, select_detections
from app.services.detection.classes import (
    ClassMapConfigError,
    ObstructionClass,
    SupportLevel,
    build_label_map,
    classify_label,
    load_label_map,
)
from app.services.detection.model import (
    DetectorUnavailableError,
    RawDetection,
    YoloDetector,
    get_detector,
    unavailable_reason,
)
from app.services.detection.preprocess import (
    ImagePreprocessError,
    preprocess_image_bytes,
)
from app.services.storage import LocalStorage

PASSWORD = "Correct-Horse-9"
ASSETS_DIR = Path(__file__).resolve().parent / "assets"
BUS_IMAGE = ASSETS_DIR / "bus.jpg"


def unique_email(prefix: str = "ai-user") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


def csrf_headers(client: AsyncClient) -> dict[str, str]:
    settings = get_settings()
    token = client.cookies.get(settings.csrf_cookie_name)
    assert token
    return {settings.csrf_header_name: token}


def save_cookies(client: AsyncClient) -> dict[str, str]:
    return {cookie.name: cookie.value for cookie in client.cookies.jar}


def use_cookies(client: AsyncClient, cookies: dict[str, str]) -> None:
    client.cookies.clear()
    for name, value in cookies.items():
        client.cookies.set(name, value)


def make_image_bytes(
    fmt: str = "JPEG",
    size: tuple[int, int] = (240, 320),
    color: tuple[int, int, int] = (200, 40, 40),
) -> bytes:
    image = Image.new("RGB", size, color)
    output = io.BytesIO()
    image.save(output, format=fmt)
    return output.getvalue()


def weights_available() -> bool:
    return unavailable_reason(get_settings()) is None


requires_weights = pytest.mark.skipif(
    not weights_available(),
    reason="YOLO11n weights are not installed in ml/models.",
)


class FixedTestDetector:
    """Test double for API tests. It returns fixed boxes.

    It is used only in tests, to check filtering, storage and access control
    without running the real model. The production detector is YoloDetector.
    """

    def __init__(
        self,
        detections: list[RawDetection],
        threshold: float = 0.35,
    ) -> None:
        self._detections = list(detections)
        self.model_name = "test-detector"
        self.model_version = "0.0-test"
        self.model_license = "test-only"
        self.model_source = "unit-tests"
        self.confidence_threshold = threshold
        self._sha256 = "0" * 64

    @property
    def weights_sha256(self) -> str | None:
        return self._sha256

    def detect(self, image_bgr) -> list[RawDetection]:
        return list(self._detections)


async def register_user(client: AsyncClient) -> tuple[dict, dict[str, str]]:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "AI Test User",
            "email": unique_email(),
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201
    return response.json(), save_cookies(client)


async def make_category(db_session: AsyncSession) -> ObstructionCategory:
    category = ObstructionCategory(
        name=f"AI category {uuid.uuid4().hex[:10]}",
        description="Category for AI tests",
    )
    db_session.add(category)
    await db_session.flush()
    return category


async def create_report_with_image(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    image_bytes: bytes | None = None,
    content_type: str = "image/jpeg",
    filename: str = "photo.jpg",
) -> tuple[dict, str, dict[str, str], ObstructionCategory]:
    user, cookies = await register_user(client)
    category = await make_category(db_session)
    report_response = await client.post(
        "/api/v1/reports",
        headers=csrf_headers(client),
        json={
            "category_id": str(category.id),
            "description": "Obstruction on the footpath.",
            "latitude": 52.370216,
            "longitude": 4.895168,
            "severity": "high",
        },
    )
    assert report_response.status_code == 201
    report = report_response.json()
    upload_response = await client.post(
        f"/api/v1/reports/{report['id']}/images",
        headers=csrf_headers(client),
        files=[
            (
                "files",
                (filename, image_bytes or make_image_bytes(), content_type),
            )
        ],
    )
    assert upload_response.status_code == 201
    image = upload_response.json()[0]
    return report, image["id"], cookies, category


# ---------------------------------------------------------------------------
# Class registry and label map
# ---------------------------------------------------------------------------


def test_target_classes_and_default_support_levels() -> None:
    label_map = build_label_map()
    result = capabilities(get_settings())
    by_key = {item.key: item for item in result.classes}

    assert set(by_key) == {
        "potholes",
        "damaged_footpaths",
        "uneven_walking_surfaces",
        "construction_barriers",
        "pedestrian_pathway_blockages",
        "vehicles_blocking_footpaths",
        "other_detectable_obstacles",
        "missing_or_inaccessible_wheelchair_ramps",
    }
    for key in (
        "potholes",
        "damaged_footpaths",
        "uneven_walking_surfaces",
        "construction_barriers",
        "pedestrian_pathway_blockages",
    ):
        assert by_key[key].status == SupportLevel.REQUIRES_TRAINING.value
        assert by_key[key].model_labels == []
    assert by_key["vehicles_blocking_footpaths"].status == "supported"
    assert "car" in by_key["vehicles_blocking_footpaths"].model_labels
    assert by_key["other_detectable_obstacles"].status == "supported"
    assert "bench" in by_key["other_detectable_obstacles"].model_labels
    assert (
        by_key["missing_or_inaccessible_wheelchair_ramps"].status
        == "not_supported"
    )
    assert (
        by_key["missing_or_inaccessible_wheelchair_ramps"].model_labels == []
    )

    mapped_classes = set(label_map.values())
    for untrained in (
        ObstructionClass.POTHOLE,
        ObstructionClass.DAMAGED_FOOTPATH,
        ObstructionClass.UNEVEN_SURFACE,
        ObstructionClass.CONSTRUCTION_BARRIER,
        ObstructionClass.PATHWAY_BLOCKAGE,
        ObstructionClass.WHEELCHAIR_RAMP,
    ):
        assert untrained not in mapped_classes


def test_label_map_ignores_unrelated_coco_labels() -> None:
    label_map = build_label_map()
    assert classify_label("person", label_map) is None
    assert classify_label("dog", label_map) is None
    assert classify_label("car", label_map) == ObstructionClass.VEHICLE_ON_FOOTPATH
    assert (
        classify_label("Fire Hydrant", label_map)
        == ObstructionClass.OTHER_OBSTACLE
    )


def test_custom_label_map_supports_a_fine_tuned_model(tmp_path: Path) -> None:
    map_file = tmp_path / "class_map.json"
    map_file.write_text(
        json.dumps({"pothole": "potholes", "car": "vehicles_blocking_footpaths"}),
        encoding="utf-8",
    )
    label_map = load_label_map(map_file)
    assert classify_label("pothole", label_map) == ObstructionClass.POTHOLE

    settings = get_settings().model_copy(
        update={"ai_class_map_path": str(map_file)}
    )
    result = capabilities(settings)
    by_key = {item.key: item for item in result.classes}
    assert by_key["potholes"].status == "supported"
    assert by_key["potholes"].model_labels == ["pothole"]
    assert by_key["damaged_footpaths"].status == "requires_training"


def test_label_map_rejects_invalid_configuration(tmp_path: Path) -> None:
    with pytest.raises(ClassMapConfigError):
        load_label_map(tmp_path / "missing.json")

    bad_class = tmp_path / "bad-class.json"
    bad_class.write_text(json.dumps({"pothole": "not_a_class"}), encoding="utf-8")
    with pytest.raises(ClassMapConfigError):
        load_label_map(bad_class)

    unsupported = tmp_path / "unsupported.json"
    unsupported.write_text(
        json.dumps({"ramp": "missing_or_inaccessible_wheelchair_ramps"}),
        encoding="utf-8",
    )
    with pytest.raises(ClassMapConfigError):
        load_label_map(unsupported)

    not_object = tmp_path / "not-object.json"
    not_object.write_text(json.dumps(["pothole"]), encoding="utf-8")
    with pytest.raises(ClassMapConfigError):
        load_label_map(not_object)


# ---------------------------------------------------------------------------
# Preprocessing and box selection
# ---------------------------------------------------------------------------


def test_preprocess_converts_rgb_to_bgr_and_keeps_original_size() -> None:
    data = make_image_bytes(size=(120, 80), color=(10, 20, 30))
    prepared = preprocess_image_bytes(data)
    assert prepared.original_width == 120
    assert prepared.original_height == 80
    assert prepared.inference_width == 120
    assert prepared.inference_height == 80
    assert prepared.bgr.shape == (80, 120, 3)
    assert tuple(int(value) for value in prepared.bgr[0, 0]) == (30, 20, 10)


def test_preprocess_scales_large_images_for_inference() -> None:
    data = make_image_bytes(size=(2000, 1000))
    prepared = preprocess_image_bytes(data)
    assert prepared.original_width == 2000
    assert prepared.original_height == 1000
    assert max(prepared.inference_width, prepared.inference_height) == 1600
    assert prepared.inference_width == 1600
    assert prepared.inference_height == 800


def test_preprocess_rejects_bad_image_data() -> None:
    with pytest.raises(ImagePreprocessError):
        preprocess_image_bytes(b"")
    with pytest.raises(ImagePreprocessError):
        preprocess_image_bytes(b"not an image")
    gif = io.BytesIO()
    Image.new("RGB", (8, 8), (1, 2, 3)).save(gif, format="GIF")
    with pytest.raises(ImagePreprocessError):
        preprocess_image_bytes(gif.getvalue())


def test_select_detections_filters_classifies_and_clamps_boxes() -> None:
    label_map = build_label_map()
    raw = [
        RawDetection("car", 0.91, 10, 20, 110, 70),
        RawDetection("car", 0.20, 10, 20, 110, 70),
        RawDetection("person", 0.99, 0, 0, 50, 50),
        RawDetection("bench", 0.55, -30, -20, 260, 240),
        RawDetection("truck", math.nan, 0, 0, 10, 10),
        RawDetection("bus", 0.70, 50, 50, 50, 50),
        RawDetection("motorcycle", 1.40, 0, 0, 20, 10),
    ]
    detections = select_detections(
        raw,
        inference_width=200,
        inference_height=100,
        confidence_threshold=0.35,
        label_map=label_map,
        max_detections=25,
    )
    assert [item.raw_label for item in detections] == [
        "motorcycle",
        "car",
        "bench",
    ]
    motorcycle, car, bench = detections
    assert motorcycle.confidence == 1.0
    assert car.obstruction_class == "vehicles_blocking_footpaths"
    assert bench.obstruction_class == "other_detectable_obstacles"
    assert bench.bbox_x == 0.0
    assert bench.bbox_y == 0.0
    assert bench.bbox_width == 1.0
    assert bench.bbox_height == 1.0
    assert 0 <= car.bbox_x < 1 and 0 < car.bbox_width <= 1
    assert car.bbox_x + car.bbox_width <= 1.0
    assert car.bbox_y + car.bbox_height <= 1.0

    limited = select_detections(
        raw,
        inference_width=200,
        inference_height=100,
        confidence_threshold=0.35,
        label_map=label_map,
        max_detections=1,
    )
    assert len(limited) == 1
    assert limited[0].raw_label == "motorcycle"


# ---------------------------------------------------------------------------
# Real model inference (PyTorch + YOLO11n)
# ---------------------------------------------------------------------------


def test_detector_unavailable_without_weights_or_when_disabled(
    tmp_path: Path,
) -> None:
    missing = get_settings().model_copy(
        update={"yolo_weights_path": str(tmp_path / "missing.pt")}
    )
    assert unavailable_reason(missing) is not None
    detector = YoloDetector(missing)
    with pytest.raises(DetectorUnavailableError):
        detector.detect(preprocess_image_bytes(make_image_bytes()).bgr)

    disabled = get_settings().model_copy(update={"ai_detection_enabled": False})
    with pytest.raises(DetectorUnavailableError):
        YoloDetector(disabled).detect(
            preprocess_image_bytes(make_image_bytes()).bgr
        )


@requires_weights
def test_real_yolo_inference_detects_bus_in_photo() -> None:
    assert BUS_IMAGE.is_file()
    data = BUS_IMAGE.read_bytes()
    prepared = preprocess_image_bytes(data)
    detector = YoloDetector(get_settings())
    raw = detector.detect(prepared.bgr)

    assert raw, "The real model returned no detections for the bus photo."
    assert any(
        item.label == "bus" and item.confidence >= detector.confidence_threshold
        for item in raw
    )
    for item in raw:
        assert 0 <= item.x1 < item.x2 <= prepared.inference_width
        assert 0 <= item.y1 < item.y2 <= prepared.inference_height
    expected_sha = hashlib.sha256(
        Path(get_settings().yolo_weights_path).read_bytes()
    ).hexdigest()
    assert detector.weights_sha256 == expected_sha

    detections = select_detections(
        raw,
        inference_width=prepared.inference_width,
        inference_height=prepared.inference_height,
        confidence_threshold=detector.confidence_threshold,
        label_map=build_label_map(),
        max_detections=25,
    )
    assert any(
        item.raw_label == "bus"
        and item.obstruction_class == "vehicles_blocking_footpaths"
        for item in detections
    )
    # The photo has people, but people are not an obstruction class.
    assert all(item.raw_label != "person" for item in detections)
    assert all(item.obstruction_class != "potholes" for item in detections)


@requires_weights
def test_real_yolo_inference_on_blank_image_has_no_detections() -> None:
    blank = make_image_bytes(size=(640, 480), color=(255, 255, 255))
    detector = YoloDetector(get_settings())
    raw = detector.detect(preprocess_image_bytes(blank).bgr)
    assert raw == []


# ---------------------------------------------------------------------------
# API: analyze, capabilities, access control, storage
# ---------------------------------------------------------------------------


@requires_weights
async def test_analyze_endpoint_stores_real_model_result(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    report, image_id, _, _ = await create_report_with_image(
        api_client,
        db_session,
        image_bytes=BUS_IMAGE.read_bytes(),
        filename="bus.jpg",
    )
    response = await api_client.post(
        f"/api/v1/reports/{report['id']}/images/{image_id}/analyze",
        headers=csrf_headers(api_client),
    )
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["model_name"] == "yolo11n"
    assert body["model_license"] == "AGPL-3.0"
    assert body["model_version"] != "unknown"
    assert body["weights_sha256"] == hashlib.sha256(
        Path(get_settings().yolo_weights_path).read_bytes()
    ).hexdigest()
    assert body["image_width"] == 810
    assert body["image_height"] == 1080
    assert body["confidence_threshold"] == pytest.approx(
        get_settings().yolo_confidence_threshold
    )
    assert body["inference_ms"] >= 0
    assert body["detection_count"] == len(body["detections"]) >= 1
    bus_detections = [
        item for item in body["detections"] if item["raw_label"] == "bus"
    ]
    assert bus_detections
    bus = bus_detections[0]
    assert bus["obstruction_class"] == "vehicles_blocking_footpaths"
    assert bus["obstruction_class_label"] == "Vehicles Blocking Footpaths"
    assert 0 < bus["confidence"] <= 1
    assert 0 <= bus["bbox"]["x"] < 1
    assert 0 <= bus["bbox"]["y"] < 1
    assert 0 < bus["bbox"]["width"] <= 1
    assert 0 < bus["bbox"]["height"] <= 1
    assert bus["bbox"]["x"] + bus["bbox"]["width"] <= 1.0

    analysis_count = (
        await db_session.execute(
            select(func.count()).select_from(ReportImageAnalysis)
        )
    ).scalar_one()
    detection_count = (
        await db_session.execute(select(func.count()).select_from(ImageDetection))
    ).scalar_one()
    assert analysis_count == 1
    assert detection_count == body["detection_count"]

    detail = await api_client.get(f"/api/v1/reports/{report['id']}")
    assert detail.status_code == 200
    stored = detail.json()["images"][0]["analysis"]
    assert stored is not None
    assert stored["id"] == body["id"]
    assert stored["detection_count"] == body["detection_count"]
    assert [item["id"] for item in stored["detections"]] == [
        item["id"] for item in body["detections"]
    ]

    # A second analysis replaces the first result.
    again = await api_client.post(
        f"/api/v1/reports/{report['id']}/images/{image_id}/analyze",
        headers=csrf_headers(api_client),
    )
    assert again.status_code == 200
    assert again.json()["id"] != body["id"]
    assert (
        await db_session.execute(
            select(func.count()).select_from(ReportImageAnalysis)
        )
    ).scalar_one() == 1


async def test_analyze_filters_and_stores_with_test_double(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    detector = FixedTestDetector(
        [
            RawDetection("car", 0.91, 10, 20, 130, 220),
            RawDetection("person", 0.99, 0, 0, 100, 100),
            RawDetection("car", 0.10, 0, 0, 100, 100),
            RawDetection("bench", 0.55, 0, 0, 240, 320),
        ]
    )
    app.dependency_overrides[get_detector] = lambda: detector
    report, image_id, _, _ = await create_report_with_image(
        api_client, db_session
    )
    response = await api_client.post(
        f"/api/v1/reports/{report['id']}/images/{image_id}/analyze",
        headers=csrf_headers(api_client),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["model_name"] == "test-detector"
    assert body["detection_count"] == 2
    assert body["image_width"] == 240
    assert body["image_height"] == 320
    assert [item["raw_label"] for item in body["detections"]] == ["car", "bench"]
    car, bench = body["detections"]
    assert car["obstruction_class"] == "vehicles_blocking_footpaths"
    assert car["confidence"] == pytest.approx(0.91)
    assert car["bbox"] == pytest.approx(
        {"x": round(10 / 240, 5), "y": round(20 / 320, 5),
         "width": round(120 / 240, 5), "height": round(200 / 320, 5)}
    )
    assert bench["bbox"] == {"x": 0.0, "y": 0.0, "width": 1.0, "height": 1.0}
    assert all(item["raw_label"] != "person" for item in body["detections"])

    stored = (
        await db_session.execute(
            select(ReportImageAnalysis).where(
                ReportImageAnalysis.image_id == uuid.UUID(image_id)
            )
        )
    ).scalar_one()
    assert stored.detection_count == 2


async def test_upload_response_keeps_analysis_null(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    report, _, _, _ = await create_report_with_image(api_client, db_session)
    response = await api_client.get(f"/api/v1/reports/{report['id']}")
    assert response.status_code == 200
    image = response.json()["images"][0]
    assert image["analysis"] is None


async def test_analyze_requires_owner_and_authentication(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    detector = FixedTestDetector([RawDetection("car", 0.9, 0, 0, 100, 100)])
    app.dependency_overrides[get_detector] = lambda: detector
    report, image_id, owner_cookies, _ = await create_report_with_image(
        api_client, db_session
    )
    url = f"/api/v1/reports/{report['id']}/images/{image_id}/analyze"

    # Another signed-in user.
    await register_user(api_client)
    other = await api_client.post(url, headers=csrf_headers(api_client))
    assert other.status_code == 403

    # Owner, but an image that does not exist.
    use_cookies(api_client, owner_cookies)
    missing_image = await api_client.post(
        f"/api/v1/reports/{report['id']}/images/{uuid.uuid4()}/analyze",
        headers=csrf_headers(api_client),
    )
    assert missing_image.status_code == 404
    missing_report = await api_client.post(
        f"/api/v1/reports/{uuid.uuid4()}/images/{image_id}/analyze",
        headers=csrf_headers(api_client),
    )
    assert missing_report.status_code == 404

    # Guest without a CSRF pair: 403 (CSRF runs first).
    api_client.cookies.clear()
    guest = await api_client.post(url)
    assert guest.status_code == 403

    # Guest with a matching CSRF cookie and header: 401.
    settings = get_settings()
    api_client.cookies.set(settings.csrf_cookie_name, "guest-csrf-token")
    guest = await api_client.post(
        url, headers={settings.csrf_header_name: "guest-csrf-token"}
    )
    assert guest.status_code == 401


async def test_analyze_returns_503_when_model_is_unavailable(
    api_client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
) -> None:
    missing = get_settings().model_copy(
        update={"yolo_weights_path": str(tmp_path / "missing.pt")}
    )
    app.dependency_overrides[get_detector] = lambda: YoloDetector(missing)
    report, image_id, _, _ = await create_report_with_image(
        api_client, db_session
    )
    response = await api_client.post(
        f"/api/v1/reports/{report['id']}/images/{image_id}/analyze",
        headers=csrf_headers(api_client),
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "AI detection is not available."
    assert (
        await db_session.execute(
            select(func.count()).select_from(ReportImageAnalysis)
        )
    ).scalar_one() == 0


async def test_analyze_returns_422_for_corrupt_stored_image(
    api_client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
) -> None:
    detector = FixedTestDetector([])
    app.dependency_overrides[get_detector] = lambda: detector
    report, image_id, _, _ = await create_report_with_image(
        api_client, db_session
    )
    image = (
        await db_session.execute(
            select(ReportImage).where(ReportImage.id == uuid.UUID(image_id))
        )
    ).scalar_one()
    storage = LocalStorage(tmp_path / "uploads")
    storage.save(image.image_path, b"this is not an image file")

    response = await api_client.post(
        f"/api/v1/reports/{report['id']}/images/{image_id}/analyze",
        headers=csrf_headers(api_client),
    )
    assert response.status_code == 422
    assert (
        await db_session.execute(
            select(func.count()).select_from(ReportImageAnalysis)
        )
    ).scalar_one() == 0


async def test_capabilities_endpoint(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/ai/capabilities")
    assert response.status_code == 401

    await register_user(api_client)
    response = await api_client.get("/api/v1/ai/capabilities")
    assert response.status_code == 200
    body = response.json()
    assert body["model"]["name"] == "yolo11n"
    assert body["model"]["license"] == "AGPL-3.0"
    assert body["model"]["source"].startswith("https://github.com/ultralytics/")
    assert len(body["classes"]) == 8
    statuses = {item["key"]: item["status"] for item in body["classes"]}
    assert statuses["vehicles_blocking_footpaths"] == "supported"
    assert statuses["potholes"] == "requires_training"
    assert (
        statuses["missing_or_inaccessible_wheelchair_ramps"]
        == "not_supported"
    )
    assert body["available"] == weights_available()


async def test_delete_report_cascades_analysis_rows(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    detector = FixedTestDetector(
        [RawDetection("bench", 0.8, 0, 0, 50, 50)]
    )
    app.dependency_overrides[get_detector] = lambda: detector
    report, image_id, _, _ = await create_report_with_image(
        api_client, db_session
    )
    analyze = await api_client.post(
        f"/api/v1/reports/{report['id']}/images/{image_id}/analyze",
        headers=csrf_headers(api_client),
    )
    assert analyze.status_code == 200
    assert (
        await db_session.execute(
            select(func.count()).select_from(ImageDetection)
        )
    ).scalar_one() == 1

    delete = await api_client.delete(
        f"/api/v1/reports/{report['id']}",
        headers=csrf_headers(api_client),
    )
    assert delete.status_code == 204
    assert (
        await db_session.execute(
            select(func.count()).select_from(ReportImageAnalysis)
        )
    ).scalar_one() == 0
    assert (
        await db_session.execute(
            select(func.count()).select_from(ImageDetection)
        )
    ).scalar_one() == 0
