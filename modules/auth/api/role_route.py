"""
Role management routes with RBAC/ABAC authorization.
Provides endpoints for role CRUD and permission assignment.
"""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core.database import get_db
from core.dependencies import AdminUserPolicy
from core.metadata_dependencies import get_audit_metadata
from core.request_context import AuditableMetadata
from core.schemas.response_models import SuccessResponse
from modules.auth.models.auth_model import Permission, Role, RolePermission, UserRole
from modules.auth.schemas.authorization_schema import (
    BulkPermissionAssignRequest,
    RoleCreate,
    RoleRead,
    RoleUpdate,
)
from modules.auth.utilities.audit.audit_logger import create_audit_logger
from modules.auth.utilities.cache_invalidator import invalidate_role
from modules.auth.utilities.policies.policy_enforcer import enforce_policy

router = APIRouter()


@router.get("", response_model=SuccessResponse[List[RoleRead]])
async def list_roles(
    current_user: AdminUserPolicy,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """
    List all system roles with pagination.
    Requires: read:role:all permission
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="list",
        resource_type="role",
        db=db,
        required_permission="read:role:all",
    )

    try:
        query = (
            select(Role)
            .options(selectinload(Role.permissions))
            .limit(limit)
            .offset(offset)
            .order_by(Role.id)
        )
        result = await db.execute(query)
        roles = result.scalars().unique().all()

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="list_roles",
            metadata={
                "limit": limit,
                "offset": offset,
                "count": len(roles),
                "ip_address": audit.ip_address,
            },
        )

        return SuccessResponse(
            data=[RoleRead.model_validate(r) for r in roles], requestId=audit.request_id
        )

    except Exception as e:
        logger.error(f"List roles error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="list_roles_failed",
            severity="medium",
            description=f"Failed to list roles: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to list roles")


@router.get("/{role_id}", response_model=SuccessResponse[RoleRead])
async def get_role(
    role_id: int,
    current_user: AdminUserPolicy,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Get a specific role by ID with all associated permissions.
    Requires: read:role:all permission
    """
    try:
        await enforce_policy(
            user_id=current_user.id,
            action="read",
            resource_type="role",
            resource_id=str(role_id),
            db=db,
            required_permission="read:role:all",
        )
        query = select(Role).where(Role.id == role_id).options(selectinload(Role.permissions))
        result = await db.execute(query)
        role = result.scalar_one_or_none()

        if not role:
            raise HTTPException(status_code=404, detail="Role not found")

        return SuccessResponse(data=RoleRead.model_validate(role), requestId=audit.request_id)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get role error: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to retrieve role")


@router.post("", response_model=SuccessResponse[RoleRead])
async def create_role(
    role_data: RoleCreate,
    current_user: AdminUserPolicy,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Create a new role with optional initial permissions.
    Requires: manage:role:all permission
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="create",
        resource_type="role",
        db=db,
        required_permission="manage:role:all",
    )

    try:
        # Check if role already exists
        existing_query = select(Role).where(Role.name == role_data.name)
        result = await db.execute(existing_query)
        if result.scalar_one_or_none():
            raise HTTPException(status_code=409, detail=f"Role '{role_data.name}' already exists")

        # Create new role
        new_role = Role(
            name=role_data.name,
            display_name=role_data.display_name,
            description=role_data.description,
            priority=role_data.priority,
            is_system=False,
            is_active=True,
        )

        db.add(new_role)
        await db.commit()
        await db.refresh(new_role)

        # Assign initial permissions if provided
        if role_data.permission_ids:
            for perm_id in role_data.permission_ids:
                perm_query = select(Permission).where(Permission.id == perm_id)
                perm_result = await db.execute(perm_query)
                permission = perm_result.scalar_one_or_none()

                if not permission:
                    logger.warning(f"Permission {perm_id} not found, skipping")
                    continue

                role_perm = RolePermission(role_id=new_role.id, permission_id=perm_id)
                db.add(role_perm)

            await db.commit()

        # Reload role with permissions
        query = select(Role).where(Role.id == new_role.id).options(selectinload(Role.permissions))
        result = await db.execute(query)
        new_role = result.scalar_one()

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="create_role",
            resource_type="role",
            resource_id=str(new_role.id),
            metadata={
                "role_name": role_data.name,
                "permission_count": len(role_data.permission_ids or []),
                "ip_address": audit.ip_address,
            },
        )

        logger.info(f"Role created: {role_data.name} by user {current_user.id}")
        return SuccessResponse(data=RoleRead.model_validate(new_role), requestId=audit.request_id)

    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Create role error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="create_role_failed",
            severity="high",
            description=f"Failed to create role: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to create role")


