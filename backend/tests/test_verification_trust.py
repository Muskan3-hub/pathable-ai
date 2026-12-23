"""Phase 6 tests: verification, votes, status engine, duplicates, trust, admin."""
import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from geoalchemy2.elements import WKTElement
from httpx import AsyncClient
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.main import app
from app.models import (
    ObstructionCategory,
    ObstructionReport,
    ReportModerationAction,
    ReportVerification,
    ReportVote,
    User,
    UserRole,
    VerificationResult,
)
from app.schemas.trust import VerificationSubmitRequest
from app.services import verification as verification_service
from app.services.trust import compute_credibility

PASSWORD = "Correct-Horse-9"


@pytest.fixture(autouse=True)
def _relax_register_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    # These tests create several users in one client session.
    monkeypatch.setattr(get_settings(), "register_rate_limit_requests", 1000)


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
        client.cookies.set(name, value, domain="test.local", path="/")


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


async def make_category(db_session: AsyncSession) -> ObstructionCategory:
    category = ObstructionCategory(
        name=f"Category {uuid.uuid4().hex[:10]}",
        description="Category for tests",
    )
    db_session.add(category)
    await db_session.flush()
    return category


async def create_report(
    client: AsyncClient,
    category_id: uuid.UUID,
    **overrides,
) -> dict:
    payload = {
        "category_id": str(category_id),
        "description": "Scooter parked across the curb ramp.",
        "latitude": 28.6139,
        "longitude": 77.209,
        "severity": "high",
    }
    payload.update(overrides)
    response = await client.post(
        "/api/v1/reports",
        json=payload,
        headers=csrf_headers(client),
    )
    assert response.status_code == 201, response.text
    return response.json()


async def verify(
    client: AsyncClient,
    report_id: str,
    action: str = "confirmed",
    **extra,
):
    payload = {"action": action}
    payload.update(extra)
    return await client.post(
        f"/api/v1/reports/{report_id}/verifications",
        json=payload,
        headers=csrf_headers(client),
    )


async def vote(client: AsyncClient, report_id: str, value: str):
    return await client.put(
        f"/api/v1/reports/{report_id}/vote",
        json={"vote": value},
        headers=csrf_headers(client),
    )


def no_cooldown(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "verification_cooldown_seconds", 0)


async def switch_to_new_user(
    client: AsyncClient,
    full_name: str = "Other User",
) -> tuple[dict, dict[str, str]]:
    return await register_user(client, full_name=full_name)


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------


