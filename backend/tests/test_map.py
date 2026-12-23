import io
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.services import geocoding
from app.services.geocoding import (
    GeocodingRateLimitedError,
    GeocodingUnavailableError,
    geocoding_service,
)

PASSWORD = "Correct-Horse-9"
DELHI = {"lat": 28.6139, "lon": 77.2090}


def unique_email(prefix: str = "map-user") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


def csrf_headers(client: AsyncClient) -> dict[str, str]:
    settings = get_settings()
    token = client.cookies.get(settings.csrf_cookie_name)
    assert token
    return {settings.csrf_header_name: token}


async def register_user(client: AsyncClient, full_name: str = "Map User") -> dict:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": unique_email(),
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201
    return response.json()


async def make_category(db_session: AsyncSession, name: str | None = None):
    from app.models import ObstructionCategory

    category = ObstructionCategory(
        name=name or f"Map category {uuid.uuid4().hex[:10]}",
        description="Category for map tests",
    )
    db_session.add(category)
    await db_session.flush()
    return category


async def create_report(
    client: AsyncClient,
    category_id: uuid.UUID,
    latitude: float,
    longitude: float,
    *,
    severity: str = "high",
    description: str = "Obstruction on the footpath near the crossing.",
) -> dict:
    response = await client.post(
        "/api/v1/reports",
        json={
            "category_id": str(category_id),
            "description": description,
            "latitude": latitude,
            "longitude": longitude,
            "severity": severity,
        },
        headers=csrf_headers(client),
    )
    assert response.status_code == 201, response.text
    return response.json()


async def set_status(
    db_session: AsyncSession,
    report_id: str,
    status: str,
) -> None:
    await db_session.execute(
        text(
            "UPDATE obstruction_reports SET verification_status = :status "
            "WHERE id = :id"
        ),
        {"status": status, "id": report_id},
    )
    await db_session.flush()


async def expire_report(db_session: AsyncSession, report_id: str) -> None:
    await db_session.execute(
        text(
            "UPDATE obstruction_reports SET expires_at = :past WHERE id = :id"
        ),
        {"past": datetime.now(UTC) - timedelta(hours=1), "id": report_id},
    )
    await db_session.flush()


def jpeg_bytes() -> bytes:
    image = Image.new("RGB", (12, 12), (200, 40, 40))
    output = io.BytesIO()
    image.save(output, format="JPEG")
    return output.getvalue()


@pytest.fixture(autouse=True)
def reset_geocoding_state():
    geocoding_service.reset_state()
    yield
    geocoding_service.reset_state()


