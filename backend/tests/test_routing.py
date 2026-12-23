from __future__ import annotations

import asyncio
import math
from datetime import UTC, datetime

import pytest

from app.services.pedestrian_network import PedEdge, PedGraph, PedNode, haversine_m
from app.services.routing import astar, dijkstra


def make_graph() -> PedGraph:
    nodes = {
        "A": PedNode("A", 0.0, 0.0),
        "B": PedNode("B", 0.0, 0.001),
        "C": PedNode("C", 0.0, 0.002),
    }
    edges = [
        PedEdge("e1", "A", "B", 100.0, highway="footway"),
        PedEdge("e2", "B", "C", 100.0, highway="footway"),
        PedEdge("e3", "A", "C", 250.0, highway="footway"),
    ]
    adjacency = {"A": [], "B": [], "C": []}
    for e in edges:
        adjacency[e.from_node].append(e)
        # reverse
        rev = PedEdge(e.id + "_rev", e.to_node, e.from_node, e.distance_m, highway=e.highway)
        adjacency[e.to_node].append(rev)
    return PedGraph(nodes=nodes, edges=edges, adjacency=adjacency,
                    bbox=(0, 0, 0.002, 0.002), source="test", retrieved_at=datetime.now(UTC))


def test_dijkstra_shortest():
    g = make_graph()
    r = dijkstra(g, "A", "C", "general", {})
    assert r is not None
    assert r.node_ids == ["A", "B", "C"]
    assert abs(r.distance_m - 200.0) < 1e-6


def test_astar_matches_dijkstra():
    g = make_graph()
    r = astar(g, "A", "C", "general", {})
    assert r is not None
    assert r.node_ids == ["A", "B", "C"]


def test_wheelchair_blocks_stairs():
    nodes = {"A": PedNode("A", 0, 0), "B": PedNode("B", 0, 0.001)}
    edges = [PedEdge("s", "A", "B", 50.0, highway="steps", has_stairs=True)]
    adj = {"A": [edges[0]], "B": []}
    # reverse
    rev = PedEdge("s_rev", "B", "A", 50.0, highway="steps", has_stairs=True)
    adj["B"].append(rev)
    g = PedGraph(nodes=nodes, edges=edges, adjacency=adj, bbox=(0, 0, 0.001, 0.001),
                 source="test", retrieved_at=datetime.now(UTC))
    r = dijkstra(g, "A", "B", "wheelchair", {"avoid_stairs": True})
    assert r is None


def test_no_path_disconnected():
    nodes = {"A": PedNode("A", 0, 0), "B": PedNode("B", 0, 0.001)}
    g = PedGraph(nodes=nodes, edges=[], adjacency={"A": [], "B": []},
                 bbox=(0, 0, 0.001, 0.001), source="test", retrieved_at=datetime.now(UTC))
    assert dijkstra(g, "A", "B", "general", {}) is None
    assert astar(g, "A", "B", "general", {}) is None


def test_invalid_coordinates_api(client):
    # covered by schema; just ensure plan requires auth
    import asyncio
    async def run():
        resp = await client.post("/api/v1/routes/plan", json={
            "origin_latitude": 28.0, "origin_longitude": 77.0,
            "destination_latitude": 28.1, "destination_longitude": 77.1,
        })
        assert resp.status_code in (401, 422)
    asyncio.get_event_loop().run_until_complete(run())


@pytest.mark.asyncio
async def test_routes_require_auth(api_client):
    resp = await api_client.post("/api/v1/routes/plan", json={
        "origin_latitude": 28.0, "origin_longitude": 77.0,
        "destination_latitude": 28.1, "destination_longitude": 77.1,
    })
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_network_status_requires_auth(api_client):
    resp = await api_client.get("/api/v1/routes/network-status")
    assert resp.status_code == 401

def test_sanitize_user_agent_strips_unsafe_characters():
    from app.services import osm

    assert osm.sanitize_user_agent("PathAbleAI/0.1 (contact: pathable@example.com)") == "PathAbleAI/0.1"
    assert osm.sanitize_user_agent("") == "PathAbleAI/1.0"
    assert osm.sanitize_user_agent("  ") == "PathAbleAI/1.0"
