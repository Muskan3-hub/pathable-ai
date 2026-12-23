from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    clear_auth_cookies,
    enforce_login_rate_limit,
    enforce_register_rate_limit,
    get_current_user,
    require_csrf,
    set_auth_cookies,
)
from app.core.config import Settings, get_settings
from app.core.security import create_access_token
from app.db.session import get_db_session
from app.models import User
from app.schemas.auth import LoginRequest, RegisterRequest
from app.schemas.user import UserResponse
from app.services import users as user_service
from app.services.users import EmailAlreadyRegisteredError

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_register_rate_limit)],
)
async def register(
    payload: RegisterRequest,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> User:
    try:
        user = await user_service.register_user(session, payload)
    except EmailAlreadyRegisteredError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    token, max_age = create_access_token(user.id)
    set_auth_cookies(response, token, max_age, settings)
    return user


@router.post(
    "/login",
    response_model=UserResponse,
    dependencies=[Depends(enforce_login_rate_limit)],
)
async def login(
    payload: LoginRequest,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> User:
    user = await user_service.authenticate_user(
        session,
        str(payload.email),
        payload.password,
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Cookie"},
        )

    token, max_age = create_access_token(user.id)
    set_auth_cookies(response, token, max_age, settings)
    return user


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def logout(
    response: Response,
    _: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> None:
    clear_auth_cookies(response, settings)


@router.get("/me", response_model=UserResponse)
async def read_current_user(current_user: User = Depends(get_current_user)) -> User:
    return current_user
