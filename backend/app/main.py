import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.db.session import SessionLocal, engine
from app.services.verification import expire_overdue_reports
from app.services import notifications as notification_service
from app.spa import mount_spa

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
logger = logging.getLogger(__name__)


async def _expiry_loop(interval_seconds: int) -> None:
    """Database-driven expiry sweep. No Redis or external worker is needed."""
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            async with SessionLocal() as session:
                locked = await notification_service.try_advisory_lock(session, 9001)
                if not locked:
                    continue
                expired_count = await notification_service.process_expired_reports(session)
                if expired_count:
                    logger.info("Expired %s overdue report(s).", expired_count)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Report expiry sweep failed.")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    task: asyncio.Task[None] | None = None
    if settings.expiry_sweep_interval_seconds > 0:
        task = asyncio.create_task(
            _expiry_loop(settings.expiry_sweep_interval_seconds)
        )
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def reject_untrusted_origins(request: Request, call_next):
        # Extra CSRF guard for browsers. Non-browser clients send no Origin.
        if request.method not in SAFE_METHODS:
            origin = request.headers.get("origin")
            if origin is not None and origin not in settings.cors_origins:
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Origin not allowed."},
                )
        return await call_next(request)

    app.include_router(health_router)
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    mount_spa(app, settings.frontend_dist_dir)
    return app


app = create_app()
