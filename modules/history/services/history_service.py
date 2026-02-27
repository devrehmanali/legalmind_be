"""History Service - Business logic for conversation and history operations."""

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core.exceptions import ConflictError, NotFoundError
from modules.history.models import Conversation, ConversationMessage
from modules.history.schemas import (
    ConversationDetailResponse,
    ConversationOperationResponse,
    ConversationResponse,
    MessageOperationResponse,
)

# =========================
# READ OPERATIONS
# =========================


async def get_user_conversations(
    current_user_id: int,
    db: AsyncSession,
) -> List[ConversationResponse]:
    """Get all conversations for the current user."""

    result = await db.execute(
        select(Conversation)
        .where(Conversation.user_id == current_user_id)
        .order_by(Conversation.updated_at.desc())
        .options(selectinload(Conversation.messages))
    )

    conversations = result.scalars().all()

    return [ConversationResponse.model_validate(conv) for conv in conversations]


async def get_conversation_detail(
    conversation_id: str,
    current_user_id: int,
    db: AsyncSession,
) -> ConversationDetailResponse:
    """Get a specific conversation with all messages."""

    result = await db.execute(
        select(Conversation)
        .where(
            Conversation.conversation_id == conversation_id,
            Conversation.user_id == current_user_id,
        )
        .options(selectinload(Conversation.messages))
    )

    conversation = result.scalar_one_or_none()
    conversation = ConversationDetailResponse.model_validate(conversation) if conversation else None

    if not conversation:
        raise NotFoundError("Conversation not found")

    return ConversationDetailResponse.model_validate(conversation)


# =========================
# CREATE / UPDATE / DELETE
# =========================


async def create_conversation(
    conversation_id: str,
    title: str,
    current_user_id: int,
    db: AsyncSession,
) -> ConversationResponse:
    """Create a new conversation."""

    existing = await db.execute(
        select(Conversation).where(Conversation.conversation_id == conversation_id)
    )

    if existing.scalar_one_or_none():
        raise ConflictError("Conversation already exists")

    conversation = Conversation(
        conversation_id=conversation_id,
        user_id=current_user_id,
        title=title,
    )

    db.add(conversation)
    await db.flush()  # generate ID safely
    await db.commit()

    return ConversationResponse.model_validate(conversation)


async def add_message_to_conversation(
    conversation_id: str,
    role: str,
    content: str,
    current_user_id: int,
    db: AsyncSession,
    message_metadata: Optional[dict] = None,
) -> MessageOperationResponse:
    """Add a message to an existing conversation."""

    result = await db.execute(
        select(Conversation).where(
            Conversation.conversation_id == conversation_id,
            Conversation.user_id == current_user_id,
        )
    )
    conversation = result.scalar_one_or_none()

    if not conversation:
        raise NotFoundError("Conversation not found")

    message = ConversationMessage(
        conversation_id=conversation.id,
        role=role,
        content=content,
        message_metadata=message_metadata,
    )

    db.add(message)
    conversation.updated_at = datetime.now(timezone.utc)  # type: ignore

    await db.flush()
    message_id_val = message.id  # type: ignore

    await db.commit()

    return MessageOperationResponse(success=True, message_id=message_id_val)  # type: ignore


async def delete_conversation(
    conversation_id: str,
    current_user_id: int,
    db: AsyncSession,
) -> ConversationOperationResponse:
    """Delete a conversation and all its messages."""

    result = await db.execute(
        select(Conversation).where(
            Conversation.conversation_id == conversation_id,
            Conversation.user_id == current_user_id,
        )
    )
    conversation = result.scalar_one_or_none()

    if not conversation:
        raise NotFoundError("Conversation not found")

    await db.delete(conversation)
    await db.commit()

    return ConversationOperationResponse(success=True, message="Conversation deleted")


async def update_conversation_title(
    conversation_id: str,
    title: str,
    current_user_id: int,
    db: AsyncSession,
) -> ConversationOperationResponse:
    """Update conversation title."""

    result = await db.execute(
        select(Conversation).where(
            Conversation.conversation_id == conversation_id,
            Conversation.user_id == current_user_id,
        )
    )
    conversation = result.scalar_one_or_none()

    if not conversation:
        raise NotFoundError("Conversation not found")

    conversation.title = title  # type: ignore
    conversation.updated_at = datetime.now(timezone.utc)  # type: ignore

    await db.commit()

    return ConversationOperationResponse(success=True, title=title)
