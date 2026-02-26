"""Shared Pydantic models for API requests and responses."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    version: str
    services: dict
    api_versions: list[str]
