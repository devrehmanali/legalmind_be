"""
Cache warming utilities for authorization system.
Preloads permissions into cache on user login for faster policy decisions.
"""

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from modules.auth.services.authorization_service import get_user_permissions


async def warmup_user_authz_cache(user_id: int, db: AsyncSession) -> bool:
    """
    Warm up authorization cache for a user after login.

    This method preloads the user's permissions into Redis cache,
    ensuring that the first policy decision is fast (< 5ms).

    Args:
        user_id: User ID to warm cache for
        db: Database session

    Returns:
        True if cache warming succeeded, False otherwise
    """
    try:
        # Call get_user_permissions with use_cache=True
        # This will:
        # 1. Check if permissions are already cached
        # 2. If not, query from DB and cache them
        permissions = await get_user_permissions(user_id, db, use_cache=True)

        logger.debug(
            f"Warmed up authorization cache for user {user_id}: {len(permissions)} permissions"
        )
        return True

    except Exception as e:
        logger.warning(f"Failed to warm up cache for user {user_id}: {e}")
        return False


async def warmup_admin_user_cache(user_id: int, db: AsyncSession) -> bool:
    """
    Warm up cache specifically for admin users (higher priority).
    Same as warmup_user_authz_cache but with logging emphasis.

    Args:
        user_id: Admin user ID
        db: Database session

    Returns:
        True if successful
    """
    try:
        permissions = await get_user_permissions(user_id, db, use_cache=True)
        logger.info(f"Warmed up admin cache for user {user_id}: {len(permissions)} permissions")
        return True
    except Exception as e:
        logger.error(f"Failed to warm up admin cache for user {user_id}: {e}")
        return False
