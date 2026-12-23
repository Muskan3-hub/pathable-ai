"""Phase 4 AI detection results: image analyses and detection boxes.

Revision ID: 0004_phase4_ai_detection
Revises: 0003_case_insensitive_email
Create Date: 2026-12-21

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_phase4_ai_detection"
down_revision: str | None = "0003_case_insensitive_email"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "report_image_analyses",
        sa.Column("image_id", sa.UUID(), nullable=False),
        sa.Column("model_name", sa.String(length=100), nullable=False),
        sa.Column("model_version", sa.String(length=50), nullable=False),
        sa.Column("model_license", sa.String(length=50), nullable=False),
        sa.Column("model_source", sa.String(length=300), nullable=False),
        sa.Column("weights_sha256", sa.String(length=64), nullable=True),
        sa.Column("confidence_threshold", sa.Float(), nullable=False),
        sa.Column("image_width", sa.Integer(), nullable=False),
        sa.Column("image_height", sa.Integer(), nullable=False),
        sa.Column("inference_ms", sa.Integer(), nullable=False),
        sa.Column("detection_count", sa.Integer(), nullable=False),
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
            "confidence_threshold >= 0 AND confidence_threshold <= 1",
            name=op.f(
                "ck_report_image_analyses_confidence_threshold_range"
            ),
        ),
        sa.CheckConstraint(
            "image_width > 0 AND image_height > 0",
            name=op.f("ck_report_image_analyses_image_dimensions_positive"),
        ),
        sa.CheckConstraint(
            "inference_ms >= 0",
            name=op.f("ck_report_image_analyses_inference_ms_non_negative"),
        ),
        sa.CheckConstraint(
            "detection_count >= 0",
            name=op.f("ck_report_image_analyses_detection_count_non_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["image_id"],
            ["report_images.id"],
            name=op.f("fk_report_image_analyses_image_id_report_images"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_report_image_analyses")),
        sa.UniqueConstraint(
            "image_id", name=op.f("uq_report_image_analyses_image_id")
        ),
    )

    op.create_table(
        "image_detections",
        sa.Column("analysis_id", sa.UUID(), nullable=False),
        sa.Column("raw_label", sa.String(length=64), nullable=False),
        sa.Column("obstruction_class", sa.String(length=64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("bbox_x", sa.Float(), nullable=False),
        sa.Column("bbox_y", sa.Float(), nullable=False),
        sa.Column("bbox_width", sa.Float(), nullable=False),
        sa.Column("bbox_height", sa.Float(), nullable=False),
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
            "confidence >= 0 AND confidence <= 1",
            name=op.f("ck_image_detections_confidence_range"),
        ),
        sa.CheckConstraint(
            "bbox_x >= 0 AND bbox_x <= 1",
            name=op.f("ck_image_detections_bbox_x_range"),
        ),
        sa.CheckConstraint(
            "bbox_y >= 0 AND bbox_y <= 1",
            name=op.f("ck_image_detections_bbox_y_range"),
        ),
        sa.CheckConstraint(
            "bbox_width > 0 AND bbox_width <= 1",
            name=op.f("ck_image_detections_bbox_width_range"),
        ),
        sa.CheckConstraint(
            "bbox_height > 0 AND bbox_height <= 1",
            name=op.f("ck_image_detections_bbox_height_range"),
        ),
        sa.ForeignKeyConstraint(
            ["analysis_id"],
            ["report_image_analyses.id"],
            name=op.f(
                "fk_image_detections_analysis_id_report_image_analyses"
            ),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_image_detections")),
    )
    op.create_index(
        "ix_image_detections_analysis_id",
        "image_detections",
        ["analysis_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_image_detections_analysis_id",
        table_name="image_detections",
    )
    op.drop_table("image_detections")
    op.drop_table("report_image_analyses")
