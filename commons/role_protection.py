"""
Role-based self-action protection utility.

Implements checks to prevent users from performing sensitive actions on themselves.
This ensures:
- Admins cannot modify their own roles/permissions (except in special cases)
- Users cannot block/unblock themselves
- Users cannot approve/reject themselves
- Proper role hierarchy is maintained

Usage:
    from commons.role_protection import check_self_action

    # Check if action is on self
    check_self_action(
        actor_id=current_user.id,
        target_id=user_to_modify.id,
        action_type="block_user",
        allow_self=False  # Block self-actions
    )
"""

from enum import Enum
from typing import Optional, Tuple

from loguru import logger


class ActionType(str, Enum):
    """Types of role/user actions that need protection."""

    ASSIGN_ROLE = "assign_role"
    REVOKE_ROLE = "revoke_role"
    APPROVE_USER = "approve_user"
    REJECT_USER = "reject_user"
    BLOCK_USER = "block_user"
    UNBLOCK_USER = "unblock_user"
    BULK_ASSIGN = "bulk_assign"
    MODIFY_USER = "modify_user"


class SelfActionException(Exception):
    """Raised when user attempts self-action that's not allowed."""

    def __init__(self, action_type: ActionType, reason: Optional[str] = None):
        self.action_type = action_type
        self.reason = reason or self._get_default_reason(action_type)
        super().__init__(self.reason)

    @staticmethod
    def _get_default_reason(action_type: ActionType) -> str:
        """Get default error message for action type."""
        messages = {
            ActionType.ASSIGN_ROLE: "Cannot assign roles to yourself",
            ActionType.REVOKE_ROLE: "Cannot revoke your own roles",
            ActionType.APPROVE_USER: "Cannot approve yourself",
            ActionType.REJECT_USER: "Cannot reject yourself",
            ActionType.BLOCK_USER: "Cannot block yourself",
            ActionType.UNBLOCK_USER: "Cannot unblock yourself",
            ActionType.BULK_ASSIGN: "Bulk assignment cannot include self",
            ActionType.MODIFY_USER: "Cannot modify yourself",
        }
        return messages.get(action_type, "Cannot perform this action on yourself")


