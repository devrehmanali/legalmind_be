"""Rate limiter middleware and configuration."""

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Dict

from fastapi import Request, status
from fastapi.responses import JSONResponse
from loguru import logger

from commons.constants import RATE_LIMITS


class SimpleRateLimiter:
    """Simple in-memory rate limiter for development/testing."""

    def __init__(self):
        """Initialize rate limiter."""
        self.requests: Dict[str, list] = defaultdict(list)

    def is_allowed(self, key: str, limit: int, window_seconds: int) -> bool:
        """
        Check if request is allowed under rate limit.

        Args:
            key: Unique identifier for rate limiting (e.g., "endpoint:ip_address")
            limit: Number of requests allowed within the window
            window_seconds: Time window in seconds

        Returns:
            True if request is allowed, False if rate limited
        """
        now = datetime.utcnow()
        cutoff = now - timedelta(seconds=window_seconds)

        # Remove old requests outside the window
        self.requests[key] = [req_time for req_time in self.requests[key] if req_time > cutoff]

        if len(self.requests[key]) < limit:
            self.requests[key].append(now)
            return True

        return False


rate_limiter = SimpleRateLimiter()


async def check_rate_limit(request: Request, endpoint: str) -> bool:
    """
    Check if request passes rate limit for endpoint.

    Args:
        request: FastAPI request object
        endpoint: Endpoint identifier for looking up limits

    Returns:
        True if request is allowed, False if rate limited
    """
    ip = request.client.host
    limit, window = RATE_LIMITS.get(endpoint, (100, 60))

    if not rate_limiter.is_allowed(f"{endpoint}:{ip}", limit, window):
        logger.warning(f"Rate limit exceeded for {ip} on {endpoint}")
        return False

    return True


def rate_limit_exceeded_response() -> JSONResponse:
    """Generate rate limit exceeded response."""
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={
            "success": False,
            "error": {
                "code": "RATE_LIMIT_EXCEEDED",
                "message": "Too many requests. Please try again later.",
            },
        },
    )
