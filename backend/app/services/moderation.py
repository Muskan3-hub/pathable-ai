"""Administrator and moderator reporting tools with an audit trail."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import (
    ObstructionReport,
    ReportModerationAction,
    ReportVote,
    User,
)
from app.models.enums import ModerationActionType, Severity, VerificationStatus
from app.schemas.trust import (
    AdminReportDetail,
    AdminReportSummary,
    ModerationActionResponse,
    ModerationActorResponse,
    ModerationVoteResponse,
    TrustCategory,
    VerifierResponse,
    VotingPatternReport,
    VotingPatternsResponse,
    VotingPatternUser,
)
from app.services import reports as report_service
from app.services import verification as verification_service
from app.services.duplicates import attach_duplicate_counts
from app.services.trust import (
    build_trust_summary,
    verification_evidence,
    vote_counts,
    vote_to_label,
)


class ReportAlreadyFlaggedError(Exception):
    """The report is already flagged for review."""


async def _lock_report(
    session: AsyncSession,
    report_id: uuid.UUID,
) -> ObstructionReport | None:
    return (
        await session.execute(
            select(ObstructionReport)
            .where(ObstructionReport.id == report_id)
            .with_for_update()
        )
    ).scalar_one_or_none()


def _suspicion_reasons(
    report: ObstructionReport,
    status_value: VerificationStatus,
) -> list[str]:
    settings = get_settings()
    evidence = verification_evidence(report)
    upvotes, downvotes = vote_counts(report)
    reasons: list[str] = []
    if report.flagged_for_review:
        reasons.append("Flagged for manual review")
    if status_value == VerificationStatus.REJECTED:
        reasons.append("Rejected by community evidence")
    elif int(evidence["rejections"]) > 0:
        reasons.append("Removal or incorrect report exists while active")
    if int(evidence["confirmations"]) > 0 and int(evidence["rejections"]) > 0:
        reasons.append("Conflicting verification evidence")
    if downvotes >= 2 and downvotes > upvotes:
        reasons.append("More downvotes than upvotes")
    total_votes = upvotes + downvotes
    if (
        total_votes >= settings.admin_suspicious_vote_count
        and total_votes > 0
        and (downvotes / total_votes) >= settings.admin_vote_dispute_ratio
    ):
        reasons.append("High downvote ratio with many votes")
    return reasons


def _summary(
    report: ObstructionReport,
    now: datetime,
    duplicate_count: int = 0,
) -> AdminReportSummary:
    status_value = report_service.effective_status(report, now)
    trust = build_trust_summary(
        report,
        status_value,
        viewer=None,
        now=now,
        duplicate_count=duplicate_count,
    )
    return AdminReportSummary(
        id=report.id,
        category=TrustCategory.model_validate(report.category),
        description=report.description or "",
        latitude=float(report.latitude),
        longitude=float(report.longitude),
        severity=Severity(report.severity),
        verification_status=status_value,
        is_active=status_value
        in (VerificationStatus.PENDING, VerificationStatus.VERIFIED),
        reporter=VerifierResponse(
            id=report.reporter.id,
            full_name=report.reporter.full_name,
        ),
        confirmation_count=trust.confirmation_count,
        rejection_count=trust.rejection_count,
        upvote_count=trust.upvote_count,
        downvote_count=trust.downvote_count,
        credibility_score=trust.credibility.score,
        flagged_for_review=report.flagged_for_review,
        flag_reason=report.flag_reason,
        flagged_at=report.flagged_at,
        moderation_resolved_at=report.moderation_resolved_at,
        suspicion_reasons=_suspicion_reasons(report, status_value),
        created_at=report.created_at,
        updated_at=report.updated_at,
        expires_at=report.expires_at,
    )


async def _detail(
    session: AsyncSession,
    report_id: uuid.UUID,
) -> AdminReportDetail:
    report = await report_service._load_report(session, report_id)
    if report is None:
        raise report_service.ReportNotFoundError
    now = datetime.now(UTC)
    await attach_duplicate_counts(session, [report], now)
    summary = _summary(
        report,
        now,
        duplicate_count=int(getattr(report, "_duplicate_count", 0) or 0),
    )
    status_value = summary.verification_status
    trust = build_trust_summary(
        report,
        status_value,
        viewer=None,
        now=now,
        duplicate_count=int(getattr(report, "_duplicate_count", 0) or 0),
    )
    actions = sorted(
        report.moderation_actions,
        key=lambda item: (item.created_at, str(item.id)),
        reverse=True,
    )
    votes = sorted(
        report.votes,
        key=lambda item: (item.created_at, str(item.id)),
        reverse=True,
    )
    return AdminReportDetail(
        **summary.model_dump(),
        trust=trust,
        verifications=verification_service.history_response(report.verifications),
        votes=[
            ModerationVoteResponse(
                id=vote.id,
                user=VerifierResponse(
                    id=vote.user.id,
                    full_name=vote.user.full_name,
                ),
                vote=vote_to_label(vote.vote_type) or "downvote",
                created_at=vote.created_at,
                updated_at=vote.updated_at,
            )
            for vote in votes
        ],
        moderation_actions=[
            ModerationActionResponse(
                id=action.id,
                action=action.action,
                note=action.note,
                previous_status=action.previous_status,
                new_status=action.new_status,
                actor=ModerationActorResponse(
                    id=action.actor.id,
                    full_name=action.actor.full_name,
                    role=action.actor.role,
                ),
                created_at=action.created_at,
            )
            for action in actions
        ],
        moderation_resolution=report.moderation_resolution,
    )


async def list_admin_reports(
    session: AsyncSession,
    *,
    filter_name: str = "suspicious",
) -> list[AdminReportSummary]:
    now = datetime.now(UTC)
    result = await session.execute(
        select(ObstructionReport)
        .options(*report_service._report_options())
        .order_by(
            ObstructionReport.flagged_for_review.desc(),
            ObstructionReport.updated_at.desc(),
            ObstructionReport.id.desc(),
        )
        .execution_options(populate_existing=True)
    )
    reports = list(result.scalars().unique().all())
    await attach_duplicate_counts(session, reports, now)
    summaries: list[AdminReportSummary] = []
    for report in reports:
        duplicate_count = int(getattr(report, "_duplicate_count", 0) or 0)
        summary = _summary(report, now, duplicate_count=duplicate_count)
        if filter_name == "flagged" and not summary.flagged_for_review:
            continue
        if filter_name == "disputed" and not (
            summary.verification_status == VerificationStatus.REJECTED
            or (
                summary.confirmation_count > 0
                and summary.rejection_count > 0
            )
        ):
            continue
        if filter_name == "suspicious" and not summary.suspicion_reasons:
            continue
        summaries.append(summary)
    return summaries


async def get_admin_report(
    session: AsyncSession,
    report_id: uuid.UUID,
) -> AdminReportDetail:
    return await _detail(session, report_id)


async def flag_report(
    session: AsyncSession,
    report_id: uuid.UUID,
    actor: User,
    reason: str,
) -> AdminReportDetail:
    report = await _lock_report(session, report_id)
    if report is None:
        raise report_service.ReportNotFoundError
    if report.flagged_for_review:
        raise ReportAlreadyFlaggedError
    now = datetime.now(UTC)
    report.flagged_for_review = True
    report.flag_reason = reason
    report.flagged_at = now
    report.flagged_by_id = actor.id
    report.updated_at = now
    session.add(
        ReportModerationAction(
            report_id=report.id,
            actor_id=actor.id,
            action=ModerationActionType.FLAGGED.value,
            note=reason,
            created_at=now,
        )
    )
    await session.commit()
    return await _detail(session, report_id)


async def add_note(
    session: AsyncSession,
    report_id: uuid.UUID,
    actor: User,
    note: str,
) -> AdminReportDetail:
    report = await _lock_report(session, report_id)
    if report is None:
        raise report_service.ReportNotFoundError
    session.add(
        ReportModerationAction(
            report_id=report.id,
            actor_id=actor.id,
            action=ModerationActionType.NOTE.value,
            note=note,
            created_at=datetime.now(UTC),
        )
    )
    await session.commit()
    return await _detail(session, report_id)


async def resolve_report(
    session: AsyncSession,
    report_id: uuid.UUID,
    actor: User,
    resolution: str,
    note: str,
) -> AdminReportDetail:
    report = await _lock_report(session, report_id)
    if report is None:
        raise report_service.ReportNotFoundError
    settings = get_settings()
    now = datetime.now(UTC)
    previous_status = report_service.effective_status(report, now).value
    report.verification_status = resolution
    if resolution == VerificationStatus.VERIFIED.value:
        report.expires_at = now + timedelta(days=settings.verification_validity_days)
    elif report.expires_at is None or report.expires_at <= now:
        report.expires_at = now + timedelta(days=settings.verification_validity_days)
    report.flagged_for_review = False
    report.flag_reason = None
    report.moderation_resolved_at = now
    report.moderation_resolution = note
    report.updated_at = now
    session.add(
        ReportModerationAction(
            report_id=report.id,
            actor_id=actor.id,
            action=ModerationActionType.RESOLVED.value,
            note=note,
            previous_status=previous_status,
            new_status=resolution,
            created_at=now,
        )
    )
    await session.commit()
    return await _detail(session, report_id)


async def voting_patterns(session: AsyncSession) -> VotingPatternsResponse:
    settings = get_settings()
    now = datetime.now(UTC)
    lookback = now - timedelta(days=settings.admin_voting_lookback_days)
    burst_start = now - timedelta(minutes=settings.admin_vote_burst_window_minutes)

    upvote_expr = func.sum(
        case((ReportVote.vote_type == "confirm", 1), else_=0)
    ).label("upvotes")
    downvote_expr = func.sum(
        case((ReportVote.vote_type == "dispute", 1), else_=0)
    ).label("downvotes")
    total_expr = func.count(ReportVote.id).label("total")
    user_rows = (
        await session.execute(
            select(
                User.id,
                User.full_name,
                total_expr,
                upvote_expr,
                downvote_expr,
            )
            .join(ReportVote, ReportVote.user_id == User.id)
            .where(ReportVote.created_at >= lookback)
            .group_by(User.id, User.full_name)
        )
    ).all()
    users: list[VotingPatternUser] = []
    for user_id, full_name, total, upvotes, downvotes in user_rows:
        total = int(total or 0)
        upvotes = int(upvotes or 0)
        downvotes = int(downvotes or 0)
        ratio = (downvotes / total) if total else 0.0
        reasons: list[str] = []
        if total >= settings.admin_suspicious_vote_count:
            reasons.append(
                f"{total} votes in the last {settings.admin_voting_lookback_days} day(s)"
            )
        if total >= 3 and ratio >= settings.admin_vote_dispute_ratio:
            reasons.append(f"{round(ratio * 100)}% of votes are downvotes")
        if reasons:
            users.append(
                VotingPatternUser(
                    id=user_id,
                    full_name=full_name,
                    vote_count=total,
                    upvote_count=upvotes,
                    downvote_count=downvotes,
                    dispute_ratio=round(ratio, 3),
                    reasons=reasons,
                )
            )
    users.sort(key=lambda item: (-item.vote_count, item.full_name))

    report_rows = (
        await session.execute(
            select(
                ObstructionReport.id,
                ObstructionReport.category_id,
                total_expr,
                upvote_expr,
                downvote_expr,
            )
            .join(ReportVote, ReportVote.report_id == ObstructionReport.id)
            .where(ReportVote.created_at >= burst_start)
            .group_by(ObstructionReport.id, ObstructionReport.category_id)
        )
    ).all()
    reports: list[VotingPatternReport] = []
    for report_id, _category_id, total, upvotes, downvotes in report_rows:
        total = int(total or 0)
        if total < settings.admin_vote_burst_threshold:
            continue
        report = await report_service._load_report(session, report_id)
        if report is None:
            continue
        reports.append(
            VotingPatternReport(
                id=report_id,
                category_name=report.category.name,
                vote_count=total,
                upvote_count=int(upvotes or 0),
                downvote_count=int(downvotes or 0),
                reasons=[
                    f"{total} votes in {settings.admin_vote_burst_window_minutes} minute(s)"
                ],
            )
        )
    reports.sort(key=lambda item: (-item.vote_count, item.category_name))
    return VotingPatternsResponse(
        lookback_days=settings.admin_voting_lookback_days,
        window_minutes=settings.admin_vote_burst_window_minutes,
        users=users,
        reports=reports,
    )
