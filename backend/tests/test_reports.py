import io
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.main import app
from app.models import (
    ObstructionCategory,
    ObstructionReport,
    ReportImage,
    ReportVerification,
    ReportVote,
    User,
    VerificationResult,
    VoteType,
)
from app.services.categories import STANDARD_CATEGORIES, seed_categories
from app.services.storage import LocalStorage, get_storage

PASSWORD = "Correct-Horse-9"


def unique_email(prefix: str = "user") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


def csrf_headers(client: AsyncClient) -> dict[str, str]:
    settings = get_settings()
    token = client.cookies.get(settings.csrf_cookie_name)
    assert token
    return {settings.csrf_header_name: token}


def save_cookies(client: AsyncClient) -> dict[str, str]:
    return {cookie.name: cookie.value for cookie in client.cookies.jar}


def use_cookies(client: AsyncClient, cookies: dict[str, str]) -> None:
    client.cookies.clear()
    for name, value in cookies.items():
        client.cookies.set(name, value)


def clear_session(client: AsyncClient) -> None:
    client.cookies.clear()


async def register_user(
    client: AsyncClient,
    full_name: str = "Test User",
) -> tuple[dict, dict[str, str]]:
    email = unique_email()
    response = await client.post(
        "/api/v1/auth/register",
        json={"full_name": full_name, "email": email, "password": PASSWORD},
    )
    assert response.status_code == 201
    return response.json(), save_cookies(client)


async def make_category(
    db_session: AsyncSession,
    name: str | None = None,
    is_active: bool = True,
) -> ObstructionCategory:
    category = ObstructionCategory(
        name=name or f"Category {uuid.uuid4().hex[:10]}",
        description="Category for tests",
        is_active=is_active,
    )
    db_session.add(category)
    await db_session.flush()
    return category


def make_image_bytes(fmt: str = "JPEG", size: tuple[int, int] = (8, 8)) -> bytes:
    image = Image.new("RGB", size, (200, 40, 40))
    output = io.BytesIO()
    image.save(output, format=fmt)
    return output.getvalue()


def image_file(
    data: bytes,
    filename: str = "photo.jpg",
    content_type: str = "image/jpeg",
) -> tuple[str, tuple[str, bytes, str]]:
    return ("files", (filename, data, content_type))


def report_payload(
    category_id: uuid.UUID,
    **overrides,
) -> dict:
    payload = {
        "category_id": str(category_id),
        "description": "Scooter parked across the curb ramp.",
        "latitude": 52.370216,
        "longitude": 4.895168,
        "severity": "high",
    }
    payload.update(overrides)
    return payload


async def create_report(
    client: AsyncClient,
    default_category_id: uuid.UUID,
    **overrides,
):
    category_id = overrides.pop("category_id", default_category_id)
    return await client.post(
        "/api/v1/reports",
        json=report_payload(category_id, **overrides),
        headers=csrf_headers(client),
    )


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    backend = LocalStorage(tmp_path)
    app.dependency_overrides[get_storage] = lambda: backend
    return backend


