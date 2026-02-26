"""Global exception handlers following FastAPI best practices.

Centralizes error handling to ensure:
- Consistent error response format across all endpoints
- Proper HTTP status code mapping
- Request ID tracking for debugging
- Clean separation between domain and HTTP concerns
"""

from typing import Dict, List
from uuid import uuid4

from fastapi import HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from loguru import logger

from core.exceptions.exceptions import AppException
from core.utils.response_helpers import make_error

# ============================================================================
# ERROR CODE TO HTTP STATUS MAPPING
# ============================================================================
ERROR_CODE_TO_STATUS: Dict[str, int] = {
    "UNAUTHORIZED": status.HTTP_401_UNAUTHORIZED,
    "FORBIDDEN": status.HTTP_403_FORBIDDEN,
    "NOT_FOUND": status.HTTP_404_NOT_FOUND,
    "VALIDATION_ERROR": status.HTTP_422_UNPROCESSABLE_ENTITY,
    "CONFLICT": status.HTTP_409_CONFLICT,
    "SERVICE_UNAVAILABLE": status.HTTP_503_SERVICE_UNAVAILABLE,
    "DEPENDENCY_ERROR": status.HTTP_502_BAD_GATEWAY,
    "BUSINESS_LOGIC_ERROR": status.HTTP_422_UNPROCESSABLE_ENTITY,
    "INVALID_STATE": status.HTTP_422_UNPROCESSABLE_ENTITY,
    "INTERNAL_ERROR": status.HTTP_500_INTERNAL_SERVER_ERROR,
}

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================


def get_request_id(request: Request) -> str:
    """Get or generate request ID from request state or RequestContext."""
    ctx = getattr(request.state, "context", None)
    if ctx and getattr(ctx, "request_id", None):
        return ctx.request_id
    return getattr(request.state, "request_id", str(uuid4()))


def error_response(message: str, code: str, request_id: str, details: List | None = None) -> dict:
    """Build consistent error response structure using ErrorResponse model."""
    # Use response helper to construct standard error envelope
    payload = make_error(code=code, message=message, details=details, request=None)
    # attach requestId explicitly when available
    # Use mode='json' to ensure datetime objects are serialized to ISO format strings
    result = payload.model_dump(mode="json")
    if request_id and not result.get("requestId"):
        result["requestId"] = request_id
    return result


# ============================================================================
# EXCEPTION HANDLERS
# ============================================================================


async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    """Handle AppException and subclasses.

    Maps business logic exceptions to appropriate HTTP status codes and
    returns consistent error response format.
    """
    request_id = get_request_id(request)
    http_status = ERROR_CODE_TO_STATUS.get(exc.error_code, status.HTTP_500_INTERNAL_SERVER_ERROR)

    logger.warning(
        "AppException",
        error_code=exc.error_code,
        message=exc.message,
        status_code=http_status,
        request_id=request_id,
        path=request.url.path,
        method=request.method,
    )

    return JSONResponse(
        status_code=http_status,
        content=error_response(exc.message, exc.error_code, request_id),
    )


async def validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Handle Pydantic RequestValidationError.

    Converts Pydantic validation errors to consistent error format with
    detailed field-level information.
    """
    request_id = get_request_id(request)
    print(exc.errors())  # Debugging: Log raw validation errors

    # Extract validation error details
    details = []
    for error in exc.errors():
        field_path = ".".join(str(loc) for loc in error["loc"][1:])
        details.append(
            {
                "field": field_path or "root",
                "message": error["msg"],
                "type": error["type"],
            }
        )
    print(details)  # Debugging: Log extracted error details

    logger.warning(
        "ValidationError",
        field_count=len(details),
        request_id=request_id,
        path=request.url.path,
        method=request.method,
    )

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=error_response(
            "Request validation failed", "VALIDATION_ERROR", request_id, details
        ),
    )


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Handle FastAPI HTTPException.

    Wraps HTTP exceptions (from enforce_policy, authorization, etc.) in the
    standard ErrorResponse format to ensure consistent error response structure
    across all endpoints.
    """
    request_id = get_request_id(request)

    # Map HTTP status codes to error codes
    status_to_code = {
        status.HTTP_400_BAD_REQUEST: "BAD_REQUEST",
        status.HTTP_401_UNAUTHORIZED: "UNAUTHORIZED",
        status.HTTP_403_FORBIDDEN: "FORBIDDEN",
        status.HTTP_404_NOT_FOUND: "NOT_FOUND",
        status.HTTP_409_CONFLICT: "CONFLICT",
        status.HTTP_422_UNPROCESSABLE_ENTITY: "VALIDATION_ERROR",
        status.HTTP_500_INTERNAL_SERVER_ERROR: "INTERNAL_ERROR",
    }

    error_code = status_to_code.get(exc.status_code, "HTTP_ERROR")
    error_message = exc.detail if isinstance(exc.detail, str) else str(exc.detail)

    # Only log authorization/security related errors at warning level
    if exc.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN):
        logger.warning(
            "HTTPException",
            status_code=exc.status_code,
            error_code=error_code,
            message=error_message,
            request_id=request_id,
            path=request.url.path,
            method=request.method,
        )

    return JSONResponse(
        status_code=exc.status_code,
        content=error_response(error_message, error_code, request_id),
    )


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Handle unexpected exceptions (catch-all).

    Logs full stack trace and returns generic error response without
    exposing internal implementation details.
    """
    request_id = get_request_id(request)
    logger.exception(
        "Unhandled exception",
        request_id=request_id,
        path=request.url.path,
        method=request.method,
    )

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=error_response(
            "An unexpected error occurred. Please contact support.", "INTERNAL_ERROR", request_id
        ),
    )
