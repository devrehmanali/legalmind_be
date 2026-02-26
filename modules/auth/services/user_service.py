"""
User management service functions (functional style).

Provides blocking/unblocking utilities, approval/rejection, and listing with filters.
"""

from datetime import UTC, datetime
from typing import List, Optional, Tuple

from loguru import logger
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from commons.role_protection import ActionType, SelfActionException, check_self_action
from modules.auth.models.auth_model import ApprovalStatus, User
from services import email_service


async def get_user_by_id(user_id: int, db: AsyncSession) -> Optional[User]:
    """Return user or None."""
    return await db.get(User, int(user_id))


async def is_user_blocked(user_id: int, db: AsyncSession) -> bool:
    """Return whether the user is blocked."""
    user = await get_user_by_id(user_id, db)
    return bool(user and getattr(user, "is_blocked", False))


async def block_user(
    user_id: int, blocked_by: int, db: AsyncSession, reason: Optional[str] = None
) -> bool:
    """
    Block a user account with optional reason.

    Security: User cannot block themselves.

    Returns:
        True if changed, False if not found/already blocked

    Raises:
        SelfActionException: If blocked_by == user_id
    """
    # Security check: prevent self-blocking
    try:
        check_self_action(
            actor_id=blocked_by,
            target_id=user_id,
            action_type=ActionType.BLOCK_USER,
            allow_self=False,
        )
    except SelfActionException as e:
        logger.warning(f"User blocking denied: {str(e)}")
        raise

    user = await get_user_by_id(user_id, db)
    if not user:
        return False

    if getattr(user, "is_blocked", False):
        return True

    user.is_blocked = True
    user.blocked_at = datetime.now(UTC)
    user.blocked_by = blocked_by
    if reason:
        user.blocked_reason = reason

    await db.commit()
    await db.refresh(user)

    logger.info(
        f"User {user_id} blocked by admin {blocked_by}" + (f" (reason: {reason})" if reason else "")
    )
    return True


async def unblock_user(user_id: int, unblocked_by: int, db: AsyncSession) -> bool:
    """
    Unblock a user account.

    Security: User cannot unblock themselves.

    Returns:
        True if changed, False if not found/already unblocked

    Raises:
        SelfActionException: If unblocked_by == user_id
    """
    # Security check: prevent self-unblocking
    try:
        check_self_action(
            actor_id=unblocked_by,
            target_id=user_id,
            action_type=ActionType.UNBLOCK_USER,
            allow_self=False,
        )
    except SelfActionException as e:
        logger.warning(f"User unblocking denied: {str(e)}")
        raise

    user = await get_user_by_id(user_id, db)
    if not user:
        return False

    if not getattr(user, "is_blocked", False):
        return True

    user.is_blocked = False
    user.blocked_at = datetime.now(UTC)
    user.blocked_by = None
    user.blocked_reason = None

    await db.commit()
    await db.refresh(user)

    logger.info(f"User {user_id} unblocked by admin {unblocked_by}")
    return True


async def approve_user(
    user_id: int, approved_by: int, db: AsyncSession, reason: Optional[str] = None
) -> bool:
    """
    Approve a pending user.

    Security: User cannot approve themselves.

    Returns:
        True if changed, False if not found/already approved

    Raises:
        SelfActionException: If approved_by == user_id
    """
    # Security check: prevent self-approval
    try:
        check_self_action(
            actor_id=approved_by,
            target_id=user_id,
            action_type=ActionType.APPROVE_USER,
            allow_self=False,
        )
    except SelfActionException as e:
        logger.warning(f"User approval denied: {str(e)}")
        raise

    user = await get_user_by_id(user_id, db)
    if not user:
        return False

    if user.approval_status == ApprovalStatus.APPROVED.value:
        return True

    user.approval_status = ApprovalStatus.APPROVED.value
    user.approved_at = datetime.now(UTC)
    user.approved_by = approved_by
    # Clear rejection fields if they were set
    user.rejected_at = None
    user.rejected_by = None
    user.rejected_reason = None

    await db.commit()
    await db.refresh(user)

    # Send approval email notification
    try:
        await email_service.send_account_approved_email(
            user_email=user.email,
            user_name=user.full_name or user.email,
        )
        logger.info(f"Approval notification email sent to {user.email}")
    except Exception as e:
        logger.error(f"Failed to send approval email to {user.email}: {e}")

    logger.info(
        f"User {user_id} approved by admin {approved_by}"
        + (f" (reason: {reason})" if reason else "")
    )
    return True


async def reject_user(
    user_id: int, rejected_by: int, db: AsyncSession, reason: Optional[str] = None
) -> bool:
    """
    Reject a pending user.

    Security: User cannot reject themselves.

    Returns:
        True if changed, False if not found/already rejected

    Raises:
        SelfActionException: If rejected_by == user_id
    """
    # Security check: prevent self-rejection
    try:
        check_self_action(
            actor_id=rejected_by,
            target_id=user_id,
            action_type=ActionType.REJECT_USER,
            allow_self=False,
        )
    except SelfActionException as e:
        logger.warning(f"User rejection denied: {str(e)}")
        raise

    user = await get_user_by_id(user_id, db)
    if not user:
        return False

    if user.approval_status == ApprovalStatus.REJECTED.value:
        return True

    user.approval_status = ApprovalStatus.REJECTED.value
    user.rejected_at = datetime.now(UTC)
    user.rejected_by = rejected_by
    if reason:
        user.rejected_reason = reason
    # Clear approval fields if they were set
    user.approved_at = None
    user.approved_by = None

    await db.commit()
    await db.refresh(user)

    # Send rejection email notification
    try:
        await email_service.send_account_rejected_email(
            user_email=user.email,
            user_name=user.full_name or user.email,
            reason=reason,
        )
        logger.info(f"Rejection notification email sent to {user.email}")
    except Exception as e:
        logger.error(f"Failed to send rejection email to {user.email}: {e}")

    logger.info(
        f"User {user_id} rejected by admin {rejected_by}"
        + (f" (reason: {reason})" if reason else "")
    )
    return True


async def list_users(
    db: AsyncSession,
    approval_status: Optional[str] = None,
    is_blocked: Optional[bool] = None,
    limit: int = 10,
    offset: int = 0,
) -> Tuple[List[User], int]:
    """
    List users with optional filtering by approval_status and is_blocked.
    Returns tuple of (users, total_count).
    """
    filters = []

    if approval_status is not None:
        filters.append(User.approval_status == approval_status)

    if is_blocked is not None:
        filters.append(User.is_blocked == is_blocked)

    # Build count query
    count_stmt = select(User)
    if filters:
        count_stmt = count_stmt.where(and_(*filters))

    count_result = await db.execute(
        select(func.count()).select_from(User).where(and_(*filters) if filters else True)
    )
    total_count = count_result.scalar() or 0

    # Build list query
    stmt = select(User)
    if filters:
        stmt = stmt.where(and_(*filters))

    stmt = stmt.offset(offset).limit(limit).order_by(User.created_at.desc())

    result = await db.execute(stmt)
    users = result.scalars().all()

    return users, total_count
