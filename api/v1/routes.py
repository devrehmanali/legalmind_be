"""V1 API Routes Aggregator - FastAPI standard for API versioning."""

from fastapi import APIRouter

from modules.audit.api.audit_route import router as audit_router

# Import all v1 endpoint routers
from modules.auth.api.admin_route import router as admin_router
from modules.auth.api.auth_route import router as auth_router
from modules.auth.api.authorization_route import router as authorization_router
from modules.auth.api.permission_route import router as permission_router
from modules.auth.api.role_assignment_route import router as role_assignment_router
from modules.auth.api.role_route import router as role_router
from modules.auth.api.user_blocking_route import router as user_blocking_router
from modules.auth.api.user_management_route import router as user_management_router
from modules.chat.api.chat_route import router as chat_router
from modules.documents.api.documents_route import router as documents_router
from modules.history.api.history_route import router as history_router

# NOTE: removed legacy agent and research routers — functionality retained in chat/websocket and documents modules

# Create v1 aggregator router
router = APIRouter()

# Include all v1 endpoints with appropriate prefixes
router.include_router(auth_router, prefix="/auth", tags=["AuthN"])
router.include_router(authorization_router, prefix="/auth", tags=["AuthZ"])
router.include_router(admin_router, prefix="/admin", tags=["Admin"])
router.include_router(permission_router, prefix="/admin/permissions", tags=["Permissions"])
router.include_router(role_router, prefix="/admin/roles", tags=["Roles"])
router.include_router(role_assignment_router, prefix="/admin/users", tags=["User Roles"])
router.include_router(user_management_router, prefix="/admin/users", tags=["User Management"])
router.include_router(user_blocking_router, prefix="/admin/users/blocked", tags=["User Blocking"])
router.include_router(chat_router, prefix="/chat", tags=["Chat"])
router.include_router(history_router, prefix="/history", tags=["History"])
router.include_router(documents_router, tags=["Documents"])
router.include_router(audit_router, tags=["Audit"])

__all__ = ["router"]
