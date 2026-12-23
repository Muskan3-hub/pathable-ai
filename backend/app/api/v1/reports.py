from __future__ import annotations

import math
import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    enforce_duplicate_check_rate_limit,
    enforce_report_rate_limit,
    enforce_verification_rate_limit,
    enforce_vote_rate_limit,
    get_current_user,
    require_csrf,
)
from app.db.session import get_db_session
from app.models import ObstructionReport, User
from app.models.enums import Severity, VerificationStatus
from app.schemas.detection import ImageAnalysisResponse
from app.schemas.report import (
    PaginatedReportsResponse,
    ReportCreateRequest,
    ReportImageResponse,
    ReportResponse,
    ReportUpdateRequest,
)
from app.schemas.trust import (
    DuplicateReportListResponse,
    VerificationHistoryItem,
    VerificationSubmitRequest,
    VoteRequest,
    VoteSummary,
)
from app.services import duplicates as duplicate_service
from app.services import reports as report_service
from app.services import verification as verification_service
from app.services import votes as vote_service
from app.services.detection import analysis as detection_service
from app.services.detection.classes import ClassMapConfigError
from app.services.detection.model import (
    DetectionFailedError,
    Detector,
    DetectorUnavailableError,
    get_detector,
)
from app.services.detection.serialization import (
    analysis_response as image_analysis_response,
)
from app.services.reports import BoundingBox
from app.services.storage import StorageBackend, get_storage

router = APIRouter(prefix="/reports", tags=["reports"])


async def _paginated_response(
    session: AsyncSession,
    items: list[ObstructionReport],
    total: int,
    page: int,
    page_size: int,
    viewer: User,
) -> PaginatedReportsResponse:
    pages = math.ceil(total / page_size) if total else 0
    await duplicate_service.attach_duplicate_counts(session, items)
    return PaginatedReportsResponse(
        items=[report_service.to_response(item, viewer=viewer) for item in items],
        page=page,
        page_size=page_size,
        total=total,
        pages=pages,
    )


async def _single_response(
    session: AsyncSession,
    report: ObstructionReport,
    viewer: User,
) -> ReportResponse:
    await duplicate_service.attach_duplicate_counts(session, [report])
    return report_service.to_response(report, viewer=viewer)


def get_bounding_box(
    min_lon: float | None = Query(default=None, ge=-180, le=180),
    min_lat: float | None = Query(default=None, ge=-90, le=90),
    max_lon: float | None = Query(default=None, ge=-180, le=180),
    max_lat: float | None = Query(default=None, ge=-90, le=90),
) -> BoundingBox | None:
    values = (min_lon, min_lat, max_lon, max_lat)
    if all(value is None for value in values):
        return None
    if any(value is None for value in values):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide min_lon, min_lat, max_lon and max_lat together.",
        )
    assert min_lon is not None and min_lat is not None
    assert max_lon is not None and max_lat is not None
    if min_lon >= max_lon or min_lat >= max_lat:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Bounding box minimums must be less than maximums.",
        )
    return BoundingBox(
        min_lon=min_lon,
        min_lat=min_lat,
        max_lon=max_lon,
        max_lat=max_lat,
    )


@router.post(
    "",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(require_csrf),
        Depends(enforce_report_rate_limit),
    ],
)
async def create_report(
    payload: ReportCreateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ReportResponse:
    try:
        report = await report_service.create_report(session, current_user, payload)
    except report_service.CategoryNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Category not found.",
        )
    return await _single_response(session, report, current_user)


@router.get("", response_model=PaginatedReportsResponse)
async def list_reports(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    category_id: uuid.UUID | None = None,
    severity: Severity | None = None,
    status_filter: VerificationStatus | None = Query(default=None, alias="status"),
    active_only: bool = Query(default=True),
    bbox: BoundingBox | None = Depends(get_bounding_box),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedReportsResponse:
    items, total = await report_service.list_reports(
        session,
        page=page,
        page_size=page_size,
        category_id=category_id,
        severity=severity,
        status=status_filter,
        bbox=bbox,
        active_only=active_only,
    )
    return await _paginated_response(
        session, items, total, page, page_size, current_user
    )


@router.get("/mine", response_model=PaginatedReportsResponse)
async def list_my_reports(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: VerificationStatus | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedReportsResponse:
    items, total = await report_service.list_reports(
        session,
        page=page,
        page_size=page_size,
        status=status_filter,
        active_only=False,
        reporter_id=current_user.id,
    )
    return await _paginated_response(
        session, items, total, page, page_size, current_user
    )


@router.get(
    "/duplicates",
    response_model=DuplicateReportListResponse,
    dependencies=[Depends(enforce_duplicate_check_rate_limit)],
)
async def find_duplicate_reports(
    category_id: uuid.UUID,
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    radius_m: int | None = Query(default=None, ge=1),
    exclude_report_id: uuid.UUID | None = None,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> DuplicateReportListResponse:
    try:
        return await duplicate_service.find_duplicates(
            session,
            category_id=category_id,
            latitude=latitude,
            longitude=longitude,
            radius_m=radius_m,
            exclude_report_id=exclude_report_id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )


@router.get("/{report_id}", response_model=ReportResponse)
async def get_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ReportResponse:
    try:
        report = await report_service.get_report_for_user(
            session, report_id, current_user
        )
    except report_service.ReportNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    return await _single_response(session, report, current_user)


@router.patch(
    "/{report_id}",
    response_model=ReportResponse,
    dependencies=[Depends(require_csrf)],
)
async def update_report(
    report_id: uuid.UUID,
    payload: ReportUpdateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ReportResponse:
    try:
        report = await report_service.update_report(
            session, report_id, current_user, payload
        )
    except report_service.ReportNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    except report_service.ReportForbiddenError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to change this report.",
        )
    except report_service.CategoryNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Category not found.",
        )
    return await _single_response(session, report, current_user)


@router.delete(
    "/{report_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageBackend = Depends(get_storage),
) -> None:
    try:
        await report_service.delete_report(
            session, report_id, current_user, storage
        )
    except report_service.ReportNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    except report_service.ReportForbiddenError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to change this report.",
        )


@router.post(
    "/{report_id}/verifications",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(require_csrf),
        Depends(enforce_verification_rate_limit),
    ],
)
async def submit_verification(
    report_id: uuid.UUID,
    payload: VerificationSubmitRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ReportResponse:
    try:
        report, _ = await verification_service.submit_verification(
            session, report_id, current_user, payload
        )
    except report_service.ReportNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    except verification_service.SelfVerificationError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot verify your own report.",
        )
    except verification_service.DuplicateVerificationError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have an active verification for this report.",
        )
    except verification_service.ReactivationRequiredError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This report is expired or rejected. Send reactivate=true "
                "with a confirmation to reactivate it."
            ),
        )
    except verification_service.ReactivationActionError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only a confirmation can reactivate a report.",
        )
    except verification_service.VerificationCooldownError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Verification cooldown is active. Try again later.",
            headers={"Retry-After": str(exc.retry_after)},
        )
    return await _single_response(session, report, current_user)


