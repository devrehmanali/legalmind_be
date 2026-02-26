"""Authorization-related API endpoints for current user roles/permissions."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.database import get_db
from core.dependencies import CurrentUserWithStatusCheck
from core.metadata_dependencies import get_audit_metadata
from core.request_context import AuditableMetadata
from core.schemas.response_models import SuccessResponse
from modules.auth.schemas.authorization_schema import RoleRead, UserWithRolesRead
from modules.auth.services import authorization_service
from modules.auth.utilities.policies.policy_enforcer import enforce_policy

router = APIRouter()


@router.get("/me/roles", response_model=SuccessResponse[List[RoleRead]])
async def get_my_roles(
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Return active roles for current user.

    This endpoint is safe to expose to the frontend since it only returns role names
    and display data (no low-level permission internals).
    """
    await enforce_policy(
        user_id=current_user.id,
        action="read",
        resource_type="user",
        resource_id=str(current_user.id),
        db=db,
    )

    roles = await authorization_service.get_user_roles(current_user.id, db)
    return SuccessResponse(data=roles, requestId=audit.request_id)


@router.get("/me/permissions", response_model=SuccessResponse[UserWithRolesRead])
async def get_my_permissions(
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    full: bool = Query(
        False,
        description="If true, request full computed permissions (admin-only or controlled via config)",
    ),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Return roles and computed permissions for the current user.

    Security considerations:
    - By default (`full=false`) the endpoint only returns permissions whose prefix
      is listed in `FRONTEND_VISIBLE_PERMISSION_PREFIXES` (config). This avoids exposing
      internal permission names to the client.
    - If `full=true` then the request is allowed only when `ALLOW_CLIENT_FULL_PERMISSION_READ`
      is enabled in configuration or the requester is an admin.
    """
    await enforce_policy(
        user_id=current_user.id,
        action="read_permissions",
        resource_type="user",
        resource_id=str(current_user.id),
        db=db,
    )

    # Fetch roles
    roles = await authorization_service.get_user_roles(current_user.id, db)

    # Fetch computed permissions
    perms = await authorization_service.get_user_permissions(current_user.id, db)

    # If full requested, require admin or config flag
    if full:
        if not settings.allow_client_full_permission_read:
            is_admin = await authorization_service.is_user_admin(current_user.id, db)
            if not is_admin:
                raise HTTPException(status_code=403, detail="Full permission read not allowed")
        # return full permission list
        visible_perms = list(perms)
    else:
        prefixes = settings.frontend_visible_permission_prefixes_list
        if not prefixes:
            # Don't return internal permissions by default unless configured
            visible_perms = []
        else:
            visible_perms = [p for p in perms if any(p.startswith(pref) for pref in prefixes)]

    return SuccessResponse(
        data=UserWithRolesRead(
            id=current_user.id,
            email=current_user.email,
            is_active=current_user.is_active,
            created_at=current_user.created_at,
            roles=roles,
            permissions=visible_perms,
        ),
        requestId=audit.request_id,
    )
