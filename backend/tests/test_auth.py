import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import verify_password
from app.models import User

PASSWORD = "Correct-Horse-9"


def unique_email(prefix: str = "user") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


def csrf_headers(client: AsyncClient) -> dict[str, str]:
    settings = get_settings()
    token = client.cookies.get(settings.csrf_cookie_name)
    assert token
    return {settings.csrf_header_name: token}


async def register_user(
    client: AsyncClient,
    email: str | None = None,
    password: str = PASSWORD,
    full_name: str = "Test User",
):
    email = email or unique_email()
    response = await client.post(
        "/api/v1/auth/register",
        json={"full_name": full_name, "email": email, "password": password},
    )
    return response, email


async def test_register_success(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    response, email = await register_user(
        api_client,
        email="New.User@Example.com",
        full_name="  New   User  ",
    )

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {
        "id",
        "full_name",
        "email",
        "is_active",
        "role",
        "created_at",
        "updated_at",
    }
    assert "password" not in body
    assert "password_hash" not in body
    assert body["full_name"] == "New User"
    assert body["email"] == "new.user@example.com"
    assert body["is_active"] is True

    settings = get_settings()
    set_cookies = response.headers.get_list("set-cookie")
    access_cookie = next(
        line for line in set_cookies if line.startswith(f"{settings.cookie_name}=")
    )
    assert "httponly" in access_cookie.lower()
    assert "samesite=lax" in access_cookie.lower()
    assert api_client.cookies.get(settings.csrf_cookie_name)

    user = (
        await db_session.execute(select(User).where(User.email == email.lower()))
    ).scalar_one()
    assert user.password_hash != PASSWORD
    assert user.password_hash.startswith("$argon2")
    assert verify_password(PASSWORD, user.password_hash)


async def test_register_duplicate_email(api_client: AsyncClient) -> None:
    email = unique_email("duplicate")
    first, _ = await register_user(api_client, email=email)
    assert first.status_code == 201

    second, _ = await register_user(api_client, email=email)
    assert second.status_code == 409
    assert second.json()["detail"] == "An account with this email already exists."


async def test_register_case_insensitive_duplicate_email(
    api_client: AsyncClient,
) -> None:
    email = unique_email("mixed")
    first, _ = await register_user(api_client, email=email)
    assert first.status_code == 201

    second, _ = await register_user(api_client, email=email.upper())
    assert second.status_code == 409


@pytest.mark.parametrize(
    "payload",
    [
        {"full_name": "Test User", "email": "not-an-email", "password": PASSWORD},
        {"full_name": "Test User", "email": "a@example.com", "password": "short"},
        {"full_name": "A", "email": "a@example.com", "password": PASSWORD},
        {"full_name": "Test User", "email": "a@example.com", "password": "        "},
        {"full_name": "Test User", "email": "a@example.com"},
    ],
)
async def test_register_rejects_invalid_input(
    api_client: AsyncClient,
    payload: dict,
) -> None:
    response = await api_client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 422


async def test_login_success(api_client: AsyncClient) -> None:
    email = unique_email("login")
    registered, _ = await register_user(api_client, email=email)
    assert registered.status_code == 201

    response = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email.upper(), "password": PASSWORD},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["email"] == email
    assert "password_hash" not in body
    assert api_client.cookies.get(get_settings().cookie_name)


async def test_login_wrong_password_and_unknown_email_are_indistinguishable(
    api_client: AsyncClient,
) -> None:
    email = unique_email("wrong")
    await register_user(api_client, email=email)

    wrong_password = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Wrong-Password-1"},
    )
    unknown_email = await api_client.post(
        "/api/v1/auth/login",
        json={"email": unique_email("missing"), "password": PASSWORD},
    )

    assert wrong_password.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_password.json()["detail"] == "Invalid email or password."
    assert unknown_email.json()["detail"] == "Invalid email or password."


async def test_me_requires_authentication(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/auth/me")
    assert response.status_code == 401


async def test_me_with_valid_cookie(api_client: AsyncClient) -> None:
    _, email = await register_user(api_client)

    response = await api_client.get("/api/v1/auth/me")
    assert response.status_code == 200
    assert response.json()["email"] == email


async def test_me_rejects_invalid_token(api_client: AsyncClient) -> None:
    api_client.cookies.set(get_settings().cookie_name, "not-a-valid-jwt")
    response = await api_client.get("/api/v1/auth/me")
    assert response.status_code == 401


async def test_me_rejects_expired_token(api_client: AsyncClient) -> None:
    settings = get_settings()
    now = datetime.now(UTC)
    expired = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "type": "access",
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    api_client.cookies.set(settings.cookie_name, expired)

    response = await api_client.get("/api/v1/auth/me")
    assert response.status_code == 401


async def test_me_rejects_token_for_unknown_user(api_client: AsyncClient) -> None:
    settings = get_settings()
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "type": "access",
            "iat": now,
            "exp": now + timedelta(minutes=10),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    api_client.cookies.set(settings.cookie_name, token)

    response = await api_client.get("/api/v1/auth/me")
    assert response.status_code == 401


async def test_logout_clears_session(api_client: AsyncClient) -> None:
    await register_user(api_client)
    settings = get_settings()

    response = await api_client.post(
        "/api/v1/auth/logout",
        headers=csrf_headers(api_client),
    )
    assert response.status_code == 204
    assert not api_client.cookies.get(settings.cookie_name)

    me = await api_client.get("/api/v1/auth/me")
    assert me.status_code == 401


async def test_logout_requires_csrf_header(api_client: AsyncClient) -> None:
    await register_user(api_client)

    response = await api_client.post("/api/v1/auth/logout")
    assert response.status_code == 403

    me = await api_client.get("/api/v1/auth/me")
    assert me.status_code == 200


async def test_untrusted_origin_is_rejected(api_client: AsyncClient) -> None:
    response = await api_client.post(
        "/api/v1/auth/login",
        json={"email": unique_email(), "password": PASSWORD},
        headers={"Origin": "http://evil.example"},
    )
    assert response.status_code == 403

    allowed = await api_client.post(
        "/api/v1/auth/login",
        json={"email": unique_email(), "password": PASSWORD},
        headers={"Origin": "http://127.0.0.1:5173"},
    )
    assert allowed.status_code == 401


async def test_login_rate_limit(api_client: AsyncClient) -> None:
    settings = get_settings()
    email = unique_email("ratelimit")
    await register_user(api_client, email=email)

    for _ in range(settings.login_rate_limit_requests):
        response = await api_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "Wrong-Password-1"},
        )
        assert response.status_code == 401

    blocked = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Wrong-Password-1"},
    )
    assert blocked.status_code == 429
    assert "retry-after" in blocked.headers


async def test_register_rate_limit(api_client: AsyncClient) -> None:
    settings = get_settings()
    for _ in range(settings.register_rate_limit_requests):
        response, _ = await register_user(api_client)
        assert response.status_code == 201

    blocked, _ = await register_user(api_client)
    assert blocked.status_code == 429
    assert "retry-after" in blocked.headers
