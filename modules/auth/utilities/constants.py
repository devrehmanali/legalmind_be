"""
Authorization constants and permission definitions.

Permission Format: {action}:{resource}:{scope}
    - action: create, read, update, delete, manage
    - resource: user, conversation, message, system, role
    - scope: owned, all, tenant

Examples:
    - read:conversation:owned  -> Read own conversations
    - delete:user:all          -> Delete any user
    - manage:system:all        -> Full system management
"""

from enum import Enum
from typing import Dict, List


class ResourceType(str, Enum):
    """Resource types in the system"""

    USER = "user"
    CONVERSATION = "conversation"
    MESSAGE = "message"
    HISTORY = "history"
    AGENT = "agent"
    RESEARCH = "research"
    ROLE = "role"
    PERMISSION = "permission"
    SYSTEM = "system"
    AUDIT = "audit"


class ActionType(str, Enum):
    """Action types for permissions"""

    CREATE = "create"
    READ = "read"
    UPDATE = "update"
    DELETE = "delete"
    MANAGE = "manage"  # Full CRUD + special operations
    EXPORT = "export"
    MODERATE = "moderate"


class ScopeType(str, Enum):
    """Permission scopes"""

    OWNED = "owned"  # Only user's own resources
    ALL = "all"  # All resources in system
    TENANT = "tenant"  # Organization/tenant level (future)


class RoleType(str, Enum):
    """System role identifiers"""

    ADMIN = "admin"
    MODERATOR = "moderator"
    USER = "user"
    PARTNER = "partner"
    ASSOCIATE = "associate"


# Permission Definitions
class Permissions:
    """
    Centralized permission definitions.
    Each permission is a tuple of (resource, action, scope, description)
    """

    # User Permissions
    READ_OWN_USER = ("user", "read", "owned", "View own user profile")
    UPDATE_OWN_USER = ("user", "update", "owned", "Update own user profile")
    DELETE_OWN_USER = ("user", "delete", "owned", "Delete own account")

    READ_ALL_USERS = ("user", "read", "all", "View all user profiles")
    UPDATE_ALL_USERS = ("user", "update", "all", "Update any user profile")
    DELETE_ALL_USERS = ("user", "delete", "all", "Delete any user account")
    MANAGE_USERS = ("user", "manage", "all", "Full user management")

    # Conversation Permissions
    CREATE_CONVERSATION = ("conversation", "create", "owned", "Create new conversations")
    READ_OWN_CONVERSATIONS = ("conversation", "read", "owned", "View own conversations")
    UPDATE_OWN_CONVERSATIONS = ("conversation", "update", "owned", "Update own conversations")
    DELETE_OWN_CONVERSATIONS = ("conversation", "delete", "owned", "Delete own conversations")

    READ_ALL_CONVERSATIONS = ("conversation", "read", "all", "View all conversations")
    UPDATE_ALL_CONVERSATIONS = ("conversation", "update", "all", "Update any conversation")
    DELETE_ALL_CONVERSATIONS = ("conversation", "delete", "all", "Delete any conversation")
    MODERATE_CONVERSATIONS = ("conversation", "moderate", "all", "Moderate conversations")

    # Message Permissions
    CREATE_MESSAGE = ("message", "create", "owned", "Send messages")
    READ_OWN_MESSAGES = ("message", "read", "owned", "View own messages")
    DELETE_OWN_MESSAGES = ("message", "delete", "owned", "Delete own messages")

    READ_ALL_MESSAGES = ("message", "read", "all", "View all messages")
    DELETE_ALL_MESSAGES = ("message", "delete", "all", "Delete any message")
    MODERATE_MESSAGES = ("message", "moderate", "all", "Moderate messages")

    # History Permissions
    READ_OWN_HISTORY = ("history", "read", "owned", "View own conversation history")
    READ_ALL_HISTORY = ("history", "read", "all", "View all conversation history")

    # Agent Permissions
    READ_OWN_AGENT = ("agent", "read", "owned", "View own agent interactions")
    READ_ALL_AGENT = ("agent", "read", "all", "View all agent interactions")

    # Research Permissions
    READ_OWN_RESEARCH = ("research", "read", "owned", "Access research features (limited)")
    READ_ALL_RESEARCH = ("research", "read", "all", "Manage research features")

    # Role & Permission Management
    READ_ROLES = ("role", "read", "all", "View roles")
    MANAGE_ROLES = ("role", "manage", "all", "Manage roles and permissions")
    ASSIGN_ROLES = ("role", "update", "all", "Assign roles to users")

    # System Permissions
    READ_SYSTEM_CONFIG = ("system", "read", "all", "View system configuration")
    MANAGE_SYSTEM = ("system", "manage", "all", "Manage system settings")

    # Audit Permissions
    READ_AUDIT_LOGS = ("audit", "read", "all", "View audit logs")
    EXPORT_AUDIT_LOGS = ("audit", "export", "all", "Export audit logs")

    # Document & Upload Permissions
    UPLOAD_DOCUMENTS = ("documents", "upload", "owned", "Upload documents")
    READ_OWN_DOCUMENTS = ("documents", "read", "owned", "View own documents")
    READ_ALL_DOCUMENTS = ("documents", "read", "all", "View all documents")

    @classmethod
    def all_permissions(cls) -> List[tuple]:
        """Returns all defined permissions"""
        return [
            getattr(cls, attr)
            for attr in dir(cls)
            if not attr.startswith("_") and isinstance(getattr(cls, attr), tuple)
        ]

    @classmethod
    def get_permission_string(cls, permission: tuple) -> str:
        """Convert permission tuple to string format"""
        resource, action, scope, _ = permission
        return f"{action}:{resource}:{scope}"


