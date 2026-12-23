"""Community verification evidence, status engine and expiry lifecycle."""
from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.models import ObstructionReport, ReportVerification, User
from app.models.enums import VerificationStatus
from app.schemas.trust import (
    VerificationHistoryItem,
    VerificationSubmitRequest,
    VerifierResponse,
)
from app.services import reports as report_service

COORDINATE_PLACES = Decimal("0.000001")


class SelfVerificationError(Exception):
    """A user tried to verify their own report."""


class DuplicateVerificationError(Exception):
    """The user already has an active verification for this report."""


class ReactivationRequiredError(Exception):
    """A confirmation with reactivate=true is needed for this report."""


class ReactivationActionError(Exception):
    """Only a confirmation can reactivate an expired or rejected report."""


class VerificationCooldownError(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__("Verification cooldown is active.")
        self.retry_after = retry_after


@dataclass(frozen=True)
class Evidence:
    confirmations: int
    rejections: int
    distinct_confirmers: int
    distinct_rejecters: int
    distinct_verifiers: int

    @property
    def total(self) -> int:
        return self.confirmations + self.rejections


def _quantize(value: float) -> Decimal:
    return Decimal(str(value)).quantize(COORDINATE_PLACES)


async def load_evidence(
    session: AsyncSession,
    report_id: uuid.UUID,
    reporter_id: uuid.UUID,
) -> Evidence:
    result = await session.execute(
        select(ReportVerification).where(
            ReportVerification.report_id == report_id,
            ReportVerification.superseded_at.is_(None),
        )
    )
    rows = [
        row
        for row in result.scalars().all()
        if row.verifier_id != reporter_id
    ]
    confirmers = {
        row.verifier_id
        for row in rows
        if row.verification_result == "confirmed"
    }
    rejecters = {
        row.verifier_id
        for row in rows
        if row.verification_result in {"removed", "incorrect", "rejected"}
    }
    return Evidence(
        confirmations=len(confirmers),
        rejections=len(rejecters),
        distinct_confirmers=len(confirmers),
        distinct_rejecters=len(rejecters),
        distinct_verifiers=len({row.verifier_id for row in rows}),
    )


def determine_status(
    evidence: Evidence,
    settings: Settings,
    *,
    previous_status: VerificationStatus | None = None,
) -> VerificationStatus:
    """Pure status rule from active evidence and configuration."""
    min_confirmations = settings.verification_min_confirmations
    min_rejections = settings.verification_min_rejection_confirmations
    min_verifiers = settings.verification_min_independent_verifiers

    if (
        evidence.confirmations >= min_confirmations
        and evidence.distinct_confirmers >= min_verifiers
        and evidence.rejections < min_rejections
    ):
        return VerificationStatus.VERIFIED

    if (
        evidence.rejections >= min_rejections
        and evidence.distinct_rejecters >= min_verifiers
        and evidence.rejections > evidence.confirmations
    ):
        return VerificationStatus.REJECTED

    if (
        previous_status == VerificationStatus.REJECTED
        and evidence.rejections >= min_rejections
        and evidence.distinct_rejecters >= min_verifiers
        and evidence.rejections >= evidence.confirmations
    ):
        return VerificationStatus.REJECTED
    return VerificationStatus.PENDING


def status_from_evidence(
    report: ObstructionReport,
    now: datetime | None = None,
) -> Evidence:
    """Pure helper for tests and sync responses (ignores superseded rows)."""
    moment = now or datetime.now(UTC)
    all_active = [
        item
        for item in report.verifications
        if item.superseded_at is None and item.verifier_id != report.reporter_id
    ]
    confirmers = {
        item.verifier_id
        for item in all_active
        if item.verification_result == "confirmed"
    }
    rejecters = {
        item.verifier_id
        for item in all_active
        if item.verification_result in {"removed", "incorrect", "rejected"}
    }
    return Evidence(
        confirmations=len(confirmers),
        rejections=len(rejecters),
        distinct_confirmers=len(confirmers),
        distinct_rejecters=len(rejecters),
        distinct_verifiers=len({item.verifier_id for item in all_active}),
    )


async def submit_verification(
    session: AsyncSession,
    report_id: uuid.UUID,
    user: User,
    payload: VerificationSubmitRequest,
) -> tuple[ObstructionReport, ReportVerification]:
    settings = get_settings()
    now = datetime.now(UTC)

    # Serialise verification and status changes for this report.
    locked = (
        await session.execute(
            select(ObstructionReport)
            .where(ObstructionReport.id == report_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if locked is None:
        raise report_service.ReportNotFoundError
    if locked.reporter_id == user.id:
        raise SelfVerificationError

    current_status = report_service.effective_status(locked, now)
    reactivating = False
    if current_status in (VerificationStatus.EXPIRED, VerificationStatus.REJECTED):
        if not payload.reactivate:
            raise ReactivationRequiredError
        if payload.action != "confirmed":
            raise ReactivationActionError
        reactivating = True

    if not reactivating:
        existing = (
            await session.execute(
                select(ReportVerification.id).where(
                    ReportVerification.report_id == report_id,
                    ReportVerification.verifier_id == user.id,
                    ReportVerification.superseded_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise DuplicateVerificationError

    cooldown = settings.verification_cooldown_seconds
    if cooldown > 0:
        last_at = (
            await session.execute(
                select(func.max(ReportVerification.created_at)).where(
                    ReportVerification.verifier_id == user.id
                )
            )
        ).scalar_one()
        if last_at is not None:
            elapsed = (now - last_at).total_seconds()
            if elapsed < cooldown:
                raise VerificationCooldownError(
                    retry_after=max(1, math.ceil(cooldown - elapsed))
                )

    if reactivating:
        # Keep old rows as history but remove them from active evidence.
        await session.execute(
            update(ReportVerification)
            .where(
                ReportVerification.report_id == report_id,
                ReportVerification.superseded_at.is_(None),
            )
            .values(superseded_at=now)
        )

    verification = ReportVerification(
        report_id=report_id,
        verifier_id=user.id,
        verification_result=payload.action,
        comments=payload.comment,
        verifier_latitude=(
            _quantize(payload.latitude) if payload.latitude is not None else None
        ),
        verifier_longitude=(
            _quantize(payload.longitude) if payload.longitude is not None else None
        ),
        created_at=now,
    )
    session.add(verification)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise DuplicateVerificationError from exc

    evidence = await load_evidence(session, report_id, locked.reporter_id)
    if reactivating:
        previous_for_rule = None
        locked.verification_status = VerificationStatus.PENDING.value
        locked.expires_at = now + timedelta(days=settings.verification_validity_days)
    else:
        previous_for_rule = current_status

    next_status = determine_status(
        evidence,
        settings,
        previous_status=previous_for_rule,
    )
    if next_status == VerificationStatus.VERIFIED and current_status != VerificationStatus.VERIFIED:
        # A new verification renews the validity period on transition.
        locked.expires_at = now + timedelta(days=settings.verification_validity_days)
    locked.verification_status = next_status.value
    locked.updated_at = now

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise DuplicateVerificationError from exc

    loaded = await report_service._load_report(session, report_id)
    assert loaded is not None
    from app.services import notifications as notification_service

    await notification_service.process_report_event(session, loaded, "verification_update")
    return loaded, verification


def history_response(
    verifications: list[ReportVerification],
) -> list[VerificationHistoryItem]:
    rows = sorted(
        verifications,
        key=lambda item: (item.created_at, str(item.id)),
        reverse=True,
    )
    return [
        VerificationHistoryItem(
            id=item.id,
            verifier=VerifierResponse(
                id=item.verifier.id,
                full_name=item.verifier.full_name,
            ),
            action=item.verification_result,
            comment=item.comments,
            latitude=(
                float(item.verifier_latitude)
                if item.verifier_latitude is not None
                else None
            ),
            longitude=(
                float(item.verifier_longitude)
                if item.verifier_longitude is not None
                else None
            ),
            active=item.superseded_at is None,
            created_at=item.created_at,
            superseded_at=item.superseded_at,
        )
        for item in rows
    ]


async def expire_overdue_reports(
    session: AsyncSession,
    now: datetime | None = None,
) -> int:
    """Persist the expired status for reports past their validity time."""
    moment = now or datetime.now(UTC)
    result = await session.execute(
        update(ObstructionReport)
        .where(
            ObstructionReport.verification_status.in_(
                [
                    VerificationStatus.PENDING.value,
                    VerificationStatus.VERIFIED.value,
                ]
            ),
            ObstructionReport.expires_at.is_not(None),
            ObstructionReport.expires_at <= moment,
        )
        .values(
            verification_status=VerificationStatus.EXPIRED.value,
            updated_at=moment,
        )
    )
    await session.commit()
    return int(result.rowcount or 0)
