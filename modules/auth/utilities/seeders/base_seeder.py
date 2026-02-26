"""
Base seeder utilities with upsert logic for idempotent database seeding.
Ensures no duplicate entries are created, especially for many-to-many relationships.
"""

from typing import Any, Dict, List, Optional, Type, TypeVar

from loguru import logger
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

T = TypeVar("T")


class BaseSeeder:
    """
    Base class for database seeders with upsert capabilities.
    Ensures idempotent seeding operations with duplicate prevention.
    """

    @staticmethod
    async def upsert_single(
        db: AsyncSession,
        model: Type[T],
        unique_fields: Dict[str, Any],
        update_fields: Dict[str, Any],
        create_fields: Optional[Dict[str, Any]] = None,
    ) -> T:
        """
        Insert or update a single record.

        Args:
            db: Database session
            model: SQLAlchemy model class
            unique_fields: Fields to identify existing record (must be unique together)
            update_fields: Fields to update if record exists
            create_fields: Additional fields only used on create

        Returns:
            Created or updated model instance
        """
        # Build query to find existing record
        query = select(model)
        for field, value in unique_fields.items():
            query = query.where(getattr(model, field) == value)

        result = await db.execute(query)
        instance = result.scalar_one_or_none()

        if instance:
            # Update existing record
            for field, value in update_fields.items():
                setattr(instance, field, value)
            await db.commit()
            logger.info(f"Updated {model.__name__}: {unique_fields}")
        else:
            # Create new record
            create_data = {**unique_fields, **update_fields}
            if create_fields:
                create_data.update(create_fields)
            instance = model(**create_data)
            db.add(instance)
            await db.commit()
            logger.info(f"Created {model.__name__}: {unique_fields}")

        await db.refresh(instance)
        return instance

    @staticmethod
    async def upsert_batch(
        db: AsyncSession, model: Type[T], records: List[Dict[str, Any]], unique_key: str
    ) -> List[T]:
        """
        Batch upsert multiple records.

        Args:
            db: Database session
            model: SQLAlchemy model class
            records: List of record dictionaries
            unique_key: Field name to use for uniqueness check

        Returns:
            List of created/updated instances
        """
        instances = []

        for record_data in records:
            unique_value = record_data[unique_key]
            unique_fields = {unique_key: unique_value}
            update_fields = {k: v for k, v in record_data.items() if k != unique_key}

            instance = await BaseSeeder.upsert_single(db, model, unique_fields, update_fields)
            instances.append(instance)

        await db.commit()

        # Refresh all instances
        for instance in instances:
            await db.refresh(instance)

        logger.info(f"Upserted {len(instances)} {model.__name__} records")
        return instances

    @staticmethod
    async def get_or_create(
        db: AsyncSession, model: Type[T], defaults: Optional[Dict[str, Any]] = None, **kwargs
    ) -> tuple[T, bool]:
        """
        Get existing record or create if not exists.

        Args:
            db: Database session
            model: SQLAlchemy model class
            defaults: Default values for creation
            **kwargs: Fields to search by

        Returns:
            Tuple of (instance, created_flag)
        """
        # Try to find existing
        query = select(model)
        for field, value in kwargs.items():
            query = query.where(getattr(model, field) == value)

        result = await db.execute(query)
        instance = result.scalar_one_or_none()

        if instance:
            return instance, False

        # Create new
        create_data = {**kwargs}
        if defaults:
            create_data.update(defaults)

        instance = model(**create_data)
        db.add(instance)
        await db.commit()
        await db.refresh(instance)

        logger.info(f"Created {model.__name__}: {kwargs}")
        return instance, True

    @staticmethod
    async def ensure_relationship(
        db: AsyncSession,
        parent_instance: Any,
        child_instance: Any,
        relationship_table: Type[T],
        parent_fk: str,
        child_fk: str,
        additional_fields: Optional[Dict[str, Any]] = None,
    ) -> T:
        """
        Ensure a many-to-many relationship exists (idempotent).
        Prevents duplicate associations in join tables.

        Args:
            db: Database session
            parent_instance: Parent model instance or ID
            child_instance: Child model instance or ID
            relationship_table: Association table model
            parent_fk: Foreign key field name for parent
            child_fk: Foreign key field name for child
            additional_fields: Extra fields for the association

        Returns:
            Association record

        Raises:
            IntegrityError: If duplicate constraint is violated
        """

        # Helper to get primary key value without triggering lazy loads
        def _get_pk(obj: Any):
            # If an id (int/str) was passed directly, return it
            if isinstance(obj, (int, str)):
                return obj
            # Prefer reading from __dict__ to avoid invoking attribute loaders
            if hasattr(obj, "__dict__") and "id" in obj.__dict__:
                return obj.__dict__["id"]
            # Fallback to getattr (may trigger a DB load if expired)
            return getattr(obj, "id")

        parent_id = _get_pk(parent_instance)
        child_id = _get_pk(child_instance)

        # Check if relationship exists (prevent duplicate)
        query = select(relationship_table).where(
            getattr(relationship_table, parent_fk) == parent_id,
            getattr(relationship_table, child_fk) == child_id,
        )
        result = await db.execute(query)
        assoc = result.scalar_one_or_none()

        if assoc:
            logger.debug(
                f"Relationship already exists: {parent_fk}={parent_id}, {child_fk}={child_id}"
            )
            return assoc

        # Create relationship only if it doesn't exist
        try:
            assoc_data = {
                parent_fk: parent_id,
                child_fk: child_id,
            }
            if additional_fields:
                assoc_data.update(additional_fields)
            assoc = relationship_table(**assoc_data)
            db.add(assoc)
            await db.commit()
            await db.refresh(assoc)
            logger.info(f"Created relationship: {parent_fk}={parent_id}, {child_fk}={child_id}")
            return assoc
        except IntegrityError as e:
            # Handle race condition where another process created it
            await db.rollback()
            logger.warning(f"Integrity error creating relationship (likely duplicate): {e}")
            # Try to fetch it again
            result = await db.execute(query)
            assoc = result.scalar_one_or_none()
            if assoc:
                logger.info(
                    f"Relationship was created by another process: {parent_fk}={parent_id}, {child_fk}={child_id}"
                )
                return assoc
            raise

    @staticmethod
    async def ensure_single_assignment(
        db: AsyncSession,
        parent_model: Type,
        child_model: Type,
        relationship_table: Type[T],
        parent_id: int,
        child_id: int,
        parent_fk: str,
        child_fk: str,
        query_filters: Optional[Dict[str, Any]] = None,
    ) -> T:
        """
        Ensure a relationship is assigned exactly once.
        Useful for preventing duplicate role assignments to users.

        Args:
            db: Database session
            parent_model: Parent model class
            child_model: Child model class
            relationship_table: Association table model
            parent_id: Parent instance ID
            child_id: Child instance ID
            parent_fk: Parent foreign key field name
            child_fk: Child foreign key field name
            query_filters: Additional filters for query (e.g., is_active=True)

        Returns:
            Association record

        Raises:
            ValueError: If already assigned
        """
        # Build query to check for existing assignment
        query = select(relationship_table).where(
            getattr(relationship_table, parent_fk) == parent_id,
            getattr(relationship_table, child_fk) == child_id,
        )

        # Add additional filters if provided
        if query_filters:
            for field, value in query_filters.items():
                query = query.where(getattr(relationship_table, field) == value)

        result = await db.execute(query)
        existing = result.scalar_one_or_none()

        if existing:
            logger.warning(
                f"Assignment already exists: {parent_fk}={parent_id}, {child_fk}={child_id}"
            )
            return existing

        # Create new assignment
        assoc_data = {
            parent_fk: parent_id,
            child_fk: child_id,
        }
        assoc = relationship_table(**assoc_data)
        db.add(assoc)
        await db.commit()
        await db.refresh(assoc)
        logger.success(f"Created single assignment: {parent_fk}={parent_id}, {child_fk}={child_id}")
        return assoc