async def test_create_report_persists_with_geometry_and_pending_status(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    user, _ = await register_user(api_client, full_name="Reporter One")
    category = await make_category(db_session)

    before = datetime.now(UTC)
    response = await create_report(api_client, category.id)
    assert response.status_code == 201

    body = response.json()
    assert body["category"]["id"] == str(category.id)
    assert body["category"]["name"] == category.name
    assert body["description"] == "Scooter parked across the curb ramp."
    assert body["latitude"] == pytest.approx(52.370216)
    assert body["longitude"] == pytest.approx(4.895168)
    assert body["severity"] == "high"
    assert body["verification_status"] == "pending"
    assert body["is_active"] is True
    assert body["reporter"] == {"id": user["id"], "full_name": "Reporter One"}
    assert "email" not in body["reporter"]
    assert body["images"] == []
    assert body["created_at"]
    assert body["updated_at"]

    expires_at = datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00"))
    expected = before + timedelta(
        days=get_settings().report_default_expiry_days
    )
    assert abs((expires_at - expected).total_seconds()) < 120

    row = (
        await db_session.execute(
            text(
                """
                SELECT
                    ST_AsText(location),
                    ST_SRID(location),
                    ST_X(location),
                    ST_Y(location),
                    GeometryType(location),
                    verification_status,
                    reporter_id,
                    category_id
                FROM obstruction_reports
                WHERE id = :id
                """
            ),
            {"id": body["id"]},
        )
    ).one()
    assert row[0] == "POINT(4.895168 52.370216)"
    assert row[1] == 4326
    assert float(row[2]) == pytest.approx(4.895168)
    assert float(row[3]) == pytest.approx(52.370216)
    assert row[4] == "POINT"
    assert row[5] == "pending"
    assert str(row[6]) == user["id"]
    assert str(row[7]) == str(category.id)


async def test_create_report_requires_authentication_and_csrf(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    category = await make_category(db_session)
    clear_session(api_client)
    settings = get_settings()
    # A matching CSRF pair lets the request reach the authentication check.
    api_client.cookies.set(settings.csrf_cookie_name, "guest-token")

    unauthenticated = await api_client.post(
        "/api/v1/reports",
        json=report_payload(category.id),
        headers={settings.csrf_header_name: "guest-token"},
    )
    assert unauthenticated.status_code == 401

    await register_user(api_client)
    settings = get_settings()
    api_client.cookies.delete(settings.csrf_cookie_name)
    no_csrf = await api_client.post(
        "/api/v1/reports",
        json=report_payload(category.id),
    )
    assert no_csrf.status_code == 403

    count = (
        await db_session.execute(
            select(func.count())
            .select_from(ObstructionReport)
            .where(ObstructionReport.category_id == category.id)
        )
    ).scalar_one()
    assert count == 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"latitude": 91},
        {"latitude": -90.5},
        {"longitude": 181},
        {"longitude": -180.5},
        {"severity": "extreme"},
        {"description": "abc"},
        {"description": "     "},
        {"description": "x" * 2001},
        {"category_id": "not-a-uuid"},
        {"verification_status": "verified"},
        {"reporter_id": str(uuid.uuid4())},
    ],
)
async def test_create_report_rejects_invalid_input(
    api_client: AsyncClient,
    db_session: AsyncSession,
    overrides: dict,
) -> None:
    await register_user(api_client)
    category = await make_category(db_session)
    response = await create_report(api_client, category.id, **overrides)
    assert response.status_code == 422


