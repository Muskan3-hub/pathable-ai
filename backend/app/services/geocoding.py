"""Configurable location search with throttling and an in-memory cache.

The default provider is Nominatim. The service sends an identifiable
User-Agent, limits searches to India, waits between upstream requests and
caches results. It is a server-side proxy so the browser never calls the
public provider directly.
"""
from __future__ import annotations

import asyncio
import math
import time
from collections import OrderedDict
from dataclasses import dataclass

import httpx

from app.core.config import Settings, get_settings
from app.services import osm as osm_service

MAX_CACHE_ENTRIES = 256
MAX_DISPLAY_NAME_LENGTH = 300


class GeocodingDisabledError(Exception):
    """Location search is turned off in the API settings."""


class GeocodingInputError(Exception):
    """The search text is not valid."""


class GeocodingUnavailableError(Exception):
    """The upstream geocoding provider failed or is unreachable."""


class GeocodingRateLimitedError(Exception):
    """The upstream geocoding provider refused the request rate."""


@dataclass(frozen=True)
class GeocodeResult:
    place_id: int | None
    display_name: str
    latitude: float
    longitude: float
    result_type: str | None
    importance: float | None
    bounding_box: tuple[float, float, float, float] | None


async def _nominatim_search(
    query: str,
    limit: int,
    settings: Settings,
) -> list[dict]:
    url = f"{settings.geocoding_base_url.rstrip('/')}/search"
    params = {
        "q": query,
        "format": "jsonv2",
        "limit": limit,
        "addressdetails": 0,
        "countrycodes": settings.geocoding_country_codes,
        "accept-language": "en",
    }
    headers = {
        "User-Agent": osm_service.sanitize_user_agent(settings.geocoding_user_agent),
        "Accept": "application/json",
        "Accept-Language": "en",
    }
    try:
        async with httpx.AsyncClient(
            timeout=settings.geocoding_timeout_seconds
        ) as client:
            response = await client.get(url, params=params, headers=headers)
    except httpx.TimeoutException as exc:
        raise GeocodingUnavailableError(
            "The location search provider timed out."
        ) from exc
    except httpx.HTTPError as exc:
        raise GeocodingUnavailableError(
            "The location search provider is not reachable."
        ) from exc

    if response.status_code == 429:
        raise GeocodingRateLimitedError(
            "The location search provider refused the request rate."
        )
    if response.status_code == 403:
        raise GeocodingUnavailableError(
            "The location search provider refused the request."
        )
    if response.status_code >= 400:
        raise GeocodingUnavailableError(
            "The location search provider returned an error."
        )
    try:
        data = response.json()
    except ValueError as exc:
        raise GeocodingUnavailableError(
            "The location search provider returned invalid data."
        ) from exc
    if not isinstance(data, list):
        raise GeocodingUnavailableError(
            "The location search provider returned invalid data."
        )
    return data


def _parse_result(item: object) -> GeocodeResult | None:
    if not isinstance(item, dict):
        return None
    display_name = item.get("display_name")
    if not isinstance(display_name, str):
        return None
    display_name = " ".join(display_name.split())[:MAX_DISPLAY_NAME_LENGTH]
    if not display_name:
        return None

    try:
        latitude = float(item.get("lat"))
        longitude = float(item.get("lon"))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(latitude) or not math.isfinite(longitude):
        return None
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return None

    place_id: int | None = None
    raw_place_id = item.get("place_id")
    if raw_place_id is not None:
        try:
            place_id = int(raw_place_id)
        except (TypeError, ValueError):
            place_id = None

    result_type: str | None = None
    raw_type = item.get("type") or item.get("category")
    if isinstance(raw_type, str) and raw_type.strip():
        result_type = raw_type.strip()[:64]

    importance: float | None = None
    raw_importance = item.get("importance")
    if raw_importance is not None:
        try:
            parsed_importance = float(raw_importance)
        except (TypeError, ValueError):
            parsed_importance = None
        if parsed_importance is not None and math.isfinite(parsed_importance):
            importance = parsed_importance

    bounding_box: tuple[float, float, float, float] | None = None
    raw_bbox = item.get("boundingbox")
    if isinstance(raw_bbox, (list, tuple)) and len(raw_bbox) == 4:
        try:
            south, north, west, east = (float(value) for value in raw_bbox)
        except (TypeError, ValueError):
            south = north = west = east = math.nan
        if (
            all(math.isfinite(value) for value in (south, north, west, east))
            and -90 <= south < north <= 90
            and -180 <= west < east <= 180
        ):
            bounding_box = (south, north, west, east)

    return GeocodeResult(
        place_id=place_id,
        display_name=display_name,
        latitude=latitude,
        longitude=longitude,
        result_type=result_type,
        importance=importance,
        bounding_box=bounding_box,
    )


class GeocodingService:
    def __init__(self) -> None:
        self._cache: OrderedDict[
            str, tuple[float, list[GeocodeResult]]
        ] = OrderedDict()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock: asyncio.Lock | None = None
        self._last_request = 0.0

    def _current_lock(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._lock is None or self._loop is not loop:
            self._loop = loop
            self._lock = asyncio.Lock()
        return self._lock

    def reset_state(self) -> None:
        self._cache.clear()
        self._last_request = 0.0
        self._loop = None
        self._lock = None

    async def search(self, query: str, limit: int | None = None) -> list[GeocodeResult]:
        cleaned = " ".join(query.split())
        if len(cleaned) < 2:
            raise GeocodingInputError("Enter at least 2 characters to search.")
        if len(cleaned) > 200:
            raise GeocodingInputError("Keep the search text under 200 characters.")

        settings = get_settings()
        if not settings.geocoding_enabled:
            raise GeocodingDisabledError("Location search is disabled.")

        requested_limit = limit or settings.geocoding_default_limit
        effective_limit = max(1, min(requested_limit, settings.geocoding_max_limit))
        cache_key = f"{settings.geocoding_provider}:{cleaned.lower()}:{effective_limit}"

        now = time.monotonic()
        cached = self._cache.get(cache_key)
        if cached is not None and cached[0] > now:
            self._cache.move_to_end(cache_key)
            return cached[1]

        async with self._current_lock():
            now = time.monotonic()
            cached = self._cache.get(cache_key)
            if cached is not None and cached[0] > now:
                self._cache.move_to_end(cache_key)
                return cached[1]

            if settings.geocoding_min_interval_seconds > 0:
                elapsed = time.monotonic() - self._last_request
                wait = settings.geocoding_min_interval_seconds - elapsed
                if wait > 0:
                    await asyncio.sleep(wait)

            try:
                raw_results = await _nominatim_search(
                    cleaned, effective_limit, settings
                )
            finally:
                self._last_request = time.monotonic()

            parsed: list[GeocodeResult] = []
            for item in raw_results:
                result = _parse_result(item)
                if result is not None:
                    parsed.append(result)
                if len(parsed) >= effective_limit:
                    break

            if settings.geocoding_cache_ttl_seconds > 0:
                expires_at = time.monotonic() + settings.geocoding_cache_ttl_seconds
                self._cache[cache_key] = (expires_at, parsed)
                self._cache.move_to_end(cache_key)
                while len(self._cache) > MAX_CACHE_ENTRIES:
                    self._cache.popitem(last=False)
            return parsed


geocoding_service = GeocodingService()
