"""
Request context management for storing request-level metadata.

This module provides a centralized way to manage request metadata like
IP address, user agent, request ID, etc., without polluting business models.

Usage in middleware:
    request.state.context = RequestContext(
        request_id="uuid",
        ip_address="192.168.0.1",
        user_agent="Mozilla/...",
        user_id=123,
    )

Usage in endpoints/services:
    context = request.state.context
    logger.info(f"Request from {context.ip_address}")
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional

# Pydantic Schemas for when you need metadata in request/response bodies
from pydantic import BaseModel, Field


@dataclass
class RequestContext:
    """
    Centralized context for all request-level metadata.

    Stored in request.state.context and populated by middlewares.
    This keeps business models clean from system metadata.

    Attributes:
        request_id: Unique request identifier (UUID)
        ip_address: Client IP address
        user_agent: Client user agent string
        user_id: Authenticated user ID (if authenticated)
        user_email: Authenticated user email (if authenticated)
        timestamp: Request start time
        method: HTTP method
        path: Request path
        extra_metadata: Arbitrary metadata dict for extensibility
    """

    request_id: str
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    user_id: Optional[int] = None
    user_email: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.utcnow)
    method: Optional[str] = None
    path: Optional[str] = None
    extra_metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert context to dictionary for logging."""
        return {
            "request_id": self.request_id,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "user_id": self.user_id,
            "user_email": self.user_email,
            "timestamp": self.timestamp.isoformat(),
            "method": self.method,
            "path": self.path,
            "extra_metadata": self.extra_metadata,
        }

    def add_metadata(self, key: str, value: Any) -> None:
        """Add arbitrary metadata to the context."""
        self.extra_metadata[key] = value

    def get_metadata(self, key: str, default: Any = None) -> Any:
        """Retrieve metadata by key."""
        return self.extra_metadata.get(key, default)


class RequestMetadataBase(BaseModel):
    """
    Base Pydantic schema for request metadata.

    Use this when you need to include metadata in request/response bodies.
    Don't mix this with every schema - only use where needed.

    Example usage:
        class MyRequest(RequestMetadataBase):
            business_field: str
            # Inherits: request_id, ip_address, user_agent, user_id
    """

    request_id: str = Field(..., description="Unique request identifier")
    ip_address: Optional[str] = Field(None, description="Client IP address")
    user_agent: Optional[str] = Field(None, description="Client user agent")
    user_id: Optional[int] = Field(None, description="Authenticated user ID")


class AuditableMetadata(BaseModel):
    """
    Metadata specifically for audit logging.

    Use this when you need to log audit trails with request context.
    """

    request_id: str = Field(..., description="Unique request identifier")
    ip_address: Optional[str] = Field(None, description="Client IP address")
    user_agent: Optional[str] = Field(None, description="Client user agent")
    user_id: Optional[int] = Field(None, description="Audited user ID (not the requester)")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Action timestamp")
    method: str = Field(..., description="HTTP method")
    path: str = Field(..., description="Request path")
    extra: Dict[str, Any] = Field(default_factory=dict, description="Additional context")


class CacheableMetadata(BaseModel):
    """
    Metadata for cache operations.

    Use this when you need to cache user data with request context.
    """

    request_id: str = Field(..., description="Unique request identifier")
    user_id: int = Field(..., description="User ID")
    user_email: Optional[str] = Field(None, description="User email")
    cached_at: datetime = Field(default_factory=datetime.utcnow)
    ttl_seconds: int = Field(default=3600, description="Cache TTL in seconds")
