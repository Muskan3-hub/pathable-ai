import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from geoalchemy2.elements import WKTElement
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    ObstructionCategory,
    ObstructionReport,
    ReportImage,
    ReportVerification,
    ReportVote,
    Severity,
    User,
    VerificationResult,
    VerificationStatus,
    VoteType,
)


@asynccontextmanager
async def expect_integrity_error(session: AsyncSession):
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            yield


def make_user(email: str, full_name: str = "Test User") -> User:
    return User(full_name=full_name, email=email, password_hash="not-a-real-hash")


async def seed_report(
    session: AsyncSession,
    suffix: str = "1",
) -> tuple[User, ObstructionCategory, ObstructionReport]:
    reporter = make_user(f"reporter-{suffix}@example.test", "Reporter")
    category = ObstructionCategory(
        name=f"Blocked sidewalk {suffix}",
        description="Objects that block a walking path",
    )
    session.add_all([reporter, category])
    await session.flush()

    report = ObstructionReport(
        reporter_id=reporter.id,
        category_id=category.id,
        description="A parked scooter blocks the curb ramp.",
        latitude=Decimal("52.370216"),
        longitude=Decimal("4.895168"),
        location=WKTElement("POINT(4.895168 52.370216)", srid=4326),
        severity=Severity.HIGH.value,
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )
    session.add(report)
    await session.flush()
    return reporter, category, report


async def test_create_user_with_defaults(db_session: AsyncSession) -> None:
    user = make_user("alice@example.test", "Alice Example")
    db_session.add(user)
    await db_session.flush()
    await db_session.refresh(user)

    assert isinstance(user.id, uuid.UUID)
    assert user.full_name == "Alice Example"
    assert user.email == "alice@example.test"
    assert user.password_hash == "not-a-real-hash"
    assert user.is_active is True
    assert user.created_at.tzinfo is not None
    assert user.updated_at.tzinfo is not None


async def test_create_category_with_defaults(db_session: AsyncSession) -> None:
    category = ObstructionCategory(name="Broken curb ramp")
    db_session.add(category)
    await db_session.flush()
    await db_session.refresh(category)

    assert isinstance(category.id, uuid.UUID)
    assert category.name == "Broken curb ramp"
    assert category.description is None
    assert category.is_active is True


