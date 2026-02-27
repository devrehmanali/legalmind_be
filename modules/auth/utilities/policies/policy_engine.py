"""
ABAC Policy Engine for fine-grained access control.
Evaluates attribute-based policies for resource access.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional

from loguru import logger


class Decision(Enum):
    """Policy evaluation decisions"""

    ALLOW = "allow"
    DENY = "deny"
    NOT_APPLICABLE = "not_applicable"


@dataclass
class PolicyContext:
    """
    Context for policy evaluation.
    Contains all relevant information about the access request.
    """

    user: Dict[str, Any]
    resource: Dict[str, Any]
    action: str
    environment: Dict[str, Any]

    @property
    def user_id(self) -> int:
        return self.user.get("id")

    @property
    def resource_owner_id(self) -> Optional[int]:
        return self.resource.get("owner_id") or self.resource.get("user_id")

    @property
    def resource_type(self) -> str:
        return self.resource.get("type", "unknown")

    @property
    def resource_id(self) -> Optional[str]:
        return self.resource.get("id")

    @property
    def user_permissions(self) -> set:
        """Get user's permission set"""
        return self.user.get("permissions", set())

    @property
    def required_permission(self) -> Optional[str]:
        """Get required permission from environment"""
        return self.environment.get("required_permission")


@dataclass
class PolicyResult:
    """Result of policy evaluation"""

    decision: Decision
    reason: str
    policy_name: str
    metadata: Optional[Dict[str, Any]] = None


class Policy:
    """
    Base class for ABAC policies.
    Each policy implements a specific access control rule.
    """

    def __init__(self, name: str, description: str = ""):
        self.name = name
        self.description = description

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        """
        Evaluate the policy against the given context.
        Must be implemented by subclasses.
        """
        raise NotImplementedError("Subclasses must implement evaluate()")

    def is_applicable(self, context: PolicyContext) -> bool:
        """
        Check if this policy applies to the given context.
        Default implementation returns True (always applicable).
        """
        return True


class OwnershipPolicy(Policy):
    """
    Policy that allows access if user owns the resource.
    """

    def __init__(self):
        super().__init__("ownership_policy", "Allows access if user owns the resource")

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        if context.resource_owner_id == context.user_id:
            return PolicyResult(
                Decision.ALLOW,
                f"User {context.user_id} owns resource {context.resource_id}",
                self.name,
            )

        return PolicyResult(
            Decision.NOT_APPLICABLE,
            f"User {context.user_id} does not own resource {context.resource_id}",
            self.name,
        )


class PermissionPolicy(Policy):
    """
    Policy that validates role-based permissions (RBAC).
    Checks if user has required permission with proper scope validation.
    Implements permission scope escalation: 'all' scope covers 'owned' scope actions.
    """

    def __init__(self):
        super().__init__(
            "permission_policy",
            "Validates user has required permission with proper scope",
        )

    def is_applicable(self, context: PolicyContext) -> bool:
        """Only applicable if a required permission is specified"""
        return context.required_permission is not None

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        """
        Evaluate if user has required permission.

        Permission format: {action}:{resource}:{scope}
        Example: 'read:conversation:owned'

        Scope escalation:
        - User with 'read:conversation:all' can perform 'read:conversation:owned'
        - User with specific scope cannot exceed it
        """
        required_perm = context.required_permission

        if not required_perm:
            return PolicyResult(Decision.NOT_APPLICABLE, "No permission required", self.name)

        user_perms = context.user_permissions

        # Check exact permission match
        if required_perm in user_perms:
            return PolicyResult(
                Decision.ALLOW,
                f"User {context.user_id} has required permission: {required_perm}",
                self.name,
            )

        # Check scope escalation: 'all' scope covers 'owned' scope
        try:
            parts = required_perm.split(":")
            if len(parts) == 3:
                action, resource, scope = parts

                # Check if user has 'all' scope for same action:resource
                escalated_perm = f"{action}:{resource}:all"
                if scope == "owned" and escalated_perm in user_perms:
                    return PolicyResult(
                        Decision.ALLOW,
                        f"User {context.user_id} has escalated permission: {escalated_perm}",
                        self.name,
                    )
        except (ValueError, IndexError):
            logger.warning(f"Invalid permission format: {required_perm}")

        # Permission not found
        return PolicyResult(
            Decision.DENY,
            f"User {context.user_id} missing required permission: {required_perm}",
            self.name,
        )


class StatusPolicy(Policy):
    """
    Policy that checks user and resource status.
    """

    def __init__(self):
        super().__init__("status_policy", "Checks if user and resource are active")

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        user_active = context.user.get("is_active", True)
        resource_active = context.resource.get("is_active", True)

        if not user_active:
            return PolicyResult(Decision.DENY, f"User {context.user_id} is not active", self.name)

        if not resource_active:
            return PolicyResult(
                Decision.DENY, f"Resource {context.resource_id} is not active", self.name
            )

        return PolicyResult(Decision.ALLOW, "User and resource are both active", self.name)


