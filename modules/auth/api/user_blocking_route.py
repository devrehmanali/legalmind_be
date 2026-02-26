"""
User blocking routes with RBAC/ABAC authorization.
Provides endpoints for managing blocked users using hierarchy-based access control.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from commons.role_protection import ActionType, SelfActionException
from core.database import get_db
from core.dependencies import AdminUser
from core.metadata_dependencies import get_audit_metadata
from core.request_context import AuditableMetadata
from core.schemas.response_models import SuccessResponse
from modules.auth.models.auth_model import User
from modules.auth.schemas.authorization_schema import (
    UserBlockRequest,
    UserUnblockRequest,
)
from modules.auth.services import user_blocking_service
from modules.auth.utilities.audit.audit_logger import create_audit_logger
from modules.auth.utilities.policies.policy_enforcer import enforce_policy

router = APIRouter()


@router.post("/{user_id}/block", response_model=SuccessResponse[dict])
async def block_user(
    user_id: int,
    block_request: UserBlockRequest,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Block a user from accessing the system.
    Uses hierarchy-based access control: only higher-priority roles can block lower-priority users.

    Requires: manage:user:all permission

    Raises:
        403: If blocker doesn't have higher role priority or cannot block themselves
        404: If user not found
        409: If user is already blocked
    """
    audit_logger = create_audit_logger(db)
    print(
        f"Block user request: blocker={current_user.id}, target={user_id}, reason={block_request.reason}"
    )
    await enforce_policy(
        user_id=current_user.id,
        action="block",
        resource_type="user",
        resource_id=str(user_id),
        db=db,
    )
    print(f"Policy enforcement passed for blocking user {user_id} by admin {current_user.id}")
    try:
        # Security check: prevent self-block
        if current_user.id == user_id:
            raise SelfActionException(ActionType.BLOCK_USER)
        print(f"Self-block check passed for user {current_user.id}")
        # Check if user is already blocked
        already_blocked = await user_blocking_service.is_user_blocked(user_id, db)
        if already_blocked:
            await audit_logger.log_security_event(
                user_id=current_user.id,
                event_type="block_user_already_blocked",
                severity="low",
                description=f"Attempted to block already-blocked user {user_id}",
            )
            raise HTTPException(status_code=409, detail="User is already blocked")
        print(f"Already-blocked check passed for user {user_id}")
        # Perform the block with hierarchy check
        blocked_user = await user_blocking_service.block_user(
            blocker_id=current_user.id,
            target_id=user_id,
            db=db,
            reason=block_request.reason,
        )
        print(f"User {user_id} blocked successfully by admin {current_user.id}")
        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="block_user",
            resource_type="user",
            resource_id=str(user_id),
            metadata={
                "blocked_user_id": user_id,
                "block_reason": block_request.reason,
                "ip_address": audit.ip_address,
            },
        )
        print(f"Admin action logged for blocking user {user_id} by admin {current_user.id}")
        logger.info(
            f"User {user_id} blocked by admin {current_user.id}. Reason: {block_request.reason}"
        )
        print(f"Block user endpoint completed for user {user_id} by admin {current_user.id}")
        return SuccessResponse(
            data={
                "success": True,
                "user_id": blocked_user.id,
                "email": blocked_user.email,
                "is_blocked": blocked_user.is_blocked,
                "blocked_at": blocked_user.blocked_at,
                "blocked_reason": blocked_user.blocked_reason,
                "message": f"User {user_id} has been blocked",
            },
            requestId=audit.request_id,
        )

    except SelfActionException as e:
        print(f"Self-block attempt detected for user {current_user.id}")
        logger.warning(f"Self-block denied: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="block_user_self_denied",
            severity="medium",
            description=f"User attempted to block themselves: {str(e)}",
        )
        raise HTTPException(status_code=403, detail=str(e))

    except PermissionError as e:
        print(f"Permission error for blocking user {user_id} by admin {current_user.id}: {str(e)}")
        logger.warning(f"Block denied: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="block_user_denied",
            severity="medium",
            description=f"User {current_user.id} attempted to block user {user_id} but lacked permission: {str(e)}",
        )
        raise HTTPException(status_code=403, detail=str(e))

    except ValueError as e:
        print(f"User not found for blocking user {user_id} by admin {current_user.id}: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="block_user_not_found",
            severity="low",
            description=f"Attempted to block non-existent user {user_id}",
        )
        raise HTTPException(status_code=404, detail=str(e))

    except HTTPException:
        print(f"HTTPException raised during blocking user {user_id} by admin {current_user.id}")
        raise

    except Exception as e:
        logger.error(f"Block user error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="block_user_error",
            severity="high",
            description=f"Failed to block user {user_id}: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to block user")


