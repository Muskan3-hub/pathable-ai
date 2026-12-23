"""Phase 6 community verification, trust and moderation foundations.

Revision ID: 0005_phase6_verification_trust
Revises: 0004_phase4_ai_detection
Create Date: 2026-12-22

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_phase6_verification_trust"
down_revision: str | None = "0004_phase4_ai_detection"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # --- User roles. Existing users get the least-privilege role. ---
    op.add_column(
        "users",
        sa.Column(
            "role",
            sa.String(length=16),
            server_default="user",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_users_role_valid"),
        "users",
        "role IN ('user', 'moderator', 'admin')",
    )

    # --- Moderation flags on reports. ---
    op.add_column(
        "obstruction_reports",
        sa.Column(
            "flagged_for_review",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    op.add_column(
        "obstruction_reports", sa.Column("flag_reason", sa.Text(), nullable=True)
    )
    op.add_column(
        "obstruction_reports",
        sa.Column("flagged_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "obstruction_reports",
        sa.Column("flagged_by_id", sa.UUID(), nullable=True),
    )
    op.add_column(
        "obstruction_reports",
        sa.Column("moderation_resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "obstruction_reports",
        sa.Column("moderation_resolution", sa.Text(), nullable=True),
    )
    op.create_foreign_key(
        op.f("fk_obstruction_reports_flagged_by_id_users"),
        "obstruction_reports",
        "users",
        ["flagged_by_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_obstruction_reports_flagged_for_review",
        "obstruction_reports",
        ["flagged_for_review"],
    )

    # --- Verification evidence: action kinds, optional location, history. ---
    op.drop_constraint(
        op.f("uq_report_verifications_report_verifier"),
        "report_verifications",
        type_="unique",
    )
    op.drop_constraint(
        op.f("ck_report_verifications_verification_result_valid"),
        "report_verifications",
        type_="check",
    )
    op.add_column(
        "report_verifications",
        sa.Column("verifier_latitude", sa.Numeric(9, 6), nullable=True),
    )
    op.add_column(
        "report_verifications",
        sa.Column("verifier_longitude", sa.Numeric(9, 6), nullable=True),
    )
    op.add_column(
        "report_verifications",
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        op.f("ck_report_verifications_verification_result_valid"),
        "report_verifications",
        "verification_result IN ('confirmed', 'removed', 'incorrect', 'rejected')",
    )
    op.create_check_constraint(
        op.f("ck_report_verifications_comments_length_valid"),
        "report_verifications",
        "comments IS NULL OR length(comments) <= 1000",
    )
    op.create_check_constraint(
        op.f("ck_report_verifications_verifier_location_valid"),
        "report_verifications",
        "(verifier_latitude IS NULL AND verifier_longitude IS NULL) "
        "OR (verifier_latitude >= -90 AND verifier_latitude <= 90 "
        "AND verifier_longitude >= -180 AND verifier_longitude <= 180)",
    )
    op.create_index(
        "ix_report_verifications_created_at",
        "report_verifications",
        ["created_at"],
    )
    # One active verification per user and report. Superseded rows remain as
    # history and do not block a fresh verification.
    op.create_index(
        "uq_report_verifications_active",
        "report_verifications",
        ["report_id", "verifier_id"],
        unique=True,
        postgresql_where=sa.text("superseded_at IS NULL"),
    )

    # --- Votes: track update time. ---
    op.add_column(
        "report_votes",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    # --- Append-only moderation audit trail. ---
    op.create_table(
        "report_moderation_actions",
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("report_id", sa.UUID(), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("action", sa.String(length=24), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("previous_status", sa.String(length=16), nullable=True),
        sa.Column("new_status", sa.String(length=16), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action IN ('flagged', 'resolved', 'note')",
            name=op.f("ck_report_moderation_actions_action_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_report_moderation_actions_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["obstruction_reports.id"],
            name=op.f("fk_report_moderation_actions_report_id_obstruction_reports"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_report_moderation_actions")),
    )
    op.create_index(
        "ix_report_moderation_actions_report_id",
        "report_moderation_actions",
        ["report_id"],
    )
    op.create_index(
        "ix_report_moderation_actions_actor_id",
        "report_moderation_actions",
        ["actor_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_report_moderation_actions_actor_id",
        table_name="report_moderation_actions",
    )
    op.drop_index(
        "ix_report_moderation_actions_report_id",
        table_name="report_moderation_actions",
    )
    op.drop_table("report_moderation_actions")

    op.drop_column("report_votes", "updated_at")

    op.drop_index(
        "uq_report_verifications_active",
        table_name="report_verifications",
    )
    op.drop_index(
        "ix_report_verifications_created_at",
        table_name="report_verifications",
    )
    op.drop_constraint(
        op.f("ck_report_verifications_verifier_location_valid"),
        "report_verifications",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_report_verifications_comments_length_valid"),
        "report_verifications",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_report_verifications_verification_result_valid"),
        "report_verifications",
        type_="check",
    )
    op.drop_column("report_verifications", "superseded_at")
    op.drop_column("report_verifications", "verifier_longitude")
    op.drop_column("report_verifications", "verifier_latitude")
    op.create_check_constraint(
        op.f("ck_report_verifications_verification_result_valid"),
        "report_verifications",
        "verification_result IN ('confirmed', 'rejected')",
    )
    op.create_unique_constraint(
        "uq_report_verifications_report_verifier",
        "report_verifications",
        ["report_id", "verifier_id"],
    )

    op.drop_index(
        "ix_obstruction_reports_flagged_for_review",
        table_name="obstruction_reports",
    )
    op.drop_constraint(
        op.f("fk_obstruction_reports_flagged_by_id_users"),
        "obstruction_reports",
        type_="foreignkey",
    )
    op.drop_column("obstruction_reports", "moderation_resolution")
    op.drop_column("obstruction_reports", "moderation_resolved_at")
    op.drop_column("obstruction_reports", "flagged_by_id")
    op.drop_column("obstruction_reports", "flagged_at")
    op.drop_column("obstruction_reports", "flag_reason")
    op.drop_column("obstruction_reports", "flagged_for_review")

    op.drop_constraint(
        op.f("ck_users_role_valid"),
        "users",
        type_="check",
    )
    op.drop_column("users", "role")
