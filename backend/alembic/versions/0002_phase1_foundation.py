"""Phase 1 database foundation: users, obstruction reports and report activity.

Revision ID: 0002_phase1_foundation
Revises: 0001_enable_postgis
Create Date: 2026-12-20

"""
from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from alembic import op

revision: str = "0002_phase1_foundation"
down_revision: str | None = "0001_enable_postgis"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "obstruction_categories",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_obstruction_categories")),
        sa.UniqueConstraint("name", name=op.f("uq_obstruction_categories_name")),
    )

    op.create_table(
        "users",
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )

    op.create_table(
        "obstruction_reports",
        sa.Column("reporter_id", sa.UUID(), nullable=False),
        sa.Column("category_id", sa.UUID(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column(
            "location",
            geoalchemy2.types.Geometry(
                geometry_type="POINT",
                srid=4326,
                spatial_index=False,
            ),
            nullable=False,
        ),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column(
            "verification_status",
            sa.String(length=16),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "latitude >= -90 AND latitude <= 90",
            name=op.f("ck_obstruction_reports_latitude_range"),
        ),
        sa.CheckConstraint(
            "longitude >= -180 AND longitude <= 180",
            name=op.f("ck_obstruction_reports_longitude_range"),
        ),
        sa.CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')",
            name=op.f("ck_obstruction_reports_severity_valid"),
        ),
        sa.CheckConstraint(
            "verification_status IN ('pending', 'verified', 'rejected', 'expired')",
            name=op.f("ck_obstruction_reports_verification_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["obstruction_categories.id"],
            name=op.f("fk_obstruction_reports_category_id_obstruction_categories"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reporter_id"],
            ["users.id"],
            name=op.f("fk_obstruction_reports_reporter_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_obstruction_reports")),
    )
    op.create_index(
        "ix_obstruction_reports_category_id",
        "obstruction_reports",
        ["category_id"],
    )
    op.create_index(
        "ix_obstruction_reports_created_at",
        "obstruction_reports",
        ["created_at"],
    )
    op.create_index(
        "ix_obstruction_reports_expires_at",
        "obstruction_reports",
        ["expires_at"],
    )
    op.create_index(
        "ix_obstruction_reports_location",
        "obstruction_reports",
        ["location"],
        postgresql_using="gist",
    )
    op.create_index(
        "ix_obstruction_reports_reporter_id",
        "obstruction_reports",
        ["reporter_id"],
    )
    op.create_index(
        "ix_obstruction_reports_verification_status",
        "obstruction_reports",
        ["verification_status"],
    )

    op.create_table(
        "report_images",
        sa.Column("report_id", sa.UUID(), nullable=False),
        sa.Column("image_path", sa.String(length=500), nullable=False),
        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["obstruction_reports.id"],
            name=op.f("fk_report_images_report_id_obstruction_reports"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_report_images")),
    )
    op.create_index("ix_report_images_report_id", "report_images", ["report_id"])

    op.create_table(
        "report_verifications",
        sa.Column("report_id", sa.UUID(), nullable=False),
        sa.Column("verifier_id", sa.UUID(), nullable=False),
        sa.Column("verification_result", sa.String(length=16), nullable=False),
        sa.Column("comments", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "verification_result IN ('confirmed', 'rejected')",
            name=op.f("ck_report_verifications_verification_result_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["obstruction_reports.id"],
            name=op.f("fk_report_verifications_report_id_obstruction_reports"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["verifier_id"],
            ["users.id"],
            name=op.f("fk_report_verifications_verifier_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_report_verifications")),
        sa.UniqueConstraint(
            "report_id",
            "verifier_id",
            name="uq_report_verifications_report_verifier",
        ),
    )
    op.create_index(
        "ix_report_verifications_verifier_id",
        "report_verifications",
        ["verifier_id"],
    )

    op.create_table(
        "report_votes",
        sa.Column("report_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("vote_type", sa.String(length=16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "vote_type IN ('confirm', 'dispute')",
            name=op.f("ck_report_votes_vote_type_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["obstruction_reports.id"],
            name=op.f("fk_report_votes_report_id_obstruction_reports"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_report_votes_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_report_votes")),
        sa.UniqueConstraint(
            "report_id",
            "user_id",
            name="uq_report_votes_report_user",
        ),
    )
    op.create_index("ix_report_votes_user_id", "report_votes", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_report_votes_user_id", table_name="report_votes")
    op.drop_table("report_votes")
    op.drop_index(
        "ix_report_verifications_verifier_id",
        table_name="report_verifications",
    )
    op.drop_table("report_verifications")
    op.drop_index("ix_report_images_report_id", table_name="report_images")
    op.drop_table("report_images")
    op.drop_index(
        "ix_obstruction_reports_verification_status",
        table_name="obstruction_reports",
    )
    op.drop_index(
        "ix_obstruction_reports_reporter_id",
        table_name="obstruction_reports",
    )
    op.drop_index(
        "ix_obstruction_reports_location",
        table_name="obstruction_reports",
        postgresql_using="gist",
    )
    op.drop_index(
        "ix_obstruction_reports_expires_at",
        table_name="obstruction_reports",
    )
    op.drop_index(
        "ix_obstruction_reports_created_at",
        table_name="obstruction_reports",
    )
    op.drop_index(
        "ix_obstruction_reports_category_id",
        table_name="obstruction_reports",
    )
    op.drop_table("obstruction_reports")
    op.drop_table("users")
    op.drop_table("obstruction_categories")
