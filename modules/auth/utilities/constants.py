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
    CHAT = "chat"
    DOCUMENTS = "documents"
    HISTORY = "history"
    AUDIT = "audit"
    ROLE = "role"
    PERMISSION = "permission"
    SYSTEM = "system"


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

    # Chat Permissions
    CREATE_CHAT = ("chat", "create", "owned", "Create new chat sessions")
    READ_OWN_CHAT = ("chat", "read", "owned", "View own chat history")
    UPDATE_OWN_CHAT = ("chat", "update", "owned", "Update own chats")
    DELETE_OWN_CHAT = ("chat", "delete", "owned", "Delete own chats")

    READ_ALL_CHAT = ("chat", "read", "all", "View all chats")
    UPDATE_ALL_CHAT = ("chat", "update", "all", "Update any chat")
    DELETE_ALL_CHAT = ("chat", "delete", "all", "Delete any chat")
    MODERATE_CHAT = ("chat", "moderate", "all", "Moderate chats")

    # Document Permissions
    CREATE_DOCUMENTS = ("documents", "create", "owned", "Create document entries")
    READ_OWN_DOCUMENTS = ("documents", "read", "owned", "View own documents")
    UPDATE_OWN_DOCUMENTS = ("documents", "update", "owned", "Update own documents")
    DELETE_OWN_DOCUMENTS = ("documents", "delete", "owned", "Delete own documents")
    UPLOAD_DOCUMENTS = ("documents", "upload", "owned", "Upload documents")

    READ_ALL_DOCUMENTS = ("documents", "read", "all", "View all documents")
    UPDATE_ALL_DOCUMENTS = ("documents", "update", "all", "Update any document")
    DELETE_ALL_DOCUMENTS = ("documents", "delete", "all", "Delete any document")
    MANAGE_DOCUMENTS = ("documents", "manage", "all", "Full document management")

    # History Permissions
    READ_OWN_HISTORY = ("history", "read", "owned", "View own history")
    READ_ALL_HISTORY = ("history", "read", "all", "View all history")

    # Audit Permissions
    READ_AUDIT_LOGS = ("audit", "read", "all", "View audit logs")
    EXPORT_AUDIT_LOGS = ("audit", "export", "all", "Export audit logs")

    # Role & Permission Management
    READ_ROLES = ("role", "read", "all", "View roles")
    MANAGE_ROLES = ("role", "manage", "all", "Manage roles and permissions")
    ASSIGN_ROLES = ("role", "update", "all", "Assign roles to users")

    # System Permissions
    READ_SYSTEM_CONFIG = ("system", "read", "all", "View system configuration")
    MANAGE_SYSTEM = ("system", "manage", "all", "Manage system settings")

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
            # Chat management
            Permissions.READ_ALL_CHAT,
            Permissions.UPDATE_ALL_CHAT,
            Permissions.DELETE_ALL_CHAT,
            Permissions.MODERATE_CHAT,
            # Document management
            Permissions.READ_ALL_DOCUMENTS,
            Permissions.UPDATE_ALL_DOCUMENTS,
            Permissions.DELETE_ALL_DOCUMENTS,
            Permissions.MANAGE_DOCUMENTS,
            Permissions.UPLOAD_DOCUMENTS,
            # History access
            Permissions.READ_ALL_HISTORY,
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
            # Chat management
            Permissions.READ_ALL_CHAT,
            Permissions.UPDATE_ALL_CHAT,
            Permissions.DELETE_ALL_CHAT,
            Permissions.MODERATE_CHAT,
            # Document management
            Permissions.READ_ALL_DOCUMENTS,
            Permissions.UPDATE_ALL_DOCUMENTS,
            Permissions.DELETE_ALL_DOCUMENTS,
            Permissions.MANAGE_DOCUMENTS,
            Permissions.UPLOAD_DOCUMENTS,
            # History access
            Permissions.READ_ALL_HISTORY,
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
            # Chat moderation
            Permissions.READ_ALL_CHAT,
            Permissions.UPDATE_ALL_CHAT,
            Permissions.MODERATE_CHAT,
            # Document read access
            Permissions.READ_ALL_DOCUMENTS,
            Permissions.UPDATE_ALL_DOCUMENTS,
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
            # Chat
            Permissions.CREATE_CHAT,
            Permissions.READ_OWN_CHAT,
            Permissions.UPDATE_OWN_CHAT,
            Permissions.DELETE_OWN_CHAT,
            # History
            Permissions.READ_OWN_HISTORY,
            # Documents (read-only)
            Permissions.READ_OWN_DOCUMENTS,
        ],
    }

    PARTNER: Dict[str, any] = {
        "name": RoleType.PARTNER,
        "display_name": "Partner",
        "description": "Partner role with document upload and full chat access",
        "priority": 300,
        "is_system": True,
        "permissions": [
            # Chat access
            Permissions.CREATE_CHAT,
            Permissions.READ_OWN_CHAT,
            Permissions.UPDATE_OWN_CHAT,
            Permissions.DELETE_OWN_CHAT,
            # History access
            Permissions.READ_OWN_HISTORY,
            # Document permissions (full for own, read for all)
            Permissions.CREATE_DOCUMENTS,
            Permissions.READ_OWN_DOCUMENTS,
            Permissions.UPDATE_OWN_DOCUMENTS,
            Permissions.DELETE_OWN_DOCUMENTS,
            Permissions.UPLOAD_DOCUMENTS,
            Permissions.READ_ALL_DOCUMENTS,
        ],
    }

    ASSOCIATE: Dict[str, any] = {
        "name": RoleType.ASSOCIATE,
        "display_name": "Associate",
        "description": "Associate role with limited chat and document access",
        "priority": 200,
        "is_system": True,
        "permissions": [
            # Chat access
            Permissions.CREATE_CHAT,
            Permissions.READ_OWN_CHAT,
            # History access
            Permissions.READ_OWN_HISTORY,
            # Document read-only
            Permissions.READ_OWN_DOCUMENTS,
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
        # Chat
        Permissions.CREATE_CHAT,
        Permissions.READ_OWN_CHAT,
        Permissions.UPDATE_OWN_CHAT,
        Permissions.DELETE_OWN_CHAT,
        # History
        Permissions.READ_OWN_HISTORY,
        # Documents
        Permissions.READ_OWN_DOCUMENTS,
    ]

    CHAT_MODERATOR = [
        Permissions.READ_ALL_CHAT,
        Permissions.UPDATE_ALL_CHAT,
        Permissions.MODERATE_CHAT,
    ]

    DOCUMENT_MANAGER = [
        Permissions.READ_ALL_DOCUMENTS,
        Permissions.UPDATE_ALL_DOCUMENTS,
        Permissions.DELETE_ALL_DOCUMENTS,
        Permissions.MANAGE_DOCUMENTS,
    ]

    USER_MANAGER = [
        Permissions.READ_ALL_USERS,
        Permissions.UPDATE_ALL_USERS,
        Permissions.ASSIGN_ROLES,
    ]

    FULL_ADMIN = (
        BASIC_USER
        + CHAT_MODERATOR
        + DOCUMENT_MANAGER
        + USER_MANAGER
        + [
            Permissions.MANAGE_SYSTEM,
            Permissions.MANAGE_ROLES,
            Permissions.READ_AUDIT_LOGS,
        ]
    )
