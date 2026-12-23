from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db_session
from app.models import User
from app.schemas.report import CategoryResponse
from app.services import categories as category_service

router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("", response_model=list[CategoryResponse])
async def list_categories(
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> list:
    return list(await category_service.list_active_categories(session))
