"""Authentication SQLAlchemy models with RBAC/ABAC support."""

from datetime import UTC, datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.database import Base


class ApprovalStatus(str, Enum):
    """User approval status enum."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class User(Base):
    """User database model with RBAC relationships."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    blocked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="When user was blocked"
    )
    blocked_by: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True, comment="Admin user ID who blocked this user"
    )
    blocked_reason: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, comment="Reason for blocking"
    )
    approval_status: Mapped[str] = mapped_column(
        SQLEnum(ApprovalStatus, values_callable=lambda x: [e.value for e in x]),
        default=ApprovalStatus.PENDING.value,
        nullable=False,
        comment="User approval status: pending, approved, or rejected",
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="When user was approved"
    )
    approved_by: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True, comment="Admin user ID who approved this user"
    )
    rejected_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="When user was rejected"
    )
    rejected_by: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True, comment="Admin user ID who rejected this user"
    )
    rejected_reason: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, comment="Reason for rejection"
    )
    metadata_: Mapped[Dict[str, Any]] = mapped_column("metadata", JSON, default={}, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    user_roles: Mapped[List["UserRole"]] = relationship(
        "UserRole",
        foreign_keys="UserRole.user_id",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    assigned_roles: Mapped[List["UserRole"]] = relationship(
        "UserRole",
        foreign_keys="UserRole.assigned_by",
        back_populates="assigner",
        cascade="all, delete-orphan",
    )
    audit_logs: Mapped[List["AuditLog"]] = relationship(
        "AuditLog", back_populates="user", cascade="all, delete-orphan"
    )

    @property
    def active_roles(self) -> List["Role"]:
        """Returns list of active, non-expired roles"""
        now = datetime.now(UTC)
        return [
            ur.role
            for ur in self.user_roles
            if ur.is_active and (ur.expires_at is None or ur.expires_at > now)
        ]

    @property
    def has_admin_role(self) -> bool:
        """Quick check for admin role"""
        roles = self.active_roles
        return any(r.name == "admin" for r in roles)


class Role(Base):
    """
    Represents a system role (admin, moderator, user).

    Attributes:
        name: Unique role identifier (e.g., 'admin')
        display_name: Human-readable name
        priority: Determines role hierarchy (higher = more privileged)
        is_system: System roles cannot be deleted
    """

    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique identifier for the role",
    )
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    priority: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, comment="Role hierarchy: higher = more privileged"
    )
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    metadata_: Mapped[Dict[str, Any]] = mapped_column("metadata", JSON, default={}, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=func.now()
    )

    # Relationships
    permissions: Mapped[List["Permission"]] = relationship(
        "Permission", secondary="role_permissions", back_populates="roles", lazy="selectin"
    )
    user_roles: Mapped[List["UserRole"]] = relationship(
        "UserRole", back_populates="role", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Role(name={self.name}, priority={self.priority})>"


class Permission(Base):
    """
    Represents an atomic permission (e.g., read:conversation).

    Format: {action}:{resource}:{scope}
    Examples:
        - read:conversation:owned
        - create:conversation:all
        - delete:user:all
    """

    __tablename__ = "permissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    resource: Mapped[str] = mapped_column(
        String(100), nullable=False, comment="Resource type (conversation, user, system, etc.)"
    )
    action: Mapped[str] = mapped_column(
        String(50), nullable=False, comment="Action type (create, read, update, delete)"
    )
    scope: Mapped[str] = mapped_column(
        String(50), default="owned", nullable=False, comment="Scope level (owned, all, tenant)"
    )
    description: Mapped[Optional[str]] = mapped_column(Text)
    condition_schema: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON, comment="ABAC condition schema (optional)"
    )
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=func.now()
    )

    # Relationships
    roles: Mapped[List["Role"]] = relationship(
        "Role", secondary="role_permissions", back_populates="permissions"
    )

    __table_args__ = (UniqueConstraint("resource", "action", "scope", name="uix_permission"),)

    @property
    def full_name(self) -> str:
        """Returns permission in format: action:resource:scope"""
        return f"{self.action}:{self.resource}:{self.scope}"

    def __repr__(self):
        return f"<Permission({self.full_name})>"


class RolePermission(Base):
    """
    Many-to-many relationship between roles and permissions.
    Tracks who granted which permission to which role and when.
    Prevents duplicate role-permission associations with unique constraint.
    """

    __tablename__ = "role_permissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    role_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("roles.id", ondelete="CASCADE"),
        nullable=False,
        comment="Foreign key to roles table",
    )
    permission_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("permissions.id", ondelete="CASCADE"),
        nullable=False,
        comment="Foreign key to permissions table",
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    granted_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    __table_args__ = (
        UniqueConstraint(
            "role_id",
            "permission_id",
            name="uix_role_permission",
            comment="Prevent duplicate role-permission associations",
        ),
    )


class UserRole(Base):
    """
    Many-to-many relationship between users and roles.
    Supports role expiration and assignment tracking.
    Prevents duplicate user-role assignments with unique constraint.
    """

    __tablename__ = "user_roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        comment="Foreign key to users table - CASCADE delete",
    )
    role_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("roles.id", ondelete="CASCADE"),
        nullable=False,
        comment="Foreign key to roles table - CASCADE delete",
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    assigned_by: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        comment="User who assigned this role - SET NULL if assigner deleted",
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Optional expiration datetime for temporary roles",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        comment="Track if role assignment is currently active",
    )
    metadata_: Mapped[Dict[str, Any]] = mapped_column("metadata", JSON, default={}, nullable=False)

    # Relationships
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id], back_populates="user_roles")
    role: Mapped["Role"] = relationship("Role", back_populates="user_roles", lazy="selectin")
    assigner: Mapped[Optional["User"]] = relationship(
        "User", foreign_keys=[assigned_by], back_populates="assigned_roles"
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "role_id",
            name="uix_user_role",
            comment="Prevent duplicate role assignments to same user",
        ),
    )

    def is_expired(self) -> bool:
        """Check if role assignment has expired"""
        if self.expires_at is None:
            return False
        return datetime.now(UTC) > self.expires_at


class AuditLog(Base):
    """
    Immutable audit trail for all authorization decisions.
    Supports compliance and security investigations.
    Foreign key to users is SET NULL to maintain audit history if user is deleted.
    """

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        comment="User performing the action - SET NULL if user deleted",
    )
    action: Mapped[str] = mapped_column(
        String(100), nullable=False, comment="Type of action (e.g., role_assigned, role_revoked)"
    )
    resource_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    resource_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    decision: Mapped[str] = mapped_column(
        String(20), nullable=False, comment="Decision: 'allow' or 'deny'"
    )
    reason: Mapped[Optional[str]] = mapped_column(Text)
    permission_checked: Mapped[Optional[str]] = mapped_column(String(255))
    policy_evaluated: Mapped[Optional[str]] = mapped_column(String(255))
    metadata_: Mapped[Dict[str, Any]] = mapped_column("metadata", JSON, default={}, nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)  # IPv6 support
    user_agent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationship
    user: Mapped[Optional["User"]] = relationship("User", foreign_keys=[user_id])

    def __repr__(self):
        return f"<AuditLog(user={self.user_id}, action={self.action}, decision={self.decision}, time={self.timestamp})>"
