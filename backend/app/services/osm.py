"""OpenStreetMap infrastructure intelligence.

This service queries a configurable Overpass-compatible provider, parses the
returned tags into structured pedestrian-infrastructure details, and caches
results in memory. It never claims wheelchair accessibility from incomplete
tags: only tags that are actually present are reported, and missing tags are
listed separately as unknown factors.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx

from app.core.config import Settings, get_settings


RELEVANT_KEYS = (
    "highway",
    "footway",
    "sidewalk",
    "wheelchair",
    "surface",
    "smoothness",
    "kerb",
    "width",
    "incline",
    "tactile_paving",
    "ramp",
)

NEGATIVE_SURFACES = {"gravel", "dirt", "sand", "grass", "earth", "mud", "pebblestone"}
BAD_SMOOTHNESS = {"bad", "very_bad", "impassable", "rough", "horrible"}


@dataclass
class OsmInfrastructure:
    available: bool
    provider: str
    data_source: str
    retrieved_at: datetime | None
    radius_m: int
    latitude: float
    longitude: float
    element_count: int
    tags_present: dict[str, list[str]]
    missing_tags: list[str]
    highways: list[str]
    surfaces: list[str]
    wheelchair: str | None
    sidewalk: str | None
    kerb: str | None
    smoothness: str | None
    width_m: float | None
    incline: str | None
    tactile_paving: str | None
    ramps: int
    raw_elements: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "provider": self.provider,
            "data_source": self.data_source,
            "retrieved_at": self.retrieved_at.isoformat() if self.retrieved_at else None,
            "radius_m": self.radius_m,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "element_count": self.element_count,
            "tags_present": self.tags_present,
            "missing_tags": self.missing_tags,
            "highways": self.highways,
            "surfaces": self.surfaces,
            "wheelchair": self.wheelchair,
            "sidewalk": self.sidewalk,
            "kerb": self.kerb,
            "smoothness": self.smoothness,
            "width_m": self.width_m,
            "incline": self.incline,
            "tactile_paving": self.tactile_paving,
            "ramps": self.ramps,
            "error": self.error,
        }


class OsmService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._cache: dict[tuple[float, float, int], tuple[float, OsmInfrastructure]] = {}
        self._lock = asyncio.Lock()
        self._last_request = 0.0

    def _cache_key(self, lat: float, lon: float, radius: int) -> tuple[float, float, int]:
        return (round(lat, 4), round(lon, 4), radius)

    async def get_infrastructure(
        self, latitude: float, longitude: float, radius_m: int | None = None
    ) -> OsmInfrastructure:
        radius = radius_m if radius_m is not None else self.settings.osm_radius_m
        radius = max(50, min(radius, 1000))
        key = self._cache_key(latitude, longitude, radius)
        now = time.monotonic()
        ttl = self.settings.osm_cache_ttl_seconds
        if ttl > 0 and key in self._cache:
            cached_at, cached = self._cache[key]
            if now - cached_at < ttl:
                return cached

        if not self.settings.osm_enabled:
            result = OsmInfrastructure(
                available=False,
                provider=self.settings.osm_provider,
                data_source="disabled",
                retrieved_at=None,
                radius_m=radius,
                latitude=latitude,
                longitude=longitude,
                element_count=0,
                tags_present={},
                missing_tags=list(RELEVANT_KEYS),
                highways=[],
                surfaces=[],
                wheelchair=None,
                sidewalk=None,
                kerb=None,
                smoothness=None,
                width_m=None,
                incline=None,
                tactile_paving=None,
                ramps=0,
                error="OSM integration disabled.",
            )
            self._cache[key] = (now, result)
            return result

        # Throttle upstream requests.
        async with self._lock:
            elapsed = time.monotonic() - self._last_request
            if elapsed < self.settings.osm_min_interval_seconds:
                await asyncio.sleep(self.settings.osm_min_interval_seconds - elapsed)
            self._last_request = time.monotonic()

        query = self._build_query(latitude, longitude, radius)
        ua = sanitize_user_agent(self.settings.osm_user_agent)
        headers = {"User-Agent": ua, "Accept": "application/json"}
        endpoints = [self.settings.osm_base_url] + [
            "https://overpass.kumi.systems/api/interpreter",
            "https://overpass.openstreetmap.ru/api/interpreter",
        ]
        endpoints = list(dict.fromkeys(endpoints))
        result = None
        last_exc: Exception | None = None
        for endpoint in endpoints:
            for attempt in range(2):
                retrieved = datetime.now(UTC)
                try:
                    async with httpx.AsyncClient(timeout=self.settings.osm_timeout_seconds) as client:
                        response = await client.post(
                            endpoint, data={"data": query}, headers=headers
                        )
                    response.raise_for_status()
                    payload = response.json()
                    elements = payload.get("elements", [])[: self.settings.osm_max_elements]
                    result = self._parse(latitude, longitude, radius, elements, retrieved)
                    last_exc = None
                    break
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
                    if attempt < 1:
                        await asyncio.sleep(1.0 * (attempt + 1))
                        continue
                    break
            if result is not None:
                break
        if result is None:
            result = OsmInfrastructure(
                available=False,
                provider=self.settings.osm_provider,
                data_source=f"{self.settings.osm_provider} (unavailable)",
                retrieved_at=retrieved,
                radius_m=radius,
                latitude=latitude,
                longitude=longitude,
                element_count=0,
                tags_present={},
                missing_tags=list(RELEVANT_KEYS),
                highways=[],
                surfaces=[],
                wheelchair=None,
                sidewalk=None,
                kerb=None,
                smoothness=None,
                width_m=None,
                incline=None,
                tactile_paving=None,
                ramps=0,
                error=str(last_exc) or (last_exc.__class__.__name__ if last_exc else "unknown error"),
            )
        if result.available or result.element_count > 0 or result.error is None:
            self._cache[key] = (time.monotonic(), result)
        return result

    def _build_query(self, lat: float, lon: float, radius: int) -> str:
        # Overpass QL. Collect nodes/ways/relations with any relevant tag.
        tags = "|".join(RELEVANT_KEYS)
        return (
            f"[out:json][timeout:{int(self.settings.osm_timeout_seconds)}];\n"
            f"(\n"
            f'  nwr(around:{radius},{lat},{lon})["highway"~"footway|pedestrian|path|steps"];\n'
            f'  nwr(around:{radius},{lat},{lon})["footway"];\n'
            f'  nwr(around:{radius},{lat},{lon})["sidewalk"];\n'
            f'  nwr(around:{radius},{lat},{lon})["wheelchair"];\n'
            f'  nwr(around:{radius},{lat},{lon})["surface"];\n'
            f'  nwr(around:{radius},{lat},{lon})["smoothness"];\n'
            f'  nwr(around:{radius},{lat},{lon})["kerb"];\n'
            f'  nwr(around:{radius},{lat},{lon})["width"];\n'
            f'  nwr(around:{radius},{lat},{lon})["incline"];\n'
            f'  nwr(around:{radius},{lat},{lon})["tactile_paving"];\n'
            f'  nwr(around:{radius},{lat},{lon})["ramp"];\n'
            f");\n"
            f"out tags;"
        )

    def _parse(
        self,
        lat: float,
        lon: float,
        radius: int,
        elements: list[dict[str, Any]],
        retrieved: datetime,
    ) -> OsmInfrastructure:
        tags_present: dict[str, list[str]] = {k: [] for k in RELEVANT_KEYS}
        highways: list[str] = []
        surfaces: list[str] = []
        wheelchair: str | None = None
        sidewalk: str | None = None
        kerb: str | None = None
        smoothness: str | None = None
        width_m: float | None = None
        incline: str | None = None
        tactile_paving: str | None = None
        ramps = 0

        for element in elements:
            tags = element.get("tags") or {}
            for key in RELEVANT_KEYS:
                if key in tags and tags[key] not in tags_present[key]:
                    tags_present[key].append(str(tags[key]))
            if "highway" in tags:
                highways.append(str(tags["highway"]))
            if "surface" in tags:
                surfaces.append(str(tags["surface"]))
            if "wheelchair" in tags and wheelchair is None:
                wheelchair = str(tags["wheelchair"])
            if "sidewalk" in tags and sidewalk is None:
                sidewalk = str(tags["sidewalk"])
            if "kerb" in tags and kerb is None:
                kerb = str(tags["kerb"])
            if "smoothness" in tags and smoothness is None:
                smoothness = str(tags["smoothness"])
            if "width" in tags and width_m is None:
                try:
                    width_m = float(str(tags["width"]).split()[0])
                except (ValueError, IndexError):
                    pass
            if "incline" in tags and incline is None:
                incline = str(tags["incline"])
            if "tactile_paving" in tags and tactile_paving is None:
                tactile_paving = str(tags["tactile_paving"])
            if tags.get("ramp") in ("yes", "true", "1"):
                ramps += 1
            # ramp=* on wheelchair? no
            if tags.get("highway") == "steps" and tags.get("ramp") is None:
                pass

        present_keys = [k for k in RELEVANT_KEYS if tags_present[k]]
        missing = [k for k in RELEVANT_KEYS if not tags_present[k]]

        return OsmInfrastructure(
            available=True,
            provider=self.settings.osm_provider,
            data_source="OpenStreetMap (Overpass API)",
            retrieved_at=retrieved,
            radius_m=radius,
            latitude=lat,
            longitude=lon,
            element_count=len(elements),
            tags_present=tags_present,
            missing_tags=missing,
            highways=sorted(set(highways)),
            surfaces=sorted(set(surfaces)),
            wheelchair=wheelchair,
            sidewalk=sidewalk,
            kerb=kerb,
            smoothness=smoothness,
            width_m=width_m,
            incline=incline,
            tactile_paving=tactile_paving,
            ramps=ramps,
            raw_elements=elements,
        )

    def clear_cache(self) -> None:
        self._cache.clear()


def sanitize_user_agent(value: str) -> str:
    """Return a User-Agent token accepted by Overpass and Nominatim.

    Some providers reject User-Agent strings containing spaces or
    parentheses with HTTP 406. Keep only the leading product/version token.
    """
    parts = (value or "").split()
    token = parts[0].split("(")[0].strip() if parts else ""
    return token if token else "PathAbleAI/1.0"


_service: OsmService | None = None


def get_osm_service() -> OsmService:
    global _service
    if _service is None:
        _service = OsmService()
    return _service
