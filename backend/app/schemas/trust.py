from __future__ import annotations

import math
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import Severity, VerificationStatus

VerificationAction = Literal["confirmed", "removed", "incorrect"]


class VerificationSubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: VerificationAction
    comment: str | None = Field(default=None, max_length=1000)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    reactivate: bool = False

    @field_validator("comment")
    @classmethod
    def clean_comment(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        if len(cleaned) > 1000:
            raise ValueError("Comment must be 1000 characters or fewer.")
        return cleaned or None

    @field_validator("latitude", "longitude")
    @classmethod
    def finite_coordinate(cls, value: float | None) -> float | None:
        if value is not None and not math.isfinite(value):
            raise ValueError("Coordinates must be finite numbers.")
        return value

    @model_validator(mode="after")
    def require_both_coordinates(self) -> "VerificationSubmitRequest":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Provide latitude and longitude together.")
        return self


class VerifierResponse(BaseModel):
    id: uuid.UUID
    full_name: str


class VerificationHistoryItem(BaseModel):
    id: uuid.UUID
    verifier: VerifierResponse
    action: str
    comment: str | None
    latitude: float | None
    longitude: float | None
    active: bool
    created_at: datetime
    superseded_at: datetime | None


class CredibilityFactor(BaseModel):
    key: str
    label: str
    impact: float
    detail: str


class CredibilityScore(BaseModel):
    score: float
    band: Literal["low", "medium", "high"]
    factors: list[CredibilityFactor]
    disclaimer: str


class ViewerState(BaseModel):
    has_active_verification: bool
    verification_action: str | None
    vote: Literal["upvote", "downvote"] | None
    is_reporter: bool


class StatusExplanation(BaseModel):
    status: VerificationStatus
    headline: str
    reason: str


class TrustSummary(BaseModel):
    confirmation_count: int
    rejection_count: int
    removed_count: int
    incorrect_count: int
    active_verification_count: int
    distinct_verifiers: int
    upvote_count: int
    downvote_count: int
    credibility: CredibilityScore
    status_explanation: StatusExplanation
    viewer: ViewerState | None = None


class TrustCategory(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None


class ReportAge(BaseModel):
    created_at: datetime
    age_hours: float
    age_days: float


class VoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vote: Literal["upvote", "downvote"]


class VoteSummary(BaseModel):
    report_id: uuid.UUID
    upvote_count: int
    downvote_count: int
    score: int
    viewer_vote: Literal["upvote", "downvote"] | None


class DuplicateReportItem(BaseModel):
    id: uuid.UUID
    category: TrustCategory
    description: str
    latitude: float
    longitude: float
    severity: Severity
    verification_status: VerificationStatus
    created_at: datetime
    expires_at: datetime | None
    distance_m: float
    age_hours: float


class DuplicateReportListResponse(BaseModel):
    category_id: uuid.UUID
    latitude: float
    longitude: float
    radius_m: int
    time_window_hours: int
    items: list[DuplicateReportItem]


# --- Moderation (admin/moderator only) ---


class ModerationFlagRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=1000)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) < 3:
            raise ValueError("Reason must be at least 3 characters.")
        return cleaned


class ModerationResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resolution: Literal["pending", "verified", "rejected"]
    note: str = Field(min_length=3, max_length=1000)

    @field_validator("note")
    @classmethod
    def clean_note(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) < 3:
            raise ValueError("Note must be at least 3 characters.")
        return cleaned


class ModerationNoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str = Field(min_length=3, max_length=1000)

    @field_validator("note")
    @classmethod
    def clean_note(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) < 3:
            raise ValueError("Note must be at least 3 characters.")
        return cleaned


class ModerationActorResponse(BaseModel):
    id: uuid.UUID
    full_name: str
    role: str


class ModerationActionResponse(BaseModel):
    id: uuid.UUID
    action: str
    note: str | None
    previous_status: str | None
    new_status: str | None
    actor: ModerationActorResponse
    created_at: datetime


class ModerationVoteResponse(BaseModel):
    id: uuid.UUID
    user: VerifierResponse
    vote: Literal["upvote", "downvote"]
    created_at: datetime
    updated_at: datetime


class AdminReportSummary(BaseModel):
    id: uuid.UUID
    category: TrustCategory
    description: str
    latitude: float
    longitude: float
    severity: Severity
    verification_status: VerificationStatus
    is_active: bool
    reporter: VerifierResponse
    confirmation_count: int
    rejection_count: int
    upvote_count: int
    downvote_count: int
    credibility_score: float
    flagged_for_review: bool
    flag_reason: str | None
    flagged_at: datetime | None
    moderation_resolved_at: datetime | None
    suspicion_reasons: list[str]
    created_at: datetime
    updated_at: datetime
    expires_at: datetime | None


class AdminReportDetail(AdminReportSummary):
    trust: TrustSummary
    verifications: list[VerificationHistoryItem]
    votes: list[ModerationVoteResponse]
    moderation_actions: list[ModerationActionResponse]
    moderation_resolution: str | None


class AdminReportListResponse(BaseModel):
    items: list[AdminReportSummary]
    total: int


class VotingPatternUser(BaseModel):
    id: uuid.UUID
    full_name: str
    vote_count: int
    upvote_count: int
    downvote_count: int
    dispute_ratio: float
    reasons: list[str]


class VotingPatternReport(BaseModel):
    id: uuid.UUID
    category_name: str
    vote_count: int
    upvote_count: int
    downvote_count: int
    reasons: list[str]


class VotingPatternsResponse(BaseModel):
    lookback_days: int
    window_minutes: int
    users: list[VotingPatternUser]
    reports: list[VotingPatternReport]
