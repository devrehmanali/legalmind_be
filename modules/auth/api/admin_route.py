"""
Admin management routes for RBAC/ABAC system.
Provides endpoints for role and permission management.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.dependencies import AdminUser
from core.metadata_dependencies import get_audit_metadata
from core.request_context import AuditableMetadata
from core.schemas.response_models import SuccessResponse
from modules.auth.schemas.authorization_schema import (
    AdminCredentialsResetRequest,
    AdminCredentialsResponse,
)
from modules.auth.utilities.audit.audit_logger import create_audit_logger
from modules.auth.utilities.policies.policy_enforcer import enforce_policy

router = APIRouter()


@router.get("/credentials", response_model=SuccessResponse[AdminCredentialsResponse])
async def get_admin_credentials(
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Get admin account credentials.
    Only accessible by admin users.
    """
    # This endpoint would typically return stored credentials
    # For security, we don't store passwords in plain text
    # This is mainly for initial setup

    await enforce_policy(
        user_id=current_user.id,
        action="read",
        resource_type="admin",
        db=db,
    )

    raise HTTPException(
        status_code=404,
        detail="Admin credentials are not stored. Use /admin/reset-credentials to generate new ones.",
    )


@router.post("/reset-credentials", response_model=SuccessResponse[AdminCredentialsResponse])
async def reset_admin_credentials(
    request: AdminCredentialsResetRequest,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Reset admin account credentials.
    Only accessible by admin users.
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="reset_credentials",
        resource_type="admin",
        db=db,
    )

    try:
        # Log the action
        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="reset_admin_credentials",
            request_info={"reset_password": request.regenerate_password},
        )

        # Implementation would reset the admin password
        # For now, return a placeholder response
        return SuccessResponse(
            data=AdminCredentialsResponse(
                email="admin@islamicai.com",
                password="*** Password reset functionality not implemented ***",
                display_name="System Administrator",
                message="Password reset not implemented in this version",
            ),
            requestId=audit.request_id,
        )

    except Exception as e:
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="admin_credential_reset_failed",
            severity="high",
            description=f"Failed to reset admin credentials: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to reset credentials")


@router.get("/health", response_model=SuccessResponse[dict])
async def admin_health_check(
    current_user: AdminUser,
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Simple health check for admin panel.
    Verifies admin authentication is working.
    """
    await enforce_policy(
        user_id=current_user.id,
        action="health_check",
        resource_type="admin",
        db=None,
    )

    return SuccessResponse(
        data={
            "status": "ok",
            "admin_id": current_user.id,
            "admin_email": current_user.email,
            "message": "Admin API is healthy",
        },
        requestId=audit.request_id,
    )
