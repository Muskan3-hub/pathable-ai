"""Community votes: one active vote per user per report."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ReportVote, User
from app.models.enums import VoteType
from app.schemas.trust import VoteSummary
from app.services import reports as report_service
from app.services.trust import vote_counts, vote_to_label

VOTE_TO_DB = {
    "upvote": VoteType.CONFIRM.value,
    "downvote": VoteType.DISPUTE.value,
}


class SelfVoteError(Exception):
    """A user tried to vote on their own report."""


class VoteTargetStateError(Exception):
    """Voting is only allowed on active reports."""


async def _summary(
    session: AsyncSession,
    report_id: uuid.UUID,
    viewer_id: uuid.UUID,
) -> VoteSummary:
    report = await report_service._load_report(session, report_id)
    if report is None:
        raise report_service.ReportNotFoundError
    upvotes, downvotes = vote_counts(report)
    own = next((vote for vote in report.votes if vote.user_id == viewer_id), None)
    return VoteSummary(
        report_id=report_id,
        upvote_count=upvotes,
        downvote_count=downvotes,
        score=upvotes - downvotes,
        viewer_vote=vote_to_label(own.vote_type) if own is not None else None,  # type: ignore[arg-type]
    )


async def set_vote(
    session: AsyncSession,
    report_id: uuid.UUID,
    user: User,
    vote: str,
) -> VoteSummary:
    now = datetime.now(UTC)
    report = (
        await session.execute(
            select(report_service.ObstructionReport)
            .where(report_service.ObstructionReport.id == report_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if report is None:
        raise report_service.ReportNotFoundError
    if report.reporter_id == user.id:
        raise SelfVoteError
    if not report_service.is_report_active(report, now):
        raise VoteTargetStateError

    db_vote = VOTE_TO_DB[vote]
    existing = (
        await session.execute(
            select(ReportVote).where(
                ReportVote.report_id == report_id,
                ReportVote.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.vote_type = db_vote
        existing.updated_at = now
    else:
        session.add(
            ReportVote(
                report_id=report_id,
                user_id=user.id,
                vote_type=db_vote,
                created_at=now,
                updated_at=now,
            )
        )
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        # A concurrent request created the vote. Update the existing row.
        existing = (
            await session.execute(
                select(ReportVote).where(
                    ReportVote.report_id == report_id,
                    ReportVote.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            raise
        existing.vote_type = db_vote
        existing.updated_at = now
        await session.commit()
        _ = exc
    return await _summary(session, report_id, user.id)


async def remove_vote(
    session: AsyncSession,
    report_id: uuid.UUID,
    user: User,
) -> VoteSummary:
    report = await report_service._load_report(session, report_id)
    if report is None:
        raise report_service.ReportNotFoundError
    existing = (
        await session.execute(
            select(ReportVote).where(
                ReportVote.report_id == report_id,
                ReportVote.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        await session.delete(existing)
        await session.commit()
    return await _summary(session, report_id, user.id)
