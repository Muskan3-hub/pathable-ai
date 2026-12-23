from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    clear_auth_cookies,
    get_current_user,
    require_csrf,
)
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.models import User
from app.schemas.user import AccountDeleteRequest, UserResponse, UserUpdateRequest
from app.services import users as user_service
from app.services.users import (
    EmailAlreadyRegisteredError,
    InvalidPasswordError,
)

router = APIRouter(prefix="/users", tags=["users"])


@router.patch(
    "/me",
    response_model=UserResponse,
    dependencies=[Depends(require_csrf)],
)
async def update_current_user(
    payload: UserUpdateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> User:
    try:
        return await user_service.update_user_profile(session, current_user, payload)
    except EmailAlreadyRegisteredError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )


@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_current_user(
    payload: AccountDeleteRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> None:
    try:
        await user_service.delete_user_account(session, current_user, payload.password)
    except InvalidPasswordError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password is incorrect.",
        )
    clear_auth_cookies(response, settings)