async def test_report_graph_and_relationships(db_session: AsyncSession) -> None:
    reporter, category, report = await seed_report(db_session)
    verifier = make_user("verifier@example.test", "Verifier")
    db_session.add(verifier)
    await db_session.flush()

    db_session.add_all(
        [
            ReportImage(report_id=report.id, image_path="reports/scooter-1.jpg"),
            ReportVerification(
                report_id=report.id,
                verifier_id=verifier.id,
                verification_result=VerificationResult.CONFIRMED.value,
                comments="Seen on site.",
            ),
            ReportVote(
                report_id=report.id,
                user_id=verifier.id,
                vote_type=VoteType.CONFIRM.value,
            ),
        ]
    )
    await db_session.flush()

    loaded_report = (
        await db_session.execute(
            select(ObstructionReport)
            .where(ObstructionReport.id == report.id)
            .options(
                selectinload(ObstructionReport.reporter),
                selectinload(ObstructionReport.category),
                selectinload(ObstructionReport.images),
                selectinload(ObstructionReport.verifications),
                selectinload(ObstructionReport.votes),
            )
            .execution_options(populate_existing=True)
        )
    ).scalar_one()

    assert loaded_report.reporter.id == reporter.id
    assert loaded_report.reporter.full_name == "Reporter"
    assert loaded_report.category.id == category.id
    assert loaded_report.category.name == "Blocked sidewalk 1"
    assert loaded_report.severity == Severity.HIGH.value
    assert loaded_report.verification_status == VerificationStatus.PENDING.value
    assert loaded_report.expires_at is not None
    assert loaded_report.created_at.tzinfo is not None
    assert loaded_report.updated_at.tzinfo is not None
    assert [image.image_path for image in loaded_report.images] == [
        "reports/scooter-1.jpg"
    ]
    assert loaded_report.images[0].uploaded_at.tzinfo is not None
    assert len(loaded_report.verifications) == 1
    assert loaded_report.verifications[0].verifier_id == verifier.id
    assert loaded_report.verifications[0].comments == "Seen on site."
    assert loaded_report.verifications[0].created_at.tzinfo is not None
    assert len(loaded_report.votes) == 1
    assert loaded_report.votes[0].user_id == verifier.id
    assert loaded_report.votes[0].vote_type == VoteType.CONFIRM.value
    assert loaded_report.votes[0].created_at.tzinfo is not None

    loaded_verifier = (
        await db_session.execute(
            select(User)
            .where(User.id == verifier.id)
            .options(
                selectinload(User.reports),
                selectinload(User.verifications),
                selectinload(User.votes),
            )
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    assert loaded_verifier.reports == []
    assert loaded_verifier.verifications[0].report_id == report.id
    assert loaded_verifier.votes[0].report_id == report.id

    loaded_category = (
        await db_session.execute(
            select(ObstructionCategory)
            .where(ObstructionCategory.id == category.id)
            .options(selectinload(ObstructionCategory.reports))
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    assert [item.id for item in loaded_category.reports] == [report.id]


async def test_required_fields_are_enforced(db_session: AsyncSession) -> None:
    async with expect_integrity_error(db_session):
        db_session.add(
            User(full_name="No Email", email=None, password_hash="hash")  # type: ignore[arg-type]
        )
        await db_session.flush()

    async with expect_integrity_error(db_session):
        db_session.add(User(full_name=None, email="x@example.test", password_hash="h"))  # type: ignore[arg-type]
        await db_session.flush()

    reporter, category, _ = await seed_report(db_session, suffix="required")

    async with expect_integrity_error(db_session):
        db_session.add(
            ObstructionReport(
                reporter_id=reporter.id,
                category_id=category.id,
                latitude=Decimal("52.37"),
                longitude=Decimal("4.89"),
                location=None,  # type: ignore[arg-type]
                severity=Severity.LOW.value,
            )
        )
        await db_session.flush()

    async with expect_integrity_error(db_session):
        db_session.add(
            ObstructionReport(
                reporter_id=None,  # type: ignore[arg-type]
                category_id=category.id,
                latitude=Decimal("52.37"),
                longitude=Decimal("4.89"),
                location=WKTElement("POINT(4.89 52.37)", srid=4326),
                severity=Severity.LOW.value,
            )
        )
        await db_session.flush()

    async with expect_integrity_error(db_session):
        db_session.add(
            ObstructionReport(
                reporter_id=reporter.id,
                category_id=uuid.uuid4(),
                latitude=Decimal("52.37"),
                longitude=Decimal("4.89"),
                location=WKTElement("POINT(4.89 52.37)", srid=4326),
                severity=Severity.LOW.value,
            )
        )
        await db_session.flush()

    async with expect_integrity_error(db_session):
        db_session.add(ReportImage(report_id=uuid.uuid4(), image_path="a.jpg"))
        await db_session.flush()


async def test_unique_email_and_category_name(db_session: AsyncSession) -> None:
    db_session.add(make_user("same@example.test"))
    await db_session.flush()

    async with expect_integrity_error(db_session):
        db_session.add(make_user("same@example.test"))
        await db_session.flush()

    db_session.add(ObstructionCategory(name="Same category"))
    await db_session.flush()

    async with expect_integrity_error(db_session):
        db_session.add(ObstructionCategory(name="Same category"))
        await db_session.flush()


async def test_email_uniqueness_is_case_insensitive(
    db_session: AsyncSession,
) -> None:
    db_session.add(make_user("Case.User@Example.test"))
    await db_session.flush()

    async with expect_integrity_error(db_session):
        db_session.add(make_user("case.user@example.test"))
        await db_session.flush()


async def test_severity_and_status_are_limited_by_check_constraints(
    db_session: AsyncSession,
) -> None:
    reporter, category, _ = await seed_report(db_session, suffix="checks")

    insert_sql = text(
        """
        INSERT INTO obstruction_reports (
            reporter_id, category_id, latitude, longitude, location,
            severity, verification_status
        )
        VALUES (
            :reporter_id, :category_id, 52.37, 4.89,
            ST_SetSRID(ST_MakePoint(4.89, 52.37), 4326),
            :severity, :verification_status
        )
        """
    )

    async with expect_integrity_error(db_session):
        await db_session.execute(
            insert_sql,
            {
                "reporter_id": reporter.id,
                "category_id": category.id,
                "severity": "extreme",
                "verification_status": "pending",
            },
        )

    async with expect_integrity_error(db_session):
        await db_session.execute(
            insert_sql,
            {
                "reporter_id": reporter.id,
                "category_id": category.id,
                "severity": "low",
                "verification_status": "maybe",
            },
        )


async def test_latitude_and_longitude_range_constraints(
    db_session: AsyncSession,
) -> None:
    reporter, category, _ = await seed_report(db_session, suffix="range")

    async with expect_integrity_error(db_session):
        db_session.add(
            ObstructionReport(
                reporter_id=reporter.id,
                category_id=category.id,
                latitude=Decimal("91.000000"),
                longitude=Decimal("4.895168"),
                location=WKTElement("POINT(4.895168 91)", srid=4326),
                severity=Severity.LOW.value,
            )
        )
        await db_session.flush()

    async with expect_integrity_error(db_session):
        db_session.add(
            ObstructionReport(
                reporter_id=reporter.id,
                category_id=category.id,
                latitude=Decimal("52.370216"),
                longitude=Decimal("-181.000000"),
                location=WKTElement("POINT(-181 52.370216)", srid=4326),
                severity=Severity.LOW.value,
            )
        )
        await db_session.flush()


async def test_vote_and_verification_value_constraints(
    db_session: AsyncSession,
) -> None:
    reporter, category, report = await seed_report(db_session, suffix="values")
    verifier = make_user("value-verifier@example.test")
    db_session.add(verifier)
    await db_session.flush()

    async with expect_integrity_error(db_session):
        await db_session.execute(
            text(
                """
                INSERT INTO report_votes (report_id, user_id, vote_type)
                VALUES (:report_id, :user_id, 'upvote')
                """
            ),
            {"report_id": report.id, "user_id": reporter.id},
        )

    async with expect_integrity_error(db_session):
        await db_session.execute(
            text(
                """
                INSERT INTO report_verifications
                    (report_id, verifier_id, verification_result)
                VALUES (:report_id, :verifier_id, 'maybe')
                """
            ),
            {"report_id": report.id, "verifier_id": verifier.id},
        )


async def test_duplicate_vote_is_rejected(db_session: AsyncSession) -> None:
    reporter, category, report = await seed_report(db_session, suffix="votes")
    verifier = make_user("vote-verifier@example.test")
    db_session.add(verifier)
    await db_session.flush()

    db_session.add(
        ReportVote(
            report_id=report.id,
            user_id=verifier.id,
            vote_type=VoteType.CONFIRM.value,
        )
    )
    await db_session.flush()

    async with expect_integrity_error(db_session):
        db_session.add(
            ReportVote(
                report_id=report.id,
                user_id=verifier.id,
                vote_type=VoteType.DISPUTE.value,
            )
        )
        await db_session.flush()

    # The same user can vote on another report.
    second_report = ObstructionReport(
        reporter_id=reporter.id,
        category_id=category.id,
        latitude=Decimal("52.380000"),
        longitude=Decimal("4.900000"),
        location=WKTElement("POINT(4.9 52.38)", srid=4326),
        severity=Severity.MEDIUM.value,
    )
    db_session.add(second_report)
    await db_session.flush()

    db_session.add_all(
        [
            ReportVote(
                report_id=second_report.id,
                user_id=verifier.id,
                vote_type=VoteType.CONFIRM.value,
            ),
            # Another user can vote on the first report.
            ReportVote(
                report_id=report.id,
                user_id=reporter.id,
                vote_type=VoteType.DISPUTE.value,
            ),
        ]
    )
    await db_session.flush()

    vote_count = (
        await db_session.execute(select(func.count()).select_from(ReportVote))
    ).scalar_one()
    assert vote_count == 3


async def test_duplicate_verification_is_rejected(db_session: AsyncSession) -> None:
    _, _, report = await seed_report(db_session, suffix="verifications")
    verifier = make_user("dup-verifier@example.test")
    db_session.add(verifier)
    await db_session.flush()

    db_session.add(
        ReportVerification(
            report_id=report.id,
            verifier_id=verifier.id,
            verification_result=VerificationResult.CONFIRMED.value,
        )
    )
    await db_session.flush()

    async with expect_integrity_error(db_session):
        db_session.add(
            ReportVerification(
                report_id=report.id,
                verifier_id=verifier.id,
                verification_result=VerificationResult.REJECTED.value,
            )
        )
        await db_session.flush()


async def test_duplicate_vote_allowed_for_different_report_or_user(
    db_session: AsyncSession,
) -> None:
    reporter, category, report = await seed_report(db_session, suffix="dups")
    second_reporter = make_user("second@example.test")
    db_session.add(second_reporter)
    await db_session.flush()

    db_session.add(
        ReportVote(
            report_id=report.id,
            user_id=reporter.id,
            vote_type=VoteType.CONFIRM.value,
        )
    )
    await db_session.flush()

    db_session.add(
        ReportVote(
            report_id=report.id,
            user_id=second_reporter.id,
            vote_type=VoteType.CONFIRM.value,
        )
    )
    await db_session.flush()

    vote_count = (
        await db_session.execute(select(func.count()).select_from(ReportVote))
    ).scalar_one()
    assert vote_count == 2


async def test_spatial_location_storage(db_session: AsyncSession) -> None:
    reporter, category, _ = await seed_report(db_session, suffix="spatial")
    report = ObstructionReport(
        reporter_id=reporter.id,
        category_id=category.id,
        latitude=Decimal("40.748400"),
        longitude=Decimal("-73.985700"),
        location=WKTElement("POINT(-73.9857 40.7484)", srid=4326),
        severity=Severity.CRITICAL.value,
    )
    db_session.add(report)
    await db_session.flush()

    row = (
        await db_session.execute(
            text(
                """
                SELECT
                    ST_AsText(location),
                    ST_SRID(location),
                    ST_X(location),
                    ST_Y(location),
                    GeometryType(location)
                FROM obstruction_reports
                WHERE id = :id
                """
            ),
            {"id": report.id},
        )
    ).one()
    assert row[0] == "POINT(-73.9857 40.7484)"
    assert row[1] == 4326
    assert float(row[2]) == pytest.approx(-73.9857)
    assert float(row[3]) == pytest.approx(40.7484)
    assert row[4] == "POINT"

    # The GiST index supports distance queries for future route planning.
    near_count = (
        await db_session.execute(
            text(
                """
                SELECT count(*)
                FROM obstruction_reports
                WHERE ST_DWithin(
                    location::geography,
                    ST_SetSRID(ST_MakePoint(-73.9855, 40.7480), 4326)::geography,
                    500
                )
                """
            )
        )
    ).scalar_one()
    far_count = (
        await db_session.execute(
            text(
                """
                SELECT count(*)
                FROM obstruction_reports
                WHERE ST_DWithin(
                    location::geography,
                    ST_SetSRID(ST_MakePoint(2.3522, 48.8566), 4326)::geography,
                    500
                )
                """
            )
        )
    ).scalar_one()
    assert near_count == 1
    assert far_count == 0


async def test_wrong_location_srid_is_rejected(db_session: AsyncSession) -> None:
    reporter, category, _ = await seed_report(db_session, suffix="srid")

    with pytest.raises(DBAPIError):
        async with db_session.begin_nested():
            db_session.add(
                ObstructionReport(
                    reporter_id=reporter.id,
                    category_id=category.id,
                    latitude=Decimal("52.370216"),
                    longitude=Decimal("4.895168"),
                    location=WKTElement("POINT(4.895168 52.370216)", srid=3857),
                    severity=Severity.LOW.value,
                )
            )
            await db_session.flush()


async def test_deleting_report_cascades_and_user_delete_is_restricted(
    db_session: AsyncSession,
) -> None:
    reporter, _, report = await seed_report(db_session, suffix="cascade")
    verifier = make_user("cascade-verifier@example.test")
    db_session.add(verifier)
    await db_session.flush()
    db_session.add_all(
        [
            ReportImage(report_id=report.id, image_path="reports/a.jpg"),
            ReportVerification(
                report_id=report.id,
                verifier_id=verifier.id,
                verification_result=VerificationResult.CONFIRMED.value,
            ),
            ReportVote(
                report_id=report.id,
                user_id=verifier.id,
                vote_type=VoteType.CONFIRM.value,
            ),
        ]
    )
    await db_session.flush()

    # A user who reported a report cannot be deleted.
    async with expect_integrity_error(db_session):
        await db_session.execute(
            text("DELETE FROM users WHERE id = :id"),
            {"id": reporter.id},
        )

    await db_session.execute(
        text("DELETE FROM obstruction_reports WHERE id = :id"),
        {"id": report.id},
    )

    for table in ("report_images", "report_verifications", "report_votes"):
        count = (
            await db_session.execute(
                text(f"SELECT count(*) FROM {table} WHERE report_id = :id"),
                {"id": report.id},
            )
        ).scalar_one()
        assert count == 0