class AdminOverridePolicy(Policy):
    """
    Policy that allows admins to bypass other checks.
    """

    def __init__(self):
        super().__init__("admin_override_policy", "Allows admin users to bypass restrictions")

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        is_admin = context.user.get("has_admin_role", False)

        if is_admin:
            return PolicyResult(
                Decision.ALLOW, f"Admin user {context.user_id} granted access", self.name
            )

        return PolicyResult(
            Decision.NOT_APPLICABLE, f"User {context.user_id} is not admin", self.name
        )


class ConversationPolicy(Policy):
    """
    Policy for conversation-specific rules.
    Allows access to conversations where user is a participant.
    """

    def __init__(self):
        super().__init__("conversation_policy", "Conversation-specific access rules")

    def is_applicable(self, context: PolicyContext) -> bool:
        # Only applicable for specific conversation resources (not list endpoints)
        return context.resource_type == "conversation" and context.resource_id is not None

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        participants = context.resource.get("participant_ids", [])
        if context.user_id in participants:
            return PolicyResult(
                Decision.ALLOW,
                f"User {context.user_id} is participant in conversation {context.resource_id}",
                self.name,
            )
        return PolicyResult(
            Decision.NOT_APPLICABLE,
            f"User {context.user_id} is not participant in conversation {context.resource_id}",
            self.name,
        )


class ChatPolicy(Policy):
    """
    Policy for chat module access.
    Allows authenticated users to send messages.
    """

    def __init__(self):
        super().__init__("chat_policy", "Chat module access rules")

    def is_applicable(self, context: PolicyContext) -> bool:
        return context.resource_type == "chat"

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        if context.action in ["message", "send", "create"]:
            return PolicyResult(
                Decision.ALLOW,
                f"User {context.user_id} can send chat messages",
                self.name,
            )
        return PolicyResult(
            Decision.NOT_APPLICABLE,
            f"Chat policy does not apply to action {context.action}",
            self.name,
        )


class HistoryPolicy(Policy):
    """
    Policy for history/conversation management.
    Allows users to access their own conversations and history.
    """

    def __init__(self):
        super().__init__("history_policy", "History and conversation access rules")

    def is_applicable(self, context: PolicyContext) -> bool:
        # Only applicable for specific resource instances (not list endpoints)
        return (
            context.resource_type in ["conversation", "history", "message"]
            and context.resource_id is not None
        )

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        owner_id = context.resource_owner_id

        # If owner_id is unknown (not fetched yet), defer to PermissionPolicy
        if owner_id is None:
            return PolicyResult(
                Decision.NOT_APPLICABLE,
                "Resource ownership not available; deferring to permission check",
                self.name,
            )

        if owner_id == context.user_id:
            return PolicyResult(
                Decision.ALLOW,
                f"User {context.user_id} owns {context.resource_type} {context.resource_id}",
                self.name,
            )

        participant_ids = context.resource.get("participant_ids", [])
        if context.user_id in participant_ids:
            return PolicyResult(
                Decision.ALLOW,
                f"User {context.user_id} is participant in {context.resource_type} {context.resource_id}",
                self.name,
            )

        return PolicyResult(
            Decision.DENY,
            f"User {context.user_id} cannot access {context.resource_type} {context.resource_id}",
            self.name,
        )


class DocumentPolicy(Policy):
    """
    Policy for document analysis and processing.
    Allows authenticated users to analyze documents.
    """

    def __init__(self):
        super().__init__("document_policy", "Document analysis access rules")

    def is_applicable(self, context: PolicyContext) -> bool:
        return context.resource_type in ["documents", "document_analysis", "document_search"]

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        if context.action in ["query", "search", "read", "analyze"]:
            return PolicyResult(
                Decision.ALLOW,
                f"User {context.user_id} can perform {context.action} on documents",
                self.name,
            )
        return PolicyResult(
            Decision.NOT_APPLICABLE,
            f"Document policy does not apply to action {context.action}",
            self.name,
        )


class AgentPolicy(Policy):
    """
    Policy for agent service access.
    Allows authenticated users to query agents for legal analysis.
    """

    def __init__(self):
        super().__init__("agent_policy", "Agent service access rules")

    def is_applicable(self, context: PolicyContext) -> bool:
        return context.resource_type in ["agent", "document_query", "legal_analysis"]

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        if context.action in ["query", "ask", "analyze", "read"]:
            return PolicyResult(
                Decision.ALLOW,
                f"User {context.user_id} can {context.action} agent",
                self.name,
            )
        return PolicyResult(
            Decision.NOT_APPLICABLE,
            f"Agent policy does not apply to action {context.action}",
            self.name,
        )