def check_self_action(
    actor_id: int,
    target_id: int,
    action_type: ActionType,
    allow_self: bool = False,
    reason: Optional[str] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Check if action is being performed on self and if it's allowed.

    Args:
        actor_id: User performing the action
        target_id: User being acted upon
        action_type: Type of action (from ActionType enum)
        allow_self: If True, allow self-actions (for special cases)
        reason: Custom reason message

    Returns:
        Tuple of (is_allowed: bool, error_message: Optional[str])

    Raises:
        SelfActionException: If action on self is not allowed

    Example:
        try:
            check_self_action(
                actor_id=current_user.id,
                target_id=target_user.id,
                action_type=ActionType.BLOCK_USER
            )
        except SelfActionException as e:
            raise HTTPException(status_code=403, detail=str(e))
    """

    if actor_id == target_id:
        if allow_self:
            logger.warning(
                f"Self-action allowed (special case): actor={actor_id}, "
                f"action={action_type.value}, reason={reason}"
            )
            return True, None

        error = SelfActionException(action_type, reason)
        logger.warning(f"Self-action denied: actor={actor_id}, action={action_type.value}")
        raise error

    return True, None


def check_self_action_in_list(
    actor_id: int, target_ids: list, action_type: ActionType, allow_self: bool = False
) -> Tuple[bool, Optional[str]]:
    """
    Check if any target in list includes self.

    Args:
        actor_id: User performing the action
        target_ids: List of user IDs being acted upon
        action_type: Type of action
        allow_self: If True, allow self-actions

    Returns:
        Tuple of (is_allowed: bool, error_message: Optional[str])

    Raises:
        SelfActionException: If self is in targets and not allowed

    Example:
        check_self_action_in_list(
            actor_id=admin_id,
            target_ids=[user1_id, user2_id, admin_id],  # admin included!
            action_type=ActionType.BULK_ASSIGN
        )
    """

    if actor_id in target_ids:
        if allow_self:
            logger.warning(
                f"Self-action in bulk allowed (special case): actor={actor_id}, "
                f"action={action_type.value}"
            )
            return True, None

        error = SelfActionException(action_type)
        logger.warning(
            f"Self-action in bulk denied: actor={actor_id}, "
            f"action={action_type.value}, targets={target_ids}"
        )
        raise error

    return True, None


# ============================================================================
# Convenience wrapper functions for common actions
# ============================================================================


def check_cannot_block_self(actor_id: int, target_id: int) -> None:
    """Convenience: Check that user is not blocking themselves."""
    check_self_action(actor_id, target_id, ActionType.BLOCK_USER, allow_self=False)


def check_cannot_unblock_self(actor_id: int, target_id: int) -> None:
    """Convenience: Check that user is not unblocking themselves."""
    check_self_action(actor_id, target_id, ActionType.UNBLOCK_USER, allow_self=False)


def check_cannot_assign_self(actor_id: int, target_id: int) -> None:
    """Convenience: Check that admin is not assigning roles to themselves."""
    check_self_action(actor_id, target_id, ActionType.ASSIGN_ROLE, allow_self=False)


def check_cannot_revoke_self(actor_id: int, target_id: int) -> None:
    """Convenience: Check that admin is not revoking their own roles."""
    check_self_action(actor_id, target_id, ActionType.REVOKE_ROLE, allow_self=False)


def check_cannot_approve_self(actor_id: int, target_id: int) -> None:
    """Convenience: Check that admin is not approving themselves."""
    check_self_action(actor_id, target_id, ActionType.APPROVE_USER, allow_self=False)


def check_cannot_reject_self(actor_id: int, target_id: int) -> None:
    """Convenience: Check that admin is not rejecting themselves."""
    check_self_action(actor_id, target_id, ActionType.REJECT_USER, allow_self=False)


def check_cannot_in_bulk_assign(actor_id: int, target_ids: list) -> None:
    """Convenience: Check that self is not in bulk assignment targets."""
    check_self_action_in_list(actor_id, target_ids, ActionType.BULK_ASSIGN, allow_self=False)


# ============================================================================
# Documentation and examples
# ============================================================================

"""
PROTECTION MATRIX
=================

Action                  | Self Allowed? | Reason
------------------------+---------------+----------------------------------------------
assign_role            | NO            | Cannot grant yourself higher privileges
revoke_role            | NO            | Cannot strip yourself of admin access
approve_user           | NO            | Cannot approve your own signup
reject_user            | NO            | Cannot reject your own signup
block_user             | NO            | Cannot block yourself
unblock_user           | NO            | Cannot unblock yourself
bulk_assign            | NO            | Cannot be in your own bulk assignment list
modify_user            | NO            | Basic protection against self-modification

SPECIAL CASES (Future Enhancement)
===================================
- Allow assigned_by field to track who made changes (for audit)
- Emergency admin unblock might need special approval
- System admin might need escape clause for self-modification in recovery

IMPLEMENTATION EXAMPLES
=======================

Example 1: Protect single action
---------------------------------
from commons.role_protection import check_self_action, ActionType

async def assign_role(actor_id, target_id, role_id, db):
    # First check: cannot act on self
    check_self_action(actor_id, target_id, ActionType.ASSIGN_ROLE)

    # Then do the action...


Example 2: Protect bulk action
-------------------------------
from commons.role_protection import check_self_action_in_list, ActionType

async def bulk_assign_roles(actor_id, target_ids, role_ids, db):
    # Check no self in targets
    check_self_action_in_list(actor_id, target_ids, ActionType.BULK_ASSIGN)

    # Then do bulk assignment...


Example 3: With custom message
-------------------------------
try:
    check_self_action(
        actor_id=admin.id,
        target_id=target.id,
        action_type=ActionType.BLOCK_USER,
        reason="Admins cannot be blocked for security reasons"
    )
except SelfActionException as e:
    raise HTTPException(status_code=403, detail=str(e))


Example 4: Allow special cases
-------------------------------
# For emergency recovery (requires special approval)
check_self_action(
    actor_id=system_admin.id,
    target_id=system_admin.id,
    action_type=ActionType.UNBLOCK_USER,
    allow_self=True,  # Emergency unblock allowed with audit trail
    reason="Emergency self-unblock with approval"
)
"""
