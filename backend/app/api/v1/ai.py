from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.models import User
from app.schemas.detection import AiCapabilitiesResponse
from app.services.detection import analysis as detection_service

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/capabilities", response_model=AiCapabilitiesResponse)
async def get_ai_capabilities(
    _: User = Depends(get_current_user),
) -> AiCapabilitiesResponse:
    return detection_service.capabilities(get_settings())
