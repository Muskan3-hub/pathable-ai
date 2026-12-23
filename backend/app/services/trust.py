"""Transparent report credibility scoring and trust summaries.

The score is a bounded heuristic in the range 0..100. It is NOT proof that a
report is correct. Every factor is returned so the interface can explain it.

Formula (defaults, all caps are per report):
  base                 +50.0
  confirmations        +6.0 per distinct confirming user, capped at +30.0
  rejection reports    -9.0 per distinct rejecting user, capped at -45.0
  community votes      +2.0 per upvote, -3.0 per downvote, capped at +/-15.0
  consistency          +5.0 when only confirmations exist,
                       -10.0 when confirmations and rejections conflict,
                       -5.0 when only rejections exist
  age                  -1.5 per day after the validity period, capped at -15.0
  duplicate signal     -5.0 per nearby same-category active report, capped at -15.0
  final                clamped to 0..100 and rounded to one decimal

Self-contributions are excluded. Each user has at most one active verification
and one vote, so a single user cannot repeat contributions.
"""
from __future__ import annotations

from datetime import UTC, datetime

from app.core.config import Settings, get_settings
from app.models import ObstructionReport, ReportVerification, User
from app.models.enums import VerificationStatus, VoteType
from app.schemas.trust import (
    CredibilityFactor,
    CredibilityScore,
    StatusExplanation,
    TrustSummary,
    ViewerState,
)

SCORE_MIN = 0.0
SCORE_MAX = 100.0
BASE_SCORE = 50.0
CONFIRMATION_POINTS = 6.0
CONFIRMATION_CAP = 5
REJECTION_POINTS = -9.0
REJECTION_CAP = 5
UPVOTE_POINTS = 2.0
DOWNVOTE_POINTS = -3.0
VOTE_CAP = 15.0
CONSISTENCY_CONFIRM_ONLY = 5.0
CONSISTENCY_MIXED = -10.0
CONSISTENCY_REJECT_ONLY = -5.0
AGE_DAYS_GRACE = 0.0
AGE_PENALTY_PER_DAY = 1.5
AGE_PENALTY_CAP = 15.0
DUPLICATE_PENALTY_PER_REPORT = 5.0
DUPLICATE_PENALTY_CAP = 15.0
DISCLAIMER = (
    "Credibility is a community signal, not proof that a report is correct. "
    "Always check the report, the location and the photo."
)
REJECTION_ACTIONS = {"removed", "incorrect", "rejected"}


def is_active_verification(verification: ReportVerification) -> bool:
    return verification.superseded_at is None


def active_verifications(report: ObstructionReport) -> list[ReportVerification]:
    return [item for item in report.verifications if is_active_verification(item)]


def verification_evidence(report: ObstructionReport) -> dict[str, object]:
    """Count active evidence. Legacy self-verifications are ignored."""
    active = [
        item
        for item in active_verifications(report)
        if item.verifier_id != report.reporter_id
    ]
    confirmed = [item for item in active if item.verification_result == "confirmed"]
    rejected = [item for item in active if item.verification_result in REJECTION_ACTIONS]
    removed = [item for item in active if item.verification_result == "removed"]
    incorrect = [
        item
        for item in active
        if item.verification_result in {"incorrect", "rejected"}
    ]
    confirmer_ids = {item.verifier_id for item in confirmed}
    rejecter_ids = {item.verifier_id for item in rejected}
    return {
        "active": active,
        "confirmations": len(confirmer_ids),
        "rejections": len(rejecter_ids),
        "removed": len({item.verifier_id for item in removed}),
        "incorrect": len({item.verifier_id for item in incorrect}),
        "distinct_confirmers": len(confirmer_ids),
        "distinct_rejecters": len(rejecter_ids),
        "distinct_verifiers": len({item.verifier_id for item in active}),
    }


def vote_counts(report: ObstructionReport) -> tuple[int, int]:
    upvotes = 0
    downvotes = 0
    seen: set = set()
    for vote in report.votes:
        if vote.user_id == report.reporter_id or vote.user_id in seen:
            continue
        seen.add(vote.user_id)
        if vote.vote_type == VoteType.CONFIRM.value:
            upvotes += 1
        else:
            downvotes += 1
    return upvotes, downvotes


def vote_to_label(vote_type: str) -> str | None:
    if vote_type == VoteType.CONFIRM.value:
        return "upvote"
    if vote_type == VoteType.DISPUTE.value:
        return "downvote"
    return None


