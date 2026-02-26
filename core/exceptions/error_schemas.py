"""Error response schemas following FastAPI best practices.

These schemas provide proper response documentation in OpenAPI/Swagger
and ensure type safety for error responses.
"""

from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ErrorDetail(BaseModel):
    """Individual validation error detail."""

    field: str = Field(..., description="Field path that caused the error")
    message: str = Field(..., description="Error message")
    type: str = Field(..., description="Error type/code")


class ErrorResponse(BaseModel):
    """Standard error response format.

    All errors from the API follow this format for consistency and
    proper OpenAPI documentation.
    """

    message: str = Field(..., description="Human-readable error message")
    code: str = Field(..., description="Machine-readable error code")
    details: Optional[List[ErrorDetail]] = Field(
        None, description="Additional error details (typically validation errors)"
    )


class ErrorEnvelope(BaseModel):
    """Error response envelope with metadata.

    Wraps the error response with request tracking information.
    """

    error: ErrorResponse = Field(..., description="Error information")
    request_id: str = Field(..., description="Unique request identifier for tracing")

    class Config:
        json_schema_extra = {
            "example": {
                "error": {
                    "message": "User not found",
                    "code": "NOT_FOUND",
                },
                "request_id": "550e8400-e29b-41d4-a716-446655440000",
            }
        }


class ValidationErrorEnvelope(ErrorEnvelope):
    """Validation error response with detailed field errors."""

    error: ErrorResponse = Field(..., description="Validation error information")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "error": {
                    "message": "Request validation failed",
                    "code": "VALIDATION_ERROR",
                    "details": [
                        {
                            "field": "email",
                            "message": "invalid email format",
                            "type": "value_error.email",
                        }
                    ],
                },
                "request_id": "550e8400-e29b-41d4-a716-446655440000",
            }
        }
    )
