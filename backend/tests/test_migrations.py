from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parents[1]
HEAD_REVISION = "de00056acac8"

APP_TABLES = {
    "users",
    "obstruction_categories",
    "obstruction_reports",
    "report_images",
    "report_verifications",
    "report_votes",
    "report_image_analyses",
    "image_detections",
    "report_moderation_actions",
    "notifications",
    "notification_preferences",
    "admin_audit_log",
}


def make_alembic_config() -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return config


@pytest.fixture(scope="module")
def alembic_config() -> Config:
    return make_alembic_config()


@pytest.fixture(scope="module")
def sync_engine() -> Iterator[Engine]:
    engine = create_engine(get_settings().database_url, poolclass=NullPool)
    try:
        yield engine
    finally:
        engine.dispose()


def test_database_is_at_head_revision(
    sync_engine: Engine,
    alembic_config: Config,
) -> None:
    with sync_engine.connect() as connection:
        current = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
    assert current == HEAD_REVISION
    assert alembic_config is not None


def test_upgrade_to_head_succeeds(alembic_config: Config) -> None:
    command.upgrade(alembic_config, "head")


def test_models_match_database(alembic_config: Config) -> None:
    command.check(alembic_config)


def test_expected_tables_exist(sync_engine: Engine) -> None:
    tables = set(inspect(sync_engine).get_table_names())
    assert APP_TABLES <= tables


def test_postgis_extension_and_geometry_column(sync_engine: Engine) -> None:
    with sync_engine.connect() as connection:
        extension = connection.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'postgis'")
        ).scalar_one()
        assert extension.startswith("3.")

        geometry_column = connection.execute(
            text(
                """
                SELECT type, srid
                FROM geometry_columns
                WHERE f_table_schema = 'public'
                  AND f_table_name = 'obstruction_reports'
                  AND f_geometry_column = 'location'
                """
            )
        ).one()
        assert geometry_column == ("POINT", 4326)

        column_type = connection.execute(
            text(
                """
                SELECT udt_name
                FROM information_schema.columns
                WHERE table_name = 'obstruction_reports'
                  AND column_name = 'location'
                """
            )
        ).scalar_one()
        assert column_type == "geometry"


def test_gist_index_on_location(sync_engine: Engine) -> None:
    with sync_engine.connect() as connection:
        indexdef = connection.execute(
            text(
                """
                SELECT indexdef
                FROM pg_indexes
                WHERE schemaname = 'public'
                  AND tablename = 'obstruction_reports'
                  AND indexname = 'ix_obstruction_reports_location'
                """
            )
        ).scalar_one()
    assert "USING gist" in indexdef
    assert "(location)" in indexdef


def test_indexes_and_constraints_exist(sync_engine: Engine) -> None:
    inspector = inspect(sync_engine)

    report_indexes = {index["name"] for index in inspector.get_indexes("obstruction_reports")}
    assert {
        "ix_obstruction_reports_location",
        "ix_obstruction_reports_reporter_id",
        "ix_obstruction_reports_category_id",
        "ix_obstruction_reports_verification_status",
        "ix_obstruction_reports_created_at",
        "ix_obstruction_reports_expires_at",
    } <= report_indexes

    report_checks = {
        check["name"] for check in inspector.get_check_constraints("obstruction_reports")
    }
    assert {
        "ck_obstruction_reports_latitude_range",
        "ck_obstruction_reports_longitude_range",
        "ck_obstruction_reports_severity_valid",
        "ck_obstruction_reports_verification_status_valid",
    } <= report_checks

    vote_uniques = {
        constraint["name"]
        for constraint in inspector.get_unique_constraints("report_votes")
    }
    assert "uq_report_votes_report_user" in vote_uniques

    verification_uniques = {
        constraint["name"]
        for constraint in inspector.get_unique_constraints("report_verifications")
    }
    assert "uq_report_verifications_report_verifier" not in verification_uniques
    verification_indexes = {
        index["name"] for index in inspector.get_indexes("report_verifications")
    }
    assert "uq_report_verifications_active" in verification_indexes

    user_indexes = {index["name"] for index in inspector.get_indexes("users")}
    assert "uq_users_email_lower" in user_indexes

    with sync_engine.connect() as connection:
        email_indexdef = connection.execute(
            text(
                """
                SELECT indexdef
                FROM pg_indexes
                WHERE schemaname = 'public'
                  AND tablename = 'users'
                  AND indexname = 'uq_users_email_lower'
                """
            )
        ).scalar_one()
    assert "UNIQUE INDEX" in email_indexdef
    assert "lower((email)::text)" in email_indexdef

    report_fks = {
        fk["referred_table"]: fk["options"].get("ondelete")
        for fk in inspector.get_foreign_keys("obstruction_reports")
    }
    assert report_fks == {"users": "RESTRICT", "obstruction_categories": "RESTRICT"}

    for table in ("report_images", "report_verifications", "report_votes"):
        fks = {
            fk["referred_table"]: fk["options"].get("ondelete")
            for fk in inspector.get_foreign_keys(table)
        }
        assert fks["obstruction_reports"] == "CASCADE"


