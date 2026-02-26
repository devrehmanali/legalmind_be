"""
Authorization service for permission checking and role management.
Implements caching and admin override logic.
"""

from datetime import datetime, timezone
from typing import List, Set

from loguru import logger
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from commons.role_protection import ActionType, SelfActionException, check_self_action
from core.config import settings
from core.metrics_exporter import (
    authz_admin_actions,
    authz_failed_access,
    track_cache_operation,
    track_permission_check,
)
from core.redis import redis_client
from modules.auth.models.auth_model import Permission, Role, RolePermission, UserRole
from modules.auth.schemas.authorization_schema import (
    PermissionRead,
    RoleRead,
    UserRoleAssignRequest,
)
from modules.auth.utilities import cache_invalidator

# Cache TTL from settings
PERMISSION_CACHE_TTL = settings.permission_cache_ttl


async def get_user_permissions(user_id: int, db: AsyncSession, use_cache: bool = True) -> Set[str]:
    """
    Get all permissions for a user (from all their active roles).
    Returns set of permission strings like {'read:conversation:owned', ...}

    Uses Redis caching for performance.
    """
    cache_key = f"user:permissions:{user_id}"

    # Try cache first
    if use_cache and redis_client:
        cached = await redis_client.get(cache_key)
        if cached:
            track_cache_operation("get", "hit")
            return set(cached.split(","))

    # Load from database
    # Select distinct permission IDs first to avoid PostgreSQL json equality errors
    id_query = (
        select(Permission.id)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(UserRole, UserRole.role_id == RolePermission.role_id)
        .where(
            and_(
                UserRole.user_id == user_id,
                UserRole.is_active,
                UserRole.expires_at.is_(None) | (UserRole.expires_at > datetime.utcnow()),
            )
        )
        .distinct()
    )

    id_result = await db.execute(id_query)
    perm_ids = id_result.scalars().all()

    if not perm_ids:
        perm_strings = set()
    else:
        perm_query = select(Permission).where(Permission.id.in_(perm_ids))
        result = await db.execute(perm_query)
        permissions = result.scalars().all()
        # Convert to permission strings
        perm_strings = {perm.full_name for perm in permissions}

    # Cache result
    if redis_client and perm_strings:
        await redis_client.setex(cache_key, PERMISSION_CACHE_TTL, ",".join(perm_strings))
        track_cache_operation("set", "success")

    # Track cache miss if we got here
    if use_cache and redis_client:
        track_cache_operation("get", "miss")

    logger.debug(f"User {user_id} has permissions: {perm_strings}")
    return perm_strings


async def get_user_permissions_with_fallback(user_id: int, db: AsyncSession) -> set:
    """
    Get user permissions with cache-with-fallback strategy.

    This is the recommended method for policy enforcement:
    1. Try Redis cache first (fast, 5-min TTL)
    2. Fall back to database query if cache miss
    3. Log cache hit/miss for monitoring

    Args:
        user_id: User ID
        db: Database session

    Returns:
        Set of permission strings
    """
    cache_key = f"user:permissions:{user_id}"

    # Try cache first
    if redis_client:
        try:
            cached = await redis_client.get(cache_key)
            if cached:
                track_cache_operation("policy_decision", "cache_hit")
                logger.debug(f"Permission cache hit for user {user_id}")
                return set(cached.split(","))
        except Exception as e:
            logger.warning(f"Cache retrieval failed for user {user_id}: {e}")
            # Continue to database fallback

    # Cache miss or Redis unavailable - fetch from database
    track_cache_operation("policy_decision", "cache_miss")
    logger.debug(f"Permission cache miss for user {user_id}, querying database")

    return await get_user_permissions(user_id, db, use_cache=False)


async def has_permission(
    user_id: int, permission: str, db: AsyncSession, check_admin_override: bool = True
) -> bool:
    """
    Check if user has a specific permission.

    Args:
        user_id: User ID to check
        permission: Permission string (e.g., 'read:conversation:owned')
        db: Database session
        check_admin_override: Whether to allow admin override

    Returns:
        True if user has permission, False otherwise
    """
    import time

    start_time = time.time()

    try:
        # Admin override check
        if check_admin_override:
            is_admin = await is_user_admin(user_id, db)
            if is_admin:
                logger.debug(f"Admin override: User {user_id} granted permission {permission}")

                # Track admin override
                track_permission_check(permission, True, "admin")
                authz_admin_actions.labels(
                    action="permission_override", admin_user_id=str(user_id)
                ).inc()

                return True

        # Get user permissions
        user_permissions = await get_user_permissions(user_id, db)

        has_perm = permission in user_permissions
        logger.debug(
            f"Permission check: User {user_id}, Permission {permission}, Result: {has_perm}"
        )

        # Track permission check
        user_roles = await get_user_roles(user_id, db)
        primary_role = user_roles[0].name if user_roles else "unknown"
        track_permission_check(permission, has_perm, primary_role)

        if not has_perm:
            authz_failed_access.labels(
                resource_type=permission.split(":")[1] if ":" in permission else "unknown",
                reason="permission_denied",
            ).inc()

        return has_perm

    finally:
        # Track duration
        duration = time.time() - start_time
        from core.metrics_exporter import authz_check_duration

        authz_check_duration.labels(check_type="permission").observe(duration)