def compute_credibility(
    report: ObstructionReport,
    *,
    now: datetime | None = None,
    duplicate_count: int = 0,
    settings: Settings | None = None,
) -> CredibilityScore:
    moment = now or datetime.now(UTC)
    config = settings or get_settings()
    evidence = verification_evidence(report)
    confirmations = int(evidence["confirmations"])
    rejections = int(evidence["rejections"])
    upvotes, downvotes = vote_counts(report)

    factors: list[CredibilityFactor] = [
        CredibilityFactor(
            key="base",
            label="Base score",
            impact=BASE_SCORE,
            detail="Every report starts at 50.",
        )
    ]

    confirmation_impact = min(confirmations, CONFIRMATION_CAP) * CONFIRMATION_POINTS
    factors.append(
        CredibilityFactor(
            key="confirmations",
            label="Independent confirmations",
            impact=confirmation_impact,
            detail=(
                f"{confirmations} distinct confirming user(s) × +6, "
                f"capped at +{CONFIRMATION_POINTS * CONFIRMATION_CAP:.0f}."
            ),
        )
    )

    rejection_impact = max(
        -REJECTION_CAP * abs(REJECTION_POINTS),
        min(rejections, REJECTION_CAP) * REJECTION_POINTS,
    )
    factors.append(
        CredibilityFactor(
            key="rejections",
            label="Removal or incorrect reports",
            impact=rejection_impact,
            detail=(
                f"{rejections} distinct rejecting user(s) × −9, "
                f"capped at −{REJECTION_CAP * abs(REJECTION_POINTS):.0f}."
            ),
        )
    )

    raw_vote_impact = upvotes * UPVOTE_POINTS + downvotes * DOWNVOTE_POINTS
    vote_impact = max(-VOTE_CAP, min(VOTE_CAP, raw_vote_impact))
    factors.append(
        CredibilityFactor(
            key="votes",
            label="Community votes",
            impact=round(vote_impact, 1),
            detail=(
                f"{upvotes} upvote(s) × +2 and {downvotes} downvote(s) × −3, "
                f"capped at ±{VOTE_CAP:.0f}."
            ),
        )
    )

    if confirmations > 0 and rejections > 0:
        consistency_impact = CONSISTENCY_MIXED
        consistency_detail = "Confirmations and rejection reports conflict."
    elif confirmations > 0:
        consistency_impact = CONSISTENCY_CONFIRM_ONLY
        consistency_detail = "Confirmations agree and no rejection report exists."
    elif rejections > 0:
        consistency_impact = CONSISTENCY_REJECT_ONLY
        consistency_detail = "Only rejection reports exist."
    else:
        consistency_impact = 0.0
        consistency_detail = "No independent verification evidence yet."
    factors.append(
        CredibilityFactor(
            key="consistency",
            label="Verification consistency",
            impact=consistency_impact,
            detail=consistency_detail,
        )
    )

    age_days = max(0.0, (moment - report.created_at).total_seconds() / 86400.0)
    overdue_days = max(
        AGE_DAYS_GRACE,
        age_days - float(config.verification_validity_days),
    )
    age_impact = -min(
        AGE_PENALTY_CAP,
        overdue_days * AGE_PENALTY_PER_DAY,
    )
    factors.append(
        CredibilityFactor(
            key="age",
            label="Report age",
            impact=round(age_impact, 1),
            detail=(
                f"{age_days:.1f} day(s) old; −1.5 per day after the "
                f"{config.verification_validity_days}-day validity period, "
                f"capped at −{AGE_PENALTY_CAP:.0f}."
            ),
        )
    )

    duplicate_impact = -min(
        DUPLICATE_PENALTY_CAP,
        max(0, duplicate_count) * DUPLICATE_PENALTY_PER_REPORT,
    )
    factors.append(
        CredibilityFactor(
            key="duplicates",
            label="Nearby duplicate signal",
            impact=duplicate_impact,
            detail=(
                f"{max(0, duplicate_count)} nearby same-category active report(s) "
                f"within {config.duplicate_radius_m} m and "
                f"{config.duplicate_time_window_hours} h; "
                f"−5 each, capped at −{DUPLICATE_PENALTY_CAP:.0f}."
            ),
        )
    )

    total = BASE_SCORE + sum(factor.impact for factor in factors[1:])
    score = round(max(SCORE_MIN, min(SCORE_MAX, total)), 1)
    if score >= 75:
        band = "high"
    elif score >= 50:
        band = "medium"
    else:
        band = "low"
    return CredibilityScore(
        score=score,
        band=band,
        factors=factors,
        disclaimer=DISCLAIMER,
    )


