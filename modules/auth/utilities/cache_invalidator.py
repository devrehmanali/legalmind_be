"""
Centralized cache invalidation for authorization system.
"""

from typing import Optional

from loguru import logger
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.redis import redis_client


async def invalidate_user_authz(user_id: int):
    """Invalidate all authorization caches for a user"""
    keys = [
        f"user:permissions:{user_id}",
        f"user:roles:{user_id}",
        f"user:is_admin:{user_id}",
    ]
    if redis_client:
        # RedisClient.delete() accepts one key at a time, so delete each key individually
        deleted_count = 0
        for key in keys:
            await redis_client.delete(key)
            deleted_count += 1
        logger.debug(f"Invalidated {deleted_count} cache keys for user {user_id}")


async def invalidate_role(role_id: int, db: Optional[AsyncSession] = None):
    """Invalidate caches for all users with a role"""
    if not db:
        logger.warning("Database session required for role-wide cache invalidation")
        return

    try:
        from modules.auth.models.auth_model import UserRole

        # Find all active users with this role
        query = (
            select(UserRole.user_id)
            .where(and_(UserRole.role_id == role_id, UserRole.is_active))
            .distinct()
        )

        result = await db.execute(query)
        user_ids = result.scalars().all()

        # Invalidate cache for each user
        for user_id in user_ids:
            await invalidate_user_authz(user_id)

        logger.info(f"Invalidated cache for {len(user_ids)} users with role {role_id}")
    except Exception as e:
        logger.error(f"Error invalidating cache for role {role_id}: {e}")


async def invalidate_permission(permission_id: int, db: Optional[AsyncSession] = None):
    """Invalidate caches for all users with a permission"""
    if not db:
        logger.warning("Database session required for permission-wide cache invalidation")
        return

    try:
        from modules.auth.models.auth_model import RolePermission, UserRole

        # Find all active users with this permission through their roles
        query = (
            select(UserRole.user_id)
            .join(RolePermission, RolePermission.role_id == UserRole.role_id)
            .where(and_(RolePermission.permission_id == permission_id, UserRole.is_active))
            .distinct()
        )

        result = await db.execute(query)
        user_ids = result.scalars().all()

        # Invalidate cache for each user
        for user_id in user_ids:
            await invalidate_user_authz(user_id)

        logger.info(f"Invalidated cache for {len(user_ids)} users with permission {permission_id}")
    except Exception as e:
        logger.error(f"Error invalidating cache for permission {permission_id}: {e}")


async def clear_all_authz_cache():
    """Clear all authorization-related cache (emergency use only)"""
    if redis_client and redis_client.client:
        try:
            # Use Redis SCAN to find all authorization-related keys
            cursor = 0
            pattern = "user:*"
            deleted_count = 0

            while True:
                # Scan for keys matching the pattern
                cursor, keys = await redis_client.client.scan(cursor, match=pattern)

                # Delete the keys in this batch
                if keys:
                    await redis_client.client.delete(*keys)
                    deleted_count += len(keys)

                # Break if scan is complete
                if cursor == 0:
                    break

            logger.warning(f"Cleared all authz cache - deleted {deleted_count} keys")
        except Exception as e:
            logger.error(f"Error clearing all authz cache: {e}")
    else:
        logger.warning("Redis client not available for cache clearing")


async def warmup_user_cache(user_id: int, db):
    """Warm up cache for a user after login or role change"""
    from modules.auth.services import authorization_service

    try:
        # Preload permissions
        await authorization_service.get_user_permissions(user_id, db, use_cache=True)
        # Preload roles
        await authorization_service.get_user_roles(user_id, db)
        logger.debug(f"Warmed up cache for user {user_id}")
    except Exception as e:
        logger.error(f"Failed to warmup cache for user {user_id}: {e}")
