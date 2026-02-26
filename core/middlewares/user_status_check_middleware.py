"""Middleware to enforce user approval and blocking status across all protected endpoints."""

from typing import Callable

from fastapi import Request
from loguru import logger
from sqlalchemy import select
from starlette.middleware.base import BaseHTTPMiddleware

from core.database import get_db
from core.exceptions.exceptions import ForbiddenError
from core.security import decode_token
from modules.auth.models.auth_model import ApprovalStatus, User


class UserStatusCheckMiddleware(BaseHTTPMiddleware):
    """
    Middleware that enforces user status (approval, blocking) for protected endpoints.

    Rules:
    - Approved users: Full access to all endpoints
    - Pending users: Can login, logout, refresh tokens, view own profile only
    - Rejected users: Cannot access any protected endpoints
    - Blocked users: Cannot access any endpoints except logout

    Public endpoints (no auth required) bypass these checks.
    """

    # Endpoints allowed for pending users
    PENDING_USER_ALLOWED = {
        "/api/v1/auth/logout",
        "/api/v2/auth/logout",
        "/api/v1/auth/me",
        "/api/v2/auth/me",
        "/api/v1/auth/refresh",
        "/api/v2/auth/refresh",
    }

    # Endpoints allowed for blocked users (only logout)
    BLOCKED_USER_ALLOWED = {
        "/api/v1/auth/logout",
        "/api/v2/auth/logout",
    }

    # Public endpoints that don't require auth checks
    PUBLIC_ENDPOINTS = {
        "/api/v1/auth/login",
        "/api/v2/auth/login",
        "/api/v1/auth/register",
        "/api/v2/auth/register",
        "/api/v1/auth/admin/init-credentials",
        "/api/v2/auth/admin/init-credentials",
        "/health",
        "/version",
        "/",
    }

    async def dispatch(self, request: Request, call_next: Callable):
        """Check user status before processing request."""
        try:
            path = request.url.path

            # Skip checks for public endpoints
            if any(path.startswith(public) for public in self.PUBLIC_ENDPOINTS):
                response = await call_next(request)
                return response

            # Extract user_id from JWT token in cookie
            user_id = None
            access_token = request.cookies.get("access_token")

            if access_token:
                try:
                    payload = decode_token(access_token)
                    token_type = payload.get("type")
                    if token_type == "access":
                        user_id = payload.get("sub")
                except Exception as e:
                    logger.debug(f"Failed to decode token in middleware: {str(e)}")
                    # Token decode failure is handled by auth dependency, allow request through
                    response = await call_next(request)
                    return response

            # If no user_id, skip status check - auth dependency will handle it
            if not user_id:
                response = await call_next(request)
                return response

            # Fetch user for status check
            async for db in get_db():
                try:
                    query = select(User).where(User.id == user_id)
                    result = await db.execute(query)
                    user = result.scalar_one_or_none()

                    if not user:
                        response = await call_next(request)
                        return response

                    # Blocked users - only allow logout
                    if user.is_blocked:
                        if not any(
                            path.startswith(allowed) for allowed in self.BLOCKED_USER_ALLOWED
                        ):
                            logger.warning(f"Blocked user {user_id} attempted access to {path}")
                            raise ForbiddenError(
                                message=(
                                    f"Your account has been blocked. Reason: {user.blocked_reason}"
                                )
                            )

                    # Rejected users - deny access to all protected endpoints
                    if user.approval_status == ApprovalStatus.REJECTED.value:
                        logger.warning(f"Rejected user {user_id} attempted access to {path}")
                        raise ForbiddenError(
                            message="Your account has been rejected. Access denied."
                        )

                    # Pending users - only allow specific endpoints
                    if (
                        user.approval_status == ApprovalStatus.PENDING.value
                        and not user.is_superuser
                    ):
                        if not any(
                            path.startswith(allowed) for allowed in self.PENDING_USER_ALLOWED
                        ):
                            logger.warning(f"Pending user {user_id} attempted access to {path}")
                            raise ForbiddenError(
                                message="Your account is pending approval. Please wait for admin approval to access this endpoint."
                            )

                except Exception as e:
                    logger.error(f"UserStatusCheckMiddleware error: {str(e)}")
                    # On error, allow request through
                    break

            response = await call_next(request)
            return response

        except Exception as e:
            logger.error(f"UserStatusCheckMiddleware error: {str(e)}")
            response = await call_next(request)
            return response