def test_detection_tables_constraints_and_cascades(sync_engine: Engine) -> None:
    inspector = inspect(sync_engine)

    analysis_checks = {
        check["name"]
        for check in inspector.get_check_constraints("report_image_analyses")
    }
    assert {
        "ck_report_image_analyses_confidence_threshold_range",
        "ck_report_image_analyses_image_dimensions_positive",
        "ck_report_image_analyses_inference_ms_non_negative",
        "ck_report_image_analyses_detection_count_non_negative",
    } <= analysis_checks

    detection_checks = {
        check["name"] for check in inspector.get_check_constraints("image_detections")
    }
    assert {
        "ck_image_detections_confidence_range",
        "ck_image_detections_bbox_x_range",
        "ck_image_detections_bbox_y_range",
        "ck_image_detections_bbox_width_range",
        "ck_image_detections_bbox_height_range",
    } <= detection_checks

    analysis_fks = {
        fk["referred_table"]: fk["options"].get("ondelete")
        for fk in inspector.get_foreign_keys("report_image_analyses")
    }
    assert analysis_fks == {"report_images": "CASCADE"}

    detection_fks = {
        fk["referred_table"]: fk["options"].get("ondelete")
        for fk in inspector.get_foreign_keys("image_detections")
    }
    assert detection_fks == {"report_image_analyses": "CASCADE"}

    analysis_uniques = {
        constraint["name"]
        for constraint in inspector.get_unique_constraints(
            "report_image_analyses"
        )
    }
    assert "uq_report_image_analyses_image_id" in analysis_uniques

    detection_indexes = {
        index["name"] for index in inspector.get_indexes("image_detections")
    }
    assert "ix_image_detections_analysis_id" in detection_indexes


def test_images_store_paths_not_binary_data(sync_engine: Engine) -> None:
    columns = {
        column["name"]: column
        for column in inspect(sync_engine).get_columns("report_images")
    }
    assert "image_path" in columns
    assert "image_data" not in columns
    assert all(column["type"].python_type is not bytes for column in columns.values())


def test_timestamp_columns_are_timezone_aware(sync_engine: Engine) -> None:
    with sync_engine.connect() as connection:
        rows = connection.execute(
            text(
                """
                SELECT table_name, column_name, data_type
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND column_name IN (
                      'created_at', 'updated_at', 'uploaded_at', 'expires_at',
                      'superseded_at', 'flagged_at', 'moderation_resolved_at'
                  )
                """
            )
        ).all()

    timestamp_columns = {
        (table_name, column_name): data_type
        for table_name, column_name, data_type in rows
    }
    for table_name in APP_TABLES:
        assert (table_name, "created_at") not in timestamp_columns or (
            timestamp_columns[(table_name, "created_at")] == "timestamp with time zone"
        )

    expected = {
        ("users", "created_at"),
        ("users", "updated_at"),
        ("obstruction_reports", "created_at"),
        ("obstruction_reports", "updated_at"),
        ("obstruction_reports", "expires_at"),
        ("report_images", "uploaded_at"),
        ("report_verifications", "created_at"),
        ("report_votes", "created_at"),
        ("report_votes", "updated_at"),
        ("report_verifications", "superseded_at"),
        ("report_moderation_actions", "created_at"),
        ("report_image_analyses", "created_at"),
        ("report_image_analyses", "updated_at"),
        ("image_detections", "created_at"),
    }
    assert expected <= set(timestamp_columns)
    for key in expected:
        assert timestamp_columns[key] == "timestamp with time zone"
