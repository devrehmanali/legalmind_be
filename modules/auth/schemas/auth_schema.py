"""Authentication Pydantic schemas."""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class ApprovalStatus(str, Enum):
    """User approval status enum."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class UserBase(BaseModel):
    """Base user schema."""

    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=100)


class UserCreate(UserBase):
    """Schema for creating a user."""

    password: str = Field(..., min_length=6, max_length=100)


class UserLogin(BaseModel):
    """Schema for user login."""

    email: EmailStr
    password: str


class UserResponse(UserBase):
    """Schema for user response."""

    id: int
    is_active: bool
    is_blocked: bool = False
    blocked_at: Optional[datetime] = None
    blocked_by: Optional[int] = None
    blocked_reason: Optional[str] = None
    approval_status: ApprovalStatus = ApprovalStatus.PENDING
    approved_at: Optional[datetime] = None
    approved_by: Optional[int] = None
    rejected_at: Optional[datetime] = None
    rejected_by: Optional[int] = None
    rejected_reason: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class TokenData(BaseModel):
    """Token data schema."""

    user_id: int


class GoogleAuthRequest(BaseModel):
    """Google OAuth token request schema."""

    token: str


class AuthTokenResponse(BaseModel):
    """Auth response with tokens and user information."""

    access_token: str
    refresh_token: str
    user: UserResponse

    class Config:
        from_attributes = True


class UserApprovalRequest(BaseModel):
    """Request body for approving/rejecting a user."""

    reason: Optional[str] = Field(
        None, max_length=500, description="Reason for approval or rejection"
    )


class UserApprovalResponse(BaseModel):
    """Response for approval/rejection actions."""

    user_id: int = Field(alias="id")
    approval_status: ApprovalStatus
    approved_at: Optional[datetime] = None
    approved_by: Optional[int] = None
    rejected_at: Optional[datetime] = None
    rejected_by: Optional[int] = None
    rejected_reason: Optional[str] = None

    class Config:
        from_attributes = True
        populate_by_name = True


class UserListQuery(BaseModel):
    """Query parameters for listing users with filters."""

    approval_status: Optional[ApprovalStatus] = Field(None, description="Filter by approval status")
    is_blocked: Optional[bool] = Field(None, description="Filter by blocked status")
    limit: int = Field(10, ge=1, le=100, description="Number of results per page")
    offset: int = Field(0, ge=0, description="Number of results to skip")
