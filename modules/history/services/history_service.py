"""History Service - Business logic for conversation and history operations."""

import uuid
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
    SearchOperationResponse,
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


# =========================
# QURAN / HADITH FLOWS
# =========================


async def save_quran_search(
    query: str,
    result: str,
    current_user_id: int,
    db: AsyncSession,
    surah: Optional[int] = None,
    ayah: Optional[int] = None,
) -> SearchOperationResponse:
    """Save a Quran search to history."""

    conversation_id = str(uuid.uuid4())
    title = (
        f"Quran: Surah {surah}:{ayah}"
        if surah and ayah
        else f"Quran: {query[:50]}{'...' if len(query) > 50 else ''}"
    )

    conversation = Conversation(
        conversation_id=conversation_id,
        user_id=current_user_id,
        title=title,
    )

    db.add(conversation)
    await db.flush()

    db.add_all(
        [
            ConversationMessage(
                conversation_id=conversation.id,
                role="user",
                content=query,
                message_metadata={
                    "type": "quran_search",
                    "surah": surah,
                    "ayah": ayah,
                },
            ),
            ConversationMessage(
                conversation_id=conversation.id,
                role="assistant",
                content=result,
                message_metadata={"type": "quran_tafsir"},
            ),
        ]
    )

    await db.commit()

    return SearchOperationResponse(success=True, conversation_id=conversation_id, title=title)


async def save_hadith_search(
    query: str,
    result: str,
    current_user_id: int,
    db: AsyncSession,
    narrator: Optional[str] = None,
    topic: Optional[str] = None,
) -> SearchOperationResponse:
    """Save a Hadith search to history."""

    conversation_id = str(uuid.uuid4())
    title = f"Hadith by {narrator}" if narrator else f"Hadith: {topic or query[:50]}"

    conversation = Conversation(
        conversation_id=conversation_id,
        user_id=current_user_id,
        title=title,
    )

    db.add(conversation)
    await db.flush()

    db.add_all(
        [
            ConversationMessage(
                conversation_id=conversation.id,
                role="user",
                content=query,
                message_metadata={
                    "type": "hadith_search",
                    "narrator": narrator,
                    "topic": topic,
                },
            ),
            ConversationMessage(
                conversation_id=conversation.id,
                role="assistant",
                content=result,
                message_metadata={"type": "hadith_result"},
            ),
        ]
    )

    await db.commit()

    return SearchOperationResponse(success=True, conversation_id=conversation_id, title=title)


# =========================
# FILTERED HISTORY
# =========================


async def get_quran_conversations(
    current_user_id: int,
    db: AsyncSession,
) -> List[ConversationResponse]:
    """Get all Quran search conversations for the user."""

    result = await db.execute(
        select(Conversation)
        .join(ConversationMessage)
        .where(
            Conversation.user_id == current_user_id,
            ConversationMessage.message_metadata["type"].as_string() == "quran_search",
        )
        .distinct()
        .options(selectinload(Conversation.messages))
        .order_by(Conversation.updated_at.desc())
    )

    conversations = result.scalars().all()

    return [ConversationResponse.model_validate(conv) for conv in conversations]


async def get_hadith_conversations(
    current_user_id: int,
    db: AsyncSession,
) -> List[ConversationResponse]:
    """Get all Hadith search conversations for the user."""

    result = await db.execute(
        select(Conversation)
        .join(ConversationMessage)
        .where(
            Conversation.user_id == current_user_id,
            ConversationMessage.message_metadata["type"].as_string() == "hadith_search",
        )
        .distinct()
        .options(selectinload(Conversation.messages))
        .order_by(Conversation.updated_at.desc())
    )

    conversations = result.scalars().all()

    return [ConversationResponse.model_validate(conv) for conv in conversations]


# =========================
# APPEND MESSAGES
# =========================


async def add_quran_message(
    conversation_id: str,
    query: str,
    result: str,
    current_user_id: int,
    db: AsyncSession,
    surah: Optional[int] = None,
    ayah: Optional[int] = None,
) -> SearchOperationResponse:
    """Add Quran messages to an existing conversation."""

    result_conv = await db.execute(
        select(Conversation).where(
            Conversation.conversation_id == conversation_id,
            Conversation.user_id == current_user_id,
        )
    )
    conversation = result_conv.scalar_one_or_none()

    if not conversation:
        raise NotFoundError("Conversation not found")

    db.add_all(
        [
            ConversationMessage(
                conversation_id=conversation.id,
                role="user",
                content=query,
                message_metadata={
                    "type": "quran_search",
                    "surah": surah,
                    "ayah": ayah,
                },
            ),
            ConversationMessage(
                conversation_id=conversation.id,
                role="assistant",
                content=result,
                message_metadata={"type": "quran_tafsir"},
            ),
        ]
    )

    conversation.updated_at = datetime.now(timezone.utc)  # type: ignore
    await db.commit()

    return SearchOperationResponse(
        success=True, conversation_id=conversation_id, title=str(conversation.title)
    )


async def add_hadith_message(
    conversation_id: str,
    query: str,
    result: str,
    current_user_id: int,
    db: AsyncSession,
    narrator: Optional[str] = None,
    topic: Optional[str] = None,
) -> SearchOperationResponse:
    """Add Hadith messages to an existing conversation."""

    result_conv = await db.execute(
        select(Conversation).where(
            Conversation.conversation_id == conversation_id,
            Conversation.user_id == current_user_id,
        )
    )
    conversation = result_conv.scalar_one_or_none()

    if not conversation:
        raise NotFoundError("Conversation not found")

    db.add_all(
        [
            ConversationMessage(
                conversation_id=conversation.id,
                role="user",
                content=query,
                message_metadata={
                    "type": "hadith_search",
                    "narrator": narrator,
                    "topic": topic,
                },
            ),
            ConversationMessage(
                conversation_id=conversation.id,
                role="assistant",
                content=result,
                message_metadata={"type": "hadith_result"},
            ),
        ]
    )

    conversation.updated_at = datetime.now(timezone.utc)  # type: ignore
    await db.commit()

    return SearchOperationResponse(
        success=True, conversation_id=conversation_id, title=str(conversation.title)
    )
