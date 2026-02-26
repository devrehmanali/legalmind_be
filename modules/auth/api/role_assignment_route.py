"""
Role assignment routes with RBAC/ABAC authorization.
Provides endpoints for assigning, revoking, and managing user roles.

Architecture:
- Routes: Handle HTTP, dependency injection, error handling
- Dependencies: RoleDep (role checks), PermissionDep (permission checks)
- Services: authorization_service (business logic), abac_service (policy evaluation)
- Audit: Comprehensive logging of all actions
"""

from typing import List

from fastapi import APIRouter, Depends, HTTPException
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from commons.role_protection import ActionType, SelfActionException, check_self_action_in_list
from core.database import get_db
from core.dependencies_new import create_permission_dependency
from core.metadata_dependencies import get_audit_metadata
from core.request_context import AuditableMetadata
from core.schemas.response_models import SuccessResponse
from modules.auth.schemas.auth_schema import UserResponse
from modules.auth.schemas.authorization_schema import (
    BulkRoleAssignRequest,
    RoleRead,
    UserRoleAssignRequest,
    UserRoleRead,
)
from modules.auth.services import authorization_service
from modules.auth.services.abac_service import get_abac_service
from modules.auth.utilities.audit.audit_logger import create_audit_logger
from modules.auth.utilities.policies.policy_enforcer import enforce_policy

router = APIRouter()