async def test_verification_creation_and_status_transitions(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    owner, _ = await register_user(api_client, "Owner")
    category = await make_category(db_session)
    created = await create_report(api_client, category.id)
    report_id = created["id"]
    trust = created["trust"]
    assert trust["confirmation_count"] == 0
    assert trust["credibility"]["score"] == 50.0
    assert trust["viewer"]["is_reporter"] is True
    assert "not proof" in trust["credibility"]["disclaimer"].lower()

    await switch_to_new_user(api_client, "Verifier One")
    first = await verify(
        api_client,
        report_id,
        "confirmed",
        comment="  Still   there today. ",
        latitude=28.6138,
        longitude=77.2091,
    )
    assert first.status_code == 201, first.text
    first_body = first.json()
    assert first_body["verification_status"] == "pending"
    assert first_body["trust"]["confirmation_count"] == 1
    assert first_body["trust"]["viewer"]["has_active_verification"] is True
    assert first_body["trust"]["viewer"]["verification_action"] == "confirmed"
    assert first_body["trust"]["status_explanation"]["status"] == "pending"
    assert "1 more" in first_body["trust"]["status_explanation"]["reason"]

    history = await api_client.get(f"/api/v1/reports/{report_id}/verifications")
    assert history.status_code == 200
    rows = history.json()
    assert len(rows) == 1
    assert rows[0]["action"] == "confirmed"
    assert rows[0]["comment"] == "Still there today."
    assert rows[0]["latitude"] == pytest.approx(28.6138)
    assert rows[0]["longitude"] == pytest.approx(77.2091)
    assert rows[0]["active"] is True
    assert rows[0]["superseded_at"] is None
    assert rows[0]["verifier"]["full_name"] == "Verifier One"

    # Second independent confirmation verifies the report.
    await switch_to_new_user(api_client, "Verifier Two")
    second = await verify(api_client, report_id, "confirmed")
    assert second.status_code == 201, second.text
    body = second.json()
    assert body["verification_status"] == "verified"
    assert body["trust"]["confirmation_count"] == 2
    assert body["trust"]["distinct_verifiers"] == 2
    assert body["trust"]["status_explanation"]["status"] == "verified"
    assert "Verified" in body["trust"]["status_explanation"]["headline"]
    assert body["trust"]["credibility"]["score"] == pytest.approx(
        50 + 2 * 6 + 5
    )
    # The verification renewed the validity period.
    expires_at = datetime.fromisoformat(
        body["expires_at"].replace("Z", "+00:00")
    )
    assert abs(
        (expires_at - (datetime.now(UTC) + timedelta(days=14))).total_seconds()
    ) < 120

    stored = (
        await db_session.execute(
            select(ReportVerification).where(
                ReportVerification.report_id == uuid.UUID(report_id)
            )
        )
    ).scalars().all()
    assert len(stored) == 2
    assert sum(1 for row in stored if row.verifier_latitude is not None) == 1
    located = next(row for row in stored if row.verifier_latitude is not None)
    assert float(located.verifier_latitude) == pytest.approx(28.6138)
    assert float(located.verifier_longitude) == pytest.approx(77.2091)


async def test_self_verification_and_invalid_payloads_rejected(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    _, _ = await register_user(api_client, "Owner")
    category = await make_category(db_session)
    report = await create_report(api_client, category.id)
    report_id = report["id"]
    no_cooldown_for_owner = get_settings()
    _ = no_cooldown_for_owner

    self_verify = await verify(api_client, report_id, "confirmed")
    assert self_verify.status_code == 403
    assert self_verify.json()["detail"] == "You cannot verify your own report."

    await switch_to_new_user(api_client, "Verifier")
    bad_action = await verify(api_client, report_id, "maybe")
    assert bad_action.status_code == 422
    bad_extra = await api_client.post(
        f"/api/v1/reports/{report_id}/verifications",
        json={"action": "confirmed", "status": "verified"},
        headers=csrf_headers(api_client),
    )
    assert bad_extra.status_code == 422
    half_location = await verify(
        api_client, report_id, "confirmed", latitude=28.6
    )
    assert half_location.status_code == 422
    bad_lat = await verify(
        api_client, report_id, "confirmed", latitude=91.0, longitude=77.2
    )
    assert bad_lat.status_code == 422
    long_comment = await verify(
        api_client, report_id, "confirmed", comment="x" * 1001
    )
    assert long_comment.status_code == 422

    no_csrf = await api_client.post(
        f"/api/v1/reports/{report_id}/verifications",
        json={"action": "confirmed"},
    )
    assert no_csrf.status_code == 403

    clear_session(api_client)
    settings = get_settings()
    api_client.cookies.set(settings.csrf_cookie_name, "guest-token")
    guest = await api_client.post(
        f"/api/v1/reports/{report_id}/verifications",
        json={"action": "confirmed"},
        headers={settings.csrf_header_name: "guest-token"},
    )
    assert guest.status_code == 401

    count = (
        await db_session.execute(
            select(func.count())
            .select_from(ReportVerification)
            .where(ReportVerification.report_id == uuid.UUID(report_id))
        )
    ).scalar_one()
    assert count == 0


async def test_duplicate_verification_and_cooldown(
    api_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    no_cooldown(monkeypatch)
    _, owner_cookies = await register_user(api_client, "Owner")
    category = await make_category(db_session)
    first_report = await create_report(api_client, category.id)
    second_report = await create_report(
        api_client, category.id, latitude=26.9, longitude=75.8
    )
    _, verifier_cookies = await switch_to_new_user(api_client, "Verifier")

    created = await verify(api_client, first_report["id"], "confirmed")
    assert created.status_code == 201
    duplicate = await verify(api_client, first_report["id"], "removed")
    assert duplicate.status_code == 409
    assert "already have an active verification" in duplicate.json()["detail"]

    # Changing to a new report is allowed after the cooldown.
    other = await verify(api_client, second_report["id"], "confirmed")
    assert other.status_code == 201

    # Cooldown blocks rapid verification actions.
    use_cookies(api_client, owner_cookies)
    third_report = await create_report(
        api_client, category.id, latitude=20.2, longitude=80.1
    )
    use_cookies(api_client, verifier_cookies)
    monkeypatch.setattr(get_settings(), "verification_cooldown_seconds", 300)
    blocked = await verify(api_client, third_report["id"], "confirmed")
    assert blocked.status_code == 429
    assert "retry-after" in blocked.headers
    assert "cooldown" in blocked.json()["detail"].lower()

    rows = (
        await db_session.execute(
            select(ReportVerification).where(
                ReportVerification.report_id == uuid.UUID(first_report["id"])
            )
        )
    ).scalars().all()
    assert len(rows) == 1


async def test_rejection_conflict_and_rejected_status(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    no_settings_mutation = get_settings()
    _ = no_settings_mutation
    # Cooldown only affects one user; each verifier acts once here.
    _, owner_cookies = await register_user(api_client, "Owner")
    category = await make_category(db_session)
    report = await create_report(api_client, category.id)
    report_id = report["id"]

    # Two confirmations make it verified.
    for name in ("Confirmer One", "Confirmer Two"):
        await switch_to_new_user(api_client, name)
        response = await verify(api_client, report_id, "confirmed")
        assert response.status_code == 201
    await switch_to_new_user(api_client, "Reader")
    current = (await api_client.get(f"/api/v1/reports/{report_id}")).json()
    assert current["verification_status"] == "verified"

    # Two rejection reports conflict with the confirmations -> pending.
    await switch_to_new_user(api_client, "Remover One")
    removed = await verify(api_client, report_id, "removed", comment="Path is clear.")
    assert removed.status_code == 201
    assert removed.json()["verification_status"] == "verified"
    await switch_to_new_user(api_client, "Remover Two")
    conflict = await verify(api_client, report_id, "incorrect")
    assert conflict.status_code == 201
    body = conflict.json()
    assert body["verification_status"] == "pending"
    assert body["trust"]["confirmation_count"] == 2
    assert body["trust"]["rejection_count"] == 2
    assert body["trust"]["removed_count"] == 1
    assert body["trust"]["incorrect_count"] == 1
    assert "Conflicting evidence" in body["trust"]["status_explanation"]["reason"]

    # A third rejection gives rejection a clear majority -> rejected.
    await switch_to_new_user(api_client, "Remover Three")
    rejected = await verify(api_client, report_id, "removed")
    assert rejected.status_code == 201
    rejected_body = rejected.json()
    assert rejected_body["verification_status"] == "rejected"
    assert rejected_body["is_active"] is False
    assert "Rejected" in rejected_body["trust"]["status_explanation"]["headline"]

    # Rejected reports stay rejected after expiry time and are hidden from
    # other users, but the owner can still see the history.
    await db_session.execute(
        update(ObstructionReport)
        .where(ObstructionReport.id == uuid.UUID(report_id))
        .values(expires_at=datetime.now(UTC) - timedelta(days=1))
    )
    await db_session.flush()
    await register_user(api_client, "Another Reader")
    other_view = await api_client.get(f"/api/v1/reports/{report_id}")
    assert other_view.status_code == 404
    use_cookies(api_client, owner_cookies)
    owner_view = await api_client.get(f"/api/v1/reports/{report_id}")
    assert owner_view.status_code == 200
    assert owner_view.json()["verification_status"] == "rejected"
    assert owner_view.json()["is_active"] is False


async def test_expiry_reactivation_and_history_retention(
    api_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    no_cooldown(monkeypatch)
    owner, owner_cookies = await register_user(api_client, "Owner")
    category = await make_category(db_session)
    report = await create_report(api_client, category.id)
    report_id = report["id"]

    await switch_to_new_user(api_client, "Verifier One")
    first = await verify(api_client, report_id, "confirmed")
    assert first.status_code == 201
    await switch_to_new_user(api_client, "Verifier Two")
    second = await verify(api_client, report_id, "confirmed")
    assert second.json()["verification_status"] == "verified"

    # Move the expiry time into the past.
    await db_session.execute(
        update(ObstructionReport)
        .where(ObstructionReport.id == uuid.UUID(report_id))
        .values(expires_at=datetime.now(UTC) - timedelta(days=1))
    )
    await db_session.flush()

    await switch_to_new_user(api_client, "Fresh Verifier")
    hidden = await api_client.get(f"/api/v1/reports/{report_id}")
    assert hidden.status_code == 404

    # Verification without explicit reactivation is refused.
    blocked = await verify(api_client, report_id, "confirmed")
    assert blocked.status_code == 409
    assert "reactivate=true" in blocked.json()["detail"]

    # Only a confirmation can reactivate.
    wrong_action = await verify(
        api_client, report_id, "removed", reactivate=True
    )
    assert wrong_action.status_code == 422

    # Disappear the original verifiers and confirm as a fresh user.
    await switch_to_new_user(api_client, "Second Fresh Verifier")
    reactivated = await verify(
        api_client, report_id, "confirmed", reactivate=True, comment="Seen again."
    )
    assert reactivated.status_code == 201, reactivated.text
    body = reactivated.json()
    assert body["verification_status"] == "pending"
    assert body["trust"]["confirmation_count"] == 1
    assert body["trust"]["active_verification_count"] == 1
    assert body["trust"]["rejection_count"] == 0
    expires_at = datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00"))
    assert expires_at > datetime.now(UTC) + timedelta(days=13)

    history = (await api_client.get(f"/api/v1/reports/{report_id}/verifications")).json()
    assert len(history) == 3
    assert sum(1 for row in history if row["active"]) == 1
    assert sum(1 for row in history if not row["active"]) == 2
    assert all(row["superseded_at"] is not None for row in history if not row["active"])
    assert any(row["comment"] == "Seen again." for row in history)

    # The persisted row count never drops.
    count = (
        await db_session.execute(
            select(func.count())
            .select_from(ReportVerification)
            .where(ReportVerification.report_id == uuid.UUID(report_id))
        )
    ).scalar_one()
    assert count == 3

    # The expiry sweep marks overdue reports as expired.
    await db_session.execute(
        update(ObstructionReport)
        .where(ObstructionReport.id == uuid.UUID(report_id))
        .values(expires_at=datetime.now(UTC) - timedelta(hours=2))
    )
    await db_session.flush()
    expired_count = await verification_service.expire_overdue_reports(db_session)
    assert expired_count >= 1
    stored_status = (
        await db_session.execute(
            select(ObstructionReport.verification_status).where(
                ObstructionReport.id == uuid.UUID(report_id)
            )
        )
    ).scalar_one()
    assert stored_status == "expired"

    use_cookies(api_client, owner_cookies)
    owner_detail = await api_client.get(f"/api/v1/reports/{report_id}")
    assert owner_detail.status_code == 200
    assert owner_detail.json()["verification_status"] == "expired"
    assert owner_detail.json()["trust"]["status_explanation"]["status"] == "expired"
    assert owner["id"] == report["reporter"]["id"]
    assert body["trust"]["viewer"]["is_reporter"] is False


# ---------------------------------------------------------------------------
# Votes
# ---------------------------------------------------------------------------


async def test_vote_create_change_remove_and_counts(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await register_user(api_client, "Owner")
    category = await make_category(db_session)
    report = await create_report(api_client, category.id)
    report_id = report["id"]

    # Owner cannot vote on their own report.
    own_vote = await vote(api_client, report_id, "upvote")
    assert own_vote.status_code == 403
    assert own_vote.json()["detail"] == "You cannot vote on your own report."

    await switch_to_new_user(api_client, "Voter One")
    up = await vote(api_client, report_id, "upvote")
    assert up.status_code == 200
    assert up.json()["upvote_count"] == 1
    assert up.json()["downvote_count"] == 0
    assert up.json()["score"] == 1
    assert up.json()["viewer_vote"] == "upvote"

    # Changing replaces the same row.
    changed = await vote(api_client, report_id, "downvote")
    assert changed.status_code == 200
    assert changed.json()["upvote_count"] == 0
    assert changed.json()["downvote_count"] == 1
    assert changed.json()["score"] == -1
    assert changed.json()["viewer_vote"] == "downvote"
    rows = (
        await db_session.execute(
            select(ReportVote).where(ReportVote.report_id == uuid.UUID(report_id))
        )
    ).scalars().all()
    assert len(rows) == 1

    await switch_to_new_user(api_client, "Voter Two")
    up2 = await vote(api_client, report_id, "upvote")
    assert up2.json()["upvote_count"] == 1
    assert up2.json()["downvote_count"] == 1
    assert up2.json()["score"] == 0

    detail = await api_client.get(f"/api/v1/reports/{report_id}")
    trust = detail.json()["trust"]
    assert trust["upvote_count"] == 1
    assert trust["downvote_count"] == 1
    assert trust["viewer"]["vote"] == "upvote"

    removed = await api_client.delete(
        f"/api/v1/reports/{report_id}/vote",
        headers=csrf_headers(api_client),
    )
    assert removed.status_code == 200
    assert removed.json()["upvote_count"] == 0
    assert removed.json()["viewer_vote"] is None

    # Removing again is idempotent.
    removed_again = await api_client.delete(
        f"/api/v1/reports/{report_id}/vote",
        headers=csrf_headers(api_client),
    )
    assert removed_again.status_code == 200

    # Validation, CSRF and authentication.
    invalid = await api_client.put(
        f"/api/v1/reports/{report_id}/vote",
        json={"vote": "sideways"},
        headers=csrf_headers(api_client),
    )
    assert invalid.status_code == 422
    extra = await api_client.put(
        f"/api/v1/reports/{report_id}/vote",
        json={"vote": "upvote", "count": 99},
        headers=csrf_headers(api_client),
    )
    assert extra.status_code == 422
    no_csrf = await api_client.put(
        f"/api/v1/reports/{report_id}/vote", json={"vote": "upvote"}
    )
    assert no_csrf.status_code == 403

    clear_session(api_client)
    settings = get_settings()
    api_client.cookies.set(settings.csrf_cookie_name, "guest-token")
    guest = await api_client.put(
        f"/api/v1/reports/{report_id}/vote",
        json={"vote": "upvote"},
        headers={settings.csrf_header_name: "guest-token"},
    )
    assert guest.status_code == 401


async def test_vote_rate_limit(
    api_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "vote_rate_limit_requests", 2)
    await register_user(api_client, "Owner")
    category = await make_category(db_session)
    report = await create_report(api_client, category.id)
    await switch_to_new_user(api_client, "Voter")
    assert (await vote(api_client, report["id"], "upvote")).status_code == 200
    assert (await vote(api_client, report["id"], "downvote")).status_code == 200
    blocked = await vote(api_client, report["id"], "upvote")
    assert blocked.status_code == 429
    assert "retry-after" in blocked.headers


# ---------------------------------------------------------------------------
# Duplicate detection
# ---------------------------------------------------------------------------


async def test_duplicate_detection_uses_category_distance_and_time(
    api_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "verification_cooldown_seconds", 0)
    monkeypatch.setattr(get_settings(), "duplicate_max_radius_m", 10000)
    await register_user(api_client, "Reporter")
    category = await make_category(db_session)
    other_category = await make_category(db_session)

    base_lat, base_lon = 28.6139, 77.209
    original = await create_report(api_client, category.id)
    nearby = await create_report(
        api_client, category.id, latitude=28.6141, longitude=77.2092
    )
    far = await create_report(
        api_client, category.id, latitude=28.65, longitude=77.25
    )
    different_category = await create_report(
        api_client, other_category.id, latitude=28.61395, longitude=77.20905
    )
    old = await create_report(
        api_client, category.id, latitude=28.61395, longitude=77.20905
    )
    await db_session.execute(
        update(ObstructionReport)
        .where(ObstructionReport.id == uuid.UUID(old["id"]))
        .values(created_at=datetime.now(UTC) - timedelta(hours=100))
    )
    await db_session.flush()

    response = await api_client.get(
        "/api/v1/reports/duplicates",
        params={
            "category_id": str(category.id),
            "latitude": base_lat,
            "longitude": base_lon,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["radius_m"] == 50
    assert body["time_window_hours"] == 72
    ids = [item["id"] for item in body["items"]]
    assert original["id"] in ids
    assert nearby["id"] in ids
    assert far["id"] not in ids
    assert different_category["id"] not in ids
    assert old["id"] not in ids
    distances = [item["distance_m"] for item in body["items"]]
    assert distances == sorted(distances)
    for item in body["items"]:
        assert item["distance_m"] <= 50
        assert item["age_hours"] >= 0

    # A custom radius keeps the far report separate.
    wider = await api_client.get(
        "/api/v1/reports/duplicates",
        params={
            "category_id": str(category.id),
            "latitude": base_lat,
            "longitude": base_lon,
            "radius_m": 6000,
        },
    )
    assert wider.status_code == 200
    wide_ids = [item["id"] for item in wider.json()["items"]]
    assert far["id"] in wide_ids
    assert different_category["id"] not in wide_ids
    assert old["id"] not in wide_ids

    too_large = await api_client.get(
        "/api/v1/reports/duplicates",
        params={
            "category_id": str(category.id),
            "latitude": base_lat,
            "longitude": base_lon,
            "radius_m": 100000,
        },
    )
    assert too_large.status_code == 422

    # Duplicate check never merges or deletes reports.
    count = (
        await db_session.execute(
            select(func.count())
            .select_from(ObstructionReport)
            .where(ObstructionReport.category_id == category.id)
        )
    ).scalar_one()
    assert count == 4

    # Expired reports are not potential duplicates.
    await db_session.execute(
        update(ObstructionReport)
        .where(ObstructionReport.id == uuid.UUID(nearby["id"]))
        .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
    )
    await db_session.flush()
    after_expiry = await api_client.get(
        "/api/v1/reports/duplicates",
        params={
            "category_id": str(category.id),
            "latitude": base_lat,
            "longitude": base_lon,
        },
    )
    after_ids = [item["id"] for item in after_expiry.json()["items"]]
    assert nearby["id"] not in after_ids
    assert original["id"] in after_ids

    clear_session(api_client)
    unauthenticated = await api_client.get(
        "/api/v1/reports/duplicates",
        params={"category_id": str(category.id), "latitude": 28.6, "longitude": 77.2},
    )
    assert unauthenticated.status_code == 401


# ---------------------------------------------------------------------------
# Credibility, configuration and rate limits
# ---------------------------------------------------------------------------


def test_credibility_formula_caps_and_self_exclusion() -> None:
    now = datetime.now(UTC)
    reporter_id = uuid.uuid4()
    category = ObstructionCategory(name="C")
    report = ObstructionReport(
        reporter_id=reporter_id,
        category_id=uuid.uuid4(),
        description="Test",
        latitude=Decimal("28.6139"),
        longitude=Decimal("77.2090"),
        location=WKTElement("POINT(77.2090 28.6139)", srid=4326),
        severity="high",
        created_at=now,
    )
    report.category = category
    report.reporter = User(
        id=reporter_id,
        full_name="Reporter",
        email="r@example.test",
        password_hash="x",
    )

    # A legacy self-verification and self-vote contribute nothing.
    report.verifications = [
        ReportVerification(
            report_id=uuid.uuid4(),
            verifier_id=reporter_id,
            verification_result="confirmed",
            created_at=now,
        )
    ]
    report.reporter_id = reporter_id
    report.votes = [
        ReportVote(
            report_id=uuid.uuid4(),
            user_id=reporter_id,
            vote_type="confirm",
            created_at=now,
        )
    ]
    report.verifications[0].report_id = report.id or uuid.uuid4()
    report.votes[0].report_id = report.id or uuid.uuid4()
    clean = compute_credibility(report, now=now)
    assert clean.score == 50.0
    assert clean.band == "medium"
    assert "not proof" in clean.disclaimer.lower()
    assert {factor.key for factor in clean.factors} >= {
        "base",
        "confirmations",
        "rejections",
        "votes",
        "consistency",
        "age",
        "duplicates",
    }

    # Caps: 8 confirmations cap at +30, 8 rejections cap at -45,
    # votes cap at +15, duplicates cap at -15.
    verification_rows = []
    for index in range(8):
        verification_rows.append(
            ReportVerification(
                report_id=report.id or uuid.uuid4(),
                verifier_id=uuid.uuid4(),
                verification_result="confirmed",
                created_at=now,
            )
        )
    for index in range(8):
        verification_rows.append(
            ReportVerification(
                report_id=report.id or uuid.uuid4(),
                verifier_id=uuid.uuid4(),
                verification_result="removed",
                created_at=now,
            )
        )
    report.verifications = verification_rows
    report.votes = [
        ReportVote(
            report_id=report.id or uuid.uuid4(),
            user_id=uuid.uuid4(),
            vote_type="confirm",
            created_at=now,
        )
        for _ in range(20)
    ]
    maxed = compute_credibility(report, now=now, duplicate_count=10)
    impacts = {factor.key: factor.impact for factor in maxed.factors}
    assert impacts["base"] == 50.0
    assert impacts["confirmations"] == 30.0
    assert impacts["rejections"] == -45.0
    assert impacts["votes"] == 15.0
    assert impacts["consistency"] == -10.0
    assert impacts["duplicates"] == -15.0
    assert 0.0 <= maxed.score <= 100.0
    # Mixed 8 confirmations / 8 rejections with max positive votes.
    assert maxed.score == pytest.approx(50 + 30 - 45 + 15 - 10 - 15)

    # Old conflicting reports with many downvotes clamp at 0.
    report.verifications = [
        ReportVerification(
            report_id=report.id or uuid.uuid4(),
            verifier_id=uuid.uuid4(),
            verification_result="incorrect",
            created_at=now,
        )
        for _ in range(5)
    ]
    report.votes = [
        ReportVote(
            report_id=report.id or uuid.uuid4(),
            user_id=uuid.uuid4(),
            vote_type="dispute",
            created_at=now,
        )
        for _ in range(20)
    ]
    old = compute_credibility(
        report,
        now=now + timedelta(days=40),
        duplicate_count=10,
    )
    assert old.score == 0.0

    # Recent report with one confirmation scores higher than base.
    report.verifications = [
        ReportVerification(
            report_id=report.id or uuid.uuid4(),
            verifier_id=uuid.uuid4(),
            verification_result="confirmed",
            created_at=now,
        )
    ]
    report.votes = []
    simple = compute_credibility(report, now=now)
    assert simple.score == pytest.approx(50 + 6 + 5)


async def test_configurable_thresholds(
    api_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "verification_min_confirmations", 1)
    monkeypatch.setattr(settings, "verification_min_independent_verifiers", 1)
    monkeypatch.setattr(settings, "verification_min_rejection_confirmations", 1)
    await register_user(api_client, "Owner")
    category = await make_category(db_session)
    report = await create_report(api_client, category.id)
    await switch_to_new_user(api_client, "Solo Verifier")
    response = await verify(api_client, report["id"], "confirmed")
    assert response.status_code == 201
    assert response.json()["verification_status"] == "verified"
    explanation = response.json()["trust"]["status_explanation"]["reason"]
    assert "1 confirmation" in explanation


async def test_verification_rate_limit(
    api_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    no_cooldown(monkeypatch)
    monkeypatch.setattr(get_settings(), "verification_rate_limit_requests", 2)
    await register_user(api_client, "Owner")
    category = await make_category(db_session)
    report = await create_report(api_client, category.id)
    await switch_to_new_user(api_client, "Verifier")
    assert (await verify(api_client, report["id"], "confirmed")).status_code == 201
    assert (await verify(api_client, report["id"], "removed")).status_code == 409
    blocked = await verify(api_client, report["id"], "removed")
    assert blocked.status_code == 429
    assert "retry-after" in blocked.headers


async def test_report_creation_rate_limit(
    api_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "report_rate_limit_requests", 2)
    await register_user(api_client, "Reporter")
    category = await make_category(db_session)
    await create_report(api_client, category.id)
    await create_report(api_client, category.id, latitude=28.7, longitude=77.3)
    blocked = await api_client.post(
        "/api/v1/reports",
        json={
            "category_id": str(category.id),
            "description": "Third report in the window.",
            "latitude": 28.8,
            "longitude": 77.4,
            "severity": "low",
        },
        headers=csrf_headers(api_client),
    )
    assert blocked.status_code == 429


# ---------------------------------------------------------------------------
# Concurrent verification
# ---------------------------------------------------------------------------


async def _cleanup_real_report(
    report_id: uuid.UUID,
    user_ids: list[uuid.UUID],
    category_id: uuid.UUID,
) -> None:
    async with SessionLocal() as session:
        await session.execute(
            text("DELETE FROM report_moderation_actions WHERE report_id = :id"),
            {"id": report_id},
        )
        await session.execute(
            text("DELETE FROM obstruction_reports WHERE id = :id"),
            {"id": report_id},
        )
        await session.execute(
            text("DELETE FROM obstruction_categories WHERE id = :id"),
            {"id": category_id},
        )
        for user_id in user_ids:
            await session.execute(
                text("DELETE FROM users WHERE id = :id"),
                {"id": user_id},
            )
        await session.commit()


async def test_concurrent_verification_requests_are_consistent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    no_cooldown(monkeypatch)
    # Use committed rows in separate sessions so requests really run at the
    # same time against PostgreSQL.
    now = datetime.now(UTC)
    async with SessionLocal() as setup:
        category = ObstructionCategory(
            name=f"Concurrent category {uuid.uuid4().hex[:8]}",
            description="Concurrent test",
        )
        owner = User(
            full_name="Concurrent Owner",
            email=unique_email("conc-owner"),
            password_hash="not-used",
        )
        verifier_one = User(
            full_name="Concurrent One",
            email=unique_email("conc-one"),
            password_hash="not-used",
        )
        verifier_two = User(
            full_name="Concurrent Two",
            email=unique_email("conc-two"),
            password_hash="not-used",
        )
        setup.add_all([category, owner, verifier_one, verifier_two])
        await setup.flush()
        report = ObstructionReport(
            reporter_id=owner.id,
            category_id=category.id,
            description="Concurrent test report near the market.",
            latitude=Decimal("28.613900"),
            longitude=Decimal("77.209000"),
            location=WKTElement("POINT(77.209000 28.613900)", srid=4326),
            severity="high",
            verification_status="pending",
            expires_at=now + timedelta(days=7),
        )
        setup.add(report)
        await setup.commit()
        report_id = report.id
        category_id = category.id
        user_ids = [owner.id, verifier_one.id, verifier_two.id]
        user_one_id, user_two_id = verifier_one.id, verifier_two.id
    payload = VerificationSubmitRequest(action="confirmed")

    async def submit(user_id: uuid.UUID):
        async with SessionLocal() as session:
            user = (
                await session.execute(select(User).where(User.id == user_id))
            ).scalar_one()
            return await verification_service.submit_verification(
                session, report_id, user, payload
            )

    try:
        results = await asyncio.gather(
            submit(user_one_id), submit(user_two_id)
        )
        for loaded, verification in results:
            # Each response reflects a serial point in time; the final row
            # must be consistent with both committed confirmations.
            assert loaded.verification_status in ("pending", "verified")
            assert verification.superseded_at is None

        async with SessionLocal() as session:
            active_count = (
                await session.execute(
                    select(func.count())
                    .select_from(ReportVerification)
                    .where(
                        ReportVerification.report_id == report_id,
                        ReportVerification.superseded_at.is_(None),
                    )
                )
            ).scalar_one()
            stored = (
                await session.execute(
                    select(ObstructionReport.verification_status).where(
                        ObstructionReport.id == report_id
                    )
                )
            ).scalar_one()
        assert active_count == 2
        assert stored == "verified"

        # Concurrent duplicate requests from the same user produce one row.
        sup_verifier = User(
            full_name="Concurrent Duplicate",
            email=unique_email("conc-dup"),
            password_hash="not-used",
        )
        async with SessionLocal() as session:
            session.add(sup_verifier)
            await session.commit()
            dup_user_id = sup_verifier.id
        user_ids.append(dup_user_id)

        # Reactivate so a fresh active row can be submitted by another user.
        async with SessionLocal() as session:
            report_row = (
                await session.execute(
                    select(ObstructionReport).where(ObstructionReport.id == report_id)
                )
            ).scalar_one()
            report_row.verification_status = "pending"
            report_row.expires_at = now + timedelta(days=7)
            await session.execute(
                update(ReportVerification)
                .where(
                    ReportVerification.report_id == report_id,
                    ReportVerification.superseded_at.is_(None),
                )
                .values(superseded_at=now)
            )
            await session.commit()

        async def duplicate_submit():
            async with SessionLocal() as session:
                user = (
                    await session.execute(select(User).where(User.id == dup_user_id))
                ).scalar_one()
                return await verification_service.submit_verification(
                    session, report_id, user, payload
                )

        dup_results = await asyncio.gather(
            duplicate_submit(),
            duplicate_submit(),
            return_exceptions=True,
        )
        successes = [item for item in dup_results if not isinstance(item, Exception)]
        duplicates = [
            item
            for item in dup_results
            if isinstance(item, verification_service.DuplicateVerificationError)
        ]
        assert len(successes) == 1
        assert len(duplicates) == 1
        async with SessionLocal() as session:
            active_for_user = (
                await session.execute(
                    select(func.count())
                    .select_from(ReportVerification)
                    .where(
                        ReportVerification.report_id == report_id,
                        ReportVerification.verifier_id == dup_user_id,
                        ReportVerification.superseded_at.is_(None),
                    )
                )
            ).scalar_one()
        assert active_for_user == 1
    finally:
        await _cleanup_real_report(report_id, user_ids, category_id)


# ---------------------------------------------------------------------------
# Moderation and role authorization
# ---------------------------------------------------------------------------


async def _promote(db_session: AsyncSession, user_id: str, role: str) -> None:
    user = await db_session.get(User, uuid.UUID(user_id))
    assert user is not None
    user.role = role
    await db_session.commit()


async def test_admin_endpoints_are_restricted_and_audited(
    api_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner, owner_cookies = await register_user(api_client, "Owner")
    category = await make_category(db_session)
    report = await create_report(api_client, category.id)
    report_id = report["id"]

    # New accounts get the ordinary user role by default.
    stored_role = (
        await db_session.execute(
            select(User.role).where(User.id == uuid.UUID(owner["id"]))
        )
    ).scalar_one()
    assert stored_role == "user"

    # Ordinary users get 403 on every admin endpoint.
    checks = [
        await api_client.get("/api/v1/admin/reports"),
        await api_client.get(f"/api/v1/admin/reports/{report_id}"),
        await api_client.get("/api/v1/admin/voting-patterns"),
        await api_client.post(
            f"/api/v1/admin/reports/{report_id}/flag",
            json={"reason": "Not allowed."},
            headers=csrf_headers(api_client),
        ),
        await api_client.post(
            f"/api/v1/admin/reports/{report_id}/resolve",
            json={"resolution": "verified", "note": "Not allowed."},
            headers=csrf_headers(api_client),
        ),
    ]
    for response in checks:
        assert response.status_code == 403
        assert response.json()["detail"] == "Moderator access required."

    # Guests are unauthenticated.
    clear_session(api_client)
    settings = get_settings()
    api_client.cookies.set(settings.csrf_cookie_name, "guest-token")
    guest = await api_client.get("/api/v1/admin/reports")
    assert guest.status_code == 401

    # Promote the owner through the local database and use moderator access.
    await _promote(db_session, owner["id"], UserRole.MODERATOR.value)
    use_cookies(api_client, owner_cookies)
    await switch_to_new_user(api_client, "Remover One")
    removed = await verify(api_client, report_id, "removed")
    assert removed.status_code == 201
    await switch_to_new_user(api_client, "Voter One")
    down = await vote(api_client, report_id, "downvote")
    assert down.status_code == 200

    use_cookies(api_client, owner_cookies)
    suspicious = await api_client.get("/api/v1/admin/reports")
    assert suspicious.status_code == 200
    assert suspicious.json()["total"] >= 1
    summary = suspicious.json()["items"][0]
    assert summary["id"] == report_id
    assert any("Flagged" not in reason for reason in summary["suspicion_reasons"])
    assert summary["rejection_count"] == 1
    assert summary["downvote_count"] == 1

    flag_no_csrf = await api_client.post(
        f"/api/v1/admin/reports/{report_id}/flag",
        json={"reason": "Check location."},
    )
    assert flag_no_csrf.status_code == 403
    flagged = await api_client.post(
        f"/api/v1/admin/reports/{report_id}/flag",
        json={"reason": "Check location and photo."},
        headers=csrf_headers(api_client),
    )
    assert flagged.status_code == 200, flagged.text
    flagged_body = flagged.json()
    assert flagged_body["flagged_for_review"] is True
    assert flagged_body["flag_reason"] == "Check location and photo."
    assert flagged_body["verifications"][0]["action"] == "removed"
    assert flagged_body["votes"][0]["vote"] == "downvote"
    assert flagged_body["moderation_actions"][0]["action"] == "flagged"
    assert flagged_body["moderation_actions"][0]["actor"]["role"] == "moderator"

    duplicate_flag = await api_client.post(
        f"/api/v1/admin/reports/{report_id}/flag",
        json={"reason": "Again."},
        headers=csrf_headers(api_client),
    )
    assert duplicate_flag.status_code == 409

    note = await api_client.post(
        f"/api/v1/admin/reports/{report_id}/note",
        json={"note": "Contacted the reporter."},
        headers=csrf_headers(api_client),
    )
    assert note.status_code == 200
    assert note.json()["moderation_actions"][0]["action"] == "note"

    resolved = await api_client.post(
        f"/api/v1/admin/reports/{report_id}/resolve",
        json={"resolution": "rejected", "note": "Photo shows a clear path."},
        headers=csrf_headers(api_client),
    )
    assert resolved.status_code == 200, resolved.text
    resolved_body = resolved.json()
    assert resolved_body["verification_status"] == "rejected"
    assert resolved_body["flagged_for_review"] is False
    assert resolved_body["moderation_resolution"] == "Photo shows a clear path."
    actions = resolved_body["moderation_actions"]
    assert actions[0]["action"] == "resolved"
    assert actions[0]["previous_status"] == "pending"
    assert actions[0]["new_status"] == "rejected"
    assert actions[0]["note"] == "Photo shows a clear path."
    # History is preserved.
    assert len(resolved_body["verifications"]) == 1
    assert len(resolved_body["votes"]) == 1

    with db_session.no_autoflush:
        audit_count = (
            await db_session.execute(
                select(func.count())
                .select_from(ReportModerationAction)
                .where(ReportModerationAction.report_id == uuid.UUID(report_id))
            )
        ).scalar_one()
    assert audit_count == 3

    patterns = await api_client.get("/api/v1/admin/voting-patterns")
    assert patterns.status_code == 200
    assert patterns.json()["lookback_days"] == 7
    assert "users" in patterns.json() and "reports" in patterns.json()

    # A regular user cannot read admin detail even after being promoted?
    # Demote back to user and confirm access is closed again.
    await _promote(db_session, owner["id"], UserRole.USER.value)
    denied_again = await api_client.get("/api/v1/admin/reports")
    assert denied_again.status_code == 403


async def test_admin_flag_validation_and_unknown_report(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    owner, owner_cookies = await register_user(api_client, "Moderator")
    await _promote(db_session, owner["id"], UserRole.ADMIN.value)
    use_cookies(api_client, owner_cookies)

    missing = await api_client.get(f"/api/v1/admin/reports/{uuid.uuid4()}")
    assert missing.status_code == 404

    category = await make_category(db_session)
    report = await create_report(api_client, category.id)
    short = await api_client.post(
        f"/api/v1/admin/reports/{report['id']}/flag",
        json={"reason": "x"},
        headers=csrf_headers(api_client),
    )
    assert short.status_code == 422
    extra = await api_client.post(
        f"/api/v1/admin/reports/{report['id']}/flag",
        json={"reason": "Valid reason", "admin": True},
        headers=csrf_headers(api_client),
    )
    assert extra.status_code == 422
    bad_resolution = await api_client.post(
        f"/api/v1/admin/reports/{report['id']}/resolve",
        json={"resolution": "deleted", "note": "Not a valid resolution."},
        headers=csrf_headers(api_client),
    )
    assert bad_resolution.status_code == 422


async def test_admin_cli_sets_role_without_default_admin() -> None:
    from app import admin as admin_cli

    email = unique_email("cli")
    async with SessionLocal() as session:
        user = User(
            full_name="CLI User",
            email=email,
            password_hash="not-used",
        )
        session.add(user)
        await session.commit()
        user_id = user.id
        assert user.role == UserRole.USER.value
    try:
        exit_code = await admin_cli._set_role(email, UserRole.MODERATOR.value)
        assert exit_code == 0
        restored = await admin_cli._set_role(email, UserRole.USER.value)
        assert restored == 0
        missing = await admin_cli._set_role(unique_email("missing"), "admin")
        assert missing == 1
        async with SessionLocal() as session:
            role = (
                await session.execute(select(User.role).where(User.id == user_id))
            ).scalar_one()
        assert role == UserRole.USER.value
    finally:
        async with SessionLocal() as session:
            await session.execute(
                text("DELETE FROM users WHERE id = :id"), {"id": user_id}
            )
            await session.commit()