async def test_map_obstructions_bbox_filters_pagination_and_auth(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await register_user(api_client)
    category_a = await make_category(
        db_session, f"Potholes {uuid.uuid4().hex[:6]}"
    )
    category_b = await make_category(
        db_session, f"Construction Barriers {uuid.uuid4().hex[:6]}"
    )

    long_description = "Very long description " + ("x" * 240)
    delhi_high = await create_report(
        api_client,
        category_a.id,
        28.6139,
        77.2090,
        severity="high",
        description=long_description,
    )
    delhi_low = await create_report(
        api_client, category_a.id, 28.6200, 77.2200, severity="low"
    )
    delhi_verified = await create_report(
        api_client,
        category_a.id,
        28.6300,
        77.2300,
        severity="medium",
    )
    await set_status(db_session, delhi_verified["id"], "verified")
    delhi_other = await create_report(
        api_client,
        category_b.id,
        28.6600,
        77.2600,
        severity="medium",
    )
    delhi_rejected = await create_report(
        api_client, category_a.id, 28.6400, 77.2400, severity="high"
    )
    await set_status(db_session, delhi_rejected["id"], "rejected")
    delhi_expired = await create_report(
        api_client, category_a.id, 28.6500, 77.2500, severity="low"
    )
    await expire_report(db_session, delhi_expired["id"])
    mumbai = await create_report(
        api_client, category_a.id, 19.0760, 72.8777, severity="low"
    )

    upload = await api_client.post(
        f"/api/v1/reports/{delhi_high['id']}/images",
        files=[("files", ("photo.jpg", jpeg_bytes(), "image/jpeg"))],
        headers=csrf_headers(api_client),
    )
    assert upload.status_code == 201

    delhi_bbox = {
        "min_lon": 77.0,
        "min_lat": 28.4,
        "max_lon": 77.4,
        "max_lat": 28.8,
    }
    scope = {**delhi_bbox, "category_id": str(category_a.id)}

    response = await api_client.get("/api/v1/map/obstructions", params=scope)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert body["pages"] == 1
    assert body["page"] == 1
    assert body["page_size"] == 100
    items = {item["id"]: item for item in body["items"]}
    assert set(items) == {
        delhi_high["id"],
        delhi_low["id"],
        delhi_verified["id"],
    }
    high_item = items[delhi_high["id"]]
    assert high_item["category"]["name"] == category_a.name
    assert high_item["severity"] == "high"
    assert high_item["verification_status"] == "pending"
    assert high_item["is_active"] is True
    assert high_item["has_image"] is True
    assert high_item["latitude"] == pytest.approx(28.6139)
    assert high_item["longitude"] == pytest.approx(77.209)
    assert len(high_item["description"]) <= 180
    assert high_item["description"].endswith("…")
    assert "reporter" not in high_item
    assert "images" not in high_item
    assert items[delhi_low["id"]]["has_image"] is False
    assert delhi_rejected["id"] not in items
    assert delhi_expired["id"] not in items
    assert mumbai["id"] not in items

    high_only = await api_client.get(
        "/api/v1/map/obstructions",
        params={**scope, "severity": "high"},
    )
    assert high_only.json()["total"] == 1
    assert high_only.json()["items"][0]["id"] == delhi_high["id"]

    by_category = await api_client.get(
        "/api/v1/map/obstructions",
        params={**delhi_bbox, "category_id": str(category_b.id)},
    )
    assert by_category.json()["total"] == 1
    assert by_category.json()["items"][0]["id"] == delhi_other["id"]

    verified_only = await api_client.get(
        "/api/v1/map/obstructions",
        params={**scope, "status": "verified"},
    )
    assert verified_only.json()["total"] == 1
    assert verified_only.json()["items"][0]["verification_status"] == "verified"

    rejected_history = await api_client.get(
        "/api/v1/map/obstructions",
        params={
            **scope,
            "status": "rejected",
            "active_only": "false",
        },
    )
    rejected_body = rejected_history.json()
    assert rejected_body["total"] == 1
    assert rejected_body["items"][0]["id"] == delhi_rejected["id"]
    assert rejected_body["items"][0]["verification_status"] == "rejected"
    assert rejected_body["items"][0]["is_active"] is False

    expired_history = await api_client.get(
        "/api/v1/map/obstructions",
        params={
            **scope,
            "status": "expired",
            "active_only": "false",
        },
    )
    expired_body = expired_history.json()
    assert expired_body["total"] == 1
    assert expired_body["items"][0]["id"] == delhi_expired["id"]
    assert expired_body["items"][0]["verification_status"] == "expired"
    assert expired_body["items"][0]["is_active"] is False

    history = await api_client.get(
        "/api/v1/map/obstructions",
        params={**scope, "active_only": "false"},
    )
    assert history.json()["total"] == 5

    page_one = await api_client.get(
        "/api/v1/map/obstructions",
        params={**scope, "page": 1, "page_size": 2},
    )
    page_two = await api_client.get(
        "/api/v1/map/obstructions",
        params={**scope, "page": 2, "page_size": 2},
    )
    assert page_one.json()["total"] == 3
    assert page_one.json()["pages"] == 2
    assert len(page_one.json()["items"]) == 2
    assert len(page_two.json()["items"]) == 1
    assert {
        item["id"]
        for item in page_one.json()["items"] + page_two.json()["items"]
    } == {delhi_high["id"], delhi_low["id"], delhi_verified["id"]}

    missing_bbox = await api_client.get("/api/v1/map/obstructions")
    assert missing_bbox.status_code == 422
    assert "min_lon" in missing_bbox.json()["detail"]
    partial = await api_client.get(
        "/api/v1/map/obstructions", params={"min_lon": 77.0}
    )
    assert partial.status_code == 422
    inverted = await api_client.get(
        "/api/v1/map/obstructions",
        params={
            "min_lon": 78,
            "min_lat": 28,
            "max_lon": 77,
            "max_lat": 29,
        },
    )
    assert inverted.status_code == 422
    out_of_range = await api_client.get(
        "/api/v1/map/obstructions",
        params={
            "min_lon": 77,
            "min_lat": -91,
            "max_lon": 78,
            "max_lat": 29,
        },
    )
    assert out_of_range.status_code == 422
    assert (
        await api_client.get(
            "/api/v1/map/obstructions", params={**delhi_bbox, "severity": "x"}
        )
    ).status_code == 422
    assert (
        await api_client.get(
            "/api/v1/map/obstructions", params={**delhi_bbox, "status": "x"}
        )
    ).status_code == 422
    assert (
        await api_client.get(
            "/api/v1/map/obstructions",
            params={**delhi_bbox, "category_id": "not-a-uuid"},
        )
    ).status_code == 422
    assert (
        await api_client.get(
            "/api/v1/map/obstructions",
            params={**delhi_bbox, "page": 0},
        )
    ).status_code == 422
    assert (
        await api_client.get(
            "/api/v1/map/obstructions",
            params={**delhi_bbox, "page_size": 201},
        )
    ).status_code == 422

    api_client.cookies.clear()
    anonymous = await api_client.get(
        "/api/v1/map/obstructions", params=delhi_bbox
    )
    assert anonymous.status_code == 401


async def test_nearby_obstructions_distance_sort_radius_filters_and_auth(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await register_user(api_client)
    category_a = await make_category(
        db_session, f"Potholes {uuid.uuid4().hex[:6]}"
    )
    category_b = await make_category(
        db_session, f"Construction Barriers {uuid.uuid4().hex[:6]}"
    )

    near_a = await create_report(
        api_client, category_a.id, 28.6148, 77.2090, severity="high"
    )
    near_b = await create_report(
        api_client, category_a.id, 28.6139, 77.2142, severity="low"
    )
    await set_status(db_session, near_b["id"], "verified")
    near_other = await create_report(
        api_client, category_b.id, 28.6142, 77.2093, severity="medium"
    )
    far_c = await create_report(
        api_client, category_a.id, 28.6319, 77.2090, severity="medium"
    )
    mumbai = await create_report(
        api_client, category_a.id, 19.0760, 72.8777, severity="low"
    )
    expired_near = await create_report(
        api_client, category_a.id, 28.6140, 77.2091, severity="low"
    )
    await expire_report(db_session, expired_near["id"])
    rejected_near = await create_report(
        api_client, category_a.id, 28.6141, 77.2092, severity="low"
    )
    await set_status(db_session, rejected_near["id"], "rejected")

    scope = {**DELHI, "category_id": str(category_a.id)}
    response = await api_client.get(
        "/api/v1/map/nearby",
        params={**scope, "radius_m": 1000},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["pages"] == 1
    assert body["page"] == 1
    assert body["page_size"] == 20
    assert body["radius_m"] == 1000
    assert body["latitude"] == pytest.approx(DELHI["lat"])
    assert body["longitude"] == pytest.approx(DELHI["lon"])
    items = body["items"]
    assert [item["id"] for item in items] == [near_a["id"], near_b["id"]]
    assert 80 <= items[0]["distance_m"] <= 130
    assert 450 <= items[1]["distance_m"] <= 560
    assert items[0]["distance_m"] <= items[1]["distance_m"]
    assert items[0]["has_image"] is False
    assert "reporter" not in items[0]
    assert mumbai["id"] not in [item["id"] for item in items]

    default_radius = await api_client.get(
        "/api/v1/map/nearby", params=scope
    )
    assert default_radius.status_code == 200
    assert default_radius.json()["radius_m"] == (
        get_settings().map_default_radius_m
    )
    assert default_radius.json()["total"] == 2

    wider = await api_client.get(
        "/api/v1/map/nearby",
        params={**scope, "radius_m": 2500},
    )
    wider_items = wider.json()["items"]
    assert wider.json()["total"] == 3
    assert [item["id"] for item in wider_items] == [
        near_a["id"],
        near_b["id"],
        far_c["id"],
    ]
    assert 1900 <= wider_items[2]["distance_m"] <= 2100
    assert wider_items[0]["distance_m"] < wider_items[2]["distance_m"]

    by_category = await api_client.get(
        "/api/v1/map/nearby",
        params={**DELHI, "radius_m": 2500, "category_id": str(category_b.id)},
    )
    assert by_category.json()["total"] == 1
    assert by_category.json()["items"][0]["id"] == near_other["id"]

    high_only = await api_client.get(
        "/api/v1/map/nearby",
        params={**scope, "radius_m": 2500, "severity": "high"},
    )
    assert high_only.json()["total"] == 1
    assert high_only.json()["items"][0]["id"] == near_a["id"]

    verified_only = await api_client.get(
        "/api/v1/map/nearby",
        params={**scope, "radius_m": 1000, "status": "verified"},
    )
    assert verified_only.json()["total"] == 1
    assert verified_only.json()["items"][0]["id"] == near_b["id"]

    rejected_history = await api_client.get(
        "/api/v1/map/nearby",
        params={
            **scope,
            "radius_m": 1000,
            "status": "rejected",
            "active_only": "false",
        },
    )
    rejected_body = rejected_history.json()
    assert rejected_body["total"] == 1
    assert rejected_body["items"][0]["id"] == rejected_near["id"]
    assert rejected_body["items"][0]["is_active"] is False

    expired_history = await api_client.get(
        "/api/v1/map/nearby",
        params={
            **scope,
            "radius_m": 1000,
            "status": "expired",
            "active_only": "false",
        },
    )
    expired_body = expired_history.json()
    assert expired_body["total"] == 1
    assert expired_body["items"][0]["id"] == expired_near["id"]
    assert expired_body["items"][0]["is_active"] is False

    all_near = await api_client.get(
        "/api/v1/map/nearby",
        params={**scope, "radius_m": 1000, "active_only": "false"},
    )
    assert all_near.json()["total"] == 4

    page_one = await api_client.get(
        "/api/v1/map/nearby",
        params={**scope, "radius_m": 2500, "page": 1, "page_size": 2},
    )
    page_two = await api_client.get(
        "/api/v1/map/nearby",
        params={**scope, "radius_m": 2500, "page": 2, "page_size": 2},
    )
    assert page_one.json()["total"] == 3
    assert page_one.json()["pages"] == 2
    assert len(page_one.json()["items"]) == 2
    assert len(page_two.json()["items"]) == 1
    assert page_two.json()["items"][0]["id"] == far_c["id"]
    assert (
        page_one.json()["items"][1]["distance_m"]
        <= page_two.json()["items"][0]["distance_m"]
    )

    invalid_checks = [
        {**DELHI, "lat": 91},
        {**DELHI, "lat": -91},
        {**DELHI, "lon": 181},
        {**DELHI, "lon": -181},
        {"lat": "abc", "lon": 77.2},
        {"lat": 28.6},
        {**DELHI, "radius_m": 0},
        {**DELHI, "radius_m": get_settings().map_max_radius_m + 1},
        {**DELHI, "page": 0},
        {**DELHI, "page_size": 101},
        {**DELHI, "severity": "extreme"},
        {**DELHI, "status": "unknown"},
        {**DELHI, "category_id": "not-a-uuid"},
    ]
    for params in invalid_checks:
        bad = await api_client.get("/api/v1/map/nearby", params=params)
        assert bad.status_code == 422, (params, bad.text)

    api_client.cookies.clear()
    anonymous = await api_client.get(
        "/api/v1/map/nearby", params={**DELHI, "radius_m": 1000}
    )
    assert anonymous.status_code == 401


def fake_nominatim_results() -> list[dict]:
    return [
        {
            "place_id": 123,
            "display_name": "Connaught Place, New Delhi, Delhi, India",
            "lat": "28.6315",
            "lon": "77.2167",
            "type": "suburb",
            "importance": 0.81,
            "boundingbox": ["28.62", "28.64", "77.20", "77.23"],
        },
        {
            "place_id": 999,
            "display_name": "Broken result",
            "lat": "999",
            "lon": "77.2",
        },
    ]


async def test_geocoding_search_parsing_cache_auth_and_errors(
    api_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api_client.cookies.clear()
    anonymous = await api_client.get(
        "/api/v1/geocoding/search", params={"q": "Delhi"}
    )
    assert anonymous.status_code == 401

    await register_user(api_client)
    fast_settings = get_settings().model_copy(
        update={"geocoding_min_interval_seconds": 0}
    )
    monkeypatch.setattr(
        "app.services.geocoding.get_settings", lambda: fast_settings
    )

    calls: list[tuple[str, int]] = []

    async def fake_search(query: str, limit: int, settings):
        calls.append((query, limit))
        return fake_nominatim_results()

    monkeypatch.setattr(geocoding, "_nominatim_search", fake_search)

    response = await api_client.get(
        "/api/v1/geocoding/search",
        params={"q": "  Connaught   Place ", "limit": 5},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["query"] == "Connaught Place"
    assert len(body["results"]) == 1
    result = body["results"][0]
    assert result["place_id"] == 123
    assert result["display_name"] == "Connaught Place, New Delhi, Delhi, India"
    assert result["latitude"] == pytest.approx(28.6315)
    assert result["longitude"] == pytest.approx(77.2167)
    assert result["result_type"] == "suburb"
    assert result["importance"] == pytest.approx(0.81)
    assert result["bounding_box"] == {
        "south": 28.62,
        "north": 28.64,
        "west": 77.2,
        "east": 77.23,
    }
    assert calls == [("Connaught Place", 5)]

    cached = await api_client.get(
        "/api/v1/geocoding/search",
        params={"q": "connaught place", "limit": 5},
    )
    assert cached.status_code == 200
    assert len(cached.json()["results"]) == 1
    assert calls == [("Connaught Place", 5)]

    limited = await api_client.get(
        "/api/v1/geocoding/search",
        params={"q": "India Gate", "limit": 3},
    )
    assert limited.status_code == 200
    assert calls[-1] == ("India Gate", 3)
    assert len(calls) == 2

    assert (
        await api_client.get(
            "/api/v1/geocoding/search", params={"q": "Delhi", "limit": 11}
        )
    ).status_code == 422
    assert (
        await api_client.get(
            "/api/v1/geocoding/search", params={"q": "Delhi", "limit": 0}
        )
    ).status_code == 422
    assert (
        await api_client.get("/api/v1/geocoding/search", params={"q": "a"})
    ).status_code == 422
    short_message = await api_client.get(
        "/api/v1/geocoding/search", params={"q": " a "}
    )
    assert short_message.status_code == 422
    assert short_message.json()["detail"] == "Enter at least 2 characters to search."

    async def empty_search(query: str, limit: int, settings):
        return []

    monkeypatch.setattr(geocoding, "_nominatim_search", empty_search)
    empty = await api_client.get(
        "/api/v1/geocoding/search", params={"q": "Nowhere Place"}
    )
    assert empty.status_code == 200
    assert empty.json()["results"] == []

    async def unavailable_search(query: str, limit: int, settings):
        raise GeocodingUnavailableError("down")

    monkeypatch.setattr(geocoding, "_nominatim_search", unavailable_search)
    unavailable = await api_client.get(
        "/api/v1/geocoding/search", params={"q": "Mumbai Fort"}
    )
    assert unavailable.status_code == 502
    assert unavailable.json()["detail"] == (
        "Location search is not available now. Try again later."
    )

    async def rate_limited_search(query: str, limit: int, settings):
        raise GeocodingRateLimitedError("slow down")

    monkeypatch.setattr(geocoding, "_nominatim_search", rate_limited_search)
    rate_limited = await api_client.get(
        "/api/v1/geocoding/search", params={"q": "Chennai Central"}
    )
    assert rate_limited.status_code == 503
    assert rate_limited.json()["detail"] == (
        "Location search is busy. Try again in a moment."
    )

    disabled_settings = fast_settings.model_copy(
        update={"geocoding_enabled": False}
    )
    monkeypatch.setattr(
        "app.services.geocoding.get_settings", lambda: disabled_settings
    )
    disabled = await api_client.get(
        "/api/v1/geocoding/search", params={"q": "Kolkata Park Street"}
    )
    assert disabled.status_code == 503
    assert disabled.json()["detail"] == "Location search is not available."


async def test_geocoding_throttles_requests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    throttled = get_settings().model_copy(
        update={
            "geocoding_min_interval_seconds": 0.06,
            "geocoding_cache_ttl_seconds": 0,
        }
    )
    monkeypatch.setattr("app.services.geocoding.get_settings", lambda: throttled)

    moments: list[float] = []

    async def fake_search(query: str, limit: int, settings):
        moments.append(time.monotonic())
        return fake_nominatim_results()

    monkeypatch.setattr(geocoding, "_nominatim_search", fake_search)
    geocoding_service.reset_state()

    await geocoding_service.search("Delhi")
    await geocoding_service.search("Mumbai")
    assert len(moments) == 2
    assert moments[1] - moments[0] >= 0.05


async def test_nominatim_request_uses_user_agent_and_india_filter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict = {}

    class FakeResponse:
        status_code = 200

        def json(self):
            return [
                {
                    "place_id": 7,
                    "display_name": "Delhi, India",
                    "lat": "28.6139",
                    "lon": "77.2090",
                }
            ]

    class FakeAsyncClient:
        def __init__(self, **kwargs):
            captured["timeout"] = kwargs.get("timeout")

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params=None, headers=None):
            captured["url"] = url
            captured["params"] = params
            captured["headers"] = headers
            return FakeResponse()

    monkeypatch.setattr(geocoding.httpx, "AsyncClient", FakeAsyncClient)
    settings = get_settings().model_copy(update={"geocoding_enabled": True})
    raw = await geocoding._nominatim_search("Delhi", 4, settings)

    assert raw[0]["place_id"] == 7
    assert captured["url"].endswith("/search")
    assert captured["headers"]["User-Agent"].startswith("PathAbleAI/")
    assert captured["headers"]["Accept-Language"] == "en"
    assert captured["params"]["format"] == "jsonv2"
    assert captured["params"]["limit"] == 4
    assert captured["params"]["countrycodes"] == "in"
    assert captured["params"]["q"] == "Delhi"


async def test_nominatim_rate_limit_response_is_mapped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeResponse:
        status_code = 429

    class FakeAsyncClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params=None, headers=None):
            return FakeResponse()

    monkeypatch.setattr(geocoding.httpx, "AsyncClient", FakeAsyncClient)
    settings = get_settings().model_copy(update={"geocoding_enabled": True})
    with pytest.raises(GeocodingRateLimitedError):
        await geocoding._nominatim_search("Delhi", 4, settings)


async def test_nominatim_forbidden_response_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeResponse:
        status_code = 403

    class FakeAsyncClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params=None, headers=None):
            return FakeResponse()

    monkeypatch.setattr(geocoding.httpx, "AsyncClient", FakeAsyncClient)
    settings = get_settings().model_copy(update={"geocoding_enabled": True})
    with pytest.raises(GeocodingUnavailableError):
        await geocoding._nominatim_search("Delhi", 4, settings)
