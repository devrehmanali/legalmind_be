from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Generic, Optional, TypeVar

from pydantic import BaseModel, Field
from pydantic.generics import GenericModel

T = TypeVar("T")


class PaginationMeta(BaseModel):
    page: int
    limit: int
    total: int
    totalPages: int


class SuccessResponse(GenericModel, Generic[T]):
    success: bool = Field(True, description="Indicates request success")
    data: Optional[T] = Field(None, description="Successful response payload")
    meta: Optional[PaginationMeta] = Field(None, description="Optional pagination metadata")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    requestId: Optional[str] = Field(None, description="Request ID for correlation")


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Optional[Any] = None


class ErrorResponse(BaseModel):
    success: bool = Field(False, description="Indicates request failure")
    error: ErrorDetail
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    requestId: Optional[str] = Field(None, description="Request ID for correlation")
