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


class QuranSearchSave(BaseModel):
    """Schema for saving Quran search."""

    query: str
    result: str
    surah: Optional[int] = None
    ayah: Optional[int] = None


class HadithSearchSave(BaseModel):
    """Schema for saving Hadith search."""

    query: str
    result: str
    narrator: Optional[str] = None
    topic: Optional[str] = None


class TitleUpdateRequest(BaseModel):
    """Schema for updating conversation title."""

    title: str = Field(..., min_length=1, max_length=255)


class SearchMessageCreate(BaseModel):
    """Schema for creating search-related messages (Quran/Hadith)."""

    query: str
    result: str


class QuranMessageCreate(SearchMessageCreate):
    """Schema for creating Quran search messages."""

    surah: Optional[int] = Field(None, ge=1, le=114)
    ayah: Optional[int] = Field(None, ge=1)


class HadithMessageCreate(SearchMessageCreate):
    """Schema for creating Hadith search messages."""

    narrator: Optional[str] = None
    topic: Optional[str] = None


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


class SearchOperationResponse(BaseModel):
    """Response for search operations (Quran/Hadith)."""

    success: bool
    conversation_id: str
    title: str
