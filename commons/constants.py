from typing import Dict, Tuple

from core.config import settings

RATE_LIMITS: Dict[str, Tuple[int, int]] = {
    "login": (5, 60),
    "register": (3, 60),
    "password_reset": (3, 3600),
    "refresh_token": (30, 60),
}

# Cookie settings
COOKIE_SETTINGS = {
    "httponly": True,
    "secure": settings.environment == "production",  # HTTPS only in production
    "samesite": "lax",
    "path": "/",
}
