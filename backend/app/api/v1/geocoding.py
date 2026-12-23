from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.models import User
from app.schemas.map import (
    GeocodeBoundingBoxResponse,
    GeocodeResultResponse,
    GeocodeSearchResponse,
)
from app.services.geocoding import (
    GeocodingDisabledError,
    GeocodingInputError,
    GeocodingRateLimitedError,
    GeocodingUnavailableError,
    geocoding_service,
)

router = APIRouter(prefix="/geocoding", tags=["geocoding"])


@router.get("/search", response_model=GeocodeSearchResponse)
async def search_locations(
    q: str = Query(min_length=2, max_length=200),
    limit: int | None = Query(default=None, ge=1),
    _: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> GeocodeSearchResponse:
    if limit is not None and limit > settings.geocoding_max_limit:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"limit must be between 1 and {settings.geocoding_max_limit}.",
        )
    try:
        results = await geocoding_service.search(q, limit)
    except GeocodingDisabledError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Location search is not available.",
        )
    except GeocodingInputError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    except GeocodingRateLimitedError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Location search is busy. Try again in a moment.",
        )
    except GeocodingUnavailableError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Location search is not available now. Try again later.",
        )

    cleaned_query = " ".join(q.split())
    return GeocodeSearchResponse(
        query=cleaned_query,
        results=[
            GeocodeResultResponse(
                place_id=result.place_id,
                display_name=result.display_name,
                latitude=result.latitude,
                longitude=result.longitude,
                result_type=result.result_type,
                importance=result.importance,
                bounding_box=(
                    GeocodeBoundingBoxResponse(
                        south=result.bounding_box[0],
                        north=result.bounding_box[1],
                        west=result.bounding_box[2],
                        east=result.bounding_box[3],
                    )
                    if result.bounding_box is not None
                    else None
                ),
            )
            for result in results
        ],
    )
