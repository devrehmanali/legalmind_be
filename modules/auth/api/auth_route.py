"""Authentication API routes."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from commons.constants import COOKIE_SETTINGS
from core.database import get_db
from core.dependencies import CurrentUser
from core.metadata_dependencies import get_audit_metadata
from core.request_context import AuditableMetadata
from core.schemas.response_models import SuccessResponse
from core.security import get_current_user_from_refresh
from modules.auth.schemas import (
    UserCreate,
    UserLogin,
    UserResponse,
)
from modules.auth.schemas.authorization_schema import AdminCredentialsResponse
from modules.auth.services.auth_service import (
    get_user_info,
    login_user,
    refresh_access_token,
    register_user,
)
from modules.auth.utilities.policies.policy_enforcer import enforce_policy
from modules.auth.utilities.seeders import seed_admin_account

router = APIRouter()

# Default cookie expiration times (in seconds)
ACCESS_TOKEN_EXPIRE_SECONDS = 15 * 60  # 15 minutes
REFRESH_TOKEN_EXPIRE_SECONDS = 7 * 24 * 60 * 60  # 7 days


@router.post(
    "/register", response_model=SuccessResponse[UserResponse], status_code=status.HTTP_201_CREATED
)
async def register(
    user_data: UserCreate,
    response: Response,
    audit: AuditableMetadata = Depends(get_audit_metadata),
    db: AsyncSession = Depends(get_db),
):
    """
    Register a new user.

    - **email**: User's email address (must be unique)
    - **password**: User's password (min 6 characters)
    - **full_name**: User's full name

    Sets access_token and refresh_token in HTTP-only cookies.
    Returns user information only (no tokens in response).
    """
    logger.info(
        f"Registration attempt: email={user_data.email}, ip={audit.ip_address}, request_id={audit.request_id}"
    )

    auth_response = await register_user(user_data, db)

    logger.info(f"User registered successfully: {auth_response.user.id}, email={user_data.email}")

    response.set_cookie(
        key="access_token",
        value=auth_response.access_token,
        max_age=ACCESS_TOKEN_EXPIRE_SECONDS,
        **COOKIE_SETTINGS,
    )
    response.set_cookie(
        key="refresh_token",
        value=auth_response.refresh_token,
        max_age=REFRESH_TOKEN_EXPIRE_SECONDS,
        **COOKIE_SETTINGS,
    )

    return SuccessResponse(data=auth_response.user, requestId=audit.request_id)


@router.post("/login", response_model=SuccessResponse[UserResponse])
async def login(
    credentials: UserLogin,
    response: Response,
    audit: AuditableMetadata = Depends(get_audit_metadata),
    db: AsyncSession = Depends(get_db),
):
    """
    Login an existing user.

    - **email**: User's email address
    - **password**: User's password (min 6 characters)

    Sets access_token and refresh_token in HTTP-only cookies.
    Returns user information only (no tokens in response).
    """
    logger.info(
        f"Login attempt: email={credentials.email}, ip={audit.ip_address}, request_id={audit.request_id}"
    )

    auth_response = await login_user(credentials, db)

    logger.info(f"Login successful: user={auth_response.user.id}, email={credentials.email}")

    response.set_cookie(
        key="access_token",
        value=auth_response.access_token,
        max_age=ACCESS_TOKEN_EXPIRE_SECONDS,
        **COOKIE_SETTINGS,
    )
    response.set_cookie(
        key="refresh_token",
        value=auth_response.refresh_token,
        max_age=REFRESH_TOKEN_EXPIRE_SECONDS,
        **COOKIE_SETTINGS,
    )

    return SuccessResponse(data=auth_response.user, requestId=audit.request_id)


@router.get("/me", response_model=SuccessResponse[UserResponse])
async def get_current_user_info(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Get current user information.

    Requires valid access_token cookie and policy check.
    Returns user information.
    """
    await enforce_policy(
        user_id=current_user.id,
        action="read",
        resource_type="user",
        resource_id=str(current_user.id),
        resource_owner_id=current_user.id,
        db=db,
    )
    return SuccessResponse(data=get_user_info(current_user), requestId=audit.request_id)


@router.post("/refresh", response_model=SuccessResponse[UserResponse])
async def refresh(
    response: Response,
    current_user=Depends(get_current_user_from_refresh),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Refresh access token using refresh_token cookie.

    Returns a new access_token in a cookie and user information.
    """
    new_access_token = refresh_access_token(current_user)

    # Set new access token cookie
    response.set_cookie(
        key="access_token",
        value=new_access_token,
        max_age=ACCESS_TOKEN_EXPIRE_SECONDS,
        **COOKIE_SETTINGS,
    )

    return SuccessResponse(
        data=UserResponse.model_validate(current_user), requestId=audit.request_id
    )


@router.post("/logout", response_model=SuccessResponse[dict])
async def logout(
    response: Response,
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Logout the current user.

    Clears access_token and refresh_token cookies.
    """
    logger.info(
        f"Logout: user={audit.user_id}, ip={audit.ip_address}, request_id={audit.request_id}"
    )

    # Clear both cookies
    response.delete_cookie(
        key="access_token",
        path="/",
        secure=COOKIE_SETTINGS["secure"],
        httponly=COOKIE_SETTINGS["httponly"],
        samesite=COOKIE_SETTINGS["samesite"],
    )
    response.delete_cookie(
        key="refresh_token",
        path="/",
        secure=COOKIE_SETTINGS["secure"],
        httponly=COOKIE_SETTINGS["httponly"],
        samesite=COOKIE_SETTINGS["samesite"],
    )

    return SuccessResponse(data={}, requestId=audit.request_id)


@router.post("/admin/init-credentials", response_model=SuccessResponse[AdminCredentialsResponse])
async def initialize_admin_credentials(
    db: AsyncSession = Depends(get_db), audit: AuditableMetadata = Depends(get_audit_metadata)
):
    """
    Initialize admin account credentials.
    This endpoint is only available when no admin account exists.
    """
    logger.info(
        f"Admin initialization attempt: ip={audit.ip_address}, request_id={audit.request_id}"
    )

    try:
        admin_creds = await seed_admin_account(db)

        if admin_creds["password"] == "*** Already exists ***":
            raise HTTPException(status_code=409, detail="Admin account already exists")

        logger.info("Admin credentials initialized successfully")
        return SuccessResponse(
            data=AdminCredentialsResponse(
                email=admin_creds["email"],
                password=admin_creds["password"],
                display_name="System Administrator",
            ),
            requestId=audit.request_id,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to initialize admin credentials: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to initialize admin credentials")