async def is_user_admin(user_id: int, db: AsyncSession) -> bool:
    """Check if user has admin role"""
    query = (
        select(UserRole)
        .join(Role, Role.id == UserRole.role_id)
        .where(
            and_(
                UserRole.user_id == user_id,
                UserRole.is_active,
                Role.name == "admin",
                UserRole.expires_at.is_(None) | (UserRole.expires_at > datetime.now(timezone.utc)),
            )
        )
    )

    result = await db.execute(query)
    admin_role = result.scalar_one_or_none()

    is_admin = admin_role is not None
    if is_admin:
        logger.debug(f"User {user_id} is admin")

    return is_admin


async def invalidate_user_permissions_cache(user_id: int):
    """Invalidate permission cache for a user"""
    await cache_invalidator.invalidate_user_authz(user_id)


async def assign_role_to_user(
    request: UserRoleAssignRequest, assigned_by: int, db: AsyncSession
) -> UserRole:
    """
    Assign a role to a user.

    Security: User cannot assign roles to themselves (prevents privilege escalation).

    Args:
        request: Assignment request
        assigned_by: User ID performing the assignment
        db: Database session

    Returns:
        Created UserRole instance

    Raises:
        SelfActionException: If assigned_by == request.user_id
    """
    # Security check: prevent self-assignment
    try:
        check_self_action(
            actor_id=assigned_by,
            target_id=request.user_id,
            action_type=ActionType.ASSIGN_ROLE,
            allow_self=False,
        )
    except SelfActionException as e:
        logger.warning(f"Role assignment denied: {str(e)}")
        raise

    # Check if assignment already exists
    query = select(UserRole).where(
        and_(
            UserRole.user_id == request.user_id,
            UserRole.role_id == request.role_id,
            UserRole.is_active,
        )
    )

    result = await db.execute(query)
    existing = result.scalar_one_or_none()

    if existing:
        existing.expires_at = request.expires_at
        existing.assigned_by = assigned_by
        existing.metadata_ = request.metadata_ or {}
        await db.commit()
        await db.refresh(existing)
    else:
        user_role = UserRole(
            user_id=request.user_id,
            role_id=request.role_id,
            assigned_by=assigned_by,
            expires_at=request.expires_at,
            metadata_=request.metadata_ or {},
        )
        db.add(user_role)
        await db.commit()
        await db.refresh(user_role)
        existing = user_role

    stmt = select(UserRole).options(selectinload(UserRole.role)).where(UserRole.id == existing.id)

    result = await db.execute(stmt)
    existing = result.scalar_one()

    await invalidate_user_permissions_cache(request.user_id)

    authz_admin_actions.labels(action="assign_role", admin_user_id=str(assigned_by)).inc()

    return existing


async def revoke_role_from_user(
    user_id: int, role_id: int, revoked_by: int, db: AsyncSession
) -> bool:
    """
    Revoke a role from a user.

    Security: User cannot revoke roles from themselves (prevents privilege loss).

    Args:
        user_id: Target user ID
        role_id: Role to revoke
        revoked_by: User performing revocation
        db: Database session

    Returns:
        True if role was revoked, False if not found

    Raises:
        SelfActionException: If revoked_by == user_id
    """
    # Security check: prevent self-revocation
    try:
        check_self_action(
            actor_id=revoked_by,
            target_id=user_id,
            action_type=ActionType.REVOKE_ROLE,
            allow_self=False,
        )
    except SelfActionException as e:
        logger.warning(f"Role revocation denied: {str(e)}")
        raise

    query = select(UserRole).where(
        and_(UserRole.user_id == user_id, UserRole.role_id == role_id, UserRole.is_active)
    )
    result = await db.execute(query)
    user_role = result.scalar_one_or_none()

    if not user_role:
        logger.warning(f"Role assignment not found: User {user_id}, Role {role_id}")
        return False

    # Soft delete by marking inactive
    user_role.is_active = False
    await db.commit()

    # Invalidate cache
    await invalidate_user_permissions_cache(user_id)

    # Track admin action
    authz_admin_actions.labels(action="revoke_role", admin_user_id=str(revoked_by)).inc()

    logger.info(f"Revoked role: User {user_id} <- Role {role_id}")
    return True


async def get_user_roles(
    user_id: int, db: AsyncSession, include_expired: bool = False
) -> List[RoleRead]:
    """
    Get all roles assigned to a user.

    Args:
        user_id: User ID
        db: Database session
        include_expired: Whether to include expired roles

    Returns:
        List of RoleRead schemas
    """
    # Build where clauses incrementally to avoid passing a bare True into `and_` (typing-safe)
    where_clauses = [
        UserRole.user_id == user_id,
        UserRole.is_active,
        Role.is_active,
    ]

    if not include_expired:
        where_clauses.append(
            UserRole.expires_at.is_(None) | (UserRole.expires_at > datetime.utcnow())
        )

    query = select(Role).join(UserRole, UserRole.role_id == Role.id).where(and_(*where_clauses))

    result = await db.execute(query)
    roles = result.scalars().all()

    return [RoleRead.model_validate(role) for role in roles]


async def get_all_permissions(db: AsyncSession) -> List[PermissionRead]:
    """Get all system permissions"""
    query = select(Permission)
    result = await db.execute(query)
    permissions = result.scalars().all()

    return [PermissionRead.model_validate(perm) for perm in permissions]


async def get_all_roles(db: AsyncSession) -> List[RoleRead]:
    """Get all system roles"""
    query = select(Role).where(Role.is_active)
    result = await db.execute(query)
    roles = result.scalars().all()

    return [RoleRead.model_validate(role) for role in roles]
