from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


@dataclass(frozen=True)
class ReadinessResult:
    ready: bool
    database: str
    postgis: str
    postgis_version: str | None


async def check_readiness(engine: AsyncEngine) -> ReadinessResult:
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception:
        return ReadinessResult(
            ready=False,
            database="error",
            postgis="unknown",
            postgis_version=None,
        )

    try:
        async with engine.connect() as connection:
            postgis_version = (
                await connection.execute(text("SELECT postgis_lib_version()"))
            ).scalar_one()
    except Exception:
        return ReadinessResult(
            ready=False,
            database="ok",
            postgis="error",
            postgis_version=None,
        )

    return ReadinessResult(
        ready=True,
        database="ok",
        postgis="ok",
        postgis_version=str(postgis_version),
    )
