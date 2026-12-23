"""Phase 9 real-time obstruction intelligence and notifications.

Revision ID: 0007_phase9_notifications
Revises: 0006_phase8_route_planning
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007_phase9_notifications"
down_revision = "0006_phase8_route_planning"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notification_preferences",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("nearby_obstruction_alerts", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("high_severity_alerts", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("route_change_alerts", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("verification_updates", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("notification_radius_m", sa.Integer(), nullable=False, server_default=sa.text("1000")),
        sa.Column("mobility_profile_relevance", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("report_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("obstruction_reports.id", ondelete="SET NULL"), nullable=True),
        sa.Column("route_plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("route_plans.id", ondelete="SET NULL"), nullable=True),
        sa.Column("latitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("longitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("event_key", sa.String(length=255), nullable=True),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("ix_notifications_created_at", "notifications", ["created_at"])
    op.create_index("ix_notifications_event_key", "notifications", ["event_key"], unique=True)
    op.create_index("ix_notifications_report_id", "notifications", ["report_id"])
    op.create_index("ix_notifications_route_plan_id", "notifications", ["route_plan_id"])


def downgrade() -> None:
    op.drop_index("ix_notifications_route_plan_id", table_name="notifications")
    op.drop_index("ix_notifications_report_id", table_name="notifications")
    op.drop_index("ix_notifications_event_key", table_name="notifications")
    op.drop_index("ix_notifications_created_at", table_name="notifications")
    op.drop_index("ix_notifications_user_id", table_name="notifications")
    op.drop_table("notifications")
    op.drop_table("notification_preferences")