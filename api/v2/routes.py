"""V2 API Routes Aggregator - Future API version with new features."""

from fastapi import APIRouter

# Import all v2 endpoint routers (currently same as v1, can diverge in future)
from modules.auth.api.auth_route import router as auth_router
from modules.chat.api.chat_route import router as chat_router
from modules.documents.api.documents_route import router as documents_router
from modules.history.api.history_route import router as history_router

# Create v2 aggregator router
router = APIRouter()

# Include all v2 endpoints with appropriate prefixes
router.include_router(auth_router, prefix="/auth", tags=["AuthN"])
router.include_router(chat_router, prefix="/chat", tags=["Chat"])
router.include_router(history_router, prefix="/history", tags=["History"])
router.include_router(documents_router, prefix="/documents", tags=["Documents"])

__all__ = ["router"]