@router.post("/{user_id}/unblock", response_model=SuccessResponse[dict])
async def unblock_user(
    user_id: int,
    unblock_request: UserUnblockRequest,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Unblock a previously blocked user.
    Only users with higher role priority can unblock (same rules as blocking).

    Requires: manage:user:all permission

    Raises:
        403: If unblocker doesn't have higher role priority or cannot unblock themselves
        404: If user not found or not blocked
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="unblock",
        resource_type="user",
        resource_id=str(user_id),
        db=db,
    )

    try:
        # Security check: prevent self-unblock
        if current_user.id == user_id:
            raise SelfActionException(ActionType.UNBLOCK_USER)

        # Check if user is actually blocked
        block_info = await user_blocking_service.get_user_block_info(user_id, db)
        if not block_info:
            await audit_logger.log_security_event(
                user_id=current_user.id,
                event_type="unblock_user_not_blocked",
                severity="low",
                description=f"Attempted to unblock non-blocked user {user_id}",
            )
            raise HTTPException(status_code=404, detail="User is not blocked")

        # Perform the unblock with hierarchy check
        unblocked_user = await user_blocking_service.unblock_user(
            target_id=user_id,
            unblocked_by_id=current_user.id,
            reason=unblock_request.reason,
            db=db,
        )

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="unblock_user",
            resource_type="user",
            resource_id=str(user_id),
            metadata={
                "unblocked_user_id": user_id,
                "unblock_reason": unblock_request.reason,
                "ip_address": audit.ip_address,
            },
        )

        logger.info(
            f"User {user_id} unblocked by admin {current_user.id}. Reason: {unblock_request.reason}"
        )

        return SuccessResponse(
            data={
                "success": True,
                "user_id": unblocked_user.id,
                "email": unblocked_user.email,
                "is_blocked": unblocked_user.is_blocked,
                "message": f"User {user_id} has been unblocked",
            },
            requestId=audit.request_id,
        )

    except SelfActionException as e:
        logger.warning(f"Self-unblock denied: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="unblock_user_self_denied",
            severity="medium",
            description=f"User attempted to unblock themselves: {str(e)}",
        )
        raise HTTPException(status_code=403, detail=str(e))

    except PermissionError as e:
        logger.warning(f"Unblock denied: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="unblock_user_denied",
            severity="medium",
            description=f"User {current_user.id} attempted to unblock user {user_id} but lacked permission: {str(e)}",
        )
        raise HTTPException(status_code=403, detail=str(e))

    except ValueError as e:
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="unblock_user_not_found",
            severity="low",
            description=f"Attempted to unblock non-existent user {user_id}",
        )
        raise HTTPException(status_code=404, detail=str(e))

    except HTTPException:
        raise

    except Exception as e:
        logger.error(f"Unblock user error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="unblock_user_error",
            severity="high",
            description=f"Failed to unblock user {user_id}: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to unblock user")


@router.get("", response_model=SuccessResponse[dict])
async def list_blocked_users(
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """
    Get list of all currently blocked users.
    Requires: read:user:all permission
    """
    audit_logger = create_audit_logger(db)

    await enforce_policy(
        user_id=current_user.id,
        action="list_blocked",
        resource_type="user",
        db=db,
    )

    try:
        # Get total count
        count_query = select(func.count(User.id)).where(User.is_blocked)
        count_result = await db.execute(count_query)
        total_count = count_result.scalar()

        # Get blocked users
        blocked_users = await user_blocking_service.get_blocked_users(
            db=db, limit=limit, offset=offset
        )

        await audit_logger.log_admin_action(
            admin_user_id=current_user.id,
            action="list_blocked_users",
            metadata={
                "limit": limit,
                "offset": offset,
                "total_count": total_count,
                "ip_address": audit.ip_address,
            },
        )

        return SuccessResponse(
            data={
                "total": total_count,
                "items": [
                    {
                        "user_id": user.id,
                        "email": user.email,
                        "is_blocked": user.is_blocked,
                        "blocked_at": user.blocked_at,
                        "blocked_by": user.blocked_by,
                        "blocked_reason": user.blocked_reason,
                    }
                    for user in blocked_users
                ],
                "limit": limit,
                "offset": offset,
            },
            requestId=audit.request_id,
        )

    except Exception as e:
        logger.error(f"List blocked users error: {str(e)}")
        await audit_logger.log_security_event(
            user_id=current_user.id,
            event_type="list_blocked_users_error",
            severity="medium",
            description=f"Failed to list blocked users: {str(e)}",
        )
        raise HTTPException(status_code=500, detail="Failed to list blocked users")


@router.get("/{user_id}/block-status", response_model=SuccessResponse[dict])
async def get_user_block_status(
    user_id: int,
    current_user: AdminUser,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """
    Get blocking status for a specific user.
    Requires: read:user:all permission
    """
    try:
        await enforce_policy(
            user_id=current_user.id,
            action="read",
            resource_type="user",
            resource_id=str(user_id),
            db=db,
        )
        # Get the user
        query = select(User).where(User.id == user_id)
        result = await db.execute(query)
        user = result.scalar_one_or_none()

        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        block_info = await user_blocking_service.get_user_block_info(user_id, db)

        if block_info:
            return SuccessResponse(
                data={
                    "user_id": user.id,
                    "email": user.email,
                    "is_blocked": user.is_blocked,
                    "blocked_at": user.blocked_at,
                    "blocked_by": user.blocked_by,
                    "blocked_reason": user.blocked_reason,
                    "message": "User is currently blocked",
                },
                requestId=audit.request_id,
            )
        else:
            return SuccessResponse(
                data={
                    "user_id": user.id,
                    "email": user.email,
                    "is_blocked": False,
                    "blocked_at": None,
                    "blocked_by": None,
                    "blocked_reason": None,
                    "message": "User is not blocked",
                },
                requestId=audit.request_id,
            )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get block status error: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to get block status")
