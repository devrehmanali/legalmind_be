"""
User management routes with RBAC/ABAC authorization.
Provides endpoints for user approval, rejection, and status management.
"""

import math
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from commons.role_protection import ActionType, SelfActionException
from core.database import get_db
from core.dependencies import AdminUser
from core.metadata_dependencies import get_audit_metadata
from core.request_context import AuditableMetadata
from core.schemas.response_models import PaginationMeta, SuccessResponse
from modules.auth.schemas.auth_schema import (
    ApprovalStatus,
    UserApprovalRequest,
    UserApprovalResponse,
    UserResponse,
)
from modules.auth.services import user_service
from modules.auth.utilities.audit.audit_logger import create_audit_logger
from modules.auth.utilities.policies.policy_enforcer import enforce_policy

router = APIRouter()


@router.get("", response_model=SuccessResponse[List[UserResponse]])
async def list_users(
    current_user: AdminUser,
    approval_status: Optional[str] = Query(
        None, description="Filter by approval status: pending, approved, rejected"
    ),
    is_blocked: Optional[bool] = Query(None, description="Filter by blocked status"),
    limit: int = Query(10, ge=1, le=100, description="Number of results per page"),
    offset: int = Query(0, ge=0, description="Number of results to skip"),
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    List users with optional filtering by approval_status and is_blocked.
    Requires: read:user:all permission
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="list",
        resource_type="user",
        db=db,
        required_permission="read:user:all",
    )

    try:
        # Validate approval_status if provided
        if approval_status and approval_status not in [s.value for s in ApprovalStatus]:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid approval_status. Must be one of: {', '.join([s.value for s in ApprovalStatus])}",
            )

        users, total_count = await user_service.list_users(
            db=db,
            approval_status=approval_status,
            is_blocked=is_blocked,
            limit=limit,
            offset=offset,
        )

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="list_users",
            metadata={
                "approval_status": approval_status,
                "is_blocked": is_blocked,
                "limit": limit,
                "offset": offset,
                "total_count": total_count,
                "ip_address": audit.ip_address,
            },
        )

        page = (offset // limit) + 1
        total_pages = math.ceil(total_count / limit) if limit > 0 else 1
        meta = PaginationMeta(page=page, limit=limit, total=total_count, totalPages=total_pages)
        return SuccessResponse(
            data=[UserResponse.model_validate(user) for user in users],
            meta=meta,
            requestId=audit.request_id,
        )

    except HTTPException:
        raise
    except Exception as e:
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="list_users_failed",
            severity="medium",
            description=f"Failed to list users: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to list users")


@router.get("/{user_id}", response_model=SuccessResponse[UserResponse])
async def get_user(
    user_id: int,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Get a specific user by ID.
    Requires: read:user:all permission
    """
    try:
        await enforce_policy(
            user_id=current_user.id,
            action="read",
            resource_type="user",
            resource_id=str(user_id),
            db=db,
            required_permission="read:user:all",
        )
        user = await user_service.get_user_by_id(user_id, db)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        return SuccessResponse(data=UserResponse.model_validate(user), requestId=audit.request_id)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get user error: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to retrieve user")


@router.post("/{user_id}/approve", response_model=SuccessResponse[UserApprovalResponse])
async def approve_user(
    user_id: int,
    request: UserApprovalRequest,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Approve a pending user (admin only).
    Requires: manage:user:all permission

    Security:
    - Current user cannot approve themselves
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="approve",
        resource_type="user",
        resource_id=str(user_id),
        db=db,
        required_permission="manage:user:all",
    )

    try:
        # Security check: prevent self-approval
        if current_user.id == user_id:
            raise SelfActionException(ActionType.APPROVE_USER, "User cannot approve themselves")

        success = await user_service.approve_user(
            user_id=user_id, approved_by=current_user.id, db=db, reason=request.reason
        )
        if not success:
            raise HTTPException(status_code=404, detail="User not found")

        user = await user_service.get_user_by_id(user_id, db)

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="approve_user",
            resource_type="user",
            resource_id=str(user_id),
            metadata={
                "reason": request.reason if request.reason else "",
                "ip_address": audit.ip_address,
            },
        )

        logger.info(f"User {user_id} approved by admin {current_user.id}")
        return SuccessResponse(
            data=UserApprovalResponse.model_validate(user), requestId=audit.request_id
        )

    except SelfActionException as e:
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="approve_user_self_denied",
            severity="medium",
            description=f"User attempted to approve themselves: {str(e)}",
        )
        raise HTTPException(status_code=403, detail=str(e))

    except HTTPException:
        raise
    except Exception as e:
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="approve_user_failed",
            severity="high",
            description=f"Failed to approve user {user_id}: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to approve user")


@router.post("/{user_id}/reject", response_model=SuccessResponse[UserApprovalResponse])
async def reject_user(
    user_id: int,
    request: UserApprovalRequest,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Reject a pending user (admin only).
    Requires: manage:user:all permission

    Security:
    - Current user cannot reject themselves
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="reject",
        resource_type="user",
        resource_id=str(user_id),
        db=db,
        required_permission="manage:user:all",
    )

    try:
        # Security check: prevent self-rejection
        if current_user.id == user_id:
            raise SelfActionException(ActionType.REJECT_USER, "User cannot reject themselves")

        success = await user_service.reject_user(
            user_id=user_id, rejected_by=current_user.id, db=db, reason=request.reason
        )
        if not success:
            raise HTTPException(status_code=404, detail="User not found")

        user = await user_service.get_user_by_id(user_id, db)

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="reject_user",
            resource_type="user",
            resource_id=str(user_id),
            metadata={
                "reason": request.reason if request.reason else "",
                "ip_address": audit.ip_address,
            },
        )

        logger.info(f"User {user_id} rejected by admin {current_user.id}")
        return SuccessResponse(
            data=UserApprovalResponse.model_validate(user), requestId=audit.request_id
        )

    except SelfActionException as e:
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="reject_user_self_denied",
            severity="medium",
            description=f"User attempted to reject themselves: {str(e)}",
        )
        raise HTTPException(status_code=403, detail=str(e))

    except HTTPException:
        raise
    except Exception as e:
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="reject_user_failed",
            severity="high",
            description=f"Failed to reject user {user_id}: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to reject user")


@router.get("/{user_id}/approval-status", response_model=SuccessResponse[dict])
async def get_user_approval_status(
    user_id: int,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Get the approval status of a user.
    Requires: read:user:all permission
    """
    try:
        await enforce_policy(
            user_id=current_user.id,
            action="read",
            resource_type="user",
            resource_id=str(user_id),
            db=db,
            required_permission="read:user:all",
        )
        user = await user_service.get_user_by_id(user_id, db)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        payload = {
            "user_id": user.id,
            "email": user.email,
            "approval_status": user.approval_status,
            "approved_at": user.approved_at,
            "approved_by": user.approved_by,
            "rejected_at": user.rejected_at,
            "rejected_by": user.rejected_by,
            "rejected_reason": user.rejected_reason,
        }
        return SuccessResponse(data=payload, requestId=audit.request_id)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get approval status error: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to get approval status")