def explain_status(
    report: ObstructionReport,
    status_value: VerificationStatus,
    *,
    now: datetime | None = None,
    settings: Settings | None = None,
) -> StatusExplanation:
    moment = now or datetime.now(UTC)
    config = settings or get_settings()
    evidence = verification_evidence(report)
    confirmations = int(evidence["confirmations"])
    rejections = int(evidence["rejections"])
    distinct_verifiers = int(evidence["distinct_verifiers"])

    if status_value == VerificationStatus.VERIFIED:
        return StatusExplanation(
            status=status_value,
            headline="Verified by the community",
            reason=(
                f"{confirmations} independent confirmation(s) from "
                f"{distinct_verifiers} different user(s). The rule needs "
                f"{config.verification_min_confirmations} confirmation(s) from "
                f"{config.verification_min_independent_verifiers} different users, "
                f"with fewer than {config.verification_min_rejection_confirmations} "
                "rejection report(s)."
            ),
        )
    if status_value == VerificationStatus.REJECTED:
        return StatusExplanation(
            status=status_value,
            headline="Rejected by the community",
            reason=(
                f"{rejections} independent user(s) reported the obstruction as "
                "removed or incorrect. The rule needs "
                f"{config.verification_min_rejection_confirmations} rejection "
                f"report(s) from "
                f"{config.verification_min_independent_verifiers} different users "
                "and more rejection reports than confirmations."
            ),
        )
    if status_value == VerificationStatus.EXPIRED:
        expiry = (
            report.expires_at.isoformat() if report.expires_at is not None else "unknown"
        )
        return StatusExplanation(
            status=status_value,
            headline="Expired until re-confirmed",
            reason=(
                f"This report passed its validity time ({expiry}). It is hidden from "
                "other users. A new confirmation with reactivation is needed to make "
                "it active again. Old verification records are kept as history."
            ),
        )

    if confirmations > 0 and rejections > 0:
        reason = (
            f"Conflicting evidence: {confirmations} confirmation(s) and "
            f"{rejections} rejection report(s). The report stays pending until one "
            f"side reaches {config.verification_min_confirmations} from "
            f"{config.verification_min_independent_verifiers} different users and "
            "clearly outweighs the other side."
        )
    elif confirmations > 0:
        confirmers = int(evidence["distinct_confirmers"])
        need_count = max(
            0, config.verification_min_confirmations - confirmations
        )
        need_users = max(
            0, config.verification_min_independent_verifiers - confirmers
        )
        reason = (
            f"{confirmations} independent confirmation(s) so far. It needs "
            f"{need_count} more confirmation(s) and {need_users} more different "
            f"verifier(s). Rejection reports must stay below "
            f"{config.verification_min_rejection_confirmations}."
        )
    else:
        reason = (
            "No independent confirmations yet. It needs "
            f"{config.verification_min_confirmations} confirmation(s) from "
            f"{config.verification_min_independent_verifiers} different users, "
            f"with fewer than {config.verification_min_rejection_confirmations} "
            "rejection report(s)."
        )
    return StatusExplanation(
        status=status_value,
        headline="Pending community verification",
        reason=reason,
    )


def build_viewer_state(
    report: ObstructionReport,
    viewer: User | None,
) -> ViewerState | None:
    if viewer is None:
        return None
    active = next(
        (
            item
            for item in active_verifications(report)
            if item.verifier_id == viewer.id
        ),
        None,
    )
    vote = next(
        (item for item in report.votes if item.user_id == viewer.id),
        None,
    )
    return ViewerState(
        has_active_verification=active is not None,
        verification_action=(
            active.verification_result if active is not None else None
        ),
        vote=vote_to_label(vote.vote_type) if vote is not None else None,  # type: ignore[arg-type]
        is_reporter=viewer.id == report.reporter_id,
    )


def build_trust_summary(
    report: ObstructionReport,
    status_value: VerificationStatus,
    *,
    viewer: User | None,
    now: datetime | None = None,
    duplicate_count: int = 0,
    settings: Settings | None = None,
) -> TrustSummary:
    moment = now or datetime.now(UTC)
    config = settings or get_settings()
    evidence = verification_evidence(report)
    upvotes, downvotes = vote_counts(report)
    return TrustSummary(
        confirmation_count=int(evidence["confirmations"]),
        rejection_count=int(evidence["rejections"]),
        removed_count=int(evidence["removed"]),
        incorrect_count=int(evidence["incorrect"]),
        active_verification_count=len(
            [
                item
                for item in active_verifications(report)
                if item.verifier_id != report.reporter_id
            ]
        ),
        distinct_verifiers=int(evidence["distinct_verifiers"]),
        upvote_count=upvotes,
        downvote_count=downvotes,
        credibility=compute_credibility(
            report,
            now=moment,
            duplicate_count=duplicate_count,
            settings=config,
        ),
        status_explanation=explain_status(
            report,
            status_value,
            now=moment,
            settings=config,
        ),
        viewer=build_viewer_state(report, viewer),
    )
