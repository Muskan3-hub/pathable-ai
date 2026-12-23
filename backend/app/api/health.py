from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncEngine

from app import __version__
from app.core.config import Settings, get_settings
from app.db.session import engine as default_engine
from app.schemas.health import HealthResponse, ReadinessChecks, ReadyResponse
from app.services.readiness import check_readiness

router = APIRouter(tags=["system"])


def get_engine() -> AsyncEngine:
    return default_engine


@router.get("/health", response_model=HealthResponse)
async def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    return HealthResponse(service=settings.app_name, version=__version__)


@router.get("/ready", response_model=ReadyResponse)
async def ready(
    response: Response,
    engine: AsyncEngine = Depends(get_engine),
) -> ReadyResponse:
    result = await check_readiness(engine)
    if not result.ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadyResponse(
        status="ready" if result.ready else "not_ready",
        checks=ReadinessChecks(
            database=result.database,
            postgis=result.postgis,
            postgis_version=result.postgis_version,
        ),
    )
