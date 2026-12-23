from httpx import AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine

from app.api.health import get_engine
from app.main import app


async def test_ready_reports_database_and_postgis(client: AsyncClient) -> None:
    response = await client.get("/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"] == "ok"
    assert body["checks"]["postgis"] == "ok"
    assert body["checks"]["postgis_version"].startswith("3.")


async def test_ready_returns_503_when_database_is_unavailable(client: AsyncClient) -> None:
    bad_engine = create_async_engine(
        "postgresql+psycopg://nobody:invalid@127.0.0.1:1/pathable",
        connect_args={"connect_timeout": 1},
    )
    app.dependency_overrides[get_engine] = lambda: bad_engine
    try:
        response = await client.get("/ready")
    finally:
        app.dependency_overrides.clear()
        await bad_engine.dispose()

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"] == "error"
    assert body["checks"]["postgis"] == "unknown"
