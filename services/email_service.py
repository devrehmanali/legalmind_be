"""
Email service for sending user notifications with i18n support.

Functional approach for email operations including:
- User status notifications (approval, rejection, blocking, unblocking)
- Email token generation and verification
- Template rendering and email sending

Supports internationalized routing for frontend login URLs:
- English: /{FRONTEND_URL}/en/auth
- Arabic: /{FRONTEND_URL}/ar/auth

All email functions accept an optional 'locale' parameter (default: "en").
Future enhancement: Store user locale preference in User.metadata_ and auto-detect.
"""

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import resend
from jinja2 import Environment, FileSystemLoader, select_autoescape
from jose import jwt
from loguru import logger

from core.config import settings

resend.api_key = settings.resend_api_key

TEMPLATES_DIR = Path(__file__).parent.parent / "templates" / "emails"

jinja_env = Environment(
    loader=FileSystemLoader(TEMPLATES_DIR),
    autoescape=select_autoescape(["html", "xml"]),
)


# ==================== Utility Functions ====================


def get_user_locale(user_metadata: dict) -> str:
    """
    Extract user's preferred locale from metadata.

    Args:
        user_metadata: User's metadata dictionary

    Returns:
        Locale code ('en' or 'ar'). Defaults to 'en' if not set.
    """
    return user_metadata.get("locale", "en") if user_metadata else "en"


def _generate_email_token(user_id: int, action: str) -> str:
    """Generate a JWT token for email actions."""
    expires_delta = timedelta(hours=settings.email_token_expire_hours)
    expire = datetime.now(timezone.utc) + expires_delta
    to_encode = {"sub": str(user_id), "action": action, "exp": expire}
    encoded_jwt = jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)
    return encoded_jwt


def _verify_email_token(token: str, expected_action: str) -> Optional[int]:
    """Verify email token and return user_id if valid."""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        user_id = payload.get("sub")
        action = payload.get("action")
        if action != expected_action or not user_id:
            return None
        return int(user_id)
    except Exception as e:
        logger.error(f"Email token verification failed: {e}")
        return None


def _render_template(template_name: str, context: dict) -> str:
    """Render an email template with the given context."""
    template = jinja_env.get_template(template_name)
    return template.render(**context)


# ==================== Email Sending Functions ====================


def send_email_sync(to: str, subject: str, html_content: str) -> dict:
    """
    Send email synchronously using Resend API.

    Args:
        to: Recipient email address
        subject: Email subject
        html_content: HTML content of the email

    Returns:
        Dictionary with success status and response/error
    """
    try:
        params = {
            "from": f"{settings.email_from_name} <{settings.email_from}>",
            "to": [to],
            "subject": subject,
            "html": html_content,
        }
        response = resend.Emails.send(params)
        logger.info(f"Email sent to {to}: {response}")
        return {"success": True, "response": response}
    except Exception as e:
        logger.error(f"Failed to send email to {to}: {e}")
        return {"success": False, "error": str(e)}


async def send_email_async(to: str, subject: str, html_content: str) -> dict:
    """
    Send email asynchronously.

    Args:
        to: Recipient email address
        subject: Email subject
        html_content: HTML content of the email

    Returns:
        Dictionary with success status and response/error
    """
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, send_email_sync, to, subject, html_content)


# ==================== Status Change Email Functions ====================


async def send_account_approved_email(user_email: str, user_name: str, locale: str = "en") -> dict:
    """
    Send account approval email.

    Args:
        user_email: User's email address
        user_name: User's display name
        locale: User's preferred locale (en or ar). Default: en
    """
    context = {
        "user_name": user_name,
        "login_url": f"{settings.frontend_url}/{locale}/auth",
        "support_email": settings.email_from,
        "year": datetime.now().year,
    }
    html_content = _render_template("account_approved.html", context)
    return await send_email_async(
        to=user_email, subject="Your Account Has Been Approved", html_content=html_content
    )


async def send_account_rejected_email(
    user_email: str, user_name: str, reason: Optional[str] = None, locale: str = "en"
) -> dict:
    """
    Send account rejection email.

    Args:
        user_email: User's email address
        user_name: User's display name
        reason: Reason for rejection
        locale: User's preferred locale (en or ar). Default: en
    """
    context = {
        "user_name": user_name,
        "reason": reason or "Your account did not meet our requirements.",
        "support_email": settings.email_from,
        "year": datetime.now().year,
    }
    html_content = _render_template("account_rejected.html", context)
    return await send_email_async(
        to=user_email, subject="Account Registration Update", html_content=html_content
    )


async def send_account_blocked_email(
    user_email: str, user_name: str, reason: Optional[str] = None, locale: str = "en"
) -> dict:
    """
    Send account blocked email.

    Args:
        user_email: User's email address
        user_name: User's display name
        reason: Reason for blocking
        locale: User's preferred locale (en or ar). Default: en
    """
    context = {
        "user_name": user_name,
        "reason": reason or "Your account has been temporarily blocked due to policy violations.",
        "support_email": settings.email_from,
        "year": datetime.now().year,
    }
    html_content = _render_template("account_blocked.html", context)
    return await send_email_async(
        to=user_email,
        subject="Account Status Update - Action Required",
        html_content=html_content,
    )


async def send_account_unblocked_email(user_email: str, user_name: str, locale: str = "en") -> dict:
    """
    Send account unblocked email.

    Args:
        user_email: User's email address
        user_name: User's display name
        locale: User's preferred locale (en or ar). Default: en
    """
    context = {
        "user_name": user_name,
        "login_url": f"{settings.frontend_url}/{locale}/auth",
        "support_email": settings.email_from,
        "year": datetime.now().year,
    }
    html_content = _render_template("account_unblocked.html", context)
    return await send_email_async(
        to=user_email, subject="Your Account Has Been Unblocked", html_content=html_content
    )


async def send_user_status_change_email(
    user_email: str,
    user_name: str,
    status: str,
    reason: Optional[str] = None,
    locale: str = "en",
) -> dict:
    """
    Send status change email based on status type.

    Args:
        user_email: User's email address
        user_name: User's display name
        status: Status type (approved, rejected, blocked, unblocked)
        reason: Reason for status change (optional)
        locale: User's preferred locale (en or ar). Default: en
    """
    status_map = {
        "approved": send_account_approved_email,
        "rejected": send_account_rejected_email,
        "blocked": send_account_blocked_email,
        "unblocked": send_account_unblocked_email,
    }

    email_func = status_map.get(status.lower())
    if not email_func:
        logger.error(f"Unknown status: {status}")
        return {"success": False, "error": f"Unknown status: {status}"}

    if status.lower() in ["rejected", "blocked"]:
        return await email_func(user_email, user_name, reason, locale)
    else:
        return await email_func(user_email, user_name, locale)


# ==================== Token Management Functions ====================


def generate_approval_token(user_id: int) -> str:
    """Generate an approval token for a user."""
    return _generate_email_token(user_id, "approve")


def generate_rejection_token(user_id: int) -> str:
    """Generate a rejection token for a user."""
    return _generate_email_token(user_id, "reject")


def verify_approval_token(token: str) -> Optional[int]:
    """Verify an approval token and return user_id if valid."""
    return _verify_email_token(token, "approve")


def verify_rejection_token(token: str) -> Optional[int]:
    """Verify a rejection token and return user_id if valid."""
    return _verify_email_token(token, "reject")
