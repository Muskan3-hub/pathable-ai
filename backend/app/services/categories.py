from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ObstructionCategory

STANDARD_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("Potholes", "Holes or broken road surface at crossings and footpaths."),
    (
        "Damaged Footpaths",
        "Cracked, broken or worn footpath surfaces.",
    ),
    (
        "Uneven Walking Surfaces",
        "Loose paving, raised edges or other uneven ground.",
    ),
    (
        "Parked Vehicles Blocking Footpaths",
        "Vehicles parked on or across a footpath or crossing.",
    ),
    ("Construction Barriers", "Building works that block or narrow a path."),
    (
        "Blocked Pedestrian Pathways",
        "Objects or debris that block a pedestrian route.",
    ),
    (
        "Missing or Inaccessible Wheelchair Ramps",
        "No ramp, or a ramp that cannot be used safely.",
    ),
    (
        "Other Pedestrian Obstructions",
        "Any other barrier to people walking or rolling.",
    ),
)


async def seed_categories(session: AsyncSession) -> int:
    """Insert the standard categories. Existing names are left unchanged."""
    statement = (
        pg_insert(ObstructionCategory)
        .values(
            [
                {"name": name, "description": description}
                for name, description in STANDARD_CATEGORIES
            ]
        )
        .on_conflict_do_nothing(index_elements=["name"])
        .returning(ObstructionCategory.id)
    )
    result = await session.execute(statement)
    inserted = len(result.scalars().all())
    await session.commit()
    return inserted


async def list_active_categories(
    session: AsyncSession,
) -> Sequence[ObstructionCategory]:
    result = await session.execute(
        select(ObstructionCategory)
        .where(ObstructionCategory.is_active.is_(True))
        .order_by(ObstructionCategory.name)
    )
    return result.scalars().all()


async def get_active_category(
    session: AsyncSession,
    category_id,
) -> ObstructionCategory | None:
    result = await session.execute(
        select(ObstructionCategory).where(
            ObstructionCategory.id == category_id,
            ObstructionCategory.is_active.is_(True),
        )
    )
    return result.scalar_one_or_none()
