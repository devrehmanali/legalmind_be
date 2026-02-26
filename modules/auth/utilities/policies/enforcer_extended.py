"""
Extended policy enforcement for role-based and permission-based access control.
Provides functional wrappers for comprehensive RBAC/ABAC checks across all endpoints.
"""

from typing import Optional

from fastapi import HTTPException, status
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from modules.auth.utilities.policies.policy_enforcer import enforce_policy


async def check_user_role(
    user_id: int,
    required_role: str,
    db: AsyncSession,
) -> bool:
    """
    Check if user has a specific role.

    Args:
        user_id: User ID to check
        required_role: Role name required
        db: Database session

    Returns:
        True if user has role, False otherwise
    """
    try:
        from modules.auth.models import User

        user = await db.get(User, user_id)
        if not user:
            return False

        if hasattr(user, "active_roles"):
            role_names = [r.name for r in user.active_roles]
            return required_role in role_names

        return False
    except Exception as e:
        logger.error(f"Role check error: {e}")
        return False


async def check_user_permission(
    user_id: int,
    required_permission: str,
    db: AsyncSession,
) -> bool:
    """
    Check if user has a specific permission.

    Args:
        user_id: User ID to check
        required_permission: Permission string (e.g., "read:user:all")
        db: Database session

    Returns:
        True if user has permission, False otherwise
    """
    try:
        from modules.auth.models import User

        user = await db.get(User, user_id)
        if not user:
            return False

        if hasattr(user, "get_permissions"):
            permissions = await user.get_permissions(db)
            full_perm_strings = [f"{p.action}:{p.resource}:{p.scope}" for p in permissions]
            return required_permission in full_perm_strings

        return False
    except Exception as e:
        logger.error(f"Permission check error: {e}")
        return False


async def enforce_role_permission(
    user_id: int,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    required_permission: Optional[str] = None,
    db: Optional[AsyncSession] = None,
) -> None:
    """
    Enforce both policy AND permission check.
    Use for routes that require specific permissions (RBAC+ABAC).

    Args:
        user_id: User ID
        action: Action being performed
        resource_type: Type of resource
        resource_id: Resource ID (optional)
        required_permission: Permission string (e.g., "manage:user:all") - if provided, checks this permission
        db: Database session

    Raises:
        HTTPException: 403 if policy or permission denied
    """
    # First check ABAC policy
    await enforce_policy(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        db=db,
    )

    # Then check RBAC permission if required
    if required_permission and db:
        has_permission = await check_user_permission(user_id, required_permission, db)
        if not has_permission:
            logger.warning(f"Permission denied: user={user_id}, required={required_permission}")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {required_permission} required",
            )


async def enforce_admin_only(
    user_id: int,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    db: Optional[AsyncSession] = None,
) -> None:
    """
    Enforce that user is admin and can perform action.

    Args:
        user_id: User ID
        action: Action being performed
        resource_type: Type of resource
        resource_id: Resource ID
        db: Database session

    Raises:
        HTTPException: 403 if user is not admin or policy denies
    """
    try:
        from modules.auth.models import User

        user = await db.get(User, user_id) if db else None
        if not user or not getattr(user, "has_admin_role", False):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Admin access required",
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Admin check failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access check failed",
        )

    # Then enforce policy
    await enforce_policy(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        db=db,
    )


async def enforce_user_action(
    user_id: int,
    action: str,
    target_user_id: int,
    db: Optional[AsyncSession] = None,
) -> None:
    """
    Enforce user can perform action on target user (self or admin).
    Prevents users from performing admin actions on others unless they're admin.

    Args:
        user_id: User performing action
        action: Action type (read, update, delete, etc.)
        target_user_id: User being acted upon
        db: Database session

    Raises:
        HTTPException: 403 if not allowed
    """
    # Allow users to perform actions on themselves
    if user_id == target_user_id:
        await enforce_policy(
            user_id=user_id,
            action=action,
            resource_type="user",
            resource_id=str(target_user_id),
            resource_owner_id=target_user_id,
            db=db,
        )
        return

    # For other users, require admin
    await enforce_admin_only(
        user_id=user_id,
        action=action,
        resource_type="user",
        resource_id=str(target_user_id),
        db=db,
    )


async def enforce_owned_resource(
    user_id: int,
    action: str,
    resource_type: str,
    resource_id: str,
    resource_owner_id: Optional[int] = None,
    allow_admin_override: bool = True,
    db: Optional[AsyncSession] = None,
) -> None:
    """
    Enforce access to owned resource.
    User must own the resource or be admin.

    Args:
        user_id: User ID
        action: Action (read, update, delete)
        resource_type: Resource type
        resource_id: Resource ID
        resource_owner_id: ID of resource owner
        allow_admin_override: If True, admins bypass ownership check
        db: Database session

    Raises:
        HTTPException: 403 if not owner or admin
    """
    # Check owner
    if resource_owner_id and resource_owner_id == user_id:
        await enforce_policy(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            resource_owner_id=resource_owner_id,
            db=db,
        )
        return

    # Check admin
    if allow_admin_override and db:
        try:
            from modules.auth.models import User

            user = await db.get(User, user_id)
            if user and getattr(user, "has_admin_role", False):
                await enforce_policy(
                    user_id=user_id,
                    action=action,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    db=db,
                )
                return
        except Exception as e:
            logger.error(f"Admin override check failed: {e}")

    # Deny
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Access denied to {resource_type} {resource_id}. Must be owner or admin.",
    )


async def enforce_bulk_operation(
    user_id: int,
    action: str,
    resource_type: str,
    db: Optional[AsyncSession] = None,
) -> None:
    """
    Enforce policy for bulk operations (e.g., bulk assign roles).

    Args:
        user_id: User performing operation
        action: Bulk action (e.g., "bulk_assign")
        resource_type: Resource type (e.g., "user", "role")
        db: Database session

    Raises:
        HTTPException: 403 if not allowed
    """
    await enforce_admin_only(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        db=db,
    )


async def log_policy_decision(
    user_id: int,
    action: str,
    resource_type: str,
    resource_id: Optional[str],
    decision: str,
    reason: str,
) -> None:
    """
    Log policy decisions for audit trail.

    Args:
        user_id: User ID
        action: Action performed
        resource_type: Resource type
        resource_id: Resource ID
        decision: ALLOW/DENY
        reason: Reason for decision
    """
    logger.info(
        f"Policy decision: {decision} | user={user_id}, action={action}, "
        f"resource={resource_type}/{resource_id}, reason={reason}"
    )
