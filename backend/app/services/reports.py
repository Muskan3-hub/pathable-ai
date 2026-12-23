from __future__ import annotations

import io
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from geoalchemy2.elements import WKTElement
from PIL import Image, ImageOps
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.models import (
    ObstructionReport,
    ReportImage,
    ReportImageAnalysis,
    ReportModerationAction,
    ReportVerification,
    ReportVote,
    User,
)
from app.models.enums import Severity, VerificationStatus
from app.schemas.report import (
    CategoryResponse,
    ReportCreateRequest,
    ReportImageResponse,
    ReporterResponse,
    ReportResponse,
    ReportUpdateRequest,
)
from app.services import categories as category_service
from app.services.detection.serialization import (
    analysis_response as image_analysis_response,
)
from app.services.storage import StorageBackend, StorageError
from app.services.trust import build_trust_summary

logger = logging.getLogger(__name__)

# MIME types accepted for upload and the matching Pillow format and extension.
MIME_TO_FORMAT: dict[str, tuple[str, str]] = {
    "image/jpeg": ("JPEG", ".jpg"),
    "image/png": ("PNG", ".png"),
    "image/webp": ("WEBP", ".webp"),
}
EXTENSION_TO_MIME: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
MAX_IMAGE_DIMENSION = 8000
COORDINATE_PLACES = Decimal("0.000001")


class ReportNotFoundError(Exception):
    """The report does not exist or is not visible to this user."""


class ReportForbiddenError(Exception):
    """The user is authenticated but does not own this report."""


class CategoryNotFoundError(Exception):
    """The category is missing or not active."""


class ImageNotFoundError(Exception):
    """The report has no such image, or the image file is missing."""


class UnsupportedImageTypeError(Exception):
    """The uploaded file type is not JPEG, PNG or WebP."""


class ImageTooLargeError(Exception):
    """The uploaded file exceeds the size limit."""


class InvalidImageError(Exception):
    """The file content is not a valid image of the declared type."""


class TooManyImagesError(Exception):
    """The report already has the maximum number of images."""


@dataclass(frozen=True)
class BoundingBox:
    min_lon: float
    min_lat: float
    max_lon: float
    max_lat: float


def _point(latitude: Decimal, longitude: Decimal) -> WKTElement:
    return WKTElement(f"POINT({longitude} {latitude})", srid=4326)


def _quantize(value: float) -> Decimal:
    return Decimal(str(value)).quantize(COORDINATE_PLACES)


def effective_status(
    report: ObstructionReport,
    now: datetime | None = None,
) -> VerificationStatus:
    """Return the effective status.

    A rejected report stays rejected after its expiry time. Other reports
    become expired when their validity time has passed.
    """
    moment = now or datetime.now(UTC)
    if report.verification_status == VerificationStatus.REJECTED.value:
        return VerificationStatus.REJECTED
    if report.verification_status == VerificationStatus.EXPIRED.value:
        return VerificationStatus.EXPIRED
    if report.expires_at is not None and report.expires_at <= moment:
        return VerificationStatus.EXPIRED
    return VerificationStatus(report.verification_status)


def is_report_active(
    report: ObstructionReport,
    now: datetime | None = None,
) -> bool:
    return effective_status(report, now) in (
        VerificationStatus.PENDING,
        VerificationStatus.VERIFIED,
    )


def effective_status_column(now: datetime):
    return case(
        (
            ObstructionReport.verification_status
            == VerificationStatus.REJECTED.value,
            VerificationStatus.REJECTED.value,
        ),
        (
            or_(
                ObstructionReport.verification_status
                == VerificationStatus.EXPIRED.value,
                and_(
                    ObstructionReport.expires_at.is_not(None),
                    ObstructionReport.expires_at <= now,
                ),
            ),
            VerificationStatus.EXPIRED.value,
        ),
        else_=ObstructionReport.verification_status,
    )


def _report_options():
    return (
        selectinload(ObstructionReport.category),
        selectinload(ObstructionReport.reporter),
        selectinload(ObstructionReport.images)
        .selectinload(ReportImage.analysis)
        .selectinload(ReportImageAnalysis.detections),
        selectinload(ObstructionReport.verifications).selectinload(
            ReportVerification.verifier
        ),
        selectinload(ObstructionReport.votes).selectinload(ReportVote.user),
        selectinload(ObstructionReport.moderation_actions).selectinload(
            ReportModerationAction.actor
        ),
    )


