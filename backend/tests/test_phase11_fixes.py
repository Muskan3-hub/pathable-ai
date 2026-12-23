import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from geoalchemy2.elements import WKTElement
from sqlalchemy import select

from app.models import (
    Notification,
    NotificationPreference,
    ObstructionCategory,
    ObstructionReport,
    RoutePlan,
    User,
)
from app.models.enums import VerificationStatus
from app.services import admin_analytics as admin_analytics_service
from app.services import notifications as notification_service
from app.schemas.notification import NotificationPreferenceUpdate


PASSWORD = "Correct-Horse-9"


def unique_email(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}@example.com"


async def make_user(session, prefix: str) -> User:
    user = User(
        full_name="Phase 11 User",
        email=unique_email(prefix),
        password_hash="x",
        role="user",
    )
    session.add(user)
    await session.flush()
    return user


async def make_category(session) -> ObstructionCategory:
    category = ObstructionCategory(name=f"phase11-{uuid.uuid4().hex[:8]}", is_active=True)
    session.add(category)
    await session.flush()
    return category


async def make_report(session, reporter: User, category: ObstructionCategory, severity: str = "low"):
    report = ObstructionReport(
        reporter_id=reporter.id,
        category_id=category.id,
        description="Phase 11 obstruction",
        latitude=Decimal("28.613900"),
        longitude=Decimal("77.209000"),
        location=WKTElement("POINT(77.209 28.6139)", srid=4326),
        severity=severity,
        verification_status=VerificationStatus.PENDING.value,
        expires_at=datetime.now(UTC) + timedelta(days=14),
    )
    session.add(report)
    await session.commit()
    return report


async def make_route(session, user: User) -> RoutePlan:
    route = RoutePlan(
        user_id=user.id,
        origin_latitude=Decimal("28.613900"),
        origin_longitude=Decimal("77.209000"),
        destination_latitude=Decimal("28.620000"),
        destination_longitude=Decimal("77.215000"),
        mobility_profile="general",
    )
    session.add(route)
    await session.commit()
    return route


@pytest.mark.asyncio
async def test_reporter_nearby_preference_enabled_and_disabled(db_session):
    reporter = await make_user(db_session, "reporter")
    other = await make_user(db_session, "other")
    category = await make_category(db_session)

    # Disabled preference must suppress the notification.
    await notification_service.update_preferences(
        db_session,
        reporter.id,
        NotificationPreferenceUpdate(nearby_obstruction_alerts=False),
    )
    report = await make_report(db_session, reporter, category, "low")
    await notification_service.process_report_event(
        db_session, report, "updated", actor_user_id=other.id
    )
    result = await db_session.execute(
        select(Notification).where(Notification.user_id == reporter.id)
    )
    assert result.scalars().all() == []

    # Enabled preference must allow the notification.
    await notification_service.update_preferences(
        db_session,
        reporter.id,
        NotificationPreferenceUpdate(nearby_obstruction_alerts=True),
    )
    report2 = await make_report(db_session, reporter, category, "low")
    await notification_service.process_report_event(
        db_session, report2, "updated", actor_user_id=other.id
    )
    result = await db_session.execute(
        select(Notification).where(
            Notification.user_id == reporter.id,
            Notification.category == "nearby_obstruction",
        )
    )
    assert len(result.scalars().all()) >= 1


@pytest.mark.asyncio
async def test_verification_preference_enabled_and_disabled(db_session):
    reporter = await make_user(db_session, "reporter")
    other = await make_user(db_session, "other")
    category = await make_category(db_session)
    report = await make_report(db_session, reporter, category, "low")
    report.verification_status = VerificationStatus.VERIFIED.value
    await db_session.commit()

    await notification_service.update_preferences(
        db_session,
        reporter.id,
        NotificationPreferenceUpdate(verification_updates=False),
    )
    await notification_service.process_report_event(
        db_session, report, "verification_update", actor_user_id=other.id
    )
    result = await db_session.execute(
        select(Notification).where(
            Notification.user_id == reporter.id,
            Notification.category == "verification_update",
        )
    )
    assert result.scalars().all() == []

    await notification_service.update_preferences(
        db_session,
        reporter.id,
        NotificationPreferenceUpdate(verification_updates=True),
    )
    report2 = await make_report(db_session, reporter, category, "low")
    report2.verification_status = VerificationStatus.VERIFIED.value
    await db_session.commit()
    await notification_service.process_report_event(
        db_session, report2, "verification_update", actor_user_id=other.id
    )
    result = await db_session.execute(
        select(Notification).where(
            Notification.user_id == reporter.id,
            Notification.category == "verification_update",
        )
    )
    assert len(result.scalars().all()) >= 1


