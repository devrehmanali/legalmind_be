"""
Centralized audit logging utility.
Provides high-level interface for logging authorization events.
"""

from typing import Any, Dict, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from modules.auth.services import audit_service


class AuditLogger:
    """
    High-level audit logging interface.
    Simplifies audit logging throughout the application.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    def _extract_request_context(
        self, request_info: Optional[Dict[str, Any]]
    ) -> tuple[Optional[str], Optional[str]]:
        """
        Safely extract IP address and user agent from request_info.

        Args:
            request_info: Request metadata dictionary

        Returns:
            Tuple of (ip_address, user_agent) with None for missing values

        Raises:
            TypeError: If request_info is not None, dict, or doesn't have expected structure
        """
        if request_info is None:
            return None, None

        if not isinstance(request_info, dict):
            raise TypeError(
                f"request_info must be a dict or None, got {type(request_info).__name__}"
            )

        try:
            ip_address = request_info.get("ip_address")
            user_agent = request_info.get("user_agent")
            return ip_address, user_agent
        except AttributeError as e:
            raise TypeError(f"request_info must support dict.get() method: {str(e)}") from e

    async def log_permission_check(
        self,
        user_id: Optional[int],
        permission: str,
        granted: bool,
        reason: Optional[str] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        request_info: Optional[Dict[str, Any]] = None,
    ):
        """
        Log a permission check result.

        Args:
            user_id: User ID performing action
            permission: Permission being checked
            granted: Whether permission was granted
            reason: Reason for decision
            resource_type: Type of resource
            resource_id: Specific resource ID
            request_info: Request metadata (ip, user_agent, etc.)
        """
        decision = "allow" if granted else "deny"

        ip_address, user_agent = self._extract_request_context(request_info)

        await audit_service.log_permission_check(
            db=self.db,
            user_id=user_id,
            permission=permission,
            decision=decision,
            reason=reason,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata=request_info,
        )

    async def log_role_assignment(
        self,
        assigned_by: int,
        target_user_id: int,
        role_id: int,
        action: str,  # 'assign' or 'revoke'
        reason: Optional[str] = None,
        request_info: Optional[Dict[str, Any]] = None,
    ):
        """
        Log role assignment/revocation.

        Args:
            assigned_by: User performing assignment
            target_user_id: User receiving role
            role_id: Role ID
            action: 'assign' or 'revoke'
            reason: Reason for action
            request_info: Request metadata
        """
        ip_address, user_agent = self._extract_request_context(request_info)

        await audit_service.log_role_assignment(
            db=self.db,
            assigned_by=assigned_by,
            target_user_id=target_user_id,
            role_id=role_id,
            action=action,
            reason=reason,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata=request_info,
        )

    async def log_admin_action(
        self,
        admin_user_id: int,
        action: str,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        reason: Optional[str] = None,
        request_info: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        """
        Log administrative action.

        Args:
            admin_user_id: Admin user ID
            action: Action performed
            resource_type: Resource type affected
            resource_id: Resource ID affected
            reason: Reason for action
            request_info: Request metadata
        """
        ip_address, user_agent = self._extract_request_context(request_info)

        await audit_service.log_admin_action(
            db=self.db,
            admin_user_id=admin_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            reason=reason,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata=request_info,
        )

    async def log_abac_decision(
        self,
        user_id: int,
        permission: str,
        policy_name: str,
        granted: bool,
        reason: str,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        request_info: Optional[Dict[str, Any]] = None,
    ):
        """
        Log ABAC policy evaluation result.

        Args:
            user_id: User ID
            permission: Permission checked
            policy_name: Policy that was evaluated
            granted: Whether access was granted
            reason: Policy evaluation reason
            resource_type: Resource type
            resource_id: Resource ID
            request_info: Request metadata
        """
        decision = "allow" if granted else "deny"

        ip_address, user_agent = self._extract_request_context(request_info)

        await audit_service.log_abac_evaluation(
            db=self.db,
            user_id=user_id,
            permission=permission,
            policy_name=policy_name,
            decision=decision,
            reason=reason,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata=request_info,
        )

    async def log_security_event(
        self,
        user_id: Optional[int],
        event_type: str,
        severity: str,
        description: str,
        request_info: Optional[Dict[str, Any]] = None,
    ):
        """
        Log security event.

        Args:
            user_id: User involved (if any)
            event_type: Type of security event
            severity: Event severity
            description: Event description
            request_info: Request metadata
        """
        ip_address, user_agent = self._extract_request_context(request_info)

        await audit_service.log_security_event(
            db=self.db,
            user_id=user_id,
            event_type=event_type,
            severity=severity,
            description=description,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata=request_info,
        )

    async def log_user_action(
        self,
        action: str,
        user_id: int,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        decision: str = "allow",
        reason: Optional[str] = None,
        metadata_: Optional[Dict[str, Any]] = None,
        request_info: Optional[Dict[str, Any]] = None,
    ):
        """
        Log a user/admin action with authorization decision.
        This is an alias for log_admin_action with more flexible parameters.

        Args:
            action: Action performed (e.g., 'user_blocked', 'user_unblocked')
            user_id: User ID performing action
            resource_type: Type of resource affected
            resource_id: ID of resource affected
            decision: Authorization decision ('allow' or 'deny')
            reason: Reason for action
            metadata_: Additional metadata
            request_info: Request metadata
        """
        ip_address, user_agent = self._extract_request_context(request_info)

        await audit_service.log_admin_action(
            db=self.db,
            admin_user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            reason=reason,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata=metadata_ or request_info,
        )


# Global audit logger factory
def create_audit_logger(db: AsyncSession) -> AuditLogger:
    """Create an audit logger instance"""
    return AuditLogger(db)