async def _load_report(
    session: AsyncSession,
    report_id: uuid.UUID,
) -> ObstructionReport | None:
    result = await session.execute(
        select(ObstructionReport)
        .where(ObstructionReport.id == report_id)
        .options(*_report_options())
        .execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


def to_response(
    report: ObstructionReport,
    now: datetime | None = None,
    *,
    viewer: User | None = None,
    duplicate_count: int | None = None,
) -> ReportResponse:
    moment = now or datetime.now(UTC)
    status_value = effective_status(report, moment)
    prefix = get_settings().api_v1_prefix
    if duplicate_count is None:
        duplicate_count = int(getattr(report, "_duplicate_count", 0) or 0)
    trust = build_trust_summary(
        report,
        status_value,
        viewer=viewer,
        now=moment,
        duplicate_count=duplicate_count,
    )
    images = sorted(
        report.images,
        key=lambda image: (image.uploaded_at, str(image.id)),
    )
    return ReportResponse(
        id=report.id,
        category=CategoryResponse.model_validate(report.category),
        description=report.description or "",
        latitude=float(report.latitude),
        longitude=float(report.longitude),
        severity=Severity(report.severity),
        verification_status=status_value,
        is_active=status_value
        in (VerificationStatus.PENDING, VerificationStatus.VERIFIED),
        reporter=ReporterResponse(
            id=report.reporter.id,
            full_name=report.reporter.full_name,
        ),
        images=[
            ReportImageResponse(
                id=image.id,
                url=f"{prefix}/reports/{report.id}/images/{image.id}",
                uploaded_at=image.uploaded_at,
                analysis=(
                    image_analysis_response(image.analysis)
                    if image.analysis is not None
                    else None
                ),
            )
            for image in images
        ],
        created_at=report.created_at,
        updated_at=report.updated_at,
        expires_at=report.expires_at,
        trust=trust,
    )


async def create_report(
    session: AsyncSession,
    reporter: User,
    payload: ReportCreateRequest,
) -> ObstructionReport:
    category = await category_service.get_active_category(
        session, payload.category_id
    )
    if category is None:
        raise CategoryNotFoundError

    latitude = _quantize(payload.latitude)
    longitude = _quantize(payload.longitude)
    settings = get_settings()
    report = ObstructionReport(
        reporter_id=reporter.id,
        category_id=category.id,
        description=payload.description,
        latitude=latitude,
        longitude=longitude,
        location=_point(latitude, longitude),
        severity=payload.severity.value,
        verification_status=VerificationStatus.PENDING.value,
        expires_at=datetime.now(UTC)
        + timedelta(days=settings.report_default_expiry_days),
    )
    session.add(report)
    await session.commit()
    loaded = await _load_report(session, report.id)
    assert loaded is not None
    from app.services import notifications as notification_service

    await notification_service.process_report_event(session, loaded, "created")
    return loaded


async def list_reports(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    category_id: uuid.UUID | None = None,
    severity: Severity | None = None,
    status: VerificationStatus | None = None,
    bbox: BoundingBox | None = None,
    active_only: bool = True,
    reporter_id: uuid.UUID | None = None,
) -> tuple[list[ObstructionReport], int]:
    now = datetime.now(UTC)
    status_column = effective_status_column(now)
    conditions = []

    if reporter_id is not None:
        conditions.append(ObstructionReport.reporter_id == reporter_id)
    if active_only:
        conditions.append(
            status_column.in_(
                [
                    VerificationStatus.PENDING.value,
                    VerificationStatus.VERIFIED.value,
                ]
            )
        )
    if status is not None:
        conditions.append(status_column == status.value)
    if category_id is not None:
        conditions.append(ObstructionReport.category_id == category_id)
    if severity is not None:
        conditions.append(ObstructionReport.severity == severity.value)
    if bbox is not None:
        conditions.append(
            func.ST_Intersects(
                ObstructionReport.location,
                func.ST_MakeEnvelope(
                    bbox.min_lon,
                    bbox.min_lat,
                    bbox.max_lon,
                    bbox.max_lat,
                    4326,
                ),
            )
        )

    total = int(
        (
            await session.execute(
                select(func.count())
                .select_from(ObstructionReport)
                .where(*conditions)
            )
        ).scalar_one()
    )
    result = await session.execute(
        select(ObstructionReport)
        .where(*conditions)
        .options(*_report_options())
        .order_by(
            ObstructionReport.created_at.desc(),
            ObstructionReport.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
        .execution_options(populate_existing=True)
    )
    return list(result.scalars().all()), total


async def get_report_for_user(
    session: AsyncSession,
    report_id: uuid.UUID,
    user: User,
) -> ObstructionReport:
    report = await _load_report(session, report_id)
    if report is None:
        raise ReportNotFoundError
    if report.reporter_id != user.id and not is_report_active(report):
        # Hide rejected and expired reports from other users.
        raise ReportNotFoundError
    return report


async def get_owned_report(
    session: AsyncSession,
    report_id: uuid.UUID,
    user: User,
) -> ObstructionReport:
    report = await _load_report(session, report_id)
    if report is None:
        raise ReportNotFoundError
    if report.reporter_id != user.id:
        raise ReportForbiddenError
    return report


async def update_report(
    session: AsyncSession,
    report_id: uuid.UUID,
    user: User,
    payload: ReportUpdateRequest,
) -> ObstructionReport:
    report = await get_owned_report(session, report_id, user)

    if payload.category_id is not None:
        category = await category_service.get_active_category(
            session, payload.category_id
        )
        if category is None:
            raise CategoryNotFoundError
        report.category_id = category.id
    if payload.description is not None:
        report.description = payload.description
    if payload.severity is not None:
        report.severity = payload.severity.value
    if payload.latitude is not None or payload.longitude is not None:
        latitude = (
            _quantize(payload.latitude)
            if payload.latitude is not None
            else Decimal(report.latitude)
        )
        longitude = (
            _quantize(payload.longitude)
            if payload.longitude is not None
            else Decimal(report.longitude)
        )
        report.latitude = latitude
        report.longitude = longitude
        report.location = _point(latitude, longitude)

    await session.commit()
    loaded = await _load_report(session, report.id)
    assert loaded is not None
    from app.services import notifications as notification_service

    await notification_service.process_report_event(session, loaded, "updated")
    return loaded


async def delete_report(
    session: AsyncSession,
    report_id: uuid.UUID,
    user: User,
    storage: StorageBackend,
) -> None:
    report = await get_owned_report(session, report_id, user)
    image_keys = [image.image_path for image in report.images]
    await session.delete(report)
    await session.commit()
    for key in image_keys:
        try:
            storage.delete(key)
        except (StorageError, OSError):
            logger.exception("Could not delete image file for report %s", report_id)


async def _read_upload(upload, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(64 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise ImageTooLargeError
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise InvalidImageError("The image file is empty.")
    return data


def _normalize_image(data: bytes, declared_format: str) -> bytes:
    """Check the real image content and re-encode it without metadata."""
    try:
        with Image.open(io.BytesIO(data)) as probe:
            actual_format = probe.format
            if actual_format not in ("JPEG", "PNG", "WEBP"):
                raise InvalidImageError("Unsupported image type.")
            if actual_format != declared_format:
                raise InvalidImageError(
                    "Image content does not match its declared type."
                )
            width, height = probe.size
            if (
                width < 1
                or height < 1
                or width > MAX_IMAGE_DIMENSION
                or height > MAX_IMAGE_DIMENSION
            ):
                raise InvalidImageError("Image dimensions are not allowed.")
            probe.verify()

        with Image.open(io.BytesIO(data)) as image:
            image = ImageOps.exif_transpose(image)
            output = io.BytesIO()
            if declared_format == "JPEG":
                image.convert("RGB").save(output, format="JPEG", quality=85)
            elif declared_format == "PNG":
                if image.mode not in ("RGB", "RGBA", "L", "LA"):
                    image = image.convert("RGBA")
                image.save(output, format="PNG", optimize=True)
            else:
                if image.mode not in ("RGB", "RGBA"):
                    image = image.convert("RGBA")
                image.save(output, format="WEBP", quality=85)
            return output.getvalue()
    except InvalidImageError:
        raise
    except Exception as exc:
        raise InvalidImageError("The file is not a valid image.") from exc


async def add_images(
    session: AsyncSession,
    report_id: uuid.UUID,
    user: User,
    uploads: list,
    storage: StorageBackend,
) -> list[ReportImage]:
    report = await get_owned_report(session, report_id, user)
    settings = get_settings()
    if len(report.images) + len(uploads) > settings.max_images_per_report:
        raise TooManyImagesError

    prepared: list[tuple[str, bytes]] = []
    for upload in uploads:
        content_type = (upload.content_type or "").split(";")[0].strip().lower()
        if content_type not in MIME_TO_FORMAT:
            raise UnsupportedImageTypeError
        declared_format, extension = MIME_TO_FORMAT[content_type]
        data = await _read_upload(upload, settings.max_upload_bytes)
        normalized = _normalize_image(data, declared_format)
        key = f"reports/{report.id}/{uuid.uuid4().hex}{extension}"
        prepared.append((key, normalized))

    saved_keys: list[str] = []
    images: list[ReportImage] = []
    try:
        for key, data in prepared:
            storage.save(key, data)
            saved_keys.append(key)
        for key, _ in prepared:
            image = ReportImage(report_id=report.id, image_path=key)
            session.add(image)
            images.append(image)
        await session.commit()
    except Exception:
        await session.rollback()
        for key in saved_keys:
            try:
                storage.delete(key)
            except (StorageError, OSError):
                logger.exception("Could not clean up image file after error")
        raise

    for image in images:
        await session.refresh(image)
    return images


async def get_report_image(
    session: AsyncSession,
    report_id: uuid.UUID,
    image_id: uuid.UUID,
    user: User,
    storage: StorageBackend,
) -> tuple[bytes, str]:
    report = await get_report_for_user(session, report_id, user)
    image = next((item for item in report.images if item.id == image_id), None)
    if image is None:
        raise ImageNotFoundError
    try:
        data = storage.read(image.image_path)
    except (FileNotFoundError, StorageError, OSError) as exc:
        raise ImageNotFoundError from exc
    media_type = EXTENSION_TO_MIME.get(
        Path(image.image_path).suffix.lower(), "application/octet-stream"
    )
    return data, media_type


def image_response(report_id: uuid.UUID, image: ReportImage) -> ReportImageResponse:
    prefix = get_settings().api_v1_prefix
    return ReportImageResponse(
        id=image.id,
        url=f"{prefix}/reports/{report_id}/images/{image.id}",
        uploaded_at=image.uploaded_at,
        analysis=None,
    )