@router.post("/{user_id}/roles", response_model=SuccessResponse[UserRoleRead])
async def assign_role_to_user(
    user_id: int,
    role_assignment: UserRoleAssignRequest,
    current_user: UserResponse = Depends(create_permission_dependency("update:role:all")),
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Assign a role to a user.

    Requires: update:role:all permission (RBAC check at route level)

    Security checks:
    1. Route level: Permission dependency checks if user has ASSIGN_ROLES permission
    2. Service level: ABAC policies evaluate context (admin active status, no self-assignment)
    3. Audit: All actions logged comprehensively
    """
    audit_logger = create_audit_logger(db)
    abac = get_abac_service(db, audit)

    await enforce_policy(
        user_id=current_user.id,
        action="assign_role",
        resource_type="user",
        resource_id=str(user_id),
        db=db,
    )

    try:
        # ====================================================================
        # ABAC LAYER: Policy evaluation using policy engine
        # ====================================================================
        # Check if admin can perform the assignment (no self-assignment, etc.)
        allowed, policy_reason = await abac.can_assign_role(
            admin_user_id=current_user.id,
            target_user_id=user_id,
            role_id=role_assignment.role_id,
        )

        if not allowed:
            await audit_logger.log_security_event(
                user_id=current_user.id,
                event_type="assign_role_abac_denied",
                severity="medium",
                description=f"ABAC policy denied role assignment: {policy_reason}",
            )
            raise HTTPException(status_code=403, detail=policy_reason)

        # ====================================================================
        # BUSINESS LOGIC: Create the role assignment
        # ====================================================================
        user_role = await authorization_service.assign_role_to_user(
            request=role_assignment, assigned_by=current_user.id, db=db
        )

        # ====================================================================
        # AUDIT LOGGING: Comprehensive action logging
        # ====================================================================
        await audit_logger.log_role_assignment(
            assigned_by=current_user.id,
            target_user_id=user_id,
            role_id=role_assignment.role_id,
            action="assign",
            request_info={
                "ip_address": audit.ip_address,
                "expires_at": str(role_assignment.expires_at)
                if role_assignment.expires_at
                else None,
                "abac_decision": "allow",
                "policy_reason": policy_reason,
            },
        )

        logger.info(
            f"Role {role_assignment.role_id} assigned to user {user_id} by admin {current_user.id}"
        )

        return SuccessResponse(
            data=UserRoleRead.model_validate(
                {
                    **user_role.__dict__,
                    "role_name": user_role.role.name,
                    "role_display_name": user_role.role.display_name,
                }
            ),
            requestId=audit.request_id,
        )

    except SelfActionException as e:
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="assign_role_self_denied",
            severity="medium",
            description=f"User attempted to assign role to themselves: {str(e)}",
        )
        raise HTTPException(status_code=403, detail=str(e))

    except HTTPException:
        raise

    except Exception as e:
        logger.error(f"Assign role error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="assign_role_failed",
            severity="high",
            description=f"Failed to assign role to user {user_id}: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to assign role")


@router.delete("/{user_id}/roles/{role_id}", response_model=SuccessResponse[dict])
async def revoke_role_from_user(
    user_id: int,
    role_id: int,
    current_user: UserResponse = Depends(create_permission_dependency("update:role:all")),
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Revoke a role from a user.

    Requires: update:role:all permission (RBAC check at route level)

    Security checks:
    1. Route level: Permission dependency checks ASSIGN_ROLES permission
    2. Service level: ABAC policies evaluate context
    3. Audit: All actions logged
    """
    audit_logger = create_audit_logger(db)
    abac = get_abac_service(db, audit)

    await enforce_policy(
        user_id=current_user.id,
        action="revoke_role",
        resource_type="user",
        resource_id=str(user_id),
        db=db,
    )

    try:
        # ====================================================================
        # ABAC LAYER: Policy evaluation
        # ====================================================================
        allowed, policy_reason = await abac.can_revoke_role(
            admin_user_id=current_user.id,
            target_user_id=user_id,
            role_id=role_id,
        )

        if not allowed:
            await audit_logger.log_security_event(
                user_id=current_user.id,
                event_type="revoke_role_abac_denied",
                severity="medium",
                description=f"ABAC policy denied role revocation: {policy_reason}",
            )
            raise HTTPException(status_code=403, detail=policy_reason)

        # ====================================================================
        # BUSINESS LOGIC: Revoke role
        # ====================================================================
        success = await authorization_service.revoke_role_from_user(
            user_id=user_id, role_id=role_id, revoked_by=current_user.id, db=db
        )

        if not success:
            raise HTTPException(status_code=404, detail="Role assignment not found")

        # ====================================================================
        # AUDIT LOGGING
        # ====================================================================
        await audit_logger.log_role_assignment(
            assigned_by=current_user.id,
            target_user_id=user_id,
            role_id=role_id,
            action="revoke",
            request_info={
                "ip_address": audit.ip_address,
                "abac_decision": "allow",
                "policy_reason": policy_reason,
            },
        )

        logger.info(f"Role {role_id} revoked from user {user_id} by admin {current_user.id}")

        return SuccessResponse(
            data={"success": True, "message": "Role revoked successfully"},
            requestId=audit.request_id,
        )

    except SelfActionException as e:
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="revoke_role_self_denied",
            severity="medium",
            description=f"User attempted to revoke role from themselves: {str(e)}",
        )
        raise HTTPException(status_code=403, detail=str(e))

    except HTTPException:
        raise

    except Exception as e:
        logger.error(f"Revoke role error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="revoke_role_failed",
            severity="high",
            description=f"Failed to revoke role from user {user_id}: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to revoke role")


@router.get("/{user_id}/roles", response_model=SuccessResponse[List[RoleRead]])
async def get_user_roles(
    user_id: int,
    current_user: UserResponse = Depends(create_permission_dependency("read:role:all")),
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Get all roles assigned to a user.
    Requires: read:role:all permission
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="read",
        resource_type="user",
        resource_id=str(user_id),
        db=db,
    )

    try:
        roles = await authorization_service.get_user_roles(user_id=user_id, db=db)

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="list_user_roles",
            resource_type="user",
            resource_id=str(user_id),
            metadata={"role_count": len(roles), "ip_address": audit.ip_address},
        )

        return SuccessResponse(data=roles, requestId=audit.request_id)

    except Exception as e:
        await db.rollback()
        logger.error(f"Get user roles error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="list_user_roles_failed",
            severity="medium",
            description=f"Failed to list roles for user {user_id}: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to get user roles")