@router.put("/{role_id}", response_model=SuccessResponse[RoleRead])
async def update_role(
    role_id: int,
    role_data: RoleUpdate,
    current_user: AdminUserPolicy,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Update role details (display_name, description, is_active).
    Cannot modify role name or priority (immutable).
    Requires: manage:role:all permission
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="update",
        resource_type="role",
        resource_id=str(role_id),
        db=db,
        required_permission="manage:role:all",
    )

    try:
        query = select(Role).where(Role.id == role_id)
        result = await db.execute(query)
        role = result.scalar_one_or_none()

        if not role:
            raise HTTPException(status_code=404, detail="Role not found")

        if role.is_system:
            raise HTTPException(status_code=403, detail="Cannot modify system roles")

        # Update mutable fields
        if role_data.display_name is not None:
            role.display_name = role_data.display_name
        if role_data.description is not None:
            role.description = role_data.description
        if role_data.is_active is not None:
            role.is_active = role_data.is_active

        await db.commit()
        await db.refresh(role)

        # Invalidate cache for all users with this role
        await invalidate_role(role_id)

        # Reload with permissions
        query = select(Role).where(Role.id == role_id).options(selectinload(Role.permissions))
        result = await db.execute(query)
        role = result.scalar_one()

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="update_role",
            resource_type="role",
            resource_id=str(role_id),
            metadata={
                "role_name": role.name,
                "ip_address": audit.ip_address,
            },
        )

        logger.info(f"Role updated: {role.name} by user {current_user.id}")
        return SuccessResponse(data=RoleRead.model_validate(role), requestId=audit.request_id)

    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Update role error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="update_role_failed",
            severity="high",
            description=f"Failed to update role: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to update role")


@router.delete("/{role_id}", response_model=SuccessResponse[dict])
async def delete_role(
    role_id: int,
    current_user: AdminUserPolicy,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Delete a role (must not have any users assigned).
    Requires: manage:role:all permission
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="delete",
        resource_type="role",
        resource_id=str(role_id),
        db=db,
        required_permission="manage:role:all",
    )

    try:
        query = select(Role).where(Role.id == role_id)
        result = await db.execute(query)
        role = result.scalar_one_or_none()

        if not role:
            raise HTTPException(status_code=404, detail="Role not found")

        if role.is_system:
            raise HTTPException(status_code=403, detail="Cannot delete system roles")

        # Check if role has any users assigned
        user_role_query = select(UserRole).where(
            (UserRole.role_id == role_id) & (UserRole.is_active)
        )
        result = await db.execute(user_role_query)
        if result.scalar_one_or_none():
            raise HTTPException(
                status_code=409, detail="Cannot delete role - it is assigned to one or more users"
            )

        role_name = role.name
        await db.delete(role)

        # Also delete role-permission associations
        rp_query = select(RolePermission).where(RolePermission.role_id == role_id)
        result = await db.execute(rp_query)
        role_perms = result.scalars().all()
        for rp in role_perms:
            await db.delete(rp)

        await db.commit()

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="delete_role",
            resource_type="role",
            resource_id=str(role_id),
            metadata={
                "role_name": role_name,
                "ip_address": audit.ip_address,
            },
        )

        logger.info(f"Role deleted: {role_name} by user {current_user.id}")
        return SuccessResponse(
            data={"success": True, "message": f"Role '{role_name}' deleted"},
            requestId=audit.request_id,
        )

    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Delete role error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="delete_role_failed",
            severity="high",
            description=f"Failed to delete role: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to delete role")


@router.post("/{role_id}/permissions/{permission_id}", response_model=SuccessResponse[dict])
async def assign_permission_to_role(
    role_id: int,
    permission_id: int,
    current_user: AdminUserPolicy,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Assign a permission to a role.
    Requires: manage:role:all permission
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="assign_permission",
        resource_type="role",
        resource_id=str(role_id),
        db=db,
        required_permission="manage:role:all",
    )

    try:
        # Verify role exists
        role_query = select(Role).where(Role.id == role_id)
        role_result = await db.execute(role_query)
        role = role_result.scalar_one_or_none()

        if not role:
            raise HTTPException(status_code=404, detail="Role not found")

        if role.is_system:
            raise HTTPException(status_code=403, detail="Cannot modify system role permissions")

        # Verify permission exists
        perm_query = select(Permission).where(Permission.id == permission_id)
        perm_result = await db.execute(perm_query)
        permission = perm_result.scalar_one_or_none()

        if not permission:
            raise HTTPException(status_code=404, detail="Permission not found")

        # Check if already assigned
        existing_query = select(RolePermission).where(
            (RolePermission.role_id == role_id) & (RolePermission.permission_id == permission_id)
        )
        result = await db.execute(existing_query)
        if result.scalar_one_or_none():
            raise HTTPException(status_code=409, detail="Permission already assigned to role")

        role_perm = RolePermission(role_id=role_id, permission_id=permission_id)
        db.add(role_perm)
        await db.commit()

        # Invalidate cache
        await invalidate_role(role_id)

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="assign_permission_to_role",
            resource_type="role",
            resource_id=str(role_id),
            metadata={
                "role_name": role.name,
                "permission_name": permission.full_name,
                "ip_address": audit.ip_address,
            },
        )

        logger.info(
            f"Permission {permission.full_name} assigned to role {role.name} by user {current_user.id}"
        )
        return SuccessResponse(
            data={"success": True, "message": "Permission assigned to role"},
            requestId=audit.request_id,
        )

    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Assign permission to role error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="assign_permission_failed",
            severity="high",
            description=f"Failed to assign permission: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to assign permission")


