"""
Permission management routes with RBAC/ABAC authorization.
Provides endpoints for creating, reading, updating, and deleting permissions.
"""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.dependencies import CurrentUser
from core.metadata_dependencies import get_audit_metadata
from core.request_context import AuditableMetadata
from core.schemas.response_models import SuccessResponse
from modules.auth.models.auth_model import Permission, RolePermission
from modules.auth.schemas.authorization_schema import (
    PermissionCreate,
    PermissionRead,
    PermissionUpdate,
)
from modules.auth.utilities.audit.audit_logger import create_audit_logger
from modules.auth.utilities.constants import Permissions
from modules.auth.utilities.policies.policy_enforcer import enforce_policy

router = APIRouter()


@router.get("", response_model=SuccessResponse[List[PermissionRead]])
async def list_permissions(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """
    List all system permissions with pagination.
    Requires: read:role:all permission
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="list",
        resource_type="permission",
        db=db,
        required_permission=Permissions.get_permission_string(Permissions.READ_ROLES),
    )

    try:
        query = select(Permission).limit(limit).offset(offset).order_by(Permission.id)
        result = await db.execute(query)
        permissions = result.scalars().all()

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="list_permissions",
            metadata={
                "limit": limit,
                "offset": offset,
                "count": len(permissions),
                "ip_address": audit.ip_address,
            },
        )

        return SuccessResponse(
            data=[PermissionRead.model_validate(p) for p in permissions], requestId=audit.request_id
        )

    except Exception as e:
        logger.error(f"List permissions error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="list_permissions_failed",
            severity="medium",
            description=f"Failed to list permissions: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to list permissions")


@router.get("/{permission_id}", response_model=SuccessResponse[PermissionRead])
async def get_permission(
    permission_id: int,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Get a specific permission by ID.
    Requires: read:role:all permission
    """
    try:
        await enforce_policy(
            user_id=current_user.id,
            action="read",
            resource_type="permission",
            resource_id=str(permission_id),
            db=db,
            required_permission=Permissions.get_permission_string(Permissions.READ_ROLES),
        )
        query = select(Permission).where(Permission.id == permission_id)
        result = await db.execute(query)
        permission = result.scalar_one_or_none()

        if not permission:
            raise HTTPException(status_code=404, detail="Permission not found")

        return SuccessResponse(
            data=PermissionRead.model_validate(permission), requestId=audit.request_id
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get permission error: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to retrieve permission")


@router.post("", response_model=SuccessResponse[PermissionRead])
async def create_permission(
    permission_data: PermissionCreate,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Create a new permission.
    Requires: manage:role:all permission
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="create",
        resource_type="permission",
        db=db,
        required_permission=Permissions.get_permission_string(Permissions.MANAGE_ROLES),
    )

    try:
        # Check if permission already exists
        full_name = f"{permission_data.action}:{permission_data.resource}:{permission_data.scope}"
        existing_query = select(Permission).where(
            (Permission.action == permission_data.action)
            & (Permission.resource == permission_data.resource)
            & (Permission.scope == permission_data.scope)
        )
        result = await db.execute(existing_query)
        if result.scalar_one_or_none():
            raise HTTPException(status_code=409, detail=f"Permission '{full_name}' already exists")

        # Create new permission
        new_permission = Permission(
            resource=permission_data.resource,
            action=permission_data.action,
            scope=permission_data.scope,
            description=permission_data.description,
            condition_schema=permission_data.condition_schema,
            is_system=False,
        )

        db.add(new_permission)
        await db.commit()
        await db.refresh(new_permission)

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="create_permission",
            resource_type="permission",
            resource_id=str(new_permission.id),
            metadata={
                "permission_name": full_name,
                "ip_address": audit.ip_address,
            },
        )

        logger.info(f"Permission created: {full_name} by user {current_user.id}")
        return SuccessResponse(
            data=PermissionRead.model_validate(new_permission), requestId=audit.request_id
        )

    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Create permission error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="create_permission_failed",
            severity="high",
            description=f"Failed to create permission: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to create permission")


@router.put("/{permission_id}", response_model=SuccessResponse[PermissionRead])
async def update_permission(
    permission_id: int,
    permission_data: PermissionUpdate,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Update a permission's description and conditions.
    Cannot modify resource/action/scope (immutable).
    Requires: manage:role:all permission
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="update",
        resource_type="permission",
        resource_id=str(permission_id),
        db=db,
        required_permission=Permissions.get_permission_string(Permissions.MANAGE_ROLES),
    )

    try:
        query = select(Permission).where(Permission.id == permission_id)
        result = await db.execute(query)
        permission = result.scalar_one_or_none()

        if not permission:
            raise HTTPException(status_code=404, detail="Permission not found")

        if permission.is_system:
            raise HTTPException(status_code=403, detail="Cannot modify system permissions")

        # Update mutable fields
        if permission_data.description is not None:
            permission.description = permission_data.description
        if permission_data.condition_schema is not None:
            permission.condition_schema = permission_data.condition_schema

        await db.commit()
        await db.refresh(permission)

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="update_permission",
            resource_type="permission",
            resource_id=str(permission_id),
            metadata={
                "permission_name": permission.full_name,
                "ip_address": audit.ip_address,
            },
        )

        logger.info(f"Permission updated: {permission.full_name} by user {current_user.id}")
        return SuccessResponse(
            data=PermissionRead.model_validate(permission), requestId=audit.request_id
        )

    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Update permission error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="update_permission_failed",
            severity="high",
            description=f"Failed to update permission: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to update permission")


@router.delete("/{permission_id}", response_model=SuccessResponse[dict])
async def delete_permission(
    permission_id: int,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Delete a permission (must not be assigned to any roles).
    Requires: manage:role:all permission
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="delete",
        resource_type="permission",
        resource_id=str(permission_id),
        db=db,
        required_permission=Permissions.get_permission_string(Permissions.MANAGE_ROLES),
    )

    try:
        query = select(Permission).where(Permission.id == permission_id)
        result = await db.execute(query)
        permission = result.scalar_one_or_none()

        if not permission:
            raise HTTPException(status_code=404, detail="Permission not found")

        if permission.is_system:
            raise HTTPException(status_code=403, detail="Cannot delete system permissions")

        # Check if permission is assigned to any roles
        role_perm_query = select(RolePermission).where(
            RolePermission.permission_id == permission_id
        )
        result = await db.execute(role_perm_query)
        if result.scalar_one_or_none():
            raise HTTPException(
                status_code=409,
                detail="Cannot delete permission - it is assigned to one or more roles",
            )

        permission_name = permission.full_name
        await db.delete(permission)
        await db.commit()

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="delete_permission",
            resource_type="permission",
            resource_id=str(permission_id),
            metadata={
                "permission_name": permission_name,
                "ip_address": audit.ip_address,
            },
        )

        logger.info(f"Permission deleted: {permission_name} by user {current_user.id}")
        return SuccessResponse(
            data={"success": True, "message": f"Permission '{permission_name}' deleted"},
            requestId=audit.request_id,
        )

    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Delete permission error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="delete_permission_failed",
            severity="high",
            description=f"Failed to delete permission: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to delete permission")
