import secrets

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.rate_limit import rate_limiter
from app.core.security import TokenError, decode_access_token
from app.db.session import get_db_session
from app.models import User, UserRole
from app.services import users as user_service


def get_client_ip(request: Request) -> str:
    if request.client is None:
        return "unknown"
    return request.client.host


async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> User:
    token = request.cookies.get(settings.cookie_name)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated.",
            headers={"WWW-Authenticate": "Cookie"},
        )
    try:
        user_id = decode_access_token(token)
    except TokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated.",
            headers={"WWW-Authenticate": "Cookie"},
        )

    user = await user_service.get_user_by_id(session, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated.",
            headers={"WWW-Authenticate": "Cookie"},
        )
    return user


async def require_csrf(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    header_token = request.headers.get(settings.csrf_header_name)
    if (
        not cookie_token
        or not header_token
        or not secrets.compare_digest(cookie_token, header_token)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed.",
        )


async def enforce_login_rate_limit(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    allowed, retry_after = rate_limiter.check(
        f"login:{get_client_ip(request)}",
        settings.login_rate_limit_requests,
        settings.login_rate_limit_window_seconds,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )


async def enforce_register_rate_limit(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    allowed, retry_after = rate_limiter.check(
        f"register:{get_client_ip(request)}",
        settings.register_rate_limit_requests,
        settings.register_rate_limit_window_seconds,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )


def _check_user_rate_limit(
    request: Request,
    user: User,
    settings: Settings,
    scope: str,
    max_requests: int,
    window_seconds: int,
) -> None:
    allowed, retry_after = rate_limiter.check(
        f"{scope}:{user.id}:{get_client_ip(request)}",
        max_requests,
        window_seconds,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )


async def enforce_report_rate_limit(
    request: Request,
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> None:
    _check_user_rate_limit(
        request,
        current_user,
        settings,
        "report-create",
        settings.report_rate_limit_requests,
        settings.report_rate_limit_window_seconds,
    )


async def enforce_verification_rate_limit(
    request: Request,
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> None:
    _check_user_rate_limit(
        request,
        current_user,
        settings,
        "verification",
        settings.verification_rate_limit_requests,
        settings.verification_rate_limit_window_seconds,
    )


async def enforce_vote_rate_limit(
    request: Request,
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> None:
    _check_user_rate_limit(
        request,
        current_user,
        settings,
        "vote",
        settings.vote_rate_limit_requests,
        settings.vote_rate_limit_window_seconds,
    )


async def enforce_duplicate_check_rate_limit(
    request: Request,
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> None:
    _check_user_rate_limit(
        request,
        current_user,
        settings,
        "duplicate-check",
        settings.duplicate_check_rate_limit_requests,
        settings.duplicate_check_rate_limit_window_seconds,
    )


async def require_moderator(
    current_user: User = Depends(get_current_user),
) -> User:
    if current_user.role not in (
        UserRole.MODERATOR.value,
        UserRole.ADMIN.value,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Moderator access required.",
        )
    return current_user


async def require_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    if current_user.role != UserRole.ADMIN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required.",
        )
    return current_user


def set_auth_cookies(
    response: Response,
    access_token: str,
    max_age: int,
    settings: Settings,
) -> None:
    response.set_cookie(
        key=settings.cookie_name,
        value=access_token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=secrets.token_urlsafe(32),
        max_age=max_age,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )


def clear_auth_cookies(response: Response, settings: Settings) -> None:
    for key in (settings.cookie_name, settings.csrf_cookie_name):
        response.delete_cookie(
            key=key,
            path="/",
            secure=settings.cookie_secure,
            samesite=settings.cookie_samesite,
        )
