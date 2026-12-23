import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import User


PASSWORD = "Correct-Horse-9"


def csrf_headers(client: AsyncClient) -> dict[str, str]:
    settings = get_settings()
    token = client.cookies.get(settings.csrf_cookie_name)
    assert token
    return {settings.csrf_header_name: token}


async def register(client: AsyncClient, email: str) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Test User", "email": email, "password": PASSWORD},
    )
    assert response.status_code == 201


async def promote(client: AsyncClient, db_session: AsyncSession, email: str, role: str) -> None:
    result = await db_session.execute(select(User).where(User.email == email.lower()))
    user = result.scalar_one()
    user.role = role
    await db_session.commit()


@pytest.mark.asyncio
async def test_normal_user_cannot_access_admin(api_client: AsyncClient) -> None:
    email = f"normal-{uuid.uuid4().hex[:8]}@example.com"
    await register(api_client, email)
    response = await api_client.get("/api/v1/admin/analytics/overview")
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_admin_can_access_overview_and_users(api_client: AsyncClient, db_session: AsyncSession) -> None:
    email = f"admin-{uuid.uuid4().hex[:8]}@example.com"
    await register(api_client, email)
    await promote(api_client, db_session, email, "admin")

    overview = await api_client.get("/api/v1/admin/analytics/overview")
    assert overview.status_code == 200
    body = overview.json()
    assert "users" in body and "reports" in body

    users = await api_client.get("/api/v1/admin/users")
    assert users.status_code == 200
    assert users.json()["total"] >= 1


@pytest.mark.asyncio
async def test_admin_can_change_role_and_status(api_client: AsyncClient, db_session: AsyncSession) -> None:
    admin_email = f"admin2-{uuid.uuid4().hex[:8]}@example.com"
    target_email = f"target-{uuid.uuid4().hex[:8]}@example.com"
    await register(api_client, admin_email)
    await promote(api_client, db_session, admin_email, "admin")

    # register target in a separate client? Reuse same client would overwrite session; instead create user directly
    target = User(full_name="Target", email=target_email, password_hash="x", role="user")
    db_session.add(target)
    await db_session.commit()

    role_response = await api_client.patch(
        f"/api/v1/admin/users/{target.id}/role",
        json={"role": "moderator"},
        headers=csrf_headers(api_client),
    )
    assert role_response.status_code == 200
    assert role_response.json()["role"] == "moderator"

    status_response = await api_client.patch(
        f"/api/v1/admin/users/{target.id}/status",
        json={"is_active": False},
        headers=csrf_headers(api_client),
    )
    assert status_response.status_code == 200
    assert status_response.json()["is_active"] is False