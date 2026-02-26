"""
Audit logging service for authorization decisions.
Provides centralized audit trail functionality.
"""

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Optional
from uuid import UUID

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from modules.auth.models.auth_model import AuditLog


class JSONEncoder(json.JSONEncoder):
    """
    Custom JSON encoder that handles non-serializable types.

    Converts:
    - datetime objects to ISO format strings
    - UUID objects to strings
    - Decimal objects to floats
    - Other types to strings as fallback
    """

    def default(self, obj: Any) -> Any:
        """Handle non-serializable objects."""
        if isinstance(obj, datetime):
            return obj.isoformat()
        elif isinstance(obj, UUID):
            return str(obj)
        elif isinstance(obj, Decimal):
            return float(obj)
        elif isinstance(obj, Path):
            return str(obj)
        elif hasattr(obj, "__dict__"):
            # For custom objects, try to convert to dict
            return obj.__dict__
        return str(obj)


def _make_json_serializable(obj: Any) -> Any:
    """
    Recursively convert non-JSON-serializable objects in dicts and lists.

    Args:
        obj: Object to make serializable (dict, list, or primitive)

    Returns:
        JSON-serializable version of the object
    """
    if isinstance(obj, dict):
        return {k: _make_json_serializable(v) for k, v in obj.items()}
    elif isinstance(obj, (list, tuple)):
        return [_make_json_serializable(item) for item in obj]
    elif isinstance(obj, datetime):
        return obj.isoformat()
    elif isinstance(obj, UUID):
        return str(obj)
    elif isinstance(obj, Decimal):
        return float(obj)
    elif isinstance(obj, Path):
        return str(obj)
    elif isinstance(obj, set):
        return list(obj)
    elif isinstance(obj, bytes):
        return obj.decode("utf-8", errors="replace")
    return obj


def _log_to_file(audit_data: Dict[str, Any]):
    """Log audit event to file if enabled"""
    if not settings.audit_log_to_file:
        return

    try:
        # Create logs directory if it doesn't exist
        log_dir = Path("logs")
        log_dir.mkdir(exist_ok=True)

        # Format filename with current date
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        # Handle both old {time:YYYY-MM-DD} and new {time} format patterns
        import re

        filename = settings.audit_log_file_path
        # Replace {time:YYYY-MM-DD} or {time} with actual date
        filename = re.sub(r"\{time(?::[^}]*)?\}", today, filename)

        log_file = log_dir / filename

        # Make data JSON-serializable
        serializable_data = _make_json_serializable(audit_data)

        # Format log entry
        log_entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            **serializable_data,
        }

        # Append to file
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(log_entry, cls=JSONEncoder, ensure_ascii=False) + "\n")

    except Exception as e:
        logger.error(f"Failed to write audit log to file: {str(e)}")


async def _create_audit_log(
    db: AsyncSession,
    user_id: Optional[int],
    action: str,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    decision: Optional[str] = None,
    reason: Optional[str] = None,
    permission_checked: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
):
    """
    Create audit log entry in database and file.

    Args:
        db: Database session
        user_id: User ID performing action
        action: Action type
        resource_type: Resource type affected
        resource_id: Resource ID affected
        decision: Authorization decision
        reason: Decision reason
        permission_checked: Permission checked
        ip_address: Client IP address
        user_agent: Client user agent
        metadata: Additional metadata (will be JSON-serialized)
    """
    # Make metadata JSON-serializable before storing
    serializable_metadata = _make_json_serializable(metadata or {})

    # Create database entry
    audit_log = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        decision=decision,
        reason=reason,
        permission_checked=permission_checked,
        ip_address=ip_address,
        user_agent=user_agent,
        metadata_=serializable_metadata,
    )

    db.add(audit_log)
    await db.commit()

    # Log to file
    audit_data = {
        "user_id": user_id,
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "decision": decision,
        "reason": reason,
        "permission_checked": permission_checked,
        "ip_address": ip_address,
        "user_agent": user_agent,
        "metadata": serializable_metadata,
    }
    _log_to_file(audit_data)

    logger.debug(f"Audit: {action} - User {user_id}, Decision {decision}")


