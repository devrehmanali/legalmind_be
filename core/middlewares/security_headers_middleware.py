"""Security headers middleware for production hardening."""

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Middleware to add security headers to all responses."""

    async def dispatch(self, request: Request, call_next) -> Response:
        """
        Add security headers to response.

        Headers added:
        - X-Content-Type-Options: nosniff (prevents MIME sniffing)
        - X-Frame-Options: DENY (prevents clickjacking)
        - X-XSS-Protection: 1; mode=block (XSS protection header)
        - Strict-Transport-Security (HSTS for HTTPS)
        - Content-Security-Policy (CSP)
        """
        response = await call_next(request)

        # Prevent MIME sniffing
        response.headers["X-Content-Type-Options"] = "nosniff"

        # Prevent clickjacking
        response.headers["X-Frame-Options"] = "DENY"

        # XSS protection
        response.headers["X-XSS-Protection"] = "1; mode=block"

        # HSTS (enable HTTPS enforcement)
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        # Content Security Policy (allows Swagger UI and basic resources)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://unpkg.com; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://unpkg.com https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data: https:; "
            "connect-src 'self'"
        )

        # Remove server header to avoid fingerprinting
        # response.headers.pop("Server", None)

        # Add custom security header
        response.headers["X-API-Version"] = "1.0"

        return response
