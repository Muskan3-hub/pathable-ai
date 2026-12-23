import secrets
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password, verify_dummy_password, verify_password
from app.models import ReportVote, User
from app.schemas.auth import RegisterRequest
from app.schemas.user import UserUpdateRequest

DELETED_USER_FULL_NAME = "Deleted user"


class EmailAlreadyRegisteredError(Exception):
    """Raised when an email address is already in use."""


class InvalidPasswordError(Exception):
    """Raised when a re-authentication password is wrong."""


def normalize_email(email: str) -> str:
    return email.strip().lower()


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    result = await session.execute(
        select(User).where(func.lower(User.email) == normalize_email(email))
    )
    return result.scalar_one_or_none()


async def get_user_by_id(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    return await session.get(User, user_id)


async def register_user(session: AsyncSession, payload: RegisterRequest) -> User:
    email = normalize_email(str(payload.email))
    if await get_user_by_email(session, email) is not None:
        raise EmailAlreadyRegisteredError

    user = User(
        full_name=payload.full_name,
        email=email,
        password_hash=hash_password(payload.password),
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise EmailAlreadyRegisteredError from exc
    await session.refresh(user)
    return user


async def authenticate_user(
    session: AsyncSession,
    email: str,
    password: str,
) -> User | None:
    user = await get_user_by_email(session, email)
    if user is None:
        verify_dummy_password(password)
        return None
    if not verify_password(password, user.password_hash):
        return None
    if not user.is_active:
        return None
    return user


async def update_user_profile(
    session: AsyncSession,
    user: User,
    payload: UserUpdateRequest,
) -> User:
    if payload.full_name is not None:
        user.full_name = payload.full_name

    if payload.email is not None:
        new_email = normalize_email(str(payload.email))
        if new_email != user.email.strip().lower():
            existing = await get_user_by_email(session, new_email)
            if existing is not None and existing.id != user.id:
                raise EmailAlreadyRegisteredError
            user.email = new_email

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise EmailAlreadyRegisteredError from exc
    await session.refresh(user)
    return user


async def delete_user_account(
    session: AsyncSession,
    user: User,
    password: str,
) -> None:
    """Anonymize and deactivate the account.

    Reports and verifications stay in place so history is not lost. Votes
    and personal profile data are removed.
    """
    if not verify_password(password, user.password_hash):
        raise InvalidPasswordError

    await session.execute(delete(ReportVote).where(ReportVote.user_id == user.id))
    user.full_name = DELETED_USER_FULL_NAME
    user.email = f"deleted-{user.id}@deleted.example.com"
    user.password_hash = hash_password(secrets.token_urlsafe(32))
    user.is_active = False
    await session.commit()
