from __future__ import annotations

import asyncio
import math
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.services import osm as osm_service

PEDESTRIAN_HIGHWAYS = {
    "footway", "pedestrian", "path", "steps", "living_street",
    "residential", "service", "track", "cycleway",
}
STAIRS_HIGHWAYS = {"steps"}
RAMP_KEYS = {"ramp"}


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


@dataclass
class PedNode:
    id: str
    lat: float
    lon: float


@dataclass
class PedEdge:
    id: str
    from_node: str
    to_node: str
    distance_m: float
    highway: str | None = None
    surface: str | None = None
    smoothness: str | None = None
    width_m: float | None = None
    incline: str | None = None
    has_stairs: bool = False
    has_ramp: bool = False
    wheelchair: str | None = None
    oneway: bool = False
    tags: dict[str, Any] = field(default_factory=dict)


@dataclass
class PedGraph:
    nodes: dict[str, PedNode]
    edges: list[PedEdge]
    adjacency: dict[str, list[PedEdge]]
    bbox: tuple[float, float, float, float]
    source: str
    retrieved_at: datetime
    error: str | None = None

    def node_count(self) -> int:
        return len(self.nodes)

    def edge_count(self) -> int:
        return len(self.edges)


class PedestrianNetworkService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._cache: dict[tuple[float, float, float, float], tuple[float, PedGraph]] = {}
        self._lock = asyncio.Lock()
        self._last_request = 0.0

    def _cache_key(self, bbox: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
        min_lon, min_lat, max_lon, max_lat = bbox
        return (round(min_lon, 3), round(min_lat, 3), round(max_lon, 3), round(max_lat, 3))

    async def get_network(self, bbox: tuple[float, float, float, float]) -> PedGraph:
        key = self._cache_key(bbox)
        now = time.monotonic()
        ttl = self.settings.routing_network_cache_ttl_seconds
        if ttl > 0 and key in self._cache:
            cached_at, cached = self._cache[key]
            if now - cached_at < ttl:
                return cached

        if not self.settings.routing_enabled:
            g = PedGraph(nodes={}, edges=[], adjacency={}, bbox=bbox, source="disabled",
                         retrieved_at=datetime.now(UTC), error="Routing disabled.")
            self._cache[key] = (now, g)
            return g

        # throttle
        async with self._lock:
            elapsed = time.monotonic() - self._last_request
            if elapsed < self.settings.osm_min_interval_seconds:
                await asyncio.sleep(self.settings.osm_min_interval_seconds - elapsed)
            self._last_request = time.monotonic()

        min_lon, min_lat, max_lon, max_lat = bbox
        query = (
            f"[out:json][timeout:{int(self.settings.osm_timeout_seconds)}];\n"
            f"(\n"
            f'  way["highway"~"footway|pedestrian|path|steps|living_street|residential|service|track|cycleway"]'
            f"({min_lat},{min_lon},{max_lat},{max_lon});\n"
            f");\n"
            f"out body;\n"
            f">;\n"
            f"out skel qt;\n"
        )
        ua = osm_service.sanitize_user_agent(self.settings.osm_user_agent)
        headers = {"User-Agent": ua, "Accept": "application/json"}
        endpoints = [self.settings.osm_base_url] + [
            "https://overpass.kumi.systems/api/interpreter",
            "https://overpass.openstreetmap.ru/api/interpreter",
        ]
        endpoints = list(dict.fromkeys(endpoints))
        graph = None
        last_exc: Exception | None = None
        for endpoint in endpoints:
            for attempt in range(2):
                retrieved = datetime.now(UTC)
                try:
                    async with httpx.AsyncClient(timeout=self.settings.osm_timeout_seconds) as client:
                        response = await client.post(endpoint, data={"data": query}, headers=headers)
                    response.raise_for_status()
                    payload = response.json()
                    graph = self._build_from_overpass(payload, bbox, retrieved)
                    last_exc = None
                    break
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
                    if attempt < 1:
                        await asyncio.sleep(1.0 * (attempt + 1))
                        continue
                    break
            if graph is not None:
                break
        if graph is None:
            graph = PedGraph(
                nodes={}, edges=[], adjacency={}, bbox=bbox,
                source="overpass (unavailable)", retrieved_at=retrieved,
                error=str(last_exc) or (last_exc.__class__.__name__ if last_exc else "unknown error"),
            )
        # Cache successful results only, so transient outages can recover quickly.
        if graph.error is None:
            self._cache[key] = (time.monotonic(), graph)
        return graph

    def _build_from_overpass(self, payload: dict[str, Any], bbox: tuple[float, float, float, float],
                             retrieved: datetime) -> PedGraph:
        elements = payload.get("elements", [])
        nodes_raw: dict[str, dict[str, Any]] = {}
        ways: list[dict[str, Any]] = []
        for el in elements:
            if el.get("type") == "node":
                nodes_raw[str(el["id"])] = el
            elif el.get("type") == "way":
                ways.append(el)

        nodes: dict[str, PedNode] = {}
        edges: list[PedEdge] = []
        for w in ways:
            tags = w.get("tags") or {}
            hw = tags.get("highway")
            if hw not in PEDESTRIAN_HIGHWAYS:
                continue
            nds = w.get("nodes") or []
            if len(nds) < 2:
                continue
            # build segments between consecutive nodes
            for i in range(len(nds) - 1):
                a_id = str(nds[i])
                b_id = str(nds[i + 1])
                na = nodes_raw.get(a_id)
                nb = nodes_raw.get(b_id)
                if not na or not nb:
                    continue
                lat_a, lon_a = float(na["lat"]), float(na["lon"])
                lat_b, lon_b = float(nb["lat"]), float(nb["lon"])
                dist = haversine_m(lat_a, lon_a, lat_b, lon_b)
                if dist <= 0:
                    continue
                if a_id not in nodes:
                    nodes[a_id] = PedNode(id=a_id, lat=lat_a, lon=lon_a)
                if b_id not in nodes:
                    nodes[b_id] = PedNode(id=b_id, lat=lat_b, lon=lon_b)
                surface = tags.get("surface")
                smoothness = tags.get("smoothness")
                width = None
                if tags.get("width"):
                    try:
                        width = float(str(tags["width"]).split()[0])
                    except (ValueError, IndexError):
                        width = None
                incline = tags.get("incline")
                has_stairs = hw in STAIRS_HIGHWAYS or tags.get("highway") == "steps"
                has_ramp = tags.get("ramp") in ("yes", "true", "1")
                wheelchair = tags.get("wheelchair")
                oneway = tags.get("oneway:foot") == "yes" or tags.get("oneway") == "yes"
                edge_id = f"{w['id']}_{i}"
                edge = PedEdge(
                    id=edge_id,
                    from_node=a_id,
                    to_node=b_id,
                    distance_m=dist,
                    highway=hw,
                    surface=surface,
                    smoothness=smoothness,
                    width_m=width,
                    incline=incline,
                    has_stairs=has_stairs,
                    has_ramp=has_ramp,
                    wheelchair=wheelchair,
                    oneway=oneway,
                    tags=tags,
                )
                edges.append(edge)

        # build adjacency (respect oneway)
        adjacency: dict[str, list[PedEdge]] = {nid: [] for nid in nodes}
        for e in edges:
            adjacency.setdefault(e.from_node, []).append(e)
            if not e.oneway:
                # reverse edge
                rev = PedEdge(
                    id=e.id + "_rev",
                    from_node=e.to_node,
                    to_node=e.from_node,
                    distance_m=e.distance_m,
                    highway=e.highway,
                    surface=e.surface,
                    smoothness=e.smoothness,
                    width_m=e.width_m,
                    incline=e.incline,
                    has_stairs=e.has_stairs,
                    has_ramp=e.has_ramp,
                    wheelchair=e.wheelchair,
                    oneway=e.oneway,
                    tags=e.tags,
                )
                adjacency.setdefault(e.to_node, []).append(rev)

        return PedGraph(nodes=nodes, edges=edges, adjacency=adjacency, bbox=bbox,
                        source="OpenStreetMap (Overpass API)", retrieved_at=retrieved)

    def build_from_geojson(self, geojson: dict[str, Any], bbox: tuple[float, float, float, float]) -> PedGraph:
        # allow manual injection for tests
        return self._build_from_overpass({"elements": geojson.get("elements", [])}, bbox, datetime.now(UTC))

    def clear_cache(self) -> None:
        self._cache.clear()

    def cached_regions(self) -> int:
        return len(self._cache)

    def network_status(self) -> dict[str, Any]:
        total_nodes = 0
        total_edges = 0
        last = None
        for _, (cached_at, g) in self._cache.items():
            total_nodes += g.node_count()
            total_edges += g.edge_count()
            if last is None or g.retrieved_at > last:
                last = g.retrieved_at
        available = any(g.error is None and g.node_count() > 0 for _, (_, g) in self._cache.items()) if self._cache else False
        # if cache empty, unknown
        if not self._cache:
            available = False
        return {
            "available": available,
            "provider": self.settings.osm_provider,
            "data_source": "OpenStreetMap (Overpass API)" if self._cache else "not queried",
            "node_count": total_nodes,
            "edge_count": total_edges,
            "cached_regions": self.cached_regions(),
            "last_updated": last.isoformat() if last else None,
            "error": None,
        }


_service: PedestrianNetworkService | None = None


def get_pedestrian_network_service() -> PedestrianNetworkService:
    global _service
    if _service is None:
        _service = PedestrianNetworkService()
    return _service