# Role Definitions
class RoleDefinitions:
    """
    Define default roles and their permissions.
    Each role maps to a set of permission tuples.
    """

    ADMIN: Dict[str, any] = {
        "name": RoleType.ADMIN,
        "display_name": "Administrator",
        "description": "Full system access and user management",
        "priority": 1000,
        "is_system": True,
        "permissions": [
            # User management
            Permissions.READ_ALL_USERS,
            Permissions.UPDATE_ALL_USERS,
            Permissions.DELETE_ALL_USERS,
            Permissions.MANAGE_USERS,
            # Conversation management
            Permissions.READ_ALL_CONVERSATIONS,
            Permissions.UPDATE_ALL_CONVERSATIONS,
            Permissions.DELETE_ALL_CONVERSATIONS,
            Permissions.MODERATE_CONVERSATIONS,
            # Message management
            Permissions.READ_ALL_MESSAGES,
            Permissions.DELETE_ALL_MESSAGES,
            Permissions.MODERATE_MESSAGES,
            # Role management
            Permissions.READ_ROLES,
            Permissions.MANAGE_ROLES,
            Permissions.ASSIGN_ROLES,
            # System management
            Permissions.READ_SYSTEM_CONFIG,
            Permissions.MANAGE_SYSTEM,
            # Audit
            Permissions.READ_AUDIT_LOGS,
            Permissions.EXPORT_AUDIT_LOGS,
        ],
    }

    MODERATOR: Dict[str, any] = {
        "name": RoleType.MODERATOR,
        "display_name": "Moderator",
        "description": "Content moderation and user support",
        "priority": 500,
        "is_system": True,
        "permissions": [
            # Limited user access
            Permissions.READ_ALL_USERS,
            Permissions.UPDATE_ALL_USERS,
            # Conversation moderation
            Permissions.READ_ALL_CONVERSATIONS,
            Permissions.UPDATE_ALL_CONVERSATIONS,
            Permissions.MODERATE_CONVERSATIONS,
            # Message moderation
            Permissions.READ_ALL_MESSAGES,
            Permissions.DELETE_ALL_MESSAGES,
            Permissions.MODERATE_MESSAGES,
            # Basic system access
            Permissions.READ_SYSTEM_CONFIG,
            # Audit access
            Permissions.READ_AUDIT_LOGS,
        ],
    }

    USER: Dict[str, any] = {
        "name": RoleType.USER,
        "display_name": "User",
        "description": "Standard user with basic access",
        "priority": 100,
        "is_system": True,
        "permissions": [
            # Own user profile
            Permissions.READ_OWN_USER,
            Permissions.UPDATE_OWN_USER,
            Permissions.DELETE_OWN_USER,
            # Conversations
            Permissions.CREATE_CONVERSATION,
            Permissions.READ_OWN_CONVERSATIONS,
            Permissions.UPDATE_OWN_CONVERSATIONS,
            Permissions.DELETE_OWN_CONVERSATIONS,
            # Messages
            Permissions.CREATE_MESSAGE,
            Permissions.READ_OWN_MESSAGES,
            Permissions.DELETE_OWN_MESSAGES,
            # History
            Permissions.READ_OWN_HISTORY,
            # Agent interactions
            Permissions.READ_OWN_AGENT,
            # Research
            Permissions.READ_OWN_RESEARCH,
        ],
    }

    PARTNER: Dict[str, any] = {
        "name": RoleType.PARTNER,
        "display_name": "Partner",
        "description": "Partner role with document upload and indexing capabilities",
        "priority": 300,
        "is_system": True,
        "permissions": [
            Permissions.CREATE_CONVERSATION,
            Permissions.READ_OWN_CONVERSATIONS,
            Permissions.CREATE_MESSAGE,
            Permissions.READ_OWN_MESSAGES,
            Permissions.READ_OWN_AGENT,
            Permissions.READ_OWN_RESEARCH,
            # Document upload permission (formal)
            Permissions.UPLOAD_DOCUMENTS,
            Permissions.READ_OWN_DOCUMENTS,
        ],
    }

    ASSOCIATE: Dict[str, any] = {
        "name": RoleType.ASSOCIATE,
        "display_name": "Associate",
        "description": "Associate role with limited upload and chat access",
        "priority": 200,
        "is_system": True,
        "permissions": [
            Permissions.CREATE_CONVERSATION,
            Permissions.CREATE_MESSAGE,
            Permissions.READ_OWN_MESSAGES,
        ],
    }

    @classmethod
    def all_roles(cls) -> List[Dict]:
        """Returns all role definitions"""
        return [cls.ADMIN, cls.MODERATOR, cls.USER, cls.PARTNER, cls.ASSOCIATE]


