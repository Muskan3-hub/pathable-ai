from fastapi import APIRouter

from app.api.v1.accessibility import router as accessibility_router
from app.api.v1.admin import router as admin_router
from app.api.v1.ai import router as ai_router
from app.api.v1.auth import router as auth_router
from app.api.v1.categories import router as categories_router
from app.api.v1.geocoding import router as geocoding_router
from app.api.v1.map import router as map_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.reports import router as reports_router
from app.api.v1.routes import router as routes_router
from app.api.v1.users import router as users_router

api_router = APIRouter()
api_router.include_router(accessibility_router)
api_router.include_router(admin_router)
api_router.include_router(ai_router)
api_router.include_router(auth_router)
api_router.include_router(categories_router)
api_router.include_router(geocoding_router)
api_router.include_router(map_router)
api_router.include_router(notifications_router)
api_router.include_router(reports_router)
api_router.include_router(routes_router)
api_router.include_router(users_router)
