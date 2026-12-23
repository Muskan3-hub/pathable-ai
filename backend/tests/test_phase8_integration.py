from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import ObstructionCategory, ObstructionReport, RoutePlan
from app.services import accessibility as acc_service
from app.services import routes as route_service
from app.services.pedestrian_network import PedestrianNetworkService
from app.services.routing import astar, dijkstra

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "osm_pedestrian_network.json"
ORIGIN_LAT, ORIGIN_LON = 28.63000, 77.21000
DEST_LAT, DEST_LON = 28.63060, 77.21120
PASSWORD = "Correct-Horse-9"


def load_fixture() -> dict:
    with FIXTURE_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


def unique_email(prefix: str = "phase8") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


async def register_user(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Phase 8 User", "email": unique_email(), "password": PASSWORD},
    )
    assert response.status_code == 201, response.text


def patch_settings(monkeypatch, **updates):
    settings = get_settings().model_copy(update=updates)
    import app.core.config as cfg

    monkeypatch.setattr(cfg, "get_settings", lambda: settings)
    monkeypatch.setattr(acc_service, "get_settings", lambda: settings)
    monkeypatch.setattr(route_service, "get_settings", lambda: settings)
    return settings


class StubNetworkService:
    def __init__(self, graph):
        self.graph = graph

    async def get_network(self, bbox):
        return self.graph

    def network_status(self):
        return {
            "available": self.graph.node_count() > 0,
            "provider": "fixture",
            "data_source": self.graph.source,
            "node_count": self.graph.node_count(),
            "edge_count": self.graph.edge_count(),
            "cached_regions": 1,
            "last_updated": self.graph.retrieved_at.isoformat(),
            "error": self.graph.error,
        }


@pytest.fixture
def osm_graph():
    fixture = load_fixture()
    bbox = route_service._bbox_for_points(ORIGIN_LAT, ORIGIN_LON, DEST_LAT, DEST_LON)
    return PedestrianNetworkService().build_from_geojson(fixture, bbox)


@pytest.fixture
def osm_service(osm_graph):
    return StubNetworkService(osm_graph)


def test_fixture_parses_graph(osm_graph):
    assert osm_graph.node_count() >= 10
    assert osm_graph.edge_count() >= 5
    surfaces = {edge.surface for edge in osm_graph.edges}
    assert "asphalt" in surfaces
    assert "gravel" in surfaces
    assert "concrete" in surfaces
    assert any(edge.has_stairs for edge in osm_graph.edges)
    assert any(edge.wheelchair == "yes" and edge.has_ramp for edge in osm_graph.edges)
    # A crossing way is present as a footway segment.
    assert any(edge.highway == "footway" for edge in osm_graph.edges)


def test_start_destination_snapping(osm_graph):
    start = route_service._nearest_node(osm_graph, ORIGIN_LAT, ORIGIN_LON)
    goal = route_service._nearest_node(osm_graph, DEST_LAT, DEST_LON)
    assert start is not None
    assert goal is not None
    assert start != goal
    assert osm_graph.nodes[start].lat == pytest.approx(ORIGIN_LAT, abs=1e-5)


def test_dijkstra_route_and_geometry(osm_graph):
    start = route_service._nearest_node(osm_graph, ORIGIN_LAT, ORIGIN_LON)
    goal = route_service._nearest_node(osm_graph, DEST_LAT, DEST_LON)
    result = dijkstra(osm_graph, start, goal, "general", {"avoid_stairs": True})
    assert result is not None
    assert result.node_ids[0] == start
    assert result.node_ids[-1] == goal
    assert result.distance_m > 0
    assert len(result.edges) == len(result.node_ids) - 1
    geometry = route_service._build_geometry(osm_graph, result.node_ids)
    assert len(geometry) == len(result.node_ids)
    assert all(len(point) == 2 for point in geometry)


def test_astar_route_and_geometry(osm_graph):
    start = route_service._nearest_node(osm_graph, ORIGIN_LAT, ORIGIN_LON)
    goal = route_service._nearest_node(osm_graph, DEST_LAT, DEST_LON)
    result = astar(osm_graph, start, goal, "general", {"avoid_stairs": True})
    assert result is not None
    assert result.node_ids[0] == start
    assert result.node_ids[-1] == goal
    assert result.distance_m > 0
    geometry = route_service._build_geometry(osm_graph, result.node_ids)
    assert len(geometry) == len(result.node_ids)


def test_wheelchair_restrictions(osm_graph):
    start = route_service._nearest_node(osm_graph, ORIGIN_LAT, ORIGIN_LON)
    goal = route_service._nearest_node(osm_graph, DEST_LAT, DEST_LON)
    result = dijkstra(osm_graph, start, goal, "wheelchair", {"avoid_stairs": True})
    assert result is not None
    assert not any(edge.has_stairs for edge in result.edges)
    assert not any(edge.wheelchair in ("no", "limited") for edge in result.edges)