class UserManagementPolicy(Policy):
    """
    Policy for user management operations.
    Restricts user management to admin users.
    """

    def __init__(self):
        super().__init__("user_management_policy", "User management access rules")

    def is_applicable(self, context: PolicyContext) -> bool:
        return context.resource_type == "user"

    def evaluate(self, context: PolicyContext) -> PolicyResult:
        is_admin = context.user.get("has_admin_role", False)

        if context.action in ["list", "approve", "block", "delete"]:
            if is_admin:
                return PolicyResult(
                    Decision.ALLOW,
                    f"Admin user {context.user_id} can perform {context.action} on users",
                    self.name,
                )
            return PolicyResult(
                Decision.DENY,
                f"Only admins can perform {context.action} on users",
                self.name,
            )

        if context.action in ["read", "update"] and context.resource_owner_id == context.user_id:
            return PolicyResult(
                Decision.ALLOW,
                f"User {context.user_id} can perform {context.action} on their own profile",
                self.name,
            )

        return PolicyResult(
            Decision.NOT_APPLICABLE,
            "User management policy does not apply",
            self.name,
        )


class PolicyEngine:
    """
    Main policy evaluation engine.
    Combines multiple policies with configurable logic.
    """

    def __init__(self):
        self.policies: List[Policy] = []
        self._load_default_policies()

    def _load_default_policies(self):
        """Load the default set of policies"""
        self.add_policy(PermissionPolicy())
        self.add_policy(AdminOverridePolicy())
        self.add_policy(StatusPolicy())
        self.add_policy(OwnershipPolicy())
        self.add_policy(ConversationPolicy())
        self.add_policy(ChatPolicy())
        self.add_policy(HistoryPolicy())
        self.add_policy(DocumentPolicy())
        self.add_policy(AgentPolicy())
        self.add_policy(UserManagementPolicy())

    def add_policy(self, policy: Policy):
        """Add a policy to the engine"""
        self.policies.append(policy)
        logger.debug(f"Added policy: {policy.name}")

    def remove_policy(self, policy_name: str):
        """Remove a policy from the engine"""
        self.policies = [p for p in self.policies if p.name != policy_name]
        logger.debug(f"Removed policy: {policy_name}")

    def evaluate_policies(
        self, context: PolicyContext, require_all_allow: bool = False
    ) -> List[PolicyResult]:
        """
        Evaluate all applicable policies.

        Args:
            context: Policy evaluation context
            require_all_allow: If True, all policies must allow; if False, any allow is sufficient

        Returns:
            List of policy results
        """
        results = []

        for policy in self.policies:
            if policy.is_applicable(context):
                try:
                    result = policy.evaluate(context)
                    results.append(result)
                    logger.debug(f"Policy {policy.name}: {result.decision.value} - {result.reason}")
                except Exception as e:
                    logger.error(f"Policy evaluation failed for {policy.name}: {str(e)}")
                    results.append(
                        PolicyResult(
                            Decision.DENY, f"Policy evaluation failed: {str(e)}", policy.name
                        )
                    )

        return results

    def make_decision(
        self, context: PolicyContext, require_all_allow: bool = False
    ) -> tuple[Decision, str, List[str]]:
        """
        Make an overall access decision based on policy results.

        Args:
            context: Policy evaluation context
            require_all_allow: If True, all applicable policies must allow

        Returns:
            Tuple of (decision, reason, evaluated_policies)
        """
        results = self.evaluate_policies(context, require_all_allow)
        evaluated_policies = [r.policy_name for r in results]

        if not results:
            return Decision.NOT_APPLICABLE, "No applicable policies", evaluated_policies

        # Check for explicit deny
        deny_results = [r for r in results if r.decision == Decision.DENY]
        if deny_results:
            reason = deny_results[0].reason
            return Decision.DENY, reason, evaluated_policies

        # Check for allow conditions
        allow_results = [r for r in results if r.decision == Decision.ALLOW]

        if require_all_allow:
            # All applicable policies must allow
            if len(allow_results) == len(results):
                return Decision.ALLOW, "All policies allow access", evaluated_policies
            else:
                not_allowed = [r for r in results if r.decision != Decision.ALLOW]
                reason = not_allowed[0].reason if not_allowed else "Not all policies allow"
                return Decision.DENY, reason, evaluated_policies
        else:
            # Any allow policy is sufficient
            if allow_results:
                reason = allow_results[0].reason
                return Decision.ALLOW, reason, evaluated_policies
            else:
                return Decision.DENY, "No policies allow access", evaluated_policies


# Global policy engine instance
policy_engine = PolicyEngine()