# Default Admin Credentials Configuration
class AdminDefaults:
    """Default admin account configuration"""

    EMAIL = "admin@islamicai.com"
    DISPLAY_NAME = "System Administrator"
    # Password will be auto-generated on first run


# Permission Groups for easier management
class PermissionGroups:
    """Logical groupings of permissions for bulk assignment"""

    BASIC_USER = [
        # User profile
        Permissions.READ_OWN_USER,
        Permissions.UPDATE_OWN_USER,
        # Conversations
        Permissions.CREATE_CONVERSATION,
        Permissions.READ_OWN_CONVERSATIONS,
        Permissions.UPDATE_OWN_CONVERSATIONS,
        Permissions.DELETE_OWN_CONVERSATIONS,
        # Messages
        Permissions.CREATE_MESSAGE,
        Permissions.READ_OWN_MESSAGES,
        Permissions.DELETE_OWN_MESSAGES,
        # History
        Permissions.READ_OWN_HISTORY,
        # Agent
        Permissions.READ_OWN_AGENT,
        # Research
        Permissions.READ_OWN_RESEARCH,
    ]

    CONTENT_MODERATOR = [
        Permissions.READ_ALL_CONVERSATIONS,
        Permissions.MODERATE_CONVERSATIONS,
        Permissions.READ_ALL_MESSAGES,
        Permissions.MODERATE_MESSAGES,
    ]

    USER_MANAGER = [
        Permissions.READ_ALL_USERS,
        Permissions.UPDATE_ALL_USERS,
        Permissions.ASSIGN_ROLES,
    ]

    FULL_ADMIN = (
        BASIC_USER
        + CONTENT_MODERATOR
        + USER_MANAGER
        + [
            Permissions.MANAGE_SYSTEM,
            Permissions.MANAGE_ROLES,
            Permissions.READ_AUDIT_LOGS,
        ]
    )
