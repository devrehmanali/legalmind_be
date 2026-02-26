"""
Enhanced dependency injection with proper separation of concerns.

Architecture:
- Authentication: get_current_user (extracts & validates JWT)
- Role Dependency: require_role (checks if user has specific role)
- Permission Dependency: require_permission (checks if user has specific permission)
- ABAC Processing: Happens in service layer using policy_engine
"""

from typing import Annotated, Callable

from fastapi import Depends, HTTPException
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.metadata_dependencies import get_audit_metadata
from core.request_context import AuditableMetadata
from core.security import get_current_user
from modules.auth.schemas.auth_schema import UserResponse
from modules.auth.services import authorization_service
from modules.auth.utilities.audit.audit_logger import create_audit_logger

# ============================================================================
# DEPENDENCY 1: ROLE-BASED ACCESS CONTROL (RBAC)
# ============================================================================


async def require_role(
    required_role: str,
    current_user: UserResponse = Depends(get_current_user),
    audit: AuditableMetadata = Depends(get_audit_metadata),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """
    Dependency that checks if current user has the required role.

    This is for simple role-based checks at route level.

    Args:
        required_role: Role name (e.g., 'admin', 'moderator')
        current_user: Current authenticated user
        audit: Request audit metadata
        db: Database session

    Returns:
        Current user if they have the role

    Raises:
        HTTPException 403: If user doesn't have the role

    Example:
        @router.get("/admin/panel")
        async def admin_panel(user = Depends(require_role("admin"))):
            return {"message": "Admin area"}
    """
    audit_logger = create_audit_logger(db)
    request_info = audit.dict()

    try:
        # Get user roles
        user_roles = await authorization_service.get_user_roles(current_user.id, db)
        user_role_names = {role.name for role in user_roles}

        has_role = required_role in user_role_names

        # Log role check
        await audit_logger.log_permission_check(
            user_id=current_user.id,
            permission=f"role:{required_role}",
            granted=has_role,
            reason=f"Role check for '{required_role}'",
            request_info=request_info,
        )

        if not has_role:
            logger.warning(
                f"Role denied: User {current_user.id} lacks role '{required_role}'. "
                f"Has roles: {user_role_names}"
            )
            raise HTTPException(
                status_code=403,
                detail=f"This action requires '{required_role}' role",
            )

        return current_user

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Role check failed: {str(e)}")
        await audit_logger.log_permission_check(
            user_id=current_user.id,
            permission=f"role:{required_role}",
            granted=False,
            reason=str(e),
            request_info=request_info,
        )
        raise HTTPException(status_code=500, detail="Authorization check failed")


async def require_any_role(
    required_roles: list[str],
    current_user: UserResponse = Depends(get_current_user),
    audit: AuditableMetadata = Depends(get_audit_metadata),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """
    Dependency that checks if user has ANY of the required roles.

    Args:
        required_roles: List of role names
        current_user: Current authenticated user
        audit: Request audit metadata
        db: Database session

    Returns:
        Current user if they have any of the roles

    Raises:
        HTTPException 403: If user has none of the roles
    """
    audit_logger = create_audit_logger(db)
    request_info = audit.dict()

    try:
        user_roles = await authorization_service.get_user_roles(current_user.id, db)
        user_role_names = {role.name for role in user_roles}

        has_any = bool(user_role_names & set(required_roles))

        await audit_logger.log_permission_check(
            user_id=current_user.id,
            permission=f"role:{','.join(required_roles)}",
            granted=has_any,
            reason=f"Role check for any of {required_roles}",
            request_info=request_info,
        )

        if not has_any:
            logger.warning(
                f"Role denied: User {current_user.id} lacks any of {required_roles}. "
                f"Has roles: {user_role_names}"
            )
            raise HTTPException(
                status_code=403,
                detail=f"This action requires one of: {', '.join(required_roles)}",
            )

        return current_user

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Role check failed: {str(e)}")
        raise HTTPException(status_code=500, detail="Authorization check failed")


# ============================================================================
# DEPENDENCY 2: PERMISSION-BASED ACCESS CONTROL (PBAC)
# ============================================================================


async def require_permission(
    required_permission: str,
    current_user: UserResponse = Depends(get_current_user),
    audit: AuditableMetadata = Depends(get_audit_metadata),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """
    Dependency that checks if current user has the required permission.

    This is for granular permission checks at route level.

    Args:
        required_permission: Permission string (e.g., 'read:conversation:owned',
                            'update:role:all')
        current_user: Current authenticated user
        audit: Request audit metadata
        db: Database session

    Returns:
        Current user if they have the permission

    Raises:
        HTTPException 403: If user doesn't have the permission

    Example:
        @router.post("/assign-roles")
        async def assign_roles(user = Depends(require_permission("assign:role:all"))):
            return {"message": "Assigned role"}
    """
    audit_logger = create_audit_logger(db)
    request_info = audit.dict()

    try:
        has_perm = await authorization_service.has_permission(
            user_id=current_user.id,
            permission=required_permission,
            db=db,
            check_admin_override=True,  # Admins bypass permission checks
        )

        # Log permission check
        await audit_logger.log_permission_check(
            user_id=current_user.id,
            permission=required_permission,
            granted=has_perm,
            request_info=request_info,
        )

        if not has_perm:
            logger.warning(
                f"Permission denied: User {current_user.id} lacks permission '{required_permission}'"
            )
            raise HTTPException(
                status_code=403,
                detail=f"Insufficient permissions: {required_permission}",
            )

        return current_user

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Permission check failed: {str(e)}")
        await audit_logger.log_permission_check(
            user_id=current_user.id,
            permission=required_permission,
            granted=False,
            reason=str(e),
            request_info=request_info,
        )
        raise HTTPException(status_code=500, detail="Authorization check failed")


async def require_any_permission(
    required_permissions: list[str],
    current_user: UserResponse = Depends(get_current_user),
    audit: AuditableMetadata = Depends(get_audit_metadata),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """
    Dependency that checks if user has ANY of the required permissions.

    Args:
        required_permissions: List of permission strings
        current_user: Current authenticated user
        audit: Request audit metadata
        db: Database session

    Returns:
        Current user if they have any of the permissions
    """
    audit_logger = create_audit_logger(db)
    request_info = audit.dict()

    try:
        user_perms = await authorization_service.get_user_permissions(
            user_id=current_user.id,
            db=db,
            use_cache=True,
        )

        has_any = bool(user_perms & set(required_permissions))

        await audit_logger.log_permission_check(
            user_id=current_user.id,
            permission=f"{','.join(required_permissions)}",
            granted=has_any,
            reason=f"Any permission check for {required_permissions}",
            request_info=request_info,
        )

        if not has_any:
            logger.warning(
                f"Permission denied: User {current_user.id} lacks any of {required_permissions}"
            )
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions",
            )

        return current_user

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Permission check failed: {str(e)}")
        raise HTTPException(status_code=500, detail="Authorization check failed")


# ============================================================================
# FACTORY FUNCTIONS FOR DYNAMIC DEPENDENCIES
# ============================================================================


def create_role_dependency(required_role: str) -> Callable:
    """
    Factory function to create a role dependency for a specific role.

    Example:
        admin_required = create_role_dependency("admin")

        @router.get("/admin-panel")
        async def panel(user: Annotated[UserResponse, Depends(admin_required)]):
            return {"message": "Admin area"}
    """

    async def check_role(
        current_user: UserResponse = Depends(get_current_user),
        audit: AuditableMetadata = Depends(get_audit_metadata),
        db: AsyncSession = Depends(get_db),
    ) -> UserResponse:
        return await require_role(required_role, current_user, audit, db)

    return check_role


def create_permission_dependency(required_permission: str) -> Callable:
    """
    Factory function to create a permission dependency for a specific permission.

    Example:
        assign_roles_perm = create_permission_dependency("assign:role:all")

        @router.post("/roles")
        async def assign(user: Annotated[UserResponse, Depends(assign_roles_perm)]):
            return {"message": "Role assigned"}
    """

    async def check_permission(
        current_user: UserResponse = Depends(get_current_user),
        audit: AuditableMetadata = Depends(get_audit_metadata),
        db: AsyncSession = Depends(get_db),
    ) -> UserResponse:
        return await require_permission(required_permission, current_user, audit, db)

    return check_permission


# ============================================================================
# CONVENIENCE WRAPPERS FOR COMMON USE CASES
# ============================================================================


def RoleDep(role: str):
    """
    Convenience wrapper for role dependencies.

    Example:
        @router.delete("/user/{user_id}")
        async def delete_user(user = Depends(RoleDep("admin"))):
            ...
    """
    return Depends(create_role_dependency(role))


def PermissionDep(permission: str):
    """
    Convenience wrapper for permission dependencies.

    Example:
        @router.post("/roles")
        async def assign_role(user = Depends(PermissionDep("assign:role:all"))):
            ...
    """
    return Depends(create_permission_dependency(permission))


# ============================================================================
# TYPE ALIASES FOR CLEANER TYPE HINTS
# ============================================================================

AuthenticatedUser = Annotated[UserResponse, Depends(get_current_user)]
AdminUser = Annotated[UserResponse, Depends(create_role_dependency("admin"))]
ModeratorUser = Annotated[UserResponse, Depends(create_role_dependency("moderator"))]
