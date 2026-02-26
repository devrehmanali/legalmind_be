"""
ABAC (Attribute-Based Access Control) service layer.

This layer contains the business logic for ABAC policy evaluation.
Policies are evaluated here (not in routes) following best practices.

Architecture:
- Routes: Authentication + dependency injection
- Services (this file): ABAC policy evaluation + business logic
- Audit: Log all authorization decisions
"""

import time
from typing import Any, Dict, Optional

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from core.request_context import AuditableMetadata
from modules.auth.utilities.audit.audit_logger import create_audit_logger
from modules.auth.utilities.policies import (
    Decision,
    PolicyContextBuilder,
    policy_engine,
)


class ABACService:
    """
    Service for ABAC policy evaluation.

    Encapsulates all attribute-based access control logic.
    Should be used in service layers before executing operations.
    """

    def __init__(self, db: AsyncSession, audit: Optional[AuditableMetadata] = None):
        self.db = db
        self.audit = audit or {}
        self.audit_logger = create_audit_logger(db)

    # ========================================================================
    # RESOURCE ACCESS CHECKS
    # ========================================================================

    async def can_read_resource(
        self,
        user_id: int,
        resource_type: str,
        resource_id: Optional[str],
        resource_owner_id: Optional[int] = None,
        additional_context: Optional[Dict[str, Any]] = None,
    ) -> tuple[bool, str]:
        """
        Check if user can read a resource using ABAC policies.

        Args:
            user_id: User attempting to read
            resource_type: Type of resource (e.g., 'conversation', 'message')
            resource_id: ID of the resource
            resource_owner_id: Owner of the resource (for ownership checks)
            additional_context: Additional attributes for policy evaluation

        Returns:
            Tuple of (allowed: bool, reason: str)

        Example:
            allowed, reason = await abac.can_read_resource(
                user_id=user.id,
                resource_type="conversation",
                resource_id=conv_id,
                resource_owner_id=conversation.user_id
            )
            if not allowed:
                raise HTTPException(403, reason)
        """
        start_time = time.time()

        try:
            # Build policy context
            context = await PolicyContextBuilder.build_for_resource(
                user_id=user_id,
                action="read",
                resource_type=resource_type,
                resource_id=resource_id,
                resource_owner_id=resource_owner_id,
                db=self.db,
                additional_attrs=additional_context,
            )

            # Evaluate policies
            decision, reason, evaluated_policies = policy_engine.make_decision(context)

            # Log decision
            await self.audit_logger.log_abac_decision(
                user_id=user_id,
                permission=f"read:{resource_type}:{resource_id}",
                policy_name=",".join(evaluated_policies),
                granted=(decision == Decision.ALLOW),
                reason=reason,
                resource_type=resource_type,
                resource_id=resource_id,
                request_info=dict(self.audit),
            )

            logger.debug(
                f"ABAC read check: User {user_id}, Resource {resource_type}:{resource_id}, "
                f"Decision: {decision.value}, Reason: {reason}"
            )

            return decision == Decision.ALLOW, reason

        except Exception as e:
            logger.error(f"ABAC read check error: {str(e)}")
            raise
        finally:
            duration = time.time() - start_time
            logger.debug(f"ABAC check duration: {duration:.4f}s")

    async def can_update_resource(
        self,
        user_id: int,
        resource_type: str,
        resource_id: Optional[str],
        resource_owner_id: Optional[int] = None,
        additional_context: Optional[Dict[str, Any]] = None,
    ) -> tuple[bool, str]:
        """
        Check if user can update a resource using ABAC policies.
        """
        try:
            context = await PolicyContextBuilder.build_for_resource(
                user_id=user_id,
                action="update",
                resource_type=resource_type,
                resource_id=resource_id,
                resource_owner_id=resource_owner_id,
                db=self.db,
                additional_attrs=additional_context,
            )

            decision, reason, evaluated_policies = policy_engine.make_decision(context)

            await self.audit_logger.log_abac_decision(
                user_id=user_id,
                permission=f"update:{resource_type}:{resource_id}",
                policy_name=",".join(evaluated_policies),
                granted=(decision == Decision.ALLOW),
                reason=reason,
                resource_type=resource_type,
                resource_id=resource_id,
                request_info=dict(self.audit),
            )

            return decision == Decision.ALLOW, reason

        except Exception as e:
            logger.error(f"ABAC update check error: {str(e)}")
            raise

    async def can_delete_resource(
        self,
        user_id: int,
        resource_type: str,
        resource_id: Optional[str],
        resource_owner_id: Optional[int] = None,
        additional_context: Optional[Dict[str, Any]] = None,
    ) -> tuple[bool, str]:
        """
        Check if user can delete a resource using ABAC policies.
        """
        try:
            context = await PolicyContextBuilder.build_for_resource(
                user_id=user_id,
                action="delete",
                resource_type=resource_type,
                resource_id=resource_id,
                resource_owner_id=resource_owner_id,
                db=self.db,
                additional_attrs=additional_context,
            )

            decision, reason, evaluated_policies = policy_engine.make_decision(context)

            await self.audit_logger.log_abac_decision(
                user_id=user_id,
                permission=f"delete:{resource_type}:{resource_id}",
                policy_name=",".join(evaluated_policies),
                granted=(decision == Decision.ALLOW),
                reason=reason,
                resource_type=resource_type,
                resource_id=resource_id,
                request_info=dict(self.audit),
            )

            return decision == Decision.ALLOW, reason

        except Exception as e:
            logger.error(f"ABAC delete check error: {str(e)}")
            raise

    # ========================================================================
    # ROLE MANAGEMENT SPECIFIC CHECKS
    # ========================================================================

    async def can_assign_role(
        self,
        admin_user_id: int,
        target_user_id: int,
        role_id: int,
    ) -> tuple[bool, str]:
        """
        Check if admin can assign a role to a user.

        ABAC Checks:
        - Admin must be active
        - Cannot assign to self
        - Source role must be >= target role hierarchy
        """
        try:
            # Check if admin attempting to assign to self
            if admin_user_id == target_user_id:
                return False, "Admin cannot assign roles to themselves"

            # Build context for role assignment
            context = await PolicyContextBuilder.build_for_resource(
                user_id=admin_user_id,
                action="assign_role",
                resource_type="role",
                resource_id=str(role_id),
                db=self.db,
                additional_attrs={
                    "target_user_id": target_user_id,
                    "operation": "role_assignment",
                },
            )

            decision, reason, evaluated_policies = policy_engine.make_decision(context)

            await self.audit_logger.log_abac_decision(
                user_id=admin_user_id,
                permission=f"assign:role:{role_id}",
                policy_name=",".join(evaluated_policies),
                granted=(decision == Decision.ALLOW),
                reason=reason,
                resource_type="role",
                resource_id=str(role_id),
                request_info={**dict(self.audit), "target_user_id": target_user_id},
            )

            logger.info(
                f"Role assignment ABAC check: Admin {admin_user_id} -> "
                f"User {target_user_id}, Role {role_id}, Decision: {decision.value}"
            )

            return decision == Decision.ALLOW, reason

        except Exception as e:
            logger.error(f"Role assignment ABAC check error: {str(e)}")
            raise

    async def can_revoke_role(
        self,
        admin_user_id: int,
        target_user_id: int,
        role_id: int,
    ) -> tuple[bool, str]:
        """
        Check if admin can revoke a role from a user.
        """
        try:
            if admin_user_id == target_user_id:
                return False, "Admin cannot revoke roles from themselves"

            context = await PolicyContextBuilder.build_for_resource(
                user_id=admin_user_id,
                action="revoke_role",
                resource_type="role",
                resource_id=str(role_id),
                db=self.db,
                additional_attrs={
                    "target_user_id": target_user_id,
                    "operation": "role_revocation",
                },
            )

            decision, reason, evaluated_policies = policy_engine.make_decision(context)

            await self.audit_logger.log_abac_decision(
                user_id=admin_user_id,
                permission=f"revoke:role:{role_id}",
                policy_name=",".join(evaluated_policies),
                granted=(decision == Decision.ALLOW),
                reason=reason,
                resource_type="role",
                resource_id=str(role_id),
                request_info={**dict(self.audit), "target_user_id": target_user_id},
            )

            return decision == Decision.ALLOW, reason

        except Exception as e:
            logger.error(f"Role revocation ABAC check error: {str(e)}")
            raise


# Singleton instance
_abac_service: Optional[ABACService] = None


def get_abac_service(
    db: AsyncSession,
    audit: Optional[AuditableMetadata] = None,
) -> ABACService:
    """
    Factory function to create ABAC service instance.

    Usage in routes:
        abac = get_abac_service(db, audit)
        allowed, reason = await abac.can_read_resource(...)
    """
    return ABACService(db, audit)
