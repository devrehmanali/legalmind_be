"""Authentication utilities for password hashing and JWT tokens."""

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.database import get_db
from modules.auth.schemas.auth_schema import UserResponse

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# HTTP Bearer token security scheme for OpenAPI documentation
security = HTTPBearer(
    scheme_name="Bearer Authentication",
    description="Enter your JWT token",
    auto_error=False,
)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against a hash."""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Generate password hash."""
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create JWT access token with short expiration."""
    to_encode = data.copy()

    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(
            minutes=settings.access_token_expire_minutes
        )

    to_encode.update({"exp": expire, "type": "access"})
    encoded_jwt = jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)
    return encoded_jwt


def create_refresh_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create JWT refresh token with long expiration."""
    to_encode = data.copy()

    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        # Default refresh token expires in 7 days
        expire = datetime.now(timezone.utc) + timedelta(days=7)

    to_encode.update({"exp": expire, "type": "refresh"})
    encoded_jwt = jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)
    return encoded_jwt


def decode_token(token: str) -> dict:
    """Decode and verify JWT token."""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Get current authenticated user from access_token cookie.
    This dependency validates the access_token JWT from HTTP-only cookie and returns the authenticated user.
    It integrates with FastAPI's dependency injection system.
    Args:
        request: FastAPI request object
        db: Database session from dependency injection
    Returns:
        User: The authenticated user object
    Raises:
        HTTPException: 401 if token is invalid, expired, or user not found
        HTTPException: 403 if user account is inactive
    """
    from modules.auth.models import User

    # Get access token from cookie
    access_token = request.cookies.get("access_token")

    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_token(access_token)

    # Verify token type
    token_type = payload.get("type")
    if token_type != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        # user = db.query(User).filter(User.id == int(user_id)).first()
        user = await db.get(User, int(user_id))
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if user.is_active is False:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is inactive",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Prevent blocked users from accessing protected endpoints
        if getattr(user, "is_blocked", False):
            # Log the blocked access attempt
            try:
                from modules.auth.utilities.audit.audit_logger import create_audit_logger

                audit_logger = create_audit_logger(db)
                await audit_logger.log_security_event(
                    user_id=user.id,
                    event_type="blocked_user_access_attempt",
                    severity="high",
                    description=f"Blocked user {user.id} attempted to access protected resource",
                )
            except Exception:
                # Don't let audit logging errors prevent the rejection
                pass

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is blocked",
                headers={"WWW-Authenticate": "Bearer"},
            )

        return UserResponse.model_validate(user)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID in token",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user_from_refresh(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Get current user from refresh_token cookie for token refresh operations.
    Args:
        request: FastAPI request object
        db: Database session from dependency injection
    Returns:
        User: The authenticated user object
    Raises:
        HTTPException: 401 if refresh token is invalid, expired, or user not found
    """
    from modules.auth.models import User

    # Get refresh token from cookie
    refresh_token = request.cookies.get("refresh_token")

    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token not found",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_token(refresh_token)

    # Verify token type
    token_type = payload.get("type")
    if token_type != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        # user = db.query(User).filter(User.id == int(user_id)).first()
        user = await db.get(User, int(user_id))
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if user.is_active is False:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is inactive",
                headers={"WWW-Authenticate": "Bearer"},
            )

        return user
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID in token",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user_auth0(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Get current authenticated user from Auth0 token or internal JWT.
    Supports both Authorization header (Bearer token) and cookie.

    Args:
        request: FastAPI request object
        db: Database session from dependency injection

    Returns:
        UserResponse: The authenticated user object

    Raises:
        HTTPException: 401 if token is invalid or user not found
    """
    from core.auth0_client import auth0_client
    from modules.auth.models import User

    # Try bearer token first, then cookie
    token = None

    if request.headers.get("Authorization"):
        auth_header = request.headers.get("Authorization")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]

    if not token:
        token = request.cookies.get("access_token")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Try Auth0 verification first if enabled
    if settings.auth0_enabled:
        try:
            from loguru import logger

            payload = await auth0_client.verify_token(token)
            user_info = auth0_client.extract_user_info(payload)

            # Look up user in database
            from sqlalchemy import select

            stmt = select(User).where(User.email == user_info.get("email"))
            result = await db.execute(stmt)
            existing_user = result.scalar_one_or_none()

            if not existing_user:
                # Auto-create user from Auth0 for first login
                logger.info(f"Auto-creating user from Auth0: {user_info.get('email')}")
                new_user = User(
                    email=user_info.get("email"),
                    full_name=user_info.get("name", user_info.get("email")),
                    hashed_password="",
                    is_active=True,
                )
                db.add(new_user)
                await db.flush()
                await db.refresh(new_user)
                existing_user = new_user

            if existing_user.is_active is False:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="User account is inactive",
                    headers={"WWW-Authenticate": "Bearer"},
                )

            if getattr(existing_user, "is_blocked", False):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="User account is blocked",
                    headers={"WWW-Authenticate": "Bearer"},
                )

            return UserResponse.model_validate(existing_user)

        except JWTError:
            logger.warning("Auth0 token validation failed, falling back to internal JWT")
            # Fall through to internal JWT validation

    # Fall back to internal JWT validation
    try:
        payload = decode_token(token)

        token_type = payload.get("type")
        if token_type != "access":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type",
                headers={"WWW-Authenticate": "Bearer"},
            )

        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )

        user = await db.get(User, int(user_id))
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if user.is_active is False:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is inactive",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if getattr(user, "is_blocked", False):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is blocked",
                headers={"WWW-Authenticate": "Bearer"},
            )

        return UserResponse.model_validate(user)

    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID in token",
            headers={"WWW-Authenticate": "Bearer"},
        )