@router.delete("/{role_id}/permissions/{permission_id}", response_model=SuccessResponse[dict])
async def revoke_permission_from_role(
    role_id: int,
    permission_id: int,
    current_user: AdminUserPolicy,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Revoke a permission from a role.
    Requires: manage:role:all permission
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="revoke_permission",
        resource_type="role",
        resource_id=str(role_id),
        db=db,
        required_permission="manage:role:all",
    )

    try:
        # Verify role exists
        role_query = select(Role).where(Role.id == role_id)
        role_result = await db.execute(role_query)
        role = role_result.scalar_one_or_none()

        if not role:
            raise HTTPException(status_code=404, detail="Role not found")

        if role.is_system:
            raise HTTPException(status_code=403, detail="Cannot modify system role permissions")

        # Get the role-permission relationship
        rp_query = select(RolePermission).where(
            (RolePermission.role_id == role_id) & (RolePermission.permission_id == permission_id)
        )
        rp_result = await db.execute(rp_query)
        role_perm = rp_result.scalar_one_or_none()

        if not role_perm:
            raise HTTPException(status_code=404, detail="Permission not assigned to this role")

        # Get permission for audit log
        perm_query = select(Permission).where(Permission.id == permission_id)
        perm_result = await db.execute(perm_query)
        permission = perm_result.scalar_one()

        await db.delete(role_perm)
        await db.commit()

        # Invalidate cache
        await invalidate_role(role_id)

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="revoke_permission_from_role",
            resource_type="role",
            resource_id=str(role_id),
            metadata={
                "role_name": role.name,
                "permission_name": permission.full_name,
                "ip_address": audit.ip_address,
            },
        )

        logger.info(
            f"Permission {permission.full_name} revoked from role {role.name} by user {current_user.id}"
        )
        return SuccessResponse(
            data={"success": True, "message": "Permission revoked from role"},
            requestId=audit.request_id,
        )

    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Revoke permission from role error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="revoke_permission_failed",
            severity="high",
            description=f"Failed to revoke permission: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to revoke permission")


@router.post("/{role_id}/permissions/bulk-assign")
async def bulk_assign_permissions_to_role(
    role_id: int,
    request: BulkPermissionAssignRequest,
    current_user: AdminUserPolicy,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Assign multiple permissions to a role in bulk.
    Requires: manage:role:all permission
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="bulk_assign_permissions",
        resource_type="role",
        resource_id=str(role_id),
        db=db,
        required_permission="manage:role:all",
    )

    try:
        if request.role_id != role_id:
            raise HTTPException(status_code=400, detail="Role ID mismatch")

        # Verify role exists
        role_query = select(Role).where(Role.id == role_id)
        role_result = await db.execute(role_query)
        role = role_result.scalar_one_or_none()

        if not role:
            raise HTTPException(status_code=404, detail="Role not found")

        if role.is_system:
            raise HTTPException(status_code=403, detail="Cannot modify system role permissions")

        assigned_count = 0
        skipped_count = 0

        for perm_id in request.permission_ids:
            try:
                # Check if already assigned
                existing_query = select(RolePermission).where(
                    (RolePermission.role_id == role_id) & (RolePermission.permission_id == perm_id)
                )
                result = await db.execute(existing_query)
                if result.scalar_one_or_none():
                    skipped_count += 1
                    continue

                role_perm = RolePermission(role_id=role_id, permission_id=perm_id)
                db.add(role_perm)
                assigned_count += 1

            except Exception as e:
                logger.warning(f"Failed to assign permission {perm_id}: {str(e)}")
                skipped_count += 1

        await db.commit()

        # Invalidate cache
        await invalidate_role(role_id)

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="bulk_assign_permissions",
            resource_type="role",
            resource_id=str(role_id),
            metadata={
                "role_name": role.name,
                "assigned_count": assigned_count,
                "skipped_count": skipped_count,
                "ip_address": audit.ip_address,
            },
        )

        logger.info(
            f"Bulk assigned {assigned_count} permissions to role {role.name} by user {current_user.id}"
        )
        return SuccessResponse(
            data={
                "success": True,
                "message": f"Assigned {assigned_count} permissions, skipped {skipped_count}",
                "assigned_count": assigned_count,
                "skipped_count": skipped_count,
            },
            requestId=audit.request_id,
        )

    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Bulk assign permissions error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="bulk_assign_permissions_failed",
            severity="high",
            description=f"Failed to bulk assign permissions: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to bulk assign permissions")
