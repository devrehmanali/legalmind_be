"""Policy engine package exports."""

from .context import PolicyContextBuilder
from .enforcer_extended import (
    check_user_permission,
    check_user_role,
    enforce_admin_only,
    enforce_bulk_operation,
    enforce_owned_resource,
    enforce_role_permission,
    enforce_user_action,
    log_policy_decision,
)
from .policy_engine import (
    Decision,
    Policy,
    PolicyContext,
    PolicyEngine,
    PolicyResult,
    policy_engine,
)

__all__ = [
    # Core engine
    "PolicyEngine",
    "Policy",
    "PolicyContext",
    "PolicyResult",
    "Decision",
    "policy_engine",
    # Context builders
    "PolicyContextBuilder",
    # Extended enforcement
    "check_user_role",
    "check_user_permission",
    "enforce_role_permission",
    "enforce_admin_only",
    "enforce_user_action",
    "enforce_owned_resource",
    "enforce_bulk_operation",
    "log_policy_decision",
]