@pytest.mark.asyncio
async def test_high_severity_route_preference_disabled(db_session):
    reporter = await make_user(db_session, "reporter")
    route_user = await make_user(db_session, "routeuser")
    other = await make_user(db_session, "other")
    category = await make_category(db_session)
    route = await make_route(db_session, route_user)

    await notification_service.update_preferences(
        db_session,
        route_user.id,
        NotificationPreferenceUpdate(
            route_change_alerts=True, high_severity_alerts=False
        ),
    )
    report = await make_report(db_session, reporter, category, "high")
    await notification_service.process_report_event(
        db_session, report, "verified", actor_user_id=other.id
    )
    result = await db_session.execute(
        select(Notification).where(
            Notification.user_id == route_user.id,
            Notification.category == "route_affected",
        )
    )
    assert result.scalars().all() == []

    await notification_service.update_preferences(
        db_session,
        route_user.id,
        NotificationPreferenceUpdate(high_severity_alerts=True),
    )
    report2 = await make_report(db_session, reporter, category, "high")
    await notification_service.process_report_event(
        db_session, report2, "verified", actor_user_id=other.id
    )
    result = await db_session.execute(
        select(Notification).where(
            Notification.user_id == route_user.id,
            Notification.category == "route_affected",
        )
    )
    assert len(result.scalars().all()) >= 1


@pytest.mark.asyncio
async def test_route_change_and_accessibility_preferences(db_session):
    reporter = await make_user(db_session, "reporter")
    route_user = await make_user(db_session, "routeuser")
    other = await make_user(db_session, "other")
    category = await make_category(db_session)
    await make_route(db_session, route_user)

    await notification_service.update_preferences(
        db_session,
        route_user.id,
        NotificationPreferenceUpdate(route_change_alerts=False),
    )
    report = await make_report(db_session, reporter, category, "low")
    report.verification_status = VerificationStatus.EXPIRED.value
    await db_session.commit()
    await notification_service.process_report_event(
        db_session, report, "expired", actor_user_id=other.id
    )
    result = await db_session.execute(
        select(Notification).where(
            Notification.user_id == route_user.id,
            Notification.category == "accessibility_changed",
        )
    )
    assert result.scalars().all() == []

    await notification_service.update_preferences(
        db_session,
        route_user.id,
        NotificationPreferenceUpdate(route_change_alerts=True),
    )
    report2 = await make_report(db_session, reporter, category, "low")
    report2.verification_status = VerificationStatus.REJECTED.value
    await db_session.commit()
    await notification_service.process_report_event(
        db_session, report2, "resolved", actor_user_id=other.id
    )
    result = await db_session.execute(
        select(Notification).where(
            Notification.user_id == route_user.id,
            Notification.category == "accessibility_changed",
        )
    )
    assert len(result.scalars().all()) >= 1


@pytest.mark.asyncio
async def test_expiry_processing_without_name_error(db_session):
    reporter = await make_user(db_session, "reporter")
    category = await make_category(db_session)
    report = ObstructionReport(
        reporter_id=reporter.id,
        category_id=category.id,
        description="Expired obstruction",
        latitude=Decimal("28.613900"),
        longitude=Decimal("77.209000"),
        location=WKTElement("POINT(77.209 28.6139)", srid=4326),
        severity="low",
        verification_status=VerificationStatus.PENDING.value,
        expires_at=datetime.now(UTC) - timedelta(days=1),
    )
    db_session.add(report)
    await db_session.commit()

    count = await notification_service.process_expired_reports(db_session)
    assert count == 1

    result = await db_session.execute(
        select(Notification).where(Notification.user_id == reporter.id)
    )
    notifications = result.scalars().all()
    assert len(notifications) >= 1
    assert any(n.category == "report_expired" for n in notifications)


@pytest.mark.asyncio
async def test_notification_deduplication(db_session):
    user = await make_user(db_session, "dedup")
    first = await notification_service.create_notification(
        db_session,
        user_id=user.id,
        category="nearby_obstruction",
        title="Duplicate test",
        description="First",
        event_key="phase11-dedup-key",
    )
    second = await notification_service.create_notification(
        db_session,
        user_id=user.id,
        category="nearby_obstruction",
        title="Duplicate test",
        description="Second",
        event_key="phase11-dedup-key",
    )
    assert first is not None
    assert second is None

    result = await db_session.execute(
        select(Notification).where(
            Notification.user_id == user.id,
            Notification.event_key == "phase11-dedup-key",
        )
    )
    assert len(result.scalars().all()) == 1


@pytest.mark.asyncio
async def test_admin_user_listing_counts(db_session):
    user = await make_user(db_session, "admincount")
    from app.models import ObstructionReport

    report = ObstructionReport(
        reporter_id=user.id,
        category_id=(await make_category(db_session)).id,
        description="Count report",
        latitude=Decimal("28.613900"),
        longitude=Decimal("77.209000"),
        location=WKTElement("POINT(77.209 28.6139)", srid=4326),
        severity="low",
        verification_status=VerificationStatus.PENDING.value,
        expires_at=datetime.now(UTC) + timedelta(days=14),
    )
    db_session.add(report)
    await db_session.commit()

    rows, total = await admin_analytics_service.list_users_with_counts(
        db_session, q="admincount", role=None, is_active=None, offset=0, limit=10
    )
    assert total >= 1
    matching = [row for row in rows if row["email"] == user.email]
    assert len(matching) == 1
    assert matching[0]["report_count"] == 1
    assert matching[0]["verification_count"] == 0