@router.get(
    "/{report_id}/verifications",
    response_model=list[VerificationHistoryItem],
)
async def list_verifications(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[VerificationHistoryItem]:
    try:
        report = await report_service.get_report_for_user(
            session, report_id, current_user
        )
    except report_service.ReportNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    return verification_service.history_response(report.verifications)


@router.put(
    "/{report_id}/vote",
    response_model=VoteSummary,
    dependencies=[
        Depends(require_csrf),
        Depends(enforce_vote_rate_limit),
    ],
)
async def set_vote(
    report_id: uuid.UUID,
    payload: VoteRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> VoteSummary:
    try:
        return await vote_service.set_vote(
            session, report_id, current_user, payload.vote
        )
    except report_service.ReportNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    except vote_service.SelfVoteError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot vote on your own report.",
        )
    except vote_service.VoteTargetStateError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Voting is only allowed on active reports.",
        )


@router.delete(
    "/{report_id}/vote",
    response_model=VoteSummary,
    dependencies=[
        Depends(require_csrf),
        Depends(enforce_vote_rate_limit),
    ],
)
async def remove_vote(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> VoteSummary:
    try:
        return await vote_service.remove_vote(session, report_id, current_user)
    except report_service.ReportNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )


@router.post(
    "/{report_id}/images",
    response_model=list[ReportImageResponse],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def upload_report_images(
    report_id: uuid.UUID,
    files: list[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageBackend = Depends(get_storage),
) -> list[ReportImageResponse]:
    try:
        images = await report_service.add_images(
            session, report_id, current_user, files, storage
        )
    except report_service.ReportNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    except report_service.ReportForbiddenError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to change this report.",
        )
    except report_service.UnsupportedImageTypeError:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only JPEG, PNG and WebP images are allowed.",
        )
    except report_service.ImageTooLargeError:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Each image must be 5 MB or smaller.",
        )
    except report_service.TooManyImagesError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This report has reached the maximum number of images.",
        )
    except report_service.InvalidImageError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc) or "The file is not a valid image.",
        )
    return [report_service.image_response(report_id, image) for image in images]


@router.post(
    "/{report_id}/images/{image_id}/analyze",
    response_model=ImageAnalysisResponse,
    dependencies=[Depends(require_csrf)],
)
async def analyze_report_image(
    report_id: uuid.UUID,
    image_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageBackend = Depends(get_storage),
    detector: Detector = Depends(get_detector),
) -> ImageAnalysisResponse:
    try:
        analysis = await detection_service.analyze_image(
            session, report_id, image_id, current_user, storage, detector
        )
    except report_service.ReportNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )
    except report_service.ImageNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Image not found.",
        )
    except report_service.ReportForbiddenError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to change this report.",
        )
    except (DetectorUnavailableError, ClassMapConfigError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI detection is not available.",
        )
    except detection_service.ImageAnalysisInputError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc) or "The image could not be analyzed.",
        )
    except DetectionFailedError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="AI analysis failed.",
        )
    return image_analysis_response(analysis)


@router.get("/{report_id}/images/{image_id}")
async def get_report_image(
    report_id: uuid.UUID,
    image_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageBackend = Depends(get_storage),
) -> Response:
    try:
        data, media_type = await report_service.get_report_image(
            session, report_id, image_id, current_user, storage
        )
    except (
        report_service.ReportNotFoundError,
        report_service.ImageNotFoundError,
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Image not found.",
        )
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Cache-Control": "private, max-age=3600",
            "X-Content-Type-Options": "nosniff",
        },
    )
