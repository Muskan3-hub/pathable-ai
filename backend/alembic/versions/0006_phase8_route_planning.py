"""Phase 8 intelligent pedestrian route planning.

Revision ID: 0006_phase8_route_planning
Revises: 0005_phase6_verification_trust
Create Date: 2026-12-23

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op

revision: str = "0006_phase8_route_planning"
down_revision: str | None = "0005_phase6_verification_trust"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "route_plans",
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("origin_latitude", sa.Numeric(9, 6), nullable=False),
        sa.Column("origin_longitude", sa.Numeric(9, 6), nullable=False),
        sa.Column("destination_latitude", sa.Numeric(9, 6), nullable=False),
        sa.Column("destination_longitude", sa.Numeric(9, 6), nullable=False),
        sa.Column("mobility_profile", sa.String(length=32), nullable=False, server_default="general"),
        sa.Column("preferences", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("optimization", sa.String(length=32), nullable=False, server_default="balanced"),
        sa.Column("data_source", sa.String(length=64), nullable=False, server_default="unknown"),
        sa.Column("distance_m", sa.Numeric(12, 2), nullable=True),
        sa.Column("duration_seconds", sa.Numeric(12, 2), nullable=True),
        sa.Column("accessibility_score", sa.Numeric(5, 2), nullable=True),
        sa.Column("confidence_score", sa.Numeric(5, 2), nullable=True),
        sa.Column("classification", sa.String(length=64), nullable=True),
        sa.Column("route_geojson", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("segments", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("alternatives", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("warnings", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("unknown_factors", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("known_obstacles", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="completed"),
        sa.Column("error_detail", sa.Text(), nullable=True),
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_route_plans_user_created", "route_plans", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_route_plans_user_created", table_name="route_plans")
    op.drop_table("route_plans")