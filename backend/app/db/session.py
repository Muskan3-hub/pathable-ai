import asyncio
import sys
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

# psycopg async needs the Selector event loop on Windows.
if sys.platform == "win32" and hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def build_engine(database_url: str | None = None, connect_timeout: int | None = None) -> AsyncEngine:
    settings = get_settings()
    url = database_url or settings.database_url
    timeout = connect_timeout or settings.database_connect_timeout_seconds
    return create_async_engine(
        url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": timeout},
    )


engine = build_engine()
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


async def get_db_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
