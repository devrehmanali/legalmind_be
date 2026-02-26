"""
Generic Repository Pattern for common CRUD operations.

Provides reusable utility functions for frequently used queries:
- fetch_one: Get a single object by ID
- fetch_many: Get multiple objects with filters and pagination
- create: Create a new object
- update: Update an existing object
- delete: Delete an object (soft or hard)
- exists: Check if object exists

This reduces code duplication across services and provides consistent patterns.
"""

from typing import Any, Dict, Generic, Optional, Type, TypeVar

from loguru import logger
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

ModelT = TypeVar("ModelT")


class BaseRepository(Generic[ModelT]):
    """
    Generic repository for common CRUD operations.

    Usage:
        repo = BaseRepository(db, User)
        user = await repo.fetch_one(User.id == 1)
        users = await repo.fetch_many(limit=10)
        new_user = await repo.create({"email": "test@example.com"})
    """

    def __init__(self, db: AsyncSession, model: Type[ModelT]):
        """
        Initialize repository.

        Args:
            db: Async database session
            model: SQLAlchemy model class
        """
        self.db = db
        self.model = model

    async def fetch_one(
        self, *filters, options=None, raise_on_missing: bool = False
    ) -> Optional[ModelT]:
        """
        Fetch a single object matching the filters.

        Args:
            filters: SQLAlchemy filter conditions
            options: SQLAlchemy options (selectinload, etc.)
            raise_on_missing: If True, raise ValueError when not found

        Returns:
            Model instance or None

        Raises:
            ValueError: If raise_on_missing=True and object not found

        Example:
            user = await repo.fetch_one(User.id == 1)
            user = await repo.fetch_one(
                User.email == "test@example.com",
                options=[selectinload(User.roles)]
            )
        """
        query = select(self.model)

        if filters:
            query = query.where(and_(*filters))

        if options:
            query = query.options(*options if isinstance(options, list) else [options])

        result = await self.db.execute(query)
        obj = result.scalar_one_or_none()

        if raise_on_missing and obj is None:
            raise ValueError(f"{self.model.__name__} not found")

        return obj

    async def fetch_many(
        self,
        *filters,
        limit: int = 10,
        offset: int = 0,
        order_by=None,
        options=None,
        include_count: bool = False,
    ) -> tuple:
        """
        Fetch multiple objects with pagination.

        Args:
            filters: SQLAlchemy filter conditions
            limit: Max results to return
            offset: Number of results to skip
            order_by: Order by clause (can be column or list)
            options: SQLAlchemy options
            include_count: If True, also return total count

        Returns:
            List of model instances, or tuple (list, count) if include_count=True

        Example:
            users = await repo.fetch_many(User.is_active == True, limit=20)
            users, total = await repo.fetch_many(
                User.is_active == True,
                limit=20,
                order_by=desc(User.created_at),
                include_count=True
            )
        """
        query = select(self.model)

        if filters:
            query = query.where(and_(*filters))

        if options:
            query = query.options(*options if isinstance(options, list) else [options])

        if order_by is not None:
            if isinstance(order_by, list):
                query = query.order_by(*order_by)
            else:
                query = query.order_by(order_by)

        # Get total count if requested
        total_count = None
        if include_count:
            count_query = select(func.count(self.model.id))
            if filters:
                count_query = count_query.where(and_(*filters))
            result = await self.db.execute(count_query)
            total_count = result.scalar()

        # Apply pagination
        query = query.limit(limit).offset(offset)

        result = await self.db.execute(query)
        objects = result.scalars().all()

        if include_count:
            return objects, total_count

        return objects

    async def create(
        self, data: Dict[str, Any], flush: bool = False, refresh: bool = True
    ) -> ModelT:
        """
        Create a new object.

        Args:
            data: Dictionary of field values
            flush: If True, flush to DB but don't commit
            refresh: If True, refresh the object state

        Returns:
            Created model instance

        Example:
            user = await repo.create({
                "email": "test@example.com",
                "full_name": "Test User"
            })
        """
        obj = self.model(**data)
        self.db.add(obj)

        if flush:
            await self.db.flush()
        else:
            await self.db.commit()

        if refresh:
            await self.db.refresh(obj)

        logger.debug(f"Created {self.model.__name__}: {obj.id if hasattr(obj, 'id') else obj}")

        return obj

    async def update(self, obj: ModelT, data: Dict[str, Any], flush: bool = False) -> ModelT:
        """
        Update an existing object.

        Args:
            obj: Model instance to update
            data: Dictionary of fields to update
            flush: If True, flush to DB but don't commit

        Returns:
            Updated model instance

        Example:
            user = await repo.fetch_one(User.id == 1)
            updated = await repo.update(user, {"full_name": "New Name"})
        """
        for key, value in data.items():
            if hasattr(obj, key):
                setattr(obj, key, value)

        if flush:
            await self.db.flush()
        else:
            await self.db.commit()

        await self.db.refresh(obj)

        logger.debug(f"Updated {self.model.__name__}: {obj.id if hasattr(obj, 'id') else obj}")

        return obj

    async def delete(self, obj: ModelT, soft: bool = False, soft_column: str = "is_active") -> bool:
        """
        Delete an object.

        Args:
            obj: Model instance to delete
            soft: If True, soft delete (mark as inactive)
            soft_column: Column name for soft delete

        Returns:
            True if deleted

        Example:
            user = await repo.fetch_one(User.id == 1)
            await repo.delete(user, soft=True)  # Soft delete
            await repo.delete(user, soft=False)  # Hard delete
        """
        if soft:
            if hasattr(obj, soft_column):
                setattr(obj, soft_column, False)
                await self.db.commit()
                await self.db.refresh(obj)
                logger.debug(
                    f"Soft deleted {self.model.__name__}: {obj.id if hasattr(obj, 'id') else obj}"
                )
            else:
                logger.warning(
                    f"Model {self.model.__name__} does not have {soft_column} column for soft delete"
                )
                return False
        else:
            await self.db.delete(obj)
            await self.db.commit()
            logger.debug(
                f"Hard deleted {self.model.__name__}: {obj.id if hasattr(obj, 'id') else obj}"
            )

        return True

    async def exists(self, *filters) -> bool:
        """
        Check if an object matching filters exists.

        Args:
            filters: SQLAlchemy filter conditions

        Returns:
            True if exists, False otherwise

        Example:
            exists = await repo.exists(User.email == "test@example.com")
        """
        query = select(self.model).where(and_(*filters))
        result = await self.db.execute(query)
        return result.scalar_one_or_none() is not None

    async def count(self, *filters) -> int:
        """
        Count objects matching filters.

        Args:
            filters: SQLAlchemy filter conditions

        Returns:
            Count of matching objects

        Example:
            count = await repo.count(User.is_active == True)
        """
        query = select(func.count(self.model.id))

        if filters:
            query = query.where(and_(*filters))

        result = await self.db.execute(query)
        return result.scalar()

    async def fetch_by_id(
        self, id: Any, raise_on_missing: bool = False, options=None
    ) -> Optional[ModelT]:
        """
        Shortcut to fetch by ID.

        Args:
            id: Primary key value
            raise_on_missing: If True, raise ValueError when not found
            options: SQLAlchemy options

        Returns:
            Model instance or None

        Example:
            user = await repo.fetch_by_id(1)
        """
        query = select(self.model).where(self.model.id == id)

        if options:
            query = query.options(*options if isinstance(options, list) else [options])

        result = await self.db.execute(query)
        obj = result.scalar_one_or_none()

        if raise_on_missing and obj is None:
            raise ValueError(f"{self.model.__name__} with id {id} not found")

        return obj


# ============================================================================
# Convenient factory function
# ============================================================================


def get_repository(db: AsyncSession, model: Type[ModelT]) -> BaseRepository[ModelT]:
    """
    Factory function to create a repository instance.

    Args:
        db: Async database session
        model: SQLAlchemy model class

    Returns:
        BaseRepository instance

    Example:
        from commons.repository import get_repository

        repo = get_repository(db, User)
        user = await repo.fetch_by_id(1)
    """
    return BaseRepository(db, model)
