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


class Citation(BaseModel):
    """Citation metadata for sources."""

    documentId: int = Field(..., description="Document ID")
    chunkId: int = Field(..., description="Chunk ID")
    text: str = Field(..., description="Citation text snippet")
    score: float = Field(..., description="Relevance score")
    page: Optional[int] = Field(default=None, description="Page number if available")
    paragraph: Optional[int] = Field(default=None, description="Paragraph number if available")
    start: Optional[int] = Field(default=None, description="Start position in text")
    end: Optional[int] = Field(default=None, description="End position in text")


class ChatStreamRequest(BaseModel):
    """Request model for streaming chat endpoint."""

    message: str = Field(..., description="User's message")
    sessionId: Optional[str] = Field(
        default=None, description="Session ID (will be generated if not provided)"
    )
    documentIds: Optional[List[int]] = Field(
        default=None, description="Document IDs to include in RAG search"
    )
    conversationHistory: Optional[List[dict]] = Field(
        default=None, description="Previous messages for context"
    )


class ChatRegenerateRequest(BaseModel):
    """Request model for regenerating chat response."""

    sessionId: str = Field(..., description="Session ID of conversation to regenerate in")
    message: str = Field(..., description="Original message to regenerate response for")
    conversationHistory: Optional[List[dict]] = Field(
        default=None, description="Conversation history excluding last assistant message"
    )

