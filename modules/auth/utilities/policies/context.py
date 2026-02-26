"""
Policy context builders for ABAC evaluation.
Creates PolicyContext objects from various sources.
"""

from typing import Any, Dict, Optional

from modules.auth.utilities.policies.policy_engine import PolicyContext


class PolicyContextBuilder:
    """
    Builder for creating PolicyContext objects from different sources.
    """

    @staticmethod
    def from_user_and_resource(
        user: Any, resource: Any, action: str, environment: Optional[Dict[str, Any]] = None
    ) -> PolicyContext:
        """
        Build context from user and resource objects.

        Args:
            user: User model instance or dict
            resource: Resource model instance or dict
            action: Action being performed
            environment: Additional environment data

        Returns:
            PolicyContext instance
        """
        # Convert user to dict if needed
        if hasattr(user, "__dict__"):
            user_dict = {
                "id": user.id,
                "email": getattr(user, "email", None),
                "is_active": getattr(user, "is_active", True),
                "has_admin_role": getattr(user, "has_admin_role", False),
                "roles": getattr(user, "active_roles", []),
            }
        else:
            user_dict = dict(user) if isinstance(user, dict) else {}

        # Convert resource to dict if needed
        if hasattr(resource, "__dict__"):
            resource_dict = {
                "id": str(getattr(resource, "id", "")),
                "type": resource.__class__.__name__.lower(),
                "owner_id": getattr(resource, "user_id", None)
                or getattr(resource, "owner_id", None),
                "is_active": getattr(resource, "is_active", True),
                "participant_ids": getattr(resource, "participant_ids", [])
                if hasattr(resource, "participant_ids")
                else [],
            }
        else:
            resource_dict = dict(resource) if isinstance(resource, dict) else {}

        # Default environment
        if environment is None:
            environment = {"timestamp": None, "ip_address": None, "user_agent": None}

        return PolicyContext(
            user=user_dict, resource=resource_dict, action=action, environment=environment
        )

    @staticmethod
    def from_request_data(
        user_id: int,
        user_data: Dict[str, Any],
        resource_type: str,
        resource_id: Optional[str],
        resource_data: Optional[Dict[str, Any]],
        action: str,
        request_context: Optional[Dict[str, Any]] = None,
    ) -> PolicyContext:
        """
        Build context from request data.

        Args:
            user_id: User ID
            user_data: User attributes
            resource_type: Type of resource
            resource_id: Resource ID
            resource_data: Resource attributes
            action: Action being performed
            request_context: Request-specific context

        Returns:
            PolicyContext instance
        """
        user = {"id": user_id, **user_data}

        resource = {"id": resource_id, "type": resource_type, **(resource_data or {})}

        environment = request_context or {}

        return PolicyContext(user=user, resource=resource, action=action, environment=environment)

    @staticmethod
    def for_conversation_access(
        user: Any, conversation: Any, action: str, request_ip: Optional[str] = None
    ) -> PolicyContext:
        """
        Build context specifically for conversation access.

        Args:
            user: User model
            conversation: Conversation model
            action: Action (read, update, delete)
            request_ip: Client IP address

        Returns:
            PolicyContext instance
        """
        # Get conversation participants
        participant_ids = []
        if hasattr(conversation, "participants"):
            participant_ids = [p.user_id for p in conversation.participants]
        elif hasattr(conversation, "participant_ids"):
            participant_ids = conversation.participant_ids

        resource_data = {
            "participant_ids": participant_ids,
            "is_group": getattr(conversation, "is_group", False),
            "created_by": getattr(conversation, "created_by", None),
        }

        environment = {
            "ip_address": request_ip,
            "is_conversation_access": True,
            "conversation_type": "group" if resource_data["is_group"] else "direct",
        }

        return PolicyContextBuilder.from_user_and_resource(
            user=user, resource=conversation, action=action, environment=environment
        )

    @staticmethod
    def for_user_profile_access(
        requesting_user: Any, target_user: Any, action: str, request_ip: Optional[str] = None
    ) -> PolicyContext:
        """
        Build context for user profile access.

        Args:
            requesting_user: User making the request
            target_user: User profile being accessed
            action: Action (read, update)
            request_ip: Client IP address

        Returns:
            PolicyContext instance
        """
        environment = {
            "ip_address": request_ip,
            "is_profile_access": True,
            "same_user": requesting_user.id == target_user.id,
        }

        return PolicyContextBuilder.from_user_and_resource(
            user=requesting_user, resource=target_user, action=action, environment=environment
        )

    @staticmethod
    def for_admin_action(
        admin_user: Any, target_resource: Any, action: str, request_ip: Optional[str] = None
    ) -> PolicyContext:
        """
        Build context for administrative actions.

        Args:
            admin_user: Admin user performing action
            target_resource: Resource being acted upon
            action: Admin action
            request_ip: Client IP address

        Returns:
            PolicyContext instance
        """
        environment = {
            "ip_address": request_ip,
            "is_admin_action": True,
            "admin_user_id": admin_user.id,
        }

        return PolicyContextBuilder.from_user_and_resource(
            user=admin_user, resource=target_resource, action=action, environment=environment
        )

    @staticmethod
    async def build_for_resource(
        user_id: int,
        action: str,
        resource_type: str,
        resource_id: Optional[str],
        db: Optional[Any] = None,
        resource_owner_id: Optional[int] = None,
        additional_attrs: Optional[Dict[str, Any]] = None,
        required_permission: Optional[str] = None,
    ) -> PolicyContext:
        """
        Build context for resource access control.
        Async method to allow database queries for populating user/resource attributes.

        Args:
            user_id: ID of user making request
            action: Action being performed (read, update, delete, assign_role, etc.)
            resource_type: Type of resource (conversation, message, role, user, etc.)
            resource_id: ID of the resource
            db: Database session for fetching user/resource info
            resource_owner_id: ID of resource owner (if known)
            additional_attrs: Additional attributes to include in context
            required_permission: Permission that user must have (e.g., 'read:conversation:owned')

        Returns:
            PolicyContext instance for policy evaluation
        """
        from datetime import datetime, timezone

        from sqlalchemy import and_, select

        from modules.auth.models.auth_model import Role, User, UserRole

        # Build user dict
        user_dict = {
            "id": user_id,
            "is_active": True,
            "has_admin_role": False,
            "permissions": set(),
        }

        try:
            if db:
                user = await db.get(User, user_id)
                if user:
                    # Check admin role using direct query (more reliable)
                    has_admin = False
                    try:
                        admin_query = (
                            select(UserRole)
                            .join(Role, Role.id == UserRole.role_id)
                            .where(
                                and_(
                                    UserRole.user_id == user_id,
                                    UserRole.is_active,
                                    Role.name == "admin",
                                    UserRole.expires_at.is_(None)
                                    | (UserRole.expires_at > datetime.now(timezone.utc)),
                                )
                            )
                        )
                        result = await db.execute(admin_query)
                        has_admin = result.scalar_one_or_none() is not None
                    except Exception:
                        # Fallback to property-based check
                        has_admin = getattr(user, "has_admin_role", False)

                    # Fetch user permissions with cache-with-fallback
                    user_permissions = set()
                    try:
                        from modules.auth.services.authorization_service import (
                            get_user_permissions_with_fallback,
                        )

                        user_permissions = await get_user_permissions_with_fallback(user_id, db)
                    except Exception as e:
                        # Log but don't fail if permission fetch fails
                        from loguru import logger

                        logger.warning(f"Failed to fetch permissions for user {user_id}: {str(e)}")

                    user_dict = {
                        "id": user.id,
                        "email": user.email,
                        "is_active": user.is_active,
                        "has_admin_role": has_admin,
                        "permissions": user_permissions,
                    }
        except Exception:
            pass  # Use defaults if fetch fails

        # Build resource dict
        resource_dict = {
            "id": resource_id,
            "type": resource_type,
            "owner_id": resource_owner_id,
            "is_active": True,
        }

        # Add additional attributes
        if additional_attrs:
            resource_dict.update(additional_attrs)

        # Build environment
        environment = {
            "timestamp": None,
            "ip_address": None,
            "user_agent": None,
            "action": action,
            "resource_type": resource_type,
            "required_permission": required_permission,
        }

        return PolicyContext(
            user=user_dict,
            resource=resource_dict,
            action=action,
            environment=environment,
        )
