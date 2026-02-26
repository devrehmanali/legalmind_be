"""Dependency injection for FastAPI routes."""

from typing import Annotated, Optional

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

# ============================================================================
# NEW POLICY-ENGINE-BASED DEPENDENCIES (Recommended for new routes)
# ============================================================================


async def require_permission_policy(
    permission: str,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    current_user: UserResponse = Depends(get_current_user),
    audit: AuditableMetadata = Depends(get_audit_metadata),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """
    Policy-engine-based permission enforcement.
    Uses the ABAC policy engine to validate access.

    THIS IS THE RECOMMENDED approach for new routes.

    Args:
        permission: Permission string (e.g., 'read:documents:owned')
        resource_type: Type of resource being accessed
        resource_id: ID of resource being accessed
        current_user: Current authenticated user
        audit: Audit metadata
        db: Database session

    Returns:
        Current user if authorized

    Raises:
        HTTPException: 403 if permission denied
    """
    from modules.auth.utilities.policies.policy_enforcer import enforce_policy

    audit_logger = create_audit_logger(db)
    request_info = audit.dict()

    try:
        # Use policy engine with required permission
        await enforce_policy(
            user_id=current_user.id,
            action=permission.split(":")[0] if ":" in permission else "access",
            resource_type=resource_type or "resource",
            resource_id=resource_id,
            db=db,
            required_permission=permission,
        )

        # Log successful check
        await audit_logger.log_permission_check(
            user_id=current_user.id,
            permission=permission,
            granted=True,
            resource_type=resource_type,
            resource_id=resource_id,
            request_info=request_info,
        )

        return current_user

    except HTTPException as e:
        # Log failed check
        await audit_logger.log_permission_check(
            user_id=current_user.id,
            permission=permission,
            granted=False,
            reason=str(e.detail),
            resource_type=resource_type,
            resource_id=resource_id,
            request_info=request_info,
        )
        raise

    except Exception as e:
        logger.error(f"Policy enforcement error: {e}")
        await audit_logger.log_permission_check(
            user_id=current_user.id,
            permission=permission,
            granted=False,
            reason=str(e),
            request_info=request_info,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Policy enforcement failed: {str(e)}",
        )


async def require_admin_policy(
    current_user: UserResponse = Depends(get_current_user),
    audit: AuditableMetadata = Depends(get_audit_metadata),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """
    Policy-engine-based admin enforcement.
    Uses the ABAC policy engine with admin override policy.

    **NOTE:** do not rely on ``Depends(require_admin_policy)`` in route
    signatures.  Instead invoke this helper or a direct
    ``enforce_policy`` call inside the route or service when you need to
    validate administrative access.  The wrapper exists for legacy
    compatibility and for cases where you might want to apply the same
    logic programmatically.

    Args:
        current_user: Current authenticated user
        audit: Audit metadata
        db: Database session

    Returns:
        Current user if they are admin

    Raises:
        HTTPException: 403 if not admin
    """
    from modules.auth.utilities.policies.policy_enforcer import enforce_policy

    audit_logger = create_audit_logger(db)
    request_info = audit.dict()

    try:
        # Check admin role
        is_admin = await authorization_service.is_user_admin(current_user.id, db)

        if not is_admin:
            logger.warning(f"Admin access denied: User {current_user.id}")
            await audit_logger.log_permission_check(
                user_id=current_user.id,
                permission="admin:access:all",
                granted=False,
                reason="User is not admin",
                request_info=request_info,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Admin access required",
            )

        # Use policy engine for final validation
        await enforce_policy(
            user_id=current_user.id,
            action="admin",
            resource_type="admin",
            db=db,
        )

        await audit_logger.log_permission_check(
            user_id=current_user.id,
            permission="admin:access:all",
            granted=True,
            reason="Admin access granted",
            request_info=request_info,
        )

        return current_user

    except HTTPException:
        raise

    except Exception as e:
        logger.error(f"Admin policy enforcement error: {e}")
        await audit_logger.log_permission_check(
            user_id=current_user.id,
            permission="admin:access:all",
            granted=False,
            reason=str(e),
            request_info=request_info,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access check failed",
        )


def create_permission_dependency_policy(
    permission: str,
    resource_type: Optional[str] = None,
    resource_id_param: Optional[str] = None,
):
    """
    Factory function to create a policy-based permission dependency.

    **DEPRECATED:** Rather than wrapping a route parameter in a
    FastAPI dependency, call the policy engine directly via
    :func:`~modules.auth.utilities.policies.policy_enforcer.enforce_policy`
    (or use service helpers) inside your route or service logic.  This
    makes permission checks easier to reuse, test, and reason about.

    Args:
        permission: Permission string (e.g., 'read:documents:owned')
        resource_type: Type of resource
        resource_id_param: Path parameter name for resource ID

    Returns:
        A FastAPI Depends instance that enforces the permission using the policy engine

    Example (legacy):
        @router.get("/documents/{doc_id}")
        async def get_document(
            doc_id: int,
            user: Annotated[UserResponse, Depends(
                create_permission_dependency_policy(
                    "read:documents:owned",
                    "documents",
                    "doc_id"
                )
            )],
            db: AsyncSession = Depends(get_db),
        ):
            return {"document": doc_id}

    Instead, perform an explicit check:

        await enforce_policy(
            user_id=current_user.id,
            action="read",
            resource_type="documents",
            resource_id=str(doc_id),
            db=db,
            required_permission="read:documents:owned",
        )
    """

    async def check_permission_policy(
        current_user: UserResponse = Depends(get_current_user),
        audit: AuditableMetadata = Depends(get_audit_metadata),
        db: AsyncSession = Depends(get_db),
        **kwargs,
    ) -> UserResponse:
        resource_id = kwargs.get(resource_id_param) if resource_id_param else None
        return await require_permission_policy(
            permission=permission,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id else None,
            current_user=current_user,
            audit=audit,
            db=db,
        )

    return check_permission_policy


def PermissionDepPolicy(
    permission: str,
    resource_type: Optional[str] = None,
    resource_id_param: Optional[str] = None,
):
    """
    Convenience wrapper for creating policy-based permission dependencies.

    **DEPRECATED:** routes should enforce permissions explicitly by invoking
    the policy engine (e.g. ``enforce_policy``) in the body or in service
    helpers.  Dependency-based enforcement makes it harder to audit and reuse
    checks outside of FastAPI parameters.

    Args:
        permission: Permission string (e.g., 'read:documents:owned')
        resource_type: Type of resource
        resource_id_param: Path parameter name for resource ID (optional)

    Returns:
        A Depends instance for the permission using the policy engine

    Example (legacy):
        @router.get("/documents")
        async def list_documents(
            user = Depends(PermissionDepPolicy("read:documents:owned", "documents"))
        ):
            return {"user": user}

    New style: call ``await enforce_policy(...)`` inside the route.
    """
    return Depends(
        create_permission_dependency_policy(
            permission=permission,
            resource_type=resource_type,
            resource_id_param=resource_id_param,
        )
    )


# Type alias for new policy-based admin dependency
AdminUserPolicy = Annotated[UserResponse, Depends(require_admin_policy)]