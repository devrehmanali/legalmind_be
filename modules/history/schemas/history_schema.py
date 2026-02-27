"""History schemas - Pydantic models for request/response."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class MessageResponse(BaseModel):
    """Message response schema."""

    id: int
    role: str
    content: str
    timestamp: datetime
    message_metadata: Optional[dict] = None

    class Config:
        from_attributes = True


class ConversationResponse(BaseModel):
    """Conversation response schema."""

    id: int
    conversation_id: str
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: Optional[int] = 0

    class Config:
        from_attributes = True


class ConversationDetailResponse(ConversationResponse):
    """Conversation detail with messages."""

    messages: List[MessageResponse] = []


class ConversationCreate(BaseModel):
    """Schema for creating a conversation."""

    conversation_id: str
    title: str


class MessageCreate(BaseModel):
    """Schema for creating a message."""

    role: str = Field(..., pattern="^(user|assistant)$")
    content: str
    message_metadata: Optional[dict] = None


class TitleUpdateRequest(BaseModel):
    """Schema for updating conversation title."""

    title: str = Field(..., min_length=1, max_length=255)


class ConversationOperationResponse(BaseModel):
    """Response for conversation operations."""

    success: bool
    message: Optional[str] = None
    conversation_id: Optional[str] = None
    title: Optional[str] = None


class MessageOperationResponse(BaseModel):
    """Response for message operations."""

    success: bool
    message_id: Optional[int] = None
    conversation_id: Optional[str] = None
