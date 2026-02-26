"""
Functional policy enforcement for routes and services.

This module exposes :func:`enforce_policy` as the canonical way to run an
RBAC/ABAC check.  Historically the application offered FastAPI dependency
helpers (see ``core.dependencies``) but those are now deprecated — policies
should be enforced explicitly inside route handlers or service layer code so
that permission logic is easier to follow and reuse outside of request
parameters.
"""

from functools import wraps
from typing import Any, Callable, Dict, Optional

from fastapi import Depends, HTTPException, status
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.dependencies import CurrentUser
from modules.auth.utilities.policies.context import PolicyContextBuilder
from modules.auth.utilities.policies.policy_engine import Decision, policy_engine


async def enforce_policy(
    user_id: int,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    db: Optional[AsyncSession] = None,
    resource_owner_id: Optional[int] = None,
    additional_attrs: Optional[Dict[str, Any]] = None,
    require_all_allow: bool = False,
    required_permission: Optional[str] = None,
) -> tuple[Decision, str]:
    """
    Functional policy enforcement with unified RBAC+ABAC checks.

    Args:
        user_id: ID of user making request
        action: Action being performed (read, create, update, delete, etc.)
        resource_type: Type of resource
        resource_id: ID of the resource
        db: Database session
        resource_owner_id: ID of resource owner
        additional_attrs: Additional resource attributes
        require_all_allow: If True, all applicable policies must allow
        required_permission: Permission required for this action (e.g., 'read:conversation:owned')
            If provided, PermissionPolicy will validate user has this permission

    Returns:
        Tuple of (Decision, reason_string)

    Raises:
        HTTPException: If decision is DENY
    """
    context = await PolicyContextBuilder.build_for_resource(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        db=db,
        resource_owner_id=resource_owner_id,
        additional_attrs=additional_attrs,
        required_permission=required_permission,
    )

    decision, reason, evaluated_policies = policy_engine.make_decision(
        context, require_all_allow=require_all_allow
    )

    logger.debug(
        f"Policy decision: {decision.value}, user={user_id}, action={action}, "
        f"resource={resource_type}/{resource_id}, permission={required_permission}, "
        f"policies={evaluated_policies}"
    )

    if decision == Decision.DENY:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied: {reason}",
        )

    return decision, reason


def check_policy(
    action: str,
    resource_type: str,
    resource_id_param: Optional[str] = None,
    resource_owner_id_param: Optional[str] = None,
):
    """
    Decorator for applying policy checks to route handlers.

    Usage:
        @router.get("/{conversation_id}")
        @check_policy(
            action="read",
            resource_type="conversation",
            resource_id_param="conversation_id",
            resource_owner_id_param="user_id"
        )
        async def get_conversation(
            conversation_id: str,
            current_user: CurrentUser,
            db: AsyncSession = Depends(get_db),
        ):
            ...

    Args:
        action: Action being performed
        resource_type: Type of resource
        resource_id_param: Path/query parameter name containing resource ID
        resource_owner_id_param: Path/query parameter name containing resource owner ID
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            # Extract current_user and db from kwargs
            current_user: CurrentUser = kwargs.get("current_user")
            db: AsyncSession = kwargs.get("db")

            if not current_user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated",
                )

            # Extract resource ID and owner ID from kwargs/args
            resource_id = kwargs.get(resource_id_param) if resource_id_param else None
            resource_owner_id = (
                kwargs.get(resource_owner_id_param) if resource_owner_id_param else None
            )

            # Enforce policy
            await enforce_policy(
                user_id=current_user.id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                db=db,
                resource_owner_id=resource_owner_id,
            )

            return await func(*args, **kwargs)

        return wrapper

    return decorator


async def get_policy_check(
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    resource_owner_id: Optional[int] = None,
    current_user: CurrentUser = Depends(),
    db: AsyncSession = Depends(get_db),
) -> tuple[Decision, str]:
    """
    Dependency for policy checking.

    Usage in routes:
        @router.get("/{conversation_id}")
        async def get_conversation(
            conversation_id: str,
            current_user: CurrentUser,
            db: AsyncSession = Depends(get_db),
            policy: tuple = Depends(
                lambda current_user=Depends(), db=Depends(get_db):
                    get_policy_check(
                        action="read",
                        resource_type="conversation",
                        resource_id=conversation_id,
                        current_user=current_user,
                        db=db,
                    )
            ),
        ):
            ...
    """
    return await enforce_policy(
        user_id=current_user.id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        db=db,
        resource_owner_id=resource_owner_id,
    )


def policy_required(
    action: str,
    resource_type: str,
) -> Callable:
    """
    Simpler decorator for basic policy enforcement.
    Use when resource ID is not needed or is in the resource data itself.

    Usage:
        @router.post("")
        @policy_required(action="create", resource_type="chat")
        async def send_message(
            request: ChatRequest,
            current_user: CurrentUser,
            db: AsyncSession = Depends(get_db),
        ):
            ...
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            current_user: CurrentUser = kwargs.get("current_user")
            db: AsyncSession = kwargs.get("db")

            if not current_user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated",
                )

            await enforce_policy(
                user_id=current_user.id,
                action=action,
                resource_type=resource_type,
                db=db,
            )

            return await func(*args, **kwargs)

        return wrapper

    return decorator


def get_context_builder_for_route():
    """
    Factory function to get context builder for routes.
    Allows routes to build policy contexts with user and resource data.

    Usage:
        builder = get_context_builder_for_route()
        context = builder.from_user_and_resource(user, resource, "read")
    """
    return PolicyContextBuilder


def evaluate_policy_for_resource(
    user_id: int,
    action: str,
    resource_type: str,
    resource_id: str,
    resource_owner_id: Optional[int] = None,
    additional_attrs: Optional[Dict[str, Any]] = None,
) -> bool:
    """
    Functional policy evaluation that returns boolean instead of raising exception.
    Useful for conditional logic in services.

    Returns:
        True if access is allowed, False otherwise
    """
    try:
        decision, _ = run_sync_policy_check(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            resource_owner_id=resource_owner_id,
            additional_attrs=additional_attrs,
        )
        return decision == Decision.ALLOW
    except Exception:
        return False


def run_sync_policy_check(
    user_id: int,
    action: str,
    resource_type: str,
    resource_id: str,
    resource_owner_id: Optional[int] = None,
    additional_attrs: Optional[Dict[str, Any]] = None,
) -> tuple[Decision, str]:
    """
    Synchronous policy check (non-async).
    Use in services that don't have async context.
    """
    from modules.auth.utilities.policies.policy_engine import PolicyContext

    user_dict = {"id": user_id, "is_active": True}
    resource_dict = {
        "id": resource_id,
        "type": resource_type,
        "owner_id": resource_owner_id,
        "is_active": True,
    }

    if additional_attrs:
        resource_dict.update(additional_attrs)

    context = PolicyContext(
        user=user_dict,
        resource=resource_dict,
        action=action,
        environment={},
    )

    decision, reason, _ = policy_engine.make_decision(context)

    logger.debug(
        f"Sync policy check: {decision.value}, user={user_id}, "
        f"action={action}, resource={resource_type}/{resource_id}"
    )

    return decision, reason
