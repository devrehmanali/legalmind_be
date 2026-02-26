"""
Unified converter utilities for SQLAlchemy objects to Pydantic models.

This module provides helper functions and patterns for converting database objects
(SQLAlchemy ORM models) to Pydantic response schemas across the entire application.

Best practices:
1. Always convert DB objects to Pydantic models before returning from routes
2. Use these converter functions in service layers or routes
3. Ensure Pydantic models have `from_attributes=True` in Config
4. Use type hints for better IDE support and code clarity
"""

from typing import Generic, List, Optional, Type, TypeVar

from pydantic import BaseModel
from sqlalchemy import inspect
from sqlalchemy.orm import InspectionAttr

# Type variables for generic conversion
T = TypeVar("T")  # SQL Alchemy model type
P = TypeVar("P", bound=BaseModel)  # Pydantic model type


# ============================================================================
# SINGLE OBJECT CONVERSION
# ============================================================================


def to_pydantic(db_obj: T, pydantic_model: Type[P]) -> P:
    """
    Convert a single SQLAlchemy object to a Pydantic model.

    Args:
        db_obj: SQLAlchemy ORM instance
        pydantic_model: Pydantic BaseModel class to convert to

    Returns:
        Pydantic model instance

    Example:
        user_db = db.query(User).first()
        user_response = to_pydantic(user_db, UserResponse)
    """
    if db_obj is None:
        return None

    return pydantic_model.model_validate(db_obj)


def to_pydantic_list(db_objects: List[T], pydantic_model: Type[P]) -> List[P]:
    """
    Convert a list of SQLAlchemy objects to Pydantic models.

    Args:
        db_objects: List of SQLAlchemy ORM instances
        pydantic_model: Pydantic BaseModel class to convert to

    Returns:
        List of Pydantic model instances

    Example:
        users_db = db.query(User).all()
        users_response = to_pydantic_list(users_db, UserResponse)
    """
    if not db_objects:
        return []

    return [pydantic_model.model_validate(obj) for obj in db_objects]


def to_pydantic_optional(db_obj: Optional[T], pydantic_model: Type[P]) -> Optional[P]:
    """
    Convert an optional SQLAlchemy object to an optional Pydantic model.

    Useful for handling potentially None values.

    Args:
        db_obj: SQLAlchemy ORM instance or None
        pydantic_model: Pydantic BaseModel class to convert to

    Returns:
        Pydantic model instance or None

    Example:
        user_db = db.query(User).filter_by(id=user_id).first()
        user_response = to_pydantic_optional(user_db, UserResponse)
    """
    if db_obj is None:
        return None

    return pydantic_model.model_validate(db_obj)


# ============================================================================
# BATCH CONVERSION WITH CUSTOM MAPPING
# ============================================================================


def to_pydantic_with_custom(
    db_obj: T,
    pydantic_model: Type[P],
    custom_fields: Optional[dict] = None,
) -> P:
    """
    Convert SQLAlchemy object to Pydantic model with custom field mappings.

    Useful when computed properties or field transformations are needed.

    Args:
        db_obj: SQLAlchemy ORM instance
        pydantic_model: Pydantic BaseModel class to convert to
        custom_fields: Dict of {field_name: computed_value} for overrides

    Returns:
        Pydantic model instance with custom fields applied

    Example:
        user_db = db.query(User).first()
        user_response = to_pydantic_with_custom(
            user_db,
            UserResponse,
            {"full_name": f"{user_db.first_name} {user_db.last_name}"}
        )
    """
    if db_obj is None:
        return None

    # Start with standard conversion
    model_data = {}

    # Extract all fields from the Pydantic model
    for field_name in pydantic_model.model_fields:
        if hasattr(db_obj, field_name):
            model_data[field_name] = getattr(db_obj, field_name)

    # Override with custom fields if provided
    if custom_fields:
        model_data.update(custom_fields)

    return pydantic_model(**model_data)


# ============================================================================
# NESTED OBJECT CONVERSION
# ============================================================================


def extract_model_data(db_obj: T) -> dict:
    """
    Extract all attributes from a SQLAlchemy object as a dictionary.

    Useful for manual JSON serialization or building response objects.

    Args:
        db_obj: SQLAlchemy ORM instance

    Returns:
        Dictionary of object attributes

    Example:
        user_db = db.query(User).first()
        user_dict = extract_model_data(user_db)
    """
    if db_obj is None:
        return {}

    mapper = inspect(db_obj.__class__)
    result = {}

    for column in mapper.attrs:
        if isinstance(column, InspectionAttr):
            value = getattr(db_obj, column.key)
            # Handle datetime serialization
            if hasattr(value, "isoformat"):
                result[column.key] = value.isoformat()
            else:
                result[column.key] = value

    return result


# ============================================================================
# BUILDER PATTERN FOR COMPLEX CONVERSIONS
# ============================================================================


class ConversionBuilder(Generic[T, P]):
    """
    Builder pattern for complex object conversions with custom logic.

    Useful for cases where conversion requires multiple transformations.

    Example:
        builder = ConversionBuilder(user_db, UserResponse)
        response = (builder
            .with_field("full_name", lambda u: f"{u.first_name} {u.last_name}")
            .with_nested("roles", UserRole, RoleResponse)
            .build())
    """

    def __init__(self, db_obj: T, pydantic_model: Type[P]):
        self.db_obj = db_obj
        self.pydantic_model = pydantic_model
        self.custom_fields = {}

    def with_field(self, field_name: str, transformer) -> "ConversionBuilder":
        """
        Add a custom field transformation.

        Args:
            field_name: Name of the field in Pydantic model
            transformer: Function that takes db_obj and returns transformed value

        Returns:
            Self for method chaining
        """
        if self.db_obj:
            self.custom_fields[field_name] = transformer(self.db_obj)
        return self

    def with_nested(
        self, field_name: str, db_model_type: Type[T], pydantic_type: Type[P], is_list: bool = False
    ) -> "ConversionBuilder":
        """
        Convert nested SQLAlchemy objects.

        Args:
            field_name: Name of the nested field
            db_model_type: SQLAlchemy model class (for reference)
            pydantic_type: Pydantic model class to convert to
            is_list: Whether the field is a list

        Returns:
            Self for method chaining

        Example:
            builder.with_nested("roles", Role, RoleResponse, is_list=True)
        """
        if self.db_obj and hasattr(self.db_obj, field_name):
            nested_value = getattr(self.db_obj, field_name)

            if is_list and nested_value:
                self.custom_fields[field_name] = to_pydantic_list(nested_value, pydantic_type)
            elif nested_value:
                self.custom_fields[field_name] = to_pydantic(nested_value, pydantic_type)

        return self

    def build(self) -> Optional[P]:
        """Build the final Pydantic model."""
        if self.db_obj is None:
            return None

        return to_pydantic_with_custom(self.db_obj, self.pydantic_model, self.custom_fields)


# ============================================================================
# PYDANTIC CONFIG HELPER
# ============================================================================


def get_pydantic_config() -> Type:
    """
    Get a standard Pydantic Config class for ORM models.

    This should be used in all your Pydantic response schemas.

    Example:
        class UserResponse(BaseModel):
            id: int
            email: str

            class Config(get_pydantic_config()):
                pass

    Or newer Pydantic v2 syntax:
        class UserResponse(BaseModel):
            model_config = ConfigDict(from_attributes=True)
    """

    class Config:
        from_attributes = True  # Enable ORM mode for SQLAlchemy compatibility

    return Config
