from enum import StrEnum


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class VerificationStatus(StrEnum):
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"
    EXPIRED = "expired"


class VerificationResult(StrEnum):
    CONFIRMED = "confirmed"
    REMOVED = "removed"
    INCORRECT = "incorrect"
    # Legacy value kept for old rows. Treated as a rejection.
    REJECTED = "rejected"


class VoteType(StrEnum):
    CONFIRM = "confirm"
    DISPUTE = "dispute"


class UserRole(StrEnum):
    USER = "user"
    MODERATOR = "moderator"
    ADMIN = "admin"


class ModerationActionType(StrEnum):
    FLAGGED = "flagged"
    RESOLVED = "resolved"
    NOTE = "note"
