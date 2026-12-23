import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.services import osm as osm_service
from app.services.osm import OsmService

PASSWORD = "Correct-Horse-9"


def unique_email(prefix: str = "acc-user") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


async def register_user(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Accessibility User",
            "email": unique_email(),
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201


async def make_category(db_session: AsyncSession, name: str | None = None):
    from app.models import ObstructionCategory

    category = ObstructionCategory(
        name=name or f"Accessibility category {uuid.uuid4().hex[:10]}",
        description="Category for accessibility tests",
    )
    db_session.add(category)
    await db_session.flush()
    return category


async def create_report(
    client: AsyncClient, category_id, lat=28.6139, lon=77.2090, severity="high"
):
    from app.api.deps import get_settings as _  # noqa

    settings = get_settings()
    token = client.cookies.get(settings.csrf_cookie_name)
    assert token
    response = await client.post(
        "/api/v1/reports",
        json={
            "category_id": str(category_id),
            "description": "Obstruction for accessibility test.",
            "latitude": lat,
            "longitude": lon,
            "severity": severity,
        },
        headers={settings.csrf_header_name: token},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def set_status(db_session: AsyncSession, report_id: str, status: str):
    await db_session.execute(
        text("UPDATE obstruction_reports SET verification_status = :status WHERE id = :id"),
        {"status": status, "id": report_id},
    )
    await db_session.flush()


@pytest.fixture(autouse=True)
def reset_osm_cache():
    osm_service.get_osm_service().clear_cache()
    yield
    osm_service.get_osm_service().clear_cache()


async def test_accessibility_requires_auth(api_client: AsyncClient):
    response = await api_client.get(
        "/api/v1/accessibility/assess", params={"latitude": 28.6, "longitude": 77.2}
    )
    assert response.status_code == 401


async def test_accessibility_invalid_coordinates(api_client: AsyncClient):
    await register_user(api_client)
    bad = [
        {"latitude": 91, "longitude": 77.2},
        {"latitude": -91, "longitude": 77.2},
        {"latitude": 28.6, "longitude": 181},
        {"latitude": 28.6, "longitude": -181},
    ]
    for params in bad:
        r = await api_client.get("/api/v1/accessibility/assess", params=params)
        assert r.status_code == 422, (params, r.text)


async def test_accessibility_unknown_area_low_confidence(api_client: AsyncClient):
    await register_user(api_client)
    # disable OSM to avoid network
    settings = get_settings().model_copy(update={"osm_enabled": False})
    import app.core.config as cfg

    original = cfg.get_settings
    cfg.get_settings = lambda: settings
    # patch service module reference
    import app.services.accessibility as acc

    old = acc.get_settings
    acc.get_settings = lambda: settings
    try:
        response = await api_client.get(
            "/api/v1/accessibility/assess",
            params={"latitude": 12.97, "longitude": 77.59, "radius_m": 200},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["accessibility_score"] is None
        assert body["classification"] == "Unknown / insufficient data"
        assert body["confidence_classification"] in ("Low", "Medium")
        assert any("No pedestrian infrastructure data" in f for f in body["unknown_factors"])
    finally:
        cfg.get_settings = original
        acc.get_settings = old


async def test_accessibility_verified_obstruction_lowers_score(
    api_client: AsyncClient, db_session: AsyncSession
):
    await register_user(api_client)
    category = await make_category(db_session)
    report = await create_report(api_client, category.id, 28.6139, 77.2090, severity="high")
    await set_status(db_session, report["id"], "verified")

    settings = get_settings().model_copy(update={"osm_enabled": False})
    import app.core.config as cfg
    import app.services.accessibility as acc

    cfg.get_settings = lambda: settings
    acc.get_settings = lambda: settings
    try:
        response = await api_client.get(
            "/api/v1/accessibility/assess",
            params={"latitude": 28.6139, "longitude": 77.2090, "radius_m": 200},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["accessibility_score"] is not None
        assert body["accessibility_score"] < 100
        assert body["verified_obstruction_count"] >= 1
        assert body["confidence_score"] > 0
    finally:
        cfg.get_settings = get_settings
        # restore original cached function
        from app.core.config import get_settings as real

        cfg.get_settings = real
        acc.get_settings = real


async def test_accessibility_factors_endpoint(api_client: AsyncClient):
    await register_user(api_client)
    settings = get_settings().model_copy(update={"osm_enabled": False})
    import app.core.config as cfg
    import app.services.accessibility as acc

    cfg.get_settings = lambda: settings
    acc.get_settings = lambda: settings
    try:
        response = await api_client.get(
            "/api/v1/accessibility/factors",
            params={"latitude": 28.6139, "longitude": 77.2090, "radius_m": 200},
        )
        assert response.status_code == 200
        body = response.json()
        assert "factors" in body
        assert "unknown_factors" in body
    finally:
        from app.core.config import get_settings as real

        cfg.get_settings = real
        acc.get_settings = real


async def test_accessibility_area_endpoint(api_client: AsyncClient):
    await register_user(api_client)
    settings = get_settings().model_copy(update={"osm_enabled": False})
    import app.core.config as cfg
    import app.services.accessibility as acc

    cfg.get_settings = lambda: settings
    acc.get_settings = lambda: settings
    try:
        response = await api_client.get(
            "/api/v1/accessibility/area",
            params={
                "min_lon": 77.0,
                "min_lat": 28.4,
                "max_lon": 77.4,
                "max_lat": 28.8,
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert "counts_by_category" in body
        assert "bbox" in body
    finally:
        from app.core.config import get_settings as real

        cfg.get_settings = real
        acc.get_settings = real


async def test_accessibility_infrastructure_endpoint(api_client: AsyncClient, monkeypatch):
    await register_user(api_client)

    # monkeypatch osm fetch to avoid network
    async def fake_get(self, latitude, longitude, radius_m=None):
        from app.services.osm import OsmInfrastructure
        from datetime import UTC, datetime

        return OsmInfrastructure(
            available=True,
            provider="overpass",
            data_source="OpenStreetMap (Overpass API)",
            retrieved_at=datetime.now(UTC),
            radius_m=radius_m or 150,
            latitude=latitude,
            longitude=longitude,
            element_count=2,
            tags_present={"highway": ["footway"], "surface": ["asphalt"]},
            missing_tags=["wheelchair"],
            highways=["footway"],
            surfaces=["asphalt"],
            wheelchair=None,
            sidewalk=None,
            kerb=None,
            smoothness=None,
            width_m=1.5,
            incline=None,
            tactile_paving=None,
            ramps=0,
        )

    monkeypatch.setattr(osm_service.OsmService, "get_infrastructure", fake_get)
    # reset singleton
    osm_service._service = None
    response = await api_client.get(
        "/api/v1/accessibility/infrastructure",
        params={"latitude": 28.6139, "longitude": 77.2090, "radius_m": 150},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["available"] is True
    assert body["highways"] == ["footway"]
    assert "wheelchair" in body["missing_tags"]


async def test_osm_parsing_missing_tags_not_negative():
    svc = OsmService.__new__(OsmService)
    # minimal init
    from app.core.config import get_settings

    svc.settings = get_settings().model_copy(update={"osm_enabled": True})
    svc._cache = {}
    svc._lock = None
    svc._last_request = 0.0
    infra = svc._parse(
        28.6,
        77.2,
        100,
        [{"tags": {"highway": "footway", "surface": "asphalt"}}],
        datetime.now(UTC),
    )
    assert "wheelchair" in infra.missing_tags
    assert infra.wheelchair is None
    assert infra.highways == ["footway"]


async def test_osm_cache_behavior(monkeypatch):
    calls = {"n": 0}

    async def fake_post(self, url, data=None, headers=None):
        calls["n"] += 1

        class R:
            status_code = 200

            def raise_for_status(self):
                pass

            def json(self):
                return {"elements": [{"tags": {"highway": "path"}}]}

        return R()

    monkeypatch.setattr("httpx.AsyncClient.post", fake_post)
    svc = OsmService()
    # disable throttle
    svc.settings = svc.settings.model_copy(update={"osm_min_interval_seconds": 0, "osm_cache_ttl_seconds": 3600})
    first = await svc.get_infrastructure(10.0, 20.0, 100)
    second = await svc.get_infrastructure(10.0, 20.0, 100)
    assert first.element_count == 1
    assert second.element_count == 1
    assert calls["n"] == 1
