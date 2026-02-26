"""Chat Pydantic schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class Message(BaseModel):
    """Chat message model."""

    role: str = Field(..., description="Role: 'user' or 'assistant'")
    content: str = Field(..., description="Message content")
    id: Optional[str] = Field(default=None, description="Message ID")
    timestamp: Optional[datetime] = Field(default_factory=datetime.now)
    deepThinking: Optional[bool] = Field(default=False, description="Deep thinking mode used")


class ChatRequest(BaseModel):
    """Request model for chat endpoint."""

    message: str = Field(..., description="User's question about Islam")
    mode: str = Field(default="simple", description="Agent mode: 'simple' or 'deep'")
    conversationId: Optional[str] = Field(default=None, description="Conversation ID for context")
    history: Optional[List[Message]] = Field(
        default=[], description="Previous messages for context"
    )


class ChatResponse(BaseModel):
    """Response model for chat endpoint."""

    message: str = Field(..., description="AI response")
    mode: str = Field(..., description="Mode used: 'simple' or 'deep'")
    conversationId: str = Field(..., description="Conversation ID")
    history: Optional[List[Message]] = Field(
        default=[], description="Previous messages for context"
    )
    timestamp: datetime = Field(default_factory=datetime.now)
    sources: Optional[List[dict]] = Field(default=[], description="Source citations")
