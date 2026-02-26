"""
Enhanced middleware for request tracking with centralized context.

Replaces the simple RequestIDMiddleware with a comprehensive context manager
that handles request ID, IP address, user agent, and other metadata.
"""

from uuid import uuid4

from fastapi import Request
from loguru import logger
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from core.request_context import RequestContext


class RequestContextMiddleware(BaseHTTPMiddleware):
    """
    Middleware that creates and manages RequestContext for all requests.

    - Generates unique request IDs
    - Extracts IP address, user agent, method, path
    - Stores everything in RequestContext in request.state.context
    - Available to all downstream handlers, services, and dependencies

    This replaces the old RequestIDMiddleware with a more comprehensive approach.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        """Create RequestContext and attach to request."""
        # Generate unique request ID
        request_id = str(uuid4())

        # Extract request metadata
        ip_address = None
        if request.client:
            ip_address = request.client.host

        user_agent = request.headers.get("user-agent")
        method = request.method
        path = str(request.url.path)

        # Create context
        context = RequestContext(
            request_id=request_id,
            ip_address=ip_address,
            user_agent=user_agent,
            method=method,
            path=path,
        )

        # Store in request state
        request.state.context = context

        # Add to logger context for all logs in this request
        logger.contextualize(request_id=request_id, ip_address=ip_address, path=path, method=method)

        logger.debug(f"Request started: {method} {path} from {ip_address}")

        # Process request
        response = await call_next(request)

        # Add request ID to response header
        response.headers["X-Request-ID"] = request_id

        return response