async def test_create_report_rejects_unknown_or_inactive_category(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await register_user(api_client)
    unknown = await create_report(api_client, uuid.uuid4())
    assert unknown.status_code == 422
    assert unknown.json()["detail"] == "Category not found."

    inactive = await make_category(db_session, is_active=False)
    response = await create_report(api_client, inactive.id)
    assert response.status_code == 422


async def test_list_reports_pagination_and_filters(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await register_user(api_client)
    category_a = await make_category(db_session)
    category_b = await make_category(db_session)

    created_ids = []
    for severity in ("low", "high", "high"):
        response = await create_report(api_client, category_a.id, severity=severity)
        assert response.status_code == 201
        created_ids.append(response.json()["id"])
    other = await create_report(api_client, category_b.id, severity="medium")
    assert other.status_code == 201

    page_one = await api_client.get(
        "/api/v1/reports",
        params={"category_id": str(category_a.id), "page": 1, "page_size": 2},
    )
    assert page_one.status_code == 200
    body_one = page_one.json()
    assert body_one["total"] == 3
    assert body_one["pages"] == 2
    assert body_one["page"] == 1
    assert body_one["page_size"] == 2
    assert len(body_one["items"]) == 2

    page_two = await api_client.get(
        "/api/v1/reports",
        params={"category_id": str(category_a.id), "page": 2, "page_size": 2},
    )
    body_two = page_two.json()
    assert len(body_two["items"]) == 1
    assert set(item["id"] for item in body_one["items"] + body_two["items"]) == set(
        created_ids
    )

    high = await api_client.get(
        "/api/v1/reports",
        params={"category_id": str(category_a.id), "severity": "high"},
    )
    assert high.json()["total"] == 2
    assert all(item["severity"] == "high" for item in high.json()["items"])

    pending = await api_client.get(
        "/api/v1/reports",
        params={"category_id": str(category_a.id), "status": "pending"},
    )
    assert pending.json()["total"] == 3

    verified = await api_client.get(
        "/api/v1/reports",
        params={"category_id": str(category_a.id), "status": "verified"},
    )
    assert verified.json()["total"] == 0

    only_b = await api_client.get(
        "/api/v1/reports", params={"category_id": str(category_b.id)}
    )
    assert only_b.json()["total"] == 1
    assert only_b.json()["items"][0]["id"] == other.json()["id"]

    bad_page = await api_client.get("/api/v1/reports", params={"page": 0})
    assert bad_page.status_code == 422
    bad_size = await api_client.get("/api/v1/reports", params={"page_size": 101})
    assert bad_size.status_code == 422


async def test_list_reports_geographic_filter(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await register_user(api_client)
    category = await make_category(db_session)

    near = await create_report(
        api_client, category.id, latitude=12.345, longitude=67.89
    )
    far = await create_report(
        api_client, category.id, latitude=40.1, longitude=-70.2
    )
    assert near.status_code == 201 and far.status_code == 201

    inside = await api_client.get(
        "/api/v1/reports",
        params={
            "category_id": str(category.id),
            "min_lon": 67.88,
            "min_lat": 12.335,
            "max_lon": 67.90,
            "max_lat": 12.355,
        },
    )
    assert inside.status_code == 200
    assert inside.json()["total"] == 1
    assert inside.json()["items"][0]["id"] == near.json()["id"]

    outside = await api_client.get(
        "/api/v1/reports",
        params={
            "category_id": str(category.id),
            "min_lon": 10.0,
            "min_lat": 10.0,
            "max_lon": 10.5,
            "max_lat": 10.5,
        },
    )
    assert outside.json()["total"] == 0

    partial = await api_client.get(
        "/api/v1/reports", params={"min_lon": 67.88}
    )
    assert partial.status_code == 422

    inverted = await api_client.get(
        "/api/v1/reports",
        params={"min_lon": 68, "min_lat": 12, "max_lon": 67, "max_lat": 13},
    )
    assert inverted.status_code == 422

    out_of_range = await api_client.get(
        "/api/v1/reports",
        params={"min_lon": 0, "min_lat": -91, "max_lon": 1, "max_lat": 1},
    )
    assert out_of_range.status_code == 422


async def test_unauthenticated_access_is_rejected(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    user, cookies = await register_user(api_client)
    category = await make_category(db_session)
    report = (await create_report(api_client, category.id)).json()
    image = await api_client.post(
        f"/api/v1/reports/{report['id']}/images",
        files=[image_file(make_image_bytes())],
        headers=csrf_headers(api_client),
    )
    assert image.status_code == 201
    image_id = image.json()[0]["id"]
    clear_session(api_client)
    settings = get_settings()
    api_client.cookies.set(settings.csrf_cookie_name, "guest-token")
    guest_headers = {settings.csrf_header_name: "guest-token"}

    report_id = report["id"]
    checks = [
        await api_client.get("/api/v1/categories"),
        await api_client.get("/api/v1/reports"),
        await api_client.get("/api/v1/reports/mine"),
        await api_client.get(f"/api/v1/reports/{report_id}"),
        await api_client.patch(
            f"/api/v1/reports/{report_id}",
            json={"description": "Changed text"},
            headers=guest_headers,
        ),
        await api_client.delete(
            f"/api/v1/reports/{report_id}", headers=guest_headers
        ),
        await api_client.post(
            f"/api/v1/reports/{report_id}/images",
            files=[image_file(make_image_bytes())],
            headers=guest_headers,
        ),
        await api_client.get(
            f"/api/v1/reports/{report_id}/images/{image_id}"
        ),
    ]
    for response in checks:
        assert response.status_code == 401
    assert user["id"] == report["reporter"]["id"]
    use_cookies(api_client, cookies)


async def test_report_ownership_enforced_on_update_and_delete(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    owner, owner_cookies = await register_user(api_client, full_name="Owner")
    category = await make_category(db_session)
    other_category = await make_category(db_session)
    created = (await create_report(api_client, category.id)).json()
    report_id = created["id"]

    # Second user B replaces the session cookies.
    _, other_cookies = await register_user(api_client, full_name="Other")

    detail = await api_client.get(f"/api/v1/reports/{report_id}")
    assert detail.status_code == 200

    patch = await api_client.patch(
        f"/api/v1/reports/{report_id}",
        json={"description": "Changed by another user."},
        headers=csrf_headers(api_client),
    )
    assert patch.status_code == 403

    delete = await api_client.delete(
        f"/api/v1/reports/{report_id}", headers=csrf_headers(api_client)
    )
    assert delete.status_code == 403

    upload = await api_client.post(
        f"/api/v1/reports/{report_id}/images",
        files=[image_file(make_image_bytes())],
        headers=csrf_headers(api_client),
    )
    assert upload.status_code == 403

    still = (
        await db_session.execute(
            text(
                "SELECT description, verification_status FROM obstruction_reports "
                "WHERE id = :id"
            ),
            {"id": report_id},
        )
    ).one()
    assert still[0] == "Scooter parked across the curb ramp."
    assert still[1] == "pending"

    # The owner can update permitted fields.
    use_cookies(api_client, owner_cookies)
    updated = await api_client.patch(
        f"/api/v1/reports/{report_id}",
        json={
            "description": "Updated description of the obstruction.",
            "severity": "critical",
            "category_id": str(other_category.id),
            "latitude": 52.38,
            "longitude": 4.9,
        },
        headers=csrf_headers(api_client),
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["description"] == "Updated description of the obstruction."
    assert body["severity"] == "critical"
    assert body["category"]["id"] == str(other_category.id)
    assert body["latitude"] == pytest.approx(52.38)
    assert body["longitude"] == pytest.approx(4.9)
    assert body["verification_status"] == "pending"
    assert body["reporter"]["id"] == owner["id"]

    geometry = (
        await db_session.execute(
            text(
                "SELECT ST_AsText(location), ST_X(location), ST_Y(location) "
                "FROM obstruction_reports WHERE id = :id"
            ),
            {"id": report_id},
        )
    ).one()
    assert geometry[0] == "POINT(4.9 52.38)"
    assert float(geometry[1]) == pytest.approx(4.9)
    assert float(geometry[2]) == pytest.approx(52.38)

    # The owner cannot set the verification status directly.
    forbidden_status = await api_client.patch(
        f"/api/v1/reports/{report_id}",
        json={"verification_status": "verified"},
        headers=csrf_headers(api_client),
    )
    assert forbidden_status.status_code == 422
    status_row = (
        await db_session.execute(
            text(
                "SELECT verification_status FROM obstruction_reports "
                "WHERE id = :id"
            ),
            {"id": report_id},
        )
    ).scalar_one()
    assert status_row == "pending"

    empty = await api_client.patch(
        f"/api/v1/reports/{report_id}",
        json={},
        headers=csrf_headers(api_client),
    )
    assert empty.status_code == 422

    no_csrf = await api_client.patch(
        f"/api/v1/reports/{report_id}",
        json={"description": "No CSRF header on this request."},
    )
    assert no_csrf.status_code == 403

    # The owner can delete the report.
    deleted = await api_client.delete(
        f"/api/v1/reports/{report_id}", headers=csrf_headers(api_client)
    )
    assert deleted.status_code == 204
    missing = await api_client.get(f"/api/v1/reports/{report_id}")
    assert missing.status_code == 404
    assert other_cookies


async def test_report_detail_and_expired_visibility(
    api_client: AsyncClient,
    db_session: AsyncSession,
    storage: LocalStorage,
) -> None:
    _, owner_cookies = await register_user(api_client, full_name="Detail Owner")
    category = await make_category(db_session)
    created = (await create_report(api_client, category.id)).json()
    report_id = created["id"]
    upload = await api_client.post(
        f"/api/v1/reports/{report_id}/images",
        files=[image_file(make_image_bytes())],
        headers=csrf_headers(api_client),
    )
    assert upload.status_code == 201

    _, other_cookies = await register_user(api_client, full_name="Other Viewer")
    detail = await api_client.get(f"/api/v1/reports/{report_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["category"]["name"] == category.name
    assert set(body["reporter"]) == {"id", "full_name"}
    assert len(body["images"]) == 1
    assert body["images"][0]["url"] == (
        f"/api/v1/reports/{report_id}/images/{body['images'][0]['id']}"
    )
    assert body["created_at"] and body["updated_at"] and body["expires_at"]
    assert body["verification_status"] == "pending"

    # Expire the report.
    await db_session.execute(
        text(
            "UPDATE obstruction_reports SET expires_at = :past WHERE id = :id"
        ),
        {"past": datetime.now(UTC) - timedelta(days=1), "id": report_id},
    )
    await db_session.flush()

    other_view = await api_client.get(f"/api/v1/reports/{report_id}")
    assert other_view.status_code == 404
    other_image = await api_client.get(body["images"][0]["url"])
    assert other_image.status_code == 404

    use_cookies(api_client, owner_cookies)
    owner_view = await api_client.get(f"/api/v1/reports/{report_id}")
    assert owner_view.status_code == 200
    assert owner_view.json()["verification_status"] == "expired"
    assert owner_view.json()["is_active"] is False
    owner_image = await api_client.get(body["images"][0]["url"])
    assert owner_image.status_code == 200
    assert other_cookies


async def test_report_expiration_mine_and_default_listing(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    _, owner_cookies = await register_user(api_client, full_name="History Owner")
    category = await make_category(db_session)

    active = (await create_report(api_client, category.id)).json()
    expired = (await create_report(api_client, category.id)).json()
    await db_session.execute(
        text(
            "UPDATE obstruction_reports SET expires_at = :past WHERE id = :id"
        ),
        {"past": datetime.now(UTC) - timedelta(hours=1), "id": expired["id"]},
    )
    await db_session.flush()

    default_list = await api_client.get(
        "/api/v1/reports", params={"category_id": str(category.id)}
    )
    assert default_list.status_code == 200
    assert default_list.json()["total"] == 1
    assert default_list.json()["items"][0]["id"] == active["id"]

    history_list = await api_client.get(
        "/api/v1/reports",
        params={
            "category_id": str(category.id),
            "status": "expired",
            "active_only": "false",
        },
    )
    assert history_list.json()["total"] == 1
    assert history_list.json()["items"][0]["id"] == expired["id"]
    assert history_list.json()["items"][0]["verification_status"] == "expired"
    assert history_list.json()["items"][0]["is_active"] is False

    mine = await api_client.get("/api/v1/reports/mine")
    assert mine.status_code == 200
    assert mine.json()["total"] == 2
    statuses = {item["id"]: item["verification_status"] for item in mine.json()["items"]}
    assert statuses == {
        active["id"]: "pending",
        expired["id"]: "expired",
    }

    mine_expired = await api_client.get(
        "/api/v1/reports/mine", params={"status": "expired"}
    )
    assert mine_expired.json()["total"] == 1
    assert mine_expired.json()["items"][0]["id"] == expired["id"]

    mine_pending = await api_client.get(
        "/api/v1/reports/mine", params={"status": "pending"}
    )
    assert mine_pending.json()["total"] == 1

    page_two = await api_client.get(
        "/api/v1/reports/mine", params={"page": 2, "page_size": 1}
    )
    assert page_two.json()["total"] == 2
    assert page_two.json()["pages"] == 2
    assert len(page_two.json()["items"]) == 1

    # Another user does not see the owner's reports in /mine or the list.
    await register_user(api_client, full_name="Second Owner")
    other_mine = await api_client.get("/api/v1/reports/mine")
    assert other_mine.json()["total"] == 0
    other_list = await api_client.get(
        "/api/v1/reports", params={"category_id": str(category.id)}
    )
    assert other_list.json()["total"] == 1
    assert other_list.json()["items"][0]["id"] == active["id"]
    use_cookies(api_client, owner_cookies)


async def test_image_upload_retrieval_and_multiple_images(
    api_client: AsyncClient,
    db_session: AsyncSession,
    storage: LocalStorage,
    tmp_path: Path,
) -> None:
    _, owner_cookies = await register_user(api_client)
    category = await make_category(db_session)
    report = (await create_report(api_client, category.id)).json()
    report_id = report["id"]

    response = await api_client.post(
        f"/api/v1/reports/{report_id}/images",
        files=[
            image_file(make_image_bytes("JPEG"), "one.jpg", "image/jpeg"),
            image_file(make_image_bytes("PNG"), "two.png", "image/png"),
            image_file(make_image_bytes("WEBP"), "three.webp", "image/webp"),
        ],
        headers=csrf_headers(api_client),
    )
    assert response.status_code == 201
    images = response.json()
    assert len(images) == 3
    for image in images:
        assert image["url"] == (
            f"/api/v1/reports/{report_id}/images/{image['id']}"
        )

    rows = (
        await db_session.execute(
            select(ReportImage).where(ReportImage.report_id == report["id"])
        )
    ).scalars().all()
    assert len(rows) == 3
    for row in rows:
        assert row.image_path.startswith(f"reports/{report_id}/")
        assert not Path(row.image_path).is_absolute()
        assert ".." not in row.image_path
        assert (tmp_path / row.image_path).is_file()

    detail = (await api_client.get(f"/api/v1/reports/{report_id}")).json()
    assert len(detail["images"]) == 3
    for image in images:
        assert image["url"] in {item["url"] for item in detail["images"]}

    expected_magic = {
        "image/jpeg": b"\xff\xd8",
        "image/png": b"\x89PNG",
        "image/webp": b"RIFF",
    }
    for index, image in enumerate(images):
        for cookies in (owner_cookies, None):
            if cookies is not None:
                use_cookies(api_client, cookies)
            fetch = await api_client.get(image["url"])
            assert fetch.status_code == 200
            media_type = expected_magic and list(expected_magic)[index]
            assert fetch.headers["content-type"].startswith(media_type)
            assert fetch.headers["x-content-type-options"] == "nosniff"
            assert fetch.content.startswith(expected_magic[media_type])
            # The filesystem path must not appear in the response.
            assert str(tmp_path) not in fetch.headers.get("content-disposition", "")

    # Another authenticated user can view images of an active report.
    await register_user(api_client, full_name="Viewer")
    for image in images:
        fetch = await api_client.get(image["url"])
        assert fetch.status_code == 200

    clear_session(api_client)
    unauthorized = await api_client.get(images[0]["url"])
    assert unauthorized.status_code == 401


async def test_image_upload_validation(
    api_client: AsyncClient,
    db_session: AsyncSession,
    storage: LocalStorage,
) -> None:
    await register_user(api_client)
    category = await make_category(db_session)
    report = (await create_report(api_client, category.id)).json()
    report_id = report["id"]
    url = f"/api/v1/reports/{report_id}/images"
    headers = csrf_headers(api_client)
    settings = get_settings()

    unsupported = await api_client.post(
        url,
        files=[image_file(b"hello", "note.txt", "text/plain")],
        headers=headers,
    )
    assert unsupported.status_code == 415

    gif = await api_client.post(
        url,
        files=[image_file(make_image_bytes("GIF"), "anim.gif", "image/gif")],
        headers=headers,
    )
    assert gif.status_code == 415

    fake = await api_client.post(
        url,
        files=[image_file(b"this is not an image", "fake.jpg", "image/jpeg")],
        headers=headers,
    )
    assert fake.status_code == 400

    gif_as_jpeg = await api_client.post(
        url,
        files=[image_file(make_image_bytes("GIF"), "gif.jpg", "image/jpeg")],
        headers=headers,
    )
    assert gif_as_jpeg.status_code == 400

    mismatch = await api_client.post(
        url,
        files=[image_file(make_image_bytes("PNG"), "png.jpg", "image/jpeg")],
        headers=headers,
    )
    assert mismatch.status_code == 400

    empty = await api_client.post(
        url,
        files=[image_file(b"", "empty.jpg", "image/jpeg")],
        headers=headers,
    )
    assert empty.status_code == 400

    too_large = await api_client.post(
        url,
        files=[
            image_file(
                b"x" * (settings.max_upload_bytes + 1),
                "huge.jpg",
                "image/jpeg",
            )
        ],
        headers=headers,
    )
    assert too_large.status_code == 413

    # Rejected uploads must not leave rows or files behind.
    assert (
        await db_session.execute(
            select(func.count())
            .select_from(ReportImage)
            .where(ReportImage.report_id == report["id"])
        )
    ).scalar_one() == 0

    too_many_files = [
        image_file(make_image_bytes(), f"photo-{index}.jpg", "image/jpeg")
        for index in range(settings.max_images_per_report + 1)
    ]
    too_many = await api_client.post(url, files=too_many_files, headers=headers)
    assert too_many.status_code == 400

    exactly_max = too_many_files[: settings.max_images_per_report]
    accepted = await api_client.post(url, files=exactly_max, headers=headers)
    assert accepted.status_code == 201
    assert len(accepted.json()) == settings.max_images_per_report

    beyond_max = await api_client.post(
        url,
        files=[image_file(make_image_bytes())],
        headers=headers,
    )
    assert beyond_max.status_code == 400


async def test_delete_report_removes_children_and_files(
    api_client: AsyncClient,
    db_session: AsyncSession,
    storage: LocalStorage,
    tmp_path: Path,
) -> None:
    owner, owner_cookies = await register_user(api_client)
    category = await make_category(db_session)
    report = (await create_report(api_client, category.id)).json()
    report_id = report["id"]

    upload = await api_client.post(
        f"/api/v1/reports/{report_id}/images",
        files=[
            image_file(make_image_bytes("JPEG"), "a.jpg", "image/jpeg"),
            image_file(make_image_bytes("PNG"), "b.png", "image/png"),
        ],
        headers=csrf_headers(api_client),
    )
    assert upload.status_code == 201
    stored_files = list(tmp_path.rglob("*.*"))
    assert len(stored_files) == 2

    verifier = User(
        full_name="Verifier",
        email=unique_email("verifier"),
        password_hash="not-used-in-this-test",
    )
    db_session.add(verifier)
    await db_session.flush()
    db_session.add_all(
        [
            ReportVerification(
                report_id=report["id"],
                verifier_id=verifier.id,
                verification_result=VerificationResult.CONFIRMED.value,
            ),
            ReportVote(
                report_id=report["id"],
                user_id=verifier.id,
                vote_type=VoteType.CONFIRM.value,
            ),
        ]
    )
    await db_session.flush()

    use_cookies(api_client, owner_cookies)
    deleted = await api_client.delete(
        f"/api/v1/reports/{report_id}", headers=csrf_headers(api_client)
    )
    assert deleted.status_code == 204

    for model in (
        ObstructionReport,
        ReportImage,
        ReportVerification,
        ReportVote,
    ):
        column = getattr(model, "report_id", None)
        if model is ObstructionReport:
            column = ObstructionReport.id
        count = (
            await db_session.execute(
                select(func.count()).select_from(model).where(column == report["id"])
            )
        ).scalar_one()
        assert count == 0

    assert not (tmp_path / "reports" / report_id).exists()
    assert list(tmp_path.rglob("*.*")) == []
    assert owner["id"] == report["reporter"]["id"]


async def test_seed_categories_is_idempotent(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    names = [name for name, _ in STANDARD_CATEGORIES]
    assert len(names) == 8

    before = (
        await db_session.execute(
            select(func.count())
            .select_from(ObstructionCategory)
            .where(ObstructionCategory.name.in_(names))
        )
    ).scalar_one()
    await seed_categories(db_session)
    await seed_categories(db_session)
    after = (
        await db_session.execute(
            select(func.count())
            .select_from(ObstructionCategory)
            .where(ObstructionCategory.name.in_(names))
        )
    ).scalar_one()
    assert before <= after == 8

    rows = (
        await db_session.execute(
            select(ObstructionCategory).where(ObstructionCategory.name.in_(names))
        )
    ).scalars().all()
    assert sorted(row.name for row in rows) == sorted(names)


async def test_categories_endpoint_lists_active_categories(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await register_user(api_client)
    await seed_categories(db_session)
    inactive = await make_category(db_session, is_active=False)

    response = await api_client.get("/api/v1/categories")
    assert response.status_code == 200
    body = response.json()
    names = {item["name"] for item in body}
    standard_names = {name for name, _ in STANDARD_CATEGORIES}
    assert standard_names <= names
    assert inactive.name not in names
    assert all(set(item) == {"id", "name", "description"} for item in body)


async def test_unknown_report_returns_not_found(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await register_user(api_client)
    missing_id = uuid.uuid4()
    headers = csrf_headers(api_client)

    detail = await api_client.get(f"/api/v1/reports/{missing_id}")
    assert detail.status_code == 404
    patch = await api_client.patch(
        f"/api/v1/reports/{missing_id}",
        json={"description": "Nothing to update."},
        headers=headers,
    )
    assert patch.status_code == 404
    delete = await api_client.delete(
        f"/api/v1/reports/{missing_id}", headers=headers
    )
    assert delete.status_code == 404
    upload = await api_client.post(
        f"/api/v1/reports/{missing_id}/images",
        files=[image_file(make_image_bytes())],
        headers=headers,
    )
    assert upload.status_code == 404