async def log_permission_check(
    db: AsyncSession,
    user_id: Optional[int],
    permission: str,
    decision: str,
    reason: Optional[str] = None,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
):
    """
    Log a permission check decision.

    Args:
        db: Database session
        user_id: User performing the action
        permission: Permission being checked
        decision: 'allow' or 'deny'
        reason: Explanation for the decision
        resource_type: Type of resource (conversation, user, etc.)
        resource_id: Specific resource ID
        ip_address: Client IP address
        user_agent: Client user agent
        metadata: Additional audit data
    """
    await _create_audit_log(
        db=db,
        user_id=user_id,
        action="permission_check",
        resource_type=resource_type,
        resource_id=resource_id,
        decision=decision,
        reason=reason,
        permission_checked=permission,
        ip_address=ip_address,
        user_agent=user_agent,
        metadata=metadata,
    )


async def log_role_assignment(
    db: AsyncSession,
    assigned_by: int,
    target_user_id: int,
    role_id: int,
    action: str,  # 'assign' or 'revoke'
    reason: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
):
    """
    Log a role assignment or revocation.

    Args:
        db: Database session
        assigned_by: User performing the assignment
        target_user_id: User receiving the role
        role_id: Role being assigned/revoked
        action: 'assign' or 'revoke'
        reason: Explanation
        ip_address: Client IP address
        user_agent: Client user agent
        metadata: Additional audit data
    """
    await _create_audit_log(
        db=db,
        user_id=assigned_by,
        action=f"role_{action}",
        resource_type="user",
        resource_id=str(target_user_id),
        decision="allow",
        reason=reason,
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={**(metadata or {}), "role_id": role_id, "target_user_id": target_user_id},
    )


async def log_admin_action(
    db: AsyncSession,
    admin_user_id: int,
    action: str,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    reason: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
):
    """
    Log administrative actions.

    Args:
        db: Database session
        admin_user_id: Admin user performing action
        action: Action performed (e.g., 'user_delete', 'system_config_update')
        resource_type: Type of resource affected
        resource_id: Specific resource ID
        reason: Explanation
        ip_address: Client IP address
        user_agent: Client user agent
        metadata: Additional audit data
    """
    # Make metadata JSON-serializable before storing
    serializable_metadata = _make_json_serializable(metadata or {})

    audit_log = AuditLog(
        user_id=admin_user_id,
        action=f"admin_{action}",
        resource_type=resource_type,
        resource_id=resource_id,
        decision="allow",
        reason=reason,
        ip_address=ip_address,
        user_agent=user_agent,
        metadata_=serializable_metadata,
    )

    db.add(audit_log)
    await db.commit()

    logger.info(f"Audit: Admin action - User {admin_user_id}, Action {action}")


async def log_security_event(
    db: AsyncSession,
    user_id: Optional[int],
    event_type: str,
    severity: str,  # 'low', 'medium', 'high', 'critical'
    description: str,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
):
    """
    Log security-related events.

    Args:
        db: Database session
        user_id: User involved (if any)
        event_type: Type of security event
        severity: Event severity
        description: Event description
        ip_address: Client IP address
        user_agent: Client user agent
        metadata: Additional audit data
    """
    # Make metadata JSON-serializable before storing
    serializable_metadata = _make_json_serializable(metadata or {})

    audit_log = AuditLog(
        user_id=user_id,
        action=f"security_{event_type}",
        decision="allow",  # Security events are informational
        reason=f"Severity: {severity} - {description}",
        ip_address=ip_address,
        user_agent=user_agent,
        metadata_=serializable_metadata,
    )

    db.add(audit_log)
    await db.commit()

    logger.warning(f"Security Event: {event_type} - User {user_id}, Severity {severity}")


async def log_abac_evaluation(
    db: AsyncSession,
    user_id: int,
    permission: str,
    policy_name: str,
    decision: str,
    reason: Optional[str] = None,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
):
    """
    Log ABAC policy evaluation results.

    Args:
        db: Database session
        user_id: User being evaluated
        permission: Permission being checked
        policy_name: Name of the policy evaluated
        decision: 'allow' or 'deny'
        reason: Policy evaluation reason
        resource_type: Type of resource
        resource_id: Specific resource ID
        ip_address: Client IP address
        user_agent: Client user agent
        metadata: Additional audit data
    """
    # Make metadata JSON-serializable before storing
    serializable_metadata = _make_json_serializable(metadata or {})

    audit_log = AuditLog(
        user_id=user_id,
        action="abac_evaluation",
        resource_type=resource_type,
        resource_id=resource_id,
        decision=decision,
        reason=reason,
        permission_checked=permission,
        policy_evaluated=policy_name,
        ip_address=ip_address,
        user_agent=user_agent,
        metadata_=serializable_metadata,
    )

    db.add(audit_log)
    await db.commit()

    logger.debug(f"Audit: ABAC - User {user_id}, Policy {policy_name}, Decision {decision}")
