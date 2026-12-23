import uuid
from decimal import Decimal

from geoalchemy2.elements import WKTElement
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import (
    ObstructionCategory,
    ObstructionReport,
    ReportImage,
    ReportVerification,
    ReportVote,
    Severity,
    User,
    VerificationResult,
    VoteType,
)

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
) -> str:
    email = email or unique_email()
    response = await client.post(
        "/api/v1/auth/register",
        json={"full_name": full_name, "email": email, "password": password},
    )
    assert response.status_code == 201
    return email


async def test_update_profile_full_name(api_client: AsyncClient) -> None:
    await register_user(api_client, full_name="Old Name")

    response = await api_client.patch(
        "/api/v1/users/me",
        json={"full_name": "  New   Name  "},
        headers=csrf_headers(api_client),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["full_name"] == "New Name"
    assert "password_hash" not in body

    me = await api_client.get("/api/v1/auth/me")
    assert me.json()["full_name"] == "New Name"


async def test_update_profile_email(api_client: AsyncClient) -> None:
    old_email = await register_user(api_client)
    new_email = unique_email("changed")

    response = await api_client.patch(
        "/api/v1/users/me",
        json={"email": new_email.upper()},
        headers=csrf_headers(api_client),
    )
    assert response.status_code == 200
    assert response.json()["email"] == new_email

    old_login = await api_client.post(
        "/api/v1/auth/login",
        json={"email": old_email, "password": PASSWORD},
    )
    assert old_login.status_code == 401

    new_login = await api_client.post(
        "/api/v1/auth/login",
        json={"email": new_email, "password": PASSWORD},
    )
    assert new_login.status_code == 200


async def test_update_profile_rejects_duplicate_email(
    api_client: AsyncClient,
) -> None:
    first_email = await register_user(api_client)
    await register_user(api_client)

    response = await api_client.patch(
        "/api/v1/users/me",
        json={"email": first_email.upper()},
        headers=csrf_headers(api_client),
    )
    assert response.status_code == 409


async def test_update_profile_validation(api_client: AsyncClient) -> None:
    await register_user(api_client)
    headers = csrf_headers(api_client)

    empty = await api_client.patch("/api/v1/users/me", json={}, headers=headers)
    assert empty.status_code == 422

    bad_email = await api_client.patch(
        "/api/v1/users/me",
        json={"email": "not-an-email"},
        headers=headers,
    )
    assert bad_email.status_code == 422

    short_name = await api_client.patch(
        "/api/v1/users/me",
        json={"full_name": "A"},
        headers=headers,
    )
    assert short_name.status_code == 422


async def test_update_profile_requires_csrf(api_client: AsyncClient) -> None:
    await register_user(api_client)

    missing = await api_client.patch(
        "/api/v1/users/me",
        json={"full_name": "No CSRF"},
    )
    assert missing.status_code == 403

    wrong = await api_client.patch(
        "/api/v1/users/me",
        json={"full_name": "Wrong CSRF"},
        headers={get_settings().csrf_header_name: "wrong-token"},
    )
    assert wrong.status_code == 403


async def test_update_profile_requires_authentication(
    api_client: AsyncClient,
) -> None:
    settings = get_settings()
    api_client.cookies.set(settings.csrf_cookie_name, "token-value")

    response = await api_client.patch(
        "/api/v1/users/me",
        json={"full_name": "No Session"},
        headers={settings.csrf_header_name: "token-value"},
    )
    assert response.status_code == 401


async def test_delete_account_wrong_password(api_client: AsyncClient) -> None:
    await register_user(api_client)

    response = await api_client.request(
        "DELETE",
        "/api/v1/users/me",
        json={"password": "Wrong-Password-1"},
        headers=csrf_headers(api_client),
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Password is incorrect."

    me = await api_client.get("/api/v1/auth/me")
    assert me.status_code == 200


async def test_delete_account_requires_csrf_and_password(
    api_client: AsyncClient,
) -> None:
    await register_user(api_client)

    no_csrf = await api_client.request(
        "DELETE",
        "/api/v1/users/me",
        json={"password": PASSWORD},
    )
    assert no_csrf.status_code == 403

    no_password = await api_client.request(
        "DELETE",
        "/api/v1/users/me",
        json={},
        headers=csrf_headers(api_client),
    )
    assert no_password.status_code == 422

    me = await api_client.get("/api/v1/auth/me")
    assert me.status_code == 200


async def test_delete_account_anonymizes_and_keeps_history(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    email = await register_user(api_client, full_name="Reporter To Delete")
    user = (
        await db_session.execute(select(User).where(User.email == email))
    ).scalar_one()
    user_id = user.id
    old_hash = user.password_hash

    verifier = User(
        full_name="Verifier",
        email=unique_email("verifier"),
        password_hash="not-used-in-this-test",
    )
    category = ObstructionCategory(name=f"Category {uuid.uuid4().hex[:8]}")
    db_session.add_all([verifier, category])
    await db_session.flush()

    report = ObstructionReport(
        reporter_id=user_id,
        category_id=category.id,
        latitude=Decimal("52.370216"),
        longitude=Decimal("4.895168"),
        location=WKTElement("POINT(4.895168 52.370216)", srid=4326),
        severity=Severity.HIGH.value,
    )
    db_session.add(report)
    await db_session.flush()

    db_session.add_all(
        [
            ReportImage(report_id=report.id, image_path="reports/keep.jpg"),
            ReportVerification(
                report_id=report.id,
                verifier_id=verifier.id,
                verification_result=VerificationResult.CONFIRMED.value,
            ),
            ReportVote(
                report_id=report.id,
                user_id=user_id,
                vote_type=VoteType.CONFIRM.value,
            ),
        ]
    )
    await db_session.flush()

    response = await api_client.request(
        "DELETE",
        "/api/v1/users/me",
        json={"password": PASSWORD},
        headers=csrf_headers(api_client),
    )
    assert response.status_code == 204
    assert not api_client.cookies.get(get_settings().cookie_name)

    me = await api_client.get("/api/v1/auth/me")
    assert me.status_code == 401

    login = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
    )
    assert login.status_code == 401

    deleted_user = (
        await db_session.execute(
            select(User)
            .where(User.id == user_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    assert deleted_user.is_active is False
    assert deleted_user.full_name == "Deleted user"
    assert deleted_user.email == f"deleted-{user_id}@deleted.example.com"
    assert deleted_user.password_hash != old_hash
    assert deleted_user.password_hash.startswith("$argon2")

    # Reports, images and verifications stay. The reporter's votes are removed.
    report_count = (
        await db_session.execute(
            select(func.count())
            .select_from(ObstructionReport)
            .where(ObstructionReport.reporter_id == user_id)
        )
    ).scalar_one()
    assert report_count == 1

    image_count = (
        await db_session.execute(
            select(func.count())
            .select_from(ReportImage)
            .where(ReportImage.report_id == report.id)
        )
    ).scalar_one()
    assert image_count == 1

    verification_count = (
        await db_session.execute(
            select(func.count())
            .select_from(ReportVerification)
            .where(ReportVerification.report_id == report.id)
        )
    ).scalar_one()
    assert verification_count == 1

    vote_count = (
        await db_session.execute(
            select(func.count())
            .select_from(ReportVote)
            .where(ReportVote.user_id == user_id)
        )
    ).scalar_one()
    assert vote_count == 0

    # The verifier is not changed.
    other_user = (
        await db_session.execute(
            select(User)
            .where(User.id == verifier.id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    assert other_user.is_active is True
    assert other_user.full_name == "Verifier"
