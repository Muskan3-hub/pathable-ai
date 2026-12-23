from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", REPO_ROOT / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "PathAble AI API"
    environment: Literal["development", "test", "production"] = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str
    # Built frontend folder. Set in the production image; unset in local dev.
    frontend_dist_dir: str | None = None
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    database_connect_timeout_seconds: int = 5

    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=60, gt=0)
    cookie_name: str = "pathable_access_token"
    csrf_cookie_name: str = "pathable_csrf_token"
    csrf_header_name: str = "X-CSRF-Token"
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    upload_dir: str = "uploads"
    max_upload_bytes: int = Field(default=5 * 1024 * 1024, gt=0)
    max_images_per_report: int = Field(default=6, gt=0)
    report_default_expiry_days: int = Field(default=14, gt=0)

    # AI obstruction detection (Phase 4). The model is loaded lazily.
    ai_detection_enabled: bool = True
    yolo_model_name: str = "yolo11n"
    yolo_weights_path: str = str(REPO_ROOT / "ml" / "models" / "yolo11n.pt")
    yolo_confidence_threshold: float = Field(default=0.35, ge=0.05, le=0.95)
    yolo_iou_threshold: float = Field(default=0.45, ge=0.05, le=0.95)
    yolo_image_size: int = Field(default=640, ge=320, le=1280)
    yolo_max_detections: int = Field(default=25, ge=1, le=100)
    yolo_device: str = "cpu"
    ai_class_map_path: str | None = None

    # Interactive map and nearby discovery (Phase 5).
    map_default_radius_m: int = Field(default=1000, ge=100, le=50000)
    map_max_radius_m: int = Field(default=5000, ge=100, le=50000)

    # Community verification, trust and moderation (Phase 6).
    verification_min_confirmations: int = Field(default=2, ge=1, le=50)
    verification_min_rejection_confirmations: int = Field(default=2, ge=1, le=50)
    verification_min_independent_verifiers: int = Field(default=2, ge=1, le=50)
    verification_validity_days: int = Field(default=14, ge=1, le=365)
    verification_cooldown_seconds: int = Field(default=300, ge=0, le=86400)
    verification_comment_max_length: int = Field(default=1000, ge=0, le=2000)
    verification_rate_limit_requests: int = Field(default=30, gt=0)
    verification_rate_limit_window_seconds: int = Field(default=3600, gt=0)
    vote_rate_limit_requests: int = Field(default=120, gt=0)
    vote_rate_limit_window_seconds: int = Field(default=3600, gt=0)
    report_rate_limit_requests: int = Field(default=20, gt=0)
    report_rate_limit_window_seconds: int = Field(default=3600, gt=0)
    duplicate_check_rate_limit_requests: int = Field(default=120, gt=0)
    duplicate_check_rate_limit_window_seconds: int = Field(default=3600, gt=0)
    duplicate_radius_m: int = Field(default=50, ge=1, le=5000)
    duplicate_max_radius_m: int = Field(default=500, ge=1, le=5000)
    duplicate_time_window_hours: int = Field(default=72, ge=1, le=24 * 365)
    expiry_sweep_interval_seconds: int = Field(default=60, ge=0, le=3600)

    # Moderation heuristics for administrators (Phase 6).
    admin_voting_lookback_days: int = Field(default=7, ge=1, le=90)
    admin_suspicious_vote_count: int = Field(default=5, ge=2, le=1000)
    admin_vote_dispute_ratio: float = Field(default=0.8, ge=0.5, le=1.0)
    admin_vote_burst_threshold: int = Field(default=3, ge=2, le=100)
    admin_vote_burst_window_minutes: int = Field(default=60, ge=1, le=1440)

    # Location search (Nominatim-compatible provider).
    geocoding_enabled: bool = True
    geocoding_provider: Literal["nominatim"] = "nominatim"
    geocoding_base_url: str = "https://nominatim.openstreetmap.org"
    geocoding_user_agent: str = "PathAbleAI/0.1"
    geocoding_timeout_seconds: float = Field(default=5.0, gt=0, le=30)
    geocoding_min_interval_seconds: float = Field(default=1.1, ge=0, le=10)
    geocoding_cache_ttl_seconds: int = Field(default=86400, ge=0)
    geocoding_default_limit: int = Field(default=5, ge=1, le=10)
    geocoding_max_limit: int = Field(default=10, ge=1, le=10)
    geocoding_country_codes: str = "in"

    # Accessibility intelligence (Phase 7).
    accessibility_default_radius_m: int = Field(default=200, ge=50, le=5000)
    accessibility_max_radius_m: int = Field(default=2000, ge=100, le=10000)
    accessibility_area_max_cells: int = Field(default=100, ge=10, le=1000)

    # Intelligent route planning (Phase 8).
    routing_enabled: bool = True
    routing_max_distance_m: int = Field(default=20000, ge=1000, le=100000)
    routing_max_alternatives: int = Field(default=3, ge=1, le=5)
    routing_walking_speed_mps: float = Field(default=1.3, ge=0.5, le=3.0)
    routing_network_cache_ttl_seconds: int = Field(default=3600, ge=0)
    routing_network_radius_m: int = Field(default=150, ge=50, le=1000)
    routing_obstruction_penalty_m: int = Field(default=50, ge=0, le=500)
    routing_obstruction_influence_radius_m: int = Field(default=25, ge=5, le=200)

    # OpenStreetMap infrastructure intelligence (Phase 7).
    osm_enabled: bool = True
    osm_provider: Literal["overpass"] = "overpass"
    osm_base_url: str = "https://overpass-api.de/api/interpreter"
    osm_user_agent: str = "PathAbleAI/1.0"
    osm_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    osm_min_interval_seconds: float = Field(default=1.1, ge=0, le=10)
    osm_cache_ttl_seconds: int = Field(default=3600, ge=0)
    osm_radius_m: int = Field(default=150, ge=50, le=1000)
    osm_max_elements: int = Field(default=200, ge=10, le=1000)

    login_rate_limit_requests: int = Field(default=10, gt=0)
    login_rate_limit_window_seconds: int = Field(default=60, gt=0)
    register_rate_limit_requests: int = Field(default=5, gt=0)
    register_rate_limit_window_seconds: int = Field(default=60, gt=0)

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        # Hosted providers often give a plain postgresql:// URL. The project
        # installs psycopg (v3), so select that SQLAlchemy driver explicitly.
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix):]
        return value

    @field_validator("jwt_secret_key")
    @classmethod
    def reject_placeholder_secret(cls, value: str) -> str:
        if value.startswith("replace_with_"):
            raise ValueError("JWT_SECRET_KEY must be set to a real random secret.")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
