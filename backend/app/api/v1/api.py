from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.settings import router as settings_router
from app.api.v1.projects import router as projects_router
from app.api.v1.documents import router as documents_router
from app.api.v1.chat import router as chat_router
from app.api.v1.activities import router as activities_router
from app.api.v1.sessions import router as sessions_router
from app.api.v1.privacy import router as privacy_router

api_router = APIRouter()

# Include sub-routers
api_router.include_router(auth_router, prefix="/auth", tags=["auth"])
api_router.include_router(settings_router, prefix="/settings", tags=["settings"])
api_router.include_router(projects_router, prefix="/projects", tags=["projects"])
api_router.include_router(documents_router, prefix="/documents", tags=["documents"])
api_router.include_router(chat_router, prefix="/chat", tags=["chat"])
api_router.include_router(activities_router, prefix="/activities", tags=["activities"])
api_router.include_router(sessions_router, prefix="/sessions", tags=["sessions"])
api_router.include_router(privacy_router, prefix="/privacy", tags=["privacy"])
