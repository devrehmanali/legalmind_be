"""User blocking service with hierarchy-based access control.

Implements self-blocking prevention where higher-ranked roles can only block lower-ranked roles.
"""

from datetime import UTC, datetime, timezone
from typing import Optional, Tuple

from loguru import logger
from sqlalchemy import and_, desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from modules.auth.models.auth_model import Role, User, UserRole
from modules.auth.utilities.audit.audit_logger import create_audit_logger
from services import email_service


async def get_user_max_role_priority(user_id: int, db: AsyncSession) -> int:
    """
    Get the maximum (highest) role priority for a user among active, non-expired roles.

    Args:
        user_id: User ID to check
        db: Database session

    Returns:
        Maximum priority (0 if user has no active roles)
    """
    query = (
        select(Role.priority)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(
            and_(
                UserRole.user_id == user_id,
                UserRole.is_active,
                Role.is_active,
                UserRole.expires_at.is_(None) | (UserRole.expires_at > datetime.now(timezone.utc)),
            )
        )
        .order_by(desc(Role.priority))
        .limit(1)
    )

    result = await db.execute(query)
    priority = result.scalar_one_or_none()

    return priority if priority is not None else 0


async def can_block_user(blocker_id: int, target_id: int, db: AsyncSession) -> Tuple[bool, str]:
    """
    Check if blocker has permission to block target based on role hierarchy.

    Rules:
    - User cannot block themselves (enforced via role_protection)
    - Blocker must have strictly higher max role priority than target
    - Cannot block non-existent users
    - Respects role hierarchy

    Args:
        blocker_id: User attempting to block
        target_id: User to be blocked
        db: Database session

    Returns:
        Tuple of (can_block: bool, reason: str)
    """
    # First check: prevent self-block using shared role protection
    if blocker_id == target_id:
        reason = "Cannot block yourself"
        logger.warning(f"Self-block prevented: user={blocker_id}")
        return False, reason

    # Check target exists
    target_query = select(User).where(User.id == target_id)
    target_result = await db.execute(target_query)
    target_user = target_result.scalar_one_or_none()
    if not target_user:
        return False, "Target user not found"

    # Check blocker exists
    blocker_query = select(User).where(User.id == blocker_id)
    blocker_result = await db.execute(blocker_query)
    blocker_user = blocker_result.scalar_one_or_none()
    if not blocker_user:
        return False, "Blocker user not found"

    # Get priorities
    blocker_priority = await get_user_max_role_priority(blocker_id, db)
    target_priority = await get_user_max_role_priority(target_id, db)

    logger.debug(
        f"Block check: blocker_id={blocker_id} (priority={blocker_priority}), "
        f"target_id={target_id} (priority={target_priority})"
    )

    # Hierarchy check: blocker must have strictly higher priority
    if blocker_priority > target_priority:
        return True, "User can be blocked"
    elif blocker_priority == target_priority:
        return False, "Cannot block users with equal or higher role priority"
    else:
        return False, "Cannot block users with higher role priority"


async def is_user_blocked(user_id: int, db: AsyncSession) -> bool:
    """
    Check if a user is currently blocked.

    Args:
        user_id: User ID to check
        db: Database session

    Returns:
        True if user is blocked, False otherwise
    """
    query = select(User).where(User.id == user_id)
    result = await db.execute(query)
    user = result.scalar_one_or_none()

    if not user:
        return False

    return user.is_blocked


async def block_user(
    blocker_id: int, target_id: int, db: AsyncSession, reason: Optional[str] = None
) -> User:
    """
    Block a user (prevent login and API access).

    Performs hierarchy check before blocking. Logs audit trail.

    Args:
        blocker_id: Admin/moderator performing the block
        target_id: User to block
        reason: Optional reason for blocking (e.g., "Spam", "Violation of ToS")
        db: Database session

    Returns:
        Updated User object

    Raises:
        PermissionError: If blocker doesn't have permission to block target
        ValueError: If user not found
    """
    # Perform hierarchy check
    can_block, message = await can_block_user(blocker_id, target_id, db)

    if not can_block:
        logger.warning(
            f"Block attempt denied: blocker={blocker_id} -> target={target_id}, reason={message}"
        )
        raise PermissionError(message)

    # Get and update target user
    query = select(User).where(User.id == target_id).options(selectinload(User.user_roles))
    result = await db.execute(query)
    target_user = result.scalar_one()

    if not target_user:
        raise ValueError(f"User {target_id} not found")

    # Update block fields using naive UTC datetime for compatibility with DB
    now = datetime.now(UTC)
    target_user.is_blocked = True
    target_user.blocked_at = now
    target_user.blocked_by = blocker_id
    target_user.blocked_reason = reason or "User blocked by administrator"

    await db.commit()
    await db.refresh(target_user)

    # Log audit trail
    audit_logger = create_audit_logger(db)
    await audit_logger.log_user_action(
        action="user_blocked",
        user_id=blocker_id,
        resource_type="user",
        resource_id=str(target_id),
        decision="allow",
        reason=reason or "User blocked",
        metadata_={
            "blocked_user_id": target_id,
            "blocker_id": blocker_id,
            "admin_priority": await get_user_max_role_priority(blocker_id, db),
            "target_priority": await get_user_max_role_priority(target_id, db),
        },
    )

    # Send blocked email notification
    try:
        await email_service.send_account_blocked_email(
            user_email=target_user.email,
            user_name=target_user.full_name or target_user.email,
            reason=reason,
        )
        logger.info(f"Blocked notification email sent to {target_user.email}")
    except Exception as e:
        logger.error(f"Failed to send blocked email to {target_user.email}: {e}")

    logger.info(f"✓ User blocked: target={target_id} by blocker={blocker_id}, reason={reason}")

    return target_user


