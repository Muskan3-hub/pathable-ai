"""Database seed command for the standard obstruction categories.

Run with: python -m app.seed

The command is safe to run many times. Existing categories are not duplicated.
"""
import asyncio

from app.db.session import SessionLocal, engine
from app.services.categories import seed_categories


async def main() -> None:
    async with SessionLocal() as session:
        inserted = await seed_categories(session)
    await engine.dispose()
    print(f"Standard obstruction categories ready ({inserted} inserted).")


if __name__ == "__main__":
    asyncio.run(main())
