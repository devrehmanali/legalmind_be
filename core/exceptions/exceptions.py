"""Domain exceptions for centralized error handling.

This module defines business-logic exceptions following FastAPI best practices.
Exceptions here:
- Do NOT contain HTTP status codes
- Do NOT import FastAPI modules
- Include a stable error_code for client handling
- Include a human-readable message
"""

from typing import Optional


class AppException(Exception):
    """Base application exception for all domain errors.

    All business logic exceptions inherit from this. HTTP status code mapping
    is handled centrally in exception handlers, keeping services framework-agnostic.

    Attributes:
        error_code: Stable machine-readable error identifier
        message: Human-readable error description
    """

    error_code: str = "INTERNAL_ERROR"
    message: str = "An error occurred"

    def __init__(self, message: Optional[str] = None, error_code: Optional[str] = None):
        self.message = message or self.__class__.message
        self.error_code = error_code or self.__class__.error_code
        super().__init__(self.message)


# ============================================================================
# AUTHENTICATION & AUTHORIZATION ERRORS
# ============================================================================


class UnauthorizedError(AppException):
    """Raised when authentication fails or is missing."""

    error_code = "UNAUTHORIZED"
    message = "Authentication required"


class ForbiddenError(AppException):
    """Raised when user lacks required permissions."""

    error_code = "FORBIDDEN"
    message = "Insufficient permissions"


# ============================================================================
# VALIDATION ERRORS
# ============================================================================


class ValidationError(AppException):
    """Raised when input validation fails."""

    error_code = "VALIDATION_ERROR"
    message = "Invalid input provided"


# ============================================================================
# RESOURCE ERRORS
# ============================================================================


class NotFoundError(AppException):
    """Raised when a requested resource does not exist."""

    error_code = "NOT_FOUND"
    message = "Resource not found"


class ConflictError(AppException):
    """Raised when resource creation conflicts with existing data."""

    error_code = "CONFLICT"
    message = "Resource already exists"


# ============================================================================
# SERVICE ERRORS
# ============================================================================


class ServiceUnavailableError(AppException):
    """Raised when an external service is temporarily unavailable."""

    error_code = "SERVICE_UNAVAILABLE"
    message = "Service temporarily unavailable"


class DependencyError(AppException):
    """Raised when a dependency (database, external API) fails."""

    error_code = "DEPENDENCY_ERROR"
    message = "Dependency operation failed"


# ============================================================================
# BUSINESS LOGIC ERRORS
# ============================================================================


class BusinessLogicError(AppException):
    """Raised when business rules are violated."""

    error_code = "BUSINESS_LOGIC_ERROR"
    message = "Business logic validation failed"


class InvalidStateError(AppException):
    """Raised when operation cannot proceed due to invalid state."""

    error_code = "INVALID_STATE"
    message = "Operation not allowed in current state"
