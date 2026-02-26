"""Dependency injection for FastAPI routes."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.metadata_dependencies import get_audit_metadata
from core.request_context import AuditableMetadata
from core.security import decode_token, get_current_user
from modules.auth.schemas.auth_schema import UserResponse
from modules.auth.services import authorization_service
from modules.auth.utilities.audit.audit_logger import create_audit_logger
from services.agent_service import AgentService


def get_agent_service(request: Request) -> AgentService:
    """
    Get the agent service instance from app state.
    Returns:
        AgentService: Initialized agent service
    Raises:
        HTTPException: If service is not initialized
    """
    if not getattr(request.app.state, "agent_initialized", False):
        logger.error("Agent service not initialized")
        raise HTTPException(
            status_code=503,
            detail="AI agents are still initializing. Please try again in a moment.",
        )

    return request.app.state.agent_service


async def require_permission(
    permission: str,
    current_user: UserResponse = Depends(get_current_user),
    audit: AuditableMetadata = Depends(get_audit_metadata),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """
    Dependency that checks if current user has the required permission.

    Args:
        permission: Permission string (e.g., 'read:conversation:owned')
        request: FastAPI request object
        current_user: Current authenticated user
        db: Database session

    Returns:
        Current user if they have permission

    Raises:
        HTTPException: If permission is denied
    """
    audit_logger = create_audit_logger(db)

    # Use audit metadata for logging
    request_info = audit.dict()

    try:
        has_perm = await authorization_service.has_permission(
            user_id=current_user.id, permission=permission, db=db
        )

        # Log the permission check
        await audit_logger.log_permission_check(
            user_id=current_user.id,
            permission=permission,
            granted=has_perm,
            resource_type=None,  # Can be overridden by specific routes
            resource_id=None,
            request_info=request_info,
        )

        if not has_perm:
            logger.warning(f"Permission denied: User {current_user.id} lacks {permission}")
            raise HTTPException(status_code=403, detail=f"Insufficient permissions: {permission}")

        return current_user

    except Exception as e:
        # Log failed permission check
        await audit_logger.log_permission_check(
            user_id=current_user.id,
            permission=permission,
            granted=False,
            reason=str(e),
            request_info=request_info,
        )
        raise


async def require_admin(
    current_user: UserResponse = Depends(get_current_user),
    audit: AuditableMetadata = Depends(get_audit_metadata),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """
    Dependency that requires admin role.

    Args:
        request: FastAPI request object
        current_user: Current authenticated user
        db: Database session

    Returns:
        Current user if they are admin

    Raises:
        HTTPException: If user is not admin
    """
    audit_logger = create_audit_logger(db)

    request_info = audit.dict()

    try:
        is_admin = await authorization_service.is_user_admin(current_user.id, db)

        await audit_logger.log_permission_check(
            user_id=current_user.id,
            permission="admin:access:all",
            granted=is_admin,
            reason="Admin role check",
            request_info=request_info,
        )

        if not is_admin:
            logger.warning(f"Admin access denied: User {current_user.id}")
            raise HTTPException(status_code=403, detail="Admin access required")

        return current_user

    except Exception as e:
        await audit_logger.log_permission_check(
            user_id=current_user.id,
            permission="admin:access:all",
            granted=False,
            reason=str(e),
            request_info=request_info,
        )
        raise


# Type aliases for dependency injection
AgentServiceDep = Annotated[AgentService, Depends(get_agent_service)]
CurrentUser = Annotated[UserResponse, Depends(get_current_user)]


def create_permission_dependency(permission: str):
    """
    Factory function to create a permission dependency for a specific permission.

    This functional approach creates a FastAPI dependency that checks for a specific permission
    without needing to create a class.

    Args:
        permission: Permission string (e.g., 'read:conversation:owned')

    Returns:
        A FastAPI Depends instance that enforces the permission

    Example:
        @router.get("/resource")
        async def get_resource(
            user: Annotated[UserResponse, Depends(create_permission_dependency("read:resource:owned"))]
        ):
            return {"user": user}
    """

    async def check_permission(
        current_user: UserResponse = Depends(get_current_user),
        audit: AuditableMetadata = Depends(get_audit_metadata),
        db: AsyncSession = Depends(get_db),
    ) -> UserResponse:
        return await require_permission(
            permission=permission, current_user=current_user, audit=audit, db=db
        )

    return check_permission


def PermissionDep(permission: str):
    """
    Convenience wrapper for creating permission dependencies.

    Functional approach that can be used in route decorators.

    Args:
        permission: Permission string (e.g., 'read:conversation:owned')

    Returns:
        A Depends instance for the permission

    Example:
        @router.get("/resource")
        async def get_resource(user = Depends(PermissionDep("read:resource:owned"))):
            return {"user": user}
    """
    return Depends(create_permission_dependency(permission))


async def get_current_user_with_status_check(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """
    Get current user with comprehensive status checks.

    Validates:
    - User is authenticated
    - User is not blocked
    - User is not rejected
    - User is approved or is superuser

    This dependency combines auth validation with status enforcement.
    """
    from modules.auth.models import ApprovalStatus, User

    access_token = request.cookies.get("access_token")

    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_token(access_token)

    token_type = payload.get("type")
    if token_type != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user = await db.get(User, int(user_id))
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if user.is_active is False:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is inactive",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Check if user is blocked
        if getattr(user, "is_blocked", False):
            try:
                from modules.auth.utilities.audit.audit_logger import create_audit_logger

                audit_logger = create_audit_logger(db)
                await audit_logger.log_security_event(
                    user_id=user.id,
                    event_type="blocked_user_access_attempt",
                    severity="high",
                    description=f"Blocked user {user.id} attempted to access protected resource",
                )
            except Exception:
                pass

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is blocked",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Check approval status
        approval_status = getattr(user, "approval_status", ApprovalStatus.PENDING.value)

        if approval_status == ApprovalStatus.REJECTED.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account has been rejected",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if approval_status == ApprovalStatus.PENDING.value and not user.is_superuser:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is pending approval",
                headers={"WWW-Authenticate": "Bearer"},
            )

        return UserResponse.model_validate(user)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID in token",
            headers={"WWW-Authenticate": "Bearer"},
        )


# Common permission dependencies
AdminUser = Annotated[UserResponse, Depends(require_admin)]

# Current user with full status checks (approved users only)
CurrentUserWithStatusCheck = Annotated[UserResponse, Depends(get_current_user_with_status_check)]
