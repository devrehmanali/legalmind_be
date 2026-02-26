"""
Pydantic schemas for authorization-related requests and responses.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import MetaData


# Helper function to convert metadata objects to dictionaries
def _convert_metadata_to_dict(value: Any) -> Dict[str, Any]:
    """
    Convert non-dict metadata objects (like SQLAlchemy MetaData) to dictionaries.

    Args:
        value: The metadata value to convert

    Returns:
        Dictionary representation of the metadata
    """
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, MetaData):
        # Convert SQLAlchemy MetaData object to empty dict
        # MetaData object doesn't contain user data, so return empty dict
        return {}
    if hasattr(value, "__dict__"):
        # Try to convert other objects via __dict__
        try:
            return dict(value.__dict__)
        except Exception:
            return {}
    return {}


# Permission Schemas
class PermissionBase(BaseModel):
    """Base permission schema"""

    resource: str = Field(..., description="Resource type (e.g., 'conversation')")
    action: str = Field(..., description="Action type (e.g., 'read')")
    scope: str = Field(default="owned", description="Permission scope")
    description: Optional[str] = Field(None, description="Human-readable description")
    condition_schema: Optional[Dict[str, Any]] = Field(None, description="ABAC conditions")


class PermissionCreate(PermissionBase):
    """Schema for creating a permission"""

    pass


class PermissionRead(PermissionBase):
    """Schema for reading a permission"""

    id: int
    full_name: str = Field(..., description="Full permission string (action:resource:scope)")
    is_system: bool
    created_at: datetime

    class Config:
        from_attributes = True


class PermissionUpdate(BaseModel):
    """Schema for updating a permission"""

    description: Optional[str] = None
    condition_schema: Optional[Dict[str, Any]] = None


# Role Schemas
class RoleBase(BaseModel):
    """Base role schema"""

    name: str = Field(..., min_length=2, max_length=50, description="Role identifier")
    display_name: str = Field(..., min_length=2, max_length=100, description="Human-readable name")
    description: Optional[str] = Field(None, description="Role description")
    priority: int = Field(default=0, description="Role priority (higher = more privileged)")


class RoleCreate(RoleBase):
    """Schema for creating a role"""

    permission_ids: Optional[List[int]] = Field(default=[], description="Initial permissions")


class RoleRead(RoleBase):
    """Schema for reading a role"""

    id: int
    is_system: bool
    is_active: bool
    metadata_: Dict[str, Any] = Field(default={}, alias="metadata")
    created_at: datetime
    updated_at: Optional[datetime]
    permissions: List[PermissionRead] = Field(default=[], description="Associated permissions")

    class Config:
        from_attributes = True
        populate_by_name = True

    @field_validator("metadata_", mode="before")
    @classmethod
    def convert_metadata_to_dict(cls, value: Any) -> Dict[str, Any]:
        """Convert SQLAlchemy MetaData or other objects to dictionary"""
        return _convert_metadata_to_dict(value)


class RoleUpdate(BaseModel):
    """Schema for updating a role"""

    display_name: Optional[str] = Field(None, min_length=2, max_length=100)
    description: Optional[str] = None
    is_active: Optional[bool] = None


# User Role Assignment Schemas
class UserRoleAssignRequest(BaseModel):
    """Request to assign a role to a user"""

    user_id: int = Field(..., description="Target user ID")
    role_id: int = Field(..., description="Role to assign")
    expires_at: Optional[datetime] = Field(None, description="Optional expiration datetime")
    metadata_: Optional[Dict[str, Any]] = Field(default={}, alias="metadata")

    @field_validator("metadata_", mode="before")
    @classmethod
    def convert_metadata_to_dict(cls, value: Any) -> Optional[Dict[str, Any]]:
        """Convert SQLAlchemy MetaData or other objects to dictionary"""
        if value is None:
            return None
        return _convert_metadata_to_dict(value)


class UserRoleRevokeRequest(BaseModel):
    """Request to revoke a role from a user"""

    user_id: int = Field(..., description="Target user ID")
    role_id: int = Field(..., description="Role to revoke")


class UserRoleRead(BaseModel):
    id: int
    user_id: int
    role_id: int
    role_name: str
    role_display_name: str
    assigned_at: datetime
    assigned_by: Optional[int]
    expires_at: Optional[datetime]
    is_active: bool

    class Config:
        from_attributes = True

    @model_validator(mode="after")
    def compute_is_active(self):
        if self.expires_at and self.expires_at < datetime.now(timezone.utc):
            self.is_active = False
        return self


# Permission Check Schemas
class PermissionCheckRequest(BaseModel):
    """Request to check if user has permission"""

    permission: str = Field(..., description="Permission string (action:resource:scope)")
    resource_id: Optional[str] = Field(None, description="Specific resource ID for ABAC")


class PermissionCheckResponse(BaseModel):
    """Response for permission check"""

    has_permission: bool
    reason: Optional[str] = Field(None, description="Explanation for decision")
    evaluated_policies: List[str] = Field(default=[], description="Policies evaluated")


# Bulk Operations
class BulkRoleAssignRequest(BaseModel):
    """Assign multiple roles to multiple users"""

    user_ids: List[int] = Field(description="User IDs")
    role_ids: List[int] = Field(description="Role IDs")
    expires_at: Optional[datetime] = None


class BulkPermissionAssignRequest(BaseModel):
    """Assign multiple permissions to a role"""

    role_id: int
    permission_ids: List[int] = Field(description="Permission IDs to assign")


# Admin Initialization
class AdminCredentialsResponse(BaseModel):
    """Response for admin credential retrieval"""

    email: str
    password: str = Field(..., description="Auto-generated password (show once)")
    display_name: str
    message: str = Field(
        default="Save these credentials securely. Password will not be shown again."
    )


class AdminCredentialsResetRequest(BaseModel):
    """Request to reset admin credentials"""

    new_email: Optional[str] = Field(None, description="New admin email")
    regenerate_password: bool = Field(default=True, description="Generate new password")


# User with Roles
class UserWithRolesRead(BaseModel):
    """Extended user schema with roles"""

    id: int
    email: str
    is_active: bool
    created_at: datetime
    roles: List[RoleRead] = Field(default=[], description="User's active roles")
    permissions: List[str] = Field(default=[], description="Computed permissions")

    class Config:
        from_attributes = True


# Audit Schemas
class AuditLogRead(BaseModel):
    """Schema for reading audit logs"""

    id: int
    user_id: Optional[int]
    action: str
    resource_type: Optional[str]
    resource_id: Optional[str]
    decision: str
    reason: Optional[str]
    permission_checked: Optional[str]
    policy_evaluated: Optional[str]
    ip_address: Optional[str]
    timestamp: datetime

    class Config:
        from_attributes = True


class AuditLogQuery(BaseModel):
    """Query parameters for audit log search"""

    user_id: Optional[int] = None
    action: Optional[str] = None
    decision: Optional[str] = Field(None, pattern="^(allow|deny)$")
    resource_type: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    limit: int = Field(default=100, le=1000)
    offset: int = Field(default=0, ge=0)


# User Blocking Schemas
class UserBlockRequest(BaseModel):
    """Request to block a user"""

    reason: Optional[str] = Field(
        None, min_length=5, max_length=500, description="Reason for blocking the user"
    )


class UserUnblockRequest(BaseModel):
    """Request to unblock a user"""

    reason: Optional[str] = Field(
        None, min_length=5, max_length=500, description="Reason for unblocking the user"
    )


class UserBlockInfo(BaseModel):
    """Information about a blocked user"""

    user_id: int
    email: str
    is_blocked: bool
    blocked_at: Optional[datetime]
    blocked_by: Optional[int] = Field(None, description="User ID who blocked this user")
    blocked_reason: Optional[str]

    class Config:
        from_attributes = True


class UserBlockStatusResponse(BaseModel):
    """Response for block/unblock operations"""

    id: int
    email: str
    full_name: str
    is_blocked: bool
    blocked_at: Optional[datetime]
    blocked_by: Optional[int]
    blocked_reason: Optional[str]
    updated_at: datetime
    message: str = Field(description="Operation result message")

    class Config:
        from_attributes = True


class BlockedUsersList(BaseModel):
    """List of blocked users with pagination"""

    total: int = Field(description="Total number of blocked users")
    items: List[UserBlockInfo] = Field(description="Blocked users in this page")
    limit: int
    offset: int

    class Config:
        from_attributes = True
