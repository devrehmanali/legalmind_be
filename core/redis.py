"""
Redis client for caching and session management.
Provides permission caching for RBAC system.
"""

from typing import Optional

import redis.asyncio as redis
from loguru import logger

from core.config import settings


class RedisClient:
    """
    Async Redis client wrapper with permission caching.
    """

    def __init__(self):
        self.client: Optional[redis.Redis] = None
        self._connected = False

    async def connect(self):
        """Initialize Redis connection"""
        if not settings.redis_url:
            logger.warning("Redis URL not configured, caching disabled")
            return

        try:
            self.client = redis.from_url(
                settings.redis_url, encoding="utf-8", decode_responses=True
            )
            await self.client.ping()
            self._connected = True
            logger.info("Redis connection established")
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {str(e)}")
            self.client = None

    async def disconnect(self):
        """Close Redis connection"""
        if self.client:
            await self.client.close()
            self._connected = False
            logger.info("Redis connection closed")

    async def get(self, key: str) -> Optional[str]:
        """Get value from Redis"""
        if not self._connected or not self.client:
            return None
        try:
            return await self.client.get(key)
        except Exception as e:
            logger.error(f"Redis GET error for key {key}: {str(e)}")
            return None

    async def set(self, key: str, value: str, ex: Optional[int] = None):
        """Set value in Redis with optional expiration"""
        if not self._connected or not self.client:
            return
        try:
            await self.client.set(key, value, ex=ex)
        except Exception as e:
            logger.error(f"Redis SET error for key {key}: {str(e)}")

    async def setex(self, key: str, time: int, value: str):
        """Set value with expiration time"""
        if not self._connected or not self.client:
            return
        try:
            await self.client.setex(key, time, value)
        except Exception as e:
            logger.error(f"Redis SETEX error for key {key}: {str(e)}")

    async def delete(self, key: str):
        """Delete key from Redis"""
        if not self._connected or not self.client:
            return
        try:
            await self.client.delete(key)
        except Exception as e:
            logger.error(f"Redis DELETE error for key {key}: {str(e)}")

    async def exists(self, key: str) -> bool:
        """Check if key exists"""
        if not self._connected or not self.client:
            return False
        try:
            return bool(await self.client.exists(key))
        except Exception as e:
            logger.error(f"Redis EXISTS error for key {key}: {str(e)}")
            return False

    # Permission caching methods
    async def cache_user_permissions(self, user_id: int, permissions: set, ttl: int = 300):
        """
        Cache user permissions in Redis.

        Args:
            user_id: User ID
            permissions: Set of permission strings
            ttl: Time to live in seconds
        """
        if not permissions:
            return

        key = f"user:permissions:{user_id}"
        value = ",".join(sorted(permissions))

        await self.setex(key, ttl, value)
        logger.debug(f"Cached permissions for user {user_id}: {len(permissions)} permissions")

    async def get_cached_user_permissions(self, user_id: int) -> Optional[set]:
        """
        Get cached user permissions from Redis.

        Args:
            user_id: User ID

        Returns:
            Set of permission strings or None if not cached
        """
        key = f"user:permissions:{user_id}"
        cached = await self.get(key)

        if cached:
            permissions = set(cached.split(","))
            logger.debug(
                f"Retrieved cached permissions for user {user_id}: {len(permissions)} permissions"
            )
            return permissions

        return None

    async def invalidate_user_permissions(self, user_id: int):
        """Invalidate cached permissions for a user"""
        key = f"user:permissions:{user_id}"
        await self.delete(key)
        logger.debug(f"Invalidated permission cache for user {user_id}")

    async def invalidate_all_permissions(self):
        """Invalidate all permission caches (use with caution)"""
        if not self._connected or not self.client:
            return

        try:
            # Delete all keys matching the pattern
            keys = await self.client.keys("user:permissions:*")
            if keys:
                await self.client.delete(*keys)
                logger.info(f"Invalidated {len(keys)} permission cache entries")
        except Exception as e:
            logger.error(f"Error invalidating all permissions: {str(e)}")


# Global Redis client instance
redis_client = RedisClient()
