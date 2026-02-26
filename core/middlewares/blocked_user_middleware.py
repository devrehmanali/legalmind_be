"""Middleware to check blocked user status and reject access."""

from typing import Callable

from fastapi import Request
from loguru import logger
from sqlalchemy import select
from starlette.middleware.base import BaseHTTPMiddleware

from core.database import get_db
from core.exceptions.exceptions import ForbiddenError
from modules.auth.models.auth_model import User


class BlockedUserMiddleware(BaseHTTPMiddleware):
    """
    Middleware that checks if the authenticated user is blocked.

    If a blocked user attempts any API request (except logout), reject with 403.
    This provides early enforcement of user blocks at the middleware level.

    Order: Should be applied after authentication middleware so that
    current_user info is available in request.
    """

    # Endpoints that are allowed for blocked users (logout, etc.)
    ALLOWED_FOR_BLOCKED = {
        "/api/v1/auth/logout",
        "/api/v2/auth/logout",
        "/api/v1/auth/me",  # Allow checking own info
        "/api/v2/auth/me",
    }

    async def dispatch(self, request: Request, call_next: Callable):
        """Check if user is blocked before processing request."""
        try:
            # Only check for authenticated requests (have user_id in request)
            # The user_id would be set by auth middleware
            user_id = request.state.user_id if hasattr(request.state, "user_id") else None

            if user_id:
                # Check if this path is excluded
                path = request.url.path
                if not any(path.startswith(allowed) for allowed in self.ALLOWED_FOR_BLOCKED):
                    # Check if user is blocked
                    async for db in get_db():
                        query = select(User).where(User.id == user_id)
                        result = await db.execute(query)
                        user = result.scalar_one_or_none()

                        if user and user.is_blocked:
                            logger.warning(f"Blocked user {user_id} attempted access to {path}")
                            # Raise domain-level exception to be handled centrally
                            raise ForbiddenError(
                                message=(
                                    f"Your account has been blocked. Reason: {user.blocked_reason}"
                                )
                            )
                        break

            # User not blocked or not authenticated, allow request
            response = await call_next(request)
            return response

        except Exception as e:
            logger.error(f"BlockedUserMiddleware error: {str(e)}")
            # On error, allow the request through and let other handlers deal with it
            response = await call_next(request)
            return response
