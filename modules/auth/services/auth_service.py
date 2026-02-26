"""Authentication Service - Business logic for auth operations."""

import secrets
from datetime import timedelta

from google.auth.transport import requests
from google.oauth2 import id_token
from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.exceptions import ConflictError, UnauthorizedError, ValidationError
from core.security import (
    create_access_token,
    create_refresh_token,
    get_password_hash,
    verify_password,
)
from modules.auth.models import User
from modules.auth.schemas import (
    AuthTokenResponse,
    UserCreate,
    UserLogin,
    UserResponse,
)
from modules.auth.utilities.seeders import AuthSeeder


async def register_user(
    user_data: UserCreate,
    db: AsyncSession,
) -> AuthTokenResponse:
    """
    Register a new user.
    Returns:
        AuthTokenResponse with access_token, refresh_token, and user info
    """

    # 1️⃣ Check if user already exists
    result = await db.execute(select(User).where(User.email == user_data.email))
    existing_user = result.scalar_one_or_none()

    if existing_user:
        raise ConflictError("Email already registered")

    # 2️⃣ Create user
    hashed_password = get_password_hash(user_data.password)
    db_user = User(
        email=user_data.email,
        full_name=user_data.full_name,
        hashed_password=hashed_password,
    )

    db.add(db_user)

    # 3️⃣ Flush to get ID without committing yet
    await db.flush()  # ⭐ IMPORTANT
    user_id = db_user.id

    # 4️⃣ Commit transaction
    await db.commit()
    # Assign default role to newly registered user (idempotent)
    try:
        await AuthSeeder.assign_default_user_role(db, db_user)
    except Exception as e:
        # Log but don't fail registration on role assignment issues
        logger.error(f"Failed to assign default role to user {user_id}: {e}")

    logger.info(f"New user registered: {user_data.email}")

    # 5️⃣ Create tokens
    access_token = create_access_token(
        data={"sub": str(user_id)},
        expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
    )

    refresh_token = create_refresh_token(
        data={"sub": str(user_id)},
        expires_delta=timedelta(days=7),
    )

    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=UserResponse.model_validate(db_user),
    )


async def login_user(
    credentials: UserLogin,
    db: AsyncSession,
) -> AuthTokenResponse:
    from modules.auth.models import ApprovalStatus

    result = await db.execute(select(User).where(User.email == credentials.email))
    user = result.scalar_one_or_none()

    print(f"Login attempt for email: {credentials.email}, user found: {user is not None}")

    if not user or not verify_password(credentials.password, str(user.hashed_password)):
        raise UnauthorizedError("Incorrect email or password")

    if not bool(user.is_active):
        raise ValidationError("Inactive user")

    # Blocked users cannot login
    if getattr(user, "is_blocked", False):
        raise ValidationError("Your account has been blocked")

    # Rejected users cannot login
    if getattr(user, "approval_status", None) == ApprovalStatus.REJECTED.value:
        raise ValidationError("Your account has been rejected")

    access_token = create_access_token(
        data={"sub": str(user.id)},
        expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
    )

    refresh_token = create_refresh_token(
        data={"sub": str(user.id)},
        expires_delta=timedelta(days=7),
    )

    logger.info(f"User logged in: {credentials.email}")

    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=UserResponse.model_validate(user),
    )


async def google_authenticate(google_request, db: AsyncSession) -> AuthTokenResponse:
    """
    Authenticate with Google OAuth token.
    Returns:
        AuthTokenResponse with access_token, refresh_token, and user info
    """
    # Verify the Google token
    google_client_id = settings.google_client_id

    if not google_client_id or google_client_id == "YOUR_GOOGLE_CLIENT_ID_HERE":
        raise ValidationError("Google OAuth is not configured. Please set GOOGLE_CLIENT_ID in .env")

    try:
        idinfo = id_token.verify_oauth2_token(
            google_request.token, requests.Request(), google_client_id
        )
    except ValueError as e:
        logger.error(f"Google token verification failed: {e}")
        raise UnauthorizedError("Invalid Google token")

    # Extract user information from Google token
    email = idinfo.get("email")
    name = idinfo.get("name")

    if not email:
        raise ValidationError("Email not provided by Google")

    # Check if user exists
    user = await db.execute(select(User).where(User.email == email))
    user = user.scalar_one_or_none()

    if not user:
        # Create new user with Google account
        random_password = secrets.token_urlsafe(32)
        hashed_password = get_password_hash(random_password)

        user = User(
            email=email,
            full_name=name or email.split("@")[0],
            hashed_password=hashed_password,
            is_active=True,
        )

        db.add(user)

        # 3️⃣ Flush to get ID without committing yet
        await db.flush()  # ⭐ IMPORTANT
        # 4️⃣ Commit transaction
        await db.commit()
        # Assign default role to newly created Google user (idempotent)
        try:
            await AuthSeeder.assign_default_user_role(db, user)
        except Exception as e:
            logger.error(f"Failed to assign default role to Google user {email}: {e}")

        logger.info(f"New user registered via Google: {email}")
    else:
        logger.info(f"User logged in via Google: {email}")

    # Create tokens
    access_token_expires = timedelta(minutes=settings.access_token_expire_minutes)
    access_token = create_access_token(
        data={"sub": str(user.id)}, expires_delta=access_token_expires
    )

    refresh_token_expires = timedelta(days=7)
    refresh_token = create_refresh_token(
        data={"sub": str(user.id)}, expires_delta=refresh_token_expires
    )

    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=UserResponse.model_validate(user),
    )


def refresh_access_token(user: User) -> str:
    """
    Create a new access token from current user.
    Args:
        user: Current user object
    Returns:
        New access token
    """
    access_token_expires = timedelta(minutes=settings.access_token_expire_minutes)
    access_token = create_access_token(
        data={"sub": str(user.id)}, expires_delta=access_token_expires
    )
    logger.info(f"Access token refreshed for user: {user.email}")
    return access_token


def get_user_info(current_user: UserResponse) -> UserResponse:
    """Get current user information."""
    return UserResponse.model_validate(current_user)