async def unblock_user(
    target_id: int, unblocked_by_id: int, db: AsyncSession, reason: Optional[str] = None
) -> User:
    """
    Unblock a previously blocked user.

    Performs same hierarchy check as blocking (must have higher priority to unblock).
    Logs audit trail.

    Args:
        target_id: User to unblock
        unblocked_by_id: Admin/moderator performing the unblock
        reason: Optional reason for unblocking
        db: Database session

    Returns:
        Updated User object

    Raises:
        PermissionError: If unblocker doesn't have permission
        ValueError: If user not found
    """
    # Perform hierarchy check (same as blocking)
    can_unblock, message = await can_block_user(unblocked_by_id, target_id, db)

    if not can_unblock:
        logger.warning(
            f"Unblock attempt denied: admin={unblocked_by_id} -> target={target_id}, "
            f"reason={message}"
        )
        raise PermissionError(message)

    # Get and update target user
    query = select(User).where(User.id == target_id).options(selectinload(User.user_roles))
    result = await db.execute(query)
    target_user = result.scalar_one()

    if not target_user:
        raise ValueError(f"User {target_id} not found")

    # Clear block fields
    target_user.is_blocked = False
    target_user.blocked_at = None
    target_user.blocked_by = None
    target_user.blocked_reason = None

    await db.commit()
    await db.refresh(target_user)

    # Log audit trail
    audit_logger = create_audit_logger(db)
    await audit_logger.log_user_action(
        action="user_unblocked",
        user_id=unblocked_by_id,
        resource_type="user",
        resource_id=str(target_id),
        decision="allow",
        reason=reason or "User unblocked",
        metadata_={
            "unblocked_user_id": target_id,
            "unblocker_id": unblocked_by_id,
        },
    )

    # Send unblocked email notification
    try:
        await email_service.send_account_unblocked_email(
            user_email=target_user.email,
            user_name=target_user.full_name or target_user.email,
        )
        logger.info(f"Unblocked notification email sent to {target_user.email}")
    except Exception as e:
        logger.error(f"Failed to send unblocked email to {target_user.email}: {e}")

    logger.info(
        f"✓ User unblocked: target={target_id} by unblocker={unblocked_by_id}, reason={reason}"
    )

    return target_user


async def get_blocked_users(db: AsyncSession, limit: int = 100, offset: int = 0) -> list[User]:
    """
    Get list of all currently blocked users.

    Args:
        db: Database session
        limit: Max results
        offset: Pagination offset

    Returns:
        List of blocked User objects
    """
    query = (
        select(User)
        .where(User.is_blocked)
        .order_by(User.blocked_at.desc())
        .limit(limit)
        .offset(offset)
    )

    result = await db.execute(query)
    return result.scalars().all()


async def get_user_block_info(user_id: int, db: AsyncSession) -> Optional[dict]:
    """
    Get detailed blocking information for a user (if blocked).

    Args:
        user_id: User ID to check
        db: Database session

    Returns:
        Dict with block info or None if not blocked
    """
    query = select(User).where(User.id == user_id)
    result = await db.execute(query)
    user = result.scalar_one_or_none()

    if not user or not user.is_blocked:
        return None

    return {
        "user_id": user.id,
        "email": user.email,
        "is_blocked": user.is_blocked,
        "blocked_at": user.blocked_at,
        "blocked_by": user.blocked_by,
        "blocked_reason": user.blocked_reason,
    }