@router.post("/bulk/assign-roles", response_model=SuccessResponse[dict])
async def bulk_assign_roles(
    bulk_request: BulkRoleAssignRequest,
    current_user: UserResponse = Depends(create_permission_dependency("update:role:all")),
    audit: AuditableMetadata = Depends(get_audit_metadata),
    db: AsyncSession = Depends(get_db),
):
    """
    Assign multiple roles to multiple users in bulk.

    Requires: update:role:all permission (RBAC check at route level)

    Security checks:
    1. Route level: Permission dependency checks ASSIGN_ROLES permission
    2. Bulk level: ABAC check that admin cannot include self
    3. Per-assignment: ABAC policy evaluation for each assignment
    4. Audit: Comprehensive logging
    """
    audit_logger = create_audit_logger(db)
    abac = get_abac_service(db, audit)

    await enforce_policy(
        user_id=current_user.id,
        action="bulk_assign",
        resource_type="user",
        db=db,
    )

    try:
        # Security check: prevent self in bulk assignment
        try:
            check_self_action_in_list(
                actor_id=current_user.id,
                target_ids=bulk_request.user_ids,
                action_type=ActionType.BULK_ASSIGN,
                allow_self=False,
            )
        except SelfActionException as e:
            await audit_logger.log_security_event(
                user_id=current_user.id,
                event_type="bulk_assign_self_denied",
                severity="medium",
                description=f"User attempted bulk assign including self: {str(e)}",
            )
            raise HTTPException(status_code=403, detail=str(e))

        assigned_count = 0
        skipped_count = 0
        abac_denied_count = 0

        for user_id in bulk_request.user_ids:
            for role_id in bulk_request.role_ids:
                try:
                    # ====================================================
                    # ABAC CHECK per assignment
                    # ====================================================
                    allowed, policy_reason = await abac.can_assign_role(
                        admin_user_id=current_user.id,
                        target_user_id=user_id,
                        role_id=role_id,
                    )

                    if not allowed:
                        logger.warning(f"ABAC denied bulk assignment: {policy_reason}")
                        abac_denied_count += 1
                        continue

                    # ====================================================
                    # BUSINESS LOGIC
                    # ====================================================
                    await authorization_service.assign_role_to_user(
                        request=UserRoleAssignRequest(
                            user_id=user_id,
                            role_id=role_id,
                            expires_at=bulk_request.expires_at,
                        ),
                        assigned_by=current_user.id,
                        db=db,
                    )
                    assigned_count += 1

                except SelfActionException as e:
                    logger.warning(f"Self-action prevented in bulk: {str(e)}")
                    skipped_count += 1
                except HTTPException:
                    skipped_count += 1
                except Exception as e:
                    logger.warning(f"Failed to assign role {role_id} to user {user_id}: {str(e)}")
                    skipped_count += 1

        # ====================================================================
        # AUDIT LOGGING
        # ====================================================================
        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="bulk_assign_roles",
            metadata={
                "user_count": len(bulk_request.user_ids),
                "role_count": len(bulk_request.role_ids),
                "assigned_count": assigned_count,
                "skipped_count": skipped_count,
                "abac_denied_count": abac_denied_count,
                "ip_address": audit.ip_address,
                "user_agent": audit.user_agent,
            },
        )

        logger.info(
            f"Bulk assigned {assigned_count} role assignments by admin {current_user.id} "
            f"(skipped: {skipped_count}, ABAC denied: {abac_denied_count})"
        )

        return SuccessResponse(
            data={
                "message": f"Assigned roles to {assigned_count} user-role combinations",
                "assigned_count": assigned_count,
                "skipped_count": skipped_count,
                "abac_denied_count": abac_denied_count,
            },
            requestId=audit.request_id,
        )

    except HTTPException:
        raise

    except Exception as e:
        logger.error(f"Bulk assign roles error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="bulk_assign_failed",
            severity="high",
            description=f"Bulk role assignment failed: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to bulk assign roles")
