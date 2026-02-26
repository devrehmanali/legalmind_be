"""
Audit event types and models.
Defines standard audit event categories and severities.
"""

from enum import Enum
from typing import Any, Dict


class AuditEventType(str, Enum):
    """Standard audit event types"""

    # Authentication events
    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILURE = "login_failure"
    LOGOUT = "logout"
    PASSWORD_CHANGE = "password_change"
    PASSWORD_RESET = "password_reset"

    # Authorization events
    PERMISSION_CHECK = "permission_check"
    ROLE_ASSIGNMENT = "role_assignment"
    ROLE_REVOCATION = "role_revocation"

    # ABAC events
    POLICY_EVALUATION = "policy_evaluation"

    # Administrative events
    USER_CREATION = "user_creation"
    USER_DELETION = "user_deletion"
    USER_UPDATE = "user_update"
    ROLE_CREATION = "role_creation"
    ROLE_DELETION = "role_deletion"
    PERMISSION_GRANT = "permission_grant"
    PERMISSION_REVOKE = "permission_revoke"

    # Security events
    SUSPICIOUS_ACTIVITY = "suspicious_activity"
    FAILED_ACCESS_ATTEMPT = "failed_access_attempt"
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"
    UNAUTHORIZED_ACCESS = "unauthorized_access"

    # System events
    SYSTEM_CONFIG_CHANGE = "system_config_change"
    BACKUP_STARTED = "backup_started"
    BACKUP_COMPLETED = "backup_completed"
    MAINTENANCE_MODE = "maintenance_mode"


class AuditSeverity(str, Enum):
    """Audit event severity levels"""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AuditEvent:
    """
    Standard audit event structure.
    """

    def __init__(
        self,
        event_type: AuditEventType,
        severity: AuditSeverity,
        description: str,
        user_id: int = None,
        resource_type: str = None,
        resource_id: str = None,
        metadata: Dict[str, Any] = None,
    ):
        self.event_type = event_type
        self.severity = severity
        self.description = description
        self.user_id = user_id
        self.resource_type = resource_type
        self.resource_id = resource_id
        self.metadata = metadata or {}

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for logging"""
        return {
            "event_type": self.event_type.value,
            "severity": self.severity.value,
            "description": self.description,
            "user_id": self.user_id,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "metadata": self.metadata,
        }


# Predefined audit events
class AuditEvents:
    """Common audit event templates"""

    @staticmethod
    def login_success(user_id: int, ip_address: str) -> AuditEvent:
        return AuditEvent(
            event_type=AuditEventType.LOGIN_SUCCESS,
            severity=AuditSeverity.LOW,
            description=f"User {user_id} logged in successfully",
            user_id=user_id,
            metadata={"ip_address": ip_address},
        )

    @staticmethod
    def login_failure(email: str, ip_address: str, reason: str) -> AuditEvent:
        return AuditEvent(
            event_type=AuditEventType.LOGIN_FAILURE,
            severity=AuditSeverity.MEDIUM,
            description=f"Failed login attempt for {email}: {reason}",
            metadata={"email": email, "ip_address": ip_address, "reason": reason},
        )

    @staticmethod
    def unauthorized_access(
        user_id: int, resource: str, action: str, ip_address: str
    ) -> AuditEvent:
        return AuditEvent(
            event_type=AuditEventType.UNAUTHORIZED_ACCESS,
            severity=AuditSeverity.HIGH,
            description=f"Unauthorized access attempt: {action} on {resource}",
            user_id=user_id,
            metadata={"resource": resource, "action": action, "ip_address": ip_address},
        )

    @staticmethod
    def role_assigned(assigned_by: int, target_user: int, role_name: str) -> AuditEvent:
        return AuditEvent(
            event_type=AuditEventType.ROLE_ASSIGNMENT,
            severity=AuditSeverity.MEDIUM,
            description=f"Role '{role_name}' assigned to user {target_user}",
            user_id=assigned_by,
            resource_type="user",
            resource_id=str(target_user),
            metadata={"role_name": role_name, "target_user": target_user},
        )

    @staticmethod
    def permission_denied(user_id: int, permission: str, resource: str) -> AuditEvent:
        return AuditEvent(
            event_type=AuditEventType.PERMISSION_CHECK,
            severity=AuditSeverity.MEDIUM,
            description=f"Permission denied: {permission} on {resource}",
            user_id=user_id,
            metadata={"permission": permission, "resource": resource},
        )

    @staticmethod
    def suspicious_activity(user_id: int, activity: str, ip_address: str) -> AuditEvent:
        return AuditEvent(
            event_type=AuditEventType.SUSPICIOUS_ACTIVITY,
            severity=AuditSeverity.HIGH,
            description=f"Suspicious activity detected: {activity}",
            user_id=user_id,
            metadata={"activity": activity, "ip_address": ip_address},
        )