@pytest.mark.asyncio
async def test_alternative_generation_and_unknown_data(monkeypatch, api_client: AsyncClient, osm_service, db_session: AsyncSession):
    patch_settings(monkeypatch, osm_enabled=False)
    monkeypatch.setattr(route_service, "get_pedestrian_network_service", lambda: osm_service)

    await register_user(api_client)
    response = await api_client.post(
        "/api/v1/routes/plan",
        json={
            "origin_latitude": ORIGIN_LAT,
            "origin_longitude": ORIGIN_LON,
            "destination_latitude": DEST_LAT,
            "destination_longitude": DEST_LON,
            "mobility_profile": "general",
            "optimization": "balanced",
            "preferences": {
                "avoid_stairs": True,
                "prefer_ramps": True,
                "avoid_steep_inclines": True,
                "prefer_smooth_surfaces": True,
                "avoid_known_obstructions": True,
            },
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert len(body["alternatives"]) >= 1
    labels = [alt["label"] for alt in body["alternatives"]]
    assert "Shortest" in labels
    assert body["geometry"]["type"] == "LineString"
    assert len(body["geometry"]["coordinates"]) >= 2
    assert body["unknown_factors"]
    assert body["distance_m"] > 0
    assert body["duration_seconds"] > 0
    result = await db_session.execute(select(RoutePlan).where(RoutePlan.id == uuid.UUID(body["route_id"])))
    plan = result.scalar_one_or_none()
    assert plan is not None
    assert plan.status == "completed"
    assert plan.route_geojson is not None
    history = await api_client.get("/api/v1/routes/history")
    assert history.status_code == 200
    assert any(item["route_id"] == body["route_id"] for item in history.json())


@pytest.mark.asyncio
async def test_accessibility_penalty_known_obstacle(monkeypatch, api_client: AsyncClient, osm_service, db_session: AsyncSession):
    patch_settings(monkeypatch, osm_enabled=False)
    monkeypatch.setattr(route_service, "get_pedestrian_network_service", lambda: osm_service)

    await register_user(api_client)
    # create category
    category = ObstructionCategory(name=f"Phase8 category {uuid.uuid4().hex[:8]}", description="test")
    db_session.add(category)
    await db_session.flush()

    from app.api.deps import get_settings as _  # noqa

    settings = get_settings()
    token = api_client.cookies.get(settings.csrf_cookie_name)
    assert token
    report_response = await api_client.post(
        "/api/v1/reports",
        json={
            "category_id": str(category.id),
            "description": "Obstruction for route penalty test.",
            "latitude": ORIGIN_LAT,
            "longitude": ORIGIN_LON,
            "severity": "high",
        },
        headers={settings.csrf_header_name: token},
    )
    assert report_response.status_code == 201, report_response.text
    report_id = report_response.json()["id"]

    # mark verified directly
    await db_session.execute(
        __import__("sqlalchemy").text(
            "UPDATE obstruction_reports SET verification_status = 'verified' WHERE id = :id"
        ),
        {"id": report_id},
    )
    await db_session.flush()

    response = await api_client.post(
        "/api/v1/routes/plan",
        json={
            "origin_latitude": ORIGIN_LAT,
            "origin_longitude": ORIGIN_LON,
            "destination_latitude": DEST_LAT,
            "destination_longitude": DEST_LON,
            "mobility_profile": "general",
            "optimization": "balanced",
            "preferences": {
                "avoid_stairs": True,
                "prefer_ramps": True,
                "avoid_steep_inclines": True,
                "prefer_smooth_surfaces": True,
                "avoid_known_obstructions": True,
            },
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert any(obstacle["id"] == report_id for obstacle in body["known_obstacles"])


@pytest.mark.asyncio
async def test_failed_route_persistence(monkeypatch, api_client: AsyncClient, db_session: AsyncSession):
    patch_settings(monkeypatch, osm_enabled=False)

    class EmptyService:
        async def get_network(self, bbox):
            from app.services.pedestrian_network import PedGraph
            from datetime import UTC, datetime

            return PedGraph(nodes={}, edges=[], adjacency={}, bbox=bbox, source="fixture", retrieved_at=datetime.now(UTC), error="No data")

        def network_status(self):
            return {"available": False, "provider": "fixture", "data_source": "fixture", "node_count": 0, "edge_count": 0, "cached_regions": 0, "last_updated": None, "error": "No data"}

    monkeypatch.setattr(route_service, "get_pedestrian_network_service", lambda: EmptyService())

    await register_user(api_client)
    response = await api_client.post(
        "/api/v1/routes/plan",
        json={
            "origin_latitude": ORIGIN_LAT,
            "origin_longitude": ORIGIN_LON,
            "destination_latitude": DEST_LAT,
            "destination_longitude": DEST_LON,
            "mobility_profile": "general",
            "optimization": "balanced",
            "preferences": {
                "avoid_stairs": True,
                "prefer_ramps": True,
                "avoid_steep_inclines": True,
                "prefer_smooth_surfaces": True,
                "avoid_known_obstructions": True,
            },
        },
    )
    assert response.status_code == 400
    # failed plan persisted
    result = await db_session.execute(select(RoutePlan).where(RoutePlan.status == "failed"))
    plans = list(result.scalars().all())
    assert plans
    assert plans[-1].error_detail == "No pedestrian network data available for this area."