"""
Middleware to populate user information in RequestContext after authentication.

This middleware should be placed AFTER any authentication middleware,
so it can enrich the RequestContext with authenticated user data.
"""

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from core.request_context import RequestContext


class AuthContextMiddleware(BaseHTTPMiddleware):
    """
    Enrich RequestContext with authenticated user information.

    Should be applied after the main authentication.
    Extracts user_id and user_email from request.state (if available)
    and adds them to the RequestContext.

    Note: This assumes your auth middleware/dependency sets
    request.state.user_id and request.state.user_email
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        """Populate user info in context before processing the request.

        This ensures downstream handlers and middlewares (like BlockedUserMiddleware)
        can see the authenticated user information.
        """
        # If context exists, enrich it before handling the request
        if hasattr(request.state, "context"):
            context: RequestContext = request.state.context

            # Extract user data if set by earlier auth middleware
            if hasattr(request.state, "user_id"):
                context.user_id = request.state.user_id

            if hasattr(request.state, "user_email"):
                context.user_email = request.state.user_email

            from loguru import logger

            if context.user_id:
                logger = logger.bind(user_id=context.user_id)

        # Continue processing the request
        response = await call_next(request)
        return response
