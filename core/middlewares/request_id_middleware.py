"""Middleware for request tracking and correlation.

Generates unique request IDs, attaches them to request state,
and includes them in response headers for traceability.
"""

from uuid import uuid4

from fastapi import Request
from loguru import logger
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Middleware that generates and tracks unique request IDs.

    - Generates a UUID for each request
    - Stores it in request.state.request_id
    - Adds X-Request-ID header to response
    - Useful for distributed tracing and request correlation
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        """Process request and attach request ID."""
        # Generate unique request ID
        request_id = str(uuid4())
        request.state.request_id = request_id

        # Add request ID to logger context (if using contextvars-based logging)
        logger.contextualize(request_id=request_id)

        # Call the actual endpoint
        response = await call_next(request)

        # Add request ID to response header
        response.headers["X-Request-ID"] = request_id

        return response
